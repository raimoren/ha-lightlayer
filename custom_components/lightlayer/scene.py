"""Native Home Assistant activation for scenes with saved targets."""
from homeassistant.components.scene import Scene
from homeassistant.exceptions import HomeAssistantError
from .const import DOMAIN
from .scene_runtime import runtime


async def async_setup_entry(hass, entry, async_add_entities):
    manager = runtime(hass,entry.entry_id)
    entities = {}

    def sync():
        for sid in entities.keys() - manager.scenes.keys():
            entity = entities.pop(sid)
            if entity.hass:
                hass.async_create_task(entity.async_remove(force_remove=True))
        for sid, row in manager.scenes.items():
            if sid not in entities:
                entities[sid] = LightingScene(manager,sid,row['name'])
                async_add_entities([entities[sid]])
            elif entities[sid].name != 'LightLayer '+row['name']:
                entities[sid].rename(row['name'])

    manager.listeners.add(sync)
    entry.async_on_unload(lambda:manager.listeners.discard(sync))
    sync()


class LightingScene(Scene):
    _attr_should_poll = False

    def __init__(self, manager, sid, name):
        self.manager, self.sid = manager,sid
        self._attr_unique_id = f'{DOMAIN}_{manager.entry.entry_id}_scene_{sid}'
        self._attr_name = 'LightLayer '+name

    def rename(self, name):
        self._attr_name = 'LightLayer '+name
        if self.hass:
            self.async_write_ha_state()

    async def async_activate(self, **kwargs):
        try:
            self.manager.start(self.sid,'ha_scene')
        except ValueError as exc:
            raise HomeAssistantError(str(exc)) from exc
