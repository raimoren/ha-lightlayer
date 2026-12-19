"""Regression: press and release of a momentary button are one activation."""
import asyncio
import unittest
from unittest.mock import Mock
from test_runtime import FakeHA, SmartZone, DEFAULTS
from test_timed_when import rule
from lightlayer_runtime_test.panel_api import _normalized_zone
from lightlayer_runtime_test.discovery import source_identity

class MomentaryTests(unittest.IsolatedAsyncioTestCase):
    def zone(self, edge='on', **kw):
        source={'kind':'entity','entity_id':'binary_sensor.wall_button','press_edge':edge}
        r=rule(source, action='off');r['action']={'type':'off','transition':60};r['when']={'light_state':'on'}
        cfg=_normalized_zone({**DEFAULTS,'name':'Office','lights':['light.office_lamp'],'sources':[source],'rules':[r], 'double_press_window_ms':300, **kw}, 'z')
        self.assertEqual(cfg['sources'][0]['press_edge'],edge)
        z=SmartZone(FakeHA(),'demo',cfg)
        z._set_desired=Mock(side_effect=lambda on,**kwargs:setattr(z,'_desired_on',on))
        self.addCleanup(z._cancel_pending_presses)
        return z, source

    async def pulse(self,z,s,hold=.10):
        active=s['press_edge']; inactive='off' if active=='on' else 'on'
        z._receive_source(s,active); await asyncio.sleep(hold); z._receive_source(s,inactive)

    async def test_report_single_double_and_recovery(self):
        z,s=self.zone();z._desired_on=False
        z._record=Mock(wraps=z._record)
        await self.pulse(z,s,.2);await asyncio.sleep(.13)
        self.assertTrue(z._desired_on);self.assertEqual(z._set_desired.call_count,1)
        await self.pulse(z,s);await asyncio.sleep(.06);await self.pulse(z,s);await asyncio.sleep(.32)
        self.assertFalse(z._desired_on);self.assertEqual(z._set_desired.call_count,2)
        await self.pulse(z,s,.19);await asyncio.sleep(.14)
        self.assertTrue(z._desired_on);self.assertEqual(z._set_desired.call_count,3)
        self.assertEqual(sum(c.args[0]=='double_press_detected' for c in z._record.call_args_list),1)
        self.assertEqual(sum(c.args[0]=='input_release_ignored' for c in z._record.call_args_list),4)

    async def test_active_low(self):
        z,s=self.zone('off');z._desired_on=False;await self.pulse(z,s);await asyncio.sleep(.23)
        self.assertTrue(z._desired_on);self.assertEqual(z._set_desired.call_count,1)

    async def test_legacy_both_edges(self):
        z,s=self.zone('both');z._desired_on=True
        z._receive_source(s,'on');await asyncio.sleep(.08);z._receive_source(s,'off')
        self.assertFalse(z._desired_on);self.assertEqual(z._set_desired.call_count,1)

    async def test_release_does_not_cancel_sleep(self):
        z,s=self.zone();z._desired_on=True
        z._receive_source(s,'off');self.assertEqual(z._set_desired.call_count,0)
        self.assertFalse(z._pending_presses)

    def test_validate_edge_and_stable_identity(self):
        z,s=self.zone();self.assertEqual(source_identity(s),source_identity({k:v for k,v in s.items() if k!='press_edge'}))
        s['press_edge']='invalid'
        with self.assertRaises(ValueError):_normalized_zone({**DEFAULTS,'name':'Bad','lights':['light.a'],'sources':[s]},'z')
