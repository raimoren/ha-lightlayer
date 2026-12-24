"""Per-output policy for reports after a LightLayer target was confirmed."""
from collections import deque
from math import isfinite
import time

from homeassistant.util import dt as dt_util


def policy(settings, field):
    selected = settings.get('external_' + field, 'inherit')
    return settings.get('external_policy', 'adopt') if selected == 'inherit' else selected


def differences(settings, intent, state):
    """Power changes take precedence over incidental attributes on power edges."""
    if state is None or state.state not in ('on', 'off'):
        return {}
    if state.state != intent['state']:
        return {state.state: (intent['state'], state.state)}
    result = {}
    if state.state == 'on':
        for attr, key, field, tolerance in (
            ('brightness_pct', 'brightness', 'brightness', settings['verify_brightness_tolerance']),
            ('color_temp_kelvin', 'color_temp_kelvin', 'temperature', settings['verify_kelvin_tolerance']),
        ):
            actual = state.attributes.get(key)
            wanted = intent['attrs'].get(attr)
            if (wanted is None or type(actual) not in (int, float) or not isfinite(actual)
                    or not (0 < actual <= (255 if field == 'brightness' else 10000))):
                continue
            if field == 'brightness':
                actual = max(1, round(actual * 100 / 255))
            if abs(wanted - actual) > tolerance:
                result[field] = (wanted, round(actual))
    return result


ATTRS = {'brightness': 'brightness_pct', 'temperature': 'color_temp_kelvin'}


