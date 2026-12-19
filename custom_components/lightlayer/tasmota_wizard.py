"""Read-only import of a Tasmota console configuration, never a device command.

Only allowlisted input settings and product/template metadata survive parsing.
No hostname, MAC, IP, rule text, credentials, or raw console is stored.
The literal RESULT routing topic is stored separately and privately for mode 11/12.
Physical HA event learning is still required; an imported snapshot is not live
device introspection and is not sufficient to assert supported gestures.
"""
from __future__ import annotations

import asyncio
from copy import deepcopy
from hashlib import sha256
import json
import re

from homeassistant.helpers.storage import Store
from .const import DOMAIN

STORAGE_KEY = f'{DOMAIN}.tasmota_profiles'
MAX_CONSOLE = 32000
MAX_PROFILES = 200
VERSION = re.compile(r'^([0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4})(?:\([a-zA-Z0-9_.-]{1,60}\))?$')
OPTION_KEYS = ('SetOption1','SetOption11','SetOption13','SetOption61','SetOption73','SetOption114')
NUMERIC_KEYS = {'SwitchDebounce':(0,10000),'ButtonDebounce':(0,10000),'SetOption32':(1,100),
                **{f'SwitchMode{i}':(0,16) for i in range(1,9)}}
RULE_KEYS = ('Rule1','Rule2','Rule3')


def _name(value):
    return value.strip() if isinstance(value,str) and re.fullmatch(r'[A-Za-z0-9 ._()+/-]{1,80}',value) else None


def _version(value):
    return VERSION.fullmatch(value) if isinstance(value,str) else None


def _toggle(value):
    if value in ('ON','OFF'):
        return value == 'ON'
    return None


def _integer(value, lo, hi):
    return value if type(value) is int and lo <= value <= hi else None


def parse_console(text):
    """Parse only bounded JSON replies; ignore other console messages."""
    if not isinstance(text,str) or not text or len(text)>MAX_CONSOLE or text.count('\n')>400:
        raise ValueError('Paste a Tasmota configuration response of up to 32,000 characters.')
    parsed = {}
    devices = set()
    decoder = json.JSONDecoder()
    def set_value(key,value):
        if value is None:
            return
        if key in parsed and parsed[key]!=value:
            raise ValueError('Conflicting configuration responses. Paste one current device export.')
        parsed[key]=value
    for line in text.splitlines():
        start=line.find('{')
        if start<0:
            continue
        try:
            row,_=decoder.raw_decode(line[start:])
        except (ValueError, RecursionError):
            continue
        if not isinstance(row,dict):
            continue
        f=row.get('StatusFWR')
        if isinstance(f,dict) and _version(f.get('Version')):
            set_value('firmware',f['Version'])
        module=row.get('Module')
        if isinstance(module,dict) and len(module)==1:
            module_id,module_name=next(iter(module.items()))
            if isinstance(module_id,str) and re.fullmatch(r'[0-9]{1,3}',module_id):
                set_value('module_id',int(module_id))
                set_value('module',_name(module_name))
        if 'NAME' in row and 'GPIO' in row:
            gpios=row['GPIO']
            if (isinstance(gpios,list) and 1<=len(gpios)<=64 and all(_integer(g,0,65535) is not None for g in gpios)
                    and _name(row['NAME']) and _name(row.get('ARCH'))
                    and _integer(row.get('FLAG'),0,65535) is not None and _integer(row.get('BASE'),0,65535) is not None):
                set_value('template',{'name':row['NAME'].strip(),'arch':row['ARCH'].strip(),
                                      'gpio':gpios,'flag':row['FLAG'],'base':row['BASE']})
        for key,bounds in NUMERIC_KEYS.items():
            set_value(key,_integer(row.get(key),*bounds))
        for key in OPTION_KEYS:
            set_value(key,_toggle(row.get(key)))
        for key in RULE_KEYS:
            val=row.get(key)
            if isinstance(val,dict):
                set_value(key,_toggle(val.get('State')))
        for key in ('SwitchTopic','ButtonTopic'):
            val=row.get(key)
            if isinstance(val,str):
                # Never store the topic or any custom rule body.
                set_value(key,val not in ('','0'))
        prefix=re.search(r'\bMQT:\s+stat/(.+?)/(?:STATUS2|RESULT)\s*=',line[:start])
        if prefix:
            devices.add(prefix[1])
    if len(devices)>1:
        raise ValueError('More than one device appears in the console output. Paste one device only.')
    if not all(k in parsed for k in ('firmware','module','template')):
        raise ValueError('Firmware, module and template responses are required.')
    return parsed


