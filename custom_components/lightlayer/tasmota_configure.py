"""Private Tasmota discovery, bounded setting reads and explicit reviewed writes.

No address probing, rules, power commands, arbitrary MQTT topics or commands.
Native discovery and a current Status 5 response must identify the same HA MAC.
"""
from __future__ import annotations

import asyncio
import json
import re
from contextlib import asynccontextmanager
from time import monotonic
from uuid import uuid4

from homeassistant.components import mqtt
from homeassistant.core import callback

from .const import DOMAIN
from .tasmota_wizard import OPTION_KEYS, RULE_KEYS, parse_console, valid_result_topic

QUERY_COMMANDS = (
    ('Status','2','StatusFWR'), ('Module','','Module'), ('Template','','NAME'),
    *((f'SwitchMode{i}','',f'SwitchMode{i}') for i in range(1,9)),
    *((key,'',key) for key in ('SwitchDebounce','ButtonDebounce','SetOption32',*OPTION_KEYS,
                               'SwitchTopic','ButtonTopic',*RULE_KEYS)),
)
CUSTOM_KEYS = (*RULE_KEYS,'SwitchTopic','ButtonTopic')
REVIEW_SECONDS = 120
STATE_KEY = '__tasmota_configure'


def normalize_mac(value):
    if not isinstance(value,str):
        return None
    value=value.replace(':','').replace('-','').upper()
    return value if re.fullmatch(r'[0-9A-F]{12}',value) else None


def device_mac(device):
    macs={normalize_mac(value) for kind,value in getattr(device,'connections',()) if kind=='mac'}
    macs.discard(None)
    if len(macs)!=1:
        raise ValueError('This Home Assistant device has no unambiguous registered MAC address. Use the manual import.')
    return next(iter(macs))


def discovery_route(payload, mac):
    topic=payload.get('t')
    if (normalize_mac(payload.get('mac'))!=mac or payload.get('ft')!='%prefix%/%topic%/'
            or payload.get('tp')!=['cmnd','stat','tele'] or not isinstance(topic,str)
            or not valid_result_topic(f'stat/{topic}/RESULT')):
        raise ValueError('Standard native Tasmota discovery could not be verified. Custom MQTT routing requires manual configuration.')
    return topic


def channel_for(settings):
    # Only an active ESP-style user template with exactly one unambiguous
    # standard Switch/Switch_n GPIO may be configured automatically.
    if settings.get('module_id')!=0 or not settings.get('template',{}).get('gpio'):
        raise ValueError('Automatic configuration requires an active user template with a known external input.')
    # Restrict automatic writes to simple relay/button/LED templates. A user-
    # assignable pin, pull-down switch, or other unknown peripheral can hide
    # another input and must not be changed by this wizard.
    allowed={0,576,577,608,609,*range(32,40),*range(64,72),*range(96,104),
             *range(128,136),*range(160,168),*range(192,200),
             *range(224,232),*range(256,264),*range(288,296),*range(320,328)}
    if any(gpio not in allowed for gpio in settings['template']['gpio']):
        raise ValueError('This template contains unverified or user-configurable GPIOs. Configure it manually.')
    switches=[(gpio & 31)+1 for gpio in settings['template']['gpio']
              if gpio in (*range(160,168),*range(192,200))]
    if len(switches)!=1:
        raise ValueError('Automatic configuration requires exactly one recognizable external Switch GPIO.')
    if any(settings.get(k) is not False for k in CUSTOM_KEYS):
        raise ValueError('Active or unknown custom rules/topics require manual configuration.')
    if (type(settings.get('SetOption114')) is not bool
            or type(settings.get('SetOption32')) is not int
            or any(type(settings.get(f'SwitchMode{i}')) is not int for i in range(1,9))):
        raise ValueError('The current switch mode and detachment settings are not fully known.')
    return switches[0]


def recommend(settings, switch_type, behavior, polarity):
    channel=channel_for(settings)
    if polarity not in ('normal','inverted'):
        raise ValueError('Choose the external input polarity.')
    if switch_type=='momentary' and behavior=='dimmer':
        mode=11
    elif (switch_type,behavior) in (('momentary','toggle'),('latching','toggle'),('latching','follow')):
        mode=15
    else:
        raise ValueError('Double press and hold dimming require a momentary push-button.')
    target={'SetOption114':True}
    if mode==11:
        target['SetOption32']=5
    target[f'SwitchMode{channel}']=mode+(polarity=='inverted')
    return {'channel':channel,'switch_type':switch_type,'behavior':behavior,'polarity':polarity,
            'changes':[{'command':key,'before':settings[key],'after':value}
                       for key,value in target.items() if settings[key]!=value],
            'target':target}


def eligibility(settings):
    try:
        channel=channel_for(settings)
        return {'eligible':True,'channel':channel}
    except ValueError as exc:
        return {'eligible':False,'reason':str(exc)}


def _decode(message):
    try:
        if len(message.payload)>16000:
            return None
        row=json.loads(message.payload)
        return row if isinstance(row,dict) else None
    except (ValueError,TypeError,AttributeError,RecursionError):
        return None


