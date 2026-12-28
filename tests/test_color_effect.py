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
        self.assertEqual(self.fx.start(dict(self.action,start_mode='only_on')),'not_on')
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

    def test_option_validation_and_defaults(self):
        defaults=normalize_linked_action(self.action)
        self.assertEqual((defaults['start_mode'],defaults['finish_mode']),('turn_on','restore'))
        for key in ('start_mode','finish_mode'):
            for bad in (None,False,'unknown',[]):
                with self.assertRaises(ValueError):
                    normalize_linked_action(dict(self.action,**{key:bad}))

    async def simulate(self, initial, finish, native=False, start='turn_on'):
        clock=Mock()
        clock.monotonic.return_value=0
        async def advance(seconds):
            clock.monotonic.return_value+=seconds
        eid='light.rgb'
        attrs=dict(brightness=180,hs_color=[32,70],supported_color_modes=['rgb','color_temp'],
                   min_color_temp_kelvin=2700,supported_features=4 if native else 0,
                   effect_list=['Color Loop','None'])
        self.h.states[eid]=SimpleNamespace(state=initial,attributes=attrs)
        self.h.states['light.white'].state='off'
        self.z._settings['per_light']={eid:{'brightness_scale':50}}
        self.z._settings['set_color_temperature']=True
        from lightlayer_runtime_test.schedule import Resolved
        self.z._schedule_values=Mock(side_effect=lambda:Resolved('Day','day',
            brightness=80 if clock.monotonic.return_value>=5 else 20,kelvin=2000))
        async def update(domain,operation,payload,**kwargs):
            self.assertEqual(payload['entity_id'],eid)
            self.h.states[eid]=SimpleNamespace(state='on' if operation=='turn_on' else 'off',
                attributes={**attrs,**payload})
        self.h.services.async_call.side_effect=update
        with patch.object(color_effect,'time',clock),patch.object(color_effect.asyncio,'sleep',advance):
            action=normalize_linked_action(dict(self.action,start_mode=start,finish_mode=finish))
            self.assertIsNone(self.fx.start(action))
            await self.fx.task
        return [c.args for c in self.h.services.async_call.call_args_list]

    async def test_start_and_finish_matrix(self):
        for initial in ('on','off'):
            for finish in ('restore','profile','off','keep'):
                for native in (True,False):
                    with self.subTest(initial=initial,finish=finish,native=native):
                        self.setUp()
                        calls=await self.simulate(initial,finish,native)
                        self.assertEqual(calls[0][1],'turn_on')
                        self.assertEqual(calls[0][2]['brightness_pct'],37)
                        last=calls[-1][2]
                        if finish=='off' or (initial=='off' and finish=='restore'):
                            self.assertEqual(calls[-1][1],'turn_off')
                            self.assertFalse(self.z._desired_on)
                        elif finish=='profile':
                            self.assertEqual(last['brightness_pct'],40)
                            self.assertEqual(last['color_temp_kelvin'],2700)
                        elif finish=='keep':
                            self.assertEqual(len(calls),3)
                            self.assertEqual(last['hs_color'],[60,80])
                        else:
                            self.assertEqual(last['brightness'],180)
                            self.assertEqual(last['hs_color'],[32,70])
                        if native and finish in ('profile','restore') and calls[-1][1]=='turn_on':
                            self.assertEqual(last['effect'],'None')

    async def test_only_on_and_unavailable(self):
        self.h.states['light.rgb'].state='unavailable'
        self.assertEqual(self.fx.start(self.action),'unavailable')
        calls=await self.simulate('on','restore',start='only_on')
        self.assertEqual(calls[-1][2]['brightness'],180)

    async def test_manual_override_cancels_return_to_off(self):
        self.h.states['light.rgb'].state='off'
        await self.start()
        self.h.states['light.rgb']=SimpleNamespace(state='on',attributes={'brightness':94})
        self.fx.changed('light.rgb',self.h.states['light.rgb'],SimpleNamespace(state='on',attributes={'brightness':22}))
        await self.drain()
        self.assertEqual(self.h.services.async_call.await_count,1)

    async def test_delayed_on_report_does_not_repeat_power_command(self):
        eid='light.rgb'
        initial=self.h.states[eid]
        initial.state='off'
        clock=Mock()
        clock.monotonic.return_value=0
        async def advance(seconds):
            clock.monotonic.return_value+=seconds
            if clock.monotonic.return_value>=3:
                self.h.states[eid]=SimpleNamespace(state='on',attributes=initial.attributes)
        with patch.object(color_effect,'time',clock),patch.object(color_effect.asyncio,'sleep',advance):
            self.assertIsNone(self.fx.start(self.action))
            await self.fx.task
        self.assertEqual([c.args[1] for c in self.h.services.async_call.call_args_list],['turn_on','turn_off'])

    async def test_original_rgbw_mode_wins_over_derived_hs(self):
        self.h.states['light.rgb'].attributes.update(color_mode='rgbw',rgbw_color=[10,20,30,40])
        original=self.h.states['light.rgb']
        attrs=self.fx._restore_values(original,original,self.z._generation)
        self.assertEqual(attrs,{'brightness':180,'rgbw_color':[10,20,30,40]})
