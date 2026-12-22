"""Plan an explicit replacement of one linked physical input by a saved recipe.

The caller resolves and verifies the device and recipe against current HA data.
No hardware setting or zone-wide timing is written here.
"""
from copy import deepcopy

from .discovery import gesture_source_key, source_identity
from .logic import action_intent
from .recipe_links import mapping_snapshot

ORDINARY = frozenset(('toggle', 'on', 'off'))
DOUBLE = frozenset(('double', 'double_auto', 'double_native', 'double_software'))
MQTT = frozenset(('mqtt_device', 'z2m_action'))


def endpoint_matches(old, new, *, single_channel=False):
    """Match a known physical endpoint, including equivalent MQTT routes."""
    old_groups = {gesture_source_key(s) for s in old}
    new_groups = {gesture_source_key(s) for s in new}
    if len(old_groups) != 1 or len(new_groups) != 1:
        return False
    a, b = next(iter(old_groups)), next(iter(new_groups))
    if a == b:
        return True
    # The caller independently verifies the same device owns every source.
    if {s['kind'] for s in old + new} != MQTT:
        return False
    if not a.startswith('gesture|') or not b.startswith('gesture|'):
        return False
    marker = a.rsplit('|', 1)[-1]
    return marker == b.rsplit('|', 1)[-1] and bool(marker or single_channel)


def _intent(source):
    if source['kind'] == 'entity':
        return 'toggle'
    return action_intent(source.get('subtype') or source.get('event_type') or '')


def _name(source):
    return source.get('subtype') or source.get('event_type') or source.get('entity_id') or source['kind']


def _describe(source):
    return {'event': _name(source), 'transport': source['kind'],
            'gesture': source.get('preferred_double', 'single'),
            'edge': source.get('press_edge', ''), 'intent': _intent(source)}