def identity_matches(settings, fingerprint):
    fp=fingerprint or {}
    fw=_version(settings.get('firmware'))
    actual=_version(fp.get('firmware'))
    names={str(fp.get(k) or '').strip().casefold() for k in ('model','model_id')}
    return bool('tasmota' in fp.get('integrations',[]) and fw and actual and
                fw[1]==actual[1] and (actual[0]==actual[1] or fw[0]==fw[1] or fw[0]==actual[0]) and settings.get('module','').casefold() in names
                and settings.get('template',{}).get('name','').casefold() in names)


def describe_snapshot(settings, fingerprint, inputs, result_topic=None):
    """Return sanitized snapshot + conservative reuse decision."""
    inputs=list(inputs)
    dimmer_inputs=[f'Switch{i}' for i in range(1,9) if settings.get(f'SwitchMode{i}') in (11,12)]
    if (dimmer_inputs and valid_result_topic(result_topic) and settings.get('SetOption114') is True
            and 1<=settings.get('SetOption32',0)<64
            and all(settings.get(k) is False for k in (*RULE_KEYS,'SwitchTopic','ButtonTopic'))):
        inputs.extend(dimmer_inputs)
    else:
        result_topic=None
    required={*OPTION_KEYS,*RULE_KEYS,'module_id','SwitchMode1','SwitchDebounce','ButtonDebounce','SetOption32','SwitchTopic','ButtonTopic'}
    # A multi-control device needs the queried switch modes for all channels.
    if len(inputs)>1:
        required.update(f'SwitchMode{i}' for i in range(1,9))
    complete=required <= settings.keys()
    custom=any(settings.get(k) is True for k in (*RULE_KEYS,'SwitchTopic','ButtonTopic'))
    detached=any(settings.get(k) is True for k in ('SetOption73','SetOption114'))
    # The saved template must actually be active. A binary sensor is a state
    # input; only switch detachment is sufficient for portable state learning.
    template_active=settings.get('module_id')==0
    inputs_detached=detached and (not any(x.startswith('binary_sensor.') for x in inputs)
                                  or settings.get('SetOption114') is True)
    matches=identity_matches(settings,fingerprint)
    signature=sha256(json.dumps({k:v for k,v in settings.items() if k!='firmware'},sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return {'settings':deepcopy(settings),'signature':signature,'matches':matches,
            'complete':complete,'custom':custom,'detached':detached,
            'portable':bool(complete and matches and not custom and template_active and inputs_detached and inputs),
            'inputs':list(inputs),'result_topic':result_topic if valid_result_topic(result_topic) else None}


class TasmotaProfiles:
    """Private sanitized snapshots keyed only by local HA device ID."""
    def __init__(self,hass):
        self.store=Store(hass,1,STORAGE_KEY,private=True,atomic_writes=True)
        self.lock=asyncio.Lock()

    async def get(self,device_id,fingerprint,inputs):
        async with self.lock:
            data=await self.store.async_load() or {}
            row=data.get('profiles',{}).get(device_id)
            if not isinstance(row,dict):
                return None
            try:
                return describe_snapshot(row,fingerprint,inputs,data.get('result_topics',{}).get(device_id))
            except (TypeError,ValueError,KeyError):
                return None

    async def save(self,device_id,settings,result_topic=None):
        async with self.lock:
            data=await self.store.async_load() or {}
            profiles=dict(data.get('profiles',{}))
            profiles.pop(device_id,None)
            profiles[device_id]=deepcopy(settings)
            profiles=dict(list(profiles.items())[-MAX_PROFILES:])
            topics={k:v for k,v in data.get('result_topics',{}).items() if k in profiles and k!=device_id}
            if valid_result_topic(result_topic):
                # A topic belongs to one explicitly selected local device.
                if result_topic in topics.values():
                    raise ValueError('This Tasmota RESULT topic is already associated with another device.')
                topics[device_id]=result_topic
            await self.store.async_save({'profiles':profiles,'result_topics':topics})


def tasmota_profiles(hass):
    cache=hass.data.setdefault(DOMAIN,{})
    if '__tasmota_profiles' not in cache:
        cache['__tasmota_profiles']=TasmotaProfiles(hass)
    return cache['__tasmota_profiles']


def valid_result_topic(topic):
    """Subscribe only to a literal Tasmota RESULT topic, never a wildcard."""
    return isinstance(topic,str) and len(topic)<=256 and bool(re.fullmatch(r'stat/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*/RESULT',topic))


def console_result_topic(text):
    """Keep only the exact reply topic in local routing metadata, not the snapshot."""
    topics=set(re.findall(r'\bMQT:\s+(stat/[^\s]+/RESULT)\s*=',text))
    return next(iter(topics)) if len(topics)==1 and valid_result_topic(next(iter(topics))) else None


def dimmer_sources(report,device_id):
    """Mode 11/12 is a candidate only after matching, detached config import."""
    settings=(report or {}).get('settings',{})
    topic=(report or {}).get('result_topic')
    if not (report and report.get('matches') and settings.get('SetOption114') is True
            and not report.get('custom') and valid_result_topic(topic)
            and 1<=settings.get('SetOption32',0)<64):
        return []
    return [{'kind':'tasmota_action','device_id':device_id,'topic':topic,'subtype':f'{gesture}_l{i}'}
            for i in range(1,9) if settings.get(f'SwitchMode{i}') in (11,12)
            for gesture in ('toggle','double','hold','release')]


class TasmotaGesture:
    """Decode a detached dimmer switch's RESULT stream into complete gestures.

    TOGGLE is provisional; POWER_CLEAR completes a single only if no double
    or hold consumed it. Missing completion deliberately loses a single
    instead of dispatching it as a side effect of a subsequent gesture.
    """
    def __init__(self, channel):
        self.channel=int(channel)
        self.pending=None
        self.holding=False
        self.blocked=False

    def reset(self):
        self.pending=None
        self.holding=False
        self.blocked=False

    def feed(self,message,now):
        if getattr(message,'retain',False):
            return None
        try:
            if len(message.payload)>8192:
                return None
            obj=json.loads(message.payload)
            action=obj.get(f'Switch{self.channel}',{}).get('Action')
        except (ValueError,TypeError,AttributeError,RecursionError):
            return None
        suffix=f'_l{self.channel}'
        if action=='TOGGLE':
            if not self.blocked and not self.holding:
                self.pending=now
        elif action=='POWER_INV':
            # A second activation was observed; do not emit a stray single if
            # the subsequent DOUBLE/hold report is lost.
            self.pending=None
            self.blocked=True
        elif action=='POWER_100':
            self.pending=None
            self.blocked=True
            return 'double'+suffix
        elif action=='POWER_INCREMENT':
            self.pending=None
            self.holding=True
            return 'hold'+suffix
        elif action=='POWER_RELEASE':
            self.pending=None
            self.holding=False
            self.blocked=True
            return 'release'+suffix
        elif action=='POWER_CLEAR':
            single=self.pending is not None and 0<=now-self.pending<=7 and not self.blocked and not self.holding
            was_holding=self.holding
            self.reset()
            if single:
                return 'toggle'+suffix
            if was_holding:
                return 'release'+suffix
        return None
