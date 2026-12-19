"""Modular behaviors: mocked HA boundary; actual scheduling/cancellation logic."""
import asyncio
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import patch, Mock
from test_runtime import FakeHA, SmartZone, DEFAULTS
from lightlayer_runtime_test.behaviors import migrate_behaviors,normalize_behaviors,condition_matches,combine_conditions
from lightlayer_runtime_test.panel_api import _normalized_zone
from lightlayer_runtime_test.logic import validate_channel_targets
from lightlayer_runtime_test.visibility import configured_references


def state(value, **attrs): return SimpleNamespace(state=value,attributes=attrs)
def wake(**kw): return {'id':'wake','name':'Alarm','type':'wake_up','trigger':'timestamp','entity_id':'sensor.alarm',**kw}
def while_rule(**kw): return {'id':'while','name':'Warning','type':'while','entity_id':'binary_sensor.bowl','effect':'on',**kw}
def settings(items):
    z={**DEFAULTS,'key':'z','name':'Bedroom','lights':['light.a']}
    z['behaviors']=normalize_behaviors(items,z);return z

class ModelTests(TestCase):
    def test_migration_idempotent(self):
        z={**DEFAULTS,'key':'old','name':'Old','lights':['light.a'],'wakeup_alarm_entity':'sensor.alarm','wakeup_strategy':'native','wakeup_duration_minutes':42,'alert_sensor_entity':'binary_sensor.bowl','alert_light_entity':'light.b','alert_threshold':7}
        m=migrate_behaviors(z); self.assertEqual(m,migrate_behaviors(m));self.assertEqual(z['key'],m['key']);self.assertEqual(m['wakeup_alarm_entity'],'');self.assertEqual(len(m['behaviors']),2)
        n=_normalized_zone(m,'old');self.assertEqual(n['behaviors'][0]['duration_minutes'],42);self.assertEqual(n['behaviors'][0]['strategy'],'stepped');self.assertEqual(n['behaviors'][1]['target'],'light.b');self.assertEqual(n['behaviors'][1]['threshold'],7)
        n['behaviors']=[];self.assertEqual(migrate_behaviors(n)['behaviors'],[])
    def test_multi_condition_hysteresis_and_unknown(self):
        r=settings([while_rule(condition='above',threshold=10,hysteresis=2)])['behaviors'][0]
        self.assertTrue(condition_matches(r,'11'));self.assertFalse(condition_matches(r,'9'));self.assertTrue(condition_matches(r,'9',True));self.assertFalse(condition_matches(r,'7',True));self.assertIsNone(condition_matches(r,'unknown'))
        self.assertIsNone(combine_conditions([True,None]));self.assertFalse(combine_conditions([False,None]));self.assertTrue(combine_conditions([True,None],'any'));self.assertIsNone(combine_conditions([False,None],'any'))
    def test_multiple_rules_and_validation(self):
        z=settings([wake(),wake(id='w2',trigger='sunrise',entity_id=''),while_rule(conditions=[{'entity_id':'binary_sensor.home','condition':'on'}]),while_rule(id='b2',effect='fade_out')]);self.assertEqual(len(z['behaviors']),4)
        with self.assertRaises(ValueError):settings([wake(),wake()])
        with self.assertRaises(ValueError):settings([while_rule(target='light.a',entity_id='light.a')])
        with self.assertRaises(ValueError):settings([while_rule(target='switch.a',effect='blink')])
    def test_visibility_and_ownership(self):
        z=settings([wake(),while_rule(target='light.b',conditions=[{'entity_id':'binary_sensor.home'}])]);other={**DEFAULTS,'key':'other','lights':['light.b']}
        self.assertEqual(validate_channel_targets([z,other]),'overlapping_outputs')
        e=SimpleNamespace(data={'managed_lights':[z]},options={});refs=configured_references(e);self.assertIn('sensor.alarm',refs);self.assertIn('binary_sensor.home',refs);self.assertIn('light.b',refs)

