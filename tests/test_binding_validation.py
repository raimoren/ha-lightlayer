import ast, copy, sys, types, unittest
from pathlib import Path
from types import SimpleNamespace
base=Path('custom_components/lightlayer').resolve()
pkg=types.ModuleType('lightlayer_test');pkg.__path__=[str(base)];sys.modules[pkg.__name__]=pkg
from lightlayer_test.discovery import source_identity as sid
from lightlayer_test.input_binding_validation import review_input_bindings, apply_shared_rebindings, require_valid_bindings, require_no_new_local_binding_issues
from lightlayer_test.rules import normalize_rules
from lightlayer_test.shared_model import normalize_shared_rules

def mqtt(action,device='old'):return {'kind':'mqtt_device','device_id':device,'subtype':action}
old=mqtt('double_l1')
toggle=mqtt('toggle_l1','new')
new=mqtt('double_l1','new')
other=mqtt('double_l2','new')
def rule(name,source,gesture='double_native',**extra):
    return {'id':name,'name':name,'trigger':{'type':'input','source':sid(source),'gesture':gesture},
            'action':{'type':'off','brightness_pct':0,'kelvin':0,'transition':3},'when':{'period':'night','conditions':[{'type':'state','entity_id':'light.hall','compare':'is','state':'on'}]},'enabled':False,**extra}
def zone(key,sources,rules=(),**extra):
    return {'key':key,'name':key,'sources':sources,'rules':list(rules),'lights':['light.'+key],'relay_outputs':[],**extra}

