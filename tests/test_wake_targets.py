"""Profile target, ownership and post-wake handoff with simulated HA feedback."""
import asyncio
from zoneinfo import ZoneInfo
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock, patch

from test_behaviors import settings, state, wake
from test_runtime import Context, FakeHA, SmartZone
from lightlayer_runtime_test import behavior_runtime as runtime
from lightlayer_runtime_test.panel_api import ws_wake_target


class WakeTargets(IsolatedAsyncioTestCase):
    def setUp(self):
        zone = ZoneInfo('Europe/Prague')
        self.enterContext(patch.object(runtime.dt_util, 'get_default_time_zone', return_value=zone))
        self.enterContext(patch.object(runtime.dt_util, 'as_local', side_effect=lambda d: d.astimezone(zone)))
        self.h = FakeHA()
        self.h.config = SimpleNamespace(time_zone='Europe/Prague')
        self.h.states['light.a'] = state('off', supported_color_modes=['color_temp'],
            supported_features=0, min_color_temp_kelvin=2200, max_color_temp_kelvin=3800)
        self.alarm = datetime(2020, 1, 2, 6, tzinfo=timezone.utc)
        self.h.states['sensor.alarm'] = state(self.alarm.isoformat())
        self.h.services.async_call.side_effect = self.echo

    def echo(self, domain, operation, data, **kw):
        bulb = self.h.states['light.a']
        bulb.state = 'on' if operation == 'turn_on' else 'off'
        if 'brightness_pct' in data:
            bulb.attributes['brightness'] = round(data['brightness_pct'] * 2.55)

    def zone(self, **kw):
        config = settings([wake(**kw)])
        config.update(fade_in=0, fade_out=0, profile_apply_mode='continuous',
                      per_light={'light.a': {'brightness_scale': 80}})
        z = SmartZone(self.h, 'demo', config)
        z._needs_adopt = False
        z._is_added = True
        z.async_write_ha_state = Mock()
        self.addCleanup(z._stop_runtime)
        return z

    async def begin(self, z):
        engine = z._behaviors
        engine.wake(engine.rules[0], self.alarm)
        task = engine.task
        await asyncio.sleep(0)
        return task

    def test_roundtrip_and_legacy(self):
        old = settings([wake()])['behaviors'][0]
        self.assertEqual((old['wake_target'], old['hold_mode']), ('fixed', 'resume'))
        for action in ('off', 'profile'):
            rules = settings([wake(hold_mode='timed', hold_minutes=43, after_hold=action)])['behaviors']
            self.assertEqual(settings(rules)['behaviors'], rules)
        for opts in ({'hold_minutes': -1}, {'after_hold': 'on'}, {'wake_target': 'other'}):
            with self.assertRaises(ValueError):
                settings([wake(**opts)])

    async def test_alarm_boundary_clamp_and_no_hold(self):
        z = self.zone(wake_target='profile', hold_mode='timed', after_hold='off')
        await (await self.begin(z))
        self.assertEqual(self.h.services.async_call.await_args.args[2],
                         {'entity_id': 'light.a', 'brightness_pct': 68, 'color_temp_kelvin': 3800})
        self.assertFalse(z._behaviors.holding)
        self.assertIsNone(z._behaviors.active)

    async def test_draft_linear_and_no_color(self):
        conn = Mock()
        schedule = dict(schedule_interpolation='linear', set_color_temperature=False,
            schedule_periods=[dict(name='Early', time='06:00', brightness=20, kelvin=2200),
                              dict(name='Late', time='08:00', brightness=80, kelvin=3400)])
        await ws_wake_target(self.h, conn, dict(id=1, entry_id='demo', schedule=schedule,
                                              rule=wake(wake_target='profile')))
        conn.send_error.assert_not_called()
        self.assertEqual(conn.send_result.call_args.args[1],
                         dict(end_brightness=50, end_kelvin=2800, change_color_temp=False))
        self.h.services.async_call.assert_not_called()

    async def test_hold_survives_refresh_and_alarm_rollover_then_scene_wins(self):
        z = self.zone(hold_mode='until_action')
        task = await self.begin(z)
        self.assertTrue(z._behaviors.holding)
        self.assertFalse(z._refresh_scheme(force=True))
        self.h.states['sensor.alarm'] = state('unavailable')
        z._behaviors.schedule(z._behaviors.rules[0])
        self.assertTrue(z._behaviors.holding)
        z._sleep_service_called(SimpleNamespace(context=Context(), data={
            'domain':'scene', 'service':'apply', 'service_data':{'entities':{'light.a':'off'}}}))
        await asyncio.gather(task, return_exceptions=True)
        self.assertTrue(task.cancelled())
        self.assertFalse(z._behaviors.holding)
        self.h.services.async_call.assert_awaited_once()

    async def test_timed_off(self):
        z = self.zone(hold_mode='timed', after_hold='off')
        clock = SimpleNamespace(current_task=asyncio.current_task, CancelledError=asyncio.CancelledError)
        clock.sleep = Mock(side_effect=lambda delay: asyncio.sleep(0))
        with patch.object(runtime, 'asyncio', clock):
            await (await self.begin(z))
            await z._active_task
        clock.sleep.assert_called_once_with(1200)
        self.assertEqual([c.args[1] for c in self.h.services.async_call.await_args_list],
                         ['turn_on','turn_off'])

    async def test_timed_return_uses_current_profile_and_continues(self):
        z = self.zone(hold_mode='timed', after_hold='profile')
        clock = SimpleNamespace(current_task=asyncio.current_task, CancelledError=asyncio.CancelledError)
        async def advance(delay):
            if delay == 1200:
                z._settings.update(day_brightness=40, evening_brightness=40, night_brightness=40)
            await asyncio.sleep(0)
        clock.sleep = advance
        with patch.object(runtime, 'asyncio', clock):
            await (await self.begin(z))
        calls = self.h.services.async_call.await_args_list
        self.assertTrue(all(c.args[1]=='turn_on' for c in calls))
        levels = [c.args[2]['brightness_pct'] for c in calls]
        self.assertEqual(levels, sorted(set(levels), reverse=True))
        self.assertEqual((levels[0],levels[-1]), (80,32))
        self.assertFalse(z._behaviors.holding)
        z._settings.update(day_brightness=70, evening_brightness=70, night_brightness=70)
        z._schedule_cache = None
        self.assertTrue(z._refresh_scheme())
        await z._active_task
        self.assertEqual(calls[-1].args[2]['brightness_pct'], 56)

    async def test_newer_command_wins_before_or_during_return(self):
        for action, during in [('off', False), ('profile', False), ('profile', True)]:
            for turn_off in (False, True):
                with self.subTest(action=action, during=during, turn_off=turn_off):
                    self.h.states['light.a'].state = 'off'
                    z = self.zone(hold_mode='timed', after_hold=action)
                    clock = SimpleNamespace(current_task=asyncio.current_task, CancelledError=asyncio.CancelledError)
                    gate = asyncio.Event()
                    reached = asyncio.Event()
                    async def advance(delay):
                        if not during or (delay == .25 and reached.is_set()):
                            await gate.wait()
                        if delay == .25:
                            reached.set()
                    clock.sleep = advance
                    with patch.object(runtime, 'asyncio', clock):
                        task = await self.begin(z)
                        self.assertTrue(z._behaviors.holding)
                        if during:
                            self.assertTrue(reached.is_set())
                        if turn_off:
                            await z.async_turn_off()
                        else:
                            await z.async_turn_on(brightness=128)
                        gate.set()
                        await asyncio.gather(task, return_exceptions=True)
                        await z._active_task
                    self.assertTrue(task.cancelled())
                    last = self.h.services.async_call.await_args
                    if turn_off:
                        self.assertEqual(last.args[1], 'turn_off')
                    else:
                        self.assertEqual(last.args[2]['brightness_pct'], 40)

    async def test_unattributed_echo_and_external_brightness_change(self):
        z = self.zone(hold_mode='timed', after_hold='off')
        task = await self.begin(z)
        bulb = self.h.states['light.a']
        for level in (204, 100):
            old = state('on', brightness=190)
            bulb.attributes['brightness'] = level
            z._target_changed(SimpleNamespace(data={'entity_id': 'light.a',
                'old_state': old, 'new_state': bulb}))
            self.assertEqual(z._behaviors.holding, level == 204)
        await asyncio.gather(task, return_exceptions=True)
        self.assertTrue(task.cancelled())
        self.h.services.async_call.assert_awaited_once()

    async def test_alarm_rollover_before_final_step_preserves_hold(self):
        z = self.zone(hold_mode='until_action')
        engine = z._behaviors
        rule = engine.rules[0]
        engine.wake(rule, self.alarm)
        task = engine.task
        self.h.states['sensor.alarm'] = state('unavailable')
        engine.schedule(rule)
        await asyncio.sleep(0)
        self.assertTrue(engine.holding)
        self.assertEqual(engine.statuses()[0]['status'], 'holding')
        engine.interrupt('unload')
        await asyncio.gather(task, return_exceptions=True)

    async def test_alarm_uses_loaded_zone_across_seasons(self):
        for value, hour in [('2026-01-03 07:00', 6), ('2026-07-03 07:00', 5),
                            ('2026-07-03T07:00Z', 7), ('2026-07-03T07:00+03:00', 4)]:
            self.h.states['sensor.alarm'] = state(value)
            alarm, error = runtime.read_alarm(self.h, {'trigger':'sensor','entity_id':'sensor.alarm'})
            self.assertIsNone(error)
            self.assertEqual(alarm.hour, hour)
