"""One debounced playback decision per managed light, independent of player count."""
import time

ORDER = ('playing', 'paused', 'idle', 'off')


def playback(states, trigger, sources):
    """Distinguish missing telemetry from an actual stop or source change."""
    levels = set()
    for state in states:
        if trigger.get('entity_id') and state.entity_id != trigger['entity_id']:
            continue
        if state.state not in ORDER:
            continue
        if trigger.get('media_source') and sources.get(state.entity_id) != trigger['media_source']:
            levels.add('outside')
            continue
        levels.add(state.state)
    return next((s for s in ORDER if s in levels), 'outside' if levels else None)


class MediaSession:
    def __init__(self, zone, rules, later):
        self.zone = zone
        self.rules = rules
        self.later = later
        self.cancel = None
        self.original = self.owner = None
        self.sources = {}
        self.current = self.pending = self.read()

    def read(self):
        states = self.zone.hass.states.async_all('media_player')
        self.sources = {
            s.entity_id: s.attributes.get('source') or (
                self.sources.get(s.entity_id) if s.state in ('idle', 'off', 'unavailable') else None)
            for s in states
        }
        return tuple(playback(states, r['trigger'], self.sources) for r in self.rules)

    def close(self):
        if self.cancel:
            self.cancel()
            self.cancel = None

    def change(self, event):
        if not event.data.get('entity_id', '').startswith('media_player.'):
            return
        values = self.read()
        if values == self.pending:
            return
        self.close()
        self.pending = values
        if values == self.current:
            return
        if time.monotonic() < self.zone._accept_inputs_after:
            self.current = values
            return
        delays = [r['trigger']['debounce'] for r, old, new in zip(self.rules, self.current, values)
                  if old != new]
        self.scheduled = self.stamp()
        self.cancel = self.later(max(delays), self.apply)

    def stamp(self):
        z = self.zone
        return z._generation, z._desired_on, z._brightness_pct, z._kelvin

    def apply(self, _now):
        self.cancel = None
        z = self.zone
        before, self.current = self.current, self.pending
        if (not z._is_added or not z.management_enabled or z._behaviors.active
                or z._sleep_active or z._held_control or z._held_scheme_attributes()
                or time.monotonic() < z._manual_until):
            self.original = self.owner = None
            return
        if self.scheduled != self.stamp() or (self.owner and self.owner != self.stamp()):
            self.original = self.owner = None
            return
        # A player disappearing does not mean stop. Keep the existing session
        # until a known state arrives, without replaying on reconnect.
        if self.owner and self.current[self.origin] is None:
            return
        for state in ORDER:
            for i, rule in enumerate(self.rules):
                t = rule['trigger']
                if self.current[i] != state or t['playback'] != state:
                    continue
                if before[i] == state or (before[i] is None and self.owner):
                    return
                stamp = self.stamp()
                if not z._fire_rule(rule, reason='media'):
                    continue
                if self.original is None and t['restore'] and state in ('playing', 'paused'):
                    self.original = stamp[1:]
                    self.origin = i
                if state in ('off', 'idle'):
                    self.original = None
                self.owner = self.stamp() if self.original else None
                return
        if self.original and self.current[self.origin] in ('idle', 'off', 'outside'):
            on, brightness, kelvin = self.original
            self.original = self.owner = None
            z._set_desired(on, brightness_pct=brightness, kelvin=kelvin, reason='media_restore')
