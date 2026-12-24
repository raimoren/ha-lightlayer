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
