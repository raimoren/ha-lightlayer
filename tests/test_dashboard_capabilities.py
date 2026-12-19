"""Generated lights must advertise capabilities that actually exist on their outputs."""
import types
import unittest
from test_runtime import FakeHA, SmartZone, DEFAULTS, Mode, Feature


def state(value='on', **attrs):
    return types.SimpleNamespace(state=value, attributes=attrs)

class DashboardCapabilitiesTests(unittest.TestCase):
    def make(self, targets, **extra):
        h=FakeHA(); h.states.update(targets)
        z=SmartZone(h,'demo',{**DEFAULTS,'key':'example','name':'Example','lights':list(targets),**extra})
        z._desired_on=True
        return h,z

    def test_onoff_light_does_not_advertise_dimming_or_kelvin(self):
        _,z=self.make({'light.a':state(supported_color_modes=['onoff'],brightness=None)})
        self.assertEqual(z.supported_color_modes,{Mode.ONOFF})
        self.assertEqual(z.color_mode,Mode.ONOFF)
        self.assertEqual(z.supported_features,Feature(0))
        self.assertIsNone(z.brightness)
        self.assertIsNone(z.color_temp_kelvin)
        self.assertFalse(z._capabilities('light.a')[0])

    def test_rgb_only_is_brightness_not_fake_color_temperature(self):
        _,z=self.make({'light.a':state(supported_color_modes=['rgb'],brightness=128)})
        self.assertEqual(z.supported_color_modes,{Mode.BRIGHTNESS})
        self.assertEqual(z.color_mode,Mode.BRIGHTNESS)
        self.assertIsNone(z.color_temp_kelvin)
        self.assertIsNotNone(z.brightness)

    def test_mixed_outputs_use_real_capabilities(self):
        _,z=self.make({'light.a':state(supported_color_modes=['onoff']), 'light.b':state(supported_color_modes=['color_temp'],brightness=128)})
        self.assertEqual(z.supported_color_modes,{Mode.COLOR_TEMP})
        self.assertEqual(z.color_mode,Mode.COLOR_TEMP)
        self.assertIsNotNone(z.color_temp_kelvin)
        self.assertTrue(z.supported_features & Feature.TRANSITION)

    def test_color_temperature_disabled_respects_configuration(self):
        _,z=self.make({'light.a':state(supported_color_modes=['color_temp'])},set_color_temperature=False)
        self.assertEqual(z.supported_color_modes,{Mode.BRIGHTNESS})
        self.assertIsNone(z.color_temp_kelvin)

    def test_capabilities_learned_after_startup(self):
        h,z=self.make({'light.a':state('unavailable')})
        self.assertEqual(z.supported_color_modes,{Mode.COLOR_TEMP})
        h.states['light.a']=state('off',supported_color_modes=['brightness'])
        self.assertEqual(z.supported_color_modes,{Mode.BRIGHTNESS})

    def test_unknown_or_null_brightness_is_not_capability(self):
        _,z=self.make({'light.a':state(supported_color_modes=['unknown'],brightness=None)})
        self.assertFalse(z._capabilities('light.a')[0])

    def test_relay_only_has_no_dimming(self):
        _,z=self.make({},relay_outputs=['switch.a'])
        self.assertEqual(z.supported_color_modes,{Mode.ONOFF})
        self.assertIsNone(z.brightness)
