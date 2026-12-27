"""Validated declarative rules for one LightLayer zone.

This file deliberately has no Home Assistant dependencies and never executes
user-supplied templates, YAML, arbitrary service names, or Python expressions.
"""
from __future__ import annotations

from datetime import datetime
from graphlib import CycleError, TopologicalSorter
import math
import re
from uuid import uuid4
from .const import HOME_MODES
from .rule_conditions import normalize_conditions, threshold_entity, threshold_value

TRIGGERS = frozenset({'input', 'entity', 'numeric', 'time', 'ha_event', 'home_mode', 'media'})
LINKED_ACTIONS = frozenset({'automation', 'script', 'activate_behavior', 'cancel_behavior', 'set_home_mode', 'apply_scheme', 'room_scene', 'color_effect'})
TIMED_ACTIONS = frozenset({'slow_off', 'delayed_off'})
_EXTRA_ACTIONS = LINKED_ACTIONS | TIMED_ACTIONS | {'scene'}
ACTIONS = _EXTRA_ACTIONS | {'toggle', 'on', 'off', 'profile', 'relay_on', 'relay_off', 'brightness_step', 'color_temp_step', 'smart_hold'}
_ZONE_ACTIONS = ACTIONS - {'automation', 'script', 'scene', 'cancel_behavior', 'set_home_mode'}
GESTURES = frozenset({'any', 'toggle', 'on', 'off', 'double', 'double_auto', 'double_software', 'double_native', 'long', 'release', 'triple', 'rotate'})
PERIODS = frozenset({'any', 'day', 'evening', 'night'})
STATE_GUARDS = frozenset({'any', 'on', 'off'})


def _decimal(value, minimum, maximum, field):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not minimum <= value <= maximum:
        raise ValueError(f'{field} must be {minimum}–{maximum}')
    return value


def normalize_linked_action(action: object) -> dict:
    """Only these fixed actions and their typed arguments can be chained."""
    kind = action.get('type') if isinstance(action, dict) else None
    if not isinstance(kind, str) or kind not in _EXTRA_ACTIONS:
        raise ValueError('Unsupported additional action')
    result = {'type': kind}
    if kind == 'color_effect':
        target = action.get('effect_target')
        palette = action.get('palette')
        if not isinstance(target,str) or not re.fullmatch(r'light\.[a-z0-9_]{1,240}',target):
            raise ValueError('Select one managed bulb')
        if palette not in ('rainbow','aurora'):
            raise ValueError('Select a color palette')
        start = action.get('start_mode', 'turn_on')
        finish = action.get('finish_mode', 'restore')
        if start not in ('turn_on', 'only_on') or finish not in ('restore', 'profile', 'off', 'keep'):
            raise ValueError('Choose valid effect start and finish options')
        result.update(effect_target=target, palette=palette, start_mode=start, finish_mode=finish)
        for key,lo,hi in [('brightness_pct',1,100),('duration_seconds',5,300)]:
            if type(action.get(key)) is not int or not lo<=action[key]<=hi:
                raise ValueError(f'{key} must be {lo}–{hi}')
            result[key] = action[key]
    elif kind in ('automation', 'script', 'scene'):
        field = f'{kind}_entity'
        entity_id = action.get(field)
        if not isinstance(entity_id, str) or len(entity_id) > 255 or not re.fullmatch(rf'{kind}\.[a-z0-9_]+', entity_id):
            raise ValueError(f'Select a Home Assistant {kind}')
        result[field] = entity_id
        if kind == 'automation':
            skip = action.get('skip_condition', False)
            if type(skip) is not bool:
                raise ValueError('Skip conditions must be true or false')
            result['skip_condition'] = skip
    elif kind in TIMED_ACTIONS:
        result['duration_seconds'] = _decimal(action.get('duration_seconds', 300), 5, 3600, 'OFF duration')
    elif kind == 'set_home_mode':
        if action.get('home_mode') not in HOME_MODES:
            raise ValueError('Select a home mode')
        result['home_mode'] = action['home_mode']
    else:
        field = 'room_scene_id' if kind == 'room_scene' else 'scheme_id' if kind == 'apply_scheme' else 'behavior_id'
        target = action.get(field)
        if not isinstance(target, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,60}', target):
            raise ValueError(f'Choose a valid {field}')
        if kind == 'activate_behavior' and target == '__timed_off__':
            raise ValueError('Use Slow OFF or Delayed OFF to start a timed effect')
        result[field] = target
    return result


