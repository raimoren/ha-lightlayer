"""HA-native mode selector. Mode changes do not reload the controller."""
from homeassistant.components.select import SelectEntity
from homeassistant.core import callback
from .const import DOMAIN, HOME_MODES, MODE_EVENT
from .runtime import home_mode, set_home_mode

async def async_setup_entry(hass, entry, async_add_entities):
    from .scene_runtime import runtime
    async_add_entities([HouseMode(entry),SceneChoice(runtime(hass,entry.entry_id))])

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


class SceneChoice(SelectEntity):
    _attr_should_poll = False
    _attr_name = 'LightLayer Scene'
    _attr_icon = 'mdi:movie-open'

    def __init__(self, manager):
        self.manager = manager
        self._attr_unique_id = f'{DOMAIN}_{manager.entry.entry_id}_scene_choice'

    @property
    def options(self):
        from .scene_plan import IDLE
        return [IDLE, *(s['name'] for s in self.manager.scenes.values())]

    @property
    def current_option(self):
        from .scene_plan import IDLE
        return self.manager.active['name'] if self.manager.active else IDLE

    @property
    def extra_state_attributes(self):
        return {'controller_id':self.manager.entry.entry_id,
                'active_scene_ids': list(self.manager.active_ids),
                'active_scenes': [self.manager.scenes[s]['name'] for s in self.manager.active_ids],
                'waiting_scene_ids': [s for s in self.manager.runs if s not in self.manager.active_ids],
                'override_scene_ids': [s for s,r in self.manager.runs.items() if r.override],
                'scene_by_light': {z._settings['key']:self.manager.scenes[s]['name']
                                   for z,s in self.manager.winners.items()},
                'active_scene_id':self.manager.active['id'] if self.manager.active else None}

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.manager.listeners.add(self.async_write_ha_state)
        self.async_on_remove(lambda:self.manager.listeners.discard(self.async_write_ha_state))

    async def async_select_option(self, option):
        from homeassistant.exceptions import HomeAssistantError
        from .scene_plan import IDLE
        if option==IDLE:
            self.manager.stop('selector')
            return
        try:
            self.manager.start(next(sid for sid,s in self.manager.scenes.items() if s['name']==option),'selector')
        except (ValueError, StopIteration) as exc:
            raise HomeAssistantError('Scene unavailable') from exc
