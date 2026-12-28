"""Focused Beta 2 tests. Real runtime code with mocked HA boundary."""
import asyncio
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import time
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_runtime import FakeHA, SmartZone, DEFAULTS, DOMAIN, Context
from lightlayer_runtime_test.schedule import normalize_schedule, resolve_schedule, category_values
from lightlayer_runtime_test.verification import matches_report
from lightlayer_runtime_test.calibration import input_calibration
from lightlayer_runtime_test.panel_api import ws_replace_output, _revision, _normalized_zone
from lightlayer_runtime_test.shared_model import normalize_shared_profiles, materialize_channels
from lightlayer_runtime_test.behaviors import normalize_behaviors


def period(name, clock, brightness, category='day', **kwargs):
    return dict(name=name,time=clock,brightness=brightness,kelvin=3000,category=category,**kwargs)


def state(value, brightness=128, kelvin=3000):
    return SimpleNamespace(state=value, attributes={'brightness':brightness,'color_temp_kelvin':kelvin,
        'supported_color_modes':['color_temp'],'supported_features':32})


class ScheduleTests(unittest.TestCase):
    def settings(self, periods, interpolation='step'):
        return {**DEFAULTS,**normalize_schedule({'schedule_periods':periods,'schedule_interpolation':interpolation})}

    def test_intentional_schedule_copies_survive_normalization(self):
        rows = [period("Day", "07:00", 60, weekdays=list(range(5)), schedule_group=""),
                period("Day (2)", "07:00", 60, weekdays=[5, 6], schedule_group="Víkend")]
        saved = self.settings(rows)
        self.assertEqual(normalize_schedule(saved)["schedule_periods"], saved["schedule_periods"])
        self.assertEqual([p["schedule_group"] for p in saved["schedule_periods"]], ["", "Víkend"])
        for bad in [1, {}, "a"*41]:
            with self.assertRaises(ValueError):
                self.settings([period("Day", "07:00", 60, schedule_group=bad)])

    def test_color_opt_in_and_midnight(self):
        rows = [period('Evening','22:00',60,rgb='#ff0000'),period('Late','02:00',10,rgb='#0000ff')]
        settings = self.settings(rows, 'linear')
        midnight = datetime(2026,1,1,tzinfo=timezone.utc)
        self.assertIsNone(resolve_schedule(settings, midnight).rgb)
        settings.update(normalize_schedule(dict(settings, schedule_colors={'enabled':True})))
        self.assertEqual(resolve_schedule(settings, midnight).rgb, (128,0,128))
        settings['schedule_periods'][1].pop('rgb')
        self.assertEqual(resolve_schedule(settings, midnight).rgb, (255,0,0))
        self.assertIsNone(resolve_schedule(settings, midnight+timedelta(hours=2)).rgb)
        for bad in ['#000000','red','#ffffff;',False]:
            with self.assertRaises(ValueError):
                self.settings([period('Bad','01:00',20,rgb=bad)])

    def test_color_output_modes(self):
        h = FakeHA()
        settings = dict(DEFAULTS, key='a', name='A', lights=['light.a'],
                        schedule_colors={'enabled':True,'day':'#0a80ff'},set_color_temperature=True)
        zone = SmartZone(h,'demo',settings)
        active = resolve_schedule(settings,datetime(2026,1,1,12,tzinfo=timezone.utc))
        self.assertEqual(active.rgb,(10,128,255))
        zone._scheme_rgb = active.rgb
        bulb = state('on')
        for mode in ('rgb','xy','hs','rgbww','color_temp','brightness'):
            bulb.attributes['supported_color_modes'] = [mode]
            h.states['light.a'] = bulb
            for payload in (zone._on_payload(bulb,{},True,mode=='color_temp',1,'light.a')[1],
                            zone._scheme_payload('light.a',bulb,(60,3000,active.rgb))):
                self.assertEqual('color_temp_kelvin' in payload,mode=='color_temp')
                self.assertEqual(payload.get('rgb_color'),[10,128,255] if mode not in ('color_temp','brightness') else None)

    def test_minute_resolution(self):
        rows = [period(str(i), f'{i//60:02}:{i%60:02}', 1+i%100) for i in range(1440)]
        settings = self.settings(rows)
        at = datetime(2026, 12, 14, 23, 59, tzinfo=timezone.utc)
        self.assertEqual(resolve_schedule(settings, at).brightness, 40)
        with self.assertRaisesRegex(ValueError, '1440'):
            self.settings(rows + [rows[0]])

    def test_midnight_and_weekend(self):
        rows=[period('Workday','07:00',85,weekdays=list(range(5))),period('Weekend','09:00',65,weekdays=[5,6]),period('Night','22:00',10,'night')]
        v=self.settings(rows)
        for at,expected in [('2026-12-11T21:59','Workday'),('2026-12-12T00:00','Night'),('2026-12-12T08:59','Night'),('2026-12-12T09:00','Weekend'),('2026-12-14T07:00','Workday')]:
            self.assertEqual(resolve_schedule(v,datetime.fromisoformat(at).replace(tzinfo=timezone.utc)).name,expected)

    def test_linear_across_midnight(self):
        v=self.settings([period('Night','22:00',10,'night'),period('Morning','02:00',90)],'linear')
        result=resolve_schedule(v,datetime(2026,12,14,0,0,tzinfo=timezone.utc))
        self.assertEqual((result.category,result.brightness),('night',50))
        self.assertEqual(category_values(v,'night'),(10,3000))

    def test_missing_sun_entity_uses_controller_astronomy(self):
        now=datetime(2026,12,14,8,tzinfo=timezone.utc)
        solar=lambda anchor,day: datetime.combine(day,datetime.min.time(),timezone.utc)+timedelta(hours=9 if anchor=='sunrise' else 17)
        settings=dict(DEFAULTS,schedule_mode='sun_binary')
        self.assertEqual(resolve_schedule(settings,now,solar=solar).category,'night')
        self.assertEqual(resolve_schedule(settings,now,solar=lambda *_:None).category,'day')

    def test_solar_offset_and_fallback(self):
        v=self.settings([period('Sunset','18:00',35,'evening',anchor='sunset',offset=-30),period('Morning','07:00',80)])
        now=datetime(2026,12,14,16,30,tzinfo=timezone.utc)
        solar=lambda anchor,day: datetime.combine(day,datetime.min.time(),timezone.utc)+timedelta(hours=17)
        self.assertEqual(resolve_schedule(v,now,solar=solar).name,'Sunset')
        self.assertEqual(resolve_schedule(v,now,solar=lambda *_:None).name,'Morning')
        late=resolve_schedule(v,now+timedelta(hours=2),solar=lambda *_:None)
        self.assertIn('fallback',late.note)

    def test_invalid_schedule(self):
        for rows in ([period('X','07:00',10,weekdays=[0])], [period('X','07:00',10),period('Y','07:00',20)], [period('X','27:00',10)], [period('X','07:00',101)]):
            with self.assertRaises(ValueError): self.settings(rows)

    def test_basic_interpolation_survives_shared_and_local_save(self):
        raw = dict(schedule_interpolation='linear', day_start='08:00:00', evening_start='18:00:00',
                   day_brightness=90, evening_brightness=40, day_kelvin=4000, evening_kelvin=3000,
                   schedule_colors={'enabled': True, 'day': '#ff0000', 'evening': '#0000ff'})
        zone = _normalized_zone(dict(raw, name='Room', lights=['light.a']), 'z')
        profiles = normalize_shared_profiles([dict(id='p', name='Day', targets=['z'], settings=raw)], [zone], DEFAULTS)
        now = datetime(2026, 12, 28, 13, tzinfo=timezone.utc)
        for settings in (zone, materialize_channels([zone], [], profiles)[0]):
            self.assertFalse(settings['schedule_periods'])
            smooth = resolve_schedule(settings, now)
            self.assertEqual((smooth.brightness, smooth.kelvin, smooth.rgb), (65, 3500, (128, 0, 128)))
            self.assertEqual(resolve_schedule(dict(settings, schedule_interpolation='step'), now).brightness, 90)
            self.assertEqual(resolve_schedule(dict(settings, schedule_mode='illuminance'), now, lux_period='night').category, 'night')
            self.assertEqual(resolve_schedule(settings, now.replace(hour=3)).brightness, 53)

    def test_basic_solar_interpolation(self):
        settings = dict(DEFAULTS, schedule_interpolation='linear', schedule_mode='sun_binary')
        now = datetime(2026, 12, 28, 12, tzinfo=timezone.utc)
        def solar(anchor, date):
            return datetime.combine(date, now.time()).replace(hour=8 if anchor=='sunrise' else 16, tzinfo=timezone.utc)
        self.assertEqual(resolve_schedule(settings, now, solar=solar).brightness, 50)
        self.assertEqual(resolve_schedule(dict(settings, schedule_mode='sun'), now, solar=solar).brightness, 65)

    def test_shared_schedule_roundtrip(self):
        z=_normalized_zone({'name':'Room','lights':['light.a']},'z')
        p=normalize_shared_profiles([{'id':'p','name':'Central','targets':['z'],'settings':{'schedule_periods':[period('Work','08:00',66)]}}],[z],DEFAULTS)
        effective=materialize_channels([z],[],p)[0]
        self.assertEqual(resolve_schedule(effective,datetime.now(timezone.utc)).brightness,66)
        self.assertFalse(z['schedule_periods'])


