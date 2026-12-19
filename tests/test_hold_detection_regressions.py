"""Compound hold names and repeated hold messages must not hide a verified pair."""
import unittest
from test_runtime import FakeHA
from lightlayer_runtime_test.control_capabilities import capability_report, control_matches
from lightlayer_runtime_test.rules import normalize_rules
from lightlayer_runtime_test.discovery import source_identity

def mqtt(action,device='d'):
    return {'kind':'mqtt_device','device_id':device,'subtype':action}

def sample(action,at,device='d'):
    return {'input':mqtt(action,device),'action':action,'phase':'hold','at':at}

class HoldDetectionRegressions(unittest.TestCase):
    def test_long_press_and_release_are_same_channel(self):
        base=mqtt('toggle_l1')
        self.assertTrue(control_matches(base,mqtt('long_press_l1')))
        self.assertTrue(control_matches(mqtt('long_press_l1'),mqtt('long_release_l1')))
        self.assertFalse(control_matches(base,mqtt('long_press_l2')))
        self.assertFalse(control_matches(base,mqtt('long_press_l1','other')))
        self.assertFalse(control_matches(base,mqtt('emergency_press_l1')))
        r=capability_report(base,[sample('long_press_l1',1),sample('long_release_l1',3)],{'hold'},[])
        self.assertEqual(r['capabilities']['hold'],'detected')
        self.assertEqual(r['capabilities']['release'],'detected')
        self.assertTrue(r['smart_hold'])
        start,release=r['hold_source'],r['release_source']
        rule={'id':'h','trigger':{'type':'input','source':source_identity(start),'gesture':'long'},'action':{'type':'smart_hold','release_source':source_identity(release)}}
        self.assertEqual(normalize_rules([rule],[base,start,release],[])[0]['action']['type'],'smart_hold')

    def test_repeat_before_release_does_not_replace_start_time(self):
        r=capability_report(mqtt('toggle_l1'),[sample('hold_l1',1),sample('hold_l1',2),sample('hold_l1',2.99),sample('release_l1',3)],{'hold'},[])
        self.assertTrue(r['smart_hold'])
        # A press emitted at effectively the same instant as release is not a
        # usable native hold start. Nor is a release from another channel.
        r=capability_report(mqtt('toggle_l1'),[sample('hold_l1',2.99),sample('release_l1',3)],{'hold'},[])
        self.assertFalse(r['smart_hold'])
        r=capability_report(mqtt('toggle_l1'),[sample('hold_l1',1),sample('release_l2',3)],{'hold'},[])
        self.assertFalse(r['smart_hold'])

class RepeatingStepRegressions(unittest.IsolatedAsyncioTestCase):
    async def test_step_repeats_keep_direction_until_matching_release(self):
        from test_runtime import SmartZone, DEFAULTS
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        start,release,other=mqtt('long_press_l1'),mqtt('long_release_l1'),mqtt('long_release_l2')
        h=FakeHA()
        h.states['light.a']=SimpleNamespace(state='on',attributes={'supported_color_modes':['brightness']})
        sources=[start,release,other]
        r={'id':'r','name':'Dim','trigger':{'type':'input','source':source_identity(start),'gesture':'long'},'when':{},'action':{'type':'brightness_step','step_pct':5,'direction':'alternate'}}
        z=SmartZone(h,'demo',{**DEFAULTS,'key':'a','name':'A','lights':['light.a'],'sources':sources,'rules':normalize_rules([r],sources,[]),'debounce_ms':0})
        z._desired_on=True;z._brightness_pct=50;z._accept_inputs_after=0;z._apply_outputs=AsyncMock()
        for expected in [45,40]:
            z._receive_source(start,'long_press_l1')
            self.assertEqual(z._brightness_pct,expected)
        z._receive_source(other,'long_release_l2')
        z._receive_source(start,'long_press_l1')
        self.assertEqual(z._brightness_pct,35)
        z._receive_source(release,'long_release_l1')
        for expected in [40,45]:
            z._receive_source(start,'long_press_l1')
            self.assertEqual(z._brightness_pct,expected)
        z._receive_source(release,'long_release_l1')
        z._brightness_pct=3
        z._receive_source(start,'long_press_l1')
        self.assertEqual(z._brightness_pct,1)
        z._receive_source(start,'long_press_l1')
        self.assertEqual(z._brightness_pct,1)
        z._receive_source(release,'long_release_l1')
        z._receive_source(start,'long_press_l1')
        self.assertEqual(z._brightness_pct,6)

    async def test_hold_timeout_allows_next_press_if_release_was_lost(self):
        from test_runtime import SmartZone, DEFAULTS
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, patch
        start,release=mqtt('hold_l1'),mqtt('release_l1')
        h=FakeHA();h.states['light.a']=SimpleNamespace(state='on',attributes={'supported_color_modes':['brightness']})
        sources=[start,release]
        r={'id':'r','name':'Dim','trigger':{'type':'input','source':source_identity(start),'gesture':'long'},'when':{},'action':{'type':'brightness_step','step_pct':5,'direction':'alternate'}}
        z=SmartZone(h,'demo',{**DEFAULTS,'key':'a','name':'A','lights':['light.a'],'sources':sources,'rules':normalize_rules([r],sources,[]),'debounce_ms':0})
        z._desired_on=True;z._brightness_pct=50;z._apply_outputs=AsyncMock()
        z._receive_source(start,'hold_l1')
        # Simulate the quiet interval without depending on wall-clock sleep.
        z._step_hold_sessions['r']['last']-=4
        z._receive_source(start,'hold_l1')
        self.assertEqual(z._brightness_pct,50)
