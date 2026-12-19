"""Pure, testable state classification for temporary lighting alerts."""
from __future__ import annotations


def water_is_low(state: object, *, mode: str = 'on', empty_value: str = 'empty',
                 threshold: float = 10.0, hysteresis: float = 2.0,
                 was_low: bool = False) -> bool | None:
    """True when the selected bowl sensor says low; None for untrustworthy data.

    Numeric mode uses a refill hysteresis to avoid repeated alerts due to
    minor level sensor fluctuations near the threshold.
    """
    if state is None:
        return None
    value = str(state).strip().lower()
    if value in ('', 'unknown', 'unavailable', 'none', 'null', 'nan'):
        return None
    if mode == 'on':
        return value == 'on' if value in ('on', 'off') else None
    if mode == 'off':
        return value == 'off' if value in ('on', 'off') else None
    if mode == 'equals':
        return value == empty_value.strip().lower()
    if mode == 'below':
        try:
            level = float(value)
            if level != level or level in (float('inf'), float('-inf')):
                return None
        except (ValueError, TypeError):
            return None
        return level < float(threshold) + (max(0.0, float(hysteresis)) if was_low else 0)
    return None
