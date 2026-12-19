"""Replays the observed external switch mode 12 sequence without live hardware."""
import json
from types import SimpleNamespace
import unittest
from test_runtime import FakeHA, SmartZone, DEFAULTS
from lightlayer_runtime_test import tasmota_wizard as wizard
from lightlayer_runtime_test.discovery import source_identity, gesture_source_key
from lightlayer_runtime_test.control_capabilities import capability_report, control_matches
from lightlayer_runtime_test.switch_presets import guided_preset

SRC={'kind':'tasmota_action','device_id':'d','topic':'stat/test/RESULT','subtype':'toggle_l1'}

def message(action, channel=1, retain=False):
    return SimpleNamespace(payload=json.dumps({f'Switch{channel}':{'Action':action}}),retain=retain)

class TasmotaGestureTests(unittest.TestCase):
    def decoder(self):
        self.assertTrue(hasattr(wizard,'TasmotaGesture'), 'The dedicated Tasmota mode 11/12 decoder is missing')
        return wizard.TasmotaGesture(1)

    def test_exact_single_and_double_sequence(self):
        d=self.decoder()
        seq=[(0,'TOGGLE'),(.303,'POWER_CLEAR'),(5.502,'TOGGLE'),(5.652,'POWER_INV'),(5.751,'POWER_100'),(6.253,'POWER_CLEAR')]
        self.assertEqual([x for t,a in seq if (x:=d.feed(message(a),t))],['toggle_l1','double_l1'])

    def test_hold_release_ignores_noise_and_retained_messages(self):
        d=self.decoder()
        self.assertIsNone(d.feed(message('TOGGLE',2),0))
        self.assertIsNone(d.feed(message('POWER_100',retain=True),.1))
        self.assertIsNone(d.feed(message('TOGGLE'),1))
        self.assertEqual(d.feed(message('POWER_INCREMENT'),1.2),'hold_l1')
        self.assertEqual(d.feed(message('POWER_INCREMENT'),1.4),'hold_l1')
        self.assertEqual(d.feed(message('POWER_RELEASE'),3),'release_l1')
        self.assertIsNone(d.feed(message('POWER_CLEAR'),3.5))
        self.assertIsNone(d.feed(message('POWER_CLEAR'),4))
        self.assertIsNone(d.feed(message('TOGGLE'),5))
        self.assertIsNone(d.feed(message('POWER_CLEAR'),30))

    def test_distinct_topics_channels_and_capabilities(self):
        double={**SRC,'subtype':'double_l1'};hold={**SRC,'subtype':'hold_l1'};release={**SRC,'subtype':'release_l1'}
        self.assertEqual(gesture_source_key(SRC),gesture_source_key(double))
        self.assertNotEqual(source_identity(SRC),source_identity({**SRC,'topic':'stat/other/RESULT'}))
        self.assertTrue(control_matches(SRC,hold));self.assertFalse(control_matches(SRC,{**hold,'subtype':'hold_l2'}))
        rows=[{'input':s,'action':s['subtype'],'phase':phase,'at':t} for s,phase,t in ((SRC,'single',1),(double,'double',3),(hold,'hold',5),(release,'hold',7))]
        self.assertTrue(capability_report(SRC,rows,{'single','double','hold'},[])['smart_hold'])

    def test_learned_recipe_resolves_on_new_matching_device(self):
        from lightlayer_runtime_test.switch_presets import resolve_preset
        from lightlayer_runtime_test.switch_library import observed_modes
        from test_tasmota_wizard import FP, ROWS, console
        config=wizard.parse_console(console())
        config.update(SwitchMode1=12,SetOption32=5)
        report=wizard.describe_snapshot(config,FP,[],'stat/test/RESULT')
        self.assertTrue(report['portable'])
        sources=wizard.dimmer_sources(report,'d')
        info={'id':'d','sources':sources,'fingerprint':FP,'settings':{'tasmota_config':report['signature']},'tasmota_profile':report}
        def row(s,t):
            return {'input':s,'source':source_identity(s),'action':s['subtype'],'at':t}
        p,bindings,result=guided_preset(info,[row(sources[0],x) for x in (0,3,6)],[row(sources[1],x) for x in (0,3)],modes=observed_modes(info['settings']))
        self.assertEqual(result,'verified');self.assertEqual(p['gesture'],'native')
        self.assertEqual(len(bindings),2)
        self.assertNotIn('stat/test',json.dumps(p))
        other=wizard.describe_snapshot(config,FP,[],'stat/other/RESULT')
        new={**info,'id':'other','tasmota_profile':other,'sources':wizard.dimmer_sources(other,'other')}
        self.assertEqual(resolve_preset(p,new)['sources'][0]['topic'],'stat/other/RESULT')
        self.assertIsNone(resolve_preset(p,{**new,'settings':{}}))

