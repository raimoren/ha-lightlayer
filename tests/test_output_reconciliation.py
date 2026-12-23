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
