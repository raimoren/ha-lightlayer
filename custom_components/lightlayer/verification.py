"""Compare reported HA state with a terminal command; no hardware claims."""
from collections import deque
from datetime import datetime
from statistics import median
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


class OutputFeedback:
    """Bounded, in-memory observations of LL sequences, including fades."""

    def __init__(self):
        self._pending = {}
        self._history = {}

    def begin(self, eid, generation, started, already_matched, fade=0):
        self.cancel(eid)
        self._pending[eid] = (generation, started, already_matched, fade, 0)

    def retry(self, eid, generation):
        current = self._pending.get(eid)
        if current and current[0] == generation:
            self._pending[eid] = (*current[:-1], current[-1] + 1)

    def cancel(self, eid):
        if eid in self._pending:
            self.finish(eid, self._pending[eid][0], 'cancelled', None, None)

    def cancel_all(self):
        for eid in list(self._pending):
            self.cancel(eid)

    def finish(self, eid, generation, status, state, now):
        current = self._pending.get(eid)
        if not current or current[0] != generation:
            return
        _, started, already_matched, fade, retries = self._pending.pop(eid)
        elapsed = None
        if status == 'confirmed':
            updated = getattr(state, 'last_updated', None)
            if already_matched:
                status = 'already_matched'
            elif (isinstance(updated, datetime) and updated.tzinfo is not None
                  and started < updated <= now):
                elapsed = round((updated - started).total_seconds() * 1000)
            else:
                status = 'untimed'
        elif status == 'failed' and (state is None or state.state in ('unknown', 'unavailable')):
            status = 'unavailable'
        # Do not penalize intentional fades or learn from uncertain observations.
        slow = None if elapsed is None else elapsed > 1000 + fade * 1000
        self._history.setdefault(eid, deque(maxlen=20)).append((status, elapsed, retries, slow))

    def spacing_ms(self, eid):
        """Increase spacing after three slow results and ease off on recovery."""
        streak = delay = 0
        for _, _, _, slow in self._history.get(eid, ()):
            if slow is None:
                continue
            streak = streak + 1 if slow else 0
            if streak >= 3:
                delay = min(250, delay + 50)
            elif not slow:
                delay = max(0, delay - 50)
        return delay

    def snapshot(self):
        result = {}
        for eid, history in self._history.items():
            samples = [elapsed for _, elapsed, _, _ in history if elapsed is not None]
            result[eid] = {
                'last_result': history[-1][0], 'last_ms': history[-1][1],
                'median_ms': median(samples) if samples else None,
                'samples': len(samples), 'sequences': len(history),
                'retries': sum(item[2] for item in history),
                **{key: sum(item[0] == key for item in history)
                   for key in ('failed', 'unavailable', 'cancelled', 'already_matched', 'untimed')},
            }
        return result
