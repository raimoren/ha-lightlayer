"""User-created profile variants retain independent identity and no learned evidence."""
from copy import deepcopy
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch
from test_runtime import FakeHA, Store
from test_recipe_duplicates import learned
from lightlayer_runtime_test import panel_api as api
from lightlayer_runtime_test.switch_presets import STORAGE_KEY, preset_library, matching_presets, preset_key
from lightlayer_runtime_test.switch_catalog import validate_preset

class VariantTests(IsolatedAsyncioTestCase):
    def setUp(self):
        Store.data.pop(STORAGE_KEY,None)
        self.addCleanup(Store.data.pop,STORAGE_KEY,None)

    async def test_extend_preserves_base_and_multiple_named_variants(self):
        h=FakeHA();store=preset_library(h);base=learned();await store.save(base)
        conn=Mock();custom={**deepcopy(base),'window_ms':850}
        with patch.object(api,'community_catalog',AsyncMock(return_value={'available':True,'presets':[]})):
            for name in ('Slow double press','Fast double press'):
                await api.ws_switch_preset_save(h,conn,{'id':1,'preset':custom,'base_preset_id':preset_key(base),'variant_name':name})
        conn.send_error.assert_not_called()
        entries=await store.snapshot()
        self.assertEqual(len(entries),3);self.assertEqual(entries[0],base)
        variants=entries[1:]
        self.assertEqual(len({preset_key(p) for p in variants}),2)
        self.assertTrue(all(p['origin']=='manual' and p['window_ms']==850 and p['variant']['base_id']==preset_key(base) for p in variants))
        for p in variants:validate_preset(p)
        with self.assertRaises(ValueError):validate_preset({**variants[0],'origin':'community'})
        info={'id':'d','fingerprint':base['device'],'settings':{'select.mode_external_trigger_mode':'pulse'},'sources':[{'kind':'mqtt_device','device_id':'d','subtype':a} for a in base['actions']]}
        self.assertEqual(len(matching_presets(entries,info)),3)
        self.assertEqual(matching_presets(entries,{**info,'settings':{'select.mode_external_trigger_mode':'edge'}}),[])
        conn.reset_mock()
        await api.ws_switch_preset_save(h,conn,{'id':2,'preset':variants[0]})
        conn.send_error.assert_called_once()
        self.assertEqual(await store.snapshot(),entries)

    async def test_tasmota_extends_timing_only_and_requires_observed_base(self):
        h=FakeHA();store=preset_library(h);base=learned()
        base.update(device={**base['device'],'manufacturer':'Tasmota','model':'Sonoff MINIR4','integrations':['tasmota']},
                    kind='tasmota_action',actions=['toggle_l1','double_l1'],modes={'tasmota_config':['a'*64]})
        await store.save(base);conn=Mock()
        with patch.object(api,'community_catalog',AsyncMock(return_value={'available':True,'presets':[]})):
            await api.ws_switch_preset_save(h,conn,{'id':1,'preset':{**base,'window_ms':700},'base_preset_id':preset_key(base),'variant_name':'Office timing'})
            conn.send_error.assert_not_called()
            self.assertEqual(len(await store.snapshot()),2)
            await api.ws_switch_preset_save(h,conn,{'id':2,'preset':{**base,'modes':{'tasmota_config':['b'*64]}},'base_preset_id':preset_key(base),'variant_name':'Unsafe copy'})
            conn.send_error.assert_called_once()
            self.assertEqual(len(await store.snapshot()),2)
