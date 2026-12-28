"""Local and linked action regressions using the same HA boundary as test_runtime."""
import asyncio
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock

from test_runtime import FakeHA, SmartZone, double_rule
from lightlayer_runtime_test.behaviors import normalize_behaviors
from lightlayer_runtime_test.behavior_runtime import BehaviorEngine
from lightlayer_runtime_test.discovery import source_identity
from lightlayer_runtime_test.rules import normalize_rules, validate_action_cycles, validate_action_references
from lightlayer_runtime_test.shared_model import materialize_channels, normalize_shared_rules


SOURCE = {'kind': 'mqtt_device', 'device_id': 'wall', 'subtype': 'toggle'}
AUTOMATION = {'type': 'automation', 'automation_entity': 'automation.goodnight'}
SCRIPT = {'type': 'script', 'script_entity': 'script.chime'}
MODE = {'type': 'set_home_mode', 'home_mode': 'sleep'}
WAKE = {'type': 'activate_behavior', 'behavior_id': 'morning'}
SCHEME = {'type': 'apply_scheme', 'scheme_id': 'reading'}
FADE = {'type': 'slow_off', 'duration_seconds': 35}
DELAY = {'type': 'delayed_off', 'duration_seconds': 120}
CANCEL_TIMER = {'type': 'cancel_behavior', 'behavior_id': '__timed_off__'}


def raw(action, *extra, **fields):
    return {**double_rule(SOURCE), 'action': action, 'extra_actions': list(extra), **fields}


def normalized(*args, **fields):
    return normalize_rules([raw(*args, **fields)], [SOURCE], [])[0]


