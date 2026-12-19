import importlib.util
import unittest
from pathlib import Path
from types import SimpleNamespace
p=Path('custom_components/lightlayer/z2m_input.py')
spec=importlib.util.spec_from_file_location('z2m_names',p)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
resolve=module.linked_topic_device_ids
A='0x0000000000000001'; B='0x0000000000000002'
TOPIC='zigbee2mqtt/FIXTURE_CORRIDOR_SWITCH_TOPIC'
def dev(id,ieee,name='Same display name'):
    return SimpleNamespace(id=id,identifiers={('mqtt',ieee)},connections=set(),name=name)
def row(ieee,name='FIXTURE_CORRIDOR_SWITCH_TOPIC'):
    return {'ieee_address':ieee,'friendly_name':name}
class Test(unittest.TestCase):
    def test_exact_ieee(self):
        self.assertEqual(resolve([dev('hall',A,'Renamed in HA'),dev('office',B)],[row(A),row(B,'Office')],{TOPIC}),{'hall':TOPIC})
    def test_never_guess_from_name(self):
        self.assertEqual(resolve([dev('office',B,'FIXTURE_CORRIDOR_SWITCH_TOPIC')],[row(A)],{TOPIC}),{})
    def test_duplicate_ieee(self):
        self.assertEqual(resolve([dev('hall',A)],[row(A),row(A,'Different')],{TOPIC}),{})
    def test_duplicate_topic(self):
        self.assertEqual(resolve([dev('hall',A)],[row(A),row(B)],{TOPIC}),{})
    def test_duplicate_registry_owner(self):
        self.assertEqual(resolve([dev('hall',A),dev('other',A)],[row(A)],{TOPIC}),{})
    def test_unavailable_or_unlinked(self):
        for bridge,topics in [(None,{TOPIC}),([row(A)],set()),([row(A)],{'zigbee2mqtt/old_name'})]:
            self.assertEqual(resolve([dev('hall',A)],bridge,topics),{})
    def test_nested_friendly_name(self):
        self.assertEqual(resolve([dev('hall',A)],[row(A,'floor/hall')],{'zigbee2mqtt/floor/hall'}),{'hall':'zigbee2mqtt/floor/hall'})
if __name__=='__main__':unittest.main(verbosity=2)
