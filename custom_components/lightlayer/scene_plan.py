"""Validate and resolve explicit scene targets without calling HA services."""
import re

from .light_capabilities import kelvin_bounds
from .logic import clamp, scaled_profile

IDLE = '—'
RGB_MODES = {'rgb', 'rgbw', 'rgbww', 'xy', 'hs'}


def check(condition):
    if not condition:
        raise ValueError('Invalid scene target or automation settings')


def setting(raw):
    check(isinstance(raw, dict))
    mode = raw.get('mode', 'white')
    check(mode in ('off', 'white', 'rgb', 'effect', 'profile', 'keep', 'on'))
    b, k, fade = raw.get('brightness', 100), raw.get('kelvin', 3000), raw.get('fade', 1)
    check(type(b) is int and 1 <= b <= 100 and type(k) is int and 1800 <= k <= 10000)
    check(type(fade) in (float, int) and 0 <= fade <= 300)
    result = dict(mode=mode, brightness=b, kelvin=k, fade=fade)
    if raw.get('captured') is True:
        result['captured'] = True
    if mode == 'rgb':
        rgb = raw.get('rgb')
        check(isinstance(rgb, str) and re.fullmatch('#[0-9a-fA-F]{6}', rgb))
        result['rgb'] = rgb
    if mode == 'effect':
        effect = raw.get('effect')
        check(isinstance(effect, str) and 0 < len(effect) <= 128)
        result['effect'] = effect
    return result


def normalize(raw, zones):
    known = {z['key']: z for z in zones}
    targets = raw['targets']
    scope = raw.get('scope','custom')
    priority = raw.get('priority',50)
    check(type(priority) is int and 0 <= priority <= 100)
    if isinstance(scope, list):
        check(0 < len(scope) <= 120)
        for token in scope:
            check(isinstance(token, str) and (
                re.fullmatch('area:[a-z0-9_]{1,128}', token)
                or token.startswith('light:') and token[6:] in known))
        scope = list(dict.fromkeys(scope))
    else:
        check(isinstance(scope,str) and (scope in ('custom','all') or re.fullmatch('area:[a-z0-9_]+',scope)))
    check(isinstance(targets, dict) and (targets or scope!='custom') and targets.keys() <= known.keys())
    default = setting(raw.get('default',dict(mode='white',brightness=60)))
    result = {}
    for key, row in targets.items():
        check(isinstance(row, dict))
        bulbs = row.get('outputs', {})
        check(isinstance(bulbs, dict) and bulbs.keys() <= set(known[key].get('lights', [])))
        result[key] = dict(setting(row), outputs={eid: setting(v) for eid, v in bulbs.items()})
    mode, end = raw.get('duration_mode','once'), raw.get('finish','restore')
    check(mode in ('once','next','timer','hold') and end in ('restore','profile','off','release'))
    expose = raw.get('expose_switch', False)
    check(isinstance(expose, bool) and (not expose or mode != 'once'))
    seconds = raw.get('seconds', 900)
    check(type(seconds) is int and 1 <= seconds <= 86400)
    source_mode = raw.get('source_mode','edge')
    check(source_mode in ('edge','follow','restore'))
    source, match = raw.get('source',''), raw.get('match','on')
    check(isinstance(source,str) and (not source or re.fullmatch('[a-z0-9_]+[.][a-z0-9_]+',source)))
    check(isinstance(match,str) and 0 < len(match.strip()) <= 255 and match not in ('unknown','unavailable'))
    check(not source or mode != 'once')
    for key in targets:
        check(not source or source not in (*known[key].get('lights',[]), *known[key].get('relay_outputs',[])))
    hooks = {}
    for field in ('on_start','on_end'):
        value = raw.get(field,'')
        check(isinstance(value,str) and (not value or re.fullmatch('automation[.][a-z0-9_]+',value)))
        hooks[field] = value
    check(raw.get('name','').strip() not in (IDLE,'unknown','unavailable'))
    return dict(targets=result, scope=scope, priority=priority, default=default, duration_mode=mode, finish=end, seconds=seconds,
                source=source, match=match.strip(), source_mode=source_mode, expose_switch=expose, **hooks)


def snapshot(zone, eid):
    state = zone.hass.states.get(eid)
    if not state or state.state not in ('on','off'):
        return None
    attrs = state.attributes
    row = dict(brightness=0 if state.state=='off' else max(1, round((attrs.get('brightness') or 255)*100/255)),
               kelvin=attrs.get('color_temp_kelvin') or 3000, raw=True, fade=1)
    if attrs.get('effect') in (attrs.get('effect_list') or []) and attrs.get('effect'):
        row['effect'] = attrs['effect']
    elif attrs.get('color_mode') in RGB_MODES and attrs.get('rgb_color'):
        row['rgb_color'] = list(attrs['rgb_color'])
    elif not attrs.get('color_temp_kelvin'):
        row['no_white'] = True
    return row


def plan(zone, target):
    outputs, rows = {}, []
    for eid in zone._lights:
        row = target.get('outputs',{}).get(eid,target)
        mode = row['mode']
        if mode == 'keep':
            continue
        state = zone.hass.states.get(eid)
        attrs = state.attributes if state else {}
        b, k = row['brightness'], row['kelvin']
        if mode == 'profile':
            profile = zone._schedule_values()
            b, k = profile.brightness, profile.kelvin
        dim, temp, _ = zone._capabilities(eid)
        value = dict(brightness=0 if mode=='off' else b, kelvin=k, fade=row['fade'],
                     no_white=mode not in ('white','profile'))
        if mode=='profile' and profile.rgb and RGB_MODES.intersection(attrs.get('supported_color_modes') or []):
            value['rgb_color'] = list(profile.rgb)
        if mode=='rgb' and RGB_MODES.intersection(attrs.get('supported_color_modes') or []):
            value['rgb_color'] = list(bytes.fromhex(row['rgb'][1:]))
        if mode=='effect' and row['effect'] in (attrs.get('effect_list') or []):
            value['effect'] = row['effect']
        outputs[eid] = value
        if row.get('captured'):
            value['raw'] = True
        else:
            b, k = scaled_profile(b,k,zone._settings.get('per_light',{}).get(eid,{}))
        rows.append(dict(entity=eid,available=bool(state and state.state in ('on','off')),
                         brightness=0 if mode=='off' else b if dim else None,
                         kelvin=int(clamp(k,*kelvin_bounds(state))) if mode in ('white','profile') and temp else None,
                         rgb=value.get('rgb_color'),effect=value.get('effect'),fade=value['fade']))
    relays = ([r['relay'] for r in zone._branches if not r['lights']]
              if getattr(zone, '_branches', None) else ([] if zone._lights else zone._relay_outputs))
    if relays and target['mode']!='keep':
        for eid in relays:
            state = zone.hass.states.get(eid)
            outputs[eid] = dict(brightness=0 if target['mode']=='off' else 100,kelvin=3000,fade=0)
            rows.append(dict(entity=eid,available=bool(state and state.state in ('on','off')),
                             brightness=outputs[eid]['brightness']))
    return outputs, rows


def send(zone, outputs):
    if not outputs:
        return
    first = next((v for v in outputs.values() if v['brightness']),None)
    partial = any(e not in outputs for e in zone._lights)
    zone._set_desired(bool(first or partial), reason='scene', scene_outputs=outputs,
                      transition=max(v['fade'] for v in outputs.values()),
                      brightness_pct=first['brightness'] if first else None,
                      kelvin=first['kelvin'] if first else None, apply_color_temperature=True)
