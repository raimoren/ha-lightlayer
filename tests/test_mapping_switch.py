import sys, types, unittest, copy, ast, asyncio, json, hashlib
from pathlib import Path
base=Path('custom_components/lightlayer').resolve()
pkg=types.ModuleType('lightlayer_test');pkg.__path__=[str(base)];sys.modules[pkg.__name__]=pkg
import test_runtime  # install the shared HA test doubles without replacing Store
from lightlayer_test.mapping_switch import replacement_plan, endpoint_matches
from lightlayer_test.discovery import source_identity,gesture_source_key
from lightlayer_test.switch_presets import recipe_source_variants,recipe_content_key
from lightlayer_test.switch_catalog import preset_key,validate_preset,fingerprint_key
from lightlayer_test.switch_library import observed_modes
from lightlayer_test.input_binding_validation import require_no_new_local_binding_issues
from lightlayer_test.rules import normalize_rules
from lightlayer_test.shared_model import normalize_shared_rules

def src(action, dev='dev'): return {'kind':'mqtt_device','device_id':dev,'subtype':action}
def raw(action): return {'kind':'z2m_action','topic':'zigbee2mqtt/office','subtype':action}
def rule(s,g='toggle',name='Single',action='toggle'):
 return {'id':name,'name':name,'enabled':True,'trigger':{'type':'input','source':source_identity(s),'gesture':g},'action':{'type':action},'when':{}}
FP={'manufacturer':'SONOFF','model':'ZBMINIR2','model_id':'ZBMINIR2','hardware':'','firmware':'1.0','integrations':['mqtt']}
def preset(mode='pulse',actions=None,gesture='single'):
 return dict(device=FP,kind='mqtt_device',actions=actions or ['toggle_l1'],button='',domain='',entity_marker='',edge=None,gesture=gesture,window_ms=650,gap_ms=50,modes={'external_trigger_mode':[mode]},origin='learned')
def zone(sources,rules=None):
 return {'key':'office','name':'Office','sources':sources,'rules':rules or [],'relay_outputs':['switch.office'],'lights':[],'recipe_links':[],'entity_behavior':'toggle','default_when_enabled':True,'day_brightness':80}
def plan(z,new,p=None,shared=None,others=None):
 p=p or preset()
 return replacement_plan([z]+(others or []),shared or [],z['key'],gesture_source_key(z['sources'][0]),new,preset_key(p),recipe_content_key(p),p)
