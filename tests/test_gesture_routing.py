"""Single/double coexistence regression tests using real routing and output tasks."""
import asyncio
import unittest
from unittest.mock import Mock
import test_timed_when as fixtures
from test_timed_when import mqtt, rule
from lightlayer_runtime_test.rules import normalize_rules


class GestureRoutingTests(unittest.IsolatedAsyncioTestCase):
    def zone(self, gesture='double', relay=False, sources=None):
        # Reuse the fixture, not its mocked output commands.
        fixture = fixtures.TimedWhenTests()
        h,z,eid,r = fixture.zone(sources or [mqtt()], gesture, relay=relay)
        self.addCleanup(z._cancel_pending_presses)
        return h,z,eid,r

    async def test_old_double_rule_does_not_consume_single(self):
        h,z,eid,r = self.zone()
        z._set_desired = Mock()
        z._receive_source(mqtt(),'toggle')
        await asyncio.sleep(.34)
        z._set_desired.assert_called_once_with(False,reason='physical')
        self.assertTrue(any(x['event']=='default_when_dispatched' for x in z._events))

    async def test_old_double_works_without_global_option(self):
        h,z,eid,r = self.zone()
        z._set_desired = Mock()
        z._receive_source(mqtt(),'toggle'); await asyncio.sleep(.08); z._receive_source(mqtt(),'toggle')
        await asyncio.sleep(.33)
        z._set_desired.assert_called_once_with(False,reason='physical',slow_off=True,transition=300.,hold_off=False)

    async def test_default_and_double_real_output_sequence(self):
        for gesture in ('double', 'double_auto', 'double_software'):
            with self.subTest(gesture=gesture):
                h,z,eid,r = self.zone(gesture,relay=True)
                z._settings.update(fade_in=0,fade_out=0,relay_on_settle_ms=0)
                r['action'].update(type='delayed_off',duration_seconds=.12)
                z._desired_on=False
                h.states[eid].state='off'
                # Simulate the relay acknowledging commands, as HA would.
                async def acknowledge(domain, service, data, **kwargs):
                    h.states[eid].state = 'on' if service=='turn_on' else 'off'
                h.services.async_call.side_effect = acknowledge
                z._receive_source(mqtt(),'toggle'); await asyncio.sleep(.34); await z._active_task
                self.assertTrue(z.is_on)
                self.assertEqual([x.args[1] for x in h.services.async_call.await_args_list],['turn_on'])
                z._receive_source(mqtt(),'toggle'); await asyncio.sleep(.08); z._receive_source(mqtt(),'toggle')
                self.assertTrue(z._sleep_active)
                self.assertTrue(z.is_on)
                self.assertEqual([x.args[1] for x in h.services.async_call.await_args_list],['turn_on'])
                await z._active_task
                self.assertFalse(z.is_on)
                self.assertEqual([x.args[1] for x in h.services.async_call.await_args_list],['turn_on','turn_off'])
                await asyncio.sleep(.06)
                z._receive_source(mqtt(),'toggle'); await asyncio.sleep(.34); await z._active_task
                self.assertTrue(z.is_on)
                self.assertEqual([x.args[1] for x in h.services.async_call.await_args_list],['turn_on','turn_off','turn_on'])

    async def test_explicit_toggle_rule_and_legacy_double_coexist(self):
        h,z,eid,r = self.zone(); z._set_desired=Mock()
        single=rule(mqtt(),'toggle','toggle');single['id']='single'
        z._rules.insert(0,normalize_rules([single],[mqtt()],[])[0])
        z._receive_source(mqtt(),'toggle');await asyncio.sleep(.34)
        self.assertEqual(z._set_desired.call_count,1)
        self.assertFalse(z._set_desired.call_args.kwargs.get('slow_off',False))
        z._set_desired.reset_mock()
        z._receive_source(mqtt(),'toggle');await asyncio.sleep(.08);z._receive_source(mqtt(),'toggle')
        z._set_desired.assert_called_once_with(False,reason='physical',slow_off=True,transition=300.,hold_off=False)

    async def test_native_legacy_sibling_and_no_duplicate(self):
        a,b=mqtt('single_l1'),mqtt('double_l1');h,z,eid,r=self.zone(sources=[a,b]);z._set_desired=Mock()
        z._receive_source(a,'single_l1');await asyncio.sleep(.08);z._receive_source(b,'double_l1');await asyncio.sleep(.34)
        z._set_desired.assert_called_once_with(False,reason='physical',slow_off=True,transition=300.,hold_off=False)

    async def test_legacy_failed_condition_does_not_evaluate_twice(self):
        h,z,eid,r=self.zone();z._fire_rule=Mock(return_value=False)
        z._receive_source(mqtt(),'toggle');await asyncio.sleep(.08);z._receive_source(mqtt(),'toggle')
        z._fire_rule.assert_called_once_with(r,reason='physical')

    async def test_default_disabled_is_respected(self):
        h,z,eid,r=self.zone();z._settings['default_when_enabled']=False;z._set_desired=Mock()
        z._receive_source(mqtt(),'toggle');await asyncio.sleep(.34)
        z._set_desired.assert_not_called()
        self.assertTrue(any(x['event']=='default_when_disabled' for x in z._events))

    async def test_native_only_single_kept_immediate(self):
        h,z,eid,r=self.zone('double_native');z._set_desired=Mock()
        z._receive_source(mqtt(),'toggle')
        z._set_desired.assert_called_once_with(False,reason='physical')
        self.assertFalse(z._pending_presses)