class RawLearningTests(unittest.IsolatedAsyncioTestCase):
    async def test_learns_mqtt_selected_channel_only_and_observes_hold(self):
        from unittest.mock import Mock, AsyncMock, patch
        from test_tasmota_wizard import FP, console
        from lightlayer_runtime_test import panel_api as api
        from lightlayer_runtime_test.input_testing import matches_test_scope
        config=wizard.parse_console(console());config.update(SwitchMode1=12,SetOption32=5)
        report=wizard.describe_snapshot(config,FP,[],'stat/test/RESULT')
        sources=wizard.dimmer_sources(report,'d')
        info={'id':'d','model':'MINIR4','fingerprint':FP,'sources':sources,'settings':{'tasmota_config':report['signature']},'channel_count':1,'tasmota_profile':report,'tasmota_inputs':report['inputs']}
        h=FakeHA(); c=Mock(user=SimpleNamespace(id='tasmota-user')); callbacks=[]
        self.addCleanup(api._stop_session,h,'tasmota-user')
        async def subscribe(hass,topic,cb):
            self.assertEqual(topic,'stat/test/RESULT');callbacks.append(cb);return Mock()
        with patch.object(api,'_device_info',AsyncMock(return_value=info)),patch.object(api.mqtt,'async_subscribe',subscribe,create=True):
            await api.ws_learn_start(h,c,{'id':1,'device_id':'d','capability_source':sources[0]})
            c.send_error.assert_not_called()
            session=h.data['lightlayer']['__panel_learning_sessions']['tasmota-user']
            self.assertTrue(matches_test_scope(session['test_scope'],sources[0]))
            self.assertFalse(matches_test_scope(session['test_scope'],{**sources[0],'device_id':'other'}))
            cb=callbacks[0]
            cb(message('TOGGLE',2));cb(message('POWER_CLEAR',2))
            self.assertEqual(session['samples'],[])
            cb(message('TOGGLE'));cb(message('POWER_CLEAR'))
            self.assertEqual(session['timed_samples'][-1]['action'],'toggle_l1')
            api.ws_learn_phase(h,c,{'id':2})
            cb(message('TOGGLE'));cb(message('POWER_INV'));cb(message('POWER_100'));cb(message('POWER_CLEAR'))
            self.assertEqual([r['action'] for r in session['timed_samples']],['toggle_l1','double_l1'])
            api.ws_learn_phase(h,c,{'id':3});self.assertEqual(session['phase'],'hold')
            cb(message('POWER_INCREMENT'))
            import asyncio
            await asyncio.sleep(.2)
            cb(message('POWER_RELEASE'))
            r=capability_report(sources[0],session['timed_samples'],{'single','double','hold'},[])
            self.assertTrue(r['smart_hold'])
            self.assertEqual(r['capabilities']['triple'],'unavailable')
        h.services.async_call.assert_not_called()

    async def test_hold_heartbeat_timeout_and_release(self):
        import asyncio
        from unittest.mock import AsyncMock
        h=FakeHA();h.states['light.a']=SimpleNamespace(state='on',attributes={'supported_color_modes':['brightness'],'brightness':128})
        hold={**SRC,'subtype':'hold_l1'};release={**SRC,'subtype':'release_l1'}
        rule={'id':'dim','name':'Dim','trigger':{'type':'input','source':source_identity(hold),'gesture':'long'},'when':{},'action':{'type':'smart_hold','release_source':source_identity(release),'duration_seconds':20,'minimum_pct':5,'off_at_minimum':False}}
        z=SmartZone(h,'demo',{**DEFAULTS,'key':'a','name':'A','lights':['light.a'],'sources':[SRC,hold,release],'rules':[rule]})
        z._desired_on=True;z._brightness_pct=50;z._accept_inputs_after=0;z._apply_outputs=AsyncMock()
        z._receive_source(hold,'hold_l1');self.assertIsNotNone(z._hold_dim)
        await asyncio.sleep(.45);self.assertLess(z._brightness_pct,50)
        z._receive_source(hold,'hold_l1') # keepalive
        await asyncio.sleep(1.7)
        self.assertIsNone(z._hold_dim)
        z._receive_source(release,'release_l1');self.assertIsNone(z._held_control)
        z._receive_source(hold,'hold_l1')
        z._receive_source(release,'release_l1')
        self.assertIsNone(z._hold_dim)

    async def test_saved_zone_decodes_raw_mqtt_and_never_toggles_on_double(self):
        import asyncio
        from unittest.mock import AsyncMock, Mock, patch
        from test_runtime import LightEntity
        from lightlayer_runtime_test.light import mqtt, async_setup_entry
        from lightlayer_runtime_test.panel_api import _normalized_zone
        h=FakeHA();eid='switch.test';h.states[eid]=SimpleNamespace(state='off',attributes={})
        double={**SRC,'subtype':'double_l1'}
        rule={'id':'double','name':'Double','trigger':{'type':'input','source':source_identity(double),'gesture':'double_native'},'when':{},'action':{'type':'off'}}
        raw={**DEFAULTS,'name':'Test','sources':[SRC,double],'rules':[rule],'lights':[],'relay_outputs':[eid],'startup_ignore_seconds':0,'fade_in':0,'fade_out':0}
        h.entry.options={'managed_lights':[_normalized_zone(raw,'test')]}
        add=Mock();await async_setup_entry(h,h.entry,add);z=add.call_args.args[0][0]
        self.assertEqual(z._settings['sources'][0],SRC)
        async def service(domain,cmd,data,**kw):
            h.states[eid].state='on' if cmd=='turn_on' else 'off'
        h.services.async_call.side_effect=service;h.bus.async_listen=Mock(return_value=Mock())
        z.async_get_last_state=AsyncMock(return_value=None);z.async_write_ha_state=Mock()
        callbacks=[]
        async def subscribe(hass,topic,cb):
            self.assertEqual(topic,SRC['topic']);callbacks.append(cb);return Mock()
        with patch.object(LightEntity,'async_added_to_hass',new=AsyncMock(),create=True),patch.object(mqtt,'async_subscribe',subscribe,create=True):
            await z.async_added_to_hass()
        self.assertEqual(len(callbacks),1)
        cb=callbacks[0];cb(message('TOGGLE'));self.assertFalse(z.is_on)
        cb(message('POWER_CLEAR'));self.assertTrue(z._desired_on);await z._active_task;self.assertTrue(z.is_on)
        await asyncio.sleep(.26);cb(message('TOGGLE'));self.assertTrue(z.is_on)
        cb(message('POWER_INV'));cb(message('POWER_100'));self.assertFalse(z._desired_on)
        cb(message('POWER_CLEAR'));await z._active_task
        self.assertEqual([x.args[1] for x in h.services.async_call.await_args_list],['turn_on','turn_off'])
        self.addCleanup(z._cancel_pending_presses)
