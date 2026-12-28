"""Occupancy card migration and the unchanged legacy occupancy runtime."""
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, IsolatedAsyncioTestCase
from unittest.mock import Mock, AsyncMock, patch
from test_runtime import FakeHA, SmartZone, DEFAULTS
from lightlayer_runtime_test.behaviors import migrate_behaviors, normalize_behaviors, motion_runtime_settings, MOTION_FIELDS
from lightlayer_runtime_test.panel_api import _normalized_zone
from lightlayer_runtime_test.visibility import configured_references


def motion(**kw):
    return {'type':'motion','id':'motion1','name':'Occupancy','enabled':True,'motion_entity':'binary_sensor.presence','lux_entity':'sensor.lux','motion_mode':'presence','motion_timeout':.02,'motion_on_brightness':80,'motion_on_transition':1.5,'manual_hold_minutes':0,**kw}


def zone(**kw):
    return {**DEFAULTS,'key':'zone','name':'Kitchen','lights':['light.a'],**kw}


def state(v): return SimpleNamespace(state=v,attributes={})
def event(old,new): return SimpleNamespace(data={'old_state':state(old),'new_state':state(new)})


class MotionModelTests(TestCase):
    def test_alpha16_migration_and_idempotence(self):
        old=zone(behaviors=[],motion_entity='binary_sensor.presence',motion_mode='presence',motion_timeout=0,motion_on_brightness=100,motion_on_transition=1.5,lux_entity='sensor.lux',lux_threshold=25,manual_hold_minutes=0)
        m=migrate_behaviors(old)
        self.assertEqual(m,migrate_behaviors(m))
        self.assertEqual(m['key'],old['key'])
        self.assertEqual(m['motion_entity'],'');self.assertEqual(m['lux_entity'],'')
        self.assertEqual(m['behaviors'][0]['id'],'legacy_motion')
        self.assertEqual(m['behaviors'][0]['type'],'motion')
        normalized=_normalized_zone(m,'zone')
        effective=motion_runtime_settings(normalized)
        for k in MOTION_FIELDS: self.assertEqual(effective[k],old[k],k)
        self.assertEqual(old['motion_entity'],'binary_sensor.presence')
    def test_disable_and_remove_never_resurrect(self):
        raw=zone(behaviors=[motion(enabled=False)],motion_entity='binary_sensor.old')
        saved=_normalized_zone(raw,'zone');self.assertEqual(motion_runtime_settings(saved)['motion_entity'],'')
        self.assertEqual(saved['behaviors'][0]['motion_entity'],'binary_sensor.presence')
        saved['behaviors']=[];saved=_normalized_zone(saved,'zone')
        self.assertEqual(saved['behaviors'],[]);self.assertEqual(motion_runtime_settings(saved)['motion_entity'],'')
    def test_multi_sensor_validation_and_rename(self):
        from lightlayer_runtime_test.registry_sync import rewrite_references
        secondary = 'binary_sensor.second'
        for extra in (['binary_sensor.presence'], [secondary,secondary], ['light.a'], 'bad'):
            with self.assertRaises(ValueError):
                _normalized_zone(zone(behaviors=[motion(motion_additional=extra)]),'zone')
        for n in (False, 1.5, 0, 3):
            with self.assertRaises(ValueError):
                _normalized_zone(zone(behaviors=[motion(motion_additional=[secondary],motion_match='minimum',motion_minimum=n)]),'zone')
        saved=_normalized_zone(zone(behaviors=[motion(motion_additional=[secondary],motion_match='all')]),'zone')
        self.assertEqual(saved, _normalized_zone(saved,'zone'))
        renamed=rewrite_references(saved, secondary, 'binary_sensor.new')
        self.assertEqual(renamed['behaviors'][0]['motion_additional'], ['binary_sensor.new'])
        with self.assertRaises(ValueError):
            rewrite_references(saved, secondary, 'binary_sensor.presence')

    def test_validation(self):
        with self.assertRaises(ValueError): _normalized_zone(zone(behaviors=[motion(),motion(id='two')]),'zone')
        with self.assertRaises(ValueError): _normalized_zone(zone(behaviors=[motion(motion_entity='')]),'zone')
        with self.assertRaises(ValueError): _normalized_zone(zone(behaviors=[motion(motion_entity='light.a')]),'zone')
        with self.assertRaises(ValueError): _normalized_zone(zone(behaviors=[motion(motion_timeout=-1)]),'zone')
        self.assertEqual(_normalized_zone(zone(behaviors=[motion(enabled=False,motion_entity='')]),'zone')['behaviors'][0]['enabled'],False)
    def test_visibility(self):
        z=_normalized_zone(zone(behaviors=[motion(enabled=False)]),'zone')
        refs=configured_references(SimpleNamespace(data={'managed_lights':[z]},options={}))
        self.assertIn('Presence',refs['binary_sensor.presence']['roles']);self.assertIn('Illuminance',refs['sensor.lux']['roles'])
    def test_full_legacy_limit(self):
        rules=[{'id':f'w{i}','name':f'Wake {i}','type':'wake_up','enabled':False} for i in range(40)]
        old=zone(behaviors=rules,motion_entity='binary_sensor.presence')
        self.assertEqual(len(_normalized_zone(migrate_behaviors(old),'zone')['behaviors']),41)