class ExternalChanges:
    def __init__(self, zone):
        self.zone = zone
        self.rows = {}
        self.history = {}
        self.sources = {}
        self.paused = set()
        self.notified = {}

    def service(self, eid, context, service):
        self.sources[eid] = (getattr(context, 'id', None), service, time.monotonic())

    def disconnect(self, eid):
        self.sources.pop(eid, None)
        self.paused.discard(eid)
        for (target, _), row in self.rows.items():
            if target == eid and row['active']:
                row.update(active=False, outcome='unavailable')

    def reset(self):
        self.sources.clear()
        self.paused.clear()
        for row in self.rows.values():
            if row['active']:
                row.update(active=False, outcome='superseded')

    def observe(self, eid, intent, state):
        source, command, at = self.sources.get(eid, (None, '', 0))
        context = getattr(state, 'context', None)
        linked = source and time.monotonic() - at < 30 and source in (
            getattr(context, 'id', None), getattr(context, 'parent_id', None))
        intent['source'] = command if linked else 'unknown'
        intent['settling'] = True
        intent['ready'] = time.monotonic() + 0.8
        self.zone._schedule_state_reconcile()

    def recent(self, key, now):
        times = self.history.setdefault(key, deque(maxlen=50))
        while times and now - times[0] >= self.zone._settings['external_window'] * 60:
            times.popleft()
        return times

    def snapshot(self):
        now = time.monotonic()
        result = []
        for key, row in self.rows.items():
            count = len(self.recent(key, now))
            result.append({**row, 'count': count, 'paused': key[0] in self.paused,
                           'generation': self.zone._generation,
                           'window': self.zone._settings['external_window'],
                           'available': not self.zone._is_missing(key[0]),
                           'repeated': count >= self.zone._settings['external_limit']})
        return result

    def evaluate(self, eid, intent, state):
        """Return only the fields that still need correction."""
        zone = self.zone
        settings = zone._settings
        now = time.monotonic()
        diff = differences(settings, intent, state)
        intent.pop('settling', None)
        for (target, field), row in self.rows.items():
            if target == eid and field not in diff and row['active']:
                row.update(active=False, outcome='resolved')
                zone._record('external_change_resolved', light=eid, attribute=field)
        repair = {}
        for field, (wanted, actual) in diff.items():
            mode = policy(settings, field)
            if mode == 'adopt':
                if field in ATTRS:
                    intent['attrs'][ATTRS[field]] = actual
                else:
                    intent.update(state=actual, attrs={})
                zone._record('external_change_adopted', light=eid, attribute=field)
                continue
            key = (eid, field)
            row = self.rows.get(key)
            times = self.recent(key, now)
            if not row or not row['active']:
                if mode == 'enforce':
                    times.append(now)
                row = self.rows[key] = dict(output=eid, field=field, expected=wanted,
                    observed=actual, source=intent.get('source', 'unknown'), active=True,
                    at=dt_util.utcnow().isoformat(), attempts=0, outcome='independent')
                zone._record('external_deviation', light=eid, attribute=field, policy=mode)
            if row['observed'] != actual:
                row['at'] = dt_util.utcnow().isoformat()
                row['source'] = intent.get('source', 'unknown')
            row['observed'] = actual
            if mode != 'enforce':
                continue
            if eid in self.paused:
                row['outcome'] = 'paused'
                continue
            if row['outcome'] in ('suspended', 'unresolved'):
                continue
            if len(times) >= settings['external_limit']:
                row['outcome'] = 'suspended'
                zone._record('external_correction_suspended', light=eid, attribute=field)
                continue
            if row['attempts'] >= settings['verify_attempts']:
                row['outcome'] = 'unresolved'
                continue
            repair[field] = wanted
        if settings.get('external_notify'):
            for key, row in self.rows.items():
                if key[0] == eid and row['active'] and row['outcome'] in ('unresolved','suspended','independent'):
                    self.notify(key, now)
        return repair

    def notify(self, key, now):
        zone = self.zone
        if now - self.notified.get(key, float('-inf')) < zone._settings['external_window'] * 60:
            return
        from homeassistant.components import persistent_notification
        cs = getattr(zone.hass.config, 'language', '') == 'cs'
        title = 'Nesoulad stavu světla' if cs else 'Output mismatch'
        message = ('Zkontrolujte odezvu světel v historii aktivit LightLayeru.'
                   if cs else 'Check Output feedback in LightLayer activity history.')
        persistent_notification.async_create(zone.hass, f"{key[0]} · {message}",
            title=f"LightLayer · {title}", notification_id=f"{zone._attr_unique_id}_{key[0]}_{key[1]}")
        self.notified[key] = now

    def control(self, eid, action, generation):
        zone = self.zone
        intent = zone._output_intents.get(eid)
        if (not zone._is_added or not zone.management_enabled or not intent or not intent['confirmed']
                or generation != zone._generation or intent['generation'] != generation
                or zone._is_missing(eid) or zone._sleep_active or zone._wake_test.running
                or zone._behaviors.active or zone._behaviors.restoring
                or (zone._output_repair_task and not zone._output_repair_task.done())):
            raise ValueError('Refresh activity and select a settled output')
        if action == 'pause':
            self.paused.add(eid)
        elif action == 'resume':
            self.paused.discard(eid)
        elif action == 'adopt':
            state = zone.hass.states.get(eid)
            for field, (_, value) in differences(zone._settings, intent, state).items():
                if field in ATTRS:
                    intent['attrs'][ATTRS[field]] = value
                else:
                    intent.update(state=value, attrs={})
            if len(zone._lights) == 1:
                zone._sync_from_targets()
            self.paused.discard(eid)
        else:
            raise ValueError('Invalid control action')
        for (target, _), row in self.rows.items():
            if target == eid and row['active'] and row['outcome'] in ('paused','correcting','independent'):
                row['outcome'] = 'paused' if action == 'pause' else 'independent'
        intent.update(settling=True, ready=time.monotonic() + 0.8)
        zone._record('external_control_' + action, light=eid)
        zone._schedule_state_reconcile()
        zone._publish_runtime_status()

    def warning(self):
        rows = self.snapshot()
        if any(row['repeated'] for row in rows):
            return 'repeated'
        if any(row['active'] for row in rows):
            return 'mismatch'
        return None
