"""Per-rule wake-up diagnostics using the Home Assistant test boundary."""
import asyncio
from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock, patch

from test_behaviors import settings, state, wake
from test_runtime import FakeHA, SmartZone


class WakeUpStatusTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.hass = FakeHA()
        self.hass.states['light.a'] = state('off', supported_color_modes=['brightness'])
        self.track = self.enterContext(patch(
            'lightlayer_runtime_test.behavior_runtime.async_track_point_in_time',
            side_effect=lambda *args: Mock(),
        ))

    def zone(self, *rules):
        self.light = SmartZone(self.hass, 'demo', settings(list(rules) or [wake()]))
        self.light._needs_adopt = False
        self.engine = self.light._behaviors
        self.addCleanup(self.engine.close)
        self.rule = self.engine.rules[0]

    def schedule(self, minutes, rule=None):
        rule = rule or self.rule
        alarm = self.now + timedelta(minutes=minutes)
        self.hass.states[rule['entity_id']] = state(alarm.isoformat())
        self.engine.schedule(rule)
        return alarm

    def status(self, index=0):
        public = self.light.extra_state_attributes['behaviors'][index]
        self.assertEqual(public, self.light.diagnostic_snapshot()['behaviors'][index])
        return public

    def fire(self):
        _, callback, start = self.track.call_args.args
        callback(start)

    def test_alarm_problems_are_visible_and_logged_once_per_change(self):
        self.zone()
        self.engine.tick()
        self.assertEqual(self.status()['status'], 'unavailable')
        self.assertEqual(self.status()['reason'], 'source_unavailable')
        self.hass.states['sensor.alarm'] = state('PRIVATE_BAD_TIMESTAMP')
        self.engine.tick()
        self.engine.tick()
        self.assertEqual(self.status()['reason'], 'invalid_alarm')
        self.assertNotIn('PRIVATE_BAD_TIMESTAMP', json.dumps(self.light.extra_state_attributes))
        self.assertEqual(len(self.light._events), 2)
        for minutes, reason in [(10, 'start_missed'), (-10, 'alarm_elapsed')]:
            alarm = self.schedule(minutes)
            self.engine.tick()
            row = self.status()
            self.assertEqual((row['status'], row['last_outcome'], row['last_reason']),
                             ('missed', 'skipped', reason))
            self.assertEqual(row['alarm'], alarm.isoformat())
            self.assertEqual(self.light._events[-1]['reason'], reason)
        self.assertEqual(len(self.light._events), 4)
        self.track.assert_not_called()
        self.hass.services.async_call.assert_not_called()

    def test_scheduling_after_skip_keeps_last_result_per_rule(self):
        self.zone(wake(), wake(id='other', entity_id='sensor.other'))
        self.schedule(32)
        self.hass.states['light.a'].state = 'on'
        self.fire()
        skipped = self.status()
        self.assertEqual(skipped['status'], 'skipped')
        self.assertEqual(skipped['last_reason'], 'lights_already_on_or_unavailable')
        self.assertIsNotNone(skipped['last_at'])
        next_alarm = self.schedule(60)
        self.schedule(50, self.engine.rules[1])
        scheduled = self.status()
        self.assertEqual(scheduled['status'], 'scheduled')
        self.assertEqual(scheduled['alarm'], next_alarm.isoformat())
        self.assertEqual(scheduled['start'], (next_alarm - timedelta(minutes=30)).isoformat())
        self.assertIsNone(scheduled['reason'])
        self.assertEqual(scheduled['last_at'], skipped['last_at'])
        self.assertIsNone(self.status(1)['last_outcome'])
        self.assertEqual(self.light.extra_state_attributes['wake_up_next_alarm'], self.status(1)['alarm'])

    def test_stale_callback_cannot_steal_a_replacement_timer(self):
        self.zone()
        self.schedule(40)
        _, old_fire, old_start = self.track.call_args.args
        self.schedule(70)
        self.schedule(40)
        replacement = self.engine.timers['wake']
        old_fire(old_start)
        self.assertIs(self.engine.timers['wake'], replacement)
        self.assertIsNone(self.engine.active)
        self.light.set_management_enabled(False)
        self.fire()
        self.assertEqual(self.status()['status'], 'disabled')
        self.assertIsNone(self.status()['start'])
        self.assertIsNone(self.engine.active)
        self.hass.services.async_call.assert_not_called()

    async def test_cancel_pending_alarm_is_final_and_cannot_replay(self):
        self.zone(wake(cancel_event='event.cancel'))
        self.schedule(40)
        with patch('lightlayer_runtime_test.behavior_runtime.async_track_state_change_event') as listen:
            self.engine.start()
        cancel = listen.call_args.args[2]
        event = SimpleNamespace(data={'new_state': state('now', event_type='skip_next')})
        cancel(event)
        first = self.status()
        self.assertEqual((first['status'], first['last_reason']), ('cancelled', 'alarm_cancelled'))
        cancel(event)
        self.fire()
        self.assertEqual(first, self.status())
        self.hass.states.pop('sensor.alarm')
        self.engine.tick()
        self.schedule(40)
        self.assertEqual(self.track.call_count, 1)
        self.assertEqual(self.status()['status'], 'cancelled')
        self.hass.services.async_call.assert_not_called()

    async def test_alarm_change_during_fade_keeps_new_timer_and_reason(self):
        self.zone()
        self.schedule(40)
        self.fire()
        task = self.engine.task
        self.assertEqual(self.status()['status'], 'running')
        alarm = self.schedule(70)
        await asyncio.gather(task, return_exceptions=True)
        self.assertTrue(task.cancelled())
        row = self.status()
        self.assertEqual((row['status'], row['last_outcome'], row['last_reason']),
                         ('scheduled', 'cancelled', 'alarm_changed'))
        self.assertEqual(row['alarm'], alarm.isoformat())

    async def test_solar_rollover_keeps_active_and_next_alarm_separate(self):
        self.zone(wake(trigger='sunrise', entity_id=''))
        first = self.now + timedelta(hours=1)
        second = first + timedelta(days=1)
        self.hass.states['sun.sun'] = state('below_horizon', next_rising=first.isoformat())
        self.engine.tick()
        self.fire()
        self.hass.states['sun.sun'] = state('above_horizon', next_rising=second.isoformat())
        self.engine.tick()
        self.assertEqual(self.status()['alarm'], first.isoformat())
        self.assertEqual(self.status()['status'], 'running')
        self.assertEqual(self.light.extra_state_attributes['wake_up_next_alarm'], second.isoformat())
        self.engine.manual('physical')
        self.assertEqual(self.status()['alarm'], second.isoformat())
        self.assertEqual(self.status()['last_reason'], 'physical')

    async def test_completion_and_error_privacy_for_event_trigger(self):
        self.zone(wake(trigger='event', entity_id='event.alarm'))
        self.assertEqual(self.status()['status'], 'waiting')
        self.engine.wake(self.rule, self.now)
        await self.engine.task
        self.assertEqual(self.status()['last_outcome'], 'completed')
        self.assertIsNone(self.status()['last_reason'])
        self.hass.services.async_call.side_effect = RuntimeError('PRIVATE_ERROR')
        self.engine.wake(self.rule, self.now)
        await self.engine.task
        self.assertEqual(self.status()['last_outcome'], 'failed')
        self.assertEqual(self.status()['last_reason'], 'output_failed')
        self.assertIn('PRIVATE_ERROR', self.light._events[-1]['error'])
        self.assertNotIn('PRIVATE_ERROR', json.dumps(self.light.extra_state_attributes))

    async def test_no_false_completion_for_an_unavailable_output(self):
        self.zone(wake(only_if_off=False))
        self.schedule(40)
        self.fire()
        self.hass.states['light.a'].state = 'unavailable'
        await self.engine.task
        self.assertEqual(self.status()['status'], 'failed')
        self.assertEqual(self.status()['last_reason'], 'output_unavailable')
        self.hass.services.async_call.assert_not_called()
        self.assertFalse(self.light._desired_on)
