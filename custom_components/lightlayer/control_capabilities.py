"""Private per-control observations. Never infer support from model names."""
from __future__ import annotations

import re
from .discovery import source_identity
from .matter_remote import decode_remote

PHASES = ('single', 'double', 'triple', 'hold')
CAPABILITIES = ('single', 'double', 'triple', 'hold', 'release', 'rotate')
_GESTURES = {'single', 'click', 'toggle', 'on', 'off', 'double', 'dbl', '2click',
             'triple', '3click', 'hold', 'long', 'longpress', 'release', 'stop'}


def _family(label):
    # 'long_press' is one gesture, not a physical endpoint called 'press'.
    # Canonicalize only that known compound; arbitrary button/channel names
    # and the original source identities stay intact.
    label = re.sub(r'(^|[_-])long[_-]press(?=$|[_-])', r'\1longpress', label.lower())
    return tuple(p for p in re.split(r'[_-]', label) if p not in _GESTURES)


def control_matches(base, observed):
    """Match only the same actual endpoint and transport, never an entire device."""
    if base.get('kind') != observed.get('kind'):
        return False
    kind = base.get('kind')
    if kind in ('event', 'entity'):
        if base.get('entity_id') != observed.get('entity_id'):
            return False
        if base.get('button') or observed.get('button'):
            return base.get('button', '') == observed.get('button', '')
        if kind == 'entity' or base.get('remote_role') or not base.get('event_type'):
            return True
        a, b = base['event_type'], observed.get('event_type', '')
        if a.startswith('multi_press_') or a in ('long_press', 'long_release'):
            return b.startswith('multi_press_') or b in ('long_press', 'long_release')
        return _family(a) == _family(b)
    if kind == 'tasmota_action':
        return (bool(base.get('topic')) and base['topic']==observed.get('topic')
                and base.get('device_id')==observed.get('device_id')
                and _family(base.get('subtype',''))==_family(observed.get('subtype','')))
    key = 'topic' if kind == 'z2m_action' else 'device_id'
    return bool(base.get(key) and base[key] == observed.get(key)
                and _family(base.get('subtype', '')) == _family(observed.get('subtype', '')))


def _gesture(base, action):
    role = base.get('remote_role')
    if role:
        decoded = decode_remote(role, action)
        return {'toggle':'single', 'long':'hold'}.get(decoded[0], decoded[0]) if decoded else None
    if base.get('kind') == 'entity':
        edge = base.get('press_edge', 'both')
        return 'single' if action in ('on', 'off') and edge in ('both', action) else None
    if action in ('multi_press_1', 'multi_press_2', 'multi_press_3'):
        return {'multi_press_1':'single','multi_press_2':'double','multi_press_3':'triple'}[action]
    parts = set(re.split(r'[_-]', action.lower()))
    for gesture,tokens in (('release',{'release','stop'}),('hold',{'hold','long','longpress'}),
                           ('triple',{'triple','3click'}),('double',{'double','dbl','2click'}),
                           ('single',{'single','click','toggle','on','off'})):
        if parts & tokens:
            return gesture
    return None


def _binding(base, observed):
    # A wildcard event / native role / shared button is already subscribed.
    if base['kind'] == 'event' and (base.get('remote_role') or not base.get('event_type')):
        return dict(base)
    if base['kind'] == 'event':
        return {**base, 'event_type': observed['event_type']}
    return {k:v for k,v in observed.items() if k in ('kind','entity_id','device_id','topic','subtype','button','event_type','press_edge')}


