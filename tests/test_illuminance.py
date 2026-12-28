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

    def test_regulation_and_delayed_samples(self):
        from lightlayer_runtime_test.schedule import lux_adjustment, normalize_lux_control
        control=normalize_lux_control({'sensor':'sensor.garden','contribution':1000})
        previous=None
        def read(t,value,age=0,level=50):
            nonlocal previous
            self.sensor.state=str(value)
            self.sensor.last_reported=datetime.fromtimestamp(t-age)
            result,previous=lux_adjustment(control,self.sensor,t,previous,level)
            return result
        self.assertEqual(read(1000,0),55)
        self.assertIsNone(read(1010,900))
        self.assertIsNone(read(1070,900,age=65))
        self.assertIsNone(read(1080,900))
        self.assertEqual(read(1150,360),47)
        self.assertIsNone(read(1220,305))
        self.assertIsNone(read(1300,'unavailable'))
        self.assertIsNone(read(1400,0,age=200))
        self.assertEqual(read(1500,0,level=99),100)
        with self.assertRaises(ValueError):
            normalize_lux_control(dict(control,maximum=1))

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

    def test_entity_limits_fall_back_to_clock(self):
        settings = dict(self.settings, schedule_low='number.low', schedule_high='input_number.high')
        normalize_schedule(settings)
        self.hass.states['number.low'] = SimpleNamespace(state='30')
        self.sensor.state = '25'
        for high, expected in [('250', 'night'), ('unknown', 'day'), ('20', 'day'), ('200', 'night')]:
            self.hass.states['input_number.high'] = SimpleNamespace(state=high)
            self.assertEqual(resolve_schedule(settings, self.noon, hass=self.hass).category, expected)

    def test_motion_limit(self):
        from unittest.mock import Mock
        from lightlayer_runtime_test.behaviors import normalize_behaviors
        motion = dict(type='motion', name='Garden', motion_entity='binary_sensor.pir',
                      lux_entity='sensor.garden', lux_threshold='number.max')
        rule = normalize_behaviors([motion], self.settings)[0]
        zone = SmartZone(self.hass, 'demo', dict(self.settings, key='z', name='Garden', lights=['light.a']))
        zone._settings.update(rule)
        zone._set_desired = Mock()
        zone._record = Mock()
        event = SimpleNamespace(data=dict(old_state=SimpleNamespace(state='off'), new_state=SimpleNamespace(state='on')))
        self.sensor.state = '30'
        for limit in ['unknown', 'nan', '20']:
            self.hass.states['number.max'] = SimpleNamespace(state=limit)
            zone._process_motion_event(event)
            zone._set_desired.assert_not_called()
        self.hass.states['number.max'].state = '30'
        zone._process_motion_event(event)
        zone._set_desired.assert_called_once()

    def test_validation_and_shared(self):
        for invalid in [dict(schedule_low=200), dict(schedule_high=30), dict(schedule_margin=-1),
                        dict(schedule_low=True), dict(schedule_sensor='light.a')]:
            with self.assertRaises(ValueError):
                normalize_schedule({**self.settings, **invalid})
        profile = dict(name='Garden', settings=self.settings, targets=[])
        saved = normalize_shared_profiles([profile], [], DEFAULTS)[0]
        self.assertEqual(saved['settings']['schedule_sensor'], 'sensor.garden')
