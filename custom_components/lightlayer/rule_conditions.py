"""Validated, declarative IF guards evaluated at trigger time (not subscriptions)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import math
import re
from typing import Mapping

MAX_CONDITIONS = 12
_ENTITY = re.compile(r'[a-z_]+\.[a-z0-9_]+')
_TIME = re.compile(r'(?:[01]\d|2[0-3]):[0-5]\d')
_UNKNOWN = (None, '', 'unknown', 'unavailable')


def threshold_entity(value):
    return isinstance(value, str) and len(value) <= 255 and bool(
        re.fullmatch(r'(?:sensor|number|input_number)\.[a-z0-9_]+', value)
    )


def threshold_value(value, states):
    """Read either an HA state or a captured snapshot without subscribing."""
    if isinstance(value, str):
        if states is None or not threshold_entity(value):
            return None
        raw = states.get(value)
        value = getattr(raw, 'state', raw)
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def normalize_conditions(raw, mode='all'):
    if mode not in ('all', 'any'):
        raise ValueError('Choose All or Any additional conditions')
    if not isinstance(raw, list) or len(raw) > MAX_CONDITIONS:
        raise ValueError(f'At most {MAX_CONDITIONS} additional IF conditions are allowed')
    result = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError('Invalid IF condition')
        kind = item.get('type')
        if kind in ('state', 'numeric'):
            eid = item.get('entity_id')
            if not isinstance(eid, str) or len(eid) > 255 or not _ENTITY.fullmatch(eid):
                raise ValueError('Choose a Home Assistant entity for each IF condition')
            condition = {'type': kind, 'entity_id': eid}
            if kind == 'state':
                compare = item.get('compare', 'is')
                state = item.get('state')
                if compare not in ('is', 'is_not') or not isinstance(state, str) or not state.strip() or len(state) > 255 or state in _UNKNOWN:
                    raise ValueError('Choose a valid state and comparison for the IF condition')
                condition.update(compare=compare, state=state)
            else:
                compare = item.get('compare', 'above')
                threshold = item.get('threshold')
                if compare not in ('above', 'below', 'at_least', 'at_most') or not (
                    threshold_entity(threshold) or type(threshold) in (float, int) and -1e12 <= threshold <= 1e12
                ):
                    raise ValueError('Enter a valid numeric IF threshold and comparison')
                condition.update(compare=compare, threshold=threshold)
        elif kind == 'time':
            start, end = item.get('start'), item.get('end')
            if not isinstance(start, str) or not isinstance(end, str) or not _TIME.fullmatch(start) or not _TIME.fullmatch(end) or start == end:
                raise ValueError('Choose two different valid times for the IF condition')
            condition = {'type': kind, 'start': start, 'end': end}
        else:
            raise ValueError('Unsupported IF condition type')
        result.append(condition)
    return result


def condition_entity_ids(rules):
    ids = set()
    for rule in rules:
        if rule.get('enabled', True):
            for c in rule.get('when', {}).get('conditions', []):
                if c.get('type') in ('state', 'numeric') and c.get('entity_id'):
                    ids.add(c['entity_id'])
                if c.get('type') == 'numeric' and threshold_entity(c.get('threshold')):
                    ids.add(c['threshold'])
    return ids


@dataclass(frozen=True)
class ConditionSnapshot:
    states: Mapping[str, str | None]
    now: datetime


def snapshot_conditions(get_state, entity_ids, now):
    return ConditionSnapshot({eid: getattr(get_state(eid), 'state', None) for eid in entity_ids}, now)


def condition_matches(condition, snapshot):
    """Unknown/missing states fail closed, including negative comparisons."""
    if snapshot is None:
        return False
    kind = condition['type']
    if kind == 'time':
        start, end = condition['start'], condition['end']
        current = snapshot.now.strftime('%H:%M')
        return start <= current < end if start < end else current >= start or current < end
    state = snapshot.states.get(condition['entity_id'])
    if state in _UNKNOWN:
        return False
    if kind == 'state':
        return (state == condition['state']) if condition['compare'] == 'is' else (state != condition['state'])
    if kind != 'numeric':
        return False
    try:
        value = float(state)
    except (TypeError, ValueError, OverflowError):
        return False
    if not math.isfinite(value):
        return False
    threshold = threshold_value(condition['threshold'], snapshot.states)
    if threshold is None:
        return False
    return {'above': value > threshold, 'below': value < threshold,
            'at_least': value >= threshold, 'at_most': value <= threshold}[condition['compare']]


def additional_condition_failure(when, snapshot):
    conditions = when.get('conditions', [])
    if not conditions:
        return None
    results = [condition_matches(c, snapshot) for c in conditions]
    if when.get('condition_mode', 'all') == 'any':
        if any(results):
            return None
        return 'conditions: none matched'
    for i, (condition, passed) in enumerate(zip(conditions, results), start=1):
        if not passed:
            return f"condition {i}: {condition.get('entity_id', 'time range')}"
    return None
