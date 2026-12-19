"""HA-native mode selector. Mode changes do not reload the controller."""
from homeassistant.components.select import SelectEntity
from homeassistant.core import callback
from .const import DOMAIN, HOME_MODES, MODE_EVENT
from .runtime import home_mode, set_home_mode

async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([HouseMode(entry)])

class HouseMode(SelectEntity):
    _attr_should_poll = False
    _attr_options = list(HOME_MODES)
    _attr_name = 'LightLayer Home Mode'
    _attr_icon = 'mdi:home-switch'

    def __init__(self, entry):
        self._entry = entry
        self._attr_unique_id = f'{DOMAIN}_{entry.entry_id}_home_mode'

    @property
    def current_option(self):
        return home_mode(self._entry)

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        @callback
        def changed(event):
            if event.data.get('entry_id') == self._entry.entry_id:
                self.async_write_ha_state()
        self.async_on_remove(self.hass.bus.async_listen(MODE_EVENT, changed))

    async def async_select_option(self, option):
        set_home_mode(self.hass, self._entry, option)
        self.async_write_ha_state()