class BehaviorRuntimeTests(IsolatedAsyncioTestCase):
    def zone(self,rules):
        h=FakeHA();h.states['light.a']=state('off',supported_color_modes=['brightness','color_temp'],supported_features=32,min_color_temp_kelvin=1800,max_color_temp_kelvin=6500)
        h.states['binary_sensor.bowl']=state('off');h.states['binary_sensor.home']=state('off')
        z=SmartZone(h,'demo',settings(rules));z._needs_adopt=False; e=z._behaviors;e.initialized=True
        self.addAsyncCleanup(self.cleanup_engine,e);return h,z,e
    async def cleanup_engine(self,e):
        e.close();await asyncio.sleep(0)
    async def test_two_independent_alarm_timers(self):
        h,z,e=self.zone([wake(),wake(id='sun',trigger='sunrise',entity_id='')]);now=datetime.now(timezone.utc)
        h.states['sensor.alarm']=state((now+timedelta(hours=2)).isoformat());h.states['sun.sun']=state('below_horizon',next_rising=(now+timedelta(hours=3)).isoformat())
        with patch('lightlayer_runtime_test.behavior_runtime.async_track_point_in_time',side_effect=lambda *a:Mock()) as track:
            for r in e.rules:e.schedule(r)
            self.assertEqual(track.call_count,2);self.assertEqual(len(e.timers),2)
            h.states['sensor.alarm']=state((now+timedelta(hours=4)).isoformat());e.schedule(e.rules[0]);self.assertEqual(track.call_count,3);self.assertEqual(len(e.timers),2)
    async def test_time_only_entity(self):
        h,z,e=self.zone([wake()]);h.states['sensor.alarm']=state('07:30:00');alarm=e.alarm(e.rules[0]);self.assertIsNotNone(alarm);self.assertGreater(alarm,datetime.now(timezone.utc));self.assertEqual(alarm.hour,7)
    async def test_while_condition_restore(self):
        h,z,e=self.zone([while_rule(conditions=[{'entity_id':'binary_sensor.home'}])]);h.states['binary_sensor.bowl']=state('on');e.evaluate();self.assertIsNone(e.active)
        h.states['binary_sensor.home']=state('on');e.evaluate();await e.task;self.assertEqual(e.active['id'],'while');self.assertEqual(h.services.async_call.await_args.args[:2],('light','turn_on'))
        h.states['binary_sensor.bowl']=state('off');e.evaluate();await e.task;self.assertIsNone(e.active);self.assertEqual(h.services.async_call.await_args.args[:2],('light','turn_off'))
    async def test_manual_interrupt_prevents_further_blink(self):
        h,z,e=self.zone([while_rule(effect='blink',on_seconds=.1,off_seconds=.1)]);h.states['binary_sensor.bowl']=state('on');e.evaluate();await asyncio.sleep(.02);self.assertEqual(h.services.async_call.await_count,1)
        z._sleep_service_called(SimpleNamespace(context=SimpleNamespace(id='external'),data={'domain':'light','service':'turn_on','service_data':{'entity_id':'light.a'}}));self.assertIsNone(e.active);e.evaluate();await asyncio.sleep(.22);self.assertEqual(h.services.async_call.await_count,1)
        h.states['binary_sensor.bowl']=state('off');e.evaluate();h.states['binary_sensor.bowl']=state('on');e.evaluate();await asyncio.sleep(.02);self.assertIsNotNone(e.active);self.assertEqual(h.services.async_call.await_count,2)
    async def test_while_priority_and_wake_cancellation(self):
        h,z,e=self.zone([wake(),while_rule(id='first',effect='on'),while_rule(id='second',entity_id='binary_sensor.home',effect='off')]);e.wake(e.rules[0],datetime.now(timezone.utc)+timedelta(minutes=30));await asyncio.sleep(.01);self.assertEqual(e.active['id'],'wake');self.assertLess(h.services.async_call.await_args.args[2]['brightness_pct'],5)
        h.states['binary_sensor.bowl']=state('on');h.states['binary_sensor.home']=state('on');e.evaluate();await e.task;self.assertEqual(e.active['id'],'first');h.states['binary_sensor.bowl']=state('off');e.evaluate();await asyncio.sleep(.02);self.assertEqual(e.active['id'],'second')
    async def test_external_own_context_ignored(self):
        h,z,e=self.zone([while_rule()]);h.states['binary_sensor.bowl']=state('on');e.evaluate();await e.task
        ctx=h.services.async_call.await_args.kwargs['context'];z._sleep_service_called(SimpleNamespace(context=ctx,data={'domain':'light','service':'turn_on','service_data':{'entity_id':'light.a'}}));self.assertIsNotNone(e.active)
