import ast, sys, types, unittest, asyncio, copy
from pathlib import Path
from datetime import datetime
from types import SimpleNamespace
base=Path('custom_components/lightlayer').resolve()
pkg=types.ModuleType('lightlayer_test');pkg.__path__=[str(base)];sys.modules[pkg.__name__]=pkg
from lightlayer_test.rules import normalize_rules
from lightlayer_test.shared_model import normalize_shared_rules, materialize_channels
from lightlayer_test.discovery import source_identity
from lightlayer_test.rule_conditions import normalize_conditions, ConditionSnapshot, condition_matches, condition_entity_ids
from lightlayer_test.insights import condition_failure, choose_rule
from lightlayer_test.rule_dispatch import RuleDispatch

HALL='light.hallway'
TEMP='sensor.temperature'
SOURCE={'kind':'mqtt_device','device_id':'d','subtype':'double_click'}
STATE={'type':'state','entity_id':HALL,'compare':'is','state':'on'}
NUM={'type':'numeric','entity_id':TEMP,'compare':'below','threshold':20}
TIME={'type':'time','start':'22:00','end':'06:00'}
NOW=datetime(2026,12,18,23,0)
def rule(conditions=None,mode='all',**fixed):
    return {'id':'r','name':'Turn off all','enabled':True,'trigger':{'type':'input','source':source_identity(SOURCE),'gesture':'double'},'action':{'type':'off'},'when':{**fixed,**({'conditions':conditions,'condition_mode':mode} if conditions is not None else {})}}
def zones():
    return [{'key':'hall','name':'Hallway','sources':[SOURCE],'lights':['light.physical_hall'],'relay_outputs':[]},{'key':'bed','name':'Bedroom','sources':[],'lights':['light.physical_bed'],'relay_outputs':[]}]
def failure(w,states,now=NOW,**kw):
    return condition_failure(w,mode=kw.get('mode','home'),profile=kw.get('profile','night'),desired=kw.get('desired',True),elapsed=kw.get('elapsed',100),snapshot=ConditionSnapshot(states,now))

