"""Tasmota snapshot wizard: parse, sanitize, bind to HA and observe only."""
import json
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_runtime import FakeHA, Store
from lightlayer_runtime_test import panel_api as api
from lightlayer_runtime_test.tasmota_wizard import (parse_console, describe_snapshot,
    tasmota_profiles, STORAGE_KEY)
from lightlayer_runtime_test.switch_presets import guided_preset, resolve_preset
from lightlayer_runtime_test.discovery import source_identity
from lightlayer_runtime_test.switch_library import observed_modes

FP={'manufacturer':'Tasmota','model':'Sonoff MINIR4','model_id':'','hardware':'','firmware':'15.4.0','integrations':['tasmota']}
INPUT='binary_sensor.external_input'
ROWS=[
    {'StatusFWR':{'Version':'15.4.0(release-tasmota32)','Hardware':'ESP32-D0WD-V3 v3.1','secret':'discard'}},
    {'Module':{'0':'Sonoff MINIR4'}},
    {'NAME':'Sonoff MINIR4','ARCH':'ESP32','GPIO':[32,0,576,224,160],'FLAG':0,'BASE':1},
    {'GPIO':'Not supported'},{'SwitchMode1':2},{'SwitchDebounce':50},{'ButtonDebounce':50},
    {'SetOption1':'OFF'},{'SetOption11':'OFF'},{'SetOption13':'OFF'},{'SetOption32':40},
    {'SetOption61':'OFF'},{'SetOption73':'OFF'},{'SetOption114':'ON'},
    {'SwitchTopic':'0'},{'ButtonTopic':'0'},
    {'Rule1':{'State':'OFF','Rules':'PRIVATE RULE CONTENT'}},
    {'Rule2':{'State':'OFF','Rules':''}},{'Rule3':{'State':'OFF','Rules':''}},
]
def console(rows=ROWS):
    return '\n'.join('19:48:04 MQT: stat/private_device/RESULT = '+json.dumps(r) for r in rows)

def info(report):
    return {'id':'dev','name':'MINIR4','model':'Sonoff MINIR4','fingerprint':FP,
            'sources':[{'kind':'entity','entity_id':INPUT},{'kind':'entity','entity_id':'switch.relay'}],
            'entity_markers':{},'settings':{'tasmota_config':report['signature']},
            'tasmota_inputs':[INPUT],'tasmota_profile':report,'channel_count':1}

class WizardTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        Store.data.pop(STORAGE_KEY,None)
        self.addCleanup(Store.data.pop,STORAGE_KEY,None)

    def test_user_shape_and_privacy(self):
        p=parse_console(console())
        r=describe_snapshot(p,FP,[INPUT])
        self.assertTrue(r['portable'])
        self.assertEqual(p['SwitchMode1'],2)
        self.assertTrue(p['SetOption114']);self.assertFalse(p['SetOption73'])
        self.assertFalse(p['Rule1'])
        self.assertNotIn('private_device',json.dumps(p))
        self.assertNotIn('PRIVATE RULE CONTENT',json.dumps(p))
        self.assertNotIn('secret',json.dumps(p))
        self.assertEqual(observed_modes({'tasmota_config':r['signature']}),{'tasmota_config':[r['signature']]})
        self.assertFalse(describe_snapshot(p,{**FP,'firmware':'15.5.0'},[INPUT])['matches'])
        self.assertFalse(describe_snapshot(p,{**FP,'model':'Other'},[INPUT])['matches'])
        self.assertFalse(describe_snapshot(p,FP,[INPUT,'binary_sensor.second'])['portable'])
        other={**p,'firmware':'15.5.0(release-tasmota32)'}
        self.assertEqual(describe_snapshot(other,{**FP,'firmware':'15.5.0'},[INPUT])['signature'],r['signature'])

    def test_custom_rule_topics_and_conflict(self):
        rows=deepcopy(ROWS);rows[-3]['Rule1']['State']='ON';rows[-5]['SwitchTopic']='private/secret'
        report=describe_snapshot(parse_console(console(rows)),FP,[INPUT])
        self.assertFalse(report['portable']);self.assertTrue(report['custom'])
        self.assertNotIn('private/secret',json.dumps(report))
        for bad in (console(ROWS+[{'SwitchMode1':1}]),'{"StatusFWR":{"Version":"15.4.0"}}','x'*32001):
            with self.assertRaises(ValueError):parse_console(bad)
        with self.assertRaises(ValueError):
            parse_console(console()+'\n'+console([{'SwitchMode1':2}]).replace('private_device','second'))

    async def test_inspect_persists_only_sanitized_and_rejects_mismatch(self):
        h=FakeHA();c=Mock()
        base=info(describe_snapshot(parse_console(console()),FP,[INPUT]))
        with patch.object(api,'_device_info',AsyncMock(return_value=base)):
            await api.ws_tasmota_inspect(h,c,{'id':1,'device_id':'dev','console_text':console()})
        c.send_error.assert_not_called()
        stored=await tasmota_profiles(h).get('dev',FP,[INPUT])
        self.assertTrue(stored['portable']);self.assertNotIn('PRIVATE RULE CONTENT',json.dumps(Store.data[STORAGE_KEY]))
        with patch.object(api,'_device_info',AsyncMock(return_value={**base,'fingerprint':{**FP,'firmware':'15.4.1'}})):
            await api.ws_tasmota_inspect(h,c,{'id':2,'device_id':'other','console_text':console()})
        self.assertFalse(c.send_result.call_args.args[1]['matches'])
        self.assertIsNone(await tasmota_profiles(h).get('other',FP,[INPUT]))
        h.services.async_call.assert_not_called()

    async def test_only_selected_input_subscribed_no_actuation(self):
        h=FakeHA();c=Mock(user=SimpleNamespace(id='user'))
        report=describe_snapshot(parse_console(console()),FP,[INPUT])
        base=info(report);callbacks=[]
        self.addCleanup(api._stop_session,h,'user')
        with patch.object(api,'_device_info',AsyncMock(return_value=base)),patch.object(api,'async_track_state_change_event',side_effect=lambda h,entities,cb:(callbacks.append(entities),Mock())[1]):
            await api.ws_learn_start(h,c,{'id':1,'device_id':'dev','guided':True,'tasmota_input':INPUT})
            c.send_error.assert_not_called()
            self.assertEqual(callbacks,[[INPUT]])
            await api.ws_learn_start(h,c,{'id':2,'device_id':'dev','guided':True,'tasmota_input':'switch.relay'})
            self.assertEqual(c.send_error.call_args.args[1],'invalid_tasmota_input')
        h.services.async_call.assert_not_called()

    def test_reusable_recipe_requires_config_identity(self):
        report=describe_snapshot(parse_console(console()),FP,[INPUT])
        base=info(report);source=base['sources'][0]
        rows=[{'input':source,'action':state,'at':at,'source':source_identity(source)}
              for i in range(3) for at,state in ((i*3.,'on'),(i*3.+.15,'off'))]
        p,s,result=guided_preset(base,rows,[],modes=observed_modes(base['settings']))
        self.assertEqual(result,'verified');self.assertEqual(p['modes']['tasmota_config'],[report['signature']])
        self.assertIsNone(resolve_preset(p,{**base,'settings':{}}))
        self.assertIsNone(resolve_preset(p,{**base,'settings':{'tasmota_config':'a'*64}}))
        self.assertIsNotNone(resolve_preset(p,base))
        p,s,result=guided_preset({**base,'tasmota_profile':{**report,'portable':False}},rows,[],modes=observed_modes(base['settings']))
        self.assertIsNone(p);self.assertEqual(result,'device_only')
