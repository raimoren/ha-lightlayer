"""Non-destructive validation of configured physical-input behavior bindings.

Match the runtime's exact source IDs and local gesture families. Missing
metadata for a wildcard HA event is not evidence that a gesture is impossible.
No rule or device is modified during review.
"""
from __future__ import annotations

from copy import deepcopy

from .discovery import source_identity, gesture_source_key
from .logic import action_intent
from .control_capabilities import control_matches, source_supports_gesture
from .matter_remote import decode_remote
from .rules import GESTURES

DOUBLE = frozenset(('double', 'double_auto', 'double_native', 'double_software'))
ORDINARY = frozenset(('toggle', 'on', 'off'))


def _intents(source, zone, event_types, *, suggestions=False):
    """Runtime intents; for wildcard events, use declarations if available."""
    kind = source.get('kind')
    if kind == 'entity':
        if zone.get('entity_behavior') != 'follow' and source.get('long_press_ms') and source.get('press_edge') in ('on','off'):
            return {'toggle','long'}
        return {'on', 'off'} if zone.get('entity_behavior') == 'follow' else {'toggle'}
    if kind == 'event':
        role = source.get('remote_role')
        known = event_types.get(source.get('entity_id'))
        if role:
            possible = ('initial_press', 'multi_press_1', 'multi_press_2',
                        'multi_press_3', 'long_press', 'long_release')
            if known is None:
                known = possible
            return {decoded[0] for event in known if (decoded := decode_remote(role, event))}
        if source.get('event_type'):
            return {action_intent(source['event_type'])}
        if known is not None:
            return {action_intent(event) for event in known}
        # A wildcard input may produce types not available in HA state metadata.
        # Do not reject an existing binding solely on that basis, or recommend
        # an unknown wildcard as a verified replacement for a specific gesture.
        return set() if suggestions else {'toggle', 'on', 'off', 'double', 'long', 'triple', 'release'}
    return {action_intent(source.get('subtype') or '')}


def _supports(rule, zone, sources, *, local, event_types, claimed, suggestions=False, source_index=None):
    trigger = rule.get('trigger') or {}
    signature = trigger.get('source')
    src = source_index.get(signature) if source_index is not None and isinstance(signature, str) else next((s for s in sources if source_identity(s) == signature), None)
    if src is None:
        return 'missing_input'
    gesture = trigger.get('gesture', 'any')
    if gesture not in GESTURES or (not local and gesture in DOUBLE - {'double'}):
        return 'unsupported_gesture'
    exact = _intents(src, zone, event_types, suggestions=suggestions)
    if gesture == 'any':
        supported = True
    elif src.get('remote_role'):
        supported = ('double' if gesture in ('double_auto', 'double_native') else gesture) in exact
    elif not local:
        supported = gesture in exact
    else:
        # Only unclaimed local family members can participate in toggle and
        # explicit double detection; exact ordinary/native matches still work.
        related = [s for s in sources if gesture_source_key(s) == gesture_source_key(src)
                   and source_identity(s) not in claimed] if signature not in claimed else []
        family = set().union(*(_intents(s, zone, event_types, suggestions=suggestions) for s in related))
        native = 'double' in family
        software = any(s.get('kind') != 'tasmota_action' and not s.get('remote_role')
                       and _intents(s, zone, event_types, suggestions=suggestions) & ORDINARY for s in related)
        if gesture in DOUBLE:
            supported = ((gesture in ('double', 'double_native', 'double_auto') and native)
                         or (gesture in ('double', 'double_auto', 'double_software') and software)
                         or (gesture == 'double' and 'double' in exact))
        elif gesture == 'toggle':
            supported = gesture in exact or bool(family & ORDINARY)
        else:
            supported = gesture in exact
    if not supported:
        return 'unsupported_gesture'
    action = rule.get('action') or {}
    if action.get('type') == 'smart_hold':
        release = next((s for s in sources if source_identity(s) == action.get('release_source')), None)
        if release is None:
            return 'missing_release'
        if (gesture != 'long' or src.get('kind') == 'entity'
                or src.get('remote_role', '').endswith(('_up', '_down'))
                or not control_matches(src, release) or not source_supports_gesture(src, 'hold')
                or not source_supports_gesture(release, 'release')
                or 'release' not in _intents(release, zone, event_types, suggestions=suggestions)):
            return 'unsupported_release'
    return None


def _source_pool(channels):
    return list({source_identity(s): s for z in channels for s in z.get('sources', [])}.values())


def _claimed(shared):
    return {r['trigger'].get('source') for r in shared if r.get('enabled', True)
            and (r.get('trigger') or {}).get('type') == 'input'}


def _shared_problem(rule, channels, sources, event_types, *, suggestions=False, source_index=None):
    targets = [z for z in channels if rule.get('all_lights') or z.get('key') in rule.get('targets', [])]
    for zone in targets or [{}]:
        problem = _supports(rule, zone, sources, local=False, event_types=event_types,
                            claimed=set(), suggestions=suggestions, source_index=source_index)
        if problem:
            return problem
    return None


