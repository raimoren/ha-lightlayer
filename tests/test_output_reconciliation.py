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

    async def test_supply_cut_ends_pending_without_fabricating_bulb_feedback(self):
        h,z = self.zone(relay_outputs=['switch.power'], verify_outputs=False)
        h.states['switch.power'] = SimpleNamespace(state='on',attributes={})
        await z.async_turn_off()
        await z._active_task
        self.assertEqual(z._verification['light.a']['status'], 'pending')
        h.states['switch.power'].state = 'off'
        h.states['light.a'].state = 'unavailable'
        count = h.services.async_call.await_count
        z.async_write_ha_state.reset_mock()
        await self.check(z)
        self.assertEqual(z._verification['light.a']['status'], 'cancelled')
        self.assertNotIn('light.a', z._output_intents)
        z.async_write_ha_state.assert_called()
        h.states['switch.power'].state = 'on'
        h.states['light.a'].state = 'on'
        await self.check(z)
        self.assertEqual(h.services.async_call.await_count, count)

    async def test_cut_supply_only_ends_its_own_branch(self):
        h,z = self.zone()
        z._branches=[dict(relay='switch.power',lights=['light.a']),dict(relay='',lights=['light.b'])]
        h.states['switch.power']=SimpleNamespace(state='off', attributes={})
        h.states['light.b']=SimpleNamespace(state='off', attributes={})
        for eid in ('light.a','light.b'):
            z._remember_output_intent(eid,False,{},z._generation,0)
        await self.check(z)
        self.assertEqual(z._verification['light.a']['status'],'cancelled')
        self.assertEqual(z._verification['light.b']['status'],'confirmed')
        h.services.async_call.assert_not_called()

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
        self.assertEqual(z._verification['light.a']['status'], 'unavailable')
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

    def confirmed(self, **settings):
        h, z = self.zone(**settings)
        z._needs_adopt = False
        z._remember_output_intent('light.a', True, {'brightness_pct': 39, 'color_temp_kelvin': 3000}, z._generation, 0)
        self.settle(z)
        z._check_output_intents()
        return h, z

    def report(self, h, z, value, brightness=100, kelvin=3000, context=None):
        old = h.states['light.a']
        new = SimpleNamespace(state=value, attributes={**old.attributes, 'brightness':brightness,
                              'color_temp_kelvin':kelvin}, context=context)
        h.states['light.a'] = new
        z._target_changed(SimpleNamespace(data={'entity_id':'light.a','old_state':old,'new_state':new}))

    async def test_external_power_restores_accepted_brightness_and_limits_conflicts(self):
        h, z = self.confirmed(external_off='enforce')
        self.report(h,z,'on',153)
        await self.check(z)
        for _ in range(3):
            self.report(h,z,'off',0)
            self.assertTrue(z.is_on)
            await self.check(z)
            self.report(h,z,'on',153)
            await self.check(z)
        self.assertEqual(h.services.async_call.await_count, 2)
        self.assertEqual(h.services.async_call.await_args.args[2]['brightness_pct'],60)
        self.assertEqual(z._external.warning(), 'repeated')
        self.assertEqual(z._external.snapshot()[0]['count'],3)

    async def test_mixed_external_attributes(self):
        h, z = self.confirmed(external_temperature='enforce')
        self.report(h,z,'on',180,4100)
        await self.check(z)
        self.assertEqual(h.services.async_call.await_args.args[2],{'entity_id':'light.a','color_temp_kelvin':3000})
        self.assertEqual(z._held_scheme_attributes(),{'brightness'})
        self.report(h,z,'on',180,3000)
        await self.check(z)
        self.assertIsNone(z._external.warning())

    async def test_independent_and_unavailable_supply(self):
        h,z = self.confirmed(external_off='ignore')
        self.report(h,z,'off')
        await self.check(z)
        self.assertEqual(z._external.warning(),'mismatch')
        self.assertTrue(z.is_on)
        self.report(h,z,'on')
        await self.check(z)
        self.assertIsNone(z._external.warning())
        z._settings['external_off']='enforce'
        z._relay_outputs=['switch.missing']
        self.report(h,z,'off')
        await self.check(z)
        h.services.async_call.assert_not_called()

    async def test_external_debounce_own_context_and_retry_limit(self):
        h,z = self.confirmed(external_off='enforce',verify_attempts=1)
        z._own_output_contexts.append('ours')
        self.report(h,z,'off',context=SimpleNamespace(parent_id='ours'))
        await self.check(z)
        self.report(h,z,'on')
        self.report(h,z,'off')
        self.report(h,z,'on')
        await self.check(z)
        h.services.async_call.assert_not_called()
        self.report(h,z,'off')
        await self.check(z)
        await self.check(z)
        await self.check(z)
        h.services.async_call.assert_awaited_once()
        self.assertEqual(z._external.snapshot()[0]['outcome'],'unresolved')

    def test_external_setting_validation(self):
        from lightlayer_runtime_test.panel_api import _normalized_zone
        d = {'name':'Desk','lights':['light.a'],'external_off':'enforce','external_on':'ignore'}
        z = _normalized_zone(d,'test')
        self.assertEqual(z['external_off'],'enforce')
        self.assertEqual(z['external_on'],'ignore')
        self.assertEqual(z['external_temperature'],'inherit')
        for invalid in ({'external_off':'typo'},{'external_limit':True},{'external_window':0}):
            with self.assertRaises(ValueError):
                _normalized_zone({**d,**invalid},'test')

    async def test_external_controls_and_stale_generation(self):
        h,z = self.confirmed(external_off='enforce')
        self.report(h,z,'off')
        with self.assertRaises(ValueError):
            z._external.control('light.a','adopt',z._generation-1)
        z._external.control('light.a','pause',z._generation)
        await self.check(z)
        h.services.async_call.assert_not_called()
        z._external.control('light.a','resume',z._generation)
        await self.check(z)
        h.services.async_call.assert_awaited_once()
        z._external.control('light.a','adopt',z._generation)
        await self.check(z)
        self.assertFalse(z.is_on)
        self.assertIsNone(z._external.warning())

    async def test_external_ha_context_and_notification_cooldown(self):
        from unittest.mock import patch
        import sys
        h,z = self.confirmed(external_off='ignore',external_notify=True)
        notification = Mock()
        h.config=SimpleNamespace(language='cs')
        context=SimpleNamespace(id='ha-42')
        with patch.object(sys.modules['homeassistant.components'],'persistent_notification',notification,create=True):
            for _ in range(2):
                z._sleep_service_called(SimpleNamespace(context=context, data={'domain':'light',
                    'service':'turn_off','service_data':{'entity_id':'light.a'}}))
                self.report(h,z,'off',context=context)
                await self.check(z)
                self.assertEqual(z._external.snapshot()[0]['source'],'turn_off')
                self.report(h,z,'on')
                await self.check(z)
        notification.async_create.assert_called_once()

    async def test_disconnect_retires_pending_correction(self):
        h,z = self.confirmed(external_off='enforce')
        self.report(h,z,'off')
        self.report(h,z,'unavailable')
        self.report(h,z,'off')
        await self.check(z)
        h.services.async_call.assert_not_called()
        self.assertNotIn('light.a',z._output_intents)
