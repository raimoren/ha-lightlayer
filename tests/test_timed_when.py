"""Local rule gestures and interruptible timed OFF actions (mock HA)."""
import asyncio
import unittest
import types
from unittest.mock import Mock, AsyncMock
from test_runtime import FakeHA, SmartZone, DEFAULTS, Context
from lightlayer_runtime_test.discovery import source_identity, learn_input
from lightlayer_runtime_test.rules import normalize_rules


def mqtt(action='toggle', device='sonoff'):
    return {'kind':'mqtt_device','device_id':device,'subtype':action}


def rule(source, gesture='double_auto', action='slow_off', duration=300):
    return {'id':'r','name':'Timed OFF','enabled':True,'trigger':{'type':'input','source':source_identity(source),'gesture':gesture},'when':{},'action':{'type':action,'duration_seconds':duration}}


class TimedWhenTests(unittest.IsolatedAsyncioTestCase):
    def zone(self, sources, gesture='double_auto', action='slow_off', relay=False):
        h=FakeHA(); eid='switch.a' if relay else 'light.a'
        h.states[eid]=types.SimpleNamespace(state='on',attributes={} if relay else {'brightness':200,'supported_color_modes':['brightness']})
        r=normalize_rules([rule(sources[0],gesture,action)],sources,[eid] if relay else [])[0]
        z=SmartZone(h,'demo',{**DEFAULTS,'key':'z','name':'Test','sources':sources,'rules':[r], 'lights':[] if relay else [eid],'relay_outputs':[eid] if relay else [],'detect_double_press':False,'double_press_window_ms':300})
        z._desired_on=True
        self.addCleanup(z._cancel_pending_presses)
        return h,z,eid,r

    async def test_auto_rule_without_global_opt_in(self):
        s=mqtt();h,z,eid,r=self.zone([s]);z._set_desired=Mock()
        z._receive_source(s,'toggle');await asyncio.sleep(.08);z._receive_source(s,'toggle')
        z._set_desired.assert_called_once_with(False,reason='physical',slow_off=True,transition=300.,hold_off=False)

        self.assertEqual(z._last_gesture_decisions[r['id']]['method'],'software')
        self.assertTrue(z._last_gesture_decisions[r['id']]['accepted'])

    async def test_software_single_falls_back_to_default(self):
        s=mqtt();h,z,eid,r=self.zone([s],'double_software');z._set_desired=Mock()
        z._receive_source(s,'toggle');z._set_desired.assert_not_called();await asyncio.sleep(.33)
        z._set_desired.assert_called_once_with(False,reason='physical')

    async def test_pair_across_same_endpoint(self):
        a,b=mqtt('on_l1'),mqtt('off_l1');h,z,eid,r=self.zone([a,b],'double_software');z._set_desired=Mock()
        z._receive_source(a,'on_l1');await asyncio.sleep(.08);z._receive_source(b,'off_l1')
        z._set_desired.assert_called_once_with(False,reason='physical',slow_off=True,transition=300.,hold_off=False)

    async def test_native_sibling_and_pending_single(self):
        a,b=mqtt('single_l1'),mqtt('double_l1');h,z,eid,r=self.zone([a,b]);z._set_desired=Mock()
        z._receive_source(a,'single_l1');await asyncio.sleep(.08);z._receive_source(b,'double_l1');await asyncio.sleep(.32)
        z._set_desired.assert_called_once_with(False,reason='physical',slow_off=True,transition=300.,hold_off=False)

        self.assertEqual(z._last_gesture_decisions[r['id']]['method'],'native')

    async def test_auto_does_not_run_twice_for_native_after_pair(self):
        a,b=mqtt('single_l1'),mqtt('double_l1');h,z,eid,r=self.zone([a,b]);z._set_desired=Mock()
        z._receive_source(a,'single_l1');await asyncio.sleep(.08);z._receive_source(a,'single_l1');z._receive_source(b,'double_l1')
        self.assertEqual(z._set_desired.call_count,1)

    async def test_native_only_does_not_synthesize(self):
        a,b=mqtt('single_l1'),mqtt('double_l1');h,z,eid,r=self.zone([a,b],'double_native');z._set_desired=Mock()
        z._receive_source(a,'single_l1');self.assertFalse(z._pending_presses)
        z._receive_source(b,'double_l1');self.assertEqual(z._set_desired.call_count,2)
        z._set_desired.assert_called_with(False,reason='physical',slow_off=True,transition=300.,hold_off=False)

    async def test_other_channel_cannot_trigger_explicit_double(self):
        a,b=mqtt('single_l1'),mqtt('double_l2');h,z,eid,r=self.zone([a,b]);z._set_desired=Mock()
        z._receive_source(b,'double_l2');z._set_desired.assert_not_called()

    async def test_delayed_off_has_no_dimming_and_finishes(self):
        h,z,eid,r=self.zone([mqtt()],action='delayed_off');r['action']['duration_seconds']=.05
        z._fire_rule(r,reason='physical');await asyncio.sleep(.015)
        self.assertTrue(z.is_on);self.assertEqual(z._sleep_snapshot()['sleep_fade_mode'],'delayed_off');h.services.async_call.assert_not_called()
        await z._active_task
        self.assertFalse(z.is_on);self.assertEqual([x.args[1] for x in h.services.async_call.await_args_list],['turn_off'])

    async def test_delayed_off_cancelled_by_external_off_on(self):
        h,z,eid,r=self.zone([mqtt()],action='delayed_off');r['action']['duration_seconds']=.06
        z._fire_rule(r,reason='physical');task=z._active_task;await asyncio.sleep(.01)
        z._sleep_service_called(types.SimpleNamespace(data={'domain':'light','service':'turn_off','service_data':{'entity_id':eid}},context=Context()))
        z._sleep_service_called(types.SimpleNamespace(data={'domain':'light','service':'turn_on','service_data':{'entity_id':eid}},context=Context()))
        await asyncio.sleep(.09);self.assertTrue(task.cancelled());self.assertTrue(z.is_on);h.services.async_call.assert_not_called()

    async def test_relay_delayed_off(self):
        h,z,eid,r=self.zone([mqtt()],action='delayed_off',relay=True);r['action']['duration_seconds']=.04
        z._fire_rule(r,reason='physical');await asyncio.sleep(.01);h.services.async_call.assert_not_called();await z._active_task
        self.assertEqual([x.args[1] for x in h.services.async_call.await_args_list],['turn_off'])

    def test_validate_modes_and_duration_and_native_learning(self):
        a,b=mqtt('single_l1'),mqtt('double_l1')
        for action in ('delayed_off','slow_off'):
            r=rule(a,action=action);self.assertEqual(normalize_rules([r],[a,b],[])[0]['action']['duration_seconds'],300)
            r['action']['duration_seconds']=3601
            with self.assertRaises(ValueError):normalize_rules([r],[a,b],[])
        self.assertEqual(learn_input([b,b],[a],[a,b]),([b],'verified'))
        self.assertEqual(learn_input([a,a],[],[a,b]),([a,b],'verified'))
