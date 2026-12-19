"""Guided learning and safely portable device recipes."""
import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_runtime import FakeHA, Store
from test_switch_library import fingerprint, samples
from lightlayer_runtime_test import panel_api
from lightlayer_runtime_test.calibration import double_test_report, input_calibration
from lightlayer_runtime_test.discovery import source_identity, gesture_source_key
from lightlayer_runtime_test.logic import action_intent
from lightlayer_runtime_test.switch_presets import (guided_preset, guided_progress, preset_library, STORAGE_KEY, resolve_preset,
                                                   matching_presets, channel_marker)
from lightlayer_runtime_test.switch_catalog import (add_reviewed_profile, add_reviewed_recipe, validate_catalog,
                                                    preset_key)
from lightlayer_runtime_test.switch_library import switch_library, STORAGE_KEY as OBS_KEY


def mqtt(label, device='one'):
    return {'kind':'mqtt_device','device_id':device,'subtype':label}


def row(source, at, action=None):
    return {'input':source,'at':at,'action':action or source.get('subtype') or source.get('event_type'),
            'source':source_identity(source)}


def device_info(device='one', platform='mqtt'):
    s = [mqtt(a,device) for a in ('single_l1','double_l1','single_l2','double_l2')]
    return {'id':device,'model':'ZBMINIR2','fingerprint':fingerprint(platform=platform),'sources':s,'settings':{},
            'channel_count':2,'event_types':{}}


