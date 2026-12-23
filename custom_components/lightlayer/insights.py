"""Read-only planning and shared rule conditions; no HA imports or service calls."""
from __future__ import annotations

from math import isfinite
from .logic import scaled_profile
from .rules import input_matches
from .rule_conditions import additional_condition_failure

from .const import HOME_MODES as MODES, MODE_EVENT


def condition_failure(when, *, mode, profile, desired, elapsed, snapshot=None):
    if when.get('home_mode', 'any') not in ('any', mode):
        return 'home_mode'
    if when.get('period', 'any') not in ('any', profile):
        return 'profile'
    if when.get('light_state', 'any') not in ('any', 'on' if desired else 'off'):
        return 'light_state'
    if elapsed < float(when.get('cooldown', 0)):
        return 'cooldown'
    return additional_condition_failure(when, snapshot)


def fade_duration(settings, entity, desired, default=None):
    key = 'fade_in' if desired else 'fade_out'
    value = settings.get('per_light', {}).get(entity, {}).get(key, -1)
    return float(value if value >= 0 else settings.get(key, 0) if default is None else default)


def validate_tuning(tuning):
    for key, lo, hi in [('fade_in', -1, 60), ('fade_out', -1, 60),
                        ('extra_delay_ms', 0, 60000), ('brightness_scale', 1, 200),
                        ('kelvin_offset', -8000, 8000)]:
        if key not in tuning:
            continue
        v = tuning[key]
        if (isinstance(v, bool) or not isinstance(v, (int, float)) or not isfinite(v)
                or not lo <= v <= hi or (key in ('fade_in','fade_out') and -1 < v < 0)):
            raise ValueError(f'Invalid per-light {key} ({lo}–{hi})')
    if tuning.get('fade_strategy', 'auto') not in ('auto', 'native', 'hybrid', 'two_step', 'software', 'instant'):
        raise ValueError('Invalid per-light fade method')


def sequence_plan(settings, desired, *, transition=None, brightness=None, kelvin=None, states=None):
    """Estimated command timeline; never actuates a device. Native fades are estimates."""
    lights = list(settings.get('lights', []))
    relays = list(settings.get('relay_outputs', []))
    if not desired and lights and settings.get('keep_relay_power'):
        relays = []
    if not desired and settings.get('reverse_off', True):
        lights.reverse(); relays.reverse()
    r_gap = float(settings.get('relay_delay_ms', 0))/1000
    l_gap = float(settings.get('delay_ms', 0))/1000
    base = ((max(0, len(relays)-1)*r_gap + float(settings.get('relay_on_settle_ms', 500))/1000)
            if desired and lights and relays else 0)
    rows = []
    for i, entity in enumerate(lights):
        t = settings.get('per_light', {}).get(entity, {})
        start = base + i*l_gap + float(t.get('extra_delay_ms', 0))/1000
        fade = fade_duration(settings, entity, desired, transition)
        strategy = t.get('fade_strategy', 'auto')
        if strategy == 'auto': strategy = settings.get('fade_strategy', 'auto')
        if strategy == 'auto': strategy = 'native' if desired else 'hybrid'
        if strategy == 'instant': fade = 0
        state = (states or {}).get(entity)
        if state is not None and not state.get('transition', True) and strategy != 'software': fade = 0
        if state is not None and not state.get('dimmable', True): fade = 0
        if desired and strategy == 'two_step' and fade and (state is None or state.get('state') == 'off'):
            fade += float(settings.get('fade_start_delay_ms',120))/1000
        if not desired and strategy in ('hybrid','two_step') and fade: fade += .07
        b, k = scaled_profile(brightness or settings.get('day_brightness', 85), kelvin or settings.get('day_kelvin',4000), t)
        if state and state.get('kelvin_bounds'):
            low, high = state['kelvin_bounds']
            k = max(low, min(high, k))
        rows.append(dict(entity=entity, kind='light', start=round(start,3), duration=round(fade,3),
                         action='on' if desired else 'off', brightness=b if desired and (state is None or state.get('dimmable', True)) else None,
                         kelvin=k if desired and settings.get('set_color_temperature', True) and (state is None or state.get('kelvin', True)) else None,
                         method=strategy, available=state is None or state.get('state') in ('on','off')))
    end = max((x['start']+x['duration'] for x in rows), default=0)
    # The engine waits at least for the configured fade before cutting power.
    if not desired:
        end = max(end, max((i*l_gap+float(settings.get('per_light', {}).get(e,{}).get('extra_delay_ms',0))/1000+fade_duration(settings,e,False,transition) for i,e in enumerate(lights)),default=0))
    for i, entity in enumerate(relays):
        st = (states or {}).get(entity)
        rows.append(dict(entity=entity, kind='relay', start=round((0 if desired else end)+i*r_gap,3),
                         duration=0, action='on' if desired else 'off', available=st is None or st.get('state') in ('on','off')))
    return sorted(rows, key=lambda x:x['start'])


def choose_rule(rules, candidate, *, mode, profile, desired, elapsed_for, snapshot=None):
    """Physical inputs use first passing matching rule; other triggers act individually."""
    if not candidate.get('enabled', True): return None, 'disabled'
    trigger = candidate['trigger']
    if trigger['type'] == 'input':
        gesture = trigger.get('gesture','any')
        if gesture == 'any': gesture = 'toggle'
        matches = [r for r in rules if input_matches(r, trigger['source'], gesture)]
    elif trigger['type'] == 'home_mode':
        matches = [r for r in rules if r.get('enabled',True) and r['trigger']['type']=='home_mode' and r['trigger'].get('mode')==trigger.get('mode')]
    else:
        matches = [candidate]
    for r in matches:
        failure = condition_failure(r['when'],mode=mode,profile=profile,desired=desired,elapsed=elapsed_for(r['id']),snapshot=snapshot)
        if failure is None:
            return r, None
    failure = condition_failure(candidate['when'],mode=mode,profile=profile,desired=desired,elapsed=elapsed_for(candidate['id']),snapshot=snapshot)
    return None, failure or 'no_matching_rule'


def output_owners(entries):
    from .behaviors import extra_outputs
    out = {}
    for entry, zones in entries:
        for z in zones:
            for eid in set([*z.get('lights',[]), *z.get('relay_outputs',[])]) | extra_outputs(z):
                out.setdefault(eid, []).append({'entry':entry,'zone':z['key'],'name':z.get('name',z['key'])})
    return out


def static_action_targets(config):
    """Extract literal targets from action branches only; not conditions or templates."""
    found = {'entity_id': set(), 'device_id': set(), 'area_id': set()}
    if not isinstance(config, dict): return found
    def walk(node):
        if isinstance(node, list):
            for x in node: walk(x)
        elif isinstance(node, dict):
            service = node.get('action', node.get('service',''))
            domain = node.get('domain','')
            if ((isinstance(service,str) and service.split('.')[0] in ('light','switch','homeassistant'))
                    or (node.get('type') in ('turn_on','turn_off','toggle') and domain in ('light','switch'))):
                for part in (node, node.get('target',{}), node.get('data',{}), node.get('service_data',{})):
                    if not isinstance(part,dict): continue
                    for field in found:
                        val = part.get(field,[])
                        if isinstance(val,str): val = [x.strip() for x in val.split(',')]
                        if isinstance(val,list):
                            found[field].update(x for x in val if isinstance(x,str) and x and '{{' not in x and '{%' not in x)
            for key in ('sequence','parallel','choose','default','then','else','repeat'):
                if key in node: walk(node[key])
    walk(config.get('actions',config.get('action',[])))
    return found