class ActionValidationTests(unittest.TestCase):
    def test_existing_rules_round_trip_without_new_fields(self):
        old = double_rule(SOURCE)
        self.assertEqual(normalize_rules([old], [SOURCE], []), [old])

    def test_timed_actions_share_duration_limits_and_target_guards(self):
        for action in (FADE, DELAY):
            for seconds in (5, 3600, 100.5):
                timed = {**action, 'duration_seconds': seconds}
                r = normalized(AUTOMATION, {**timed, 'ignored': 1}, execution_mode='sequential')
                self.assertEqual(r['extra_actions'], [timed])
                self.assertEqual(normalized(timed)['action'], timed)
                self.assertEqual(normalize_rules([r], [SOURCE], []), [r])
            self.assertEqual(normalized(SCRIPT, {'type': action['type']})['extra_actions'][0]['duration_seconds'], 300)
            for seconds in (4, 3601, '10', None, True, float('nan')):
                bad = {**action, 'duration_seconds': seconds}
                for args in [(bad,), (SCRIPT, bad)]:
                    with self.subTest(args=args), self.assertRaises(ValueError):
                        normalized(*args)
            for conflict in (FADE, DELAY, SCHEME, WAKE, CANCEL_TIMER, {'type': 'toggle'}):
                with self.subTest(conflict=conflict), self.assertRaises(ValueError):
                    normalized(conflict, action)
            with self.assertRaises(ValueError):
                normalized(SCRIPT, action, CANCEL_TIMER)
            with self.assertRaises(ValueError):
                validate_action_references({'standalone': True, 'rules': [normalized(SCRIPT, action)]})
            with self.assertRaises(ValueError):
                normalize_rules([raw({'type': 'scene', 'scene_entity': 'scene.home'}, action)], [SOURCE], [], local=False)

    def test_fixed_entities_and_only_typed_arguments_are_stored(self):
        r = normalized({'type': 'toggle'}, {**AUTOMATION, 'service': 'other', 'data': {'x': 2}}, SCRIPT)
        self.assertEqual(r['extra_actions'], [{**AUTOMATION, 'skip_condition': False}, SCRIPT])
        self.assertEqual(r['execution_mode'], 'parallel')
        self.assertEqual(normalize_rules([r], [SOURCE], []), [r])
        for bad in [{**SCRIPT, 'script_entity': 'switch.a'}, {**AUTOMATION, 'skip_condition': 1},
                    {**AUTOMATION, 'automation_entity': 'automation.a,automation.b'},
                    {**WAKE, 'behavior_id': '__timed_off__'}, {**SCHEME, 'scheme_id': None},
                    {**MODE, 'home_mode': 'other'}, {'type': 'service'}, {'type': []}]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                normalized(bad)
            with self.assertRaises(ValueError):
                normalized({'type': 'off'}, bad)

    def test_no_shared_action_fanout_ambiguous_commands_or_unbounded_lists(self):
        for r in [raw(SCRIPT), raw({'type': 'off'}, SCRIPT)]:
            with self.assertRaises(ValueError):
                normalize_rules([{**r, 'trigger': {'type': 'time'}}], [], [], local=False)
        for r in [raw(AUTOMATION, AUTOMATION), raw(MODE, MODE), raw(WAKE, SCHEME),
                  raw({'type': 'off'}, WAKE), raw(WAKE, {**WAKE, 'type': 'cancel_behavior'}),
                  raw({'type': 'slow_off'}, {'type': 'cancel_behavior', 'behavior_id': '__timed_off__'}),
                  raw(SCRIPT, {'type': 'off'}), raw({}, SCRIPT), raw(SCRIPT, execution_mode='race'),
                  raw(SCRIPT, extra_actions='bad'),
                  raw(SCRIPT, *[{**SCRIPT, 'script_entity': f'script.step{i}'} for i in range(9)])]:
            with self.subTest(r=r), self.assertRaises(ValueError):
                normalize_rules([r], [SOURCE], [])

    def test_reject_feedback_and_dangling_links(self):
        with self.assertRaises(ValueError):
            normalized(MODE, trigger={'type': 'home_mode', 'mode': 'away'})
        with self.assertRaises(ValueError):
            normalized(SCRIPT, trigger={'type': 'entity', 'entity_id': SCRIPT['script_entity']})
        cycle = [normalized({**SCRIPT, 'script_entity': 'script.' + target}, id=source,
                            trigger={'type': 'entity', 'entity_id': 'script.' + source})
                 for source, target in [('one', 'two'), ('two', 'one')]]
        with self.assertRaises(ValueError):
            validate_action_cycles([{'rules': [r]} for r in cycle])
        source = {'kind': 'entity', 'entity_id': 'script.chime'}
        with self.assertRaises(ValueError):
            normalize_rules([{**double_rule(source), 'action': SCRIPT}], [source], [])
        zone = {'rules': [normalized(AUTOMATION, WAKE), normalized(SCHEME, id='read')],
                'behaviors': [{'id': 'morning', 'type': 'wake_up'}]}
        validate_action_references(zone, ['reading'])
        with self.assertRaises(ValueError):
            validate_action_references(zone, [])
        with self.assertRaises(ValueError):
            validate_action_references({**zone, 'behaviors': [{'id': 'morning', 'type': 'motion'}]})
        validate_action_references({'rules': [normalized({'type': 'cancel_behavior', 'behavior_id': '__timed_off__'})]})

    def test_standalone_is_input_only(self):
        for rule in [normalized(AUTOMATION, SCRIPT, MODE), normalized(SCRIPT)]:
            validate_action_references({'standalone': True, 'rules': [rule]})
        for r in [normalized({'type': 'toggle'}), normalized(SCRIPT, WAKE),
                  normalized(SCRIPT, trigger={'type': 'time'}), normalized(SCRIPT, when={'light_state': 'on'})]:
            with self.subTest(r=r), self.assertRaises(ValueError):
                validate_action_references({'standalone': True, 'rules': [r]})


class LinkedActionsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.hass = FakeHA()
        self.hass.states['automation.goodnight'] = SimpleNamespace(state='on')
        self.hass.states['script.chime'] = SimpleNamespace(state='off')
        self.zone = SmartZone(self.hass, 'demo', {'key': 'desk', 'name': 'Desk', 'lights': ['light.desk'],
                                                 'sources': [SOURCE], 'debounce_ms': 0,
                                                 'double_press_debounce_ms': 0})
        self.zone._apply_outputs = AsyncMock()

    async def finish(self):
        await asyncio.gather(*self.zone._rule_service_tasks)

    async def test_real_software_double_local_light_and_two_ha_calls_first_match(self):
        self.zone._rules = [normalized({'type': 'on'}, AUTOMATION, SCRIPT), normalized(SCRIPT, id='second')]
        self.zone._receive_source(SOURCE, 'toggle')
        self.zone._receive_source(SOURCE, 'toggle')
        await self.finish()
        self.zone._apply_outputs.assert_awaited_once()
        self.assertTrue(self.zone._desired_on)
        calls = self.hass.services.async_call.await_args_list
        self.assertEqual([x.args for x in calls], [
            ('automation', 'trigger', {'entity_id': 'automation.goodnight', 'skip_condition': False}),
            ('script', 'turn_on', {'entity_id': 'script.chime'})])
        self.assertTrue(all(c.kwargs['blocking'] for c in calls))

    async def test_one_local_service_on_a_shared_switch_with_two_lighting_targets(self):
        trigger = {'type': 'input', 'source': source_identity(SOURCE), 'gesture': 'toggle'}
        zones = [{'key': 'desk', 'name': 'Desk', 'sources': [SOURCE], 'lights': ['light.desk'],
                  'rules': [normalized(SCRIPT, trigger=trigger)]},
                 {'key': 'hall', 'name': 'Hall', 'lights': ['light.hall']},
                 {'key': 'bed', 'name': 'Bed', 'lights': ['light.bed']}]
        shared = raw({'type': 'on'}, trigger=trigger, targets=['hall', 'bed'], id='two_lights')
        for invalid in [{**shared, 'action': SCRIPT}, {**shared, 'extra_actions': [AUTOMATION]}]:
            with self.assertRaises(ValueError):
                normalize_shared_rules([invalid], zones)
        channels = materialize_channels(zones, normalize_shared_rules([shared], zones), [])
        lights = [SmartZone(self.hass, 'demo', channel) for channel in channels]
        for light in lights:
            light._apply_outputs = AsyncMock()
            light._dispatch_input(trigger['source'], 'toggle')
        await asyncio.gather(*lights[0]._rule_service_tasks, lights[1]._active_task, lights[2]._active_task)
        lights[0]._apply_outputs.assert_not_called()
        self.assertTrue(all(light._desired_on for light in lights[1:]))
        self.hass.services.async_call.assert_awaited_once_with('script', 'turn_on',
            {'entity_id': 'script.chime'}, blocking=True)

    async def test_ha_only_preserves_light_effect_and_conditions_apply_once(self):
        self.zone._behaviors.active = {'type': 'while', 'id': 'alert', 'name': 'Alert'}
        self.zone._behaviors.manual = Mock()
        r = normalized({**AUTOMATION, 'skip_condition': True}, when={'home_mode': 'away'})
        self.assertFalse(self.zone._fire_rule(r, reason='physical'))
        self.hass.entry.options['home_mode'] = 'away'
        self.assertTrue(self.zone._fire_rule(r, reason='physical'))
        await self.finish()
        self.zone._behaviors.manual.assert_not_called()
        self.zone._apply_outputs.assert_not_called()
        self.hass.services.async_call.assert_awaited_once_with('automation', 'trigger',
            {'entity_id': 'automation.goodnight', 'skip_condition': True}, blocking=True)

    async def test_parallel_vs_sequential_and_pause(self):
        for mode, pause in [('parallel', False), ('sequential', False), ('sequential', True)]:
            started, release, second = asyncio.Event(), asyncio.Event(), asyncio.Event()
            async def service(domain, *args, **kwargs):
                if domain == 'automation':
                    started.set()
                    await release.wait()
                else:
                    second.set()
            self.hass.services.async_call = service
            self.zone._fire_rule(normalized(AUTOMATION, SCRIPT, execution_mode=mode), reason='physical')
            await asyncio.wait_for(started.wait(), 1)
            self.assertEqual(second.is_set(), mode == 'parallel')
            tasks = list(self.zone._rule_service_tasks)
            if pause:
                self.zone.set_management_enabled(False)
            release.set()
            await asyncio.gather(*tasks, return_exceptions=True)
            self.assertEqual(second.is_set(), not pause)
            self.assertFalse(self.zone._rule_service_tasks)

    async def test_ordered_waits_for_normal_output_but_only_starts_slow_fade(self):
        release = asyncio.Event()
        async def hold(*args):
            await release.wait()
        self.zone._apply_outputs = hold
        self.zone._fire_rule(normalized({'type': 'on'}, SCRIPT, execution_mode='sequential'), reason='physical')
        await asyncio.sleep(0)
        self.hass.services.async_call.assert_not_called()
        release.set()
        await self.finish()
        self.hass.services.async_call.assert_awaited_once()
        release.clear()
        self.zone._fire_rule(normalized({'type': 'slow_off'}, SCRIPT, execution_mode='sequential'), reason='physical')
        await asyncio.wait_for(self.finish(), 1)
        self.assertFalse(self.zone._active_task.done())
        self.assertEqual(self.hass.services.async_call.await_count, 2)
        release.set()
        await self.zone._active_task

    async def test_queued_timers_start_in_order_or_parallel_without_waiting_for_completion(self):
        for action, mode in [(FADE, 'sequential'), (DELAY, 'parallel')]:
            with self.subTest(action=action, mode=mode):
                entered, release, finish_fade = asyncio.Event(), asyncio.Event(), asyncio.Event()
                async def service(domain, *args, **kwargs):
                    if domain == 'automation':
                        entered.set()
                        await release.wait()
                self.zone._desired_on = True
                async def output(*args):
                    await finish_fade.wait()
                self.zone._apply_outputs = AsyncMock(side_effect=output)
                self.hass.services.async_call = AsyncMock(side_effect=service)
                rule = normalized(AUTOMATION, action, SCRIPT, execution_mode=mode)
                self.assertTrue(self.zone._fire_rule(rule, reason='physical'))
                await asyncio.wait_for(entered.wait(), 1)
                self.assertEqual(self.zone._sleep_active, mode == 'parallel')
                release.set()
                await asyncio.wait_for(self.finish(), 1)
                self.assertTrue(self.zone._sleep_active)
                self.assertEqual(self.zone._hold_off, action == DELAY)
                self.zone._apply_outputs.assert_awaited_once_with(False, action['duration_seconds'], self.zone._generation)
                self.assertEqual(self.hass.services.async_call.await_count, 2)
                self.assertFalse(self.zone._active_task.done())
                self.assertTrue(any(e['event'] == 'rule_action_started' and e['position'] == 2
                                    and e['action'] == action['type'] for e in self.zone._events))
                finish_fade.set()
                await self.zone._active_task
                self.zone.cancel_sleep_fade()

    async def test_newer_commands_and_cancel_invalidate_timer_waiting_on_ha(self):
        for decision in ('new_control', 'cancel', 'external', 'brightness', 'pause', 'unload'):
            with self.subTest(decision=decision):
                self.zone._apply_outputs.reset_mock()
                self.zone._events.clear()
                self.zone._desired_on = True
                entered, release = asyncio.Event(), asyncio.Event()
                async def wait(*args, **kwargs):
                    entered.set()
                    await release.wait()
                self.hass.services.async_call = AsyncMock(side_effect=wait)
                self.zone._fire_rule(normalized(AUTOMATION, DELAY, execution_mode='sequential'), reason='physical')
                await asyncio.wait_for(entered.wait(), 1)
                tasks = list(self.zone._rule_service_tasks)
                if decision == 'new_control':
                    self.zone._set_desired(True, reason='physical', brightness_pct=75)
                    await self.zone._active_task
                elif decision == 'cancel':
                    self.assertTrue(self.zone.cancel_sleep_fade('user_cancel'))
                elif decision == 'external':
                    self.zone._sleep_service_called(SimpleNamespace(data={
                        'domain': 'light', 'service': 'turn_on', 'service_data': {'entity_id': 'light.desk'}}))
                elif decision == 'brightness':
                    self.hass.states['light.desk'] = SimpleNamespace(state='on', attributes={'brightness': 200})
                    self.zone._target_changed(SimpleNamespace(data={'entity_id': 'light.desk',
                        'old_state': SimpleNamespace(state='on', attributes={'brightness': 130}),
                        'new_state': self.hass.states['light.desk']}))
                elif decision == 'pause':
                    self.zone.set_management_enabled(False)
                else:
                    self.zone._stop_runtime()
                release.set()
                await asyncio.gather(*tasks, return_exceptions=True)
                self.assertFalse(self.zone._sleep_active)
                self.assertEqual(self.zone._apply_outputs.await_count, int(decision == 'new_control'))
                if decision not in ('unload', 'pause'):
                    self.assertTrue(any(e.get('reason') == 'superseded' for e in self.zone._events))
                if decision == 'pause':
                    self.zone.set_management_enabled(True)

    async def test_external_change_during_wake_invalidates_pending_timer(self):
        self.zone._desired_on = True
        engine = self.zone._behaviors
        engine.active = {'id': 'wake', 'name': 'Wake', 'type': 'wake_up'}
        engine.contexts.append('wake-command')
        entered, release = asyncio.Event(), asyncio.Event()

        async def service(*args, **kwargs):
            entered.set()
            await release.wait()

        self.hass.services.async_call = service
        self.zone._fire_rule(normalized(AUTOMATION, DELAY, execution_mode='sequential'), reason='physical')
        await asyncio.wait_for(entered.wait(), 1)
        try:
            for ctx in (SimpleNamespace(id='wake-command'), None):
                self.zone._target_changed(SimpleNamespace(data={
                    'entity_id': 'light.desk',
                    'old_state': SimpleNamespace(state='on', attributes={'brightness': 30}),
                    'new_state': SimpleNamespace(state='on', attributes={'brightness': 60}, context=ctx),
                }))
                if ctx:
                    self.assertIsNotNone(self.zone._pending_timed_off)
        finally:
            release.set()
            await self.finish()
        self.assertIsNotNone(engine.active)
        self.zone._apply_outputs.assert_not_called()
        self.assertTrue(any(e.get('reason') == 'superseded' for e in self.zone._events))

    async def test_background_timers_do_not_extend_a_live_wake_test(self):
        # HA reports the temporary test brightness as ON even though the
        # bulb was off before the test and will return to OFF afterwards.
        self.zone._desired_on = True
        self.zone._wake_test = Mock(running=True)
        for rule in (normalized(FADE, SCRIPT), normalized(SCRIPT, DELAY, execution_mode='sequential')):
            self.zone._events.clear()
            self.zone._fire_rule(rule, reason='time')
            await self.finish()
            self.assertTrue(any(e.get('event') == 'rule_action_skipped' and
                                e.get('reason') == 'already_off' for e in self.zone._events))
            self.zone._apply_outputs.assert_not_called()
            self.zone._wake_test.interrupt.assert_not_called()
        self.zone._fire_rule(normalized(SCRIPT, DELAY), reason='physical')
        await self.finish()
        await self.zone._active_task
        self.zone._wake_test.interrupt.assert_called_once()
        self.zone._apply_outputs.assert_awaited_once()

    async def test_only_latest_waiting_timer_can_start(self):
        first, second = asyncio.Event(), asyncio.Event()
        async def service(domain, *args, **kwargs):
            await (first if domain == 'automation' else second).wait()
        self.hass.services.async_call = service
        self.zone._desired_on = True
        self.zone._fire_rule(normalized(AUTOMATION, FADE, execution_mode='sequential'), reason='physical')
        older = list(self.zone._rule_service_tasks)
        self.zone._fire_rule(normalized(SCRIPT, DELAY, execution_mode='sequential'), reason='physical')
        first.set()
        await asyncio.gather(*older)
        self.zone._apply_outputs.assert_not_called()
        second.set()
        await self.finish()
        await self.zone._active_task
        self.assertTrue(self.zone._hold_off)
        self.zone._apply_outputs.assert_awaited_once_with(False, 120, self.zone._generation)
        self.assertIsNone(self.zone._pending_timed_off)

    async def test_timed_extra_respects_alert_and_dismiss_only(self):
        self.zone._desired_on = True
        self.zone._behaviors.active = {'id': 'alert', 'type': 'while', 'name': 'Alert'}
        self.zone._behaviors.manual = Mock(return_value=True)
        for reason, expected in [('time', 'active_while'), ('physical', 'dismiss_only')]:
            self.zone._fire_rule(normalized(SCRIPT, FADE, execution_mode='sequential'), reason=reason)
            await self.finish()
            self.assertTrue(any(e.get('reason') == expected for e in self.zone._events))
            self.assertFalse(self.zone._sleep_active)
            self.zone._apply_outputs.assert_not_called()

    async def test_timer_skips_already_off_and_follows_failed_service_when_on(self):
        self.hass.services.async_call.side_effect = RuntimeError('private')
        rule = normalized(SCRIPT, FADE, execution_mode='sequential')
        self.zone._fire_rule(rule, reason='physical')
        await self.finish()
        self.zone._apply_outputs.assert_not_called()
        self.assertTrue(any(e.get('reason') == 'already_off' for e in self.zone._events))
        self.zone._desired_on = True
        self.zone._fire_rule(rule, reason='physical')
        await self.finish()
        self.assertTrue(self.zone._sleep_active)
        self.assertTrue(any(e['event'] == 'rule_action_failed' and e['position'] == 1 for e in self.zone._events))
        self.assertNotIn('private', str(self.zone._events))
        await self.zone._active_task

    async def test_unload_cancels_waiting_chain_and_later_commands(self):
        started = asyncio.Event()
        async def service(*args, **kwargs):
            started.set()
            await asyncio.Event().wait()
        self.hass.services.async_call = AsyncMock(side_effect=service)
        self.zone._fire_rule(normalized(AUTOMATION, SCRIPT, MODE, execution_mode='sequential'), reason='physical')
        await asyncio.wait_for(started.wait(), 1)
        tasks = list(self.zone._rule_service_tasks)
        self.zone._stop_runtime()
        await asyncio.gather(*tasks, return_exceptions=True)
        self.hass.services.async_call.assert_awaited_once()
        self.assertNotIn('home_mode', self.hass.entry.options)
        self.assertFalse(self.zone._rule_service_tasks)

    async def test_newer_manual_command_beats_delayed_scheme_action(self):
        self.hass.entry.options = {'lighting_schemes': [{'id': 'reading', 'settings': {}}]}
        async def service(*args, **kwargs):
            self.zone._set_desired(False, reason='physical')
        self.hass.services.async_call = service
        self.zone._fire_rule(normalized(AUTOMATION, SCHEME, execution_mode='sequential'), reason='physical')
        await self.finish()
        await self.zone._active_task
        self.assertFalse(self.zone._desired_on)
        self.assertTrue(any(e.get('reason') == 'superseded' for e in self.zone._events))

    async def test_missing_disabled_or_failed_service_does_not_run_default_or_stop_next(self):
        for state in [None, 'unavailable', 'off', 'on']:
            if state is None:
                self.hass.states.pop('automation.goodnight')
            else:
                self.hass.states['automation.goodnight'] = SimpleNamespace(state=state)
            async def service(domain, *args, **kwargs):
                if domain == 'automation':
                    raise RuntimeError('private payload')
            self.hass.services.async_call = AsyncMock(side_effect=service)
            self.zone._fire_rule(normalized(AUTOMATION, SCRIPT, execution_mode='sequential'), reason='physical')
            await self.finish()
            calls = self.hass.services.async_call.await_args_list
            self.assertEqual(len(calls), 2 if state == 'on' else 1)
            self.assertEqual(calls[-1].args[0], 'script')
            self.assertNotIn('private payload', str(self.zone._events))
        self.assertTrue(any(x['event'] == 'rule_action_failed' for x in self.zone._events))
        self.zone._apply_outputs.assert_not_called()

    async def test_direct_service_feedback_is_ignored_but_next_real_gesture_works(self):
        r = normalized(AUTOMATION)
        async def recursive(*args, **kwargs):
            self.zone._fire_rule(r, reason='event')
        self.hass.services.async_call = AsyncMock(side_effect=recursive)
        for _ in range(2):
            self.zone._fire_rule(r, reason='physical')
            await self.finish()
        self.assertEqual(self.hass.services.async_call.await_count, 2)
        self.assertTrue(any(e.get('reason') == 'recursive' for e in self.zone._events))

    async def test_apply_scheme_resolves_once_without_reassignment_and_changes_mode(self):
        settings = {f'{period}_{key}': value for period in ('day', 'evening', 'night')
                    for key, value in [('brightness', 61), ('kelvin', 3700)]}
        preset = {'id': 'reading', 'settings': settings, 'targets': []}
        self.hass.entry.options = {'lighting_schemes': [preset]}
        self.zone._fire_rule(normalized(SCHEME, MODE, execution_mode='sequential'), reason='physical')
        await self.finish()
        self.assertEqual((self.zone._brightness_pct, self.zone._kelvin), (61, 3700))
        self.assertNotEqual(self.zone._settings['day_brightness'], 61)
        self.assertEqual(self.hass.entry.options, {'lighting_schemes': [preset], 'home_mode': 'sleep'})
        self.hass.bus.async_fire.assert_called_once()

    async def test_scheme_rgb_override_is_limited_to_one_output_sequence(self):
        self.hass.states['light.desk'] = SimpleNamespace(state='off', attributes={'supported_color_modes': ['rgb','color_temp']})
        colors = dict.fromkeys(('day','evening','night'), '#4411aa')
        settings = {'schedule_colors':dict(colors, enabled=True), 'set_color_temperature':False}
        self.hass.entry.options = {'lighting_schemes': [{'id':'reading','settings':settings}]}
        zone = SmartZone(self.hass, 'demo', {'key':'desk','name':'Desk','lights':['light.desk'], 'fade_in':0})
        zone._fire_rule(normalized(SCHEME), reason='physical')
        await asyncio.gather(*zone._rule_service_tasks)
        await zone._active_task
        sent = self.hass.services.async_call.await_args.args[2]
        self.assertEqual(sent.get('rgb_color'), [68,17,170])
        self.assertNotIn('color_temp_kelvin', sent)
        zone._set_desired(True,kelvin=4100)
        await zone._active_task
        self.assertNotIn('rgb_color', self.hass.services.async_call.await_args.args[2])

    async def test_scheme_temperature_override_is_limited_to_one_output_sequence(self):
        self.hass.states['light.desk'] = SimpleNamespace(state='off', attributes={'supported_color_modes': ['color_temp']})
        for normal, override in [(True, False), (False, True), (False, None), (True, None)]:
            with self.subTest(normal=normal, override=override):
                settings = {f'{period}_kelvin': 3700 for period in ('day', 'evening', 'night')}
                if override is not None:
                    settings['set_color_temperature'] = override
                self.hass.entry.options = {'lighting_schemes': [{'id': 'reading', 'settings': settings}]}
                zone = SmartZone(self.hass, 'demo', {'key': 'desk', 'name': 'Desk', 'lights': ['light.desk'],
                                                     'set_color_temperature': normal})
                previous = zone._kelvin
                zone._fire_rule(normalized(SCHEME), reason='physical')
                await asyncio.gather(*zone._rule_service_tasks)
                await zone._active_task
                sent = self.hass.services.async_call.await_args.args[2]
                enabled = normal if override is None else override
                self.assertEqual(sent.get('color_temp_kelvin'), 3700 if enabled else None)
                self.assertEqual(zone._kelvin, 3700 if enabled else previous)
                self.assertEqual(zone._settings['set_color_temperature'], normal)
                zone._set_desired(True, kelvin=4100)
                await zone._active_task
                self.assertEqual(self.hass.services.async_call.await_args.args[2].get('color_temp_kelvin'),
                                 4100 if normal else None)

    async def test_selective_activation_and_cancellation(self):
        engine = self.zone._behaviors
        engine.activate_behavior = Mock(return_value=False)
        engine.cancel_behavior = Mock(return_value=True)
        self.zone._fire_rule(normalized(WAKE, SCRIPT), reason='physical')
        await self.finish()
        self.zone._fire_rule(normalized({'type': 'cancel_behavior', 'behavior_id': '__timed_off__'}), reason='physical')
        await self.finish()
        engine.activate_behavior.assert_called_once_with('morning')
        engine.cancel_behavior.assert_called_once_with('__timed_off__')
        self.assertTrue(any(e.get('reason') == 'ineligible' for e in self.zone._events))
        self.zone._apply_outputs.assert_not_called()

    async def test_cancel_timer_then_start_wake_and_cancel_it_by_id(self):
        self.hass.states['light.desk'] = SimpleNamespace(state='off', attributes={'supported_color_modes': ['brightness']})
        rules = normalize_behaviors([{'id': 'morning', 'name': 'Morning', 'type': 'wake_up',
                                      'trigger': 'sunrise'}], self.zone._settings)
        engine = self.zone._behaviors = BehaviorEngine(self.zone, rules)
        self.zone._desired_on = True
        self.zone._fire_rule(normalized({'type': 'delayed_off'}), reason='physical')
        self.assertTrue(self.zone._sleep_active)
        cancel = {'type': 'cancel_behavior', 'behavior_id': '__timed_off__'}
        self.zone._fire_rule(normalized(cancel, WAKE, execution_mode='sequential'), reason='physical')
        await self.finish()
        self.assertFalse(self.zone._sleep_active)
        self.assertEqual(engine.active, rules[0])
        task = engine.task
        self.zone._fire_rule(normalized({**cancel, 'behavior_id': 'morning'}), reason='physical')
        await self.finish()
        await asyncio.gather(task, return_exceptions=True)
        self.assertTrue(task.cancelled())
        self.assertIsNone(engine.active)
