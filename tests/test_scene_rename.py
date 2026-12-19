"""External scenes remain usable and registry renames repair their references.

LightLayer does not expose a scene-renaming endpoint.
"""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, AsyncMock, patch
from test_registry_sync import zone
from test_runtime import FakeHA
from lightlayer_runtime_test.panel_api import ws_entity_preview, register_ws
from lightlayer_runtime_test.registry_sync import RegistrySync


class SceneReferenceTests(unittest.IsolatedAsyncioTestCase):
    async def test_external_registry_rename_updates_local_and_shared_scene_actions(self):
        h = FakeHA()
        old, new = 'scene.old', 'scene.new'
        z = zone()
        rule = {'id': 'scene_rule', 'name': 'Run scene', 'enabled': True,
                'trigger': {'type': 'home_mode', 'mode': 'home'},
                'action': {'type': 'scene', 'scene_entity': old}, 'when': {}}
        z['rules'].append(rule)
        h.entry.data = {'managed_lights': [z], 'shared_behaviors': [{**rule, 'id': 'shared_scene', 'targets': ['room']}]}
        h.entry.state = NS(value='loaded')
        h.config_entries.async_reload = AsyncMock(return_value=True)
        await RegistrySync(h).apply([(old, new, False)])
        self.assertEqual(h.entry.options['managed_lights'][0]['rules'][-1]['action']['scene_entity'], new)
        self.assertEqual(h.entry.options['shared_behaviors'][0]['action']['scene_entity'], new)
        h.services.async_call.assert_not_called()

    async def test_external_scene_is_not_renameable_in_slc(self):
        h, connection = FakeHA(), Mock()
        with patch('lightlayer_runtime_test.panel_api.er.async_get') as registry, patch('lightlayer_runtime_test.panel_api.entity_manager') as manager:
            registry.return_value.async_get.return_value = NS(platform='homeassistant')
            await ws_entity_preview(h, connection, {'id': 1, 'entity_id': 'scene.old', 'registry_id': 'x', 'name': 'New', 'rename_id': True})
            connection.send_error.assert_called_once()
            manager.assert_not_called()

    def test_retired_endpoint_absent(self):
        from lightlayer_runtime_test import panel_api, registry_sync
        self.assertFalse(hasattr(panel_api, 'ws_rename_scene'))
        self.assertFalse(hasattr(registry_sync, 'rename_scene_entity'))