class RuntimeBetaTests(unittest.IsolatedAsyncioTestCase):
    def zone(self, **kw):
        h=FakeHA();h.states['light.a']=state('on'); h.states['light.b']=state('off')
        z=SmartZone(h,'demo',{**DEFAULTS,'key':'z','name':'Room','lights':['light.a','light.b'],'fade_in':0,'fade_out':0,**kw})
        z._is_added=True; z.async_write_ha_state=Mock(); z._sync_from_targets()
        self.addAsyncCleanup(self.cleanup,z)
        return h,z

    async def cleanup(self,z):
        z._is_added=False
        for task in (z._active_task,z._motion_task):
            if task and not task.done(): task.cancel(); await asyncio.gather(task,return_exceptions=True)
        if z._state_reconcile_cancel: z._state_reconcile_cancel()

    async def test_lux_feedback_respects_ownership_and_off_outputs(self):
        control = normalize_schedule({'lux_control': {'sensor':'sensor.desk'}})['lux_control']
        h,z = self.zone(lux_control=control, profile_apply_mode='continuous',
                        set_color_temperature=False,scheme_resume='manual')
        h.states['sensor.desk']=SimpleNamespace(state='100',last_updated=datetime.now(timezone.utc),
            attributes={'device_class':'illuminance'})
        z._brightness_pct=50
        z._scene_owner=object()
        self.assertFalse(z._refresh_scheme())
        z._scene_owner=None
        z._hold_scheme({'brightness'},'test')
        self.assertFalse(z._refresh_scheme())
        z._clear_scheme_hold('test')
        self.assertTrue(z._refresh_scheme())
        await z._active_task
        self.assertFalse(z._refresh_scheme(force=True))
        calls=h.services.async_call.await_args_list
        self.assertEqual([(c.args[2]['entity_id'],c.args[2]['brightness_pct']) for c in calls],[('light.a',55)])

    def test_matches_tolerance(self):
        self.assertTrue(matches_report(state('on',128), 'on',{'brightness_pct':50})[0])
        self.assertFalse(matches_report(state('on',128),'on',{'brightness_pct':70})[0])
        self.assertFalse(matches_report(state('on',128,3000),'on',{'color_temp_kelvin':4000})[0])
        self.assertFalse(matches_report(state('unavailable'),'on',{})[0])

    async def test_confirmation_and_bounded_retry(self):
        h,z=self.zone(verify_outputs=True,verify_timeout=.01,verify_attempts=1)
        h.states['light.a']=state('off')
        async def service(domain,action,data,**kwargs): h.states[data['entity_id']]=state('on',153)
        h.services.async_call.side_effect=service
        self.assertTrue(await z._verify_output('light','light.a',True,{'brightness_pct':60},z._generation))
        h.services.async_call.assert_awaited_once();self.assertEqual(z._verification['light.a']['attempts'],2)
        self.assertEqual(z._verification['light.a']['status'],'confirmed')

    async def test_late_ack_avoids_retry(self):
        h,z=self.zone(verify_outputs=True,verify_timeout=.01,verify_attempts=1)
        h.states['light.a']=state('off')
        asyncio.get_running_loop().call_later(.04,lambda:h.states.__setitem__('light.a',state('on')))
        self.assertTrue(await z._verify_output('light','light.a',True,{},z._generation))
        h.services.async_call.assert_not_called()

    async def test_failure_does_not_cycle_power(self):
        h,z=self.zone(verify_outputs=True,verify_timeout=.01,verify_attempts=1)
        h.states['light.a']=state('off')
        self.assertFalse(await z._verify_output('light','light.a',True,{},z._generation))
        self.assertEqual(z._verification['light.a']['status'],'failed')
        self.assertEqual([c.args[:2] for c in h.services.async_call.await_args_list],[('light','turn_on')])

    async def test_external_service_cancels_pending_retry(self):
        h,z=self.zone(verify_outputs=True,verify_timeout=.01,verify_attempts=2)
        h.states['light.a']=state('off')
        task=asyncio.create_task(z._verify_output('light','light.a',True,{},z._generation));z._active_task=task
        await asyncio.sleep(.03)
        z._sleep_service_called(SimpleNamespace(context=Context(),data={'domain':'light','service':'turn_off','service_data':{'entity_id':'light.a'}}))
        await asyncio.gather(task,return_exceptions=True)
        self.assertTrue(task.cancelled());self.assertEqual(z._verification['light.a']['status'],'cancelled');h.services.async_call.assert_not_called()

    async def test_resume_only_already_on_and_independent_attributes(self):
        h,z=self.zone(set_color_temperature=True,scheme_resume='manual')
        z._hold_scheme({'brightness'},'test')
        self.assertTrue(z._refresh_scheme(force=True)); await z._active_task
        calls=h.services.async_call.await_args_list
        self.assertEqual(len(calls),1);self.assertEqual(calls[0].args[2]['entity_id'],'light.a');self.assertNotIn('brightness_pct',calls[0].args[2]);self.assertIn('color_temp_kelvin',calls[0].args[2])
        h.services.async_call.reset_mock();self.assertTrue(z.resume_scheme());await z._active_task
        self.assertIn('brightness_pct',h.services.async_call.await_args.args[2]);self.assertFalse(z._held_scheme_attributes())
        h.services.async_call.reset_mock(); h.states['light.a']=state('off');self.assertFalse(z.resume_scheme());h.services.async_call.assert_not_called()

    async def test_raw_external_report_holds_only_brightness(self):
        h,z=self.zone(scheme_resume='manual');before=h.states['light.a'];after=state('on',99)
        h.states['light.a']=after;z._target_changed(SimpleNamespace(data={'entity_id':'light.a','old_state':before,'new_state':after}))
        self.assertEqual(z._held_scheme_attributes(),{'brightness'})

    async def test_timed_override_expires_and_next_on_clears(self):
        h,z=self.zone(scheme_resume='timed');z._hold_scheme({'color'},'test');self.assertIn('color',z._held_scheme_attributes())
        z._scheme_hold['color']=time.monotonic()-1;self.assertFalse(z._held_scheme_attributes())
        z._settings['scheme_resume']='next_on'; z._desired_on=False;z._hold_scheme({'brightness'},'test')
        await z.async_turn_on();await z._active_task;self.assertFalse(z._held_scheme_attributes())

    async def test_adaptive_occupancy_and_suspend(self):
        h,z=self.zone(motion_entity='binary_sensor.p',motion_timeout=30,motion_max_timeout=45,motion_adaptive=True,motion_mode='standard')
        z._desired_on=True;z._motion_recent_off=time.monotonic()-2
        event=SimpleNamespace(data={'old_state':state('off'),'new_state':state('on')})
        z._motion_changed(event);self.assertEqual(z._motion_current_timeout,45)
        z.suspend_occupancy(30);z._motion_changed(SimpleNamespace(data={'old_state':state('on'),'new_state':state('off')}));self.assertIsNone(z._motion_task)
        z.suspend_occupancy(0);self.assertEqual(z._occupancy_status()['occupancy_suspended_seconds'],0)
        h.services.async_call.assert_not_called()


