"""Opt-in backup scheme import and LightLayer-only manager boundary."""
import unittest
from unittest.mock import Mock, AsyncMock, patch
from types import SimpleNamespace
from test_runtime import FakeHA, DEFAULTS, DOMAIN
from test_lighting_schemes import zone, scheme
from lightlayer_runtime_test.panel_api import ws_import_backup, ws_entity_preview
from lightlayer_runtime_test.shared_model import merge_imported_profiles, materialize_channels

class ImportTests(unittest.IsolatedAsyncioTestCase):
    async def test_import_schemes_opt_in(self):
        h=FakeHA(); h.config_entries.async_reload=AsyncMock(return_value=True)
        h.entry.data={'managed_lights':[zone(),zone('outside')],'lighting_schemes':[scheme('outside_profile',['outside'])]}
        c=Mock(); msg={'id':1,'entry_id':'demo','backup':{'schema_version':4,'managed_lights':[zone(day_brightness=44)],'lighting_schemes':[scheme('p_main',['room'])]},'revision':''}
        await ws_import_backup(h,c,msg);c.send_error.assert_not_called();self.assertNotIn('lighting_schemes',h.entry.options)
        await ws_import_backup(h,c,{**msg,'import_profiles':True});c.send_error.assert_not_called()
        p=h.entry.options['lighting_schemes'];self.assertEqual({x['id']:x['targets'] for x in p},{'outside_profile':['outside'],'p_main':['room']})
        effective=materialize_channels(h.entry.options['managed_lights'],[],p);self.assertEqual(effective[0]['day_brightness'],63);h.services.async_call.assert_not_called()
    def test_import_refuses_outside_membership_or_changed_scheme(self):
        channels=[zone(),zone('outside')]; current=[scheme('p_main',['outside'])]
        for incoming in ([scheme('p_main',['room'],day_brightness=99)],[scheme('new',['outside'])]):
            with self.assertRaises(ValueError):merge_imported_profiles(current,incoming,channels,{'room'},DEFAULTS)
    def test_matching_profile_preserves_outside_members(self):
        p=merge_imported_profiles([scheme('p_main',['outside'])],[scheme('p_main',['room'])],[zone(),zone('outside')],{'room'},DEFAULTS)
        self.assertEqual(p[0]['targets'],['outside','room'])
    async def test_manager_blocks_external_target(self):
        h=FakeHA(); c=Mock()
        with patch('lightlayer_runtime_test.panel_api.er.async_get') as reg, patch('lightlayer_runtime_test.panel_api.entity_manager') as manager:
            reg.return_value.async_get.return_value=SimpleNamespace(platform='mqtt')
            await ws_entity_preview(h,c,{'id':1,'entity_id':'light.external','registry_id':'x','name':'New','rename_id':True})
            c.send_error.assert_called_once();manager.assert_not_called()
