"""Public beta checks: no identifiers in native diagnostics; admin API scope."""
import ast
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, AsyncMock, patch
from types import SimpleNamespace
from test_runtime import FakeHA, SmartZone, DEFAULTS, DOMAIN
from lightlayer_runtime_test.const import VERSION
from lightlayer_runtime_test.diagnostics import async_get_config_entry_diagnostics
from lightlayer_runtime_test.panel_api import register_ws, ws_save_zone, ws_import_backup
from lightlayer_runtime_test.light import async_setup_entry

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / 'custom_components/lightlayer'


class ReleaseTests(unittest.IsolatedAsyncioTestCase):
    def test_release_changes(self):
        from lightlayer_runtime_test.const import RELEASE_CHANGES
        self.assertEqual(RELEASE_CHANGES['version'], VERSION)
        self.assertNotEqual(RELEASE_CHANGES['since'], VERSION)
        issues = RELEASE_CHANGES['issues']
        self.assertTrue(issues and all(type(i) is int and i > 0 for i in issues))
        self.assertEqual(issues, sorted(set(issues)))

    async def test_native_diagnostics_does_not_contain_household_values(self):
        h = FakeHA()
        settings = {**DEFAULTS, 'name': 'PRIVATE_ROOM_NAME', 'key': 'PRIVATE_KEY',
                    'lights': ['light.private_bulb'], 'sources': [{'kind': 'entity', 'entity_id': 'binary_sensor.private_button'}],
                    'behaviors': [], 'rules': []}
        h.entry.data = {'managed_lights': [settings], 'name': 'PRIVATE_HOUSE', 'secret': 'PRIVATE_TOKEN'}
        z = SmartZone(h, 'demo', settings)
        z._record('target_error', detail='PRIVATE_ERROR')
        h.data[DOMAIN]['demo'] = [z]
        result = await async_get_config_entry_diagnostics(h, h.entry)
        raw = json.dumps(result)
        self.assertNotIn('PRIVATE_', raw)
        self.assertNotIn('private_bulb', raw)
        self.assertNotIn('private_button', raw)
        self.assertEqual(result['configuration']['managed_light_count'], 1)
        self.assertEqual(result['configuration']['input_kinds'], {'entity': 1})
        h.services.async_call.assert_not_called()

    async def test_native_diagnostics_when_unloaded(self):
        h = FakeHA()
        result = await async_get_config_entry_diagnostics(h, h.entry)
        self.assertEqual(result['runtime']['loaded_light_count'], 0)
        self.assertEqual(result['configuration']['managed_light_count'], 0)

    def test_registered_websocket_commands_require_admin(self):
        with patch('lightlayer_runtime_test.panel_api.websocket_api.async_register_command', create=True) as register:
            register_ws(Mock())
        names = {call.args[1].__name__ for call in register.call_args_list}
        self.assertNotIn('ws_rename_scene', names)
        self.assertIn('ws_entity_preview', names)
        functions = {n.name: n for n in ast.parse((COMPONENT/'panel_api.py').read_text()).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        for name in names:
            self.assertTrue(any(isinstance(d, ast.Attribute) and d.attr == 'require_admin' for d in functions[name].decorator_list), name)

    def test_switch_input_source_round_trip(self):
        from lightlayer_runtime_test.panel_api import _normalized_zone
        for auto in (True, False):
            source = dict(kind='z2m_action', topic='zigbee2mqtt/hall', subtype='toggle', auto_source=auto)
            zone = dict(name='Hall', lights=['light.hall'], sources=[source])
            saved = _normalized_zone(zone, 'hall')
            self.assertIs(_normalized_zone(saved, 'hall')['sources'][0]['auto_source'], auto)
            source['auto_source'] = 'false'
            with self.assertRaisesRegex(ValueError, 'automatic input source'):
                _normalized_zone(zone, 'hall')

    def test_release_version_consistent(self):
        self.assertEqual(json.loads((COMPONENT/'manifest.json').read_text())['version'], VERSION)
        self.assertEqual(VERSION, '1.2.0b1')

    async def test_generated_output_guard_save_import_and_startup(self):
        h = FakeHA()
        h.config_entries.async_reload = AsyncMock(return_value=True)
        z = {**DEFAULTS, 'name': 'Room', 'key': 'room', 'lights': ['light.managed'], 'behaviors': []}
        h.entry.data = {'managed_lights': []}
        conn = Mock()
        with patch('homeassistant.helpers.entity_registry.async_get') as reg:
            reg.return_value.async_get.side_effect = lambda eid: SimpleNamespace(platform=DOMAIN if eid=='light.managed' else 'mqtt')
            await ws_save_zone(h, conn, {'id':1,'entry_id':'demo','light_key':'','zone':z,'revision':''})
            self.assertIn('Generated LightLayer entities', conn.send_error.call_args.args[2])
            conn.reset_mock()
            await ws_import_backup(h, conn, {'id':2,'entry_id':'demo','backup':{'schema_version':4,'managed_lights':[z]},'revision':''})
            self.assertIn('Generated LightLayer entities', conn.send_error.call_args.args[2])
            self.assertEqual(h.entry.data['managed_lights'], [])
            h.entry.data['managed_lights'] = [z]
            add = Mock()
            with self.assertRaisesRegex(ValueError, 'Generated LightLayer entities'):
                await async_setup_entry(h, h.entry, add)
            add.assert_not_called()
            h.services.async_call.assert_not_called()
            h.config_entries.async_reload.assert_not_called()
