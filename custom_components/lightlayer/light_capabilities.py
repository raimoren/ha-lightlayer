"""Read-only, integration-independent light capability descriptions.

Missing/invalid metadata means unknown, not unsupported. This module does not
perform service calls or assume device capabilities from manufacturer names.
"""
from __future__ import annotations

from collections.abc import Mapping
from math import isfinite

# Home Assistant's LightEntityFeature bit values. Keep this pure so that the
# same normalization can be used by offline catalog tools and unit tests.
EFFECT = 4
TRANSITION = 32
COLOR_MODES = frozenset({
    'onoff', 'brightness', 'color_temp', 'hs', 'xy', 'rgb', 'rgbw', 'rgbww', 'white',
})
COLOR_MODES_RGB = frozenset({'hs', 'xy', 'rgb', 'rgbw', 'rgbww'})


def _attributes(state) -> Mapping:
    attrs = getattr(state, 'attributes', None)
    return attrs if isinstance(attrs, Mapping) else {}


def reported_modes(state) -> set[str]:
    """Normalize only recognized, actually advertised HA color modes."""
    raw = _attributes(state).get('supported_color_modes')
    if not isinstance(raw, (list, tuple, set, frozenset)):
        return set()
    return {str(mode) for mode in raw if isinstance(mode, str) and str(mode) in COLOR_MODES}


def _features(attrs: Mapping) -> int | None:
    raw = attrs.get('supported_features')
    if isinstance(raw, int) and not isinstance(raw, bool) and raw >= 0:
        return raw
    # Older providers can expose a textual integer, but no coercion of floats,
    # booleans or negative masks into capabilities.
    if isinstance(raw, str) and len(raw) <= 12 and raw.isascii() and raw.isdecimal():
        return int(raw)
    return None


def _positive_number(raw) -> int | float | None:
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        # Bound before isfinite: an arbitrary-sized integer cannot overflow a
        # conversion to float. This is a sanity bound, not a supported range.
        if 0 < raw <= 1_000_000 and isfinite(raw):
            return raw
    return None


def describe_light(state) -> dict:
    """Return a JSON-safe description of current HA metadata.

    Feature booleans are tri-state: True/False mean explicit evidence; None
    means unknown. A temporarily unavailable bulb can still advertise metadata,
    but never becomes available merely because a capability is known.
    """
    attrs = _attributes(state)
    modes = reported_modes(state)
    features = _features(attrs)
    state_value = getattr(state, 'state', None)
    available = state_value in ('on', 'off')
    observed_brightness = _positive_number(attrs.get('brightness'))
    brightness = bool(modes - {'onoff'}) if modes else None
    brightness_source = 'advertised' if modes else 'unknown'
    if not modes and observed_brightness is not None and observed_brightness <= 255:
        brightness = True
        brightness_source = 'reported_value'
    color_temp = 'color_temp' in modes if modes else None
    low = _positive_number(attrs.get('min_color_temp_kelvin')) if color_temp else None
    high = _positive_number(attrs.get('max_color_temp_kelvin')) if color_temp else None
    if low is not None and high is not None and low > high:
        low = high = None
    return {
        'source': 'home_assistant',
        'available': available,
        'state': state_value if state_value in ('on', 'off', 'unavailable', 'unknown') else 'missing',
        'color_modes': sorted(modes),
        'on_off': True if modes or available else None,
        'brightness': brightness,
        'brightness_source': brightness_source,
        'color_temperature': color_temp,
        'rgb_color': bool(modes & COLOR_MODES_RGB) if modes else None,
        'white_channel': bool(modes & {'white', 'rgbw', 'rgbww'}) if modes else None,
        'effects': bool(features & EFFECT) if features is not None else None,
        'native_transition': bool(features & TRANSITION) if features is not None else None,
        'min_color_temp_kelvin': low,
        'max_color_temp_kelvin': high,
    }


def kelvin_bounds(state) -> tuple[int, int]:
    """Resolve missing limits consistently for commands and live previews."""
    profile = describe_light(state)
    low = int(profile['min_color_temp_kelvin'] or 1800)
    high = int(profile['max_color_temp_kelvin'] or 10000)
    if low < 1 or high < low:
        return 1800, 10000
    return low, high


OVERRIDE_KEYS = ('cap_brightness', 'cap_temperature', 'cap_transition')


def runtime_capabilities(state, tuning=None) -> tuple[bool, bool, bool]:
    """Resolve explicit per-output settings without changing HA metadata."""
    profile = describe_light(state)
    tuning = tuning or {}
    return tuple(
        tuning.get(key, profile[feature]) is True
        for key, feature in zip(OVERRIDE_KEYS, ('brightness', 'color_temperature', 'native_transition'))
    )
