"""Successive relative brightness actions and hold sessions alternate independently."""
import unittest
from test_hold_capabilities import HoldRuntimeTests, REMOTE, mqtt
from lightlayer_runtime_test.discovery import source_identity
from lightlayer_runtime_test.rules import normalize_rules
from types import SimpleNamespace
import asyncio


class AlternatingBrightnessTests(unittest.IsolatedAsyncioTestCase):
    def setup_step(self, **action):
        z = HoldRuntimeTests().setup_zone(True)
        r = {'id':'step', 'name':'Step', 'trigger':{'type':'input','source':source_identity(REMOTE),'gesture':'long'},
             'when':{}, 'action':{'type':'brightness_step','step_pct':20, **action}}
        z._rules = normalize_rules([r], [REMOTE], [])
        return z, z._rules[0]

    async def test_step_alternates_and_keeps_fixed_legacy_rules(self):
        z, r = self.setup_step(direction='alternate')
        for expected in [30, 50, 30, 50]:
            z._receive_source(REMOTE,'long_press')
            self.assertEqual(z._brightness_pct, expected)
        for action, expected in [({'step_pct':-7},43), ({'step_pct':5},48),
                                 ({'direction':'decrease','step_pct':2},46),
                                 ({'direction':'increase','step_pct':2},48)]:
            z._rules[0]['action']={'type':'brightness_step', **action}
            z._receive_source(REMOTE,'long_press')
            self.assertEqual(z._brightness_pct, expected)

    async def test_boundaries_and_skips_do_not_waste_next_direction(self):
        z, r = self.setup_step(direction='alternate')
        z._brightness_pct=1
        z._desired_on=False
        self.assertFalse(z._fire_rule(r,reason='physical'))
        z._desired_on=True
        for expected in [21, 1, 21]:
            self.assertTrue(z._fire_rule(r,reason='physical'))
            self.assertEqual(z._brightness_pct,expected)
        # Repeated rejected IF conditions must not consume the next direction.
        r['when']['light_state']='off'
        self.assertFalse(z._fire_rule(r,reason='physical'))
        r['when']['light_state']='any'
        z._fire_rule(r,reason='physical')
        self.assertEqual(z._brightness_pct,1)

    async def test_rules_and_lights_have_independent_direction(self):
        z,r = self.setup_step(direction='alternate')
        other = {**r,'id':'other'}
        z2,r2 = self.setup_step(direction='alternate')
        for obj,rule,expected in [(z,r,30),(z,other,10),(z2,r2,30),(z,r,30)]:
            obj._fire_rule(rule,reason='physical')
            self.assertEqual(obj._brightness_pct,expected)

    async def test_smart_hold_alternates_only_on_new_hold(self):
        z = HoldRuntimeTests().setup_zone(True)
        z._rules[0]['action']['direction']='alternate'
        z._receive_source(REMOTE,'long_press')
        await asyncio.sleep(.45)
        first=z._brightness_pct
        self.assertLess(first,50)
        z._receive_source(REMOTE,'long_press')
        self.assertEqual(z._hold_dim['direction'],-1)
        z._receive_source(REMOTE,'long_release')
        await asyncio.sleep(.45)
        self.assertEqual(z._brightness_pct,first)
        z._receive_source(REMOTE,'long_press')
        self.assertEqual(z._hold_dim['direction'],1)
        await asyncio.sleep(.45)
        self.assertGreater(z._brightness_pct,first)
        z._receive_source(REMOTE,'long_release')
        z._receive_source(REMOTE,'long_press')
        self.assertEqual(z._hold_dim['direction'],-1)
        z._receive_source(REMOTE,'long_release')

    async def test_normalization_accepts_modes_and_rejects_invalid(self):
        z,r = self.setup_step(direction='alternate')
        self.assertEqual(r['action']['direction'],'alternate')
        with self.assertRaises(ValueError):
            normalize_rules([{**r,'action':{**r['action'],'direction':'sideways'}}],[REMOTE],[])
        normalized = normalize_rules([{**r,'targets':['a']}],[REMOTE],['a'],local=False)
        self.assertEqual(normalized[0]['action']['direction'],'alternate')
        z=HoldRuntimeTests().setup_zone(True)
        r=z._rules[0]
        r['action']['direction']='alternate'
        self.assertEqual(normalize_rules([r],[REMOTE],[])[0]['action']['direction'],'alternate')
