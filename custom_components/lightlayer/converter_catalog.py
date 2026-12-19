"""Build-time converter capabilities and local advertised actions, not learned recipes."""
from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
import json
import logging
from pathlib import Path
import re

from .const import DOMAIN
from .discovery import gesture_source_key
from .logic import action_intent
from .switch_catalog import standard_pattern

_LOGGER = logging.getLogger(__name__)
CATALOG_PATH = Path(__file__).with_name('converter_catalog.json')
ACTION = re.compile(r'[A-Za-z0-9_-]{1,48}\Z')
VERSION = re.compile(r'\d{1,8}\.\d{1,8}\.\d{1,8}\Z')


def text_field(value):
    return value if isinstance(value, str) and 0 < len(value) <= 120 and value.isprintable() else ''


def action_values(value):
    if not isinstance(value, list):
        return []
    return sorted({v for v in value[:2048] if isinstance(v,str) and ACTION.fullmatch(v)})


MODE_KINDS = frozenset(('detach','partial','smart_bulb','scene','procedure'))
MODE_PROPERTY = re.compile(r'[A-Za-z0-9_-]{1,80}(?:\.[A-Za-z0-9_-]{1,80}){0,3}\Z')


def _mode_values(values):
    if not isinstance(values,list) or len(values)>64:
        return []
    converted=[]
    for v in values:
        if type(v) is bool:
            converted.append(str(v).lower())
        elif isinstance(v,str) and text_field(v):
            converted.append(v)
        elif type(v) is int:
            converted.append(str(v))
        else:
            return []
    return sorted(set(converted))


def _valid_mode(row):
    return (isinstance(row,dict) and set(row)=={'property','kind','values','detached_values','conditional'}
            and isinstance(row['property'],str) and MODE_PROPERTY.fullmatch(row['property'])
            and isinstance(row['kind'],str) and row['kind'] in MODE_KINDS
            and type(row['conditional']) is bool
            and bool(row['values']) and _mode_values(row['values'])==row['values']
            and bool(row['detached_values']) and _mode_values(row['detached_values'])==row['detached_values']
            and set(row['detached_values'])<=set(row['values']))


def exposed_relay_modes(exposes):
    """Classify explicit published converter settings; never read/write a setting.
    Scene and partial modes, and procedures requiring physical interaction, are
    distinct from direct decoupling. Values are display strings, not payloads.
    """
    if not isinstance(exposes,list):
        return []
    outputs=any(isinstance(e,dict) and e.get('type') in ('switch','light') for e in exposes[:2048])
    work=[(e,'') for e in exposes[:2048]]
    rows={}
    for _ in range(4096):
        if not work:
            break
        item,parent=work.pop()
        if not isinstance(item,dict):
            continue
        prop=item.get('property')
        path=f'{parent}.{prop}' if parent else prop
        path=path if isinstance(prop,str) and MODE_PROPERTY.fullmatch(path or '') else ''
        name=item.get('name') or prop or ''
        name=name.lower() if isinstance(name,str) else ''
        typ=item.get('type')
        access=item.get('access')
        if path and type(access) is int and access&2:
            raw=item.get('values') if typ=='enum' else [item.get('value_on'),item.get('value_off')] if typ=='binary' else []
            values=_mode_values(raw)
            lower={v.lower() for v in values}
            def add(kind,selected):
                if not selected:
                    return
                key=(path,kind)
                old=rows.get(key,{})
                rows[key]={'property':path,'kind':kind,'values':sorted(set(values+old.get('values',[]))),
                           'detached_values':sorted(set(selected+old.get('detached_values',[]))),'conditional':False}
            add('detach',[v for v in values if v.lower() in ('decoupled','detached') or
                          (v.lower()=='wireless' and any(x.startswith('control_relay') for x in lower))])
            add('partial',[v for v in values if re.fullmatch(r'(?:only_(?:short|long)_press|up|down)_decoupled',v.lower())])
            add('smart_bulb',[v for v in values if v.lower()=='smart bulb mode'])
            if typ=='binary' and values and (re.fullmatch(r'detach_relay_(?:mode|outlet[1-9][0-9]*)',name) or
                    re.fullmatch(r'switch_mode(?:_[a-z0-9]+)?',name) and 'decoupled from the relay' in str(item.get('description','')).lower()):
                add('detach',_mode_values([item.get('value_on')]))
            if typ=='binary' and values and name=='couple_decouple':
                add('procedure',_mode_values([item.get('value_on')]))
            if outputs and typ=='enum' and re.fullmatch(r'switch_mode(?:_[a-z0-9]+)?',name) and {'switch','scene'}<=lower:
                add('scene',[v for v in values if v.lower()=='scene'])
        if isinstance(item.get('features'),list):
            nested=path if typ=='composite' and path else parent
            work.extend((x,nested) for x in item['features'][:256])
    return [r for _,r in sorted(rows.items()) if _valid_mode(r)][:256]


