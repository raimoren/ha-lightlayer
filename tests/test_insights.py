"""Pure model regression tests; run without Home Assistant installed."""
import sys
import types
from pathlib import Path
import unittest
import json
from datetime import datetime
from unittest.mock import Mock
import asyncio

BASE=Path(__file__).resolve().parents[1]/'custom_components'/'lightlayer'
pkg=types.ModuleType('lightlayer_test');pkg.__path__=[str(BASE)];sys.modules['lightlayer_test']=pkg
from lightlayer_test.insights import condition_failure, sequence_plan, choose_rule, static_action_targets, output_owners, validate_tuning, fade_duration
from lightlayer_test.const import DEFAULTS
from lightlayer_test.rules import normalize_rules
from lightlayer_test.shared_model import normalize_shared_rules, materialize_channels
from lightlayer_test.discovery import source_identity
from lightlayer_test.logic import get_profile_name


def settings(**kw): return {**DEFAULTS,'lights':['light.a','light.b'],'relay_outputs':[],**kw}
def rule(**kw): return {'id':'r','name':'Example','trigger':{'type':'home_mode','mode':'away'},'action':{'type':'off'},'when':{},**kw}

class InsightsTests(unittest.TestCase):
    def test_mode_validation(self):
        r=normalize_rules([rule(when={'home_mode':'away'})],[],[])[0]
        self.assertEqual(r['when']['home_mode'],'away');self.assertEqual(r['trigger']['mode'],'away')
    def test_invalid_mode(self):
        with self.assertRaises(ValueError): normalize_rules([rule(when={'home_mode':'other'})],[],[])
        with self.assertRaises(ValueError): normalize_rules([rule(trigger={'type':'home_mode','mode':'other'})],[],[])
    def test_legacy_conditions(self):
        r=normalize_rules([rule(trigger={'type':'time','at':'07:00'})],[],[])[0]
        self.assertEqual(r['when']['home_mode'],'any')
    def test_condition(self):
        for condition, expected in [({'home_mode':'sleep'},'home_mode'),({'period':'day'},'profile'),({'light_state':'off'},'light_state'),({'cooldown':10},'cooldown'),({},None)]:
            self.assertEqual(condition_failure(condition,mode='home',profile='night',desired=True,elapsed=1),expected)
    def test_first_mode_match(self):
        a=rule(id='a',when={'period':'night'});b=rule(id='b',when={});c=rule(id='c')
        picked,err=choose_rule([a,b,c],c,mode='away',profile='day',desired=True,elapsed_for=lambda _:100)
        self.assertEqual(picked['id'],'b');self.assertIsNone(err)
    def test_first_input_match(self):
        t={'type':'input','source':'test','gesture':'toggle'}
        a=rule(id='a',trigger=t);b=rule(id='b',trigger=t)
        picked,_=choose_rule([a,b],b,mode='home',profile='day',desired=False,elapsed_for=lambda _:100)
        self.assertEqual(picked['id'],'a')
    def test_disabled_rule(self):
        self.assertEqual(choose_rule([],rule(enabled=False),mode='home',profile='day',desired=True,elapsed_for=lambda _:100),(None,'disabled'))
    def test_mode_rule_materialization(self):
        zs=[{'key':'a','lights':['light.a']},{'key':'b','lights':['light.b']}]
        r=normalize_shared_rules([{**rule(),'targets':['a','b']}],zs)
        out=materialize_channels(zs,r,[])
        self.assertEqual([z['rules'][0]['trigger']['mode'] for z in out],['away','away']);self.assertNotIn('rules',zs[0])
    def test_per_light_fade(self):
        s=settings(fade_in=2,per_light={'light.a':{'fade_in':7,'fade_out':-1}})
        self.assertEqual(fade_duration(s,'light.a',True),7);self.assertEqual(fade_duration(s,'light.a',False),.6)
        self.assertEqual(fade_duration(s,'light.b',True,3),3)
    def test_tuning_validation(self):
        for bad in [float('nan'),-0.5,61,'2',True]:
            with self.assertRaises(ValueError): validate_tuning({'fade_in':bad})
        validate_tuning({'fade_in':-1,'fade_out':15,'extra_delay_ms':200})
    def test_on_relay_before_bulbs(self):
        s=settings(relay_outputs=['switch.a','switch.b'],relay_delay_ms=100,relay_on_settle_ms=500,delay_ms=200,per_light={'light.b':{'extra_delay_ms':300,'fade_in':4}})
        rows=sequence_plan(s,True)
        self.assertEqual([r['entity'] for r in rows],['switch.a','switch.b','light.a','light.b']);self.assertEqual(rows[2]['start'],.6);self.assertEqual(rows[3]['start'],1.1);self.assertEqual(rows[3]['duration'],4)
    def test_off_waits_longest_fade(self):
        s=settings(relay_outputs=['switch.a'],reverse_off=True,delay_ms=200,per_light={'light.b':{'fade_out':5}})
        rows=sequence_plan(s,False)
        self.assertEqual(rows[0]['entity'],'light.b');self.assertEqual(rows[-1]['entity'],'switch.a');self.assertGreaterEqual(rows[-1]['start'],5)
    def test_capability(self):
        s=settings(per_light={'light.a':{'brightness_scale':50,'kelvin_offset':-500}})
        rows=sequence_plan(s,True,brightness=80,kelvin=3000,states={'light.a':{'state':'off','transition':False,'kelvin':False}})
        self.assertEqual(rows[0]['duration'],0);self.assertEqual(rows[0]['brightness'],40);self.assertIsNone(rows[0]['kelvin'])
    def test_two_step(self):
        rows=sequence_plan(settings(fade_strategy='two_step',fade_start_delay_ms=200),True,states={'light.a':{'state':'off'}})
        self.assertAlmostEqual(rows[0]['duration'],2.2)
    def test_reverse_off(self):
        rows=sequence_plan(settings(delay_ms=200),False)
        self.assertEqual([x['entity'] for x in rows],['light.b','light.a']);self.assertEqual(rows[1]['start'],.2)
    def test_direct_conflict(self):
        cfg={'triggers':[{'entity_id':'light.condition'}],'actions':[{'choose':[{'conditions':[{'entity_id':'light.condition'}],'sequence':[{'action':'light.turn_on','target':{'entity_id':['light.a','light.b']}}]}]}, {'action':'switch.turn_off','target':{'area_id':'kitchen'}}, {'action':'light.turn_on','target':{'entity_id':'{{ target }}'}}]}
        x=static_action_targets(cfg);self.assertEqual(x['entity_id'],{'light.a','light.b'});self.assertEqual(x['area_id'],{'kitchen'})
    def test_ownership_alert_dedup(self):
        z={'key':'z','lights':['light.a'],'alert_light_entity':'light.a'}
        own=output_owners([('e',[z]),('e2',[{'key':'z2','lights':['light.a']}])]);self.assertEqual(len(own['light.a']),2)
    def test_existing_profile_behavior(self):
        self.assertEqual(get_profile_name(settings(schedule_mode='sun_binary'),datetime(2026,1,1,12),sun_above=False),'night')
    def test_no_mutation(self):
        s=settings(per_light={'light.a':{'extra_delay_ms':500}});copy=json.dumps(s,sort_keys=True)
        sequence_plan(s,True);sequence_plan(s,False);self.assertEqual(json.dumps(s,sort_keys=True),copy)

if __name__=='__main__': unittest.main()
