"""Regression tests for software gestures without native double events."""
import asyncio
import unittest
from unittest.mock import Mock
from test_runtime import FakeHA, SmartZone, DEFAULTS, double_rule
from lightlayer_runtime_test.discovery import source_identity, gesture_source_key


def mqtt(action='toggle', device='sonoff'):
    return {'kind':'mqtt_device','device_id':device,'subtype':action}

class DoubleTapTests(unittest.IsolatedAsyncioTestCase):
    def zone(self, **kw):
        sources = [mqtt(), mqtt('on'), mqtt('off_l1'), mqtt('on_l1'),
                   mqtt('single_l1'), mqtt('double_l1'), mqtt('on_l2'),
                   mqtt('on_l1', 'another'), {'kind':'entity','entity_id':'binary_sensor.sonoff'}]
        # One explicit rule per endpoint; sibling events use the same family.
        by_family = {gesture_source_key(source): source for source in sources}
        rules = [double_rule(source, rule_id=f'double_{i}') for i, source in enumerate(by_family.values())]
        if 'rules' not in kw and kw.pop('detect_double_press', True) is False:
            rules = []
        zone=SmartZone(FakeHA(),'demo',{**DEFAULTS,'lights':['light.a'],'key':'z','name':'Test',
            'sources':sources,'rules':rules,'double_press_window_ms':300,**kw})
        zone._desired_on=True
        zone._set_desired=Mock()
        self.addCleanup(zone._cancel_pending_presses)
        return zone

    async def test_fast_sonoff_toggle_with_normal_debounce_250(self):
        z=self.zone();s=mqtt()
        z._receive_source(s,'toggle');await asyncio.sleep(.08);z._receive_source(s,'toggle')
        z._set_desired.assert_called_once_with(False,reason='physical',slow_off=True,transition=300.,hold_off=False)
        await asyncio.sleep(.31);self.assertEqual(z._set_desired.call_count,1)

    async def test_single_delayed_preserves_on_off_intent(self):
        z=self.zone();z._receive_source(mqtt('on'),'on')
        z._set_desired.assert_not_called();await asyncio.sleep(.33)
        z._set_desired.assert_called_once_with(True,reason='physical')

    async def test_paired_on_off(self):
        z=self.zone();z._receive_source(mqtt('off_l1'),'off_l1');await asyncio.sleep(.08)
        z._receive_source(mqtt('on_l1'),'on_l1')
        z._set_desired.assert_called_once_with(False,reason='physical',slow_off=True,transition=300.,hold_off=False)

    async def test_entity_follow_pair(self):
        z=self.zone(entity_behavior='follow');s={'kind':'entity','entity_id':'binary_sensor.sonoff'}
        z._receive_source(s,'off');await asyncio.sleep(.08);z._receive_source(s,'on')
        z._set_desired.assert_called_once_with(False,reason='physical',slow_off=True,transition=300.,hold_off=False)

    async def test_bounce_ignored(self):
        z=self.zone();s=mqtt();z._receive_source(s,'toggle');z._receive_source(s,'toggle')
        z._set_desired.assert_not_called();await asyncio.sleep(.33)
        z._set_desired.assert_called_once_with(False,reason='physical')
        self.assertTrue(any(x['event']=='duplicate_suppressed' for x in z._events))

    async def test_native_double_replaces_pending_single(self):
        z=self.zone();z._receive_source(mqtt('single_l1'),'single_l1');await asyncio.sleep(.08)
        z._receive_source(mqtt('double_l1'),'double_l1');await asyncio.sleep(.31)
        z._set_desired.assert_called_once_with(False,reason='physical',slow_off=True,transition=300.,hold_off=False)

    async def test_distinct_channel_and_device(self):
        z=self.zone();z._receive_source(mqtt('off_l1'),'off_l1');z._receive_source(mqtt('on_l2'),'on_l2')
        z._receive_source(mqtt('on_l1','another'),'on_l1')
        self.assertEqual(len(z._pending_presses),3);z._set_desired.assert_not_called()
        self.assertNotEqual(gesture_source_key(mqtt('on_top')),gesture_source_key(mqtt('off_bottom')))
        self.assertNotEqual(gesture_source_key({'kind':'z2m_action','topic':'a','subtype':'on'}),gesture_source_key({'kind':'z2m_action','topic':'b','subtype':'off'}))

    async def test_explicit_double_rule_wins_over_any(self):
        s=mqtt();sig=source_identity(s)
        def rule(gesture):return {'id':gesture,'enabled':True,'trigger':{'type':'input','source':sig,'gesture':gesture}}
        z=self.zone(double_action='ignore',rules=[rule('any'),rule('double')]);z._fire_rule=Mock(return_value=True)
        z._receive_source(s,'toggle');await asyncio.sleep(.08);z._receive_source(s,'toggle')
        z._fire_rule.assert_called_once_with(rule('double'),reason='physical')

    async def test_detection_disabled_immediate(self):
        z=self.zone(detect_double_press=False);z._receive_source(mqtt(),'toggle')
        z._set_desired.assert_called_once_with(False,reason='physical')

    async def test_expired_window_two_singles(self):
        z=self.zone();s=mqtt();z._receive_source(s,'toggle');await asyncio.sleep(.33)
        z._receive_source(s,'toggle');await asyncio.sleep(.33)
        self.assertEqual(z._set_desired.call_count,2)
        self.assertFalse(any(x['event']=='double_press_detected' for x in z._events))

    async def test_shared_rule_preserves_native_routing(self):
        s=mqtt();sig=source_identity(s);r={'id':'double','enabled':True,'trigger':{'type':'input','source':sig,'gesture':'double'}}
        z=self.zone(rules=[r],_rule_only_sources=[sig]);z._fire_rule=Mock(return_value=True)
        z._receive_source(s,'toggle');self.assertFalse(z._pending_presses);z._fire_rule.assert_not_called()
