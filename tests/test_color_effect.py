"""No animation can own the next user command."""
import asyncio
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch, Mock

from test_runtime import FakeHA, SmartZone, DEFAULTS
from lightlayer_runtime_test.rules import normalize_linked_action, validate_action_references
from lightlayer_runtime_test.rule_actions import _execute
from lightlayer_runtime_test import color_effect


class Effects(IsolatedAsyncioTestCase):
    def setUp(self):
        h=self.h=FakeHA()
        z=self.z=SmartZone(h,'demo',dict(DEFAULTS,key='one',name='Desk',lights=['light.rgb','light.white'],
                                        verify_outputs=False,fade_out=0,delay_ms=0))
        z._desired_on=True
        self.fx=z._color_effect
        self.action=dict(type='color_effect',palette='rainbow',brightness_pct=37,
                         effect_target='light.rgb',duration_seconds=5)
        for k,mode in [('rgb','rgb'),('white','color_temp')]:
            h.states['light.'+k]=SimpleNamespace(state='on',attributes=dict(supported_color_modes=[mode],
                brightness=180,hs_color=[32,70],supported_features=32))

    async def start(self):
        self.assertIsNone(await _execute(self.z,self.action,'physical',self.z._generation,False,None))
        await asyncio.sleep(0)
        self.assertEqual(self.h.services.async_call.await_count,1)
        return self.h.services.async_call.call_args.args[2]

    async def drain(self):
        await asyncio.gather(self.fx.task,return_exceptions=True)
        await asyncio.sleep(0)
        self.assertIsNone(self.fx.task)

    async def test_native_unload(self):
        self.h.states['light.rgb'].attributes.update(supported_features=4,effect_list=['Color Loop','None'])
        self.assertEqual((await self.start())['effect'],'Color Loop')
        self.z._stop_runtime()
        await self.drain()
        self.assertEqual(self.h.services.async_call.call_args.args[2],dict(entity_id='light.rgb',effect='None'))

    async def test_limits_and_mixed_outputs(self):
        for attr,value in [('duration_seconds',301),('brightness_pct',0),('brightness_pct',True),
                           ('effect_target','switch.relay'),('palette','other')]:
            with self.assertRaises(ValueError):
                normalize_linked_action(dict(self.action,**{attr:value}))
        with self.assertRaises(ValueError):
            validate_action_references(dict(lights=['light.white'],rules=[dict(action=self.action)]))
        self.assertEqual(self.fx.start(dict(self.action,effect_target='light.white')),'unsupported_color')
        self.assertEqual(self.fx.start(dict(self.action,effect_target='light.other')),'unassigned')
        self.h.states['light.rgb'].state='off'
        self.assertEqual(self.fx.start(self.action),'not_on')
        self.h.services.async_call.assert_not_called()

    async def test_manual_change_and_repeat(self):
        self.assertIn('hs_color',await self.start())
        self.assertEqual(self.fx.start(self.action),'busy')
        self.assertFalse(self.z._refresh_scheme(force=True))
        before=self.h.states['light.rgb']
        self.fx.changed('light.rgb',before,SimpleNamespace(state='on',attributes=dict(before.attributes,brightness=9)))
        await self.drain()
        self.assertEqual(self.fx.start(self.action),'rate_limited')
        self.assertEqual(self.h.services.async_call.await_count,1)

    async def test_off(self):
        await self.start()
        task=self.fx.task
        await self.z.async_turn_off()
        await self.z._active_task
        self.assertTrue(task.done())
        self.assertTrue(all(c.args[1]=='turn_off' for c in self.h.services.async_call.call_args_list[1:]))

    async def test_timeout_and_ownership(self):
        clock=Mock()
        clock.monotonic.return_value=0
        async def advance(seconds):
            clock.monotonic.return_value+=seconds
        with patch.object(color_effect,'time',clock),patch.object(color_effect.asyncio,'sleep',advance):
            self.assertIsNone(self.fx.start(self.action))
            await self.fx.task
        calls=[c.args[2] for c in self.h.services.async_call.call_args_list]
        self.assertEqual(len(calls),4)
        self.assertEqual([x['brightness_pct'] for x in calls[:-1]],[37]*3)
        self.assertEqual(calls[-1],dict(entity_id='light.rgb',brightness=180,hs_color=[32,70]))
