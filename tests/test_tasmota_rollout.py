"""Tasmota completion: reviewed mapping migration and device configuration comparison."""
from types import SimpleNamespace
import unittest
from copy import deepcopy
from unittest.mock import AsyncMock, Mock, patch
from test_runtime import FakeHA
from test_tasmota_wizard import FP, ROWS, console
from lightlayer_runtime_test import panel_api as api
from lightlayer_runtime_test import tasmota_configure as cfg
from lightlayer_runtime_test.tasmota_wizard import parse_console, describe_snapshot
from lightlayer_runtime_test.discovery import source_identity
from lightlayer_runtime_test.switch_presets import preset_key
from lightlayer_runtime_test.tasmota_rollout import migrate_state_input, compare_device_settings

def raw(action, device='d'):
    return {'kind':'tasmota_action','device_id':device,'topic':f'stat/{device}/RESULT','subtype':action+'_l1'}

def state_source():
    return {'kind':'entity','entity_id':'binary_sensor.external','press_edge':'on'}

def example_zone():
    old=state_source()
    return {'key':'a','name':'Office','entity_behavior':'toggle','sources':[old], 'rules':[
        {'id':'r','name':'Fade','enabled':False,'trigger':{'type':'input','source':source_identity(old),'gesture':'double_auto'},'when':{'light_state':'on'},'action':{'type':'slow_off','duration_seconds':60}}],
        'double_press_window_ms':725,'double_press_debounce_ms':45,'lights':['light.a'],'recipe_links':[]}

def settings():
    return {**parse_console(console()),'SwitchMode1':12,'SetOption32':5,**{f'SwitchMode{i}':0 for i in range(2,9)}}

def fixture():
    profile=describe_snapshot(settings(),FP,[], 'stat/d/RESULT')
    p={'device':FP,'kind':'tasmota_action','actions':['toggle_l1','double_l1'],'button':'','domain':'','entity_marker':'','edge':None,'gesture':'native','window_ms':650,'gap_ms':50,'modes':{'tasmota_config':[profile['signature']]},'origin':'learned'}
    return p,profile

class RolloutTests(unittest.TestCase):
    def test_explicit_migration_keeps_rules_and_outputs(self):
        z=example_zone();before=deepcopy(z);p,profile=fixture()
        update=migrate_state_input(z,p,preset_key(p),[raw('toggle'),raw('double')],{'binary_sensor.external'},set(),profile)
        new,summary=update
        self.assertEqual(z,before)
        self.assertEqual(new['sources'],[{**raw('toggle'),'preferred_double':'native'},{**raw('double'),'preferred_double':'native'}])
        self.assertEqual(new['rules'][0]['trigger'],{'type':'input','source':source_identity(raw('toggle')),'gesture':'double_native'})
        self.assertEqual(new['rules'][0]['action'],z['rules'][0]['action'])
        self.assertFalse(new['rules'][0]['enabled'])
        self.assertEqual(new['lights'],z['lights'])
        self.assertEqual(new['double_press_window_ms'],725)
        self.assertEqual(summary['replaced'],['binary_sensor.external'])
        self.assertEqual(new['recipe_links'][0]['policy'],'review')
        # A legacy relay-state listener can be explicitly replaced as well; the
        # API only supplies a native switch entity for a single-relay template.
        relay={**z,'sources':[{'kind':'entity','entity_id':'switch.relay','press_edge':'both'}],'rules':[],'relay_outputs':['switch.relay']}
        migrated,_=migrate_state_input(relay,p,preset_key(p),[raw('toggle'),raw('double')],{'switch.relay'},set(),profile)
        self.assertEqual(migrated['relay_outputs'],['switch.relay'])
        self.assertEqual(migrated['sources'][0]['kind'],'tasmota_action')


    def test_unsafe_ambiguity_and_shared_rules_not_migrated(self):
        z=example_zone();p,profile=fixture();sources=[raw('toggle'),raw('double')]
        for old in ({**z,'entity_behavior':'follow'},{**z,'sources':[state_source(),raw('toggle')]},
                    {**z,'rules':[{'trigger':{'type':'input','source':source_identity(state_source()),'gesture':'long'}}]}):
            self.assertIsNone(migrate_state_input(old,p,preset_key(p),sources,{'binary_sensor.external'},set(),profile))
        self.assertIsNone(migrate_state_input(z,p,preset_key(p),sources,set(),set(),profile))
        self.assertIsNone(migrate_state_input(z,p,preset_key(p),sources,{'binary_sensor.external'},{source_identity(state_source())},profile))
        self.assertIsNone(migrate_state_input(z,p,preset_key(p),sources,{'binary_sensor.external'},set(),{**profile,'portable':False}))

    def test_compare_reports_cached_vs_verified_and_config_difference(self):
        p,profile=fixture()
        self.assertEqual(compare_device_settings(p,profile,False),'cached_match')
        self.assertEqual(compare_device_settings(p,profile,True),'match')
        changed=describe_snapshot({**settings(),'SwitchMode1':2},FP,[],'stat/d/RESULT')
        self.assertEqual(compare_device_settings(p,changed,True),'different')
        self.assertEqual(compare_device_settings(p,None,False),'unknown')