class Tests(unittest.TestCase):
 def test_remap_retains_explicit_gesture_exposure(self):
  old = dict(src('on_l1'), expose_gestures=True, gesture_mode='software')
  updated, _, _ = plan(zone([old]), [src('toggle_l1')])
  self.assertTrue(updated[0]['sources'][0]['expose_gestures'])
  self.assertEqual(updated[0]['sources'][0]['gesture_mode'], 'software')
 def test_replace(self):
  old=src('on_l1');off=src('off_l1');other=src('toggle_l2')
  z=zone([old,off,other],[rule(old)]);before=copy.deepcopy(z)
  updated,shared,diff=plan(z,[src('toggle_l1')])
  self.assertEqual(z,before)
  self.assertEqual([x['subtype'] for x in updated[0]['sources']],['toggle_l1','toggle_l2'])
  self.assertEqual(updated[0]['rules'][0]['trigger']['source'],source_identity(src('toggle_l1')))
  self.assertEqual(updated[0]['rules'][0]['action'],z['rules'][0]['action'])
  self.assertEqual(updated[0]['relay_outputs'],z['relay_outputs'])
  self.assertEqual(len(updated[0]['recipe_links']),1)
  self.assertEqual(len(diff['rules']),1)
  normalize_rules(updated[0]['rules'],updated[0]['sources'],updated[0]['relay_outputs'])
 def test_double_software_to_native(self):
  old=src('toggle_l1');z=zone([old],[rule(old,'double_software','Double','off')])
  pp=preset(actions=['single_l1','double_l1'],gesture='native')
  updated,_,_=plan(z,[src('single_l1'),src('double_l1')],pp)
  self.assertEqual(updated[0]['rules'][0]['trigger']['gesture'],'double_native')
  self.assertEqual(updated[0]['rules'][0]['trigger']['source'],source_identity(src('double_l1')))
 def test_single_downgrade_blocked(self):
  old=src('toggle_l1')
  with self.assertRaisesRegex(ValueError,'double-press'):
   plan(zone([old],[rule(old,'double_native')]),[src('single_l1')])
 def test_other_channel_blocked(self):
  with self.assertRaisesRegex(ValueError,'same physical input'):
   plan(zone([src('on_l1')]),[src('toggle_l2')])
 def test_other_device_blocked(self):
  self.assertFalse(endpoint_matches([src('on_l1')],[src('toggle_l1','another')]))
 def test_cross_transport(self):
  self.assertTrue(endpoint_matches([src('on_l1')],[raw('toggle_l1')]))
  self.assertFalse(endpoint_matches([src('on_l1')],[raw('toggle_l2')]))
  self.assertFalse(endpoint_matches([src('on')],[raw('toggle')]))
 def test_shared_rule(self):
  old=src('single_l1');z=zone([old]);target=zone([src('toggle_l2')]);target['key']='target';target['relay_outputs']=['switch.other']
  shared=[{**rule(old,'toggle','Shared'), 'targets':['target']}]
  updated,shared_after,diff=plan(z,[src('toggle_l1')],shared=shared,others=[target])
  self.assertEqual(shared_after[0]['trigger']['source'],source_identity(src('toggle_l1')))
  self.assertEqual(shared_after[0]['targets'],['target'])
  self.assertEqual(updated[1],target)
  normalize_shared_rules(shared_after,updated)
  self.assertTrue(diff['rules'][0]['shared'])
 def test_collision(self):
  a,b=src('on_l1'),src('off_l1')
  with self.assertRaisesRegex(ValueError,'distinct behavior inputs'):
   plan(zone([a,b],[rule(a,'toggle','First'),rule(b,'toggle','Second')]),[src('toggle_l1')])
 def test_mode_only_relink(self):
  a=src('toggle_l1');z=zone([a])
  old=preset('edge')
  z['recipe_links']=[{'group':gesture_source_key(a),'preset_id':preset_key(old),'revision':recipe_content_key(old),'policy':'review','baseline':[[source_identity(a),'','']]}]
  updated,_,_=plan(z,[a],preset('pulse'))
  self.assertEqual(updated[0]['recipe_links'][0]['preset_id'],preset_key(preset('pulse')))
 def test_backend_options(self):
  old=src('on_l1');z=zone([old],[rule(old)]);entry={'managed_lights':[z],'shared_behaviors':[]}
  fp=copy.deepcopy(FP);info={'id':'dev','name':'Switch','fingerprint':fp,'settings':{'select.mode_external_trigger_mode':'pulse'},'sources':[src('toggle_l1')],'converter_device':None,'mqtt_topic':None}
  pp=preset()
  class Lib:
   async def snapshot(self): return [preset('edge'),pp]
  class Registry:
   def async_get(self,x): return None
  class ER:
   @staticmethod
   def async_get(h): return Registry()
  async def device(h,id): return info
  async def catalog(h): return {'presets':[]}
  def revision(z,r,p,c): return hashlib.sha256(json.dumps([z,r,p,c],sort_keys=True).encode()).hexdigest()
  env=dict(deepcopy=copy.deepcopy, _channels=lambda e:copy.deepcopy(e['managed_lights']),_data=lambda e:e,_revision=revision,gesture_source_key=gesture_source_key,er=ER,_device_info=device,observed_modes=observed_modes,preset_library=lambda h:Lib(),community_catalog=catalog,validate_preset=validate_preset,fingerprint_key=fingerprint_key,preset_key=preset_key,recipe_content_key=recipe_content_key,recipe_source_variants=recipe_source_variants,endpoint_matches=endpoint_matches,replacement_plan=replacement_plan,_normalized_zone=lambda z,k:z,normalize_shared_rules=normalize_shared_rules,require_no_new_local_binding_issues=require_no_new_local_binding_issues,_binding_event_types=lambda *a:{},sha256=hashlib.sha256,json=json)
  fn=next(f for f in ast.parse((base/'panel_api.py').read_text()).body if isinstance(f,ast.AsyncFunctionDef) and f.name=='_mapping_switch_options')
  exec(compile(ast.Module(body=[fn],type_ignores=[]),'test_backend','exec'),env)
  async def run():
   result,plans=await env['_mapping_switch_options'](None,entry,'dev','office',gesture_source_key(old))
   self.assertEqual(len(result['options']),1)
   option=result['options'][0]
   self.assertEqual(option['preset_id'],preset_key(pp))
   self.assertEqual(plans[option['plan_hash']][0][0]['sources'][0]['subtype'],'toggle_l1')
   info['settings']['select.mode_external_trigger_mode']='edge'
   again,newplans=await env['_mapping_switch_options'](None,entry,'dev','office',gesture_source_key(old))
   self.assertNotIn(option['plan_hash'],newplans)
  asyncio.run(run())
if __name__=='__main__':unittest.main(verbosity=2)