def replacement_plan(channels, shared, light_key, group, resolved, preset_id, revision, preset, *, single_channel=False):
    """Return a new config and explicit diff. Reject ambiguous rule migrations."""
    zone = next((z for z in channels if z['key'] == light_key), None)
    if not zone:
        raise ValueError('Light no longer exists')
    old = [s for s in zone.get('sources', []) if gesture_source_key(s) == group]
    if not old or not resolved or not endpoint_matches(old, resolved, single_channel=single_channel):
        raise ValueError('Recipe does not identify the same physical input')
    if zone.get('entity_behavior') == 'follow' and any(s['kind'] == 'entity' for s in old + resolved):
        raise ValueError('A maintained state input requires manual review')
    if any(s.get('remote_role') or s['kind'] == 'tasmota_action' for s in old + resolved):
        raise ValueError('Use the dedicated device setup for this input')
    mode = preset['gesture']
    old_by_id = {source_identity(s): s for s in old}
    exposed = next((s for s in old if s.get('expose_gestures')), None)
    new = []
    for source in resolved:
        # Keep harmless existing fields on unchanged identities, but let the
        # reviewed preset own its gesture mode and press edge.
        source = {**old_by_id.get(source_identity(source), {}), **deepcopy(source), 'preferred_double': mode}
        if exposed:
            source.update(expose_gestures=True, gesture_mode=exposed.get('gesture_mode', 'auto'))
        new.append(source)
    new_by_id = {source_identity(s): s for s in new}
    if len(new_by_id) != len(new):
        raise ValueError('Recipe contains duplicate inputs')
    other = [s for s in zone['sources'] if gesture_source_key(s) != group]
    new_group = gesture_source_key(new[0])
    if any(gesture_source_key(s) == new_group or source_identity(s) in new_by_id for s in other):
        raise ValueError('Another input on this light already uses the proposed endpoint')
    elsewhere = {source_identity(s) for z in channels if z['key'] != light_key for s in z.get('sources', [])}
    ordinary = [s for s in new if _intent(s) in ORDINARY]

    def pick(candidates, previous, *, family=False):
        if any(source_identity(s) == previous for s in candidates):
            return previous
        if len(candidates) == 1 or family and candidates:
            return source_identity(sorted(candidates, key=source_identity)[0])
        raise ValueError('No unambiguous event for an existing behavior')

    def replace_trigger(rule, is_shared):
        t = rule.get('trigger', {})
        old_id = t.get('source')
        if t.get('type') != 'input' or old_id not in old_by_id:
            return
        g = t.get('gesture', 'any')
        old_intent = _intent(old_by_id[old_id])
        if g in DOUBLE:
            if mode == 'single' or is_shared and mode != 'native':
                raise ValueError('Recipe does not support an existing double-press behavior')
            if is_shared:
                t['source'] = pick([s for s in new if _intent(s) == 'double'], old_id)
            else:
                t['gesture'] = 'double_native' if mode == 'native' else 'double_software'
                candidates = ordinary if mode == 'software' else [s for s in new if _intent(s) == 'double']
                t['source'] = pick(candidates, old_id, family=True)
        elif g == 'toggle' and not is_shared:
            t['source'] = pick(ordinary, old_id, family=True)
        elif g == 'any':
            if old_id not in new_by_id:
                same = [s for s in new if _intent(s) == old_intent]
                if not same and old_intent in ORDINARY and len(ordinary) == 1 and sum(_intent(s) in ORDINARY for s in old) == 1:
                    same = ordinary
                t['source'] = pick(same, old_id)
        else:
            t['source'] = pick([s for s in new if _intent(s) == g], old_id)
        if is_shared and (old_id != t['source'] or old_by_id[old_id] != new_by_id[t['source']]) and (old_id in elsewhere or t['source'] in elsewhere):
            raise ValueError('A shared behavior also uses this input on another light')

    changes = []
    def relink_rules(rules, is_shared):
        seen = {}
        for rule in rules:
            before = deepcopy(rule)
            name = rule.get('name') or rule.get('id') or 'Behavior'
            try:
                replace_trigger(rule, is_shared)
                a = rule.get('action', {})
                release = a.get('release_source')
                if release in old_by_id:
                    a['release_source'] = pick([s for s in new if _intent(s) == 'release'], release)
                t0, t1 = before.get('trigger', {}), rule.get('trigger', {})
                if t0.get('source') in old_by_id:
                    key = (t1.get('source'), t1.get('gesture'))
                    previous = t0.get('source')
                    if key in seen and seen[key] != previous:
                        raise ValueError('Two distinct behavior inputs would become the same event')
                    seen[key] = previous
                if before != rule:
                    old_source, new_source = old_by_id.get(t0.get('source')), new_by_id.get(t1.get('source'))
                    changes.append({'name': name, 'shared': is_shared,
                                    'before': _name(old_source) if old_source else '',
                                    'after': _name(new_source) if new_source else '',
                                    'gesture_before': t0.get('gesture', ''), 'gesture_after': t1.get('gesture', ''),
                                    'release_changed': before.get('action', {}).get('release_source') != a.get('release_source')})
            except ValueError as exc:
                raise ValueError(f'{name}: {exc}') from exc

    updated = deepcopy(channels)
    target = next(z for z in updated if z['key'] == light_key)
    updated_shared = deepcopy(shared)
    relink_rules(target.get('rules', []), False)
    relink_rules(updated_shared, True)
    old_claimed = {r.get('trigger', {}).get('source') for r in shared if r.get('enabled', True) and r.get('trigger', {}).get('type') == 'input'}
    new_claimed = {r.get('trigger', {}).get('source') for r in updated_shared if r.get('enabled', True) and r.get('trigger', {}).get('type') == 'input'}
    old_ordinary_ids = {source_identity(s) for s in old if _intent(s) in ORDINARY}
    new_ordinary_ids = {source_identity(s) for s in ordinary}
    if old_ordinary_ids and old_ordinary_ids <= old_claimed and not new_ordinary_ids <= new_claimed:
        raise ValueError('Replacement would restore default switching on an input owned by shared behaviors')
    if old_ordinary_ids & old_claimed and not old_ordinary_ids <= old_claimed and new_ordinary_ids <= new_claimed:
        raise ValueError('Replacement would remove default switching from an input shared with another behavior')
    # Insert the new set at the prior group's position, leaving other inputs in order.
    target['sources'] = []
    inserted = False
    for source in zone['sources']:
        if gesture_source_key(source) == group:
            if not inserted:
                target['sources'].extend(new)
                inserted = True
        else:
            target['sources'].append(deepcopy(source))
    old_links = zone.get('recipe_links', [])
    target['recipe_links'] = [deepcopy(l) for l in old_links if l['group'] != group]
    prior = next((l for l in old_links if l['group'] == group), {})
    policy = prior.get('policy', 'review') if prior.get('preset_id') == preset_id and prior.get('revision') == revision else 'review'
    target['recipe_links'].append({'group': new_group, 'preset_id': preset_id, 'revision': revision,
                                  'policy': policy, 'baseline': mapping_snapshot(target['sources'], new_group)})
    target['recipe_links'].sort(key=lambda l: l['group'])
    if target == zone and updated_shared == shared:
        return None
    return updated, updated_shared, {
        'before': [_describe(s) for s in old], 'after': [_describe(s) for s in new],
        'rules': changes, 'default_intent_changed': zone.get('default_when_enabled', True) and {_intent(s) for s in old if _intent(s) in ORDINARY} != {_intent(s) for s in ordinary}, 'timing_differs': mode == 'software' and (
            zone.get('double_press_window_ms', 650) != preset.get('window_ms', 650)
            or zone.get('double_press_debounce_ms', 50) != preset.get('gap_ms', 50)),
    }
