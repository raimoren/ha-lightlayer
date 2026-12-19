"""Compare reported HA state with a terminal command; no hardware claims."""
from math import isfinite


def matches_report(state, desired, attrs, brightness_tolerance=5, kelvin_tolerance=200):
    if state is None or state.state != desired:
        return False, 'state: ' + (str(state.state) if state else 'missing')
    if desired == 'off':
        return True, ''
    for key, reported, tolerance in (
        ('brightness_pct', 'brightness', brightness_tolerance),
        ('color_temp_kelvin', 'color_temp_kelvin', kelvin_tolerance),
    ):
        if key not in attrs:
            continue
        actual = state.attributes.get(reported)
        if (not isinstance(actual, (int, float)) or isinstance(actual, bool)
                or not isfinite(actual)):
            return False, reported + ' not reported or invalid'
        if key == 'brightness_pct':
            actual = actual * 100 / 255
        if abs(actual - attrs[key]) > tolerance:
            return False, reported + ' outside tolerance'
    return True, ''
