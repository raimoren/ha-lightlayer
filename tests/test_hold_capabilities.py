"""Per-control capability evidence and hold-to-dim safety."""
import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from test_runtime import FakeHA, SmartZone, DEFAULTS
from lightlayer_runtime_test.discovery import source_identity
from lightlayer_runtime_test.rules import normalize_rules
from lightlayer_runtime_test.control_capabilities import capability_report, control_matches

REMOTE={'kind':'event','entity_id':'event.bilresa_button_1','device_id':'d','remote_role':'button_1'}
def sample(source,action,phase,at):
    return {'input':source,'action':action,'phase':phase,'at':at}
def item(action,entity='event.bilresa_button_1'):
    return {'kind':'event','entity_id':entity,'event_type':action}
def mqtt(action):
    return {'kind':'z2m_action','topic':'zigbee2mqtt/remote','subtype':action}

class CapabilityTests(unittest.TestCase):
    def test_native_held_and_released_same_endpoint(self):
        rows=[sample(item('multi_press_1'),'multi_press_1','single',1),
              sample(item('long_press'),'long_press','hold',3),
              sample(item('long_release','event.other'),'long_release','hold',5)]
        r=capability_report(REMOTE,rows,{'single','hold'},['multi_press_1','long_press','long_release'])
        self.assertEqual(r['capabilities']['single'],'detected')
        self.assertEqual(r['capabilities']['double'],'unavailable')
        self.assertEqual(r['capabilities']['hold'],'detected')
        self.assertEqual(r['capabilities']['release'],'not_detected')
        self.assertFalse(r['smart_hold'])
        rows.append(sample(item('long_release'),'long_release','hold',6))
        r=capability_report(REMOTE,rows,{'single','hold'},['multi_press_1','long_press','long_release'])
        self.assertTrue(r['smart_hold']);self.assertEqual(r['hold_source'],REMOTE);self.assertEqual(r['release_source'],REMOTE)

    def test_unattempted_is_not_tested_and_wheel_is_not_button(self):
        wheel={**REMOTE,'remote_role':'wheel_1_up'}
        result=capability_report(wheel,[sample(item('multi_press_3'),'multi_press_3','single',1)],{'single'},['multi_press_1','multi_press_3'])
        self.assertEqual(result['capabilities']['rotate'],'detected')
        self.assertEqual(result['capabilities']['triple'],'unavailable')
        self.assertEqual(capability_report(REMOTE,[],set(),[])['capabilities']['hold'],'not_tested')

    def test_zigbee_exact_channel_and_ordered_pair(self):
        source=mqtt('single_l1')
        self.assertTrue(control_matches(source,mqtt('hold_l1')))
        self.assertFalse(control_matches(source,mqtt('release_l2')))
        rows=[sample(mqtt('hold_l1'),'hold_l1','hold',2),sample(mqtt('release_l2'),'release_l2','hold',4)]
        self.assertFalse(capability_report(source,rows,{'hold'},[])['smart_hold'])
        rows.append(sample(mqtt('release_l1'),'release_l1','hold',5))
        r=capability_report(source,rows,{'hold'},[])
        self.assertTrue(r['smart_hold']);self.assertEqual(r['hold_source'],mqtt('hold_l1'));self.assertEqual(r['release_source'],mqtt('release_l1'))

    def test_rule_uses_same_control_release(self):
        start,release=mqtt('hold_l1'),mqtt('release_l1')
        r={'id':'h','name':'Dim','trigger':{'type':'input','source':source_identity(start),'gesture':'long'},'when':{},'action':{'type':'smart_hold','release_source':source_identity(release),'duration_seconds':5,'minimum_pct':5,'off_at_minimum':True}}
        self.assertEqual(normalize_rules([r],[start,release],[])[0]['action'],r['action'])
        with self.assertRaises(ValueError):
            normalize_rules([r],[start,mqtt('release_l2')],[])
        with self.assertRaises(ValueError):
            normalize_rules([r],[start,release],[],local=False)