def _options(rule, sources, problem_for, zone, event_types, *, local):
    gesture = rule['trigger'].get('gesture', 'any')
    gestures = [gesture]
    if local and gesture in DOUBLE:
        gestures += [g for g in ('double_native', 'double_software') if g != gesture]
    hold = rule.get('action', {}).get('type') == 'smart_hold'
    options = []
    for requested in gestures:
        # Prefer the actual event associated with the gesture, rather than a
        # sibling whose family is capable of processing it.
        intent = 'double' if requested in DOUBLE - {'double_software'} else 'toggle' if requested == 'double_software' else requested
        ordered = sorted(sources, key=lambda s: (intent not in _intents(s, zone, event_types, suggestions=True),
                                                 source_identity(s)))
        groups = set()
        for src in ordered:
            sid = source_identity(src)
            candidates = ([s for s in sources if control_matches(src, s)
                           and source_supports_gesture(s, 'release')] if hold else [None])
            for release in candidates:
                trial = deepcopy(rule)
                trial['trigger'].update(source=sid, gesture=requested)
                if hold:
                    trial['action']['release_source'] = source_identity(release)
                if problem_for(trial):
                    continue
                group = gesture_source_key(src) if local and requested in DOUBLE | {'toggle'} else sid
                key = (group, requested)
                if key in groups:
                    continue
                groups.add(key)
                options.append({'source': sid, 'gesture': requested,
                                **({'release_source': source_identity(release)} if hold else {})})
    return options


def review_input_bindings(zone, channels, shared, event_types=None, *, include_local=True, include_options=True):
    """Describe every unresolved behavior without changing the supplied objects."""
    event_types = event_types or {}
    pool = _source_pool(channels)
    pool_index = {source_identity(s): s for s in pool}
    claimed = _claimed(shared)
    issues = []
    local_sources = zone.get('sources', [])
    local_rules = zone.get('rules', []) if include_local else []
    for scope, rules, sources in (('local', local_rules, local_sources), ('shared', shared, pool)):
        for index, rule in enumerate(rules):
            if (not isinstance(rule, dict) or not isinstance(rule.get('trigger'), dict)
                    or not isinstance(rule.get('action') or {}, dict)):
                raise ValueError('Invalid behavior')
            trigger = rule['trigger']
            if trigger.get('type') != 'input':
                continue
            def problem_for(item, suggestions=False):
                if scope == 'local':
                    return _supports(item, zone, sources, local=True, event_types=event_types,
                                     claimed=claimed, suggestions=suggestions)
                return _shared_problem(item, channels, sources, event_types, suggestions=suggestions, source_index=pool_index)
            reason = problem_for(rule)
            if reason:
                rule_name = rule.get('name') or 'Unnamed behavior'
                issues.append({'scope': scope, 'index': index, 'id': rule.get('id', ''),
                               'name': rule_name, 'reason': reason,
                               'source': trigger.get('source', ''), 'gesture': trigger.get('gesture', 'any'),
                               'release_source': (rule.get('action') or {}).get('release_source', ''),
                               'options': _options(rule, sources, lambda item: problem_for(item, True),
                                                   zone, event_types, local=scope == 'local') if include_options else []})
    return issues


def require_no_new_local_binding_issues(before, after, before_shared, after_shared, event_types=None, *, exclude=()):
    """Prevent edits from silently stealing another light's input behavior."""
    old_zones = {z['key']: z for z in before}
    for zone in after:
        key = zone['key']
        if key in exclude or key not in old_zones:
            continue
        def local_issues(z, zones, shared):
            return [i for i in review_input_bindings(z, zones, shared, event_types, include_options=False)
                    if i['scope'] == 'local']
        existing = {(i['id'], i['index'], i['reason']) for i in local_issues(old_zones[key], before, before_shared)}
        introduced = [i for i in local_issues(zone, after, after_shared)
                      if (i['id'], i['index'], i['reason']) not in existing]
        if introduced:
            raise ValueError(f"Input change would break another light ({zone.get('name', key)}): "
                             + ', '.join(i['name'] for i in introduced)
                             + '. Review that light’s input behaviors first.')


def apply_shared_rebindings(shared, channels, replacements, event_types=None):
    """Only explicit, currently invalid shared triggers can be rebound here.

    Do not delete rules or modify any shared action, gesture, condition, target,
    or enabled flag. The caller must enforce the controller revision.
    """
    if not isinstance(replacements, list) or len(replacements) > 80:
        raise ValueError('Invalid shared behavior replacements')
    if not replacements:
        return shared
    event_types = event_types or {}
    pool = _source_pool(channels)
    result = deepcopy(shared)
    by_id = {r['id']: r for r in result}
    used = set()
    for change in replacements:
        if (not isinstance(change, dict) or set(change) != {'id', 'source'}
                or not isinstance(change['id'], str) or not isinstance(change['source'], str)
                or change['id'] in used or change['id'] not in by_id):
            raise ValueError('Invalid or duplicate shared behavior replacement')
        used.add(change['id'])
        rule = by_id[change['id']]
        if rule.get('trigger', {}).get('type') != 'input' or not _shared_problem(rule, channels, pool, event_types):
            raise ValueError('Shared behavior no longer needs a replacement: ' + rule['name'])
        rule['trigger']['source'] = change['source']
        if _shared_problem(rule, channels, pool, event_types, suggestions=True):
            raise ValueError('Replacement cannot handle the gesture for shared behavior: ' + rule['name'])
    return result


def require_valid_bindings(issues):
    if issues:
        reasons = {'missing_input': 'linked input is missing', 'unsupported_gesture': 'input cannot produce the gesture',
                   'missing_release': 'release input is missing', 'unsupported_release': 'hold/release mapping is incompatible'}
        raise ValueError('Review input bindings: ' + '; '.join(
            f"{i['name']} ({i['scope']}): {reasons.get(i['reason'], i['reason'])}" for i in issues))
