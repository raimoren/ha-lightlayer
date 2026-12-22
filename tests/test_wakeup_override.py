"""Scheduled wake-ups and manual occupancy holds are independent."""
import asyncio
from datetime import datetime, timedelta, timezone
import time
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from test_behaviors import settings, state, wake
from test_motion_behavior import event, motion
from test_runtime import FakeHA, SmartZone


class WakeUpOverrideTests(IsolatedAsyncioTestCase):
    async def turn_off(self, zone, origin):
        if origin == 'physical':
            zone._receive_source(zone._settings['sources'][0], 'toggle')
        else:
            await zone.async_turn_off()
        await zone._active_task
        self.assertFalse(zone.is_on)
        zone.hass.states['light.a'].state = 'off'

    async def manual_off(self, *rules, reason='physical'):
        hass = FakeHA()
        hass.states['light.a'] = state('on', supported_color_modes=['brightness'])
        source = {'kind': 'mqtt_device', 'device_id': 'button', 'subtype': 'toggle'}
        config = {**settings(list(rules)), 'sources': [source], 'debounce_ms': 0}
        zone = SmartZone(hass, 'demo', config)
        self.addCleanup(zone._behaviors.close)
        zone._apply_outputs = AsyncMock()
        zone._desired_on = True
        await self.turn_off(zone, reason)
        self.assertGreater(zone._manual_until, time.monotonic())
        return hass, zone, zone._behaviors

    async def test_alarm_timer_after_manual_off_and_manual_stop_during_wake(self):
        for origin in ('physical', 'virtual_light'):
            with self.subTest(origin=origin):
                hass, zone, engine = await self.manual_off(wake(), reason=origin)
                start = datetime.now(timezone.utc) + timedelta(minutes=2)
                alarm = start + timedelta(minutes=30)
                hass.states['sensor.alarm'] = state(alarm.isoformat())
                with patch('lightlayer_runtime_test.behavior_runtime.async_track_point_in_time') as track:
                    engine.schedule(engine.rules[0])
                _, fire, scheduled = track.call_args.args
                self.assertEqual(scheduled, start)
                fire(start)
                await asyncio.sleep(0)
                self.assertIs(engine.active, engine.rules[0])
                hass.services.async_call.assert_awaited_once()
                self.assertEqual(hass.services.async_call.await_args.args[:2], ('light', 'turn_on'))
                task = engine.task

                hass.states['light.a'].state = 'on'
                await self.turn_off(zone, origin)
                self.assertTrue(task.cancelled())
                self.assertIsNone(engine.active)
                hass.services.async_call.assert_awaited_once()

    async def test_solar_wake_does_not_clear_motion_hold(self):
        for trigger in ('sunrise', 'sunset'):
            with self.subTest(trigger=trigger):
                hass, zone, engine = await self.manual_off(
                    wake(trigger=trigger, entity_id=''), motion(manual_hold_minutes=10)
                )
                until = zone._manual_until
                engine.wake(engine.rules[0], datetime.now(timezone.utc) + timedelta(minutes=30))
                await asyncio.sleep(0)
                self.assertIs(engine.active, engine.rules[0])
                self.assertEqual(zone._manual_until, until)
                zone._motion_changed(event('off', 'on'))
                self.assertEqual(zone._events[-1]['event'], 'motion_ignored_manual_override')
                self.assertIs(engine.active, engine.rules[0])
                engine.close()

    async def test_alarm_still_respects_output_guards(self):
        for value, modes in [('on', ['brightness']), ('unavailable', ['brightness']), ('off', ['onoff'])]:
            with self.subTest(value=value, modes=modes):
                hass, _, engine = await self.manual_off(wake())
                hass.states['light.a'] = state(value, supported_color_modes=modes)
                engine.wake(engine.rules[0], datetime.now(timezone.utc) + timedelta(minutes=30))
                self.assertIsNone(engine.active)
                self.assertIsNone(engine.task)
                hass.services.async_call.assert_not_called()

    async def test_immediate_triggers_still_respect_manual_hold(self):
        for trigger, entity in [('state', 'binary_sensor.alarm'), ('event', 'event.alarm')]:
            with self.subTest(trigger=trigger):
                hass, zone, engine = await self.manual_off(wake(trigger=trigger, entity_id=entity))
                engine.wake(engine.rules[0], datetime.now(timezone.utc) + timedelta(minutes=30))
                self.assertIsNone(engine.active)
                self.assertEqual(zone._events[-1]['reason'], 'manual_override')
                hass.services.async_call.assert_not_called()
