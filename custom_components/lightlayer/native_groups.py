"""Conservative group discovery. Never send directly to a bridge."""
import json
import re

from homeassistant.components import mqtt
from homeassistant.core import callback

class BridgeInventory:
    """Keep only member identities for the default Zigbee2MQTT base topic."""

    def __init__(self):
        self.groups = {}
        self.devices = {}
        self.online = False

    @callback
    def receive(self, message):
        kind = message.topic.rsplit('/', 1)[-1]
        if kind == 'state':
            self.online = False
        else:
            setattr(self, kind, {})
        try:
            if len(message.payload) > 4_194_304:
                return
            data = json.loads(message.payload)
            if kind == 'state':
                self.online = data.get('state') == 'online'
                return
            if not isinstance(data, list):
                return
            result = {}
            for row in data:
                if kind == 'groups':
                    key = str(row['id'])
                    members = [(m['ieee_address'], m['endpoint']) for m in row['members']]
                else:
                    key = row['ieee_address']
                    members = [int(i) for i, ep in row['endpoints'].items()
                               if 'genOnOff' in ep['clusters']['input']]
                if key in result:
                    return
                result[key] = members
            setattr(self, kind, result)
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            return
        finally:
            if kind == 'state' and not self.online:
                self.groups.clear()
                self.devices.clear()

    def matches(self, group_id, unique_ids):
        members = self.groups.get(group_id, [])
        return (self.online and len(members) == len(unique_ids)
                and {f'{addr}_light_zigbee2mqtt' for addr, _ in members} == unique_ids
                and all(re.fullmatch('0x[0-9a-f]{16}', addr)
                        and type(ep) is int and self.devices.get(addr) == [ep]
                        for addr, ep in members))


async def subscribe_inventory(hass, targets, unsubscribe):
    from homeassistant.helpers import entity_registry as er
    registry = er.async_get(hass)
    if not all((entry := registry.async_get(eid)) and entry.platform == 'mqtt'
               for eid in targets):
        return None
    inventory = BridgeInventory()
    for kind in ('state', 'devices', 'groups'):
        unsubscribe.append(await mqtt.async_subscribe(
            hass, f'zigbee2mqtt/bridge/{kind}', inventory.receive))
    return inventory


def _exact(items, expected):
    return len(items) == len(expected) and set(items) == expected


def _matches(hass, state, entry, targets, ids, inventory):
    if entry.platform == 'hue':
        attrs = state.attributes
        if not attrs.get('is_hue_group') or not _exact(attrs.get('entity_id', []), targets):
            return False
        bridge = hass.config_entries.async_get_entry(entry.config_entry_id).runtime_data
        lights = bridge.api.groups.grouped_light.get_lights(entry.unique_id)
        return _exact([light.id for light in lights], ids)
    match = re.fullmatch(r'([1-9][0-9]*)_light_zigbee2mqtt', entry.unique_id)
    if not match or not inventory or not inventory.matches(match[1], ids):
        return False
    from homeassistant.helpers.group import get_group_entities
    entity = get_group_entities(hass).get(state.entity_id)
    return (entity and entity.group and _exact(entity.group.member_unique_ids, ids)
            and _exact(entity.group.member_entity_ids, targets))


def find_group(hass, targets, inventory):
    """Check live membership on each dispatch, including unresolved members."""
    from homeassistant.helpers import entity_registry as er
    registry = er.async_get(hass)
    entries = [registry.async_get(eid) for eid in targets]
    if any(not e or e.disabled_by or not e.config_entry_id or not e.unique_id for e in entries):
        return None
    first = entries[0]
    ids = {e.unique_id for e in entries}
    if (first.platform not in ('hue', 'mqtt') or len(ids) != len(targets)
            or any(e.platform != first.platform or e.config_entry_id != first.config_entry_id
                   for e in entries)):
        return None
    for state in hass.states.async_all('light'):
        if state.entity_id in targets or state.state not in ('on', 'off'):
            continue
        entry = registry.async_get(state.entity_id)
        if (entry and not entry.disabled_by and entry.platform == first.platform
                and entry.config_entry_id == first.config_entry_id
                and _matches(hass, state, entry, set(targets), ids, inventory)):
            return state.entity_id
    return None