class TasmotaConnection:
    """One bounded transaction on exact native discovery and its verified route."""
    def __init__(self,hass,device):
        self.hass=hass
        self.mac=device_mac(device)
        self.topic=None
        self.pending=None
        self.unsubs=[]
        self.verified=False

    @property
    def result_topic(self):
        return f'stat/{self.topic}/RESULT'

    async def __aenter__(self):
        future=asyncio.get_running_loop().create_future()
        discovery=f'tasmota/discovery/{self.mac}/config'
        @callback
        def discovered(message):
            if not future.done() and message.topic==discovery:
                row=_decode(message)
                if row is not None:
                    future.set_result(row)
        try:
            self.unsubs.append(await mqtt.async_subscribe(self.hass,discovery,discovered))
            self.topic=discovery_route(await asyncio.wait_for(future,3),self.mac)
            @callback
            def responded(message):
                if not self.pending or getattr(message,'retain',False):
                    return
                expected,topics,reply=self.pending
                if reply.done() or message.topic not in topics:
                    return
                row=_decode(message)
                if row is not None and expected in row:
                    reply.set_result(row)
            self.unsubs.append(await mqtt.async_subscribe(self.hass,f'stat/{self.topic}/+',responded))
            return self
        except BaseException:
            await self.__aexit__()
            raise

    async def __aexit__(self,*_):
        for unsubscribe in reversed(self.unsubs):
            unsubscribe()
        self.unsubs.clear()
        self.pending=None
        self.verified=False

    async def _query(self,command,payload,expected):
        reply=asyncio.get_running_loop().create_future()
        suffix=command.upper()+(payload if command=='Status' else '')
        self.pending=(expected,{self.result_topic,f'stat/{self.topic}/{suffix}'},reply)
        try:
            await mqtt.async_publish(self.hass,f'cmnd/{self.topic}/{command}',payload,qos=0,retain=False)
            return await asyncio.wait_for(reply,3)
        finally:
            self.pending=None

    async def read(self):
        self.verified=False
        async with asyncio.timeout(25):
            network=await self._query('Status','5','StatusNET')
            net=network['StatusNET']
            if not isinstance(net,dict) or normalize_mac(net.get('Mac'))!=self.mac:
                raise ValueError('The responding Tasmota device does not match the selected Home Assistant MAC.')
            rows=[await self._query(command,payload,expected) for command,payload,expected in QUERY_COMMANDS]
            settings=parse_console('\n'.join(json.dumps(row) for row in rows))
            self.verified=True
            return settings

    async def write(self,change):
        command,value=change['command'],change['after']
        if not self.verified or not (
            (command=='SetOption114' and value is True)
            or (command=='SetOption32' and type(value) is int and value==5)
            or (re.fullmatch(r'SwitchMode[1-8]',command) and type(value) is int and value in (11,12,15,16))
        ):
            raise ValueError('Unverified device or unsupported setting.')
        await self._query(command,str(int(value)),command)
        row=await self._query(command,'',command)
        reported=row[command]
        if (reported!='ON' if value is True else type(reported) is not int or reported!=value):
            raise ValueError(f'{command} did not confirm the requested value.')


def state(hass):
    return hass.data.setdefault(DOMAIN,{}).setdefault(STATE_KEY,{'busy':set(),'reviews':{}})



def forget_live(hass, device_id):
    state(hass).setdefault('live',{}).pop(device_id,None)


def remember_live(hass, device_id, report):
    live=state(hass).setdefault('live',{})
    live.pop(device_id,None)
    live[device_id]=(monotonic()+600, report.get('signature'), report.get('result_topic'))
    while len(live)>250:
        live.pop(next(iter(live)))


def is_live(hass, device_id, report):
    stamp=state(hass).get('live',{}).get(device_id)
    return bool(report and report.get('matches') and stamp and stamp[0]>monotonic()
                and stamp[1:]==(report.get('signature'),report.get('result_topic'))
                and device_id not in state(hass)['busy'])


@asynccontextmanager
async def transaction(hass, device_id):
    busy=state(hass)['busy']
    if device_id in busy:
        raise ValueError('A Tasmota configuration operation is already in progress.')
    busy.add(device_id)
    try:
        yield
    finally:
        busy.discard(device_id)


def create_review(hass, owner, device_id, settings, route, choices):
    reviews=state(hass)['reviews']
    for token,row in list(reviews.items()):
        if row['expires']<=monotonic() or (row['owner']==owner and row['device']==device_id):
            del reviews[token]
    if len(reviews)>=50:
        raise ValueError('Too many pending reviews. Try again shortly.')
    plan=recommend(settings,**choices)
    token=uuid4().hex if plan['changes'] else None
    if token:
        reviews[token]={'owner':owner,'device':device_id,'settings':settings,'route':route,
                        'plan':plan,'expires':monotonic()+REVIEW_SECONDS}
    return {**plan,'token':token,'valid_seconds':REVIEW_SECONDS}


def take_review(hass,owner,device_id,token,confirmed):
    reviews=state(hass)['reviews']
    row=reviews.get(token)
    if not confirmed or not row or row['owner']!=owner or row['device']!=device_id or row['expires']<=monotonic():
        raise ValueError('Review the current configuration and explicitly confirm the changes again.')
    return reviews.pop(token)