def _check_action_list(actions, trigger, input_entities):
    if sum(a['type'] in _ZONE_ACTIONS for a in actions) > 1:
        raise ValueError('Choose only one lighting action per rule')
    targets = set()
    for action in actions:
        kind = action['type']
        if kind == 'set_home_mode':
            if trigger['type'] == 'home_mode':
                raise ValueError('A home mode rule cannot change the home mode')
            key = ('mode',)
        elif kind in ('activate_behavior', 'cancel_behavior'):
            key = ('behavior', action['behavior_id'])
        elif kind in TIMED_ACTIONS:
            key = ('behavior', '__timed_off__')
        elif kind in ('automation', 'script', 'scene'):
            entity_id = action[f'{kind}_entity']
            if trigger.get('entity_id') == entity_id or input_entities.get(trigger.get('source')) == entity_id:
                raise ValueError('An action cannot trigger its own rule')
            key = ('entity', entity_id)
        else:
            continue
        if key in targets:
            raise ValueError('Do not target the same action twice in one rule')
        targets.add(key)


def validate_action_references(zone: dict, scheme_ids=None) -> None:
    """Resolve local references after the complete zone and schemes are available."""
    behavior_ids = {b['id'] for b in zone.get('behaviors', []) if b['type'] in ('wake_up', 'while')}
    schemes = None if scheme_ids is None else set(scheme_ids)
    for rule in zone.get('rules', []):
        if zone.get('standalone'):
            when = rule.get('when', {})
            if (rule['trigger']['type'] != 'input' or when.get('light_state', 'any') != 'any'
                    or when.get('period', 'any') != 'any'):
                raise ValueError('Standalone controls require an input without lighting conditions')
        for action in (rule['action'], *rule.get('extra_actions', [])):
            kind = action['type']
            if zone.get('standalone') and kind not in ('automation', 'script', 'set_home_mode'):
                raise ValueError('Standalone controls support automations, scripts and home mode only')
            if kind in ('activate_behavior', 'cancel_behavior'):
                target = action['behavior_id']
                if kind == 'cancel_behavior' and target == '__timed_off__':
                    continue
                if target not in behavior_ids:
                    raise ValueError('Select a Wake up or While behavior in this zone')
            elif kind == 'color_effect' and action['effect_target'] not in zone.get('lights',[]):
                raise ValueError('Choose a bulb assigned to this managed light')
            elif kind == 'apply_scheme' and schemes is not None and action['scheme_id'] not in schemes:
                raise ValueError('Selected lighting scheme no longer exists')


def validate_action_cycles(zones) -> None:
    """Reject indirect HA action loops even when their edges span several zones."""
    graph = TopologicalSorter()
    for zone in zones:
        entities = {_source_id(s): s.get('entity_id') for s in zone.get('sources', [])}
        for rule in zone.get('rules', []):
            trigger = rule['trigger']
            source = (trigger.get('entity_id') or entities.get(trigger.get('source'))
                      or ('@mode' if trigger['type'] == 'home_mode' else None))
            if not source or not rule.get('enabled', True):
                continue
            for action in (rule['action'], *rule.get('extra_actions', [])):
                kind = action['type']
                if kind in ('automation', 'script'):
                    graph.add(action[f'{kind}_entity'], source)
                elif kind == 'set_home_mode':
                    graph.add('@mode', source)
    try:
        graph.prepare()
    except CycleError as error:
        raise ValueError('Home Assistant actions would trigger one another') from error


