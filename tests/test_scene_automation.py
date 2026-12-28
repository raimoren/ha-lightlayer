"""Scene lifecycle with real LightLayer output planning and a simulated HA boundary."""
import asyncio
import sys
from types import SimpleNamespace as NS
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock, patch

from test_runtime import DEFAULTS, DOMAIN, FakeHA, SmartZone
from lightlayer_runtime_test.panel_api import ws_room_scene
from lightlayer_runtime_test.room_scenes import edit_scenes
from lightlayer_runtime_test.scene_runtime import SceneRuntime
from lightlayer_runtime_test.scene_plan import IDLE
from lightlayer_runtime_test.rule_actions import _execute


class TestSceneAutomation(IsolatedAsyncioTestCase):
    def setUp(self):
        self.h = h = FakeHA()
        self.zones = zones = [SmartZone(h,'demo',dict(DEFAULTS,key=k,name=k,lights=['light.'+k],
                            verify_outputs=False,fade_in=0,fade_out=0)) for k in ('a','b')]
        h.data[DOMAIN]['demo'] = zones
        h.entry.data = dict(managed_lights=[z._settings for z in zones])
        h.states['light.a'] = NS(state='on',attributes=dict(supported_color_modes=['rgb'],
            color_mode='rgb',rgb_color=[11,22,33],brightness=102,effect_list=['Fire']))
        h.states['light.b'] = NS(state='off',attributes=dict(supported_color_modes=['color_temp']))
        for eid in ['automation.begin','automation.end','switch.projector']:
            h.states[eid] = NS(state='off' if eid.startswith('switch') else 'on',attributes={})
        self.raw = dict(name='Cinema',duration_mode='hold',finish='restore',source='switch.projector',
            on_start='automation.begin',on_end='automation.end',targets={
                'a':dict(mode='rgb',rgb='#2200ff',brightness=15,fade=0),
                'b':dict(mode='white',brightness=20,kelvin=3100,fade=0)})
        self.m = SceneRuntime(h,h.entry)
        h.data[DOMAIN]['scene_runtime'] = {'demo':self.m}
        self.addCleanup(self.m.close)
        self.setup_scene()

    def setup_scene(self,**kwargs):
        self.h.entry.options['room_scenes'] = edit_scenes(self.h.entry.data,'save','',dict(self.raw,**kwargs))
        self.m.configure()
        self.sid = next(iter(self.m.scenes))

    def change(self,value):
        self.h.states['switch.projector'].state=value
        self.m.changed(NS(data=dict(entity_id='switch.projector',new_state=NS(state=value))))

    async def settle(self):
        await asyncio.gather(*(z._active_task for z in self.zones if z._active_task),return_exceptions=True)
        await asyncio.sleep(0)

    def calls(self, domain):
        return [c.args[2] for c in self.h.services.async_call.call_args_list if c.args[0]==domain]

    async def test_individual_ha_actions(self):
        self.layered()
        with patch.dict(sys.modules,{'homeassistant.components.scene':NS(Scene=object),
                                     'homeassistant.exceptions':NS(HomeAssistantError=Exception)}):
            from lightlayer_runtime_test.scene import LightingScene
        cinema = LightingScene(self.m,self.sid,'Cinema')
        reading = LightingScene(self.m,self.reading,'Reading')
        await reading.async_activate_scene()
        await cinema.async_toggle_scene()
        await self.settle()
        count = len(self.calls('light'))
        await cinema.async_activate_scene()
        await self.settle()
        self.assertEqual(len(self.calls('light')),count)
        await cinema.async_deactivate_scene()
        await cinema.async_deactivate_scene()
        await self.settle()
        self.assertEqual(self.m.active_ids,[self.reading])
        self.assertEqual(cinema.extra_state_attributes['scene_status'],'idle')
        with self.assertRaisesRegex(ValueError,'no longer exists'):
            self.m.command('missing','deactivate')
        self.assertEqual(self.m.active_ids,[self.reading])

    async def test_waiting_switch(self):
        self.layered(90)
        self.m.scenes[self.sid]['expose_switch']=True
        self.h.entry.async_on_unload=Mock()
        entities=[]
        with patch.dict(sys.modules,{'homeassistant.components.switch':NS(SwitchEntity=object),
                                     'homeassistant.exceptions':NS(HomeAssistantError=Exception)}):
            from lightlayer_runtime_test import switch
            with patch.object(switch,'er',NS(async_get=Mock(),async_entries_for_config_entry=lambda *_:[])):
                await switch.async_setup_entry(self.h,self.h.entry,entities.extend)
            self.assertEqual(len(entities),1)
            sw=entities[0]
            sw.hass=None
            self.m.start(self.quiet,'panel')
            with self.assertRaisesRegex(Exception,'Higher priority'):
                await sw.async_turn_on()
            self.change('on')
            self.assertFalse(sw.is_on)
            self.assertEqual(sw.extra_state_attributes['scene_status'],'waiting')
            await sw.async_toggle()
            self.m.stop('panel',self.quiet)
            self.assertEqual(sw.extra_state_attributes['scene_status'],'idle')
            await sw.async_turn_on()
            self.assertTrue(sw.is_on)
            await sw.async_turn_off()
            await self.settle()
            self.assertFalse(sw.is_on)
            with self.assertRaises(ValueError):
                self.setup_scene(source='',duration_mode='once',expose_switch=True)

    async def test_stop_survives_outage_and_save(self):
        self.change('on')
        await self.settle()
        self.m.stop('manual', self.sid)
        await self.settle()
        self.change('unavailable')
        self.m.configure()
        self.change('on')
        await self.settle()
        self.assertNotIn(self.sid,self.m.runs)
        self.assertEqual(len(self.calls('automation')),2)
        self.change('off')
        self.change('on')
        await self.settle()
        self.assertIn(self.sid,self.m.runs)
        self.assertEqual(len(self.calls('automation')),3)

    async def test_unknown_startup_is_not_a_rising_edge(self):
        self.h.states['switch.projector'].state='unknown'
        self.m.source_states.clear()
        self.m.configure()
        self.change('on')
        self.assertFalse(self.m.runs)
        self.change('off')
        self.change('on')
        await self.settle()
        self.assertIn(self.sid,self.m.runs)

    async def test_restore_only_active_source_without_replaying_hooks(self):
        from lightlayer_runtime_test.runtime import ActivityJournal, JOURNALS
        history=ActivityJournal(self.h,'demo')
        self.h.data[DOMAIN][JOURNALS]={'demo':history}
        self.setup_scene(source_mode='restore')
        self.change('on')
        await self.settle()
        self.assertIn(self.sid,history.resume_scenes)
        self.m.close()
        self.m=SceneRuntime(self.h,self.h.entry)
        self.addCleanup(self.m.close)
        self.m.configure()
        await self.settle()
        self.assertIn(self.sid,self.m.active_ids)
        self.assertEqual(len(self.calls('automation')),1)
        self.m.stop('manual',self.sid)
        await self.settle()
        self.assertFalse(history.resume_scenes)
        self.m.close()
        self.m=SceneRuntime(self.h,self.h.entry)
        self.addCleanup(self.m.close)
        self.m.configure()
        self.assertFalse(self.m.runs)

    async def test_projector_round_trip(self):
        self.h.services.async_call.assert_not_called()
        self.change('on')
        self.change('on')
        self.change('unavailable')
        self.change('on')
        await self.settle()
        out = {c['entity_id']:c for c in self.calls('light')}
        self.assertEqual(out['light.a']['rgb_color'],[34,0,255])
        self.assertNotIn('color_temp_kelvin',out['light.a'])
        self.assertEqual(out['light.b']['color_temp_kelvin'],3100)
        self.change('off')
        await self.settle()
        self.assertIsNone(self.m.active)
        self.assertEqual([x['entity_id'] for x in self.calls('automation')],['automation.begin','automation.end'])
        self.assertTrue(all(not x['skip_condition'] for x in self.calls('automation')))
        self.assertEqual([x for x in self.calls('light') if x['entity_id']=='light.a'][-1]['rgb_color'],[11,22,33])
        self.assertEqual([c.args[1]['phase'] for c in self.h.bus.async_fire.call_args_list
                          if c.args[0]=='lightlayer_scene_changed'],['started','ended'])

    async def test_manual_wins_and_stale_stop_ignored(self):
        self.change('on')
        await self.settle()
        await self.zones[0].async_turn_off()
        await self.settle()
        self.assertFalse(self.m.active)
        count = len(self.calls('light'))
        self.change('off')
        await self.settle()
        self.assertEqual(len(self.calls('light')),count)
        self.assertFalse(self.zones[0]._desired_on)

    async def test_timer_and_gesture(self):
        self.setup_scene(duration_mode='timer',seconds=10,finish='off')
        with patch('lightlayer_runtime_test.scene_runtime.async_call_later',return_value=Mock()) as later:
            await _execute(self.zones[0],dict(type='room_scene',room_scene_id=self.sid),'physical',0,True,None)
        self.assertTrue(self.m.runs[self.sid].timer)
        later.call_args.args[2](None)
        await self.settle()
        self.assertTrue(all(not z._desired_on for z in self.zones))
        self.assertNotIn(self.sid,self.m.runs)

    async def test_selector_native_scene_and_effect(self):
        with patch.dict(sys.modules,{'homeassistant.components.select':NS(SelectEntity=object),
                 'homeassistant.components.scene':NS(Scene=object),'homeassistant.exceptions':NS(HomeAssistantError=Exception)}):
            from lightlayer_runtime_test.select import SceneChoice
            from lightlayer_runtime_test.scene import LightingScene
            choice = SceneChoice(self.m)
            self.assertEqual(choice.options,[IDLE,'Cinema'])
            await choice.async_select_option('Cinema')
            await self.settle()
            self.assertEqual(choice.current_option,'Cinema')
            await choice.async_select_option(IDLE)
            await self.settle()
            self.setup_scene(name='Fire',source='',duration_mode='once',targets={'a':dict(mode='effect',effect='Fire')})
            self.assertEqual(choice.options,[IDLE,'Fire'])
            await LightingScene(self.m,self.sid,'Fire').async_activate()
            await self.settle()
            await asyncio.sleep(0)
            self.assertEqual(self.calls('light')[-1]['effect'],'Fire')
            self.assertEqual(choice.current_option,IDLE)

    async def test_preview_and_validation(self):
        c = Mock()
        await ws_room_scene(self.h,c,dict(id=1,entry_id='demo',version='',operation='preview',scene=self.raw))
        self.assertEqual(len(c.send_result.call_args.args[1]['rows']),2)
        self.h.services.async_call.assert_not_called()
        for bad in [dict(on_start='script.other'),dict(targets={'missing':{}}),dict(seconds=-1),
                    dict(targets={'a':dict(mode='rgb',rgb='!')}),dict(source='light.a')]:
            with self.assertRaises(ValueError):
                self.setup_scene(**bad)

    async def test_cancelled_timer_cannot_stop_replacement(self):
        self.setup_scene(duration_mode='timer')
        other = self.h.entry.options['room_scenes'] = edit_scenes(
            {**self.h.entry.data,**self.h.entry.options},'save','',dict(self.raw,name='Next',source='',priority=80))
        self.m.configure()
        with patch('lightlayer_runtime_test.scene_runtime.async_call_later',return_value=Mock()) as later:
            self.change('on')
        await self.settle()
        self.m.start(other[1]['id'],'panel')
        later.call_args.args[2](None)
        self.change('off')
        await self.settle()
        self.assertEqual(self.m.active['name'],'Next')
        self.m.stop('selector')
        await self.settle()
        self.assertEqual([x for x in self.calls('light') if x['entity_id']=='light.a'][-1]['rgb_color'],[11,22,33])

    async def test_mixed_outputs_skip_and_preview(self):
        self.zones[0]._lights.append('light.other')
        self.h.entry.data['managed_lights'][0]['lights'] = ['light.a','light.other']
        self.h.states['light.other'] = NS(state='on',attributes={'supported_color_modes':['brightness']})
        self.setup_scene(targets={'a':dict(mode='off',outputs={'light.other':dict(mode='keep')})})
        self.change('on')
        await self.settle()
        self.assertEqual([x['entity_id'] for x in self.calls('light')],['light.a'])
        self.change('off')
        await self.settle()
        self.assertNotIn('light.other',[x['entity_id'] for x in self.calls('light')])

    def test_multi_scope_recomputes_room_membership(self):
        self.setup_scene(scope=['area:office','area:kitchen','light:a'], targets={})
        scene = self.m.scenes[self.sid]
        areas = {'a':'office','b':'bed'}
        with patch('lightlayer_runtime_test.panel_api._zone_entity_area',side_effect=lambda h,e,k:areas[k]):
            self.assertEqual(list(self.m.targets(scene)), ['a'])
            areas.update(a='bed',b='kitchen')
            self.assertEqual(set(self.m.targets(scene)), {'a','b'})
        for invalid in [[], ['all','area:office'], ['light:missing'], [None]]:
            with self.assertRaises(ValueError):
                self.setup_scene(scope=invalid, targets={})

    def layered(self, quiet=30, cinema=70):
        self.setup_scene(priority=cinema,scope='area:living',targets={},default=dict(mode='rgb',rgb='#801020',brightness=20))
        data = {**self.h.entry.data,**self.h.entry.options}
        rows = edit_scenes(data,'save','',dict(name='Quiet',scope='all',priority=quiet,
            duration_mode='hold',targets={},default=dict(mode='white',brightness=10)))
        data['room_scenes'] = rows
        self.h.entry.options['room_scenes'] = edit_scenes(data,'save','',dict(name='Reading',
            scope='area:bed',priority=80,duration_mode='hold',targets={},default=dict(brightness=85)))
        self.quiet,self.reading = [s['id'] for s in self.h.entry.options['room_scenes'][1:]]
        self.m.configure()
        areas = patch('lightlayer_runtime_test.panel_api._zone_entity_area',
                      side_effect=lambda h,e,k:{'a':'living','b':'bed'}[k])
        areas.start()
        self.addCleanup(areas.stop)

    def test_append_below_zero_and_preserve_portable_preset(self):
        self.layered(0)
        data = {**self.h.entry.data,**self.h.entry.options}
        preset = dict(id='preset',name='Portable',brightness=50,kelvin=3000)
        data['room_scenes'] = [*data['room_scenes'],preset]
        new = dict(self.raw,name='Last',source='')
        rows = edit_scenes(data,'save','',new)
        self.assertEqual(rows[-2],preset)
        self.assertLess(rows[-1]['priority'],rows[1]['priority'])
        data['room_scenes'] = rows
        edited = edit_scenes(data,'save',rows[-1]['id'],dict(new,name='Renamed'))
        self.assertEqual(edited[-1]['priority'],rows[-1]['priority'])

    async def test_scene_order(self):
        self.layered()
        self.m.start(self.quiet,'panel')
        self.change('on')
        await self.settle()
        a,b = self.zones
        order = [self.quiet,self.sid,self.reading]
        c = Mock()
        msg = dict(id=1,entry_id='demo',version='',operation='reorder')
        for invalid in [order[:-1],order+[self.sid],[self.sid,self.sid,self.reading],['bad',*order[1:]]]:
            await ws_room_scene(self.h,c,dict(msg,order=invalid))
        self.assertEqual(c.send_error.call_count,4)
        self.assertEqual(self.m.winners,{a:self.sid,b:self.quiet})
        await ws_room_scene(self.h,c,dict(msg,order=order))
        await self.settle()
        c.send_result.assert_called_once()
        self.assertEqual(self.m.winners,{a:self.quiet,b:self.quiet})
        await ws_room_scene(self.h,c,dict(msg,order=order[::-1]))
        self.assertEqual(c.send_error.call_count,5)
        await ws_room_scene(self.h,c,dict(msg,order=order[::-1],version=self.h.entry.options['scene_version']))
        await self.settle()
        self.assertEqual(self.m.winners,{a:self.sid,b:self.quiet})

    async def test_independent_rooms_and_underlying_scene(self):
        self.layered()
        self.m.start(self.quiet,'panel')
        await self.settle()
        self.change('on')
        await self.settle()
        a,b = self.zones
        self.assertEqual(self.m.winners,{a:self.sid,b:self.quiet})
        self.assertEqual(a.extra_state_attributes['winning_scene'],self.sid)
        self.assertEqual(b.extra_state_attributes['winning_scene'],self.quiet)
        a._set_desired(False,reason='motion')
        self.assertEqual(a.extra_state_attributes['last_blocked_request']['event'],'scene_request_blocked')
        self.assertEqual(len(self.calls('light')),3)
        self.m.start(self.reading,'panel')
        await self.settle()
        self.assertEqual(self.m.winners,{a:self.sid,b:self.reading})
        self.change('off')
        await self.settle()
        self.assertEqual(self.m.winners,{a:self.quiet,b:self.reading})
        self.assertEqual(self.calls('light')[-1]['brightness_pct'],10)
        self.m.stop('panel',self.reading)
        await self.settle()
        self.assertEqual(self.m.winners,{a:self.quiet,b:self.quiet})
        self.m.stop('selector')
        await self.settle()
        self.assertFalse(self.m.winners)

    async def test_fully_blocked_source_only_starts_when_still_on(self):
        self.layered(90)
        self.m.start(self.quiet,'panel')
        await self.settle()
        self.change('on')
        await self.settle()
        self.assertFalse(self.calls('automation'))
        self.assertEqual(len(self.calls('light')),2)
        self.m.stop('panel',self.quiet)
        await self.settle()
        self.assertEqual(self.m.active_ids,[self.sid])
        self.assertEqual(len(self.calls('automation')),1)
        self.m.start(self.quiet,'panel')
        await self.settle()
        self.change('off')
        self.m.stop('panel',self.quiet)
        await self.settle()
        self.assertFalse(self.m.runs)
        self.assertEqual(len(self.calls('automation')),2)

    async def test_manual_warning_cancel_and_temporary_override(self):
        self.layered(90)
        self.m.start(self.quiet,'panel')
        await self.settle()
        c = Mock()
        msg = dict(id=1,entry_id='demo',version='',operation='apply',scene_id=self.sid)
        await ws_room_scene(self.h,c,msg)
        warning = c.send_result.call_args.args[1]
        self.assertEqual(next(iter(warning['conflicts'].values()))['scene'],'Quiet')
        self.assertNotIn(self.sid,self.m.runs)
        self.m.stop('panel',self.quiet)
        await self.settle()
        self.assertFalse(self.m.active)
        self.m.start(self.quiet,'panel')
        await self.settle()
        msg.update(conflict_choice='override',blockers=list(warning['conflicts']))
        await ws_room_scene(self.h,c,msg)
        self.assertNotIn(self.sid,self.m.runs)
        msg.update(blockers=list(c.send_result.call_args.args[1]['conflicts']))
        await ws_room_scene(self.h,c,msg)
        await self.settle()
        a,b = self.zones
        self.assertEqual(self.m.winners,{a:self.sid,b:self.quiet})
        self.assertEqual(self.m.scenes[self.sid]['priority'],70)
        self.m.stop('panel',self.sid)
        await self.settle()
        self.assertEqual(self.m.winners,{a:self.quiet,b:self.quiet})
        with self.assertRaises(ValueError):
            self.m.start(self.sid,'gesture')

    async def test_equal_priority_and_free_lights_only(self):
        self.layered(70)
        self.m.start(self.quiet,'panel')
        self.change('on')
        await self.settle()
        self.assertEqual(self.m.winners[self.zones[0]],self.sid)
        self.m.stop('selector')
        await self.settle()
        self.m.start(self.reading,'panel')
        self.m.start(self.quiet,'panel',available_only=True)
        await self.settle()
        self.assertEqual(self.m.winners[self.zones[1]],self.reading)
        self.m.stop('panel',self.reading)
        await self.settle()
        self.assertNotIn(self.zones[1],self.m.winners)
        for value in (True,101,-1,0.5):
            with self.assertRaises(ValueError):
                self.setup_scene(priority=value)