def read_converter_catalog(path=CATALOG_PATH):
    with Path(path).open('rb') as f:
        raw = f.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError('Converter catalog exceeds size limit')
    data = json.loads(raw)
    if (not isinstance(data,dict) or data.get('schema_version') != 2
            or not VERSION.fullmatch(str(data.get('converter_version','')))
            or type(data.get('definitions_examined')) is not int
            or type(data.get('definition_failures')) is not int
            or not 0 <= data['definition_failures'] <= data['definitions_examined'] <= 20_000
            or type(data.get('relay_mode_definitions')) is not int
            or type(data.get('conditional_definitions')) is not int
            or not 0 <= data['conditional_definitions'] <= data['relay_mode_definitions'] <= data['definitions_examined']
            or not isinstance(data.get('models'),list) or len(data['models']) > 10_000):
        raise ValueError('Invalid converter catalog')
    models = {}
    for model in data['models']:
        if (not isinstance(model,dict) or set(model) != {'vendor','model','actions','variants','relay_modes','relay_mode_variants'}
                or not text_field(model['vendor']) or not text_field(model['model'])
                or action_values(model['actions']) != model['actions']
                or not isinstance(model['relay_modes'],list) or len(model['relay_modes'])>256
                or any(not _valid_mode(r) for r in model['relay_modes'])
                or len({(r['property'],r['kind']) for r in model['relay_modes']})!=len(model['relay_modes'])
                or not (model['actions'] or model['relay_modes'])
                or type(model['variants']) is not int or not 1 <= model['variants'] <= 100
                or type(model['relay_mode_variants']) is not int or not 0 <= model['relay_mode_variants'] <= model['variants']
                or bool(model['relay_mode_variants'])!=bool(model['relay_modes'])):
            raise ValueError('Invalid converter model')
        key = (model['vendor'].casefold(),model['model'].casefold())
        if key in models:
            # Distinct spellings of a model are kept for browsing but never guessed
            # as a unique identity in a device lookup.
            models[key] = None
        else:
            models[key] = model
    if not isinstance(data.get('firmware_rules'),list) or len(data['firmware_rules']) > 100:
        raise ValueError('Invalid firmware rules')
    for rule in data['firmware_rules']:
        if not isinstance(rule,dict) or set(rule) != {'vendor','model','model_id','minimum','actions_before','actions_from'}:
            raise ValueError('Invalid firmware rule')
        model = models.get((str(rule['vendor']).casefold(),str(rule['model']).casefold()))
        if (not model or not text_field(rule['model_id']) or not VERSION.fullmatch(str(rule['minimum']))
                or any(action_values(rule[k]) != rule[k] or not set(rule[k]) <= set(model['actions'])
                       for k in ('actions_before','actions_from'))):
            raise ValueError('Invalid firmware rule actions')
    return data


async def converter_catalog(hass):
    cache = hass.data.setdefault(DOMAIN,{})
    key = '__converter_catalog'
    if key not in cache:
        try:
            cache[key] = {**await hass.async_add_executor_job(read_converter_catalog),'available':True}
        except Exception:
            _LOGGER.warning('Cannot load converter capability catalog',exc_info=True)
            cache[key] = {'schema_version':2,'available':False,'models':[],'firmware_rules':[]}
    return cache[key]