def capability_report(base, rows, attempted, advertised):
    """Tests sample one chosen control, with phase-specific positive evidence."""
    caps = {k:'not_tested' for k in CAPABILITIES}
    wheel = base.get('remote_role','').endswith(('_up','_down'))
    for gesture in CAPABILITIES:
        phase = 'hold' if gesture in ('hold','release') else 'single' if gesture == 'rotate' else gesture
        if phase in attempted:
            caps[gesture] = 'not_detected'
    if wheel:
        caps.update({k:'unavailable' for k in CAPABILITIES if k != 'rotate'})
    else:
        caps['rotate'] = 'unavailable'
        if base.get('kind') == 'tasmota_action':
            caps['triple']='unavailable'
        if base.get('kind') == 'entity':
            caps.update(hold='unavailable', release='unavailable', triple='unavailable', double='unavailable')
        if base.get('remote_role') and advertised:
            possible = {'single':'multi_press_1','double':'multi_press_2','triple':'multi_press_3','hold':'long_press','release':'long_release'}
            if base['remote_role'] == 'button_initial':
                possible['single'] = 'initial_press'
                possible.update({g:None for g in ('double','triple','hold','release')})
            for g, event_type in possible.items():
                if event_type not in advertised:
                    caps[g] = 'unavailable'
    pair = None
    pending = None
    bindings = {}
    for row in rows:
        item, action, phase = row.get('input',{}), row.get('action',''), row.get('phase')
        if not control_matches(base,item):
            continue
        gesture = _gesture(base,action)
        correct = ('hold' if gesture in ('hold','release') else 'single' if gesture=='rotate' else gesture)
        if gesture not in CAPABILITIES or phase != correct:
            continue
        caps[gesture] = 'detected'
        bindings[gesture] = _binding(base,item)
        if gesture == 'hold':
            # Repeated hold/heartbeat messages belong to the same press.
            # Compare the release to the first report, not the last repeat.
            if pending is None:
                pending = row
        elif gesture == 'release':
            if pending and row['at'] - pending['at'] >= .15:
                pair = (_binding(base,pending['input']),_binding(base,item))
            pending = None
    if pair and (not source_supports_gesture(pair[0],'hold') or not source_supports_gesture(pair[1],'release') or
                 source_identity(pair[0])==source_identity(pair[1]) and pair[0]!=pair[1]):
        pair=None
    return {'source':dict(base),'capabilities':caps,'bindings':bindings,
            'smart_hold':bool(pair),'hold_source':pair[0] if pair else None,'release_source':pair[1] if pair else None}


def source_supports_gesture(source, gesture):
    if source.get('kind') == 'event' and not source.get('event_type'):
        return not source.get('remote_role','').endswith(('_up','_down'))
    if source.get('kind') == 'entity':
        return False
    return _gesture(source,source.get('event_type') or source.get('subtype','')) == gesture


def selected_control(raw, info):
    """Validate a requested linked input against the discovered device."""
    if not isinstance(raw,dict):
        raise ValueError('Choose a linked control')
    fields = {'kind','entity_id','device_id','topic','subtype','button','event_type','press_edge','remote_role'}
    base = {k:v for k,v in raw.items() if k in fields}
    if any(not isinstance(v,str) or len(v)>256 or '|' in v for v in base.values()):
        raise ValueError('Invalid linked control')
    kind=base.get('kind')
    if kind == 'tasmota_action':
        valid=any(all(s.get(k)==base.get(k) for k in ('kind','device_id','topic','subtype')) for s in info['sources'])
    elif kind == 'z2m_action':
        valid=bool(base.get('topic') and base['topic']==info.get('mqtt_topic') and base.get('subtype'))
    elif kind=='mqtt_device':
        valid=any(s.get('kind')==kind and s.get('device_id')==base.get('device_id') and s.get('subtype')==base.get('subtype') for s in info['sources'])
    else:
        valid=kind in ('event','entity') and any(s['kind']==kind and s.get('entity_id')==base.get('entity_id') for s in info['sources'])
    if base.get('remote_role'):
        from .matter_remote import ROLES
        valid=valid and kind=='event' and base['remote_role'] in ROLES and base['entity_id'] in info.get('matter_event_entities',[])
    if not valid:
        raise ValueError('Select the device that owns this linked control')
    return base


class ControlLibrary:
    """Installation-private evidence, separate from anonymized model reports."""
    def __init__(self,hass):
        import asyncio
        from homeassistant.helpers.storage import Store
        from .const import DOMAIN
        self.store=Store(hass,1,f'{DOMAIN}.control_capabilities',private=True,atomic_writes=True)
        self.lock=asyncio.Lock()

    async def snapshot(self):
        async with self.lock:
            try:
                return (await self.store.async_load() or {}).get('controls',[])[-200:]
            except Exception:
                return []

    async def record(self,report):
        async with self.lock:
            try:
                controls=(await self.store.async_load() or {}).get('controls',[])
                identity=source_identity(report['source'])
                controls=[r for r in controls if source_identity(r['source'])!=identity]
                await self.store.async_save({'controls':(controls+[report])[-200:]})
                return True
            except Exception:
                return False


def control_library(hass):
    from .const import DOMAIN
    data=hass.data.setdefault(DOMAIN,{})
    if '__control_library' not in data:
        data['__control_library']=ControlLibrary(hass)
    return data['__control_library']
