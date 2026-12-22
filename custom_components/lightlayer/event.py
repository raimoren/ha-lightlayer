"""Home Assistant events for verified physical controls and light lifecycles."""
from __future__ import annotations

from hashlib import sha256
import time

from homeassistant.components.event import EventDeviceClass, EventEntity
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN
from .runtime_entities import RuntimeObserver, lifecycle
from .gesture_events import ENTITIES, exposed_gestures


async def async_setup_entry(hass, entry, async_add_entities):
    """Deduplicate by endpoint, independent of any target light or behavior."""
    from .runtime_entities import async_add_lifecycle_entities

    data = {**entry.data, **entry.options}
    controls = {}
    for channel in [*data.get('managed_lights', []), *data.get('standalone_controls', [])]:
        for index, (family, control) in enumerate(exposed_gestures(channel).items(), 1):
            name = f"LightLayer {channel.get('name', 'Control')} {index} gestures"
            _, types = controls.setdefault(family, (name, set()))
            types.update(control.event_types)
    prefix = f'{DOMAIN}_{entry.entry_id}_gesture_'
    entities = [GestureEvent(entry.entry_id, family, name, types, prefix)
                for family, (name, types) in controls.items()]
    active = {entity.unique_id for entity in entities}
    registry = er.async_get(hass)
    for row in er.async_entries_for_config_entry(registry, entry.entry_id):
        if (row.platform == DOMAIN and row.domain == 'event'
                and row.unique_id.startswith(prefix) and row.unique_id not in active):
            registry.async_remove(row.entity_id)
    if entities:
        async_add_entities(entities)
    async_add_lifecycle_entities(hass, entry, async_add_entities)


class GestureEvent(EventEntity):
    """A normalized event stream. Never expose raw MQTT topics as attributes."""

    _attr_device_class = EventDeviceClass.BUTTON
    _attr_should_poll = False

    def __init__(self, entry_id, family, name, event_types, prefix):
        self._key = (entry_id, family)
        self._attr_unique_id = prefix + sha256(family.encode()).hexdigest()[:32]
        self._attr_name = name
        self._attr_event_types = sorted(event_types)
        self._last_hold = None

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        entities = self.hass.data.setdefault(DOMAIN, {}).setdefault(ENTITIES, {})
        entities[self._key] = self

        @callback
        def unsubscribe():
            if entities.get(self._key) is self:
                entities.pop(self._key)

        self.async_on_remove(unsubscribe)

    @callback
    def publish(self, event_type, method, count):
        """Suppress repeated hold heartbeats for controls with paired releases."""
        if event_type not in self._attr_event_types:
            return
        previous = self._last_hold
        self._last_hold = None
        if event_type == 'long_press' and 'release' in self._attr_event_types:
            # Recover from a lost release after the same idle gap as step dimming.
            self._last_hold = time.monotonic()
            if previous is not None and self._last_hold - previous <= 3:
                return
        self._trigger_event(event_type, {'method': method, 'count': count})
        self.async_write_ha_state()



class EffectEvent(RuntimeObserver, EventEntity):
    """Terminal effect outcomes, kept separate from physical button gestures."""

    _attr_event_types = ['completed', 'cancelled', 'failed', 'skipped']

    @callback
    def refresh(self, zone, event, details):
        available = self.enabled(zone)
        result = lifecycle(zone, event, details) if available else None
        if result is None and available == self._attr_available:
            return
        self._attr_available = available
        if result:
            self._trigger_event(*result)
        self.async_write_ha_state()
