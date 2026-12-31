"""Mock HA boundary tests. Not a substitute for running a real HA instance."""
import asyncio
from datetime import datetime, timezone
from uuid import uuid4
from enum import IntFlag
import sys
import types
from pathlib import Path
import unittest
from unittest.mock import Mock, AsyncMock

ROOT=Path(__file__).resolve().parents[1]/'custom_components'/'lightlayer'
pkg=types.ModuleType('lightlayer_runtime_test');pkg.__path__=[str(ROOT)];sys.modules[pkg.__name__]=pkg

def mod(name, **attrs):
    m=types.ModuleType(name);m.__dict__.update(attrs);sys.modules[name]=m;return m

class Store:
    data={}
    def __init__(self,hass,version,key,**kwargs):self.key=key;self.pending=None
    async def async_load(self):return self.data.get(self.key)
    def async_delay_save(self,fn,delay):self.pending=fn
    async def async_save(self,data):self.data[self.key]=data
    async def async_remove(self):self.data.pop(self.key,None)

class LightEntity: pass
class RestoreEntity: pass
class Feature(IntFlag): TRANSITION=32
class Mode: COLOR_TEMP='color_temp';BRIGHTNESS='brightness';ONOFF='onoff'
class States(dict):
    def is_state(self,eid,state):return eid in self and self[eid].state==state

# Mock only imported boundary types. Application code and asyncio stay real.
mod('homeassistant');mod('homeassistant.components');mod('homeassistant.components.light',ATTR_BRIGHTNESS='brightness',ATTR_COLOR_TEMP_KELVIN='color_temp_kelvin',ATTR_TRANSITION='transition',ColorMode=Mode,LightEntity=LightEntity,LightEntityFeature=Feature)
mod('homeassistant.components.mqtt',device_trigger=Mock());mod('homeassistant.config_entries',ConfigEntry=object)
class Context:
    def __init__(self,id=None,parent_id=None):self.id=id or uuid4().hex;self.parent_id=parent_id
def callback(fn):
    # Model HA's event-loop callback marker instead of erasing the decorator.
    fn._hass_callback = True
    return fn
mod('homeassistant.const',STATE_ON='on',STATE_OFF='off',EVENT_CALL_SERVICE='call_service');mod('homeassistant.core',HomeAssistant=object,Context=Context,callback=callback)
mod('homeassistant.helpers');mod('homeassistant.helpers.entity_platform',AddEntitiesCallback=object)
mod('homeassistant.helpers.config_validation',config_entry_only_config_schema=lambda domain: lambda config: config)
def fake_async_call_later(hass, delay, action):
    timer = asyncio.get_running_loop().call_later(delay, action, datetime.now(timezone.utc))
    return timer.cancel
mod('homeassistant.helpers.event',async_track_state_change_event=Mock(),async_track_time_interval=Mock(),async_track_point_in_time=Mock(),async_call_later=fake_async_call_later)
mod('homeassistant.helpers.restore_state',RestoreEntity=RestoreEntity);mod('homeassistant.helpers.issue_registry',async_delete_issue=Mock(),async_create_issue=Mock())
mod('homeassistant.helpers.storage',Store=Store);mod('homeassistant.util',dt=types.SimpleNamespace(get_default_time_zone=lambda:timezone.utc,as_local=lambda value:value.astimezone(timezone.utc),now=lambda:datetime.now(timezone.utc),utcnow=lambda:datetime.now(timezone.utc)))
from lightlayer_runtime_test.runtime import ActivityJournal,set_home_mode,home_mode,JOURNALS
from lightlayer_runtime_test.const import DOMAIN,DEFAULTS
from lightlayer_runtime_test.light import SmartZone
# WebSocket decorators and schemas are HA boundary plumbing; call the real handlers.
mod('probatio', Required=lambda key,**kwargs:key, Optional=lambda key,**kwargs:key)
mod('homeassistant.components.websocket_api', websocket_command=lambda schema:lambda f:f,
    require_admin=lambda f:f, async_response=lambda f:f)
mod('homeassistant.helpers.area_registry',async_get=Mock());mod('homeassistant.helpers.device_registry',async_get=Mock());mod('homeassistant.helpers.entity_registry',async_get=Mock(),async_entries_for_config_entry=lambda *_: [])
from lightlayer_runtime_test.panel_api import ws_simulate, ws_conflicts, ws_home_mode, ws_activity, ws_cancel_sleep_fade


