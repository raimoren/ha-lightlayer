"""Group dispatch against fake HA registry, bridge and output feedback."""
import json
import sys
from types import SimpleNamespace as NS
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock, patch

from test_runtime import DEFAULTS, FakeHA, SmartZone
from lightlayer_runtime_test.native_groups import BridgeInventory


class GroupTests(IsolatedAsyncioTestCase):
    def setUp(self):
        h = self.h = FakeHA()
        self.targets = ['light.a', 'light.b']
        self.entries = {}
        for eid in [*self.targets, 'light.room']:
            self.entries[eid] = NS(platform='hue', unique_id=eid[6:], config_entry_id='bridge', disabled_by=None)
            h.states[eid] = NS(entity_id=eid, state='on', attributes={
                'supported_color_modes': ['color_temp'], 'supported_features': 32,
                'brightness': 120, 'color_temp_kelvin': 3000})
        h.states['light.room'].attributes.update(is_hue_group=True, entity_id=self.targets)
        h.states.async_all = lambda domain: list(h.states.values())
        self.enterContext(patch.object(sys.modules['homeassistant.helpers.entity_registry'],
                                      'async_get', return_value=NS(async_get=self.entries.get)))
        z = self.z = SmartZone(h, 'test', {**DEFAULTS, 'lights': self.targets,
                              'native_group_commands': True, 'verify_attempts': 1})
        z._is_added = True
        z.async_write_ha_state = Mock()
        z._brightness_pct = 50
        z._kelvin = 3200

    def calls(self):
        return [c.args[2]['entity_id'] for c in self.h.services.async_call.await_args_list]

    async def test_hue_membership_collections(self):
        for kind in (list, tuple, set, frozenset):
            for extra in ([], ['light.extra']):
                with self.subTest(kind=kind, extra=extra):
                    members = kind(self.targets + extra)
                    self.h.services.async_call.reset_mock()
                    with patch.dict(self.h.states['light.room'].attributes, entity_id=members):
                        await self.z._apply_lights(True, 2, self.z._generation)
                    self.assertCountEqual(self.calls(), self.targets if extra else ['light.room'])

    async def test_native_fade_then_membership_changes(self):
        z = self.z
        await z._apply_lights(True, 2, z._generation)
        self.assertEqual(self.calls(), ['light.room'])
        self.assertEqual(self.h.services.async_call.await_args.args[2]['transition'], 2)
        self.assertEqual(set(z._output_intents), set(self.targets))
        self.h.states['light.room'].attributes['entity_id'] = [*self.targets, 'light.extra']
        await z._apply_lights(True, 2, z._generation)
        self.assertCountEqual(self.calls()[1:], self.targets)

    async def test_skip_uncertain_or_nonidentical(self):
        z = self.z
        for members in (None, 'light.a', ['light.a'] * 2, ['light.a', {}], ['light.a']):
            with patch.dict(self.h.states['light.room'].attributes, entity_id=members):
                self.assertIsNone(z._group_plan(self.targets, True, 2, z._generation))
        for changes in [{'delay_ms': 1}, {'native_group_commands': False},
                        *[{'per_light': {'light.b': {key: value}}} for key, value in
                          [('extra_delay_ms', 1), ('brightness_scale', 70), ('fade_in', 1)]]]:
            with patch.dict(z._settings, changes):
                self.h.services.async_call.reset_mock()
                await z._apply_lights(True, 2, z._generation)
                self.assertCountEqual(self.calls(), self.targets)
        self.assertIsNone(z._group_plan(self.targets, False, 2, z._generation))
        self.entries['light.b'].config_entry_id = 'other'
        self.assertIsNone(z._group_plan(self.targets, True, 2, z._generation))
        self.entries['light.b'].config_entry_id = 'bridge'
        self.h.states['light.a'].attributes['supported_features'] = 0
        self.assertIsNone(z._group_plan(self.targets, True, 2, z._generation))

    async def test_partial_error_retries_only_missing_bulb(self):
        z = self.z
        z._settings.update(verify_outputs=True, verify_timeout=.01)
        def deliver(domain, operation, data, **kwargs):
            if data['entity_id'] == 'light.room':
                self.h.states['light.a'].state = 'off'
                raise TimeoutError()
            self.h.states[data['entity_id']].state = 'off'
        self.h.services.async_call.side_effect = deliver
        await z._apply_lights(False, 0, z._generation)
        self.assertEqual(self.calls(), ['light.room', 'light.b'])
        self.assertTrue(all(z._output_intents[e]['confirmed'] for e in self.targets))

    async def test_zigbee_requires_bridge_endpoints_and_ha_members(self):
        inv = self.z._bridge_inventory = BridgeInventory()
        addresses = ['0x0000000000000001', '0x0000000000000002']
        ids = [addr + '_light_zigbee2mqtt' for addr in addresses]
        for entry, uid in zip(self.entries.values(), [*ids, '12_light_zigbee2mqtt']):
            entry.platform, entry.unique_id = 'mqtt', uid
        group = NS(member_entity_ids=self.targets, member_unique_ids=ids)
        self.enterContext(patch.dict(sys.modules, {'homeassistant.helpers.group':
            NS(get_group_entities=lambda hass: {'light.room': NS(group=group)})}))
        def send(kind, data):
            inv.receive(NS(topic='zigbee2mqtt/bridge/'+kind, payload=json.dumps(data)))
        send('state', {'state': 'online'})
        send('devices', [{'ieee_address': a, 'endpoints': {'1': {'clusters': {'input': ['genOnOff']}}}}
                         for a in addresses])
        members = [{'ieee_address': a, 'endpoint': 1} for a in addresses]
        send('groups', [{'id': 12, 'members': members}])
        def plan():
            return self.z._group_plan(self.targets, True, 1, self.z._generation)
        self.assertIsNotNone(plan())
        group.member_unique_ids = ids + ['unknown']
        self.assertIsNone(plan())
        group.member_unique_ids = ids
        members[1]['endpoint'] = 2
        send('groups', [{'id': 12, 'members': members}])
        self.assertIsNone(plan())
        send('groups', [{'id': 12, 'members': []}])
        self.assertIsNone(plan())
        send('state', {'state': 'offline'})
        self.assertFalse(inv.devices)