def normalize_rules(raw: object, sources: list[dict], relays: list[str], *, local: bool = True) -> list[dict]:
    if not isinstance(raw, list) or len(raw) > 40:
        raise ValueError('Rules must be a list of at most 40 items')
    # Imported here to remain independent of HA packages.
    from_source_identity = _source_id
    valid_sources = {from_source_identity(s): s.get('entity_id') for s in sources}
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
        if tt == 'media':
            player = trigger.get('entity_id', '')
            source = trigger.get('media_source', '')
            playback = trigger.get('playback', 'playing')
            restore = trigger.get('restore', False)
            if (local or not isinstance(player, str) or len(player) > 255
                    or player and not re.fullmatch(r'media_player[.][a-z0-9_]+', player)
                    or not isinstance(source, str) or len(source) > 120
                    or playback not in ('playing', 'paused', 'idle', 'off')
                    or type(restore) is not bool):
                raise ValueError('Invalid playback trigger')
            t.update(entity_id=player, media_source=source.strip(), playback=playback,
                     debounce=_decimal(trigger.get('debounce', 1), 0, 60, 'Playback delay'),
                     restore=restore)
        elif tt == 'input':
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
                limit = trigger.get('threshold', 10)
                t['threshold'] = limit if threshold_entity(limit) else _decimal(limit, -1000000, 1000000, 'Threshold')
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
        if tt == 'media' and at in ('scene', 'relay_on', 'relay_off') and t['restore']:
            raise ValueError('Only managed light actions support playback restoration')
        if not isinstance(at, str) or at not in ACTIONS or (not local and at in LINKED_ACTIONS | TIMED_ACTIONS | {'smart_hold'}):
            raise ValueError('Unsupported rule action')
        extras = item.get('extra_actions', [])
        execution = item.get('execution_mode', 'parallel')
        if not isinstance(extras, list) or len(extras) > 8 or (extras and not local):
            raise ValueError('Only local rules support up to eight additional actions')
        if execution not in ('parallel', 'sequential'):
            raise ValueError('Choose parallel or sequential execution')
        if extras and not action.get('type'):
            raise ValueError('Choose a primary action')
        extras = [normalize_linked_action(extra) for extra in extras]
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
        if at in _EXTRA_ACTIONS:
            a = normalize_linked_action(action)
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
        if extras or at in LINKED_ACTIONS:
            _check_action_list([a, *extras], t, valid_sources)
        rule = {'id': rid, 'name': name.strip(), 'enabled': enabled,
                'trigger': t, 'when': guards, 'action': a}
        if type(item.get('expose_switch', False)) is not bool:
            raise ValueError('Invalid behavior switch flag')
        if item.get('expose_switch'):
            rule['expose_switch'] = True
        if extras:
            rule.update(extra_actions=extras, execution_mode=execution)
        result.append(rule)
    return result


def _source_id(source: dict) -> str:
    from .discovery import source_identity
    return source_identity(source)


def input_matches(rule: dict, signature: str, gesture: str) -> bool:
    t = rule['trigger']
    return (rule.get('enabled', True) and t['type'] == 'input'
            and t.get('source') == signature and t.get('gesture', 'any') in ('any', gesture))


def entity_matches(trigger: dict, before: str, after: str, states=None) -> bool:
    if before in ('unknown', 'unavailable', None) or after in ('unknown', 'unavailable', None):
        return False
    if before == after:
        return False
    if trigger['type'] == 'entity':
        return after == trigger['to']
    try:
        old, new = float(before), float(after)
    except (ValueError, TypeError, OverflowError):
        return False
    threshold = threshold_value(trigger['threshold'], states)
    if threshold is None or not math.isfinite(old) or not math.isfinite(new):
        return False
    if trigger['compare'] == 'below':
        return old >= threshold and new < threshold
    return old <= threshold and new > threshold


def time_matches(trigger: dict, now: datetime) -> bool:
    return trigger.get('type') == 'time' and trigger.get('at') == now.strftime('%H:%M')
