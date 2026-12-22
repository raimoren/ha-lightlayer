"""Full-range state-dependent hold behavior starts dim and reaches OFF."""
import asyncio
import unittest
from test_hold_capabilities import HoldRuntimeTests, REMOTE
from lightlayer_runtime_test.rules import normalize_rules
from lightlayer_runtime_test.discovery import source_identity


class FullRangeHoldTests(unittest.IsolatedAsyncioTestCase):
    def zone(self,on):
        zone=HoldRuntimeTests().setup_zone(on)
        # Custom minimum is deliberately retained; full-range must ignore it.
        zone._rules[0]['action'].update(direction='state_full_range',minimum_pct=15,off_at_minimum=False)
        zone._rules=normalize_rules(zone._rules,[REMOTE],[])
        return zone

    async def test_off_starts_at_one_and_brightens_release_stops(self):
        z=self.zone(False)
        z._receive_source(REMOTE,'long_press')
        self.assertTrue(z._desired_on)
        self.assertEqual(z._brightness_pct,1)
        await asyncio.sleep(.45)
        self.assertGreater(z._brightness_pct,1)
        z._receive_source(REMOTE,'long_release')
        val=z._brightness_pct
        await asyncio.sleep(.45)
        self.assertEqual(z._brightness_pct,val)
        z._receive_source(REMOTE,'long_press')
        self.assertEqual(z._hold_dim['direction'],-1)
        self.assertEqual(z._brightness_pct,val)
        z._receive_source(REMOTE,'long_release')

    async def test_on_reaches_lowest_nonzero_then_turns_off_without_restarting(self):
        z=self.zone(True)
        z._brightness_pct=12
        z._receive_source(REMOTE,'long_press')
        await asyncio.sleep(.45)
        self.assertTrue(z._desired_on)
        self.assertEqual(z._brightness_pct,1)
        await asyncio.sleep(.45)
        self.assertFalse(z._desired_on)
        self.assertIsNone(z._hold_dim)
        z._receive_source(REMOTE,'long_press')
        self.assertFalse(z._desired_on)
        z._receive_source(REMOTE,'long_release')
        z._receive_source(REMOTE,'long_press')
        self.assertTrue(z._desired_on)
        self.assertEqual(z._brightness_pct,1)
        z._receive_source(REMOTE,'long_release')

    async def test_release_at_minimum_prevents_off(self):
        z=self.zone(True)
        z._brightness_pct=12
        z._receive_source(REMOTE,'long_press')
        await asyncio.sleep(.45)
        z._receive_source(REMOTE,'long_release')
        await asyncio.sleep(.45)
        self.assertTrue(z._desired_on)
        self.assertEqual(z._brightness_pct,1)

    async def test_release_or_pause_before_step_completion_keeps_requested_brightness(self):
        from unittest.mock import Mock, patch
        for operation in ('release', 'pause'):
            with self.subTest(operation=operation):
                z = self.zone(True)
                z._brightness_pct = 12
                callbacks = []
                async def complete_step(*args):
                    # Queue the release after the service returns but before
                    # asyncio invokes the output task's done callback.
                    loop = asyncio.get_running_loop()
                    if operation == 'release':
                        loop.call_soon(z._receive_source, REMOTE, 'long_release')
                    else:
                        loop.call_soon(z.set_management_enabled, False)
                z._apply_outputs = complete_step
                with patch('lightlayer_runtime_test.light.async_call_later',
                           side_effect=lambda h, delay, cb: callbacks.append(cb) or Mock()):
                    z._receive_source(REMOTE, 'long_press')
                    callbacks[0](None)
                    self.assertEqual(z._brightness_pct, 1)
                    await z._active_task
                    callbacks[1](None)
                self.assertIsNone(z._hold_dim)
                self.assertTrue(z._desired_on)
                self.assertEqual(z._brightness_pct, 1)

    async def test_custom_values_remain_available(self):
        z=self.zone(False)
        r=z._rules[0]
        self.assertEqual(r['action']['minimum_pct'],15)
        self.assertFalse(r['action']['off_at_minimum'])
        r['action']['direction']='state'
        z._receive_source(REMOTE,'long_press')
        self.assertEqual(z._brightness_pct,15)
        z._receive_source(REMOTE,'long_release')

    async def test_native_mqtt_channel_hold_and_release(self):
        from test_hold_capabilities import mqtt
        from test_runtime import FakeHA, SmartZone, DEFAULTS
        from types import SimpleNamespace
        from unittest.mock import AsyncMock

        start, release = mqtt('hold_l1'), mqtt('release_l1')
        h=FakeHA()
        h.states['light.a']=SimpleNamespace(state='off',attributes={'supported_color_modes':['brightness']})
        rule={'id':'h','name':'Full range','trigger':{'type':'input','source':source_identity(start),'gesture':'long'},'when':{},
              'action':{'type':'smart_hold','direction':'state_full_range','release_source':source_identity(release),'duration_seconds':2,'minimum_pct':5,'off_at_minimum':True}}
        z=SmartZone(h,'demo',{**DEFAULTS,'key':'a','name':'A','lights':['light.a'],'sources':[start,release],'rules':normalize_rules([rule],[start,release],[])})
        z._desired_on=False;z._accept_inputs_after=0;z._apply_outputs=AsyncMock()
        z._receive_source(start,'hold_l1')
        self.assertTrue(z._desired_on)
        self.assertEqual(z._brightness_pct,1)
        await asyncio.sleep(.45)
        self.assertGreater(z._brightness_pct,1)
        z._receive_source(release,'release_l1')
        value=z._brightness_pct
        await asyncio.sleep(.45)
        self.assertEqual(z._brightness_pct,value)
        z._receive_source(start,'hold_l1')
        self.assertEqual(z._hold_dim['direction'],-1)
        z._receive_source(release,'release_l1')
