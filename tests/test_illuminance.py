"""Illuminance schedules use live HA state, even in the same clock minute."""
from datetime import datetime
from types import SimpleNamespace
import unittest

from test_runtime import DEFAULTS, FakeHA, SmartZone
from lightlayer_runtime_test.schedule import normalize_schedule, resolve_schedule
from lightlayer_runtime_test.shared_model import normalize_shared_profiles


class LuxTests(unittest.TestCase):
    def setUp(self):
        self.hass = FakeHA()
        self.sensor = SimpleNamespace(state='0', attributes={'device_class': 'illuminance'})
        self.hass.states['sensor.garden'] = self.sensor
        self.settings = dict(DEFAULTS, schedule_mode='illuminance', schedule_sensor='sensor.garden')
        self.noon = datetime(2026, 12, 26, 12)

    def test_initial_and_loss(self):
        for value, expected in [('19', 'night'), ('20', 'evening'), ('200', 'evening'),
                                ('201', 'day'), ('unknown', 'day'), ('unavailable', 'day'),
                                ('nan', 'day'), ('-1', 'day'), ('1', 'night')]:
            self.sensor.state = value
            self.assertEqual(resolve_schedule(self.settings, self.noon, hass=self.hass).category, expected)
        self.sensor.attributes.clear()
        self.assertEqual(resolve_schedule(self.settings, self.noon, hass=self.hass).category, 'day')

    def test_hysteresis_and_recovery(self):
        zone = SmartZone(self.hass, 'demo', dict(self.settings, key='z', name='Garden', lights=['light.a']))
        for value, expected in [(10,'night'), (24,'night'), (26,'evening'), (16,'evening'),
                                (203,'evening'), (206,'day'), (196,'day'), (14,'night')]:
            self.sensor.state = str(value)
            self.assertEqual(zone._current_profile(), expected)
        self.sensor.state = 'unknown'
        zone._current_profile()
        self.sensor.state = '21'
        self.assertEqual(zone._current_profile(), 'evening')

    def test_validation_and_shared(self):
        for invalid in [dict(schedule_low=200), dict(schedule_high=30), dict(schedule_margin=-1),
                        dict(schedule_low=True), dict(schedule_sensor='light.a')]:
            with self.assertRaises(ValueError):
                normalize_schedule({**self.settings, **invalid})
        profile = dict(name='Garden', settings=self.settings, targets=[])
        saved = normalize_shared_profiles([profile], [], DEFAULTS)[0]
        self.assertEqual(saved['settings']['schedule_sensor'], 'sensor.garden')
