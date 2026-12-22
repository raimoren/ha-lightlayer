"""Small opt-in snapshots and distinct lifecycle events, with no replay on setup."""
from __future__ import annotations

import logging
import time

from homeassistant.core import callback

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
OBSERVERS = '__runtime_observers'
OUTCOMES = {
    'behavior_wakeup_completed': 'completed', 'slow_off_completed': 'completed',
    'behavior_wakeup_cancelled': 'cancelled', 'slow_off_cancelled': 'cancelled',
    'behavior_skipped': 'skipped', 'behavior_wakeup_skipped': 'skipped',
    'motion_ignored_priority': 'skipped', 'behavior_failed': 'failed', 'slow_off_failed': 'failed',
}


def snapshot(zone):
    """Expose operational state, never raw messages, private errors or input IDs."""
    engine = zone._behaviors
    active = engine.active
    scheme = zone._scheme_status()
    deadlines = [engine.keys[rid] for rid in engine.timers if engine.keys.get(rid)]
    sleep = zone._sleep_snapshot()
    state = active['type'] if active else sleep['sleep_fade_mode'] if sleep['sleep_fade_active'] else 'idle'
    return state, {
        'active_behavior': active['name'] if active else None,
        'behavior_id': active['id'] if active else None,
        'manual_override_active': time.monotonic() < zone._manual_until,
        'occupancy_suspended': time.monotonic() < zone._occupancy_suspended_until,
        'lighting_scheme': zone._settings.get('active_lighting_scheme'),
        'scheme_period': scheme['scheme_period'],
        'scheme_override_active': scheme['scheme_override_active'],
        'scheme_override_attributes': scheme['scheme_override_attributes'],
        'sleep_fade_active': sleep['sleep_fade_active'],
        'sleep_fade_ends_at': sleep['sleep_fade_ends_at'],
        'sleep_fade_remaining_seconds': sleep['sleep_fade_remaining_seconds'],
        'next_wake_up': min(deadlines, default=None),
    }


def lifecycle(zone, event, details):
    reason = details.get('reason')
    if reason == 'unload' or zone._behaviors.closed:
        return None
    if event == 'behavior_stopped':
        if reason == 'error':
            return None  # The failure itself is reported separately.
        outcome = 'completed' if reason == 'condition_ended' else 'cancelled'
    else:
        outcome = OUTCOMES.get(event)
    if not outcome:
        return None
    active = zone._behaviors.active or {}
    if event.startswith('slow_off_'):
        effect = 'delayed_off' if zone._hold_off else 'slow_off'
    elif event.startswith('behavior_wakeup_'):
        effect = 'wake_up'
    elif event == 'motion_ignored_priority':
        effect = 'motion'
    else:
        effect = details.get('behavior_type') or ('while' if event == 'behavior_skipped' else active.get('type'))
    attrs = {'effect': effect, 'behavior': details.get('rule')}
    rid = details.get('behavior_id')
    if rid or (active and active['name'] == details.get('rule') and active['type'] == effect):
        attrs['behavior_id'] = rid or active['id']
    return outcome, attrs


def notify_runtime(zone, event=None, **details):
    """Observability must never affect output control, even on a failed HA write."""
    if not zone._settings.get('expose_runtime') or not zone._is_added:
        return
    observers = zone.hass.data.get(DOMAIN, {}).get(OBSERVERS, {})
    key = (zone._entry_id, zone._settings['key'])
    for domain in ('sensor', 'event'):
        entity = observers.get((*key, domain))
        if entity is not None:
            try:
                entity.refresh(zone, event, details)
            except Exception:
                _LOGGER.exception('Unable to publish LightLayer %s', domain)


class RuntimeObserver:
    _attr_should_poll = False
    _attr_available = False

    def __init__(self, entry_id, config, prefix, domain):
        self._key = (entry_id, config['key'], domain)
        self._attr_unique_id = prefix + config['key']
        suffix = 'status' if domain == 'sensor' else 'effects'
        self._attr_name = f"LightLayer {config['name']} {suffix}"

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        runtime = self.hass.data.setdefault(DOMAIN, {})
        registry = runtime.setdefault(OBSERVERS, {})
        registry[self._key] = self

        @callback
        def unsubscribe():
            if registry.get(self._key) is self:
                registry.pop(self._key, None)

        self.async_on_remove(unsubscribe)
        for zone in runtime.get(self._key[0], []):
            if zone._settings['key'] == self._key[1] and zone._is_added:
                self.refresh(zone, None, {})
                break

    @staticmethod
    def enabled(zone):
        return zone.management_enabled and not zone._behaviors.closed


def add_runtime_entities(hass, entry, async_add_entities, domain, cls):
    from homeassistant.helpers import entity_registry as er
    prefix = f'{DOMAIN}_{entry.entry_id}_runtime_'
    configs = {**entry.data, **entry.options}.get('managed_lights', [])
    entities = [cls(entry.entry_id, config, prefix, domain) for config in configs if config.get('expose_runtime') is True]
    active = {entity.unique_id for entity in entities}
    registry = er.async_get(hass)
    for row in er.async_entries_for_config_entry(registry, entry.entry_id):
        if (row.platform == DOMAIN and row.domain == domain and row.unique_id.startswith(prefix)
                and row.unique_id not in active):
            registry.async_remove(row.entity_id)
    if entities:
        async_add_entities(entities)


def async_add_lifecycle_entities(hass, entry, async_add_entities):
    from .event import EffectEvent
    add_runtime_entities(hass, entry, async_add_entities, 'event', EffectEvent)