class Validation(unittest.TestCase):
    def test_shared_claim_does_not_break_other_zone_software_double(self):
        hall=zone('hall',[old])
        bed=zone('bed',[toggle],[rule('bed double',toggle,'double_software',enabled=True)])
        shared=rule('shared toggle',old,'toggle',enabled=True,targets=['hall'])
        rebound=copy.deepcopy(shared);rebound['trigger']['source']=sid(toggle)
        self.assertEqual(review_input_bindings(bed,[hall,bed],[],include_options=False),[])
        with self.assertRaisesRegex(ValueError,'bed double'):
            require_no_new_local_binding_issues([hall,bed],[hall,bed],[shared],[rebound],exclude=('hall',))
        # Unrelated pre-existing problems don't prevent fixing a separate light.
        require_no_new_local_binding_issues([hall,bed],[hall,bed],[rebound],[rebound],exclude=('hall',))

    def test_removed_source_not_removed_rule(self):
        r=rule('double',old)
        draft=zone('hall',[toggle,new],[r])
        snapshot=copy.deepcopy(draft)
        issues=review_input_bindings(draft,[draft],[])
        self.assertEqual(draft,snapshot)
        self.assertEqual(issues[0]['reason'],'missing_input')
        self.assertEqual(issues[0]['name'],'double')
        self.assertTrue(any(o['source']==sid(new) and o['gesture']=='double_native' for o in issues[0]['options']))
        choice=next(o for o in issues[0]['options'] if o['gesture']=='double_native')
        draft['rules'][0]['trigger']['source']=choice['source']
        self.assertEqual(review_input_bindings(draft,[draft],[]),[])
        expected=copy.deepcopy(snapshot['rules'][0]);expected['trigger']['source']=sid(new)
        self.assertEqual(draft['rules'][0],expected)
    def test_missing_native_does_not_silently_change_mode(self):
        draft=zone('hall',[toggle],[rule('double',toggle)])
        i=review_input_bindings(draft,[draft],[])[0]
        self.assertEqual(i['reason'],'unsupported_gesture')
        self.assertEqual([o['gesture'] for o in i['options']],['double_software'])
        self.assertEqual(draft['rules'][0]['trigger']['gesture'],'double_native')
    def test_family_not_other_channel(self):
        draft=zone('hall',[toggle,other],[rule('r',toggle)])
        self.assertEqual(review_input_bindings(draft,[draft],[])[0]['reason'],'unsupported_gesture')
        draft['sources'].append(new)
        self.assertEqual(review_input_bindings(draft,[draft],[]),[])
    def test_shared_requires_exact_native_source(self):
        a,b=zone('hall',[toggle,new]),zone('bed',[])
        r=rule('shared',old,'double',targets=['bed'])
        issues=review_input_bindings(a,[a,b],[r])
        self.assertEqual(issues[0]['scope'],'shared')
        self.assertEqual(issues[0]['options'],[{'source':sid(new),'gesture':'double'}])
        changed=apply_shared_rebindings([r],[a,b],[{'id':'shared','source':sid(new)}])
        expected=copy.deepcopy(r);expected['trigger']['source']=sid(new)
        self.assertEqual(changed,[expected]);self.assertEqual(r['trigger']['source'],sid(old))
        self.assertEqual(review_input_bindings(a,[a,b],changed),[])
        with self.assertRaises(ValueError):apply_shared_rebindings([r],[a,b],[{'id':'shared','source':sid(toggle)}])
        with self.assertRaises(ValueError):apply_shared_rebindings(changed,[a,b],[{'id':'shared','source':sid(new)}])
    def test_shared_still_linked_elsewhere(self):
        a,b=zone('hall',[new]),zone('bed',[old])
        r=rule('shared',old,'double',targets=['bed'])
        self.assertEqual(review_input_bindings(a,[a,b],[r]),[])
    def test_state_and_wildcard(self):
        entity={'kind':'entity','entity_id':'binary_sensor.test'}
        z=zone('hall',[entity],[rule('r',entity,'on')],entity_behavior='toggle')
        self.assertEqual(review_input_bindings(z,[z],[])[0]['reason'],'unsupported_gesture')
        z['entity_behavior']='follow'
        self.assertEqual(review_input_bindings(z,[z],[]),[])
        event={'kind':'event','entity_id':'event.test'}
        z=zone('hall',[event],[rule('r',event)])
        self.assertEqual(review_input_bindings(z,[z],[],{'event.test':['single']} )[0]['reason'],'unsupported_gesture')
        self.assertEqual(review_input_bindings(z,[z],[],{'event.test':['single','double']}),[])
        self.assertEqual(review_input_bindings(z,[z],[],{}),[])
    def test_hold_release_preserved(self):
        hold,release=mqtt('hold_l1','new'),mqtt('release_l1','new')
        r=rule('hold',mqtt('hold_l1'),'long')
        r['action']={'type':'smart_hold','release_source':sid(mqtt('release_l1')),'duration_seconds':7,'minimum_pct':9,'off_at_minimum':False}
        z=zone('hall',[hold,release],[r]);issue=review_input_bindings(z,[z],[])[0]
        self.assertEqual(issue['options'],[{'source':sid(hold),'gesture':'long','release_source':sid(release)}])
        z['rules'][0]['trigger']['source']=sid(hold)
        self.assertEqual(review_input_bindings(z,[z],[])[0]['reason'],'missing_release')
        z['rules'][0]['action']['release_source']=sid(release)
        self.assertEqual(review_input_bindings(z,[z],[]),[])
    def test_tasmota_no_software_double(self):
        src={'kind':'tasmota_action','device_id':'d','topic':'stat/d/RESULT','subtype':'toggle_l1'}
        z=zone('hall',[src],[rule('r',src,'double_software')])
        self.assertEqual(review_input_bindings(z,[z],[])[0]['options'],[])
    def test_shared_claims_prevent_local_software_fallback(self):
        z=zone('hall',[toggle],[rule('r',toggle,'double_software')])
        shared=rule('shared',toggle,'toggle',targets=['hall'],enabled=True)
        self.assertEqual(review_input_bindings(z,[z],[shared])[0]['reason'],'unsupported_gesture')

