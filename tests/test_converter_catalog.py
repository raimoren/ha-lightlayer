"""Converter metadata is advertised evidence only, not a physical input test."""
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_runtime import FakeHA
from lightlayer_runtime_test import converter_catalog as cc, z2m_input as z2m, panel_api as api


def bridge_device(ieee='0x1234567890123456', firmware='1.0.8', actions=None, **extra):
    return {'ieee_address':ieee,'friendly_name':'bedroom/relay','supported':True,
        'model_id':'ZBMINIR2','software_build_id':firmware,'definition':{
            'vendor':'SONOFF','model':'ZBMINIR2','source':'native',
            'exposes':[{'type':'enum','property':'action','access':1,'values':actions or ['toggle']},
                       {'type':'enum','property':'state','access':7,'values':['ON','OFF']}]},
        **extra}


def ha_device(ieee='0x1234567890123456'):
    return SimpleNamespace(id='ha-device',name='Private relay',name_by_user=None,
        manufacturer='SONOFF',model='Zigbee smart switch',model_id='ZBMINIR2',
        identifiers={('mqtt',ieee)},connections=set())


class ConverterCatalogTests(unittest.TestCase):
    def test_bundled_catalog_is_real_and_contains_models_and_firmware_gates(self):
        data=cc.read_converter_catalog()
        self.assertEqual(data['converter_version'],'26.143.0')
        self.assertEqual(data['definitions_examined'],4774)
        self.assertEqual(data['definition_failures'],0)
        self.assertEqual(len(data['models']),844)
        self.assertEqual(data['relay_mode_definitions'],134)
        self.assertEqual(data['conditional_definitions'],8)
        self.assertEqual(sum(bool(m['relay_modes']) for m in data['models']),155)
        self.assertEqual(sum(any(r['kind'] in ('detach','smart_bulb') for r in m['relay_modes']) for m in data['models']),115)
        models={(m['vendor'],m['model']):m for m in data['models']}
        self.assertIn('double_click',models['SONOFF','ZBMINIR2']['actions'])
        self.assertIn('brightness_stop',models['IKEA','E1743']['actions'])
        self.assertIn('release',models['Xiaomi','WXKG01LM']['actions'])
        sonoff=next(r for r in data['firmware_rules'] if r['model']=='ZBMINIR2')
        self.assertEqual(sonoff['minimum'],'1.1.0')
        self.assertEqual(sonoff['actions_before'],['toggle'])
        self.assertNotIn('double_click',sonoff['actions_before'])
        self.assertIn('double_click',sonoff['actions_from'])
        self.assertNotIn('release',sonoff['actions_from'])

    def test_detach_modes_and_conditional_probes(self):
        data=cc.read_converter_catalog()
        by={(m['vendor'],m['model']):m for m in data['models']}
        self.assertEqual(by['SONOFF','ZBMINIR2']['relay_modes'],[{'property':'detach_relay_mode','kind':'detach','values':['false','true'],'detached_values':['true'],'conditional':False}])
        aqara=by['Aqara','LLKZMK12LM']['relay_modes']
        self.assertEqual({r['property'] for r in aqara},{'operation_mode_l1','operation_mode_l2'})
        sonoff=by['SONOFF','MINI-ZB2GS']['relay_modes']
        self.assertEqual({r['property'] for r in sonoff},{'detach_relay_mode.detach_relay_outlet1','detach_relay_mode.detach_relay_outlet2'})
        self.assertTrue(all(r['detached_values']==['ENABLE'] for r in sonoff))
        self.assertEqual(by['Inovelli','VZM31-SN']['relay_modes'][0]['kind'],'smart_bulb')
        for vendor,model in [('Bosch','BMCT-DZ'),('Bosch','BMCT-RZ'),('Bosch','BMCT-SLZ'),('Shelly','S4SW-001X8EU'),('Shelly','S4SW-001X16EU')]:
            self.assertTrue(any(r['kind']=='detach' and r['conditional'] for r in by[vendor,model]['relay_modes']))
        self.assertTrue(all(r['kind']=='scene' for r in by['Tuya','TS0726_2_gang']['relay_modes']))
        self.assertEqual(by['Shelly','S4PL-00416EU']['actions'],[])
        self.assertTrue(all(r['detached_values']==['detached'] for r in by['Shelly','S4PL-00416EU']['relay_modes']))
        self.assertFalse(by['IKEA','E1743']['relay_modes'])

    def test_local_relay_mode_classification_does_not_infer_state_or_actions(self):
        expose=[
            {'type':'binary','name':'detach_relay_mode','property':'detach_relay_mode','access':7,'value_on':True,'value_off':False},
            {'type':'enum','property':'operation_mode_l1','access':7,'values':['control_relay','decoupled']},
            {'type':'enum','property':'external_trigger_mode','access':7,'values':['pulse','edge']},
            {'type':'enum','property':'power_on_behavior','access':7,'values':['on','off','previous']},
            {'type':'binary','property':'child_lock','access':7,'value_on':'ON','value_off':'OFF'},
            {'type':'enum','property':'operation_mode','access':7,'values':['command','event']},
            {'type':'composite','property':'buttons_enabled','access':3,'features':[{'type':'binary','property':'switch_0','access':3,'value_on':'momentary','value_off':'detached'}]},
            {'type':'enum','property':'switch_mode_l2','access':7,'values':['coupled','only_long_press_decoupled']},
            {'type':'enum','property':'switch_mode','access':7,'values':['switch','scene']},
            {'type':'enum','property':'read_only_mode','access':1,'values':['decoupled','coupled']},
            {'type':'enum','property':'malformed','access':7,'values':[{'decoupled':True}]},
            {'type':'enum','property':'bad/<script>','access':7,'values':['decoupled','coupled']}
        ]
        rows=cc.exposed_relay_modes(expose)
        self.assertEqual({r['property']:r['kind'] for r in rows},{'detach_relay_mode':'detach','operation_mode_l1':'detach','buttons_enabled.switch_0':'detach','switch_mode_l2':'partial'})
        self.assertEqual(next(r for r in rows if r['property']=='detach_relay_mode')['detached_values'],['true'])
        self.assertTrue(all(r['conditional'] is False for r in rows))
        with_switch=cc.exposed_relay_modes(expose+[{'type':'switch','features':[]}])
        self.assertIn('scene',[r['kind'] for r in with_switch])
        dev=bridge_device()
        dev['definition']['exposes']=expose
        profile=cc.local_converter_profile(dev)
        self.assertEqual(profile['relay_modes'],rows)
        self.assertFalse(profile['action_enum'])
        self.assertFalse(cc.advertised_recipes({'converter_device':profile,'mqtt_topic':'zigbee2mqtt/device'}))

    def test_bridge_fingerprint_not_model_name_and_local_version_not_catalog_union(self):
        d=bridge_device()
        metadata=z2m.bridge_device_metadata([d],ha_device())
        self.assertEqual(metadata['topic'],'zigbee2mqtt/bedroom/relay')
        self.assertEqual(metadata['profile']['actions'],['toggle'])
        self.assertEqual(metadata['profile']['firmware'],'1.0.8')
        self.assertNotIn('ieee_address',metadata['profile'])
        self.assertNotIn('friendly_name',metadata['profile'])
        catalog=cc.catalog_for_device(cc.read_converter_catalog(),{'manufacturer':'SONOFF','model':'Generic'},metadata['profile'])
        self.assertIn('double_click',catalog['actions'])
        self.assertIsNone(z2m.bridge_device_metadata([d],ha_device('0x2222222222222222')))
        self.assertIsNone(z2m.bridge_device_metadata([d,d],ha_device()))
        self.assertIsNone(z2m.bridge_device_metadata(z2m.bridge_devices_by_ieee([d,d]),ha_device()))
        bad={**d,'friendly_name':'test/set'}
        self.assertIsNone(z2m.bridge_device_metadata([bad],ha_device())['topic'])

    def test_only_action_enum_and_safe_known_actions_are_proposed(self):
        values=['toggle_l1','double_click_l1','toggle_l2','long_press_l1','release_l1','brightness_move_up','unknown','bad/#']
        metadata=z2m.bridge_device_metadata([bridge_device(firmware='1.1.1',actions=values)],ha_device())
        info={'converter_device':metadata['profile'],'mqtt_topic':metadata['topic'],'id':'ha-device',
              'sources':[{'kind':'mqtt_device','subtype':'toggle_l2','device_id':'ha-device'}]}
        recipes=cc.advertised_recipes(info)
        self.assertEqual(len(recipes),2)
        native=next(r for r in recipes if r['gesture']=='native')
        self.assertEqual(native['actions'],['double_click_l1','toggle_l1'])
        self.assertTrue(all(s['kind']=='z2m_action' and s['topic']==metadata['topic'] for s in native['sources']))
        single=next(r for r in recipes if r['gesture']=='single')
        self.assertEqual(single['sources'],info['sources'])
        self.assertEqual(cc.advertised_recipes({**info,'mqtt_topic':None}),[])
        self.assertEqual(cc.advertised_recipes({**info,'converter_device':None}),[])
        state_only=bridge_device();state_only['definition']['exposes']=[{'type':'enum','property':'state','access':7,'values':['ON','OFF']}]
        self.assertFalse(cc.local_converter_profile(state_only)['action_enum'])
        self.assertIsNone(cc.local_converter_profile({**state_only,'supported':False}))

    def test_firmware_rule_and_catalog_identity_are_not_generic_guesses(self):
        d=cc.read_converter_catalog()
        self.assertIsNone(cc.catalog_for_device(d,{'manufacturer':'SONOFF','model':'Zigbee smart switch'}))
        hint=cc.catalog_for_device(d,{'manufacturer':'SONOFF','model':'Zigbee smart switch','model_id':'ZBMINIR2'})
        self.assertEqual(hint['model'],'ZBMINIR2')
        self.assertEqual(hint['firmware_rules'][0]['minimum'],'1.1.0')


