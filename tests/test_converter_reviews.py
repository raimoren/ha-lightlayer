"""Adopting bundled action coverage must be a reversible metadata-only choice."""
from copy import deepcopy
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

from test_runtime import FakeHA, Store
from test_recipe_duplicates import learned
from lightlayer_runtime_test import panel_api as api
from lightlayer_runtime_test.converter_catalog import read_converter_catalog
from lightlayer_runtime_test.converter_reviews import converter_reviews
from lightlayer_runtime_test.switch_presets import (STORAGE_KEY, preset_library,
    preset_key, recipe_content_key, matching_presets, firmware_retests)

def example():
    return {**learned(),'device':{**learned()['device'],'model':'Zigbee smart switch'}}

def catalog():
    return {**read_converter_catalog(),'available':True}

class ConverterReviewTests(IsolatedAsyncioTestCase):
    def setUp(self):
        Store.data.pop(STORAGE_KEY,None)
        self.addCleanup(Store.data.pop,STORAGE_KEY,None)

    def test_exact_export_and_firmware_gates(self):
        p=example()
        c=catalog()
        row=converter_reviews([p],c)[0]
        self.assertEqual(row['status'],'covered')
        self.assertEqual(row['model']['model'],'ZBMINIR2')
        self.assertEqual(row['preset'],p)
        self.assertEqual(row['missing_actions'],[])
        # Native double-click was not declared until 1.1.0.
        row=converter_reviews([{**p,'device':{**p['device'],'firmware':'1.0.9'}}],c)[0]
        self.assertEqual(row['status'],'partial')
        self.assertEqual(row['missing_actions'],['double_click'])
        for fw in ('','unknown'):
            self.assertEqual(converter_reviews([{**p,'device':{**p['device'],'firmware':fw}}],c)[0]['status'],'unknown_firmware')
        tasmota={**p,'kind':'entity','actions':[],'domain':'binary_sensor','edge':'on','gesture':'single',
                 'device':{**p['device'],'integrations':['tasmota']}}
        self.assertEqual(converter_reviews([tasmota],c)[0]['status'],'not_applicable')
        ambiguous=deepcopy(c)
        next(m for m in ambiguous['models'] if m['model']=='ZBMINIR2')['variants']=2
        self.assertEqual(converter_reviews([p],ambiguous)[0]['status'],'ambiguous')
        self.assertEqual(converter_reviews([p],{'available':False})[0]['status'],'unavailable')

    async def test_preference_preserves_ids_and_revision_across_restart(self):
        h=FakeHA();lib=preset_library(h);p=example();c=catalog()
        await lib.save(p);r=(await lib.converter_reviews(c))[0]
        info={'id':'d','fingerprint':p['device'],'settings':{'select.mode_external_trigger_mode':'pulse'},
            'sources':[{'kind':'mqtt_device','device_id':'d','subtype':a} for a in p['actions']]}
        before=matching_presets(await lib.snapshot(),info)
        await lib.resolve_converter(c,r['id'],'keep_local')
        self.assertEqual((await lib.converter_reviews(c))[0]['decision'],'kept')
        await lib.resolve_converter(c,r['id'],'reopen')
        self.assertIsNone((await lib.converter_reviews(c))[0]['decision'])
        await lib.resolve_converter(c,r['id'],'use_bundled')
        other=preset_library(FakeHA())
        self.assertEqual(await other.snapshot(),[p])
        adopted=(await other.converter_reviews(c))[0]
        self.assertEqual(adopted['decision'],'adopted')
        self.assertEqual(adopted['preset_id'],preset_key(p))
        self.assertEqual(recipe_content_key(adopted['preset']),recipe_content_key(p))
        self.assertEqual(matching_presets(await other.snapshot(),info),before)
        self.assertEqual(firmware_retests(await other.snapshot(),[{'id':'d','name':'Light','fingerprint':{**p['device'],'firmware':'1.1.2'},'modes':p['modes']}])[0]['previous_versions'],['1.1.1'])
        newer={**c,'converter_version':'99.0.0'}
        self.assertEqual((await other.converter_reviews(newer))[0]['decision'],'adopted')
        # Catalog outage, or changed recipe content, keeps the physical fallback.
        lost=(await other.converter_reviews({'available':False}))[0]
        self.assertTrue(lost['stale'])
        self.assertEqual(await other.snapshot(),[p])
        await other.resolve_converter({'available':False},lost['id'],'reopen')
        self.assertFalse((await other.converter_reviews({'available':False}))[0]['stale'])
        await other.resolve_converter(c,r['id'],'use_bundled')
        changed={**p,'window_ms':700}
        await other.save(changed)
        self.assertTrue((await other.converter_reviews(c))[0]['stale'])
        with self.assertRaises(ValueError):
            await other.resolve_converter(c,r['id'],'use_bundled')
        self.assertEqual(await other.snapshot(),[changed])

    async def test_api_review_count_and_no_device_writes(self):
        h=FakeHA();p=example();lib=preset_library(h);await lib.save(p)
        c=Mock();h.config_entries.async_reload=AsyncMock()
        cat={'available':True,'presets':[],'profiles':[]}
        with patch.object(api,'community_catalog',AsyncMock(return_value=cat)),patch.object(api,'read_bridge_devices',AsyncMock(return_value=None)):
            await api.ws_switch_presets(h,c,{'id':1})
            review=c.send_result.call_args.args[1]['converter_reviews'][0]
            self.assertEqual(review['status'],'covered')
            await api.ws_recipe_updates_available(h,c,{'id':2,'entry_id':'demo'})
            self.assertEqual(c.send_result.call_args.args[1]['converter_review_count'],1)
            await api.ws_converter_mapping_resolve(h,c,{'id':3,'match_id':review['id'],'decision':'use_bundled'})
            c.send_error.assert_not_called()
            self.assertEqual(await lib.snapshot(),[p])
            await api.ws_recipe_updates_available(h,c,{'id':4,'entry_id':'demo'})
            self.assertEqual(c.send_result.call_args.args[1]['converter_review_count'],0)
            await api.ws_switch_presets(h,c,{'id':5})
            self.assertEqual(c.send_result.call_args.args[1]['converter_reviews'][0]['decision'],'adopted')
        h.config_entries.async_reload.assert_not_called()
        h.services.async_call.assert_not_called()
        self.assertEqual(h.entry.options,{})