class Api(unittest.IsolatedAsyncioTestCase):
    async def run_handler(self, operation, *, remap_local=False, replacements=(), remove=(), revision='rev'):
        tree=ast.parse((base/'panel_api.py').read_text())
        names={'_binding_event_types','_review_zone_input_bindings','ws_validate_input_bindings','ws_save_zone'}
        functions=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in names]
        for f in functions:f.decorator_list=[]
        local_rule=rule('local',old)
        shared_rule=rule('shared',old,'double',targets=['bed'])
        original=[zone('hall',[old],[local_rule]),zone('bed',[])]
        draft=copy.deepcopy(original[0]);draft['sources']=[toggle,new]
        if remap_local:draft['rules'][0]['trigger']['source']=sid(new)
        entry=SimpleNamespace(entry_id='entry',data={'shared_behaviors':[shared_rule],'lighting_schemes':[]})
        writes=[];responses={}
        async def write(hass,entry,channels,profiles=None,**extra):writes.append((channels,extra))
        env={'_get_entry':lambda h,e:entry,'_channels':lambda e:copy.deepcopy(original),'_data':lambda e:e.data,'_revision':lambda *args:'rev',
             '_normalized_zone':lambda raw,key:{**raw,'key':key},'should_update_area':lambda *a:False,'_zone_entity_area':lambda *a:'',
             'review_input_bindings':review_input_bindings,'require_valid_bindings':require_valid_bindings,'require_no_new_local_binding_issues':require_no_new_local_binding_issues,'apply_shared_rebindings':apply_shared_rebindings,
             'normalize_rules':normalize_rules,'normalize_shared_rules':normalize_shared_rules,'normalize_shared_profiles':lambda *a:[],
             'assign_shared_profile':lambda p,*a:p,'validate_channel_targets':lambda c:None,'managed_output_conflicts':lambda *a:[],
             'output_conflicts':lambda *a:[],'_write_channels':write,'er':SimpleNamespace(async_get=lambda h:SimpleNamespace(async_get=lambda e:None)),
             'DEFAULTS':{},'DOMAIN':'lightlayer','_LOGGER':SimpleNamespace(exception=lambda *a:None)}
        exec(compile(ast.Module(body=functions,type_ignores=[]),'panel_api.py','exec'),env)
        conn=SimpleNamespace(send_error=lambda i,c,e:responses.update(error=e),send_result=lambda i,r:responses.update(r))
        hass=SimpleNamespace(config_entries=SimpleNamespace(async_entries=lambda d:[]),states={})
        msg={'id':1,'entry_id':'entry','light_key':'hall','zone':draft,'revision':revision,'shared_input_rebindings':list(replacements),'remove_shared_rules':list(remove)}
        await env[operation](hass,conn,msg)
        return responses,writes,entry.data
    async def test_preview_and_save_block(self):
        response,writes,_=await self.run_handler('ws_validate_input_bindings')
        self.assertEqual([i['name'] for i in response['issues']],['local','shared']);self.assertFalse(writes)
        response,writes,_=await self.run_handler('ws_save_zone')
        self.assertIn('local',response['error']);self.assertIn('shared',response['error']);self.assertFalse(writes)
    async def test_save_cannot_remove_rules(self):
        response,writes,_=await self.run_handler('ws_save_zone',remove=['shared'],remap_local=True)
        self.assertIn('no longer removes',response['error']);self.assertFalse(writes)
    async def test_explicit_rebind_atomic(self):
        response,writes,original=await self.run_handler('ws_save_zone',remap_local=True,replacements=[{'id':'shared','source':sid(new)}])
        self.assertNotIn('error',response);self.assertEqual(len(writes),1)
        self.assertEqual(writes[0][0][0]['rules'][0]['trigger']['source'],sid(new))
        self.assertEqual(writes[0][1]['shared_behaviors'][0]['trigger']['source'],sid(new))
        self.assertEqual(writes[0][1]['shared_behaviors'][0]['when'],normalize_shared_rules(original['shared_behaviors'],[zone('hall',[old]),zone('bed',[])])[0]['when'])
        self.assertEqual(original['shared_behaviors'][0]['trigger']['source'],sid(old))
    async def test_stale_revision(self):
        response,writes,_=await self.run_handler('ws_save_zone',remap_local=True,replacements=[{'id':'shared','source':sid(new)}],revision='stale')
        self.assertIn('Another browser',response['error']);self.assertFalse(writes)

if __name__=='__main__':unittest.main(verbosity=2)
