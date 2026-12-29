"""Read-only import preview and advisory HA reference checks."""
import copy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_runtime import FakeHA, DEFAULTS
from lightlayer_runtime_test.panel_api import ws_import_preview, ws_import_backup


def zone(key, name, entity):
    return {**DEFAULTS, 'key': key, 'name': name, 'lights': [entity], 'behaviors': [], 'rules': []}


class ImportPreviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_preview_reports_merge_create_and_advisory_missing_references(self):
        h = FakeHA()
        original = zone('office', 'Old office', 'light.existing')
        h.entry.data = {'managed_lights': [original]}
        h.config_entries.async_reload = AsyncMock(return_value=True)
        updated = zone('office', 'New office', 'light.existing')
        new = zone('hall', 'Hall', 'light.missing')
        new['sources'] = [{'kind': 'mqtt_device', 'device_id': 'gone-device', 'subtype': 'toggle'}]
        new['behaviors'] = [{'id': 'motion', 'type': 'motion', 'name': 'Presence', 'enabled': True,
                             'motion_entity': 'binary_sensor.registered', 'lux_entity': 'sensor.missing'}]
        rule = {'id': 'shared', 'name': 'Shared rule', 'targets': ['hall'], 'trigger': {'type': 'entity', 'entity_id': 'switch.missing', 'to': 'off'}, 'when': {}, 'action': {'type': 'off'}}
        backup = {'schema_version': 4, 'managed_lights': [updated, new], 'shared_behaviors': [rule]}
        h.states['light.existing'] = SimpleNamespace(state='on')
        c = Mock()
        with patch('homeassistant.helpers.entity_registry.async_get') as reg, patch('homeassistant.helpers.device_registry.async_get') as dev:
            reg.return_value.async_get.side_effect = lambda eid: SimpleNamespace(platform='mqtt', disabled_by='user') if eid=='binary_sensor.registered' else None
            dev.return_value.async_get.return_value = None
            await ws_import_preview(h, c, {'id':1, 'entry_id':'demo', 'backup': backup})
            c.send_error.assert_not_called()
            r = c.send_result.call_args.args[1]
            self.assertEqual(r['lights'][0]['existing_name'], 'Old office')
            self.assertEqual(r['lights'][0]['warnings'], [])
            self.assertIsNone(r['lights'][1]['existing_name'])
            self.assertEqual({(w['kind'], w['id']) for w in r['lights'][1]['warnings']}, {
                ('missing_entity', 'light.missing'), ('missing_entity', 'sensor.missing'),
                ('unavailable_entity', 'binary_sensor.registered'), ('missing_device', 'gone-device')})
            self.assertEqual(r['shared_warnings'], [[{'kind':'missing_entity','id':'switch.missing'}]])
            self.assertEqual(r['existing_keys'], ['office'])
            self.assertEqual(h.entry.options, {})
            h.config_entries.async_reload.assert_not_called()
            h.services.async_call.assert_not_called()
            # Missing HA entities/devices do not prevent importing the selected new light.
            c.reset_mock()
            await ws_import_backup(h, c, {'id':2, 'entry_id':'demo', 'backup': {'schema_version':4, 'managed_lights':[new]}, 'revision':r['revision']})
            c.send_error.assert_not_called()
            self.assertEqual(c.send_result.call_args.args[1]['created'], 1)
            self.assertEqual(h.entry.options['managed_lights'][0], original)
            h.services.async_call.assert_not_called()
            # A second import using the old reviewed revision must be rejected.
            c.reset_mock()
            await ws_import_backup(h, c, {'id':3,'entry_id':'demo','backup':backup,'revision':r['revision']})
            c.send_error.assert_called_once()
            self.assertIn('Configuration changed', c.send_error.call_args.args[2])

    async def test_normalized_preview_distinguishes_new_updated_and_unchanged(self):
        h = FakeHA()
        original = zone('office', 'Office', 'light.office')
        bedroom = zone('bedroom', 'Bedroom', 'light.bedroom')
        bedroom['rules'] = [{'id':'r_one', 'name':'On', 'trigger':{'type':'entity',
                            'entity_id':'switch.wall', 'to':'on'}, 'action':{'type':'on'}}]
        h.entry.data = {'managed_lights': [original, bedroom]}
        # A compact JSON with omitted defaults and reordered object keys is equivalent.
        same = {'lights':['light.office'], 'name':'Office', 'key':'office'}
        changed = copy.deepcopy(bedroom)
        changed['rules'][0]['action']['type'] = 'off'
        new = zone('hall', 'Hall', 'light.hall')
        backup = {'schema_version':4, 'managed_lights':[same, changed, new]}
        c = Mock()
        await ws_import_preview(h, c, {'id':1, 'entry_id':'demo', 'backup':backup})
        c.send_error.assert_not_called()
        result = c.send_result.call_args.args[1]
        self.assertEqual([z.get('status') for z in result['lights']], ['unchanged','update','new'])
        h.config_entries.async_reload = AsyncMock(return_value=True)
        c.reset_mock()
        await ws_import_backup(h,c,{'id':2,'entry_id':'demo','backup':backup,'revision':result['revision']})
        c.send_error.assert_not_called()
        result = c.send_result.call_args.args[1]
        self.assertEqual((result['created'], result['updated'], result.get('unchanged')), (1,1,1))
        self.assertEqual(h.entry.options['managed_lights'][0], original)
        self.assertEqual(h.entry.options['managed_lights'][1]['rules'][0]['action']['type'], 'off')

    async def test_import_preserves_custom_id(self):
        h = FakeHA()
        h.entry.data = {'managed_lights':[zone('office','Office','light.office')]}
        h.config_entries.async_reload = AsyncMock(return_value=True)
        backup = {'schema_version':4, 'managed_lights':[zone('office','Studio','light.office')]}
        c = Mock()
        with patch('lightlayer_runtime_test.registry_sync.er.async_get') as get:
            registry = get.return_value
            registry.async_get_entity_id.return_value = 'light.custom'
            registry.async_get.return_value = None
            await ws_import_backup(h,c,{'id':1,'entry_id':'demo','backup':backup,'revision':''})
            c.send_error.assert_not_called()
            registry.async_update_entity.assert_called_once_with('light.custom', name='Studio')

    async def test_import_only_unchanged_lights_does_not_reload_or_write(self):
        h = FakeHA()
        h.entry.data = {'managed_lights': [zone('office','Office','light.office')]}
        h.config_entries.async_reload = AsyncMock(return_value=True)
        c = Mock()
        backup = {'schema_version':4, 'managed_lights':[{'key':'office','name':'Office','lights':['light.office']}]}
        await ws_import_backup(h,c,{'id':1,'entry_id':'demo','backup':backup,'revision':''})
        c.send_error.assert_not_called()
        result = c.send_result.call_args.args[1]
        self.assertEqual((result['created'],result['updated'],result.get('unchanged')), (0,0,1))
        self.assertEqual(h.entry.options, {})
        h.config_entries.async_reload.assert_not_called()

    async def test_preview_rejects_duplicate_keys_without_modifying_configuration(self):
        h = FakeHA(); c = Mock()
        z = zone('office', 'Office', 'light.office')
        await ws_import_preview(h,c,{'id':1,'entry_id':'demo','backup':{'schema_version':4,'managed_lights':[z,copy.deepcopy(z)]}})
        self.assertIn('Duplicate zone key',c.send_error.call_args.args[2]); self.assertEqual(h.entry.options,{})
        h.services.async_call.assert_not_called()
