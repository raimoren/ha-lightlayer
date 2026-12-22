"""HA boundary tests for ownership, standalone configuration and status."""
import asyncio
from datetime import datetime, timedelta, timezone
import importlib.util
import sys
import time
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

from test_behaviors import settings, state, wake, while_rule
from test_gesture_events import EventEntity
from test_motion_behavior import motion
from test_runtime import FakeHA, SmartZone, DOMAIN, ROOT, double_rule
from lightlayer_runtime_test.control_validation import validate_control_routes
from lightlayer_runtime_test.light import async_setup_entry
from lightlayer_runtime_test.panel_api import (
    _normalized_controls, _revision, ws_save_zone, ws_delete_zone, ws_import_backup, ws_import_preview)
from lightlayer_runtime_test.registry_sync import rewrite_references
from lightlayer_runtime_test.runtime_entities import snapshot, lifecycle, notify_runtime


class Priorities(IsolatedAsyncioTestCase):
    def zone(self, *items):
        h = FakeHA()
        z = SmartZone(h, 'demo', {**settings(list(items)), 'expose_runtime': True})
        z._needs_adopt = False
        h.states['light.a'] = state('off', supported_color_modes=['brightness'])
        h.states['binary_sensor.bowl'] = state('on')
        self.addCleanup(z._stop_runtime)
        return z

    async def test_defaults_preempt_wake_once_and_respect_manual_dismissal(self):
        z = self.zone(wake(), while_rule(), motion())
        engine = z._behaviors
        self.assertTrue(engine.activate_behavior('wake'))
        z._set_desired(False, reason='motion')
        self.assertEqual(engine.active['id'], 'wake')
        engine.evaluate()
        self.assertEqual(engine.active['id'], 'while')
        self.assertFalse(engine.activate_behavior('wake'))
        engine.manual('virtual_light')
        engine.evaluate()
        self.assertIsNone(engine.active)
        self.assertFalse(engine.cancel_behavior('wake'))
        self.assertEqual(engine.statuses()[0]['last_outcome'], 'skipped')

    async def test_custom_ranking_tie_order_and_ineligible_activation(self):
        for priority in (0, 101, True, 2.5):
            with self.assertRaises(ValueError):
                settings([wake(priority=priority)])
        z = self.zone(while_rule(id='first', priority=25), while_rule(id='second', priority=25),
                      wake(priority=95), motion(priority=90))
        engine = z._behaviors
        engine.evaluate()
        self.assertEqual(engine.active['id'], 'first')
        self.assertTrue(engine.activate_behavior('wake'))
        engine.evaluate()
        self.assertEqual(engine.active['id'], 'wake')
        self.assertFalse(engine.allow_motion())
        self.assertTrue(engine.cancel_behavior('wake'))
        self.assertFalse(engine.cancel_behavior('missing'))
        z.hass.states['binary_sensor.bowl'] = state('off')
        self.assertFalse(engine.activate_behavior('first'))
        self.assertIsNone(engine.active)

    async def test_timed_off_blocks_occupancy_and_yields_to_manual_cancel(self):
        z = self.zone(motion(), wake(priority=30))
        z._apply_outputs = AsyncMock()
        z._set_desired(False, slow_off=True, transition=60)
        self.assertFalse(z._behaviors.allow_motion())
        self.assertFalse(z._behaviors.activate_behavior('wake'))
        self.assertTrue(z._behaviors.cancel_behavior('__timed_off__'))
        self.assertFalse(z._behaviors.cancel_behavior('__timed_off__'))
        self.assertTrue(z._behaviors.allow_motion())

    async def test_status_uses_real_future_alarm_and_never_replays_current_effect(self):
        z = self.zone(wake())
        e = z._behaviors
        alarm = datetime.now(timezone.utc) + timedelta(hours=2)
        z.hass.states['sensor.alarm'] = state(alarm.isoformat())
        with patch('lightlayer_runtime_test.behavior_runtime.async_track_point_in_time'):
            e.schedule(e.rules[0])
        self.assertEqual(snapshot(z)[1]['next_wake_up'], alarm.isoformat())
        self.assertTrue(e.activate_behavior('wake'))
        self.assertEqual(snapshot(z)[0], 'wake_up')
        self.assertTrue(e.cancel_behavior('wake'))
        self.assertEqual(snapshot(z)[1]['next_wake_up'], alarm.isoformat())
        e.close()
        self.assertIsNone(lifecycle(z, 'behavior_stopped', {'reason': 'unload'}))
        self.assertIsNone(snapshot(z)[1]['next_wake_up'])

    async def test_optional_platform_updates_cleanup_and_no_error_details(self):
        z = self.zone(wake())
        h = z.hass
        h.entry.data = {'managed_lights': [z._settings]}
        h.data[DOMAIN]['demo'] = [z]
        z._is_added = True
        z.async_write_ha_state = Mock()
        entities = []
        modules = {}
        for domain in ('event', 'sensor'):
            spec = importlib.util.spec_from_file_location('lightlayer_runtime_test.' + domain, ROOT / (domain + '.py'))
            modules[spec.name] = importlib.util.module_from_spec(spec)
        api = SimpleNamespace(EventEntity=EventEntity, EventDeviceClass=SimpleNamespace(BUTTON='button'))
        with patch.dict(sys.modules, {**modules, 'homeassistant.components.event': api,
                                     'homeassistant.components.sensor': SimpleNamespace(SensorEntity=EventEntity)}), \
             patch('homeassistant.helpers.entity_registry.async_entries_for_config_entry', create=True, return_value=[]):
            for platform in modules.values():
                platform.__spec__.loader.exec_module(platform)
                await platform.async_setup_entry(h, h.entry, entities.extend)
        self.assertEqual(len(entities), 2)
        for entity in entities:
            entity.hass = h
            await entity.async_added_to_hass()
            self.addCleanup(entity.remove)
        event, sensor = entities
        self.assertEqual(sensor._attr_native_value, 'idle')
        sensor.async_write_ha_state.reset_mock()
        for _ in range(10):
            notify_runtime(z)
        sensor.async_write_ha_state.assert_not_called()
        z._manual_until = time.monotonic() + 60
        notify_runtime(z, 'minute')
        self.assertTrue(sensor._attr_extra_state_attributes['manual_override_active'])
        z._record('behavior_wakeup_completed', rule='Alarm')
        z._record('slow_off_failed', reason='private detail')
        z._record('behavior_stopped', reason='unload')
        self.assertEqual([x[0] for x in event.events], ['completed', 'failed'])
        self.assertNotIn('private detail', str(event.events))
        z.set_management_enabled(False)
        self.assertFalse(sensor._attr_available)
        self.assertFalse(event._attr_available)


