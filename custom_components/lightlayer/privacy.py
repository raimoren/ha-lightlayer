"""Minimized runtime summaries for ordinary HA state subscribers.

Full event details remain in administrator-only activity / diagnostic APIs.
Entity names and ordinary state metadata are intentionally not anonymized.
"""

_PUBLIC_REASONS = frozenset({
    'physical', 'virtual_light', 'motion', 'schedule', 'external', 'startup',
    'manual', 'rule', 'wake_up', 'while', 'external_service', 'external_state',
    'user', 'ha_service', 'profile', 'resume', 'home_mode', 'timed_off',
})


def public_activity(events):
    """Never replicate raw errors, tracebacks, event payloads or source values."""
    result = []
    for event in events:
        item = {key: event[key] for key in ('at', 'event') if key in event}
        # Rule names are existing user-visible UI labels, not arbitrary event data.
        if isinstance(event.get('rule'), str):
            item['rule'] = event['rule'][:90]
        if isinstance(event.get('reason'), str) and event['reason'] in _PUBLIC_REASONS:
            item['reason'] = event['reason']
        if event.get('condition') in ('period', 'profile', 'light_state', 'zone_state', 'cooldown', 'home_mode'):
            item['condition'] = event['condition']
        result.append(item)
    return result


def public_verification(values):
    return {eid: {key: value[key] for key in ('status', 'requested_state', 'attempts', 'expected', 'at') if key in value}
            for eid, value in values.items()}
