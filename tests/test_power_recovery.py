"""Relay/bulb recovery and observed state using real asyncio and mocked HA boundary."""
import asyncio
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import Mock
from test_runtime import FakeHA, SmartZone, DEFAULTS
from lightlayer_runtime_test.panel_api import _normalized_zone
from lightlayer_runtime_test.behaviors import normalize_behaviors


def state(value, **attrs):
    return SimpleNamespace(state=value, attributes=attrs)


class PowerTests(IsolatedAsyncioTestCase):
    def zone(self, relay='off', bulb='unavailable', **overrides):
        h=FakeHA(); h.states['switch.supply']=state(relay)
        h.states['light.bulb']=state(bulb, supported_color_modes=['brightness'], supported_features=32)
        z=SmartZone(h,'demo',{**DEFAULTS,'key':'z','name':'Test','lights':['light.bulb'],
              'relay_outputs':['switch.supply'],'fade_in':0,'fade_out':0,'relay_on_settle_ms':0,
              'power_ready_timeout':.6,**overrides})
        z._is_added=True; z.async_write_ha_state=Mock(); z._sync_from_targets()
        self.addAsyncCleanup(self.cleanup,z)
        return h,z

    async def cleanup(self,z):
        z._is_added=False
        if z._state_reconcile_cancel: z._state_reconcile_cancel()
        for task in (z._active_task,z._behaviors.task):
            if task and not task.done(): task.cancel(); await asyncio.gather(task,return_exceptions=True)
        z._behaviors.close()

    def change(self,h,z,eid,value,**attrs):
        old=h.states.get(eid); new=state(value,**attrs); h.states[eid]=new
        z._target_changed(SimpleNamespace(data={'entity_id':eid,'old_state':old,'new_state':new}))

    async def test_recovers_relay_then_waits_for_bulb(self):
        h,z=self.zone(); commands=[]
        # Signal bulb availability only after the real wait begins. Fixed wall
        # delays can expire together under load, skipping the pending state.
        wait_for_states = z._wait_for_states
        async def reconnect(targets, states, generation, timeout):
            if 'light.bulb' in targets:
                asyncio.get_running_loop().call_soon(
                    lambda: self.change(h, z, 'light.bulb', 'off',
                                        supported_color_modes=['brightness'], supported_features=32))
            return await wait_for_states(targets, states, generation, timeout)
        z._wait_for_states = reconnect
        async def service(domain,action,data,**kwargs):
            eid=data['entity_id']; commands.append((eid,action))
            if eid=='switch.supply':
                asyncio.get_running_loop().call_later(.04,self.change,h,z,eid,'on')
            else:
                self.assertEqual(h.states['switch.supply'].state,'on')
                self.assertEqual(h.states[eid].state,'off')
                self.change(h,z,eid,'on',brightness=100,supported_color_modes=['brightness'])
        h.services.async_call.side_effect=service
        self.assertTrue(z.available); self.assertFalse(z.is_on)
        await z.async_turn_on(); await z._active_task
        self.assertEqual(commands,[('switch.supply','turn_on'),('light.bulb','turn_on')]);self.assertTrue(z.is_on)
        self.assertTrue(any(e['event']=='power_waiting_for_lights' for e in z._events))

    async def test_no_bulb_command_without_relay_confirmation(self):
        h,z=self.zone(power_ready_timeout=.04)
        await z.async_turn_on(); await z._active_task; await asyncio.sleep(0)
        self.assertEqual([c.args[2]['entity_id'] for c in h.services.async_call.await_args_list],['switch.supply'])
        self.assertFalse(z.is_on);self.assertFalse(z._desired_on)
        self.assertIn('not confirmed',z._error)

    async def test_already_powered_waits_for_bulb(self):
        h,z=self.zone(relay='on')
        asyncio.get_running_loop().call_later(.03,lambda:self.change(h,z,'light.bulb','off',supported_color_modes=['brightness']))
        await z.async_turn_on();await z._active_task
        self.assertEqual([c.args[0] for c in h.services.async_call.await_args_list],['light'])

    async def test_raw_external_changes_and_recovery(self):
        h,z=self.zone(relay='on',bulb='on')
        self.assertTrue(z.is_on)
        z._suppress_target_until=10**12
        self.change(h,z,'light.bulb','off')
        self.assertFalse(z.is_on);self.assertFalse(z._desired_on)
        self.change(h,z,'light.bulb','on',brightness=127)
        self.assertTrue(z.is_on);self.assertTrue(z._desired_on);self.assertEqual(z._brightness_pct,50)
        self.change(h,z,'switch.supply','off')
        self.assertFalse(z.is_on);self.assertFalse(z._desired_on);self.assertTrue(z.available)
        h.services.async_call.assert_not_called()
        self.change(h,z,'light.bulb','unavailable')
        self.change(h,z,'switch.supply','on')
        self.assertEqual(z._observed_state(),'unknown'); self.assertFalse(z.is_on)
        self.change(h,z,'light.bulb','on')
        self.assertTrue(z.is_on);self.assertTrue(z._desired_on)

    async def test_cancel_pending_power_recovery(self):
        h,z=self.zone();await z.async_turn_on();old=z._active_task;await asyncio.sleep(.01)
        await z.async_turn_off();await z._active_task;await asyncio.gather(old,return_exceptions=True)
        self.assertTrue(old.cancelled());self.assertFalse(z.is_on)
        self.assertFalse(any(c.args[0]=='light' and c.args[1]=='turn_on' for c in h.services.async_call.await_args_list))

    async def test_keep_power_does_not_cut_supply(self):
        h,z=self.zone(relay='on',bulb='on',keep_relay_power=True)
        async def service(domain,action,data,**kwargs):
            self.change(h,z,data['entity_id'],'off')
        h.services.async_call.side_effect=service
        await z.async_turn_off();await z._active_task
        self.assertEqual([c.args[0] for c in h.services.async_call.await_args_list],['light'])
        self.assertEqual(h.states['switch.supply'].state,'on');self.assertFalse(z.is_on)

    async def test_relay_only_keeps_normal_switching(self):
        h,z=self.zone(relay='on',lights=[],keep_relay_power=True)
        await z.async_turn_off();await z._active_task
        self.assertEqual(h.services.async_call.await_args.args[:2],('switch','turn_off'))

    async def test_while_turn_on_uses_supply_recovery(self):
        h,z=self.zone();rule={'type':'while','id':'w','name':'Presence','entity_id':'binary_sensor.bowl','effect':'on'}
        rule=normalize_behaviors([rule],z._settings)[0]
        e=z._behaviors;e.active=rule
        async def service(domain,action,data,**kwargs):
            # Own switch services must not cancel the behavior as external control.
            z._sleep_service_called(SimpleNamespace(context=kwargs.get('context'),data={'domain':domain,'service':action,'service_data':data}))
            if domain=='switch':
                self.change(h,z,'switch.supply','on')
                self.change(h,z,'light.bulb','off',supported_color_modes=['brightness'])
            else: self.change(h,z,'light.bulb','on')
        h.services.async_call.side_effect=service
        await e.apply(rule,True,50)
        self.assertIs(e.active,rule);self.assertTrue(z.is_on)
        self.assertEqual([c.args[0] for c in h.services.async_call.await_args_list],['switch','light'])

class ConfigTests(TestCase):
    def test_power_settings_validated(self):
        raw={'name':'Test','lights':['light.a'],'relay_outputs':['switch.a'],'keep_relay_power':True,'power_ready_timeout':45}
        zone=_normalized_zone(raw,'z');self.assertTrue(zone['keep_relay_power']);self.assertEqual(zone['power_ready_timeout'],45)
        with self.assertRaises(ValueError):_normalized_zone({**raw,'power_ready_timeout':500},'z')
        with self.assertRaises(ValueError):_normalized_zone({**raw,'keep_relay_power':'true'},'z')
