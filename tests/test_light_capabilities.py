"""Capability discovery: strictly read only, no vendor assumptions."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from test_runtime import FakeHA
from lightlayer_runtime_test.light_capabilities import describe_light, kelvin_bounds, runtime_capabilities
from lightlayer_runtime_test.panel_api import ws_light_capabilities


def state(value='off', **attrs):
    return SimpleNamespace(state=value, attributes=attrs)


class CapabilityTests(unittest.TestCase):
    def test_snapshot_comparison_respects_missing_attributes_and_tolerances(self):
        from lightlayer_runtime_test.panel_api import _profile_comparison
        from test_runtime import DEFAULTS
        plan = dict(action='on', brightness=50, kelvin=3000)
        for actual, expected in [(None, 'unavailable'), (state('on'), 'unknown'),
                (state('on', brightness=128, color_temp_kelvin=3000), 'matches'),
                (state('on', brightness=250, color_temp_kelvin=3000), 'different')]:
            self.assertEqual(_profile_comparison(actual, plan, DEFAULTS), expected)


    def test_command_bounds_for_mixed_and_invalid_metadata(self):
        for low, high, expected in [(2200, 6500, (2200, 6500)), (None, 4500, (1800, 4500)),
                                    (5000, 2300, (1800, 10000)), ('bad', False, (1800, 10000))]:
            bulb = state(supported_color_modes=['color_temp'], min_color_temp_kelvin=low,
                         max_color_temp_kelvin=high)
            self.assertEqual(kelvin_bounds(bulb), expected)

    def test_onoff_is_not_dimmable_even_with_stale_brightness(self):
        p = describe_light(state(supported_color_modes=['onoff'], brightness=200, supported_features=0))
        self.assertTrue(p['on_off'])
        self.assertFalse(p['brightness'])
        self.assertFalse(p['color_temperature'])
        self.assertFalse(p['native_transition'])
        self.assertEqual(p['brightness_source'], 'advertised')

    def test_brightness_rgb_and_white_modes_are_distinct(self):
        for mode, rgb, white, temp in [
            ('brightness', False, False, False),
            ('rgb', True, False, False),
            ('rgbw', True, True, False),
            ('rgbww', True, True, False),
            ('white', False, True, False),
            ('color_temp', False, False, True),
        ]:
            with self.subTest(mode=mode):
                p = describe_light(state(supported_color_modes=[mode], supported_features=4))
                self.assertTrue(p['brightness'])
                self.assertEqual((p['rgb_color'], p['white_channel'], p['color_temperature']), (rgb, white, temp))
                self.assertTrue(p['effects'])
                self.assertFalse(p['native_transition'])

    def test_supported_transition_independent_of_color_or_dim(self):
        p = describe_light(state(supported_color_modes=['onoff'], supported_features=32))
        self.assertTrue(p['native_transition'])
        self.assertFalse(p['effects'])
        self.assertFalse(p['brightness'])

    def test_temperature_limits_validated_and_not_inferred_from_rgb(self):
        p = describe_light(state(supported_color_modes=['color_temp', 'rgb'], min_color_temp_kelvin=2200, max_color_temp_kelvin=6500))
        self.assertEqual((p['min_color_temp_kelvin'], p['max_color_temp_kelvin']), (2200, 6500))
        p = describe_light(state(supported_color_modes=['color_temp'], min_color_temp_kelvin=6500, max_color_temp_kelvin=2200))
        self.assertIsNone(p['min_color_temp_kelvin'])
        self.assertIsNone(p['max_color_temp_kelvin'])
        p = describe_light(state(supported_color_modes=['rgb'], min_color_temp_kelvin=2200, max_color_temp_kelvin=6500))
        self.assertIsNone(p['min_color_temp_kelvin'])
        self.assertIsNone(p['max_color_temp_kelvin'])

    def test_unknown_unavailable_and_invalid_metadata(self):
        for st in (None, state('unavailable'), state('unknown', supported_color_modes=['unknown']),
                   state('unavailable', supported_color_modes='rgb', supported_features=-1),
                   state(supported_color_modes=[None, {}, 'unknown'], supported_features=True, brightness=True)):
            with self.subTest(st=st):
                p = describe_light(st)
                self.assertIsNone(p['brightness'])
                self.assertIsNone(p['native_transition'])
                self.assertIsNone(p['effects'])
                self.assertIsNone(p['color_temperature'])
                self.assertEqual(runtime_capabilities(st), (False, False, False))

    def test_unavailable_metadata_is_not_erased_and_refresh_is_read_only(self):
        st = state('unavailable', supported_color_modes=['color_temp'], supported_features=32)
        p = describe_light(st)
        self.assertFalse(p['available'])
        self.assertTrue(p['color_temperature'])
        st.state = 'off'
        st.attributes['supported_color_modes'] = ['brightness']
        updated = describe_light(st)
        self.assertTrue(updated['available'])
        self.assertFalse(updated['color_temperature'])
        self.assertTrue(p['color_temperature'])

    def test_brightness_fallback_is_distinguished_from_advertised(self):
        p = describe_light(state(brightness=80))
        self.assertTrue(p['brightness'])
        self.assertEqual(p['brightness_source'], 'reported_value')
        self.assertIsNone(p['color_temperature'])
        self.assertEqual(runtime_capabilities(state(brightness=80)), (True, False, False))


class CapabilityAPITests(unittest.IsolatedAsyncioTestCase):
    async def test_admin_read_only_multiple_outputs_and_live_refresh(self):
        h = FakeHA()
        h.states['light.a'] = state(supported_color_modes=['rgb'], supported_features=4)
        h.states['light.b'] = state('unavailable')
        conn = Mock()
        with patch('homeassistant.helpers.entity_registry.async_get') as reg:
            reg.return_value.async_get.return_value = None
            msg = {'id': 42, 'entity_ids': ['light.a', 'light.b']}
            await ws_light_capabilities(h, conn, msg)
            result = conn.send_result.call_args.args[1]['lights']
            self.assertTrue(result['light.a']['rgb_color'])
            self.assertIsNone(result['light.b']['brightness'])
            h.states['light.b'] = state(supported_color_modes=['color_temp'])
            await ws_light_capabilities(h, conn, msg)
            updated = conn.send_result.call_args.args[1]['lights']
            self.assertTrue(updated['light.b']['color_temperature'])
        h.services.async_call.assert_not_called()

    async def test_reject_generated_and_non_light_ids(self):
        h = FakeHA()
        conn = Mock()
        with patch('homeassistant.helpers.entity_registry.async_get') as reg:
            reg.return_value.async_get.return_value = SimpleNamespace(platform='lightlayer')
            for ids in (['light.virtual'], ['switch.b'], ['light.a', 'light.a'], []):
                await ws_light_capabilities(h, conn, {'id': 42, 'entity_ids': ids})
                self.assertEqual(conn.send_error.call_args.args[1], 'invalid_targets')
        conn.send_result.assert_not_called()
        h.services.async_call.assert_not_called()

    async def test_saved_profile_walkthrough_and_overrides(self):
        from lightlayer_runtime_test.panel_api import ws_guided_profiles, _normalized_zone
        from test_lighting_schemes import zone
        from test_runtime import SmartZone
        h = FakeHA()
        h.states['light.room'] = state(supported_color_modes=['color_temp'], supported_features=32,
                                       min_color_temp_kelvin=2700, max_color_temp_kelvin=5000)
        h.states['light.extra'] = state(supported_color_modes=['onoff'])
        tuning = {'light.room': {'cap_transition': False, 'cap_brightness': False},
                  'light.extra': {'cap_brightness': True, 'cap_temperature': False}}
        raw = zone(lights=list(tuning), per_light=tuning, night_kelvin=2200)
        saved = _normalized_zone(raw, 'room')
        self.assertEqual(saved['per_light'], tuning)
        z = SmartZone(h, 'demo', saved)
        self.assertEqual(z._capabilities('light.room'), (False, True, False))
        self.assertEqual(z._capabilities('light.extra'), (True, False, False))
        h.entry.data = {'managed_lights':[saved]}
        conn = Mock()
        await ws_guided_profiles(h, conn, {'id':1,'entry_id':'demo','light_key':'room'})
        conn.send_error.assert_not_called()
        result = conn.send_result.call_args.args[1]
        self.assertTrue(result['dry_run'])
        self.assertEqual([s['period'] for s in result['steps']], ['day','evening','night','off'])
        night = {c['entity']: c for c in result['steps'][2]['commands']}
        self.assertEqual(night['light.room']['comparison'], 'different')
        self.assertTrue(all(c['comparison']=='matches' for c in result['steps'][3]['commands']))
        h.services.async_call.assert_not_called()
        self.assertEqual(night['light.room']['kelvin'], 2700)
        self.assertIsNone(night['light.room']['brightness'])
        self.assertIsNone(night['light.extra']['kelvin'])
        self.assertEqual(night['light.extra']['brightness'], saved['night_brightness'])
        self.assertTrue(all(c['action']=='off' for c in result['steps'][3]['commands']))
        await ws_guided_profiles(h, conn, {'id':2,'entry_id':'demo','light_key':'absent'})
        conn.send_error.assert_called_once()
        h.services.async_call.assert_not_called()
        for bad in [1, 'false', None, {}]:
            with self.assertRaises(ValueError):
                _normalized_zone(zone(per_light={'light.room':{'cap_transition':bad}}), 'room')
