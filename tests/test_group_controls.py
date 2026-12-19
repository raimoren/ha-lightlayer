import sys,types,unittest
from pathlib import Path
base=Path('custom_components/lightlayer').resolve();pkg=types.ModuleType('lightlayer_test');pkg.__path__=[str(base)];sys.modules[pkg.__name__]=pkg
from lightlayer_test.discovery import gesture_source_key,learn_input
from lightlayer_test.rules import normalize_rules

def mqtt(action,dev='d'):return {'kind':'mqtt_device','device_id':dev,'subtype':action}
def event(action):return {'kind':'event','entity_id':'event.remote','event_type':action}
class Tests(unittest.TestCase):
 def test_channel_family(self):
  a=mqtt('toggle_l1');self.assertEqual({gesture_source_key(mqtt(g+'_l1')) for g in ['toggle','double','triple','hold','release']},{gesture_source_key(a)});self.assertNotEqual(gesture_source_key(a),gesture_source_key(mqtt('triple_l2')))
 def test_named_button_family(self):
  a=mqtt('single_left');candidates=[mqtt('double_left'),mqtt('triple_left'),mqtt('hold_left'),mqtt('release_left'),mqtt('double_right'),mqtt('triple_right'),mqtt('double_left','e')];items,status=learn_input([a,a,a],[],candidates);self.assertEqual(status,'verified');self.assertEqual({s['subtype'] for s in items},{'single_left','double_left','triple_left','hold_left','release_left'})
 def test_ambiguous_alias(self):
  a=mqtt('toggle_l1');items,status=learn_input([a,a,a],[],[mqtt('double_l1'),mqtt('double_click_l1'),mqtt('triple_l1')]);self.assertEqual({s['subtype'] for s in items},{'toggle_l1','triple_l1'})
 def test_matter_family(self):
  self.assertEqual(len({gesture_source_key(event(g)) for g in ['multi_press_1','multi_press_2','multi_press_3','long_press','long_release']}),1)
if __name__=='__main__':unittest.main()
