"""Model documentation never replaces local capabilities or learned mapping."""
import unittest
from types import SimpleNamespace
from test_runtime import FakeHA
from lightlayer_runtime_test.matter_catalog import describe, model_for, MODELS
from lightlayer_runtime_test.matter_remote import decode_remote
from lightlayer_runtime_test.control_capabilities import capability_report

def dev(model='BILRESA scroll wheel', firmware='1.9.15', vendor='IKEA'):
    return SimpleNamespace(id='d', name_by_user=None, name='Remote', model=model,
                           model_id=None, manufacturer=vendor, sw_version=firmware)

def endpoint(h, n, events, uid=None, platform='matter'):
    entity=f'event.custom_name_{n}'
    h.states[entity]=SimpleNamespace(state='2026-12-15T00:00:00',attributes={'event_types':events})
    return SimpleNamespace(domain='event',platform=platform,entity_id=entity,
                           unique_id=uid or f'fabric-node-{n}-GenericSwitch-59-0')

class MatterCatalogTests(unittest.TestCase):
    def wheel(self,h):
        return [endpoint(h,n,['multi_press_1','multi_press_2','multi_press_3',
                     *(['long_press','long_release'] if n%3==0 else [])]) for n in range(1,10)]

    def test_wheel_documented_firmware_and_exact_endpoints(self):
        h=FakeHA(); entities=self.wheel(h)
        report=describe(h,dev(),list(reversed(entities)))
        self.assertTrue(report['layout_documented'])
        roles={e['endpoint']:e['role'] for e in report['endpoints']}
        self.assertEqual(roles[1],'wheel_1_up')
        self.assertEqual(roles[2],'wheel_1_down')
        self.assertEqual(roles[9],'wheel_3_press')
        for d, e in [(dev(firmware='1.9.16'),entities),(dev(vendor='Other'),entities),
                     (dev(),entities[:-1]),(dev(),[endpoint(h,1,['multi_press_1'],uid='custom')]+entities[1:])]:
            self.assertFalse(any(x['role'] for x in describe(h,d,e)['endpoints']))

    def test_unknown_and_dual_never_guessed_by_count(self):
        h=FakeHA(); entities=[endpoint(h,n,['multi_press_1','multi_press_2']) for n in (1,2)]
        for d in (dev(model='unknown'),dev(model='E2489')):
            r=describe(h,d,entities)
            self.assertFalse(any(e['role'] for e in r['endpoints']))
            self.assertEqual(len(r['endpoints']),2)
        self.assertIsNone(describe(h,dev(),[endpoint(h,1,['multi_press_1'],platform='mqtt')]))

    def test_single_documented_button_and_initial_only(self):
        h=FakeHA(); d=dev(model='TUO Smart Button',vendor='TUO',firmware='unknown')
        r=describe(h,d,[endpoint(h,1,['multi_press_1','multi_press_2'])])
        self.assertEqual(r['endpoints'][0]['role'],'button_1')
        r=describe(h,d,[endpoint(h,1,['initial_press'])])
        self.assertEqual(r['endpoints'][0]['role'],'button_initial')
        self.assertEqual(decode_remote('button_initial','initial_press'),('toggle',1))
        self.assertIsNone(decode_remote('button_1','initial_press'))
        self.assertIsNone(decode_remote('button_initial','multi_press_1'))
        self.assertIsNone(describe(h,d,[endpoint(h,1,['switch_latched'])])['endpoints'][0]['role'])
        base={'kind':'event','entity_id':'event.a','device_id':'d','remote_role':'button_initial'}
        r=capability_report(base,[],[],['initial_press'])
        self.assertEqual(r['capabilities']['single'],'not_tested')
        self.assertEqual(r['capabilities']['double'],'unavailable')

    def test_catalog_sources_and_exact_match(self):
        self.assertEqual(len(MODELS),6)
        self.assertTrue(all(x['source'].startswith('https://') for x in MODELS))
        self.assertIsNone(model_for(dev(model='BILRESA mystery')))
