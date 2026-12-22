"""Optional per-light status for ordinary Home Assistant automations."""
from homeassistant.components.sensor import SensorEntity
from homeassistant.core import callback

from .runtime_entities import RuntimeObserver, add_runtime_entities, snapshot


async def async_setup_entry(hass, entry, async_add_entities):
    add_runtime_entities(hass, entry, async_add_entities, 'sensor', RuntimeSensor)


class RuntimeSensor(RuntimeObserver, SensorEntity):
    """Refresh on transitions and minute ticks, without recording fade steps."""

    _attr_native_value = None
    _attr_extra_state_attributes = None

    @callback
    def refresh(self, zone, event, details):
        available = self.enabled(zone)
        state, attrs = snapshot(zone) if available else (None, None)
        if state == self._attr_native_value and self._attr_extra_state_attributes:
            # Remaining time is a sample. The deadline provides a precise countdown.
            if (event != 'minute' and attrs.get('sleep_fade_ends_at') == self._attr_extra_state_attributes.get('sleep_fade_ends_at')):
                attrs['sleep_fade_remaining_seconds'] = self._attr_extra_state_attributes['sleep_fade_remaining_seconds']
        if (available, state, attrs) == (self._attr_available, self._attr_native_value, self._attr_extra_state_attributes):
            return
        self._attr_available = available
        self._attr_native_value = state
        self._attr_extra_state_attributes = attrs
        self.async_write_ha_state()
