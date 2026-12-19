"""HA timer boundary and pending-press failure regressions."""
import asyncio
import unittest
from unittest.mock import Mock, patch
import test_timed_when as fixtures
from test_timed_when import mqtt

class GestureTimerTests(unittest.IsolatedAsyncioTestCase):
    def zone(self):
        h,z,eid,r = fixtures.TimedWhenTests().zone([mqtt()])
        self.addCleanup(z._cancel_pending_presses)
        return h,z,eid,r

    async def test_timer_registration_failure_restores_single(self):
        h,z,eid,r = self.zone()
        z._set_desired = Mock()
        with patch('lightlayer_runtime_test.light.async_call_later', side_effect=RuntimeError('timer unavailable')):
            with self.assertLogs('lightlayer_runtime_test.light', level='ERROR'):
                z._receive_source(mqtt(),'toggle')
        z._set_desired.assert_called_once_with(False,reason='physical')
        self.assertFalse(z._pending_presses)
        self.assertTrue(any(x['event']=='gesture_timer_failed' for x in z._events))

    async def test_late_cancelled_timer_does_not_consume_new_press(self):
        h,z,eid,r = self.zone()
        z._set_desired = Mock()
        callbacks=[]
        def schedule(hass, delay, callback):
            callbacks.append(callback)
            return Mock()
        with patch('lightlayer_runtime_test.light.async_call_later', side_effect=schedule):
            z._receive_source(mqtt(),'toggle')
            z._cancel_pending_presses('test')
            await asyncio.sleep(.06)
            z._receive_source(mqtt(),'toggle')
            callbacks[0](None)
            z._set_desired.assert_not_called()
            self.assertEqual(len(z._pending_presses),1)
            callbacks[1](None)
        z._set_desired.assert_called_once_with(False,reason='physical')
        self.assertTrue(any(x['event']=='pending_press_cancelled' and x['reason']=='test' for x in z._events))

    async def test_schedule_refresh_preserves_physical_press(self):
        h,z,eid,r = self.zone()
        z._apply_outputs = Mock(side_effect=lambda *a: asyncio.sleep(0))
        z._receive_source(mqtt(),'toggle')
        z._set_desired(True,reason='schedule')
        self.assertEqual(len(z._pending_presses),1)
        await asyncio.sleep(.34)
        await z._active_task
        self.assertFalse(z.is_on)

    async def test_manual_command_cancellation_is_logged(self):
        h,z,eid,r = self.zone()
        z._apply_outputs = Mock(side_effect=lambda *a: asyncio.sleep(0))
        z._receive_source(mqtt(),'toggle')
        z._set_desired(True,reason='virtual_light')
        await z._active_task
        await asyncio.sleep(.34)
        self.assertTrue(z.is_on)
        self.assertFalse(z._pending_presses)
        self.assertTrue(any(x['event']=='pending_press_cancelled' and x['reason']=='output:virtual_light' for x in z._events))

    async def test_live_status_pending_and_output_task(self):
        h,z,eid,r = self.zone()
        z._apply_outputs = Mock(side_effect=lambda *a: asyncio.sleep(.05))
        z._receive_source(mqtt(),'toggle')
        self.assertEqual(z.extra_state_attributes['pending_press_count'],1)
        z._set_desired(True,reason='virtual_light')
        self.assertEqual(z.extra_state_attributes['pending_press_count'],0)
        self.assertTrue(z.extra_state_attributes['output_sequence_running'])
        await z._active_task
        self.assertFalse(z.extra_state_attributes['output_sequence_running'])