class Validation(unittest.TestCase):
    def test_entity_threshold(self):
        from lightlayer_test.rules import entity_matches
        from lightlayer_test.rule_conditions import snapshot_conditions
        for domain in ('number', 'input_number', 'sensor'):
            key = domain + '.limit'
            numeric = dict(NUM, threshold=key)
            item = normalize_rules([dict(rule([numeric]), trigger=numeric)], [], [])[0]
            trigger = item['trigger']
            ids = condition_entity_ids([item])
            self.assertEqual(ids, {TEMP, key})
            states = {TEMP: SimpleNamespace(state='19'), key: SimpleNamespace(state='20')}
            snap = snapshot_conditions(states.get, ids, NOW)
            self.assertTrue(entity_matches(trigger, '20', '19', states))
            self.assertFalse(entity_matches(trigger, '19', '19', states))
            self.assertFalse(entity_matches(trigger, '21', '20', states))
            for bad in ('18', 'nan', 'inf', 'unavailable', 'unknown', 'abc', None):
                states[key].state = bad
                self.assertFalse(entity_matches(trigger, '20', '19', states))
                self.assertFalse(condition_matches(numeric, snapshot_conditions(states.get, ids, NOW)))
                self.assertTrue(condition_matches(numeric, snap))
        for bad in ('light.x', 'sensor.', '20', 'input_number.a b'):
            numeric = dict(NUM, threshold=bad)
            with self.assertRaises(ValueError):
                normalize_rules([dict(rule(), trigger=numeric)], [], [])
            with self.assertRaises(ValueError):
                normalize_conditions([numeric])

    def test_existing_rules_unchanged(self):
        r=normalize_rules([rule()], [SOURCE],[])[0]
        self.assertEqual(r['when'],{'period':'any','light_state':'any','cooldown':0,'home_mode':'any'})
    def test_normalize_shared_and_materialize(self):
        r=rule([STATE,NUM,TIME],mode='any');r['targets']=['hall','bed']
        validated=normalize_shared_rules([r],zones());self.assertEqual(validated[0]['when']['conditions'],[STATE,NUM,TIME])
        effective=materialize_channels(zones(),validated,[]);self.assertEqual(effective[0]['rules'][0]['when'],effective[1]['rules'][0]['when'])
        self.assertEqual(condition_entity_ids(validated),{HALL,TEMP})
        effective[0]['rules'][0]['when']['conditions'][0]['state']='off'
        self.assertEqual(effective[1]['rules'][0]['when']['conditions'][0]['state'],'on')
    def test_bad_values(self):
        bad=[{}, {'type':'state','entity_id':'invalid','state':'on'}, {**STATE,'state':''},{**STATE,'state':'unavailable'},{**STATE,'compare':'bad'},
             {**NUM,'threshold':True},{**NUM,'threshold':float('nan')},{**NUM,'threshold':None},{**NUM,'compare':'invalid'}, {**TIME,'start':'24:00'},{**TIME,'end':'22:00'},{'type':'template'}]
        for c in bad:
            with self.subTest(c=c),self.assertRaises(ValueError):normalize_conditions([c])
        for raw,mode in [({},'all'),([STATE]*13,'all'),([STATE],'other')]:
            with self.assertRaises(ValueError):normalize_conditions(raw,mode)
    def test_all_any_and_legacy_conditions(self):
        self.assertIsNone(failure(rule([STATE,NUM,TIME])['when'],{HALL:'on',TEMP:'19'}))
        self.assertIsNotNone(failure(rule([STATE,NUM,TIME])['when'],{HALL:'off',TEMP:'19'}))
        self.assertIsNone(failure(rule([STATE,NUM],mode='any')['when'],{HALL:'off',TEMP:'19'}))
        self.assertIsNotNone(failure(rule([STATE,NUM],mode='any')['when'],{HALL:'off',TEMP:'25'}))
        self.assertEqual(failure(rule([STATE],mode='any',light_state='off')['when'],{HALL:'on'}),'light_state')
        self.assertEqual(failure(rule([STATE],mode='any',cooldown=120)['when'],{HALL:'on'}),'cooldown')
    def test_unavailable_fail_closed(self):
        neg={**STATE,'compare':'is_not'}
        for unknown in (None,'unknown','unavailable',''):
            self.assertFalse(condition_matches(neg,ConditionSnapshot({HALL:unknown},NOW)))
            self.assertFalse(condition_matches(STATE,ConditionSnapshot({HALL:unknown},NOW)))
        self.assertFalse(condition_matches(STATE,None))
        self.assertFalse(condition_matches(NUM,ConditionSnapshot({TEMP:'NaN'},NOW)))
        self.assertFalse(condition_matches(NUM,ConditionSnapshot({TEMP:'Infinity'},NOW)))
        self.assertTrue(condition_matches({**NUM,'compare':'at_most'},ConditionSnapshot({TEMP:'20'},NOW)))
    def test_time_window(self):
        for hour,minute,answer in [(21,59,False),(22,0,True),(0,0,True),(5,59,True),(6,0,False),(12,0,False)]:
            self.assertEqual(condition_matches(TIME,ConditionSnapshot({},NOW.replace(hour=hour,minute=minute))),answer)
        normal={'type':'time','start':'07:00','end':'09:00'}
        self.assertTrue(condition_matches(normal,ConditionSnapshot({},NOW.replace(hour=7))))
        self.assertFalse(condition_matches(normal,ConditionSnapshot({},NOW.replace(hour=9))))
    def test_simulation_same_snapshot(self):
        r=normalize_rules([rule([STATE])],[SOURCE],[])[0]
        args=dict(mode='home',profile='night',desired=True,elapsed_for=lambda _:500)
        self.assertEqual(choose_rule([r],r,**args,snapshot=ConditionSnapshot({HALL:'on'},NOW)),(r,None))
        chosen,why=choose_rule([r],r,**args,snapshot=ConditionSnapshot({HALL:'off'},NOW))
        self.assertIsNone(chosen); self.assertIn(HALL,why)
    def test_reference_rename(self):
        # Exercise the actual pure rewrite function without importing HA.
        tree=ast.parse((base/'registry_sync.py').read_text())
        fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='rewrite_references')
        fields=next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_ENTITY_FIELDS' for t in n.targets))
        env={'deepcopy':copy.deepcopy,'source_identity':source_identity}
        exec(compile(ast.Module(body=[fields,fn],type_ignores=[]),'registry_sync.py','exec'),env)
        cfg={'managed_lights':[{'sources':[SOURCE],'rules':[rule([STATE])]}],'shared_behaviors':[rule([STATE])]}
        changed=env['rewrite_references'](cfg,HALL,'light.renamed_hall')
        self.assertEqual(changed['managed_lights'][0]['rules'][0]['when']['conditions'][0]['entity_id'],'light.renamed_hall')
        self.assertEqual(changed['shared_behaviors'][0]['when']['conditions'][0]['entity_id'],'light.renamed_hall')
        self.assertEqual(cfg['shared_behaviors'][0]['when']['conditions'][0]['entity_id'],HALL)

