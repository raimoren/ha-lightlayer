"""Native Matter remote signals must remain independent and never synthesize clicks."""
import unittest
from unittest.mock import Mock, AsyncMock, patch
from types import SimpleNamespace
from test_runtime import FakeHA, SmartZone, DEFAULTS, DOMAIN
from lightlayer_runtime_test.matter_remote import decode_remote, learn_remote
from lightlayer_runtime_test.discovery import source_identity
from lightlayer_runtime_test.panel_api import _normalized_zone
from lightlayer_runtime_test import panel_api

def source(role, entity='event.bilresa_1'):
    return {'kind':'event','entity_id':entity,'device_id':'remote','remote_role':role}

class MatterRemoteTests(unittest.IsolatedAsyncioTestCase):
    def test_native_semantics(self):
        for action, expected in [('multi_press_1',('toggle',1)),('multi_press_2',('double',1)),
                                 ('multi_press_3',('triple',1)),('long_press',('long',1)),('long_release',('release',1))]:
            self.assertEqual(decode_remote('button_1',action),expected)
        self.assertEqual(decode_remote('wheel_2_up','multi_press_3'),('rotate',3))
        self.assertEqual(decode_remote('wheel_3_down','multi_press_8'),('rotate',8))
        for action in ('initial_press','multi_press_0','multi_press_99','long_press','unknown'):
            self.assertIsNone(decode_remote('wheel_1_up',action))

    def test_learning_requires_two_independent_reports_same_endpoint(self):
        a={'kind':'event','entity_id':'event.a','event_type':'multi_press_1'}
        b={**a,'entity_id':'event.b'}
        self.assertEqual(learn_remote([a],[], 'remote','wheel_1_up')[1],'not_enough')
        self.assertEqual(learn_remote([a,a,b],[], 'remote','wheel_1_up')[1],'ambiguous')
        self.assertEqual(learn_remote([a,a],[], 'remote','wheel_1_up'),([source('wheel_1_up','event.a')],'verified'))
        self.assertEqual(learn_remote([a,a],[source('wheel_1_down','event.a')], 'remote','wheel_1_up')[1],'already_assigned')

    def test_normalization_and_identifiers(self):
        a=source('wheel_1_up'); b=source('wheel_2_up','event.bilresa_4')
        self.assertNotEqual(source_identity(a),source_identity(b))
        rule={'name':'Dim','trigger':{'type':'input','source':source_identity(a),'gesture':'rotate'},'action':{'type':'brightness_step','step_pct':5}}
        settings={**DEFAULTS,'name':'Remote','lights':['light.a'],'sources':[a,b],'rules':[rule]}
        result=_normalized_zone(settings,'l')
        self.assertEqual(result['sources'],[a,b]); self.assertEqual(result['rules'][0]['action']['step_pct'],5)
        with self.assertRaises(ValueError): _normalized_zone({**settings,'sources':[a,{**a,'remote_role':'wheel_2_down'}]},'l')

    async def test_native_wheel_routes_only_explicit_rule_with_count(self):
        h=FakeHA(); a=source('wheel_1_up')
        z=SmartZone(h,'demo',{**DEFAULTS,'name':'Remote','key':'a','lights':['light.a'],'sources':[a]})
        z._set_desired=Mock(); z._accept_inputs_after=0
        z._receive_source(a,'multi_press_2')
        z._set_desired.assert_not_called()
        z._rules=[{'id':'r','name':'Dim','trigger':{'type':'input','source':source_identity(a),'gesture':'rotate'},'when':{},'action':{'type':'brightness_step','step_pct':5}}]
        z._desired_on=True; z._brightness_pct=50
        h.states['light.a']=SimpleNamespace(state='on',attributes={'supported_color_modes':['brightness']})
        z._receive_source(a,'multi_press_3')
        z._set_desired.assert_called_once_with(True,brightness_pct=65,transition=0,reason='physical',relative_step=True)
        z._set_desired.reset_mock(); z._desired_on=False
        z._receive_source(a,'multi_press_3')
        z._set_desired.assert_not_called()
        z._desired_on=True; z._settings['management_enabled']=False
        z._receive_source(a,'multi_press_3')
        z._set_desired.assert_not_called()


    async def test_native_button_triple_and_hold_are_separate_and_never_software_pairs(self):
        h=FakeHA(); a=source('button_1')
        z=SmartZone(h,'demo',{**DEFAULTS,'name':'Remote','key':'a','lights':['light.a'],'sources':[a]})
        z._set_desired=Mock(); z._accept_inputs_after=0; z._fire_rule=Mock(return_value=True)
        for i,gesture in enumerate(('toggle','double_native','triple','long','release')):
            z._rules.append({'id':str(i),'name':gesture,'trigger':{'type':'input','source':source_identity(a),'gesture':gesture},'when':{},'action':{'type':'toggle'}})
        for action, gesture in [('multi_press_1','toggle'),('multi_press_2','double_native'),('multi_press_3','triple'),('long_press','long'),('long_release','release')]:
            z._receive_source(a,action)
            self.assertEqual(z._fire_rule.call_args.args[0]['name'],gesture)
        self.assertFalse(z._pending_presses)
        self.assertEqual(z._fire_rule.call_count,5)

    async def test_color_temperature_bounds_and_brightness_clamping(self):
        h=FakeHA(); a=source('wheel_3_down')
        z=SmartZone(h,'demo',{**DEFAULTS,'name':'Remote','key':'a','lights':['light.a'],'sources':[a]})
        z._set_desired=Mock(); z._accept_inputs_after=0; z._desired_on=True; z._kelvin=3000
        h.states['light.a']=SimpleNamespace(state='on',attributes={'supported_color_modes':['color_temp'],'min_color_temp_kelvin':2700,'max_color_temp_kelvin':6500})
        r={'id':'r','name':'Temperature','trigger':{'type':'input','source':source_identity(a),'gesture':'rotate'},'when':{},'action':{'type':'color_temp_step','step_kelvin':-200}}
        z._rules=[r]; z._receive_source(a,'multi_press_4')
        z._set_desired.assert_called_once_with(True,kelvin=2700,transition=0,reason='physical',relative_step=True)
        z._set_desired.reset_mock(); z._brightness_pct=10
        r['action']={'type':'brightness_step','step_pct':-5}; z._receive_source(a,'multi_press_4')
        z._set_desired.assert_called_once_with(True,brightness_pct=1,transition=0,reason='physical',relative_step=True)

    async def test_session_is_read_only_and_returns_verified_role(self):
        h=FakeHA(); a=source('button_1')
        z=SmartZone(h,'demo',{**DEFAULTS,'name':'Remote','key':'a','lights':['light.a'],'sources':[a]})
        z._accept_inputs_after=0; z._set_desired=Mock()
        z._rules=[{'id':'r','name':'Toggle','trigger':{'type':'input','source':source_identity(a),'gesture':'toggle'},'when':{},'action':{'type':'toggle'}}]
        h.data[DOMAIN]['demo']=[z]; c=Mock(user=SimpleNamespace(id='user'))
        info={'model':'BILRESA','fingerprint':{'integrations':['matter']},'sources':[{'kind':'event','entity_id':a['entity_id']}],
              'channel_count':2,'matter_event_entities':[a['entity_id']]}
        callbacks=[]
        self.addCleanup(panel_api._stop_session,h,'user')
        with patch.object(panel_api,'_device_info',new=AsyncMock(return_value=info)), patch.object(panel_api,'async_track_state_change_event',side_effect=lambda h,e,cb:(callbacks.append(cb),Mock())[1]):
            await panel_api.ws_learn_start(h,c,{'id':1,'device_id':'remote','remote_role':'button_1'})
        c.send_error.assert_not_called(); self.assertEqual(len(callbacks),1)
        for n in range(2):
            z._receive_source(a,'multi_press_1')
            callbacks[0](SimpleNamespace(data={'old_state':SimpleNamespace(state=str(n)), 'new_state':SimpleNamespace(state=str(n+1),attributes={'event_type':'multi_press_1'})}))
        z._set_desired.assert_not_called()
        await panel_api.ws_learn_finish(h,c,{'id':2,'assigned':[]})
        self.assertEqual(c.send_result.call_args.args[1]['sources'],[a])
        z._set_desired.assert_not_called()
        z._receive_source(a,'multi_press_1')
        z._set_desired.assert_called_once()
