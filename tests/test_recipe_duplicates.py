"""Full-content duplicate decisions are explicit, persistent and stale-safe."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_runtime import FakeHA, Store
from lightlayer_runtime_test import panel_api as api
from lightlayer_runtime_test.switch_presets import (STORAGE_KEY, preset_library,
    duplicate_recipe_matches, recipe_content_key, matching_presets, preset_key)

def learned():
    return {'device':{'manufacturer':'SONOFF','model':'ZBMINIR2','model_id':'ZBMINIR2','hardware':'16','firmware':'1.1.1','integrations':['mqtt']},
            'kind':'mqtt_device','actions':['toggle','double_click'],'button':'','domain':'','entity_marker':'','edge':None,
            'gesture':'native','window_ms':650,'gap_ms':50,'modes':{'external_trigger_mode':['pulse']},'origin':'learned'}

class DuplicateTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        Store.data.pop(STORAGE_KEY,None)
        self.addCleanup(Store.data.pop,STORAGE_KEY,None)

    def test_exact_content_not_just_selector_and_transport(self):
        local=learned();official={**deepcopy(local),'origin':'community','actions':['double_click','toggle']}
        pair=duplicate_recipe_matches([local],[official])
        self.assertEqual(len(pair),1)
        self.assertEqual(recipe_content_key(local),recipe_content_key(official))
        for changed in (
            {'window_ms':700}, {'gap_ms':55}, {'gesture':'single','actions':['toggle']},
            {'kind':'z2m_action'}, {'modes':{'external_trigger_mode':['edge']}},
            {'device':{**local['device'],'firmware':'1.1.2'}}, {'device':{**local['device'],'hardware':'17'}},
        ):
            self.assertEqual(duplicate_recipe_matches([local],[{**official,**changed}]),[])
        self.assertEqual(duplicate_recipe_matches([{**local,'origin':'manual'}],[official]),[])
        self.assertEqual(duplicate_recipe_matches([local],[{**official,'origin':'manual'}]),[])
        no_fw={**local,'device':{**local['device'],'firmware':''}}
        self.assertEqual(duplicate_recipe_matches([no_fw],[{**no_fw,'origin':'community'}]),[])
        info={'id':'d','fingerprint':local['device'],'settings':{'select.mode_external_trigger_mode':'pulse'},
            'sources':[{'kind':'mqtt_device','device_id':'d','subtype':a} for a in local['actions']]}
        self.assertEqual([x['preset']['origin'] for x in matching_presets([local,official],info)],['learned'])
        self.assertEqual([x['preset']['origin'] for x in matching_presets([official],info)],['community'])
        self.assertEqual({x['preset']['origin'] for x in matching_presets([local,official],info,include_duplicates=True)},{'learned','community'})
        self.assertEqual(len(matching_presets([local,{**official,'window_ms':700}],info)),2)

    async def test_persistent_ignore_reopen_and_atomic_replacement(self):
        h=FakeHA();lib=preset_library(h);local=learned();official={**deepcopy(local),'origin':'community'}
        await lib.save(local);mid=duplicate_recipe_matches([local],[official])[0]['id']
        r=await lib.resolve_duplicate([official],mid,'keep_local')
        self.assertEqual(r['decision'],'keep_local')
        self.assertEqual(await lib.snapshot(),[local])
        # Fresh HA instance reads the persisted choice, even after re-learning.
        other=preset_library(FakeHA())
        self.assertEqual(await other.ignored_matches(),{mid})
        await other.save(local)
        self.assertEqual(await other.ignored_matches(),{mid})
        await other.resolve_duplicate([official],mid,'reopen')
        self.assertEqual(await other.ignored_matches(),set())
        # Same selector, different timing: stale approval cannot delete.
        changed={**local,'window_ms':700}
        await other.save(changed)
        with self.assertRaises(ValueError):await other.resolve_duplicate([official],mid,'use_official')
        self.assertEqual(await other.snapshot(),[changed])
        await other.save(local)
        with self.assertRaises(ValueError):await other.resolve_duplicate([{**official,'gap_ms':60}],mid,'use_official')
        with self.assertRaises(ValueError):await other.resolve_duplicate([official],mid,'invalid')
        self.assertEqual(await other.snapshot(),[local])
        result=await other.resolve_duplicate([official],mid,'use_official')
        self.assertEqual(result['official'],official)
        self.assertEqual(await other.snapshot(),[])
        self.assertEqual(await other.ignored_matches(),set())

    async def test_api_review_even_without_light_updates_and_no_hardware_writes(self):
        h=FakeHA();lib=preset_library(h);local=learned();official={**deepcopy(local),'origin':'community'}
        await lib.save(local)
        c=Mock();h.config_entries.async_reload=AsyncMock()
        catalog={'available':True,'presets':[{'source':'lab-1','recipe':official}],'profiles':[]}
        with patch.object(api,'community_catalog',AsyncMock(return_value=catalog)),patch.object(api,'read_bridge_devices',AsyncMock(return_value=None)):
            await api.ws_switch_presets(h,c,{'id':1})
            review=c.send_result.call_args.args[1]['duplicate_matches'][0]
            self.assertFalse(review['ignored'])
            await api.ws_recipe_updates_available(h,c,{'id':2,'entry_id':'demo'})
            self.assertEqual(c.send_result.call_args.args[1]['duplicate_count'],1)
            await api.ws_switch_preset_duplicate_resolve(h,c,{'id':3,'match_id':review['id'],'decision':'keep_local'})
            c.send_error.assert_not_called()
            await api.ws_recipe_updates_available(h,c,{'id':4,'entry_id':'demo'})
            self.assertEqual(c.send_result.call_args.args[1]['duplicate_count'],0)
            await api.ws_switch_presets(h,c,{'id':5})
            self.assertTrue(c.send_result.call_args.args[1]['duplicate_matches'][0]['ignored'])
            await api.ws_switch_preset_duplicate_resolve(h,c,{'id':6,'match_id':review['id'],'decision':'use_official'})
            c.send_error.assert_not_called()
            self.assertEqual(await lib.snapshot(),[])
            await api.ws_switch_presets(h,c,{'id':7})
            self.assertEqual(c.send_result.call_args.args[1]['duplicate_matches'],[])
            self.assertEqual([p['origin'] for p in c.send_result.call_args.args[1]['presets']],['community'])
        h.config_entries.async_reload.assert_not_called()
        h.services.async_call.assert_not_called()
        self.assertEqual(h.entry.options,{})

    async def test_linked_duplicate_cannot_be_removed(self):
        h=FakeHA();lib=preset_library(h);local=learned();official={**deepcopy(local),'origin':'community'}
        await lib.save(local)
        key=preset_key(local)
        h.entry.options={'managed_lights':[{'key':'hall','recipe_links':[{'preset_id':key}]}]}
        c=Mock()
        await api.ws_switch_preset_delete(h,c,{'id':1,'preset_id':key})
        self.assertEqual(c.send_error.call_args.args[1],'recipe_in_use')
        with patch.object(api,'community_catalog',AsyncMock(return_value={'available':True,'presets':[{'recipe':official}]})):
            await api.ws_switch_preset_duplicate_resolve(h,c,{'id':2,'match_id':duplicate_recipe_matches([local],[official])[0]['id'],'decision':'use_official'})
        self.assertEqual(c.send_error.call_args.args[1],'invalid_match')
        self.assertEqual(await lib.snapshot(),[local])

    async def test_unverified_firmware_alert_and_independently_learned_versions(self):
        from lightlayer_runtime_test.switch_presets import firmware_retests, verified_firmware_versions
        h=FakeHA();lib=preset_library(h);old=learned()
        new={**deepcopy(old),'device':{**old['device'],'firmware':'1.1.2'}}
        device={'id':'d','name':'Bedroom','fingerprint':new['device'],'modes':old['modes']}
        await lib.save(old)
        self.assertEqual(len(firmware_retests(await lib.snapshot(),[device])),1)
        self.assertEqual(firmware_retests([old],[{**device,'fingerprint':{**new['device'],'hardware':'17'}}]),[])
        self.assertEqual(firmware_retests([old],[{**device,'fingerprint':{**new['device'],'firmware':''}}]),[])
        self.assertTrue(firmware_retests([old],[{**device,'modes':{'external_trigger_mode':['edge']}}])[0]['mode_changed'])
        # A physical test on the new firmware saves a distinct exact-version recipe.
        # With identical content, both verified versions are grouped, never wildcarded.
        await lib.save(new)
        self.assertEqual(firmware_retests(await lib.snapshot(),[device]),[])
        self.assertEqual(verified_firmware_versions(await lib.snapshot())[preset_key(old)],['1.1.1','1.1.2'])
        self.assertEqual(verified_firmware_versions(await lib.snapshot())[preset_key(new)],['1.1.1','1.1.2'])
        self.assertEqual(len(await lib.snapshot()),2)
        future={**device,'fingerprint':{**new['device'],'firmware':'1.1.3'}}
        self.assertEqual(firmware_retests(await lib.snapshot(),[future])[0]['previous_versions'],['1.1.1','1.1.2'])
        # Different detected behavior stays separate and closes the retest for that selector.
        changed={**new,'window_ms':700}
        await lib.save(changed)
        self.assertEqual(verified_firmware_versions(await lib.snapshot())[preset_key(old)],['1.1.1'])
        self.assertEqual(verified_firmware_versions(await lib.snapshot())[preset_key(changed)],['1.1.2'])
        self.assertEqual(firmware_retests(await lib.snapshot(),[device]),[])
        self.assertEqual(len(await lib.snapshot()),2)

    async def test_registered_device_without_updates_still_shows_firmware_retest(self):
        h=FakeHA();local=learned();await preset_library(h).save(local)
        dev=SimpleNamespace(id='d',name='Bedroom',name_by_user=None,model='ZBMINIR2',manufacturer='SONOFF')
        fp={**local['device'],'firmware':'1.1.2'}
        c=Mock()
        catalog={'available':True,'presets':[],'profiles':[]}
        with patch.object(api,'community_catalog',AsyncMock(return_value=catalog)),patch.object(api,'read_bridge_devices',AsyncMock(return_value=None)),patch.object(api.dr,'async_get',return_value=SimpleNamespace(devices={'d':dev})),patch.object(api,'_device_info_static',return_value=(dev,[],{'select.external_trigger_mode':'pulse'},[])),patch.object(api,'_device_entities',return_value=[]),patch.object(api,'device_fingerprint',return_value=fp):
            await api.ws_switch_presets(h,c,{'id':1})
            rows=c.send_result.call_args.args[1]['firmware_retests']
            self.assertEqual([(r['name'],r['firmware']) for r in rows],[('Bedroom','1.1.2')])
            await api.ws_recipe_updates_available(h,c,{'id':2,'entry_id':'demo'})
            self.assertEqual(c.send_result.call_args.args[1]['firmware_retest_count'],1)
            await preset_library(h).save({**local,'device':fp})
            await api.ws_recipe_updates_available(h,c,{'id':3,'entry_id':'demo'})
            self.assertEqual(c.send_result.call_args.args[1]['firmware_retest_count'],0)
        h.services.async_call.assert_not_called()
        self.assertEqual(h.entry.options,{})