class Dispatch(unittest.IsolatedAsyncioTestCase):
    async def test_real_fire_rule_shared_hallway_first(self):
        # Use the complete runtime so this exercises the actual action dispatch.
        from test_runtime import FakeHA, SmartZone
        actual={HALL:'on','light.bedroom':'on'}
        def get_state(eid):
            return SimpleNamespace(state=actual[eid]) if eid in actual else None
        dispatch=RuleDispatch(get_state,{HALL},lambda:NOW,lambda fn:fn)
        subscriptions=[];unsubs=[]
        async def connect(cb):
            subscriptions.append(cb)
            return lambda:unsubs.append(True)
        records=[]; turned_off=[]
        class Zone(SmartZone):
            def __init__(self,id):
                super().__init__(FakeHA(), 'demo', {'key': id, 'name': id, 'lights': [id]}, dispatch=dispatch)
                self.id=id; self._desired_on=True
            def _current_profile(self):return 'night'
            def _record(self,event,**detail):records.append((self.id,event,detail))
            def _set_desired(self,on,**kw):
                actual[self.id]='on' if on else 'off';self._desired_on=on;turned_off.append(self.id)
        zs=[Zone(HALL),Zone('light.bedroom')]
        cr=normalize_rules([rule([STATE])],[SOURCE],[])[0]
        removers=[]
        for z in zs:
            removers.append(await dispatch.subscribe(('mqtt_device',source_identity(SOURCE)),connect,lambda _msg,z=z:z._fire_rule(cr,reason='physical')))
        self.assertEqual(len(subscriptions),1)
        subscriptions[0]('message 1')
        self.assertEqual(turned_off,[HALL,'light.bedroom'])
        self.assertEqual(actual[HALL],'off')
        actual['light.bedroom']='on'
        subscriptions[0]('message 2')
        self.assertEqual(actual['light.bedroom'],'on')
        self.assertEqual(len(turned_off),2)
        self.assertEqual(sum(event=='rule_condition_skipped' for _,event,_ in records),2)
        actual[HALL]='on'
        subscriptions[0]('message 3')
        self.assertEqual(len(turned_off),4)
        removers[0]();self.assertFalse(unsubs)
        removers[1]();self.assertEqual(unsubs,[True])
    async def test_scheduled_snapshot(self):
        actual={HALL:'on'}
        dispatch=RuleDispatch(lambda e:SimpleNamespace(state=actual[e]),{HALL},lambda:NOW,lambda f:f)
        first=dispatch.time_snapshot(NOW);actual[HALL]='off'
        self.assertEqual(dispatch.time_snapshot(NOW.replace(second=34)),first)
        self.assertEqual(dispatch.time_snapshot(NOW.replace(minute=1)).states[HALL],'off')
    async def test_sync_connect_and_failed_attach(self):
        dispatch=RuleDispatch(lambda e:None,set(),lambda:NOW,lambda f:f)
        def fail(cb):raise ValueError('failed attach')
        with self.assertRaises(ValueError):await dispatch.subscribe('a',fail,lambda _:None)
        seen=[];stopped=[]
        def connect(cb):
            seen.append(cb)
            return lambda:stopped.append(True)
        remove=await dispatch.subscribe('a',connect,lambda msg:seen.append(msg))
        seen[0]('ok');self.assertEqual(seen[-1],'ok')
        remove();remove();self.assertEqual(stopped,[True])

if __name__=='__main__':unittest.main(verbosity=2)
