"""Role-based native HA Matter event learning. No raw Matter subscription."""
from __future__ import annotations

import re

ROLES = frozenset({'button_initial'} | {f'button_{n}' for n in range(1, 9)} |
                  {f'wheel_{n}_{part}' for n in range(1, 4) for part in ('up', 'down', 'press')})


def decode_remote(role: str, action: str) -> tuple[str, int] | None:
    if role not in ROLES:
        return None
    if role == 'button_initial':
        return ('toggle', 1) if action == 'initial_press' else None
    rotation = role.endswith(('_up', '_down'))
    match = re.fullmatch(r'multi_press_([1-8])', action)
    if rotation:
        return ('rotate', int(match[1])) if match else None
    return {'multi_press_1': ('toggle', 1), 'multi_press_2': ('double', 1),
            'multi_press_3': ('triple', 1), 'long_press': ('long', 1),
            'long_release': ('release', 1)}.get(action)


def learn_remote(samples, assigned, device_id, role):
    """Require two isolated observations on exactly one native event endpoint."""
    if role not in ROLES:
        return [], 'invalid_role'
    reports = [s for s in samples if s.get('kind') == 'event']
    endpoints = {s.get('entity_id') for s in reports if s.get('entity_id')}
    if len(endpoints) > 1:
        return [], 'ambiguous'
    expected = 'rotate' if role.endswith(('_up', '_down')) else 'toggle'
    valid = [s for s in reports if (decoded := decode_remote(role, s.get('event_type', '')))
             and decoded[0] == expected]
    if len(valid) < 2:
        return [], 'not_enough'
    entity = valid[0]['entity_id']
    if any(s.get('entity_id') == entity for s in assigned):
        return [], 'already_assigned'
    return [{'kind': 'event', 'entity_id': entity, 'device_id': device_id, 'remote_role': role}], 'verified'