def exposed_actions(exposes):
    """Only explicit read-only/published action enums in a local converter definition."""
    if not isinstance(exposes,list):
        return None
    work = list(exposes[:2048])
    actions = set()
    seen = False
    for _ in range(4096):
        if not work:
            break
        item = work.pop()
        if not isinstance(item,dict):
            continue
        if (item.get('type')=='enum' and item.get('property')=='action'
                and type(item.get('access')) is int and item['access'] & 1
                and isinstance(item.get('values'),list)):
            seen = True
            actions.update(action_values(item['values']))
        if isinstance(item.get('features'),list):
            work.extend(item['features'][:256])
    return sorted(actions)[:2048] if seen else None


def local_converter_profile(device):
    definition = device.get('definition')
    if device.get('supported') is not True or device.get('disabled') is True or not isinstance(definition,dict):
        return None
    vendor, model = text_field(definition.get('vendor')),text_field(definition.get('model'))
    if not vendor or not model:
        return None
    actions = exposed_actions(definition.get('exposes'))
    profile = {'vendor':vendor,'model':model,'model_id':text_field(device.get('model_id')),
            'firmware':text_field(device.get('software_build_id')),
            'source':text_field(definition.get('source')) or 'unknown',
            'actions':actions if actions is not None else [], 'action_enum':actions is not None,
            'relay_modes':exposed_relay_modes(definition.get('exposes'))}
    from .aqara_t2 import is_t2, settings_exposes
    if is_t2(profile):
        profile['t2_settings'] = settings_exposes(definition.get('exposes'))
    return profile


def catalog_for_device(catalog, identity, local=None):
    """Prefer a real bridge definition identity; offline model matches are only hints."""
    identity = identity or {}
    vendor = (local or {}).get('vendor') or identity.get('manufacturer','')
    names = [(local or {}).get('model')] if local else [identity.get('model_id'),identity.get('model')]
    if not isinstance(vendor,str) or not vendor:
        return None
    for name in names:
        if not isinstance(name,str) or not name:
            continue
        found = [m for m in catalog.get('models',[]) if m['vendor'].casefold()==vendor.casefold() and m['model'].casefold()==name.casefold()]
        if len(found)==1:
            model=found[0]
            rules=[r for r in catalog.get('firmware_rules',[]) if r['vendor']==model['vendor'] and r['model']==model['model']]
            return {**model,'firmware_rules':rules,'converter_version':catalog.get('converter_version','')}
    return None


def advertised_recipes(info):
    """Propose only exact locally advertised ordinary/double gestures per endpoint.

    These are draft input choices, not persisted recipes or learning evidence.
    Prefer the raw action stream for a complete channel unless all its actions
    have matching HA device triggers. No guessed topic, hold/release or unknown
    action is used as a toggle.
    """
    local = info.get('converter_device')
    topic = info.get('mqtt_topic')
    if not local or not local.get('action_enum') or not topic:
        return []
    groups = defaultdict(list)
    for a in local['actions']:
        normalized = standard_pattern(a)
        if not normalized:
            continue
        tokens = set(normalized.split('_'))
        intent = action_intent(a)
        if intent not in ('toggle','on','off','double') or not tokens & {'single','click','toggle','on','off','double','dbl','2click'} or tokens & {'open','close'}:
            continue
        source = {'kind':'z2m_action','topic':topic,'subtype':a}
        groups[gesture_source_key(source)].append(source)
    mqtt = {s.get('subtype'):s for s in info.get('sources',[]) if s.get('kind')=='mqtt_device' and s.get('device_id')==info.get('id')}
    recipes=[]
    for group in groups.values():
        actions=[s['subtype'] for s in group]
        if len(actions)>16 or not any(action_intent(a) in ('toggle','on','off') for a in actions):
            continue
        sources = [mqtt[a] for a in actions] if all(a in mqtt for a in actions) else group
        # Explicit detection mode is only a converter declaration, never measured timing.
        mode='native' if any(action_intent(a)=='double' for a in actions) else 'single'
        key=sha256(json.dumps(sources,sort_keys=True).encode()).hexdigest()[:20]
        recipes.append({'id':key,'sources':sources,'gesture':mode,'actions':actions})
    return sorted(recipes,key=lambda p:p['actions'])
