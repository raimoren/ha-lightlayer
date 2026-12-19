"""Validated declarative rules for one LightLayer zone.

This file deliberately has no Home Assistant dependencies and never executes
user-supplied templates, YAML, arbitrary service names, or Python expressions.
"""
from __future__ import annotations

from datetime import datetime
import re
from uuid import uuid4
from .const import HOME_MODES
from .rule_conditions import normalize_conditions

TRIGGERS = frozenset({'input', 'entity', 'numeric', 'time', 'ha_event', 'home_mode'})
ACTIONS = frozenset({'toggle', 'on', 'off', 'profile', 'scene', 'relay_on', 'relay_off', 'slow_off', 'delayed_off', 'brightness_step', 'color_temp_step', 'smart_hold'})
GESTURES = frozenset({'any', 'toggle', 'on', 'off', 'double', 'double_auto', 'double_software', 'double_native', 'long', 'release', 'triple', 'rotate'})
PERIODS = frozenset({'any', 'day', 'evening', 'night'})
STATE_GUARDS = frozenset({'any', 'on', 'off'})


def _decimal(value, minimum, maximum, field):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not minimum <= value <= maximum:
        raise ValueError(f'{field} must be {minimum}–{maximum}')
    return value


def normalize_rules(raw: object, sources: list[dict], relays: list[str], *, local: bool = True) -> list[dict]:
    if not isinstance(raw, list) or len(raw) > 40:
        raise ValueError('Rules must be a list of at most 40 items')
    # Imported here to remain independent of HA packages.
    from_source_identity = _source_id
    valid_sources = {from_source_identity(s) for s in sources}
    result = []
    seen_ids = set()
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError('Each rule must be an object')
        rid = item.get('id') or 'r_' + uuid4().hex[:12]
        if not isinstance(rid, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,60}', rid) or rid in seen_ids:
            raise ValueError('Rule IDs must be unique')
        seen_ids.add(rid)
        name = item.get('name', 'New rule')
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 90:
            raise ValueError('Give every rule a name (up to 90 characters)')
        trigger = item.get('trigger') or {}
        action = item.get('action') or {}
        when = item.get('when') or {}
        if not all(isinstance(x, dict) for x in (trigger, action, when)):
            raise ValueError('Rule trigger, conditions and action must be objects')
        tt = trigger.get('type')
        if tt not in TRIGGERS:
            raise ValueError('Unsupported rule trigger type')
        t = {'type': tt}
        if tt == 'input':
            signature = trigger.get('source')
            if not isinstance(signature, str) or signature not in valid_sources:
                raise ValueError('Choose a learned input for this rule')
            gesture = trigger.get('gesture', 'any')
            if gesture not in GESTURES or (not local and gesture in ('double_auto', 'double_software', 'double_native')):
                raise ValueError('Invalid input gesture')
            t.update(source=signature, gesture=gesture)
        elif tt in ('entity', 'numeric'):
            eid = trigger.get('entity_id', '')
            if not isinstance(eid, str) or not re.fullmatch(r'[a-z_]+\.[a-z0-9_]+', eid):
                raise ValueError('Choose a valid Home Assistant entity')
            t['entity_id'] = eid
            if tt == 'entity':
                target = trigger.get('to', 'on')
                if not isinstance(target, str) or not target.strip() or len(target) > 255 or target in ('unknown', 'unavailable'):
                    raise ValueError('State trigger requires a valid target state')
                t['to'] = target
            else:
                compare = trigger.get('compare', 'below')
                if compare not in ('below', 'above'):
                    raise ValueError('Numeric trigger must be above or below')
                t['compare'] = compare
                t['threshold'] = _decimal(trigger.get('threshold', 10), -1000000, 1000000, 'Threshold')
        elif tt == 'time':
            stamp = trigger.get('at', '07:00')
            if not isinstance(stamp, str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', stamp):
                raise ValueError('Select a valid local HH:MM time')
            t['at'] = stamp
        elif tt == 'home_mode':
            if trigger.get('mode') not in HOME_MODES:
                raise ValueError('Choose a home mode')
            t['mode'] = trigger['mode']
        else:
            event_type = trigger.get('event_type', '')
            if (not isinstance(event_type, str)
                    or not re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_]{2,90}', event_type)
                    or event_type in ('state_changed', 'call_service', 'homeassistant_start', 'lightlayer_mode_changed')):
                raise ValueError('Enter a safe custom event name')
            t['event_type'] = event_type
            key = trigger.get('field', '')
            val = trigger.get('equals', '')
            if key:
                if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,60}', key):
                    raise ValueError('Invalid event field name')
                if not isinstance(val, str) or len(val) > 120:
                    raise ValueError('Invalid event field value')
                t.update(field=key, equals=val)
        at = action.get('type', 'toggle')
        if at not in ACTIONS or (not local and at in ('slow_off', 'delayed_off', 'smart_hold')):
            raise ValueError('Unsupported rule action')
        a = {'type': at}
        if at == 'smart_hold':
            from .control_capabilities import control_matches, source_supports_gesture
            release = action.get('release_source')
            source_map = {_source_id(src):src for src in sources}
            start = t.get('source')
            if tt != 'input' or t.get('gesture') != 'long' or not isinstance(release,str) or release not in source_map or not control_matches(source_map[start], source_map[release]) or not source_supports_gesture(source_map[start],'hold') or not source_supports_gesture(source_map[release],'release'):
                raise ValueError('Smart hold requires a hold and release from the same control')
            if source_map[start]['kind'] == 'entity' or source_map[start].get('remote_role','').endswith(('_up','_down')):
                raise ValueError('This input cannot provide native hold and release')
            duration = _decimal(action.get('duration_seconds', 5), 2, 15, 'Dimming duration')
            minimum = _decimal(action.get('minimum_pct', 5), 1, 30, 'Minimum brightness')
            off = action.get('off_at_minimum', True)
            if type(off) is not bool:
                raise ValueError('Turn off at minimum must be true or false')
            a.update(release_source=release,duration_seconds=duration,minimum_pct=minimum,off_at_minimum=off)
            if 'direction' in action:
                if action['direction'] not in ('state', 'alternate', 'state_full_range'):
                    raise ValueError('Invalid smart hold direction')
                a['direction'] = action['direction']
        if at == 'brightness_step':
            step = _decimal(action.get('step_pct', 5), -100, 100, 'Brightness step')
            if not step:
                raise ValueError('Brightness step cannot be zero')
            if 'direction' in action:
                if action['direction'] not in ('increase', 'decrease', 'alternate'):
                    raise ValueError('Invalid brightness direction')
                a['direction'] = action['direction']
                step = abs(step)
            a['step_pct'] = step
        if at == 'color_temp_step':
            step = _decimal(action.get('step_kelvin', 200), -2000, 2000, 'Temperature step')
            if not step:
                raise ValueError('Temperature step cannot be zero')
            a['step_kelvin'] = step
        if at in ('slow_off', 'delayed_off'):
            a['duration_seconds'] = _decimal(action.get('duration_seconds', 300), 5, 3600, 'OFF duration')
        if at in ('on', 'profile', 'toggle', 'off'):
            pct = action.get('brightness_pct', 0)
            kelvin = action.get('kelvin', 0)
            transition = action.get('transition', -1)
            _decimal(pct, 0, 100, 'Brightness')
            _decimal(kelvin, 0, 10000, 'Temperature')
            _decimal(transition, -1, 60, 'Fade duration')
            if kelvin and kelvin < 1800:
                raise ValueError('Temperature must be at least 1800 K')
            a.update(brightness_pct=pct, kelvin=kelvin, transition=transition)
            if at == 'profile':
                prof = action.get('profile', 'night')
                if prof not in PERIODS - {'any'}:
                    raise ValueError('Invalid lighting profile')
                a['profile'] = prof
        if at == 'scene':
            eid = action.get('scene_entity', '')
            if not isinstance(eid, str) or not re.fullmatch(r'scene\.[a-z0-9_]+', eid):
                raise ValueError('Select a Home Assistant scene')
            a['scene_entity'] = eid
        if at in ('relay_on', 'relay_off'):
            eid = action.get('relay_entity', '')
            if eid not in relays:
                raise ValueError('Rule relay must be assigned as an output of the zone')
            a['relay_entity'] = eid
        period = when.get('period', 'any')
        if 'zone_state' in when:
            raise ValueError('Old rule state condition: convert configuration to v4 first')
        state = when.get('light_state', 'any')
        if period not in PERIODS or state not in STATE_GUARDS:
            raise ValueError('Invalid rule condition')
        mode = when.get('home_mode', 'any')
        if mode not in ('any', *HOME_MODES):
            raise ValueError('Invalid home mode condition')
        cooldown = _decimal(when.get('cooldown', 0), 0, 3600, 'Rule cooldown')
        extra_mode = when.get('condition_mode', 'all')
        extra_conditions = normalize_conditions(when.get('conditions', []), extra_mode)
        guards = {'period': period, 'light_state': state, 'cooldown': cooldown, 'home_mode': mode}
        if extra_conditions:
            guards.update(conditions=extra_conditions, condition_mode=extra_mode)
        enabled = item.get('enabled', True)
        if type(enabled) is not bool:
            raise ValueError('Behavior enabled must be true or false')
        result.append({'id': rid, 'name': name.strip(), 'enabled': enabled,
                       'trigger': t, 'when': guards,
                       'action': a})
    return result


def _source_id(source: dict) -> str:
    from .discovery import source_identity
    return source_identity(source)


def input_matches(rule: dict, signature: str, gesture: str) -> bool:
    t = rule['trigger']
    return (rule.get('enabled', True) and t['type'] == 'input'
            and t.get('source') == signature and t.get('gesture', 'any') in ('any', gesture))


def entity_matches(trigger: dict, before: str, after: str) -> bool:
    if before in ('unknown', 'unavailable', None) or after in ('unknown', 'unavailable', None):
        return False
    if before == after:
        return False
    if trigger['type'] == 'entity':
        return after == trigger['to']
    try:
        old, new, threshold = float(before), float(after), float(trigger['threshold'])
    except (ValueError, TypeError):
        return False
    if trigger['compare'] == 'below':
        return old >= threshold and new < threshold
    return old <= threshold and new > threshold


def time_matches(trigger: dict, now: datetime) -> bool:
    return trigger.get('type') == 'time' and trigger.get('at') == now.strftime('%H:%M')
