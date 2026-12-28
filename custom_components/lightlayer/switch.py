"""Opt-in switches backed by the same persisted flags as the behavior editor."""
from copy import deepcopy
from hashlib import sha256
import json

from homeassistant.components.switch import SwitchEntity
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN


def exposed(data):
    """IDs are scoped to a container. Names and list order may change."""
    for collection in ('managed_lights', 'standalone_controls'):
        for zone in data.get(collection, []):
            for field in ('rules', 'behaviors'):
                for rule in zone.get(field, []):
                    if rule.get('expose_switch') is True and rule.get('id'):
                        yield (collection, zone['key'], field, rule['id']), zone['name'], rule
    for rule in data.get('shared_behaviors', []):
        if rule.get('expose_switch') is True and rule.get('id'):
            yield ('shared_behaviors', '', '', rule['id']), 'Common', rule


async def async_setup_entry(hass, entry, async_add_entities):
    prefix = f'{DOMAIN}_{entry.entry_id}_behavior_'
    entities = [BehaviorSwitch(entry, prefix, key, name, rule)
                for key, name, rule in exposed({**entry.data, **entry.options})]
    active = {entity.unique_id for entity in entities}
    registry = er.async_get(hass)
    for row in er.async_entries_for_config_entry(registry, entry.entry_id):
        if (row.platform == DOMAIN and row.domain == 'switch'
                and row.unique_id.startswith(prefix) and row.unique_id not in active):
            registry.async_remove(row.entity_id)
    if entities:
        async_add_entities(entities)


    from .scene_runtime import runtime
    manager = runtime(hass, entry.entry_id)
    if not manager:
        return
    scene_prefix = f'{DOMAIN}_{entry.entry_id}_scene_switch_'
    switches = {}

    def sync():
        if not manager.initialized:
            return
        wanted = {sid: s for sid, s in manager.scenes.items()
                  if s.get('expose_switch') and s['duration_mode'] != 'once'}
        for sid in switches.keys() - wanted.keys():
            entity = switches.pop(sid)
            if entity.hass:
                hass.async_create_task(entity.async_remove(force_remove=True))
        for sid, scene in wanted.items():
            if sid not in switches:
                switches[sid] = SceneSwitch(manager, sid, scene_prefix)
                async_add_entities([switches[sid]])
            else:
                switches[sid].refresh()

    def initialize():
        # Clean up switches disabled while the controller was unloaded.
        if not manager.initialized:
            return
        manager.listeners.discard(initialize)
        manager.listeners.add(sync)
        sync()
        for row in er.async_entries_for_config_entry(registry, entry.entry_id):
            if (row.platform == DOMAIN and row.domain == 'switch'
                    and row.unique_id.startswith(scene_prefix)
                    and row.unique_id[len(scene_prefix):] not in switches):
                registry.async_remove(row.entity_id)

    manager.listeners.add(initialize)
    entry.async_on_unload(lambda: manager.listeners.difference_update((sync, initialize)))
    initialize()


class SceneSwitch(SwitchEntity):
    _attr_should_poll = False

    def __init__(self, manager, sid, prefix):
        self.manager, self.sid = manager, sid
        self._attr_unique_id = prefix + sid
        self._attr_name = 'LightLayer · ' + manager.scenes[sid]['name']

    @property
    def is_on(self):
        return self.manager.status(self.sid) == 'active'

    @property
    def extra_state_attributes(self):
        return {'scene_status': self.manager.status(self.sid),
                'scene_id': self.sid, 'controller_id': self.manager.entry.entry_id}

    def refresh(self):
        self._attr_name = 'LightLayer · ' + self.manager.scenes[self.sid]['name']
        if self.hass:
            self.async_write_ha_state()

    def _command(self, action):
        from homeassistant.exceptions import HomeAssistantError
        try:
            self.manager.command(self.sid, action)
        except ValueError as exc:
            raise HomeAssistantError(str(exc)) from exc

    async def async_turn_on(self, **kwargs):
        self._command('activate')

    async def async_turn_off(self, **kwargs):
        self._command('deactivate')

    async def async_toggle(self, **kwargs):
        self._command('toggle')


class BehaviorSwitch(SwitchEntity):
    _attr_should_poll = False

    def __init__(self, entry, prefix, key, name, rule):
        self._entry = entry
        self._key = key
        self._attr_unique_id = prefix + sha256(json.dumps(key).encode()).hexdigest()
        self._attr_name = f"LightLayer {name} · {rule['name']}"
        self._attr_is_on = rule.get('enabled', True)
        self._attr_extra_state_attributes = {'lightlayer_behavior_controller': entry.entry_id}

    async def async_turn_on(self, **kwargs):
        await self._set_enabled(True)

    async def async_turn_off(self, **kwargs):
        await self._set_enabled(False)

    async def _set_enabled(self, value):
        from .panel_api import (_apply_options, _normalized_control, _normalized_zone,
                                normalize_shared_rules)
        data = deepcopy({**self._entry.data, **self._entry.options})
        rule = next((r for key, _, r in exposed(data) if key == self._key), None)
        if rule is None:
            raise ValueError('This behavior is no longer exposed')
        if rule.get('enabled', True) == value:
            return
        rule['enabled'] = value
        collection, key, _, _ = self._key
        if collection == 'shared_behaviors':
            normalize_shared_rules(data[collection], data.get('managed_lights', []))
        else:
            zone = next(z for z in data[collection] if z['key'] == key)
            validate = _normalized_control if collection == 'standalone_controls' else _normalized_zone
            validate(zone, key)
        # Reload replaces this entity. Never publish optimistic state on an old instance.
        await _apply_options(self.hass, self._entry, {collection: data[collection]}, behavior_toggle=True)
