"""HA boundary tests using the real LightLayer gesture recognizer and router."""
import asyncio
import importlib.util
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from test_runtime import DEFAULTS, DOMAIN, FakeHA, ROOT, SmartZone, double_rule
from lightlayer_runtime_test.discovery import gesture_source_key, source_identity
from lightlayer_runtime_test.gesture_events import exposed_gestures, register_gesture_inputs
from lightlayer_runtime_test.input_testing import SESSIONS_KEY


class EventEntity:
    unique_id = property(lambda self: self._attr_unique_id)

    async def async_added_to_hass(self):
        self.events = []
        self.async_write_ha_state = Mock()

    def async_on_remove(self, remove):
        self.remove = remove

    def _trigger_event(self, event_type, attributes):
        assert event_type in self._attr_event_types
        self.events.append((event_type, attributes))


def mqtt(label='toggle_l1', **values):
    return {'kind': 'mqtt_device', 'device_id': 'd', 'subtype': label,
            'expose_gestures': True, **values}


def channel(key, *sources, **values):
    return {'name': 'Office', 'key': key, 'sources': list(sources), 'rules': [],
            'default_when_enabled': False, 'double_press_debounce_ms': 0,
            'double_press_window_ms': 80, 'debounce_ms': 0, **values}


class GestureEvents(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.hass = FakeHA()
        self.registry = Mock()
        self.rows = []
        self.lifecycle = Mock()
        api = SimpleNamespace(EventEntity=EventEntity, EventDeviceClass=SimpleNamespace(BUTTON='button'))
        spec = importlib.util.spec_from_file_location('lightlayer_runtime_test._event_test', ROOT / 'event.py')
        self.platform = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'homeassistant.components.event': api}):
            spec.loader.exec_module(self.platform)
        self.platform.er = SimpleNamespace(async_get=lambda h: self.registry,
                                           async_entries_for_config_entry=lambda reg, eid: self.rows)

    async def entities(self, channels=(), standalone=()):
        entry = self.hass.entry
        entry.options = {'managed_lights': list(channels), 'standalone_controls': list(standalone)}
        entities = []
        lifecycle = SimpleNamespace(async_add_lifecycle_entities=self.lifecycle)
        with patch.dict(sys.modules, {'lightlayer_runtime_test.runtime_entities': lifecycle}):
            await self.platform.async_setup_entry(self.hass, entry, entities.extend)
        for entity in entities:
            entity.hass = self.hass
            await entity.async_added_to_hass()
            self.addCleanup(entity.remove)
        return entities

    def zone(self, config):
        zone = SmartZone(self.hass, 'demo', {**DEFAULTS, **config})
        self.addCleanup(register_gesture_inputs(zone))
        self.addCleanup(zone._cancel_pending_presses)
        zone._set_desired = Mock()
        return zone

    async def test_event_only_software_double_and_repeated_single(self):
        source = mqtt()
        cfg = channel('standalone', source)
        entity, = await self.entities(standalone=[cfg])
        zone = self.zone(cfg)
        self.assertEqual(entity._attr_event_types, ['double_press', 'single_press'])
        zone._receive_source(source, 'toggle_l1')
        self.assertFalse(entity.events)
        zone._receive_source(source, 'toggle_l1')
        self.assertEqual(entity.events, [('double_press', {'method': 'software', 'count': 1})])
        for _ in range(2):
            zone._receive_source(source, 'toggle_l1')
            await asyncio.sleep(.10)
        self.assertEqual([e[0] for e in entity.events], ['double_press', 'single_press', 'single_press'])
        self.assertEqual(entity.async_write_ha_state.call_count, 3)
        zone._set_desired.assert_not_called()
        self.hass.services.async_call.assert_not_called()

    async def test_native_auto_single_immediate_double_before_failed_rule(self):
        single, double = mqtt(), mqtt('double_l1', expose_gestures=False)
        cfg = channel('z', single, double, rules=[double_rule(single)])
        entity, = await self.entities([cfg])
        zone = self.zone(cfg)
        zone._fire_rule = Mock(return_value=False)
        zone._receive_source(single, 'toggle_l1')
        self.assertFalse(zone._pending_presses)
        zone._receive_source(double, 'double_l1')
        self.assertEqual([e[0] for e in entity.events], ['single_press', 'double_press'])
        self.assertEqual(entity.events[-1][1]['method'], 'native')
        zone._fire_rule.assert_called_once()

    async def test_auto_fallback_suppresses_late_native_and_explicit_native_keeps_single(self):
        source = {'kind': 'event', 'entity_id': 'event.button', 'expose_gestures': True}
        cfg = channel('z', source)
        entity, = await self.entities([cfg])
        zone = self.zone(cfg)
        for action in ['single', 'single', 'double']:
            zone._receive_source(source, action)
        self.assertEqual([e[0] for e in entity.events], ['double_press'])
        self.assertEqual(entity.events[0][1]['method'], 'software')
        native_cfg = channel('z', {**source, 'gesture_mode': 'native'})
        self.assertFalse(exposed_gestures(native_cfg)[gesture_source_key(source)].software)

    async def test_shared_multi_target_dedup_and_disabled_failover(self):
        source = mqtt(gesture_mode='native')
        configs = [channel(key, source, default_when_enabled=True) for key in ('z1', 'z2')]
        standalone = channel('remote', source)
        entity, = await self.entities(configs, [standalone])
        zones = [self.zone(cfg) for cfg in [*configs, standalone]]
        for zone in zones:
            zone._receive_source(source, 'toggle_l1')
        self.assertEqual(len(entity.events), 1)
        for zone in zones[:2]:
            zone._set_desired.assert_called_once()
            zone.set_management_enabled(False)
        for zone in zones:
            zone._receive_source(source, 'toggle_l1')
        self.assertEqual(len(entity.events), 2)
        zones[2]._set_desired.assert_not_called()

    async def test_tasmota_hold_heartbeat_and_consumed_release(self):
        base = {'kind': 'tasmota_action', 'device_id': 'd', 'topic': 'stat/private/RESULT',
                'expose_gestures': True, 'gesture_mode': 'software'}
        single, hold, release = [{**base, 'subtype': f'{kind}_l2'} for kind in ('toggle', 'hold', 'release')]
        cfg = channel('z', single, hold, release)
        entity, = await self.entities([cfg])
        zone = self.zone(cfg)
        zone._receive_source(single, 'toggle_l2')
        self.assertFalse(zone._pending_presses)
        zone._receive_source(hold, 'hold_l2')
        zone._receive_source(hold, 'hold_l2')
        zone._held_control = (source_identity(hold), source_identity(release))
        zone._receive_source(release, 'release_l2')
        zone._receive_source(hold, 'hold_l2')
        self.assertEqual([e[0] for e in entity.events], ['single_press', 'long_press', 'release', 'long_press'])
        self.assertNotIn(base['topic'], str(entity.events) + entity.unique_id + entity._attr_name)

    async def test_matter_remote_preserves_rotate_count_and_native_double(self):
        wheel = {'kind': 'event', 'entity_id': 'event.wheel', 'remote_role': 'wheel_1_up',
                 'expose_gestures': True}
        button = {**wheel, 'entity_id': 'event.button', 'remote_role': 'button_2'}
        cfg = channel('z', wheel, button)
        rotate, press = await self.entities([cfg])
        zone = self.zone(cfg)
        zone._receive_source(wheel, 'multi_press_4')
        zone._receive_source(button, 'multi_press_2')
        self.assertEqual(rotate._attr_event_types, ['rotate'])
        self.assertEqual(rotate.events, [('rotate', {'method': 'native', 'count': 4})])
        self.assertEqual(press.events, [('double_press', {'method': 'native', 'count': 1})])

    async def test_no_startup_learning_or_delayed_output_on_disable_and_unload(self):
        source = mqtt()
        cfg = channel('z', source)
        entity, = await self.entities([cfg])
        zone = self.zone(cfg)
        zone._accept_inputs_after = time.monotonic() + 10
        zone._receive_source(source, 'toggle_l1')
        zone._accept_inputs_after = 0
        self.assertFalse(zone._pending_presses)
        sessions = self.hass.data[DOMAIN].setdefault(SESSIONS_KEY, {})
        sessions['learn'] = {'test_scope': {'device_id': 'd'}, 'expires_at': time.monotonic() + 10}
        zone._receive_source(source, 'toggle_l1')
        self.assertFalse(zone._pending_presses)
        sessions.clear()
        zone._receive_source(source, 'toggle_l1')
        zone.set_management_enabled(False)
        await asyncio.sleep(.10)
        self.assertFalse(entity.events)
        entity.remove()
        zone.set_management_enabled(True)
        zone._accept_inputs_after = 0
        zone._receive_source(source, 'toggle_l1')
        zone._receive_source(source, 'toggle_l1')
        self.assertFalse(entity.events)

    async def test_identity_across_relink_cleanup_and_other_entities_preserved(self):
        source = mqtt()
        cfg = channel('z', source, mqtt('toggle_l2'))
        a, b = await self.entities([cfg])
        self.assertNotEqual(a.unique_id, b.unique_id)
        def row(unique_id, eid, platform=DOMAIN):
            return SimpleNamespace(platform=platform, unique_id=unique_id,
                                   domain=eid.split('.')[0], entity_id=eid)
        self.rows[:] = [row(a.unique_id, 'event.a'), row(b.unique_id, 'event.b'),
                        row('lightlayer_demo_lifecycle_z', 'event.life'),
                        row(b.unique_id, 'event.other', 'other'), row(b.unique_id, 'light.keep')]
        relinked, = await self.entities(standalone=[channel('remote', source, name='New')])
        self.assertEqual(a.unique_id, relinked.unique_id)
        self.registry.async_remove.assert_called_once_with('event.b')
        a.remove()
        zone = self.zone(channel('remote', source))
        zone._receive_source(source, 'toggle_l1')
        zone._receive_source(source, 'toggle_l1')
        self.assertEqual(len(relinked.events), 1)
        self.assertFalse(a.events)
        self.assertEqual(self.lifecycle.call_count, 2)

    async def test_opt_out_and_rule_only_do_not_enable_detection(self):
        cfg = channel('z', mqtt(expose_gestures=False), default_when_enabled=True)
        self.assertFalse(await self.entities([cfg]))
        zone = self.zone(cfg)
        zone._receive_source(mqtt(), 'toggle_l1')
        zone._set_desired.assert_called_once()
        self.assertFalse(zone._pending_presses)
        projected = channel('z', mqtt(), _rule_only_sources=[source_identity(mqtt())])
        self.assertFalse(exposed_gestures(projected))

    async def test_bad_event_listener_cannot_prevent_light_command(self):
        source = mqtt(gesture_mode='native')
        cfg = channel('z', source, default_when_enabled=True)
        entity, = await self.entities([cfg])
        entity._trigger_event = Mock(side_effect=RuntimeError('test'))
        zone = self.zone(cfg)
        with self.assertLogs('lightlayer_runtime_test.gesture_events', 'ERROR'):
            zone._receive_source(source, 'toggle_l1')
        zone._set_desired.assert_called_once()

    async def test_real_standalone_subscription_retained_message_and_pending_unload(self):
        from lightlayer_runtime_test.light import async_setup_entry, mqtt_device_trigger
        from lightlayer_runtime_test.panel_api import _normalized_control

        source = mqtt()
        cfg = _normalized_control({'name': 'Free button', 'sources': [source],
                                   'startup_ignore_seconds': 0, 'double_press_window_ms': 300,
                                   'double_press_debounce_ms': 0}, 'free')
        entity, = await self.entities(standalone=[cfg])
        self.hass.entry.async_on_unload = Mock()
        callbacks, lights = [], []
        unsub = Mock()
        async def attach(hass, config, receiver, trigger):
            callbacks.append(receiver)
            return unsub
        with patch.object(mqtt_device_trigger, 'async_attach_trigger', new=attach):
            await async_setup_entry(self.hass, self.hass.entry, lights.extend)
        self.assertEqual(lights, [])
        zone, = self.hass.data[DOMAIN]['_standalone']['demo']
        send, = callbacks
        send({'trigger': {'retain': True}})
        self.assertFalse(zone._pending_presses)
        send({})
        send({})
        self.assertEqual([e[0] for e in entity.events], ['double_press'])
        send({})
        self.assertTrue(zone._pending_presses)
        self.hass.entry.async_on_unload.call_args.args[0]()
        unsub.assert_called_once()
        self.assertFalse(zone._pending_presses)
        self.assertNotIn('demo', self.hass.data[DOMAIN]['_standalone'])
        self.hass.services.async_call.assert_not_called()

    async def test_one_gesture_light_automation_and_event(self):
        from lightlayer_runtime_test.rules import normalize_rules
        source = mqtt()
        raw = {**double_rule(source), 'action': {'type': 'on'},
               'extra_actions': [{'type': 'automation', 'automation_entity': 'automation.coffee'}]}
        cfg = channel('desk', source, lights=['light.desk'], rules=normalize_rules([raw], [source], []))
        self.hass.states['automation.coffee'] = SimpleNamespace(state='on')
        entity, = await self.entities([cfg])
        zone = self.zone(cfg)
        zone._receive_source(source, 'toggle_l1')
        zone._receive_source(source, 'toggle_l1')
        await asyncio.gather(*zone._rule_service_tasks)
        self.assertEqual(len(entity.events), 1)
        self.assertEqual(entity.events[0][0], 'double_press')
        zone._set_desired.assert_called_once()
        self.hass.services.async_call.assert_awaited_once_with('automation', 'trigger',
            {'entity_id': 'automation.coffee', 'skip_condition': False}, blocking=True)

    async def test_event_only_and_ha_only_do_not_dismiss_active_effect(self):
        from lightlayer_runtime_test.rules import normalize_rules
        source = mqtt()
        raw = {**double_rule(source), 'action': {'type': 'script', 'script_entity': 'script.chime'}}
        cfg = channel('desk', source, rules=normalize_rules([raw], [source], []))
        self.hass.states['script.chime'] = SimpleNamespace(state='off')
        entity, = await self.entities([cfg])
        zone = self.zone(cfg)
        zone._behaviors.active = {'type': 'while', 'id': 'alert', 'name': 'Warning'}
        zone._behaviors.manual = Mock()
        zone._receive_source(source, 'toggle_l1')
        zone._receive_source(source, 'toggle_l1')
        await asyncio.gather(*zone._rule_service_tasks)
        self.hass.services.async_call.assert_awaited_once()
        zone._rules = []
        zone._receive_source(source, 'toggle_l1')
        zone._receive_source(source, 'toggle_l1')
        zone._behaviors.manual.assert_not_called()
        zone._set_desired.assert_not_called()
        self.assertEqual(len(entity.events), 2)

    async def test_prior_explicit_overrides_auto_without_new_delay(self):
        source = mqtt()
        native = double_rule(source)
        native['trigger']['gesture'] = 'double_native'
        cfg = channel('z', source, rules=[native])
        entity, = await self.entities([cfg])
        zone = self.zone(cfg)
        zone._receive_source(source, 'toggle_l1')
        self.assertFalse(zone._pending_presses)
        self.assertEqual([e[0] for e in entity.events], ['single_press'])
        soft = double_rule(source)
        soft['trigger']['gesture'] = 'double_software'
        cfg = channel('z2', source, mqtt('double_l1'), rules=[soft])
        self.assertTrue(exposed_gestures(cfg)[gesture_source_key(source)].software)

    async def test_failed_subscription_does_not_claim_shared_signal(self):
        from lightlayer_runtime_test.light import mqtt_device_trigger
        source = mqtt(gesture_mode='native')
        a, b = [channel(name, source) for name in ('a', 'b')]
        entity, = await self.entities([a, b])
        zones = [SmartZone(self.hass, 'demo', cfg) for cfg in (a, b)]
        callbacks = []
        async def attach(hass, config, receiver, trigger):
            callbacks.append(receiver)
            if len(callbacks) == 1:
                raise RuntimeError('Unavailable')
            return Mock()
        with patch.object(mqtt_device_trigger, 'async_attach_trigger', new=attach):
            with self.assertLogs('lightlayer_runtime_test.light', 'ERROR'):
                await zones[0]._attach_inputs()
            await zones[1]._attach_inputs()
        callbacks[1]({})
        self.assertEqual(len(entity.events), 1)
        for zone in zones:
            zone._stop_runtime()
        callbacks[1]({})
        self.assertEqual(len(entity.events), 1)

    async def test_shared_rule_preserves_owner_without_target_publications(self):
        from lightlayer_runtime_test.light import async_setup_entry
        source = mqtt()
        owner = channel('desk', source, lights=['light.desk'], default_when_enabled=True)
        other = channel('hall', lights=['light.hall'])
        entity, = await self.entities([owner, other])
        self.hass.entry.options['shared_behaviors'] = [{
            'id': 'group', 'name': 'Hall', 'targets': ['hall'],
            'trigger': {'type': 'input', 'source': source_identity(source), 'gesture': 'toggle'},
            'when': {}, 'action': {'type': 'on'}}]
        zones = []
        await async_setup_entry(self.hass, self.hass.entry, zones.extend)
        for zone in zones:
            self.addCleanup(register_gesture_inputs(zone))
            self.addCleanup(zone._cancel_pending_presses)
            zone._set_desired = Mock()
        self.assertTrue(zones[0]._gesture_endpoints)
        self.assertFalse(zones[1]._gesture_endpoints)
        for _ in range(2):
            for zone in zones:
                zone._receive_source(source, 'toggle_l1')
        zones[0]._set_desired.assert_not_called()
        zones[1]._set_desired.assert_called()
        self.assertEqual(entity.events, [('double_press', {'method': 'software', 'count': 1})])

    async def test_first_unknown_event_is_accepted_only_with_fresh_timestamp(self):
        from datetime import datetime, timedelta, timezone
        source = {'kind': 'event', 'entity_id': 'event.physical', 'expose_gestures': True,
                  'gesture_mode': 'native', 'event_type': 'double_press'}
        cfg = channel('z', source)
        entity, = await self.entities([cfg])
        zone = SmartZone(self.hass, 'demo', cfg)
        self.addCleanup(zone._stop_runtime)
        with patch('lightlayer_runtime_test.light.async_track_state_change_event') as track:
            await zone._attach_inputs()
            receive = track.call_args.args[2]
        def send(stamp, old='unknown'):
            state = SimpleNamespace(state=stamp, attributes={'event_type': 'double_press'})
            receive(SimpleNamespace(data={'old_state': SimpleNamespace(state=old), 'new_state': state}))
        now = datetime.now(timezone.utc)
        send('not a timestamp')
        send(now.replace(tzinfo=None).isoformat())
        send((now - timedelta(hours=5)).isoformat())
        send((now + timedelta(seconds=10)).isoformat())
        send(now.isoformat(), 'unavailable')
        zone._accept_inputs_after = time.monotonic() + 1
        send(now.isoformat())
        self.assertFalse(entity.events)
        zone._accept_inputs_after = 0
        send(datetime.now(timezone.utc).isoformat())
        self.assertEqual(entity.events, [('double_press', {'method': 'native', 'count': 1})])
