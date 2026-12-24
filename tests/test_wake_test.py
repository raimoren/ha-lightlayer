"""Admin live wake-up tests against the simulated Home Assistant boundary."""
import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock, patch

from test_behaviors import settings, state, wake, while_rule
from test_runtime import Context, DOMAIN, FakeHA, SmartZone
from lightlayer_runtime_test.panel_api import ws_wake_test
from lightlayer_runtime_test import wake_test


class LiveWakeTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.hass = FakeHA()
        self.attrs = dict(supported_color_modes=['color_temp'], supported_features=32,
                          min_color_temp_kelvin=2200, max_color_temp_kelvin=4600)
        self.hass.states['light.a'] = state('off', **self.attrs)
        config = settings([wake(start_brightness=10, end_brightness=80, end_kelvin=5000), while_rule()])
        config['per_light'] = {'light.a': {'brightness_scale': 80}}
        self.zone = SmartZone(self.hass, 'demo', config)
        self.zone._needs_adopt = False
        self.zone._is_added = True
        self.zone.async_write_ha_state = Mock()
        self.hass.data[DOMAIN]['demo'] = [self.zone]
        self.engine = self.zone._behaviors
        self.test = self.zone._wake_test
        self.conn = Mock()
        self.conn.user.id = 'admin'
        self.hass.services.async_call.side_effect = self.service
        self.addAsyncCleanup(self.cleanup_zone)

    async def cleanup_zone(self):
        self.zone._stop_runtime()
        await asyncio.sleep(0)

    async def service(self, domain, operation, data, *, context, blocking):
        """Echo state as an HA light with attributable command context."""
        eid = data['entity_id']
        self.zone._sleep_service_called(SimpleNamespace(context=context, data={
            'domain': domain, 'service': operation, 'service_data': data}))
        old = self.hass.states[eid]
        attrs = {**old.attributes}
        if 'brightness_pct' in data:
            attrs['brightness'] = round(255 * data['brightness_pct'] / 100)
        new = state('on' if operation == 'turn_on' else 'off', **attrs)
        new.context = context
        self.hass.states[eid] = new
        self.zone._target_changed(SimpleNamespace(data={
            'entity_id': eid, 'old_state': old, 'new_state': new}))

    async def request(self, action, *, error=False, **kwargs):
        self.conn.reset_mock()
        await ws_wake_test(self.hass, self.conn, dict(
            id=3, entry_id='demo', light_key='z', behavior_id='wake', action=action) | kwargs)
        if error:
            self.conn.send_error.assert_called_once()
            self.conn.send_result.assert_not_called()
            return
        self.conn.send_error.assert_not_called()
        return self.conn.send_result.call_args.args[1]

    async def start(self):
        preview = await self.request('preview')
        self.assertTrue(preview['ready'], preview)
        response = await self.request('start', plan_id=preview['plan_id'], confirm=True)
        self.assertEqual(response['state'], 'running')
        await asyncio.sleep(0)
        return response['test_id']

    async def test_preview_scales_clamps_and_requires_current_confirmed_plan(self):
        plan = await self.request('preview')
        self.assertEqual(plan['duration'], 10)
        self.assertEqual(plan['targets'], [{
            'entity_id': 'light.a', 'reason': None, 'start_brightness': 8, 'end_brightness': 64,
            'start_kelvin': 2200, 'end_kelvin': 4600}])
        await self.request('start', plan_id=plan['plan_id'], error=True)
        await self.request('start', plan_id='stale', confirm=True, error=True)
        self.conn.user.id = 'different'
        await self.request('start', plan_id=plan['plan_id'], confirm=True, error=True)
        self.conn.user.id = 'admin'
        with patch.object(wake_test, 'PLAN_LIFETIME', -1):
            await self.request('start', plan_id=plan['plan_id'], confirm=True, error=True)
        self.hass.states['light.a'].attributes['max_color_temp_kelvin'] = 4500
        await self.request('start', plan_id=plan['plan_id'], confirm=True, error=True)
        self.assertEqual((await self.request('preview', behavior_id='while'))['reason'], 'not_saved')
        await self.request('preview', light_key='missing', error=True)
        self.hass.services.async_call.assert_not_called()

    async def test_no_partial_start_on_ineligible_targets_or_supply(self):
        self.zone._lights.append('light.b')
        for bulb, reason in [(state('unavailable'), 'unavailable'), (state('on'), 'already_on'),
                             (state('off', supported_color_modes=['onoff']), 'not_dimmable')]:
            self.hass.states['light.b'] = bulb
            preview = await self.request('preview')
            self.assertFalse(preview['ready'])
            self.assertEqual(preview['targets'][1]['reason'], reason)
        self.hass.states['light.b'] = state('off', supported_color_modes=['brightness'])
        self.zone._relay_outputs = ['switch.supply']
        self.hass.states['switch.supply'] = state('off')
        self.assertEqual((await self.request('preview'))['reason'], 'power_off')
        self.hass.states['switch.supply'] = state('on')
        self.zone._sleep_deadline = 1
        self.zone._slow_off_generation = self.zone._generation
        self.assertEqual((await self.request('preview'))['reason'], 'busy')
        self.hass.services.async_call.assert_not_called()

    async def test_another_zones_trigger_blocks_live_test(self):
        second = SmartZone(self.hass, 'demo', dict(settings([]), lights=['light.b'], key='other'))
        self.hass.data[DOMAIN]['demo'].append(second)
        second._rules = [{'trigger': {'type': 'entity', 'entity_id': 'light.a'},
                          'action': {'type': 'automation', 'automation_entity': 'automation.demo'}}]
        self.assertEqual((await self.request('preview'))['reason'], 'unsupported')
        self.hass.services.async_call.assert_not_called()

    def schedule_alarm(self, lead=180):
        alarm = datetime.now(timezone.utc) + timedelta(minutes=self.engine.rules[0]['duration_minutes'],
                                                       seconds=lead)
        self.hass.states['sensor.alarm'] = state(alarm.isoformat())
        with patch('lightlayer_runtime_test.behavior_runtime.async_track_point_in_time', return_value=Mock()):
            self.engine.schedule(self.engine.rules[0])
        return alarm

    async def test_server_finishes_without_browser_and_leaves_real_alarm_untouched(self):
        self.schedule_alarm()
        self.zone._events.clear()
        previous = self.engine.statuses()
        timer = self.engine.timers['wake']
        with patch.object(wake_test, 'DURATION', .05):
            test_id = await self.start()
            await self.test._task
        self.assertEqual(await self.request('status', test_id=test_id),
                         {'test_id': test_id, 'state': 'completed', 'restored': True})
        calls = self.hass.services.async_call.await_args_list
        self.assertTrue(all(call.args[0] == 'light' for call in calls))
        self.assertEqual(calls[0].args[2]['brightness_pct'], 8)
        self.assertEqual(calls[-2].args[2]['brightness_pct'], 64)
        self.assertEqual(calls[-1].args[1], 'turn_off')
        self.assertIs(timer, self.engine.timers['wake'])
        self.assertEqual(self.engine.statuses(), previous)
        self.assertFalse(self.engine.attempted)
        self.assertFalse(any(item['event'].startswith('behavior_') for item in self.zone._events))

    async def test_explicit_stop_is_scoped_and_restores_off(self):
        test_id = await self.start()
        self.assertEqual((await self.request('preview'))['reason'], 'busy')
        await self.request('stop', test_id='old', error=True)
        self.assertEqual((await self.request('stop', test_id=test_id))['state'], 'stopping')
        await self.test._task
        self.assertEqual((await self.request('status', test_id=test_id))['state'], 'cancelled')
        self.assertEqual(self.hass.states['light.a'].state, 'off')
        self.assertEqual(self.hass.services.async_call.await_count, 2)

    async def test_changed_alarm_stops_test_and_near_alarm_blocks_another(self):
        test_id = await self.start()
        alarm = self.schedule_alarm(5)
        await self.test._task
        self.assertTrue((await self.request('status', test_id=test_id))['restored'])
        self.assertEqual(self.engine.keys['wake'], alarm.isoformat())
        self.assertIn('wake', self.engine.timers)
        self.assertEqual((await self.request('preview'))['reason'], 'busy')

    async def test_real_wakeup_preempts_without_false_only_if_off_skip(self):
        test_id = await self.start()
        self.engine.wake(self.engine.rules[0], datetime.now(timezone.utc) + timedelta(minutes=30))
        self.assertIs(self.engine.active, self.engine.rules[0])
        await asyncio.sleep(0)
        self.assertEqual((await self.request('status', test_id=test_id))['state'], 'interrupted')
        self.assertNotIn('wake', self.engine._wake_results)
        self.assertFalse(any(c.args[1] == 'turn_off' for c in self.hass.services.async_call.await_args_list))

    async def test_virtual_manual_command_wins_without_late_restore(self):
        test_id = await self.start()
        self.zone._set_desired(True, brightness_pct=75, transition=0)
        await self.zone._active_task
        self.assertEqual((await self.request('status', test_id=test_id))['state'], 'interrupted')
        self.assertTrue(self.hass.states.is_state('light.a', 'on'))
        self.assertEqual(self.hass.services.async_call.await_count, 2)

    async def test_external_change_interrupts_before_next_step_or_restore(self):
        test_id = await self.start()
        self.zone._sleep_service_called(SimpleNamespace(context=Context(), data={
            'domain': 'light', 'service': 'turn_on', 'service_data': {'entity_id': 'light.a'}}))
        await asyncio.sleep(0)
        self.assertEqual((await self.request('status', test_id=test_id))['state'], 'interrupted')
        self.hass.services.async_call.assert_awaited_once()

    async def test_unknown_ownership_is_not_restored(self):
        test_id = await self.start()
        self.hass.states['light.a'].context = Context()
        await self.request('stop', test_id=test_id)
        await self.test._task
        self.assertFalse((await self.request('status', test_id=test_id))['restored'])
        self.hass.services.async_call.assert_awaited_once()

    async def test_unload_aborts_without_late_writes(self):
        await self.start()
        self.zone._stop_runtime()
        await asyncio.sleep(0)
        self.assertTrue(self.test._task.cancelled())
        self.hass.services.async_call.assert_awaited_once()

    async def test_changed_brightness_with_reused_context_interrupts(self):
        test_id = await self.start()
        old = self.hass.states['light.a']
        new = state('on', brightness=200, **self.attrs)
        new.context = old.context
        self.hass.states['light.a'] = new
        self.zone._target_changed(SimpleNamespace(data={
            'entity_id': 'light.a', 'old_state': old, 'new_state': new}))
        await asyncio.sleep(0)
        self.assertEqual((await self.request('status', test_id=test_id))['state'], 'interrupted')
        self.hass.services.async_call.assert_awaited_once()

    async def test_alert_restores_original_off_instead_of_test_values(self):
        await self.start()
        self.hass.states['binary_sensor.bowl'] = state('on')
        self.engine.evaluate()
        await self.engine.task
        self.assertEqual(self.engine.snapshots['light.a'][0], 'off')
        self.hass.states['binary_sensor.bowl'] = state('off')
        self.engine.evaluate()
        await self.engine.task
        self.assertTrue(self.hass.states.is_state('light.a', 'off'))

    async def test_unacknowledged_output_is_bounded_and_not_retried(self):
        self.hass.services.async_call.side_effect = None
        with patch.object(wake_test, 'SERVICE_TIMEOUT', .05):
            test_id = await self.start()
            await asyncio.wait_for(self.test._task, timeout=1)
        self.assertEqual((await self.request('status', test_id=test_id))['state'], 'failed')
        self.hass.services.async_call.assert_awaited_once()

    async def test_stopping_during_service_call_avoids_next_bulb(self):
        self.zone._lights.append('light.b')
        self.hass.states['light.b'] = state('off', **self.attrs)
        release = asyncio.Event()

        async def service(*args, **kwargs):
            await release.wait()
            await self.service(*args, **kwargs)

        self.hass.services.async_call.side_effect = service
        test_id = await self.start()
        await self.request('stop', test_id=test_id)
        release.set()
        await self.test._task
        self.assertTrue((await self.request('status', test_id=test_id))['restored'])
        self.assertEqual([(c.args[1], c.args[2]['entity_id']) for c in self.hass.services.async_call.await_args_list],
                         [('turn_on', 'light.a'), ('turn_off', 'light.a')])

    async def test_failed_or_slow_off_does_not_strand_other_bulbs(self):
        self.zone._lights.append('light.b')
        for mode in ('failure', 'timeout', 'lost_context', 'unconfirmed_off'):
            with self.subTest(mode=mode), patch.object(wake_test, 'SERVICE_TIMEOUT', .08):
                for eid in self.zone._lights:
                    self.hass.states[eid] = state('off', **self.attrs)
                restored_b = asyncio.Event()

                async def service(domain, operation, data, **kwargs):
                    if operation == 'turn_off' and data['entity_id'] == 'light.a':
                        if mode == 'failure':
                            raise RuntimeError('device failure')
                        if mode == 'timeout':
                            await asyncio.Event().wait()
                        if mode == 'lost_context':
                            self.hass.states['light.a'] = state('off', **self.attrs)
                        return
                    await self.service(domain, operation, data, **kwargs)
                    if operation == 'turn_off':
                        restored_b.set()

                self.hass.services.async_call.side_effect = service
                test_id = await self.start()
                await self.request('stop', test_id=test_id)
                await asyncio.wait_for(self.test._task, timeout=1)
                self.assertTrue(restored_b.is_set())
                self.assertTrue(self.hass.states.is_state('light.b', 'off'))
                self.assertEqual(await self.request('status', test_id=test_id),
                                 {'test_id': test_id, 'state': 'failed', 'restored': False})

    async def test_completion_rechecks_ownership_for_each_bulb(self):
        self.zone._lights.append('light.b')
        self.hass.states['light.b'] = state('off', **self.attrs)

        async def service(domain, operation, data, **kwargs):
            await self.service(domain, operation, data, **kwargs)
            if operation == 'turn_off' and data['entity_id'] == 'light.a':
                # A newer manual decision arrives just before b would be restored.
                self.hass.states['light.b'].context = Context()

        self.hass.services.async_call.side_effect = service
        with patch.object(wake_test, 'DURATION', .05):
            test_id = await self.start()
            await self.test._task
        self.assertEqual(await self.request('status', test_id=test_id),
                         {'test_id': test_id, 'state': 'failed', 'restored': False})
        self.assertEqual([call.args[2]['entity_id'] for call in self.hass.services.async_call.await_args_list
                          if call.args[1] == 'turn_off'], ['light.a'])
        self.assertTrue(self.hass.states.is_state('light.b', 'on'))

    async def test_interrupt_during_cleanup_never_reports_success(self):
        entered = asyncio.Event()

        async def service(domain, operation, data, **kwargs):
            if operation == 'turn_off':
                entered.set()
                await asyncio.Event().wait()
            await self.service(domain, operation, data, **kwargs)

        self.hass.services.async_call.side_effect = service
        test_id = await self.start()
        await self.request('stop', test_id=test_id)
        await asyncio.wait_for(entered.wait(), timeout=1)
        self.zone._sleep_service_called(SimpleNamespace(context=Context(), data={
            'domain': 'light', 'service': 'turn_on', 'service_data': {'entity_id': 'light.a'}}))
        await asyncio.gather(self.test._task, return_exceptions=True)
        self.assertEqual(await self.request('status', test_id=test_id),
                         {'test_id': test_id, 'state': 'interrupted', 'restored': False})
        self.assertTrue(self.hass.states.is_state('light.a', 'on'))

    async def test_profile_test_uses_alarm_values_without_real_hold(self):
        self.engine.rules[0].update(wake_target='profile', hold_mode='timed', after_hold='off')
        self.zone._settings.update(day_brightness=60, evening_brightness=60, night_brightness=60,
                                   set_color_temperature=False)
        self.schedule_alarm()
        timer = self.engine.timers['wake']
        plan = await self.request('preview')
        self.assertEqual(plan['targets'][0]['end_brightness'], 48)
        self.assertIsNone(plan['targets'][0]['end_kelvin'])
        with patch.object(wake_test, 'DURATION', .05):
            await self.start()
            await self.test._task
        calls = self.hass.services.async_call.await_args_list
        self.assertEqual(calls[-2].args[2]['brightness_pct'], 48)
        self.assertNotIn('color_temp_kelvin', calls[-2].args[2])
        self.assertEqual(calls[-1].args[1], 'turn_off')
        self.assertIs(timer, self.engine.timers['wake'])
        self.assertFalse(self.engine.holding)
        self.assertFalse(self.engine.attempted)
        self.assertEqual(self.engine.rules[0]['end_brightness'], 80)