class ReplacementTests(unittest.IsolatedAsyncioTestCase):
    async def test_preview_commit_conflict_and_stale(self):
        h=FakeHA();z=_normalized_zone({'name':'Room','lights':['light.a'],'per_light':{'light.a':{'fade_in':3}}},'z')
        h.entry.data={'managed_lights':[z]};h.config_entries.async_reload=AsyncMock(return_value=True)
        c=Mock();msg={'id':1,'entry_id':'demo','light_key':'z','old':'light.a','new':'light.b','revision':_revision([z])}
        with patch('homeassistant.helpers.entity_registry.async_get') as reg, patch('lightlayer_runtime_test.panel_api.async_sync_visibility',new=AsyncMock()):
            reg.return_value.async_get.side_effect=lambda eid:SimpleNamespace(platform='mqtt',disabled_by=None)
            await ws_replace_output(h,c,msg);c.send_error.assert_not_called();self.assertFalse(c.send_result.call_args.args[1]['applied']);self.assertEqual(h.entry.options,{})
            await ws_replace_output(h,c,{**msg,'apply':True});c.send_error.assert_not_called()
            self.assertEqual(h.entry.options['managed_lights'][0]['key'],'z');self.assertEqual(h.entry.options['managed_lights'][0]['lights'],['light.b']);self.assertIn('light.b',h.entry.options['managed_lights'][0]['per_light'])
            await ws_replace_output(h,c,{**msg,'apply':True});c.send_error.assert_called_once()
        h.services.async_call.assert_not_called()

    async def test_reload_failure_rolls_back(self):
        h=FakeHA();z=_normalized_zone({'name':'Room','lights':['light.a']},'z');h.entry.data={'managed_lights':[z]};h.config_entries.async_reload=AsyncMock(side_effect=[False,True]);c=Mock()
        with patch('homeassistant.helpers.entity_registry.async_get') as reg:
            reg.return_value.async_get.return_value=SimpleNamespace(platform='mqtt',disabled_by=None)
            await ws_replace_output(h,c,{'id':1,'entry_id':'demo','light_key':'z','old':'light.a','new':'light.b','revision':_revision([z]),'apply':True})
        self.assertEqual(h.entry.options,{});c.send_error.assert_called_once();h.services.async_call.assert_not_called()


class CalibrationTests(unittest.TestCase):
    def test_momentary_suggestion_and_native(self):
        result=input_calibration([{'source':'entity|button','action':a,'at':t} for a,t in [('on',0),('off',.2),('on',2),('off',2.2),('on',4),('off',4.2)]] + [{'source':'mqtt_device|d|double','action':'double_l1','at':5}])
        self.assertEqual(result[0]['suggested_press_edge'],'on');self.assertEqual(result[0]['pulse_ms'],200);self.assertTrue(result[1]['native_double_observed'])
    def test_ambiguous_pairs_no_guess(self):
        self.assertIsNone(input_calibration([{'source':'entity|button','action':a,'at':t} for a,t in [('on',0),('off',.2),('on',.4),('off',.6)]])[0]['suggested_press_edge'])
