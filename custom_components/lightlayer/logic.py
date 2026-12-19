"""Pure lighting policy: no Home Assistant dependency.

Keeping timing and event decisions pure makes restarts, debounce and profile
selection testable without a connected radio or lighting hardware.
"""
from __future__ import annotations

from datetime import datetime
import re
from typing import Any


def clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def get_profile_name(settings: dict, now: datetime, *, sun_above: bool | None = None) -> str:
    if settings.get('schedule_mode') == 'sun_binary' and sun_above is not None:
        return 'day' if sun_above else 'night'
    if settings.get('schedule_mode') == 'sun' and sun_above is not None:
        if sun_above:
            return 'day'
        # On solar schedules, the evening period ends at the configured night_start.
        night = minutes(settings.get('night_start', '22:00:00'))
        evening = minutes(settings.get('evening_start', '18:00:00'))
        minute = now.hour * 60 + now.minute
        return 'evening' if (evening <= minute < night if evening < night else minute >= evening or minute < night) else 'night'
    current = now.hour * 60 + now.minute
    period = sorted((minutes(settings[f'{p}_start']), p) for p in ('day', 'evening', 'night'))
    return next((label for start, label in reversed(period) if start <= current), period[-1][1])


def minutes(value: str) -> int:
    h, m, *_ = (int(x) for x in value.split(':'))
    return h * 60 + m


def get_profile(settings: dict, now: datetime, *, sun_above: bool | None = None) -> tuple[int, int]:
    label = get_profile_name(settings, now, sun_above=sun_above)
    return int(settings[f'{label}_brightness']), int(settings[f'{label}_kelvin'])


def valid_transition(old: str | None, new: str | None) -> bool:
    return old in ('on', 'off') and new in ('on', 'off') and old != new


def debounce_accept(last: float, current: float, milliseconds: int) -> bool:
    return (current - last) * 1000 >= milliseconds


def action_intent(action: str) -> str:
    """Interpret action names without confusing e.g. double_l1 with an ON event."""
    # HA Matter event entities report completed press counts as multi_press_N.
    if action.lower() == 'multi_press_2':
        return 'double'
    tokens = re.split(r'[_\-]', action.lower())
    if action.lower() == 'multi_press_3' or any(t in ('triple', '3click') for t in tokens):
        return 'triple'
    if any(t in ('double', 'dbl', '2click') for t in tokens):
        return 'double'
    if any(t in ('release', 'stop') for t in tokens):
        return 'release'
    if any(t in ('hold', 'long', 'longpress', 'longpressstart') for t in tokens):
        return 'long'
    if any(t in ('on', 'open') for t in tokens):
        return 'on'
    if any(t in ('off', 'close') for t in tokens):
        return 'off'
    return 'toggle'


def light_command(intent: str, current: bool) -> bool | None:
    if intent == 'on':
        return True
    if intent == 'off':
        return False
    if intent == 'toggle':
        return not current
    return None


def scaled_profile(brightness: int, kelvin: int, tuning: dict[str, Any]) -> tuple[int, int]:
    return (round(clamp(brightness * float(tuning.get('brightness_scale', 100)) / 100, 1, 100)),
            round(clamp(kelvin + int(tuning.get('kelvin_offset', 0)), 1800, 10000)))


def independent_sources(sources: list[dict]) -> list[dict]:
    """Avoid attaching the exact same event twice in one zone."""
    from .discovery import source_identity
    result = []
    seen = set()
    for source in sources:
        identity = source_identity(source)
        if identity not in seen:
            seen.add(identity)
            result.append(source)
    return result


def stable_zone_keys(channels: list[dict]) -> bool:
    keys = [c.get('key') for c in channels]
    return len(keys) == len(set(keys))


def validate_channel_targets(channels: list[dict]) -> str | None:
    """Detect output collisions and state-feedback loops inside an entry.

    Returning an error key keeps the validation reusable by the UI and runtime.
    Event-based device triggers can control the same zone independently; entity
    state sources cannot also be destinations in another zone.
    """
    from .behaviors import extra_outputs
    output_ids: list[str] = []
    source_entities = set()
    for channel in channels:
        lights = channel.get('lights', [])
        relays = channel.get('relay_outputs', [])
        if not lights and not relays:
            return 'choose_outputs'
        if any(not relay.startswith('switch.') for relay in relays):
            return 'invalid_relay_output'
        output_ids.extend([*lights, *relays])
        alert_light = channel.get('alert_light_entity')
        alert_sensor = channel.get('alert_sensor_entity')
        if bool(alert_light) != bool(alert_sensor):
            return 'alert_requires_both'
        output_ids.extend(extra_outputs(channel) - set(lights) - set(relays))
        for source in channel.get('sources', []):
            if source.get('entity_id') and source.get('kind') == 'entity':
                source_entities.add(source['entity_id'])
    if len(set(output_ids)) != len(output_ids):
        return 'overlapping_outputs'
    if set(output_ids) & source_entities:
        return 'feedback_loop'
    return None


def managed_output_conflicts(channels, lookup):
    """Reject direct generated-light destinations (including While targets).

    Groups and indirect HA automations are not expanded here. This guard is
    complementary to the UI filtering and existing conflict checks.
    """
    from .behaviors import extra_outputs
    from .const import DOMAIN
    from .migration import PREVIEW_DOMAIN
    ids = {eid for channel in channels for eid in
           [*channel.get('lights', []), *channel.get('relay_outputs', []), *extra_outputs(channel)]}
    return sorted(eid for eid in ids if getattr(lookup(eid), 'platform', None) in (DOMAIN, PREVIEW_DOMAIN))


LIGHTING_TYPES = ('auto', 'SMART_RELAY_NORMAL_LIGHT', 'SMART_RELAY_SMART_LIGHT',
                  'DIRECT_CONNECT_SMART_LIGHT', 'SMART_LIGHT_WITH_NORMAL_SWITCH')

def validate_lighting_type(zone: dict) -> None:
    """Explicit topology is a guard, not a destructive conversion of outputs."""
    kind = zone.get('lighting_type', 'auto')
    if kind not in LIGHTING_TYPES:
        raise ValueError('Invalid lighting type')
    lights, relays = bool(zone.get('lights')), bool(zone.get('relay_outputs'))
    if kind == 'SMART_RELAY_NORMAL_LIGHT' and (lights or not relays):
        raise ValueError('Smart relay / normal light needs relay outputs only. Remove incompatible bulbs explicitly.')
    if kind == 'SMART_RELAY_SMART_LIGHT' and not (lights and relays):
        raise ValueError('Smart relay / smart light requires both bulb and power relay outputs.')
    if kind in ('DIRECT_CONNECT_SMART_LIGHT', 'SMART_LIGHT_WITH_NORMAL_SWITCH') and (not lights or relays):
        raise ValueError('Direct or normally switched smart light requires bulbs without controlled power relays.')