class MotionRuntimeTests(IsolatedAsyncioTestCase):
    def make_zone(self, **kw):
        h=FakeHA();h.states['sensor.lux']=state('1');h.states['binary_sensor.presence']=state('on')
        settings=_normalized_zone(zone(behaviors=[motion(**kw)]),'zone')
        z=SmartZone(h,'demo',settings);z._needs_adopt=False;z._apply_outputs=AsyncMock()
        return h,z
    async def test_presence_threshold_with_missing_votes(self):
        for mode,required in [('any',1),('all',3),('minimum',2)]:
            h,z=self.make_zone(motion_additional=['binary_sensor.b','binary_sensor.c'],
                               motion_match=mode,motion_minimum=2)
            self.assertEqual(z._motion_required,required)
            from itertools import product
            for values in product(['on','off','unavailable'],repeat=3):
                readings=dict(zip(z._motion_ids,values))
                possible={sum(s=='on' or (s=='unavailable' and fallback) for s in values)>=required
                          for fallback in (True,False)}
                expected=None if len(possible)>1 else 'on' if True in possible else 'off'
                self.assertEqual(z._presence_state(readings),expected)
            self.assertEqual(z.extra_state_attributes['occupancy_active_sensors'],['binary_sensor.presence'])
            self.assertEqual(z.extra_state_attributes['occupancy_missing_sensors'],z._motion_ids[1:])

    async def test_multiple_sensors_reentry_hold_and_outage(self):
        h,z=self.make_zone(motion_additional=['binary_sensor.second'])
        a,b=z._motion_ids
        h.states[b]=state('on')
        z._desired_on=True
        def change(eid,value):
            ev=event(h.states[eid].state,value)
            ev.data['entity_id']=eid
            h.states[eid]=state(value)
            z._motion_changed(ev)
        change(a,'off')
        self.assertIsNone(z._motion_task)
        change(b,'off')
        self.assertIsNotNone(z._motion_task)
        await asyncio.sleep(0)
        change(a,'on')
        await asyncio.sleep(.04)
        self.assertTrue(z._desired_on)
        change(a,'off')
        await asyncio.sleep(0)
        change(b,'unavailable')
        await asyncio.sleep(.04)
        self.assertTrue(z._desired_on)
        with patch('lightlayer_runtime_test.light.async_call_later') as timers:
            change(b,'off')
            timers.call_args.args[2](None)
            await z._motion_task
            self.assertFalse(z._desired_on)
            z._manual_until=float('inf')
            change(b,'on')
            self.assertFalse(z._desired_on)

    async def test_queued_sensor_arrivals_only_start_once(self):
        h,z=self.make_zone(motion_additional=['binary_sensor.second'])
        z._motion_snapshot=dict.fromkeys(z._motion_ids,'off')
        z._apply_presence=Mock()
        for eid in z._motion_ids:
            h.states[eid]=state('on')
        for eid in z._motion_ids:
            ev=event('off','on')
            ev.data['entity_id']=eid
            z._motion_changed(ev)
        z._apply_presence.assert_called_once_with('on')

    async def test_explanation_tracks_requests_separately_from_blocks(self):
        h,z=self.make_zone(motion_timeout=20,manual_hold_minutes=5)
        self.assertIsNone(z.extra_state_attributes['last_light_request'])
        h.states['sensor.lux']=state('500')
        z._motion_changed(event('off','on'))
        self.assertEqual(z.extra_state_attributes['last_blocked_request']['event'],'motion_ignored_bright_room')
        await z.async_turn_on()
        await z._active_task
        z._motion_changed(event('on','off'))
        attrs=z.extra_state_attributes
        self.assertEqual(attrs['last_light_request']['reason'],'virtual_light')
        self.assertEqual(attrs['last_blocked_request']['event'],'motion_ignored_manual_override')
        self.assertGreater(attrs['manual_hold_seconds'],290)
        z._record('rule_condition_skipped',condition='condition 2: sensor.private',source='secret',rule='Hall')
        for _ in range(25):
            z._record('output_verified')
        block=z.extra_state_attributes['last_blocked_request']
        self.assertEqual(block['index'],2)
        self.assertNotIn('private',str(block))
        self.assertNotIn('secret',str(block))
        z._record('behavior_wakeup_skipped',reason='manual_override',rule='Alarm')
        self.assertEqual(z.extra_state_attributes['last_blocked_request']['reason'],'manual_override')
        z._record('external_light_state_adopted')
        self.assertEqual(z.extra_state_attributes['last_light_request']['event'],'external_light_state_adopted')

    async def test_vacancy_deadline_clears_on_return(self):
        h,z=self.make_zone(motion_timeout=20)
        z._desired_on=True
        z._motion_changed(event('on','off'))
        self.assertIsNotNone(z.extra_state_attributes['vacancy_off_at'])
        z._motion_changed(event('off','on'))
        self.assertIsNone(z.extra_state_attributes['vacancy_off_at'])
        if z._active_task:
            await z._active_task

    async def test_automation_pause_overlap_cleanup_and_scope(self):
        h,z=self.make_zone()
        _,other=self.make_zone()
        with patch('lightlayer_runtime_test.light.async_call_later',side_effect=lambda *_:Mock()) as timers:
            await z.async_pause_automation('both', 60)
            first=timers.call_args_list[0].args[2]
            scheme=timers.call_args_list[1].args[2]
            await z.async_pause_automation('occupancy',120)
            last=timers.call_args.args[2]
            await z.async_pause_automation('occupancy',10)
            self.assertEqual(timers.call_count,3)
            first(None)
            scheme(None)
            self.assertEqual(z.extra_state_attributes['automation_pauses'],{'occupancy':120})
            self.assertFalse(other.extra_state_attributes['automation_pauses'])
            z._motion_changed(event('off','on'))
            self.assertIsNone(z._motion_task)
            z._stop_runtime()
            last(None)
            self.assertFalse(z._automation_pauses)
            self.assertEqual(timers.call_count,3)

    async def test_automation_pause_keeps_manual_holds_and_off_state(self):
        h,z=self.make_zone()
        z._manual_until=float('inf')
        await z.async_pause_automation()
        await z.async_pause_automation('scheme',5)
        self.assertEqual(z.extra_state_attributes['automation_pauses'],{'occupancy':-1,'scheme':-1})
        self.assertFalse(z.resume_scheme())
        self.assertIn('scheme',z._automation_pauses)
        await z.async_resume_automation('occupancy')
        await z.async_resume_automation('occupancy')
        self.assertEqual(z._manual_until,float('inf'))
        self.assertIn('scheme',z._automation_pauses)
        await z.async_resume_automation()
        self.assertFalse(z._desired_on)
        z._apply_outputs.assert_not_called()

    async def test_automation_expiry_rechecks_vacancy(self):
        h,z=self.make_zone(motion_resume='off')
        h.states['binary_sensor.presence']=state('off')
        z._desired_on=True
        with patch('lightlayer_runtime_test.light.async_call_later') as timers:
            await z.async_pause_automation('occupancy',30)
            z._motion_changed(event('on','off'))
            timers.call_args.args[2](None)
            timers.call_args.args[2](None)
            await z._active_task
            self.assertFalse(z._desired_on)

    async def test_pause_resume_and_stale_vacancy(self):
        h,z=self.make_zone(motion_resume='off', manual_hold_minutes=5)
        z._desired_on=True
        h.states['binary_sensor.presence']=state('off')
        with patch('lightlayer_runtime_test.light.async_call_later') as timers:
            z.suspend_occupancy(15)
            first=timers.call_args.args[2]
            z._motion_changed(event('on','off'))
            await z.async_turn_on()
            await z._active_task
            first(None)
            self.assertTrue(z._desired_on)
            self.assertGreater(z._occupancy_status()['occupancy_suspended_seconds'],800)
            z.suspend_occupancy(0)
            timers.call_args.args[2](None)
            await z._active_task
            self.assertFalse(z._desired_on)

    async def test_manual_expiry_rechecks_presence(self):
        h,z=self.make_zone(manual_hold_minutes=5)
        h.states['binary_sensor.presence']=state('off')
        with patch('lightlayer_runtime_test.light.async_call_later') as timers:
            await z.async_turn_on()
            expire=timers.call_args.args[2]
            await z._active_task
            z._motion_changed(event('on','off'))
            with patch('lightlayer_runtime_test.light.time.monotonic',return_value=z._manual_until+1):
                expire(None)
            self.assertIsNotNone(z._motion_task)
            z._motion_task.cancel()

    async def test_recover_off_after_sensor_flapping(self):
        h,z=self.make_zone()
        z._desired_on=True
        h.states['binary_sensor.presence']=state('off')
        with patch('lightlayer_runtime_test.light.async_call_later',side_effect=lambda *_:Mock()) as timers:
            z._motion_changed(event('on','unknown'))
            z._motion_changed(event('unknown','off'))
            stale=timers.call_args.args[2]
            z._motion_changed(event('off','unavailable'))
            stale(None)
            self.assertIsNone(z._motion_task)
            z._motion_changed(event('unavailable','off'))
            self.assertEqual(timers.call_args.args[1],2)
            timers.call_args.args[2](None)
            await z._motion_task
            await z._active_task
            self.assertFalse(z._desired_on)

    async def test_lux_unavailable_policies(self):
        for mode,expected in [('block',False),('recent',False),('ignore',True),('schedule',False)]:
            h,z=self.make_zone(lux_fallback=mode)
            h.states['sensor.lux']=state('500')
            z._motion_changed(event('off','on'))
            h.states['sensor.lux']=state('unavailable')
            with patch.object(z,'_current_profile',return_value='day'):
                z._motion_changed(event('off','on'))
            self.assertEqual(z._desired_on,expected,mode)
            if z._active_task:
                await z._active_task

    async def test_expired_lux_and_recovery_during_pause(self):
        h,z=self.make_zone(lux_fallback='recent',lux_max_age=1)
        z._last_lux=(0, 1)
        h.states['sensor.lux']=state('unknown')
        with patch('lightlayer_runtime_test.light.time.monotonic',return_value=120):
            z._motion_changed(event('off','on'))
        self.assertFalse(z._desired_on)
        z._lux_changed(event('unknown','5'))
        z.suspend_occupancy(-1)
        z._motion_changed(event('unavailable','on'))
        self.assertIsNone(z._recovery_cancel)
        z.suspend_occupancy(0)
        z._motion_changed(event('off','on'))
        self.assertTrue(z._desired_on)
        await z._active_task

    async def test_stuck_sensor_and_rearm(self):
        h,z=self.make_zone(motion_on_limit=2)
        with patch('lightlayer_runtime_test.light.async_call_later') as later:
            z._motion_changed(event('off','on'))
            await z._active_task
            self.assertAlmostEqual(later.call_args.args[1],120,delta=1)
            expire=later.call_args.args[2]
            z._motion_changed(event('on','off'))
            z._motion_changed(event('off','on'))
            await z._active_task
            later.assert_called_once()
            expire(None)
            await z._active_task
            self.assertFalse(z._desired_on)
            self.assertTrue(any(x['event']=='occupancy_limit_reached' for x in z._events))
            z._motion_changed(event('off','on'))
            self.assertFalse(z._desired_on)
            z._motion_changed(event('unavailable','off'))
            z._motion_changed(event('off','on'))
            await z._active_task
            self.assertTrue(z._desired_on)
            self.assertEqual(later.call_count,2)

    async def test_limit_manual_and_restart(self):
        h,z=self.make_zone(motion_on_limit=2)
        with patch('lightlayer_runtime_test.light.async_call_later') as later:
            z._motion_changed(event('off','on'))
            await z._active_task
            expire=later.call_args.args[2]
            attrs=z._occupancy_status()
            z._set_desired(True,reason='physical')
            await z._active_task
            expire(None)
            self.assertTrue(z._desired_on)
            self.assertIsNone(z._occupancy_started)
            _,restarted=self.make_zone(motion_on_limit=2)
            restarted._desired_on=True
            attrs['occupancy_started']-=75
            restarted._restore_occupancy_limit(attrs)
            self.assertAlmostEqual(later.call_args.args[1],45,delta=1)
            later.call_args.args[2](None)
            await restarted._active_task
            self.assertFalse(restarted._desired_on)
            _,locked=self.make_zone(motion_on_limit=2)
            locked._restore_occupancy_limit(restarted._occupancy_status())
            self.assertTrue(locked._occupancy_locked)

    async def test_default_and_preexisting_manual_on(self):
        for minutes in (0,5):
            _,z=self.make_zone(motion_on_limit=minutes)
            z._desired_on=bool(minutes)
            z._motion_changed(event('off','on'))
            await z._active_task
            self.assertIsNone(z._occupancy_started)

    async def test_presence_timeout_and_return(self):
        h,z=self.make_zone()
        self.assertEqual(z._behaviors.rules,[]) # never run through Wake up / While engine
        z._motion_changed(event('off','on'));await z._active_task
        self.assertTrue(z.is_on);self.assertEqual(z._brightness_pct,80)
        self.assertEqual(z._apply_outputs.await_args.args[:2],(True,1.5))
        h.states['binary_sensor.presence']=state('off');z._motion_changed(event('on','off'));pending=z._motion_task
        h.states['binary_sensor.presence']=state('on');z._motion_changed(event('off','on'));await z._active_task;await asyncio.sleep(.035)
        self.assertTrue(pending.cancelled());self.assertTrue(z.is_on)
        h.states['binary_sensor.presence']=state('off');z._motion_changed(event('on','off'));await z._motion_task;await z._active_task
        self.assertFalse(z.is_on)
    async def test_lux_and_manual_override(self):
        h,z=self.make_zone(manual_hold_minutes=15)
        h.states['sensor.lux']=state('500');z._motion_changed(event('off','on'));self.assertFalse(z.is_on);self.assertIsNone(z._active_task)
        z._set_desired(False,reason='physical');await z._active_task
        h.states['sensor.lux']=state('1');z._motion_changed(event('off','on'));self.assertFalse(z.is_on)
    async def test_disabled_motion_not_subscribed(self):
        h,z=self.make_zone(enabled=False)
        self.assertEqual(z._settings['motion_entity'],'');self.assertEqual(z._settings['lux_entity'],'');self.assertEqual(z._behaviors.rules,[])