class PresetTests(unittest.IsolatedAsyncioTestCase):
    def test_channel_marker_aqara_relay_labels(self):
        for name, result in [('L1','l1'),('L2','l2'),('Switch L1','l1'),('Switch_l2','l2'),('Living room L1',''),('switch_1','switch_1'),(None,'')]:
            self.assertEqual(channel_marker(name), result)

    def setUp(self):
        for key in (STORAGE_KEY, OBS_KEY):
            Store.data.pop(key,None)
            self.addCleanup(Store.data.pop,key,None)

    def test_native_mqtt_channel_reuse_and_integration_separation(self):
        info=device_info()
        single=[row(mqtt('single_l1'),t) for t in (0,2,4)]
        double=[row(mqtt('double_l1'),t) for t in (7,10)]
        preset,sources,result=guided_preset(info,single,double)
        self.assertEqual(result,'verified')
        self.assertEqual(preset['gesture'],'native')
        self.assertEqual(set(preset['actions']),{'single_l1','double_l1'})
        self.assertNotIn('"one"',json.dumps(preset))
        rebound=resolve_preset(preset,device_info('two'))
        self.assertEqual({s['device_id'] for s in rebound['sources']},{'two'})
        self.assertIsNone(resolve_preset(preset,device_info('two','matter')))
        self.assertIsNone(resolve_preset(preset,{**device_info('two'),'settings':{'select.two_operation_mode':'decoupled'}}))
        changed=device_info('two');changed['sources']=[mqtt('single_l1','two')]
        self.assertIsNone(resolve_preset(preset,changed))
        self.assertNotIn('single_l2',json.dumps(sources))

    def test_software_and_uncertain_double(self):
        info=device_info()
        single=[row(mqtt('single_l1'),t) for t in (0,2,4)]
        double=[row(mqtt('single_l1'),t) for t in (7,7.2,10,10.2)]
        preset,_,_=guided_preset(info,single,double)
        self.assertEqual(preset['gesture'],'software')
        preset,_,_=guided_preset(info,single,double+[row(mqtt('single_l2'),7.3)])
        self.assertEqual(preset['gesture'],'single')
        preset,_,_=guided_preset(info,single,[])
        self.assertEqual(preset['gesture'],'single')
        preset,_,_=guided_preset(info,single,[row(mqtt('double_l1'),7),row(mqtt('double_l1'),7.05)])
        self.assertEqual(preset['gesture'],'single')
        self.assertIsNone(guided_preset(info,single+[row(mqtt('single_l2'),5)],double)[0])
        self.assertIsNone(guided_preset(info,single[:2],double)[0])

    def test_guided_progress_counts_pulses_not_releases(self):
        src={'kind':'entity','entity_id':'binary_sensor.press'}
        info={'id':'one','fingerprint':fingerprint(platform='tasmota'),'sources':[src]}
        single=[row(src,t,a) for x in (0,2,4) for t,a in [(x,'on'),(x+.1,'off')]]
        double=[row(src,t,a) for x in (7,7.3,10,10.48) for t,a in [(x,'on'),(x+.1,'off')]]
        self.assertIsNone(guided_progress(info,single[:2],[])['single_count'])
        self.assertEqual(guided_progress(info,single[:4],[])['single_count'],2)
        p=guided_progress(info,single,double[:4])
        self.assertEqual((p['single_count'],p['double_count'],p['software_count']),(3,1,1))
        self.assertFalse(p['double_verified'])
        p=guided_progress(info,single,double)
        self.assertEqual((p['single_count'],p['double_count'],p['software_count']),(3,2,2))
        self.assertTrue(p['double_verified'])

    def test_matter_completed_presses_and_stable_endpoint(self):
        self.assertEqual(action_intent('multi_press_2'),'double')
        def event(entity,action):
            return {'kind':'event','entity_id':entity,'event_type':action}
        info={'id':'one','model':'Switch','fingerprint':fingerprint(platform='matter'),
              'sources':[{'kind':'event','entity_id':'event.old_one'},{'kind':'event','entity_id':'event.old_two'}],
              'entity_markers':{'event.old_one':channel_marker('Button 1'),'event.old_two':'button_2'},
              'event_types':{'event.old_one':['multi_press_1','multi_press_2'],'event.old_two':['multi_press_1','multi_press_2']}}
        a=event('event.old_one','multi_press_1'); b=event('event.old_one','multi_press_2')
        self.assertEqual(gesture_source_key(a),gesture_source_key(b))
        preset,_,result=guided_preset(info,[row(a,t) for t in (0,2,4)],[row(b,t) for t in (7,10)])
        self.assertEqual(result,'verified')
        self.assertEqual(preset['gesture'],'native')
        self.assertEqual(preset['entity_marker'],'button_1')
        other={**info,'sources':[{'kind':'event','entity_id':'event.new_a'},{'kind':'event','entity_id':'event.new_b'}],
               'entity_markers':{'event.new_a':'button_1','event.new_b':'button_2'},
               'event_types':{'event.new_a':['multi_press_1','multi_press_2'],'event.new_b':['multi_press_1','multi_press_2']}}
        self.assertEqual({s['entity_id'] for s in resolve_preset(preset,other)['sources']},{'event.new_a'})
        other['entity_markers']={}
        self.assertIsNone(resolve_preset(preset,other))

    def test_momentary_state_only_press_edge_and_no_relay_guess(self):
        s={'kind':'entity','entity_id':'binary_sensor.press'}
        info={'id':'one','fingerprint':fingerprint(),'sources':[s]}
        single=[row(s,t,a) for x in (0,2,4) for t,a in [(x,'on'),(x+.1,'off')]]
        double=[row(s,t,a) for x in (7,7.3,10,10.3) for t,a in [(x,'on'),(x+.1,'off')]]
        p,sources,result=guided_preset(info,single,double)
        self.assertEqual(result,'verified')
        self.assertEqual(p['edge'],'on')
        self.assertEqual(p['gesture'],'software')
        self.assertEqual(sources[0]['press_edge'],'on')
        relay={'kind':'entity','entity_id':'switch.relay'}
        self.assertIsNone(guided_preset({**info,'sources':[relay]},[row(relay,t,'on') for t in (0,2,4)],[])[0])

    async def test_persistence_manual_distinction_and_catalog_review(self):
        p,_,_=guided_preset(device_info(),[row(mqtt('single_l1'),t) for t in (0,2,4)],
                            [row(mqtt('double_l1'),t) for t in (7,10)])
        h=FakeHA(); lib=preset_library(h); await lib.save(p)
        conn=Mock()
        await panel_api.ws_switch_preset_save(h,conn,{'id':1,'preset':p})
        found=await preset_library(FakeHA()).snapshot()
        self.assertEqual({r['origin'] for r in found},{'learned','manual'})
        self.assertEqual(len(matching_presets(found,device_info('new'))),2)
        obs=[row(mqtt('single_l1'),t) for t in (0,2,4)]+[row(mqtt('double_l1'),t) for t in (7,10)]
        profile=await switch_library(h).record(fingerprint(),double_test_report(obs),len(obs),True,input_calibration(obs))
        catalog=add_reviewed_profile({'schema_version':1,'profiles':[]},profile,'lab-1')
        catalog=add_reviewed_recipe(catalog,p,'lab-1')
        self.assertEqual(catalog['presets'][0]['recipe']['origin'],'community')
        self.assertEqual(validate_catalog(catalog),catalog)
        with self.assertRaises(ValueError):
            add_reviewed_recipe(catalog,{**p,'origin':'manual'},'lab-1')
        with self.assertRaises(ValueError):
            add_reviewed_recipe({'schema_version':1,'profiles':[]},p,'lab-1')
        await panel_api.ws_switch_preset_delete(h,conn,{'id':2,'preset_id':preset_key({**p,'origin':'manual'})})
        self.assertEqual(len(await lib.snapshot()),1)

    async def test_guided_websocket_stores_without_linking_or_commands(self):
        h=FakeHA();c=Mock(user=SimpleNamespace(id='tester'));callbacks={}
        info=device_info()
        async def attach(_hass,cfg,callback,_info):
            callbacks[cfg['subtype']]=callback
            return Mock()
        with patch.object(panel_api,'_device_info',new=AsyncMock(return_value=info)), patch.object(
                panel_api.mqtt_device_trigger,'async_attach_trigger',new=attach):
            await panel_api.ws_learn_start(h,c,{'id':1,'device_id':'one','guided':True})
            with patch.object(panel_api.time,'monotonic',side_effect=[0,2,4]):
                for _ in range(3): callbacks['single_l1']({})
            panel_api.ws_learn_phase(h,c,{'id':2})
            with patch.object(panel_api.time,'monotonic',side_effect=[7,10]):
                for _ in range(2): callbacks['double_l1']({})
            await panel_api.ws_learn_finish(h,c,{'id':3,'assigned':[]})
            result=c.send_result.call_args.args[1]
            self.assertEqual(result['preset']['gesture'],'native')
            self.assertEqual(len(await preset_library(h).snapshot()),1)
            await panel_api.ws_device_info(h,c,{'id':4,'device_id':'one'})
            self.assertEqual(len(c.send_result.call_args.args[1]['presets']),1)
        h.services.async_call.assert_not_called()
        self.assertEqual(h.entry.options,{})