class HoldRuntimeTests(unittest.IsolatedAsyncioTestCase):
    def setup_zone(self,on):
        h=FakeHA(); h.states['light.a']=SimpleNamespace(state='on' if on else 'off',attributes={'supported_color_modes':['brightness'],'brightness':128})
        r={'id':'h','name':'Dim','trigger':{'type':'input','source':source_identity(REMOTE),'gesture':'long'},'when':{},'action':{'type':'smart_hold','release_source':source_identity(REMOTE),'duration_seconds':2,'minimum_pct':5,'off_at_minimum':False}}
        z=SmartZone(h,'demo',{**DEFAULTS,'key':'a','name':'A','lights':['light.a'],'sources':[REMOTE],'rules':[r]})
        z._desired_on=on;z._brightness_pct=50 if on else 0;z._accept_inputs_after=0;z._apply_outputs=AsyncMock()
        return z

    async def test_off_hold_turns_on_dim_and_release_stops(self):
        z=self.setup_zone(False)
        z._receive_source(REMOTE,'long_press'); self.assertTrue(z._desired_on);self.assertEqual(z._brightness_pct,5)
        await asyncio.sleep(.45); self.assertGreater(z._brightness_pct,5)
        z._receive_source(REMOTE,'long_release'); value=z._brightness_pct
        await asyncio.sleep(.5);self.assertEqual(z._brightness_pct,value)

    async def test_on_hold_dims_other_release_does_not_stop_and_pause_does(self):
        z=self.setup_zone(True);z._receive_source(REMOTE,'long_press')
        await asyncio.sleep(.45);self.assertLess(z._brightness_pct,50)
        z._receive_source({**REMOTE,'entity_id':'event.other'},'long_release')
        value=z._brightness_pct;await asyncio.sleep(.45);self.assertLess(z._brightness_pct,value)
        z.set_management_enabled(False); value=z._brightness_pct;await asyncio.sleep(.45);self.assertEqual(z._brightness_pct,value)

class CapabilitySessionTests(unittest.IsolatedAsyncioTestCase):
    async def test_capability_probe_saves_verified_control_without_linking_or_commands(self):
        from unittest.mock import Mock, patch
        from lightlayer_runtime_test import panel_api
        from test_runtime import Store
        h=FakeHA(); c=Mock(user=SimpleNamespace(id='cap-user')); callbacks=[]
        info={'model':'BILRESA','id':'d','sources':[{'kind':'event','entity_id':REMOTE['entity_id']}],
              'fingerprint':{'integrations':['matter']},'channel_count':2,
              'matter_event_entities':[REMOTE['entity_id']], 'event_types':{REMOTE['entity_id']:['multi_press_1','long_press','long_release']}}
        self.addCleanup(panel_api._stop_session,h,'cap-user')
        self.addCleanup(Store.data.pop,'lightlayer.control_capabilities',None)
        with patch.object(panel_api,'_device_info',new=AsyncMock(return_value=info)), patch.object(panel_api,'async_track_state_change_event',side_effect=lambda h,e,cb:(callbacks.append(cb),Mock())[1]):
            await panel_api.ws_learn_start(h,c,{'id':1,'device_id':'d','capability_source':REMOTE})
        c.send_error.assert_not_called()
        for phase in ('double','triple','hold'):
            panel_api.ws_learn_phase(h,c,{'id':2})
            self.assertEqual(c.send_result.call_args.args[1]['phase'],phase)
        for n,event in enumerate(('long_press','long_release')):
            callbacks[0](SimpleNamespace(data={'old_state':SimpleNamespace(state=str(n)), 'new_state':SimpleNamespace(state=str(n+1),attributes={'event_type':event})}))
            await asyncio.sleep(.2)
        await panel_api.ws_learn_finish(h,c,{'id':3,'assigned':[]})
        result=c.send_result.call_args.args[1]
        self.assertEqual(result['sources'],[])
        self.assertTrue(result['control_profile']['smart_hold'])
        self.assertTrue(result['saved'])
        h.services.async_call.assert_not_called()
        self.assertEqual(len(Store.data['lightlayer.control_capabilities']['controls']),1)

class AdditionalHoldSafetyTests(unittest.IsolatedAsyncioTestCase):
    async def test_native_triple_is_not_a_double_for_non_matter_event(self):
        from lightlayer_runtime_test.logic import action_intent
        self.assertEqual(action_intent('triple_l1'),'triple')
        self.assertEqual(action_intent('multi_press_3'),'triple')

    async def test_dim_down_at_already_low_brightness_never_brightens(self):
        z=HoldRuntimeTests().setup_zone(True);z._brightness_pct=2
        z._receive_source(REMOTE,'long_press');await asyncio.sleep(.45)
        self.assertLessEqual(z._brightness_pct,2)
        z._receive_source(REMOTE,'long_release')

    async def test_repeat_hold_cannot_restart_at_limit_before_release(self):
        z=HoldRuntimeTests().setup_zone(True);z._brightness_pct=5
        z._receive_source(REMOTE,'long_press');await asyncio.sleep(.45)
        self.assertIsNone(z._hold_dim)
        z._receive_source(REMOTE,'long_press')
        self.assertIsNone(z._hold_dim)
        z._receive_source(REMOTE,'long_release');self.assertIsNone(z._held_control)

    async def test_release_source_cannot_be_a_different_fixed_gesture(self):
        start=mqtt('hold_l1')
        r={'name':'Dim','trigger':{'type':'input','source':source_identity(start),'gesture':'long'},'when':{},'action':{'type':'smart_hold','release_source':source_identity(start)}}
        with self.assertRaises(ValueError):
            normalize_rules([r],[start],[])
