"""Regression tests for terminal output feedback and first-command profiles."""
import asyncio
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock

from test_runtime import FakeHA, SmartZone, DEFAULTS


class OutputReconciliationTests(IsolatedAsyncioTestCase):
    def zone(self, **settings):
        h = FakeHA()
        h.states['light.a'] = SimpleNamespace(state='on', attributes={
            'supported_color_modes': ['color_temp'], 'supported_features': 32,
            'brightness': 100, 'color_temp_kelvin': 3000})
        z = SmartZone(h, 'test', {**DEFAULTS, 'lights': ['light.a'],
                      'fade_in': 0, 'fade_out': 0, **settings})
        z._is_added = True
        z.async_write_ha_state = Mock()
        z._desired_on = True
        self.addAsyncCleanup(self.cleanup, z)
        return h, z

    async def cleanup(self, z):
        z._is_added = False
        for task in (z._active_task, z._output_repair_task):
            if task and not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        if z._state_reconcile_cancel:
            z._state_reconcile_cancel()

    def settle(self, z):
        z._suppress_target_until = 0
        for intent in z._output_intents.values():
            intent['ready'] = 0

    async def check(self, z):
        self.settle(z)
        z._check_output_intents()
        if z._output_repair_task:
            await z._output_repair_task

    async def test_missing_off_retried_and_then_confirmed(self):
        h, z = self.zone()
        await z.async_turn_off()
        await z._active_task
        await asyncio.sleep(0)
        self.assertFalse(z._desired_on)
        await self.check(z)
        self.assertEqual([c.args[1] for c in h.services.async_call.await_args_list],
                         ['turn_off', 'turn_off'])
        h.states['light.a'].state = 'off'
        await self.check(z)
        await self.check(z)
        self.assertEqual(h.services.async_call.await_count, 2)
        self.assertTrue(z._output_intents['light.a']['confirmed'])

    async def test_retry_budget_and_unavailable(self):
        h, z = self.zone(verify_attempts=1)
        await z.async_turn_off()
        await z._active_task
        h.states['light.a'].state = 'unavailable'
        await self.check(z)
        self.assertEqual(h.services.async_call.await_count, 1)
        h.states['light.a'].state = 'on'
        await self.check(z)
        await self.check(z)
        await self.check(z)
        self.assertEqual(h.services.async_call.await_count, 2)
        self.assertIn('output mismatch', z._error)

    async def test_external_change_adopted_after_confirmation(self):
        h, z = self.zone()
        await z.async_turn_off()
        await z._active_task
        h.states['light.a'].state = 'off'
        await self.check(z)
        old = h.states['light.a']
        new = SimpleNamespace(state='on', attributes=old.attributes)
        h.states['light.a'] = new
        z._target_changed(SimpleNamespace(data={'entity_id': 'light.a',
                                               'old_state': old, 'new_state': new}))
        await self.check(z)
        self.assertTrue(z._desired_on)
        self.assertEqual(h.services.async_call.await_count, 1)

    async def test_new_command_invalidates_old_intent(self):
        h, z = self.zone()
        await z.async_turn_off()
        await z._active_task
        await z.async_turn_on()
        await z._active_task
        await self.check(z)
        self.assertEqual(z._output_intents['light.a']['state'], 'on')
        self.assertTrue(all(c.args[1] == 'turn_on' for c in h.services.async_call.await_args_list[1:]))

    async def test_two_step_starts_with_profile_color(self):
        h, z = self.zone(fade_strategy='two_step', fade_in=.05, fade_start_delay_ms=0)
        h.states['light.a'].state = 'off'
        z._desired_on = False
        z._set_desired(True, brightness_pct=65, kelvin=4200)
        await z._active_task
        calls = h.services.async_call.await_args_list
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0].args[2]['brightness_pct'], z._settings['min_brightness'])
        self.assertEqual(calls[0].args[2]['color_temp_kelvin'], 4200)
        self.assertEqual(calls[1].args[2]['brightness_pct'], 65)

    async def test_first_command_uses_profile_for_each_strategy(self):
        for strategy in ('instant', 'native', 'software'):
            with self.subTest(strategy=strategy):
                h, z = self.zone(fade_strategy=strategy, fade_in=.03)
                h.states['light.a'].state = 'off'
                z._desired_on = False
                z._set_desired(True, brightness_pct=65, kelvin=4200)
                await z._active_task
                first = h.services.async_call.await_args_list[0].args[2]
                self.assertEqual(first['color_temp_kelvin'], 4200)
                self.assertIn('brightness_pct', first)
                if strategy == 'software':
                    self.assertLess(first['brightness_pct'], 40)

    async def test_confirmation_counted_once_with_both_verifiers(self):
        from datetime import datetime, timezone
        h, z = self.zone(verify_outputs=True)
        async def acknowledge(*args, **kwargs):
            h.states['light.a'].state = 'off'
            h.states['light.a'].last_updated = datetime.now(timezone.utc)
        h.services.async_call.side_effect = acknowledge
        await z.async_turn_off()
        await z._active_task
        await self.check(z)
        row = z.diagnostic_snapshot()['output_feedback']['light.a']
        self.assertEqual((row['sequences'], row['samples'], row['retries']), (1, 1, 0))

    async def test_stale_unavailable_and_replaced(self):
        h, z = self.zone()
        await z.async_turn_off()
        await z._active_task
        h.states['light.a'].state = 'unavailable'
        await self.check(z)
        z._begin_feedback('light.a', True, {}, z._generation)
        z._cancel_pending_verification()
        row = z._feedback.snapshot()['light.a']
        self.assertEqual((row['unavailable'], row['cancelled'], row['median_ms']), (1, 1, None))

    def test_feedback_window_and_time_bounds(self):
        from datetime import datetime, timedelta, timezone
        from lightlayer_runtime_test.verification import OutputFeedback
        tracker = OutputFeedback()
        now = datetime.now(timezone.utc)
        state = SimpleNamespace(state='on')
        for ms in range(22):
            tracker.begin('a', ms, now, False)
            state.last_updated = now + timedelta(milliseconds=ms)
            tracker.finish('a', ms, 'confirmed', state, now + timedelta(seconds=1))
        self.assertEqual(tracker.snapshot()['a']['median_ms'], 11.5)
        for i, ms in enumerate((-5, 2000, 40)):
            tracker.begin('b', i, now, i == 2)
            tracker.finish('b', i-1, 'failed', state, now)
            state.last_updated = now + timedelta(milliseconds=ms)
            tracker.finish('b', i, 'confirmed', state, now + timedelta(seconds=1))
        row = tracker.snapshot()['b']
        self.assertEqual((row['untimed'], row['already_matched'], row['samples']), (2, 1, 0))

    def test_spacing_excludes_fades_and_recovers(self):
        from datetime import datetime, timedelta, timezone
        from lightlayer_runtime_test.verification import OutputFeedback
        tracker = OutputFeedback()
        now = datetime.now(timezone.utc)
        self.assertEqual(tracker.spacing_ms('a'), 0)
        for i in range(13):
            tracker.begin('a', i, now, False, 2 if i < 3 else 0)
            end = now + timedelta(milliseconds=1800 if i < 12 else 50)
            tracker.finish('a', i, 'confirmed', SimpleNamespace(last_updated=end), end)
            self.assertEqual(tracker.spacing_ms('a'), min(250, max(0, i-4)*50) if i < 12 else 200)
        self.assertEqual(tracker.spacing_ms('b'), 0)

    async def test_spacing_rechecks_next_bulb_after_wait(self):
        from unittest.mock import patch
        h, z = self.zone(adaptive_profile_spacing=True)
        h.states['light.b'] = SimpleNamespace(state='on', attributes=h.states['light.a'].attributes)
        z._feedback.spacing_ms = Mock(return_value=250)
        async def change(delay):
            self.assertEqual(delay, .25)
            h.states['light.b'].state = 'off'
        with patch('asyncio.sleep', side_effect=change):
            await z._apply_scheme_values(['light.a', 'light.b'], (75, 3000), z._generation)
        h.services.async_call.assert_awaited_once()
        self.assertEqual(h.services.async_call.await_args.args[2]['entity_id'], 'light.a')