class LocalConverterAPITests(unittest.IsolatedAsyncioTestCase):
    async def test_snapshot_read_only_and_device_recipe_separate(self):
        h=FakeHA();dev=ha_device()
        d=bridge_device(firmware='1.1.1',actions=['toggle','double_click','long_press'])
        capture={}
        unsubscribe=Mock()
        async def subscribe(_h,topic,callback):
            capture['topic']=topic
            callback(SimpleNamespace(payload=json.dumps([d]),retain=True))
            return unsubscribe
        c=Mock()
        with patch.object(api.mqtt,'async_subscribe',side_effect=subscribe,create=True):
            metadata=await z2m.resolve_z2m_device(h,dev)
            self.assertEqual(capture['topic'],'zigbee2mqtt/bridge/devices')
            self.assertEqual(metadata['profile']['firmware'],'1.1.1')
            unsubscribe.assert_called_once()
            profile=metadata['profile']
            info={'id':dev.id,'name':dev.name,'fingerprint':{'manufacturer':'SONOFF','model':'ZBMINIR2'},
                  'converter_device':profile,'mqtt_topic':metadata['topic'],'sources':[]}
            with patch.object(api,'_device_info',AsyncMock(return_value=info)),patch.object(api.dr,'async_get',return_value=SimpleNamespace(devices={dev.id:dev})),patch.object(api,'_device_entities',return_value=[]):
                await api.ws_device_info(h,c,{'id':1,'device_id':dev.id})
                result=c.send_result.call_args.args[1]
                self.assertEqual(result['converter_model']['model'],'ZBMINIR2')
                self.assertEqual(result['advertised_recipes'][0]['gesture'],'native')
                self.assertEqual(result['presets'],[])
                with patch.object(api,'read_bridge_devices',AsyncMock()) as bridge:
                    await api.ws_switch_presets(h,c,{'id':20,'catalog_only':True})
                    mappings=c.send_result.call_args.args[1]
                    bridge.assert_not_awaited()
                    self.assertEqual(set(mappings),{'presets','converter_catalog','matter_catalog','converter_reviews'})
                    self.assertEqual(len(mappings['converter_catalog']['models']),844)
                await api.ws_switch_presets(h,c,{'id':2})
                library=c.send_result.call_args.args[1]
                self.assertTrue(library['converter_bridge_available'])
                self.assertEqual(len(library['converter_catalog']['models']),844)
                self.assertEqual(library['converter_devices'][0]['id'],dev.id)
                self.assertNotIn('ieee_address',library['converter_devices'][0])
                # Devices that advertise relay detachment but no action enum still appear.
                d['definition']['exposes']=[{'type':'binary','property':'detach_relay_mode','access':7,'value_on':True,'value_off':False}]
                await api.ws_switch_presets(h,c,{'id':4})
                relay=c.send_result.call_args.args[1]['converter_devices'][0]
                self.assertEqual(relay['actions'],[])
                self.assertEqual(relay['relay_modes'][0]['kind'],'detach')
                await api.ws_switch_library(h,c,{'id':3})
                self.assertNotIn('converter_devices',c.send_result.call_args.args[1])
        self.assertEqual(h.entry.options,{})
        h.services.async_call.assert_not_called()