class FakeHA:
    def __init__(self):
        self.entry=types.SimpleNamespace(data={},options={},entry_id='demo',domain=DOMAIN)
        self.data={DOMAIN:{}};self.states=States();self.bus=types.SimpleNamespace(async_fire=Mock())
        self.config_entries=types.SimpleNamespace(async_get_entry=lambda _:self.entry,async_update_entry=lambda e,options:setattr(e,'options',options),async_entries=lambda domain:[self.entry])
        self.services=types.SimpleNamespace(async_call=AsyncMock())
    def async_create_task(self,coro):return asyncio.create_task(coro)
    async def async_add_executor_job(self,fn,*args):return await asyncio.to_thread(fn,*args)

def double_rule(source, *, duration=300, action='slow_off', rule_id='double'):
    """Use the canonical explicit When model in gesture regressions."""
    from lightlayer_runtime_test.discovery import source_identity
    return {'id': rule_id, 'name': 'Double tap', 'enabled': True,
            'trigger': {'type': 'input', 'source': source_identity(source), 'gesture': 'double_auto'},
            'when': {'light_state': 'any', 'home_mode': 'any', 'period': 'any', 'cooldown': 0},
            'action': {'type': action, 'duration_seconds': duration}}


class RuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_double_toggle_only_starts_slow_off(self):
        h=FakeHA();source={'kind':'mqtt_device','device_id':'d1','subtype':'toggle'}
        z=SmartZone(h,'demo',{**DEFAULTS,'lights':['light.a'],'key':'z','name':'Test',
            'sources':[source], 'rules':[double_rule(source)], 'debounce_ms':0,'double_press_debounce_ms':0,
            'double_press_window_ms':300})
        z._desired_on=True;z._apply_outputs=AsyncMock()
        z._receive_source(source,'toggle');self.assertTrue(z.is_on);self.assertIsNone(z._active_task)
        z._receive_source(source,'toggle');await z._active_task
        z._apply_outputs.assert_awaited_once_with(False,300,1)
        self.assertEqual(z._slow_off_generation,1);self.assertTrue(z.is_on)
        self.assertTrue(any(x['event']=='double_press_detected' for x in z._events))
        z._receive_source(source,'toggle');await asyncio.sleep(.32);await z._active_task
        self.assertTrue(z.is_on);self.assertEqual(z._slow_off_generation,-1)
    def _sleep_zone(self, relay=False, external_policy='adopt'):
        h=FakeHA();eid='switch.a' if relay else 'light.a'
        h.states[eid]=types.SimpleNamespace(state='on',attributes={} if relay else {'brightness':200,'supported_color_modes':['brightness']})
        z=SmartZone(h,'demo',{**DEFAULTS,'lights':[] if relay else [eid],'relay_outputs':[eid] if relay else [],'key':'z','name':'Test','external_policy':external_policy})
        z._desired_on=True
        z._set_desired(False,slow_off=True,transition=.06)
        return h,z,eid
    def _state_event(self,h,z,eid,state,attrs=None,context=None):
        before=h.states[eid];after=types.SimpleNamespace(state=state,attributes=attrs or {},context=context)
        h.states[eid]=after
        z._target_changed(types.SimpleNamespace(data={'entity_id':eid,'old_state':before,'new_state':after}))
    def _service_event(self,z,domain,service,data,context=None):
        z._sleep_service_called(types.SimpleNamespace(data={'domain':domain,'service':service,'service_data':data},context=context))
    async def test_external_off_then_on_no_stale_off(self):
        h,z,eid=self._sleep_zone();task=z._active_task;await asyncio.sleep(.005)
        self.assertTrue(z.is_on);self.assertTrue(z._sleep_snapshot()['sleep_fade_active'])
        self._service_event(z,'light','turn_off',{'entity_id':eid},Context())
        self._state_event(h,z,eid,'off');self._state_event(h,z,eid,'on',{'brightness':230})
        await asyncio.sleep(.09)
        self.assertTrue(task.cancelled());self.assertTrue(z.is_on);self.assertFalse(z._sleep_active)
        self.assertEqual(z._sleep_cancel_reason,'external_service_turn_off')
        self.assertFalse(any(c.args[1]=='turn_off' for c in h.services.async_call.await_args_list))
    async def test_direct_on_same_state_and_ignore_policy_cancel(self):
        h,z,eid=self._sleep_zone(external_policy='ignore');task=z._active_task;await asyncio.sleep(.005)
        self._service_event(z,'light','turn_on',{'entity_id':eid},Context());await asyncio.sleep(.08)
        self.assertTrue(task.cancelled());self.assertTrue(z.is_on);self.assertFalse(z._sleep_active)
        self.assertFalse(any(c.args[1]=='turn_off' for c in h.services.async_call.await_args_list))
    async def test_state_only_off_and_on_cancels(self):
        h,z,eid=self._sleep_zone();task=z._active_task;await asyncio.sleep(.005)
        self._state_event(h,z,eid,'off');self._state_event(h,z,eid,'on',{'brightness':200});await asyncio.sleep(.08)
        self.assertTrue(task.cancelled());self.assertTrue(z.is_on);self.assertEqual(z._sleep_cancel_reason,'external_target_state')
    async def test_color_change_and_unavailable_cancel(self):
        for state,attrs,reason in [('on',{'brightness':200,'color_temp_kelvin':3000},'external_target_attributes'),('unavailable',{},'target_unavailable')]:
            h,z,eid=self._sleep_zone();task=z._active_task;await asyncio.sleep(.005)
            self._state_event(h,z,eid,state,attrs);await asyncio.gather(task,return_exceptions=True)
            self.assertTrue(task.cancelled());self.assertEqual(z._sleep_cancel_reason,reason)
    async def test_own_context_and_contextless_progress_do_not_cancel(self):
        h,z,eid=self._sleep_zone();await asyncio.sleep(.005)
        call=h.services.async_call.await_args_list[0];ctx=call.kwargs['context'];data=call.args[2]
        self._service_event(z,'light','turn_on',data,ctx)
        self._state_event(h,z,eid,'on',{'brightness':100,'supported_color_modes':['brightness']})
        self.assertTrue(z._sleep_active)
        self._state_event(h,z,eid,'on',{'brightness':3,'supported_color_modes':['brightness']},ctx)
        self.assertTrue(z._sleep_active)
        await z._active_task
        self.assertFalse(z.is_on);self.assertEqual(z._sleep_status,'completed');self.assertFalse(z._sleep_active)
        self.assertEqual(h.services.async_call.await_args_list[-1].args[1],'turn_off')
    async def test_relay_cancel_and_group_service(self):
        h,z,eid=self._sleep_zone(relay=True);task=z._active_task;await asyncio.sleep(.005)
        h.states['group.room']=types.SimpleNamespace(state='on',attributes={'entity_id':[eid]})
        self._service_event(z,'homeassistant','turn_on',{'entity_id':'group.room'},Context())
        await asyncio.sleep(.08);self.assertTrue(task.cancelled());h.services.async_call.assert_not_called()
    async def test_cancel_api_no_commands_and_idempotent(self):
        h,z,eid=self._sleep_zone(relay=True);h.data[DOMAIN]['demo']=[z];task=z._active_task;conn=Mock()
        for expected in [True,False]:
            await ws_cancel_sleep_fade(h,conn,{'id':1,'entry_id':'demo','light_key':'z'})
            self.assertEqual(conn.send_result.call_args.args[1]['cancelled'],expected)
        await asyncio.sleep(.08);self.assertTrue(task.cancelled());h.services.async_call.assert_not_called();self.assertTrue(z.is_on)
    async def test_unrelated_service_ignored_and_scene_apply_cancels(self):
        h,z,eid=self._sleep_zone();await asyncio.sleep(.005);task=z._active_task
        self._service_event(z,'light','turn_off',{'entity_id':'light.unrelated'},Context());self.assertTrue(z._sleep_active)
        self._service_event(z,'scene','apply',{'entities':{eid:'on'}},Context());await asyncio.gather(task,return_exceptions=True)
        self.assertTrue(task.cancelled());self.assertFalse(z._sleep_active)
    async def test_virtual_off_then_on_cancels(self):
        h,z,eid=self._sleep_zone();task=z._active_task;await asyncio.sleep(.005)
        await z.async_turn_off(transition=0);await z._active_task
        await z.async_turn_on(transition=0);await z._active_task
        n=len(h.services.async_call.await_args_list);await asyncio.sleep(.08)
        self.assertTrue(task.cancelled());self.assertTrue(z.is_on);self.assertEqual(len(h.services.async_call.await_args_list),n)
    async def test_slow_off_ignores_normal_fade_override(self):
        h=FakeHA();h.states['light.a']=types.SimpleNamespace(state='on',attributes={'brightness':180,'supported_color_modes':['brightness'],'supported_features':0})
        z=SmartZone(h,'demo',{**DEFAULTS,'lights':['light.a'],'key':'z','name':'Test','fade_strategy':'instant','per_light':{'light.a':{'fade_out':0}}})
        z._slow_off_generation=0;z._slow_fade_off=AsyncMock()
        await z._apply_one('light.a',False,300,0,0)
        z._slow_fade_off.assert_awaited_once_with('light.a',300,0,True,False)
    async def test_slow_off_steps_and_final_off(self):
        from unittest.mock import patch
        h=FakeHA();h.states['light.a']=types.SimpleNamespace(state='on',attributes={'brightness':128,'supported_color_modes':['brightness']})
        z=SmartZone(h,'demo',{**DEFAULTS,'lights':['light.a'],'key':'z','name':'Test'})
        with patch('lightlayer_runtime_test.light.asyncio.sleep',new=AsyncMock()):
            await z._slow_fade_off('light.a',15,0,True,False)
        calls=[c.args for c in h.services.async_call.await_args_list]
        self.assertEqual([c[2]['brightness_pct'] for c in calls[:-1]],[34,17,1])
        self.assertEqual(calls[-1][1],'turn_off')
    async def test_separate_sources_do_not_form_double(self):
        h=FakeHA();sources=[{'kind':'mqtt_device','device_id':'d1','subtype':subtype} for subtype in ('single_l1','single_l2')]
        z=SmartZone(h,'demo',{**DEFAULTS,'lights':['light.a'],'key':'z','name':'Test',
            'sources':sources,'rules':[double_rule(source,rule_id=str(i)) for i,source in enumerate(sources)],'debounce_ms':0})
        for source in sources:
            z._receive_source(source,source['subtype'])
        self.assertEqual(len(z._pending_presses),2);self.assertIsNone(z._active_task)
        z._cancel_pending_presses()
    async def test_persistent_bounded_journal(self):
        h=FakeHA();a=ActivityJournal(h,'bound');await a.load()
        for n in range(510):a.append({'event':'x','index':n})
        self.assertEqual(len(a.events),500);self.assertEqual(a.events[0]['index'],10)
        await a.flush();b=ActivityJournal(h,'bound');await b.load();self.assertEqual(b.events[-1]['index'],509)
    async def test_mode_persists_without_service_calls(self):
        h=FakeHA();j=ActivityJournal(h,'demo');h.data[DOMAIN][JOURNALS]={'demo':j}
        self.assertEqual(home_mode(h.entry),'home');self.assertTrue(set_home_mode(h,h.entry,'sleep'));self.assertEqual(home_mode(h.entry),'sleep')
        self.assertFalse(set_home_mode(h,h.entry,'sleep'));h.bus.async_fire.assert_called_once();h.services.async_call.assert_not_called();self.assertEqual(j.events[-1]['mode'],'sleep')
        with self.assertRaises(ValueError):set_home_mode(h,h.entry,'bad')
    async def test_guard_does_not_start_sequence(self):
        h=FakeHA();z=SmartZone(h,'demo',{**DEFAULTS,'lights':['light.a'],'key':'z','name':'Test'})
        rule={'id':'r','name':'Sleep only','when':{'home_mode':'sleep'},'action':{'type':'on'}}
        self.assertFalse(z._fire_rule(rule,reason='test'));self.assertIsNone(z._active_task);self.assertEqual(z._events[-1]['condition'],'home_mode')
        h.services.async_call.assert_not_called()
    async def test_rapid_reversal_cancels_pending_task(self):
        h=FakeHA();z=SmartZone(h,'demo',{**DEFAULTS,'lights':['light.a'],'key':'z','name':'Test'})
        finished=[]
        async def apply(desired,fade,generation):
            await asyncio.sleep(.035);finished.append(desired)
        z._apply_outputs=apply
        z._set_desired(True);await asyncio.sleep(.005);first=z._active_task;z._set_desired(False);await z._active_task
        self.assertTrue(first.cancelled());self.assertEqual(finished,[False]);self.assertFalse(z.is_on);self.assertTrue(any(x['event']=='sequence_interrupted' for x in z._events))
    async def test_relay_waits_per_light_off(self):
        h=FakeHA();z=SmartZone(h,'demo',{**DEFAULTS,'lights':['light.a'],'relay_outputs':['switch.a'],'fade_out':0,'per_light':{'light.a':{'fade_out':.045}},'key':'z','name':'Test'})
        start=asyncio.get_running_loop().time();called=[]
        async def lights(*args):pass
        async def relay(*args):called.append(asyncio.get_running_loop().time()-start);return True
        z._apply_lights=lights;z._apply_relays=relay
        await z._apply_outputs(False,0,0)
        self.assertGreaterEqual(called[0],.04)
    async def test_simulation_websocket_no_actuation(self):
        h=FakeHA();h.entry.data={'managed_lights':[{'key':'z','name':'Test','lights':['light.a'],'sources':[],'relay_outputs':[]}]}
        h.states['light.a']=types.SimpleNamespace(state='off',attributes={'supported_color_modes':['color_temp'],'supported_features':32})
        r={'id':'r','name':'Night','targets':['z'],'trigger':{'type':'home_mode','mode':'sleep'},'when':{'home_mode':'sleep','light_state':'off'},'action':{'type':'on','brightness_pct':12}}
        conn=Mock();await ws_simulate(h,conn,{'id':1,'entry_id':'demo','rules':[r],'rule_index':0,'mode':'current','profile':'night','light_state':'off'})
        conn.send_error.assert_not_called();res=conn.send_result.call_args.args[1]
        self.assertTrue(res['dry_run']);self.assertEqual(res['zones'][0]['commands'][0]['brightness'],12)
        self.assertEqual(home_mode(h.entry),'home');h.services.async_call.assert_not_called();h.bus.async_fire.assert_not_called()
        await ws_simulate(h,conn,{'id':2,'entry_id':'demo','rules':[r],'rule_index':0,'mode':'current','profile':'night','light_state':'on'})
        self.assertEqual(conn.send_result.call_args.args[1]['zones'][0]['blocked'],'light_state')
    async def test_websocket_mode_and_activity(self):
        h=FakeHA();a=ActivityJournal(h,'demo');h.data[DOMAIN][JOURNALS]={'demo':a}
        conn=Mock();await ws_home_mode(h,conn,{'id':1,'entry_id':'demo','mode':'away'})
        await ws_activity(h,conn,{'id':2,'entry_id':'demo'})
        self.assertEqual(conn.send_result.call_args.args[1]['events'][0]['mode'],'away');h.services.async_call.assert_not_called()
    async def test_actual_per_light_transition(self):
        h=FakeHA();h.states['light.a']=types.SimpleNamespace(state='off',attributes={'supported_color_modes':['color_temp'],'supported_features':32})
        z=SmartZone(h,'demo',{**DEFAULTS,'lights':['light.a'],'per_light':{'light.a':{'fade_in':7}},'key':'z','name':'Test'})
        await z._apply_one('light.a',True,2,0,0)
        h.services.async_call.assert_awaited_once();args=h.services.async_call.call_args.args
        self.assertEqual(args[2]['transition'],7)

    async def test_auto_fade_decisions_follow_capabilities(self):
        h=FakeHA(); eid='light.a'
        h.states[eid]=types.SimpleNamespace(state='off',attributes={'supported_color_modes':['brightness'],'supported_features':32})
        z=SmartZone(h,'demo',{**DEFAULTS,'lights':[eid],'key':'z','name':'Test','fade_strategy':'auto'})
        await z._apply_one(eid,True,.01,0,0)
        self.assertEqual(z._last_fade_decisions[eid]['method'],'native')
        h.states[eid].state='on'
        await z._apply_one(eid,False,.01,0,0)
        self.assertEqual(z._last_fade_decisions[eid]['method'],'hybrid')
        h.states[eid].attributes['supported_features']=0
        await z._apply_one(eid,True,.01,0,0)
        self.assertEqual(z._last_fade_decisions[eid]['method'],'instant')
        self.assertEqual(z._last_fade_decisions[eid]['seconds'],0)

if __name__=='__main__':unittest.main()
