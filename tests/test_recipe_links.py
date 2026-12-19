"""Regression coverage for stable links to an adopted library recipe."""
from copy import deepcopy
import unittest
from unittest.mock import AsyncMock, Mock, patch
from types import SimpleNamespace
from test_runtime import FakeHA
from lightlayer_runtime_test import panel_api as api
from lightlayer_runtime_test.const import DEFAULTS, DOMAIN
from lightlayer_runtime_test.discovery import gesture_source_key
from lightlayer_runtime_test.switch_presets import preset_key, recipe_content_key, matching_presets
from lightlayer_runtime_test.recipe_links import linked_recipe_update, normalize_links, mapping_snapshot

BASE = {'device':{'manufacturer':'SONOFF','model':'ZBMINIR2','model_id':'ZBMINIR2','hardware':'A','firmware':'1.1.1','integrations':['mqtt']},
        'kind':'mqtt_device','actions':['toggle'],'button':'','domain':'','entity_marker':'','edge':None,
        'gesture':'single','window_ms':650,'gap_ms':50,'modes':{'external_trigger_mode':['pulse']},'origin':'learned'}
NEW = {**BASE,'actions':['toggle','double_click'],'gesture':'native'}

def source(device, action='toggle', mode='single'):
    return {'kind':'mqtt_device','device_id':device,'subtype':action,'preferred_double':mode}

def zone(key, policy='review', linked=True):
    s=source(key)
    z={**deepcopy(DEFAULTS),'key':key,'name':key,'sources':[s],'lights':['light.'+key],'rules':[]}
    group=gesture_source_key(s)
    if linked:
        z['recipe_links']=[dict(group=group,preset_id=preset_key(BASE),revision=recipe_content_key(BASE),
                                policy=policy,baseline=mapping_snapshot(z['sources'],group))]
    return z

def update(z, **kwargs):
    key=z['key']
    return linked_recipe_update(z,NEW,preset_key(NEW),[source(key),source(key,'double_click')],**kwargs)

class LinkTests(unittest.TestCase):
    def test_revision_and_policy(self):
        self.assertEqual(preset_key(BASE),preset_key(NEW))
        self.assertNotEqual(recipe_content_key(BASE),recipe_content_key(NEW))
        z=zone('a')
        updated,_=update(z)
        self.assertEqual(len(updated['sources']),2)
        self.assertEqual(updated['recipe_links'][0]['revision'],recipe_content_key(NEW))
        self.assertEqual(updated['recipe_links'][0]['policy'],'review')
        self.assertEqual(update(updated)[0],updated)
        self.assertIsNone(update(z,automatic=True))
        self.assertIsNone(update(zone('a','custom')))
        self.assertIsNone(update(zone('a','auto',linked=False),automatic=True))

    def test_automatic_only_safe(self):
        z=zone('a','auto')
        old=deepcopy(z)
        new,_=update(z,automatic=True)
        self.assertEqual(z,old)
        self.assertEqual(new['recipe_links'][0]['policy'],'auto')
        for field in ('lights','relay_outputs','rules','double_press_window_ms','double_press_debounce_ms'):
            self.assertEqual(z[field],new[field])
        self.assertIsNone(update(z,automatic=True,firmware_exception=True))
        z['sources'][0]['preferred_double']='software'
        self.assertIsNone(update(z,automatic=True))
        self.assertIsNotNone(update(z))
        z=zone('a','auto')
        z['rules']=[{'name':'custom','trigger':{'type':'input','source':z['recipe_links'][0]['baseline'][0][0],'gesture':'double_auto'},'action':{'type':'slow_off'},'enabled':True}]
        self.assertIsNone(update(z,automatic=True))
        self.assertEqual(update(z)[0]['rules'][0]['action'],z['rules'][0]['action'])

    def test_links_survive_normalization_and_prune_removed_source(self):
        z=zone('a','auto')
        self.assertEqual(api._normalized_zone(z,'a')['recipe_links'],z['recipe_links'])
        self.assertEqual(normalize_links(z['recipe_links'],[]),[])
        with self.assertRaises(ValueError):
            normalize_links(z['recipe_links']*2,z['sources'])
        broken=deepcopy(z['recipe_links']);broken[0]['revision']='bad'
        with self.assertRaises(ValueError):
            normalize_links(broken,z['sources'])

class AutomaticAPITests(unittest.IsolatedAsyncioTestCase):
    async def test_auto_plan_and_stale_apply(self):
        h=FakeHA();h.config_entries.async_reload=AsyncMock(return_value=True)
        zones=[zone('auto','auto'),zone('review'),zone('legacy',linked=False),zone('custom','custom'),zone('edited','auto')]
        zones[-1]['sources'][0]['preferred_double']='software'
        h.entry.data={'managed_lights':zones}
        devices={z['key']:SimpleNamespace(id=z['key'],model='ZBMINIR2',manufacturer='SONOFF') for z in zones}
        async def info(_h,key):
            return {'id':key,'name':key,'fingerprint':NEW['device'],'settings':{'select.external_trigger_mode':'pulse'},'sources':[source(key),source(key,'double_click')]}
        args={'id':1,'entry_id':'demo','preset_id':preset_key(NEW)}
        c=Mock()
        catalog={'available':True,'presets':[]}
        with patch.object(api,'preset_library',return_value=SimpleNamespace(snapshot=AsyncMock(return_value=[NEW]),converter_reviews=AsyncMock(return_value=[]))),patch.object(api,'community_catalog',AsyncMock(return_value=catalog)),patch.object(api,'_duplicate_reviews',AsyncMock(return_value=[])),patch.object(api,'_firmware_retest_rows',return_value=[]),patch.object(api,'_device_info_static',side_effect=lambda h,k:(devices[k],[],{},[])),patch.object(api,'_device_entities',return_value=[]),patch.object(api,'device_fingerprint',return_value=NEW['device']),patch.object(api,'_device_info',side_effect=info):
            await api.ws_recipe_updates_available(h,c,args)
            c.send_error.assert_not_called()
            offers=c.send_result.call_args.args[1]['automatic_offers']
            self.assertEqual(len(offers),1)
            self.assertEqual(offers[0]['light_keys'],['auto'])
            h.config_entries.async_reload.assert_not_called()
            payload={**args,**offers[0],'automatic':True}
            await api.ws_recipe_updates_apply(h,c,{**payload,'light_keys':['review']})
            c.send_error.assert_called_once()
            c.reset_mock()
            await api.ws_recipe_updates_apply(h,c,payload)
            c.send_error.assert_not_called()
            self.assertEqual(h.entry.options['managed_lights'][1:],zones[1:])
            self.assertEqual(h.entry.options['managed_lights'][0]['recipe_links'][0]['revision'],recipe_content_key(NEW))
            h.config_entries.async_reload.assert_awaited_once()
            h.services.async_call.assert_not_called()
            await api.ws_recipe_updates_apply(h,c,payload)
            c.send_error.assert_called_once()
            self.assertEqual(h.config_entries.async_reload.await_count,1)