class RolloutAPITests(unittest.IsolatedAsyncioTestCase):
    async def test_output_only_and_legacy_lights_are_proposed_only_after_live_check(self):
        from lightlayer_runtime_test.const import DEFAULTS
        h=FakeHA();h.config_entries.async_reload=AsyncMock(return_value=True)
        preset,profile=fixture()
        output={**DEFAULTS,'key':'office','name':'Office output only','lights':['light.office'],'relay_outputs':['switch.relay'],'sources':[],'rules':[]}
        legacy={**DEFAULTS,**example_zone(),'key':'legacy','name':'Other linked light','lights':['light.other'],'relay_outputs':[]}
        unrelated={**DEFAULTS,'key':'other','name':'Unrelated','lights':['light.unrelated'],'sources':[],'rules':[]}
        h.entry.data={'managed_lights':[output,legacy,unrelated]}
        dev=SimpleNamespace(id='d',name='MINIR4',name_by_user=None,model='Sonoff MINIR4')
        registry=SimpleNamespace(async_get=lambda eid:SimpleNamespace(device_id='d',platform='tasmota') if eid in ('binary_sensor.external','switch.relay') else None)
        info={'id':'d','name':'MINIR4','fingerprint':FP,'settings':{'tasmota_config':profile['signature']},
              'tasmota_profile':profile,'sources':[raw('toggle'),raw('double')]}
        args={'id':1,'entry_id':'demo','preset_id':preset_key(preset),'tasmota_review':True}
        c=Mock()
        with patch.object(api,'_rollout_preset',AsyncMock(return_value=preset)),patch.object(api,'_device_info_static',return_value=(dev,[],{},[])),patch.object(api,'_device_entities',return_value=[]),patch.object(api,'device_fingerprint',return_value=FP),patch.object(api,'_device_info',AsyncMock(return_value=info)),patch.object(api.er,'async_get',return_value=registry):
            await api.ws_recipe_updates_preview(h,c,args)
            c.send_error.assert_not_called();before=c.send_result.call_args.args[1]
            self.assertEqual(before['candidates'],[])
            self.assertEqual(before['tasmota_devices'][0]['settings_state'],'cached_match')
            self.assertEqual(set(before['tasmota_devices'][0]['lights']),{'Other linked light','Office output only'})
            cfg.remember_live(h,'d',profile);c.reset_mock()
            await api.ws_recipe_updates_preview(h,c,args)
            c.send_error.assert_not_called();plan=c.send_result.call_args.args[1]
            rows={x['key']:x for x in plan['candidates']}
            self.assertTrue(rows['office']['new_inputs']);self.assertEqual(rows['legacy']['replaced'],['binary_sensor.external'])
            self.assertEqual(plan['tasmota_devices'][0]['manual_lights'],[])
            self.assertEqual(h.entry.options,{})
            req={**args,'revision':plan['revision'],'plan_hash':plan['plan_hash'],'light_keys':['office']}
            # Stale/invalidated live check blocks apply.
            cfg.forget_live(h,'d');c.reset_mock()
            await api.ws_recipe_updates_apply(h,c,req)
            c.send_error.assert_called_once();h.config_entries.async_reload.assert_not_called()
            cfg.remember_live(h,'d',profile);c.reset_mock()
            await api.ws_recipe_updates_apply(h,c,req)
            c.send_error.assert_not_called();after=h.entry.options['managed_lights']
            self.assertEqual(after[0]['relay_outputs'],output['relay_outputs'])
            self.assertEqual(after[0]['lights'],output['lights'])
            self.assertEqual(after[0]['sources'],[{**raw('toggle'),'preferred_double':'native'},{**raw('double'),'preferred_double':'native'}])
            self.assertEqual(after[1],legacy);self.assertEqual(after[2],unrelated)
            h.services.async_call.assert_not_called()
            # A second preview shows no change for the new input, never a duplicate.
            c.reset_mock();await api.ws_recipe_updates_preview(h,c,args)
            self.assertEqual(c.send_result.call_args.args[1]['candidates'][0]['status'],'unchanged')