class Standalone(IsolatedAsyncioTestCase):
    def setUp(self):
        self.h = FakeHA()
        self.h.entry.data = {'managed_lights': []}
        self.h.config_entries.async_reload = AsyncMock(return_value=True)
        self.h.entry.async_on_unload = Mock()
        self.source = {'kind': 'entity', 'entity_id': 'binary_sensor.button', 'expose_gestures': True}
        self.control = {'name': 'Button', 'sources': [self.source], 'key': 'c'}
        self.conn = Mock()
        self.msg = {'id': 1, 'entry_id': 'demo', 'standalone': True, 'revision': _revision([])}

    async def test_create_conflict_and_delete_without_virtual_light(self):
        await ws_save_zone(self.h, self.conn, {**self.msg, 'zone': self.control, 'light_key': ''})
        self.conn.send_error.assert_not_called()
        controls = self.h.entry.options['standalone_controls']
        key = controls[0]['key']
        self.assertFalse(controls[0]['default_when_enabled'])
        self.assertEqual(controls[0]['lights'], [])
        self.assertTrue(controls[0]['sources'][0]['expose_gestures'])
        add = Mock()
        with patch('lightlayer_runtime_test.light.async_track_state_change_event') as track:
            await async_setup_entry(self.h, self.h.entry, add)
        add.assert_called_once_with([])
        self.h.entry.async_on_unload.call_args.args[0]()
        track.return_value.assert_called_once()
        await ws_delete_zone(self.h, self.conn, {**self.msg, 'light_key': key})
        self.conn.send_error.assert_called_once()
        self.assertEqual(self.h.entry.options['standalone_controls'], controls)
        await ws_delete_zone(self.h, self.conn, {**self.msg, 'light_key': key, 'revision': _revision([], controls=controls)})
        self.assertEqual(self.h.entry.options['standalone_controls'], [])
        self.h.services.async_call.assert_not_called()

    async def test_restore_with_empty_light_list_and_no_implicit_actions(self):
        backup = {'schema_version': 4, 'managed_lights': [], 'standalone_controls': [self.control]}
        await ws_import_preview(self.h, self.conn, {**self.msg, 'backup': backup})
        self.conn.send_error.assert_not_called()
        await ws_import_backup(self.h, self.conn, {**self.msg, 'backup': backup, 'restore_standalone': True})
        self.conn.send_error.assert_not_called()
        self.assertEqual(self.h.entry.options['standalone_controls'][0]['key'], 'c')
        self.h.services.async_call.assert_not_called()

    def test_standalone_rejects_lighting_duplicate_sources_and_own_events(self):
        for bad in ({'rules': [double_rule(self.source)]}, {'lights': ['light.a']},
                    {'sources': [{**self.source, 'expose_gestures': 1}]}, {'sources': []}):
            with self.assertRaises(ValueError):
                _normalized_controls([{**self.control, **bad}], [])
        with self.assertRaises(ValueError):
            _normalized_controls([self.control, {**self.control, 'key': 'other'}], [])
        with self.assertRaisesRegex(ValueError, 'managed output'):
            validate_control_routes({}, [{'relay_outputs': ['switch.relay']},
                                         {'standalone':True, 'sources':[{'kind':'entity', 'entity_id':'switch.relay'}]}], Mock())
        registry = Mock()
        registry.async_get.return_value.platform = DOMAIN
        with self.assertRaises(ValueError):
            validate_control_routes({}, [{'sources': [{'kind':'event', 'entity_id':'event.self'}]}], registry)

    def test_follow_script_rename_in_additional_actions(self):
        rule = double_rule(self.source)
        rule.update(action={'type': 'automation', 'automation_entity':'automation.fan'},
                    extra_actions=[{'type':'script', 'script_entity':'script.blinds'}])
        controls = _normalized_controls([{**self.control, 'rules': [rule]}], [])
        result = rewrite_references({'managed_lights': [], 'standalone_controls': controls}, 'script.blinds', 'script.new')
        self.assertEqual(result['standalone_controls'][0]['rules'][0]['extra_actions'][0]['script_entity'], 'script.new')
