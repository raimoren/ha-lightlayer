"""Regression: exercise the registered motion callback with HA-like job dispatch.

Calling _motion_changed directly from a coroutine concealed a missing @callback
in beta 2. Check HA callback registration and dispatch marked callbacks on the loop,
rejecting listeners that HA would dispatch to an executor. No real HA dependency or household data needed.
"""
import asyncio
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

from test_runtime import FakeHA, SmartZone, DEFAULTS, LightEntity, DOMAIN
from lightlayer_runtime_test.debug_report import build_debug_report


def state(value, **attrs):
    return SimpleNamespace(state=value, attributes=attrs)


class OccupancyCallbackTests(IsolatedAsyncioTestCase):
    async def setup_motion(self, mode='presence', enabled=True, relay_only=False):
        h = FakeHA()
        sensor = 'binary_sensor.occupancy'
        output = 'switch.room' if relay_only else 'light.room'
        h.states[sensor] = state('off')
        h.states[output] = state('off', supported_color_modes=['brightness'], supported_features=32)
        h.bus.async_listen = Mock(return_value=Mock())
        cfg = {**DEFAULTS, 'key': 'room', 'name': 'Room',
               'lights': [] if relay_only else [output],
               'relay_outputs': [output] if relay_only else [],
               'sources': [], 'rules': [], 'fade_in': 0, 'fade_out': 0,
               'hide_managed_lights': False, 'hide_managed_relays': False,
               'set_color_temperature': False, 'day_brightness': 85,
               'evening_brightness': 45, 'night_brightness': 15,
               'behaviors': [{'id': 'occupancy', 'name': 'Occupancy', 'type': 'motion',
                              'enabled': enabled, 'motion_entity': sensor,
                              'motion_mode': mode, 'motion_timeout': 0,
                              'motion_on_brightness': 0, 'motion_on_transition': -1,
                              'manual_hold_minutes': 0, 'lux_entity': ''}]}
        z = SmartZone(h, 'demo', cfg)
        z.async_get_last_state = AsyncMock(return_value=None)
        z.async_write_ha_state = Mock()
        registered = {}
        def subscribe(_hass, entities, action):
            for eid in entities:
                registered[eid] = action
            return Mock()
        async def service(domain, action, data, **kwargs):
            eid = data['entity_id']
            h.states[eid] = state('on' if action == 'turn_on' else 'off',
                                  brightness=round(data.get('brightness_pct', 45)*255/100),
                                  supported_color_modes=['brightness'], supported_features=32)
        h.services.async_call.side_effect = service
        with patch.object(LightEntity, 'async_added_to_hass', new=AsyncMock(), create=True), \
             patch('lightlayer_runtime_test.light.async_track_state_change_event', side_effect=subscribe), \
             patch('lightlayer_runtime_test.light.async_track_time_interval', return_value=Mock()):
            await z.async_added_to_hass()
        h.data[DOMAIN]['demo'] = [z]
        h.entry.data = {'managed_lights': [cfg]}
        self.addAsyncCleanup(self.cleanup, z)
        return h,z,sensor,output,registered

    async def cleanup(self,z):
        with patch.object(LightEntity, 'async_will_remove_from_hass', new=AsyncMock(), create=True):
            await z.async_will_remove_from_hass()
        await asyncio.gather(*(t for t in (z._active_task,z._motion_task) if t),return_exceptions=True)

    async def emit(self,h,sensor,registered,value):
        old=h.states[sensor]; new=state(value); h.states[sensor]=new
        event=SimpleNamespace(data={'entity_id':sensor,'old_state':old,'new_state':new})
        action=registered[sensor]
        if getattr(action,'_hass_callback',False):
            action(event)
        else:
            # Unmarked sync handlers are sent to a worker by HA. Fail here
            # before creating an unawaited coroutine in that worker.
            self.fail('Motion listener is not marked as an HA event-loop callback')

    async def test_registered_presence_handler_executes_real_output_sequence(self):
        h,z,sensor,output,registered=await self.setup_motion()
        h.services.async_call.assert_not_called()
        self.assertIn('motion_input_attached',[e['event'] for e in z._events])
        await self.emit(h,sensor,registered,'on')
        self.assertIsNotNone(z._active_task)
        await z._active_task
        self.assertTrue(z.is_on)
        self.assertEqual(h.services.async_call.await_args.args[1], 'turn_on')
        report=build_debug_report(h,h.entry,[z._settings])
        self.assertEqual(report['runtime'][0]['occupancy']['motion_sensor'],sensor)
        self.assertEqual(report['runtime'][0]['occupancy']['motion_state']['state'],'on')
        self.assertIn('motion_state_changed',[e['event'] for e in z._events])
        self.assertEqual(h.services.async_call.await_args.args[2]['brightness_pct'],z._schedule_values().brightness)
        await self.emit(h,sensor,registered,'off')
        await z._motion_task
        await z._active_task
        self.assertFalse(z.is_on)
        self.assertEqual(h.services.async_call.await_args.args[1], 'turn_off')

    async def test_registered_standard_motion_relay(self):
        h,z,sensor,output,registered=await self.setup_motion(mode='standard',relay_only=True)
        await self.emit(h,sensor,registered,'on')
        await z._active_task
        self.assertEqual(h.services.async_call.await_args.args[:2],('switch','turn_on'))
        await self.emit(h,sensor,registered,'off')
        await z._motion_task
        await z._active_task
        self.assertEqual(h.services.async_call.await_args.args[:2],('switch','turn_off'))

    async def test_disabled_motion_has_no_listener(self):
        h,z,sensor,output,registered=await self.setup_motion(enabled=False)
        self.assertNotIn(sensor,registered)
        h.services.async_call.assert_not_called()

    async def test_dispatch_failure_is_visible_in_admin_diagnostics(self):
        h,z,sensor,output,registered=await self.setup_motion()
        z._set_desired=Mock(side_effect=RuntimeError('test dispatch failure'))
        with self.assertRaisesRegex(RuntimeError,'test dispatch failure'):
            await self.emit(h,sensor,registered,'on')
        self.assertEqual(z._events[-1]['event'],'motion_dispatch_failed')
        self.assertIn('RuntimeError',z._events[-1]['traceback'])
        self.assertEqual(z._error,'test dispatch failure')
        h.services.async_call.assert_not_called()
