"""HA registry stays authoritative for room assignments, including concurrent edits."""
import unittest
from unittest.mock import Mock, AsyncMock, patch
from types import SimpleNamespace
from test_runtime import FakeHA, DEFAULTS
from lightlayer_runtime_test import panel_api

class AreaSaveTests(unittest.IsolatedAsyncioTestCase):
    async def run_save(self,actual,requested,edit,baseline):
        h=FakeHA(); previous={**DEFAULTS,'name':'Room','key':'a','lights':['light.a'],'sources':[],'relay_outputs':[],'area_id':'old'}
        h.entry.data={'managed_lights':[previous]}; c=Mock()
        registry=Mock();registry.async_get.return_value=None
        h.config_entries.async_reload=AsyncMock(return_value=True)
        args={'id':1,'entry_id':'demo','light_key':'a','zone':{**previous,'area_id':requested},'revision':panel_api._revision([previous]),'area_changed':edit,'expected_area':baseline}
        with patch.object(panel_api,'_zone_entity_area',return_value=actual),patch.object(panel_api,'_set_zone_entity_area',return_value=True) as assign,patch.object(panel_api.er,'async_get',return_value=registry),patch.object(panel_api.ar,'async_get',return_value=Mock()):
            await panel_api.ws_save_zone(h,c,args)
            return c,assign,h

    async def test_unrelated_save_adopts_actual_ha_area_not_stale_preference(self):
        c,assign,h=await self.run_save('new','old',False,'old')
        c.send_error.assert_not_called();assign.assert_not_called()
        self.assertEqual(h.entry.options['managed_lights'][0]['area_id'],'new')

    async def test_explicit_reselect_old_saved_area_still_moves_from_current_ha_area(self):
        c,assign,h=await self.run_save('new','old',True,'new')
        c.send_error.assert_not_called();assign.assert_called_once_with(h,'demo','a','old')

    async def test_concurrent_area_edit_does_not_overwrite(self):
        c,assign,h=await self.run_save('new','another',True,'old')
        c.send_error.assert_called_once();assign.assert_not_called()
        h.config_entries.async_reload.assert_not_called()

class HoldReferenceTests(unittest.TestCase):
    def test_renaming_native_event_updates_hold_and_release_binding(self):
        from lightlayer_runtime_test.registry_sync import rewrite_references
        old,new='event.old','event.new'
        config={'managed_lights':[{'sources':[{'kind':'event','entity_id':old,'remote_role':'button_1'}],
            'rules':[{'trigger':{'type':'input','source':'event|event.old|matter'},'action':{'type':'smart_hold','release_source':'event|event.old|matter'}}]}]}
        result=rewrite_references(config,old,new)
        rule=result['managed_lights'][0]['rules'][0]
        self.assertEqual(rule['trigger']['source'],'event|event.new|matter')
        self.assertEqual(rule['action']['release_source'],'event|event.new|matter')

class AreaImportTests(unittest.IsolatedAsyncioTestCase):
    async def test_backup_current_ha_area_is_unchanged_even_if_saved_preference_stale(self):
        h=FakeHA();old={**DEFAULTS,'name':'Room','key':'a','lights':['light.a'],'sources':[],'relay_outputs':[],'area_id':'old'}
        h.entry.data={'managed_lights':[old]};h.config_entries.async_reload=AsyncMock(return_value=True)
        registry=Mock();registry.async_get_entity_id.return_value='light.virtual_a';registry.async_get.return_value=SimpleNamespace(area_id='new')
        c=Mock();backup={'schema_version':4,'managed_lights':[{**old,'area_id':'new'}]}
        with patch.object(panel_api.er,'async_get',return_value=registry),patch.object(panel_api.ar,'async_get',return_value=Mock()):
            await panel_api.ws_import_preview(h,c,{'id':1,'entry_id':'demo','backup':backup})
            self.assertEqual(c.send_result.call_args.args[1]['lights'][0]['status'],'unchanged')
            await panel_api.ws_import_backup(h,c,{'id':2,'entry_id':'demo','backup':backup,'revision':''})
            self.assertEqual(c.send_result.call_args.args[1]['unchanged'],1)
            h.config_entries.async_reload.assert_not_called()

    async def test_import_explicit_room_assignment_applies_to_ha(self):
        h=FakeHA();old={**DEFAULTS,'name':'Room','key':'a','lights':['light.a'],'sources':[],'relay_outputs':[],'area_id':'old'}
        h.entry.data={'managed_lights':[old]};h.config_entries.async_reload=AsyncMock(return_value=True)
        registry=Mock();registry.async_get_entity_id.return_value='light.virtual_a';registry.async_get.return_value=SimpleNamespace(area_id='old')
        c=Mock();backup={'schema_version':4,'managed_lights':[{**old,'area_id':'new'}]}
        with patch.object(panel_api.er,'async_get',return_value=registry),patch.object(panel_api.ar,'async_get',return_value=Mock()),patch.object(panel_api,'_set_zone_entity_area',return_value=True) as assign:
            await panel_api.ws_import_backup(h,c,{'id':2,'entry_id':'demo','backup':backup,'revision':''})
            c.send_error.assert_not_called()
            self.assertEqual(c.send_result.call_args.args[1]['updated'],1)
            assign.assert_called_once_with(h,'demo','a','new')
