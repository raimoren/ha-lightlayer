"""Conservative learned recipe rollout planning."""
from copy import deepcopy
import unittest
from test_runtime import FakeHA
from lightlayer_runtime_test.switch_presets import recipe_update_for_zone

def src(device,subtype):
    return {'kind':'mqtt_device','device_id':device,'subtype':subtype}

def zone(source):
    from lightlayer_runtime_test.discovery import source_identity
    return {'key':'a','name':'Bedroom','sources':[source],
        'rules':[{'id':'r','name':'Fade','enabled':False,'trigger':{'type':'input','source':source_identity(source),'gesture':'double_auto'},'when':{'light_state':'on'},'action':{'type':'slow_off','duration_seconds':60}}],
        'double_press_window_ms':725,'double_press_debounce_ms':45,'lights':['light.a']}

class RecipeRolloutTests(unittest.TestCase):
    def test_native_add_and_rule_change_without_mutating_current(self):
        z=zone(src('d2','toggle'));before=deepcopy(z)
        out=recipe_update_for_zone(z,{'gesture':'native'},[src('d2','toggle'),src('d2','double_click')])
        self.assertIsNotNone(out)
        new,summary=out
        self.assertEqual(z,before)
        self.assertEqual(len(new['sources']),2)
        self.assertEqual(new['sources'][1]['device_id'],'d2')
        self.assertEqual(new['rules'][0]['trigger']['gesture'],'double_native')
        for k in ('enabled','when','action','name','id'):
            self.assertEqual(new['rules'][0][k],z['rules'][0][k])
        self.assertEqual(new['double_press_window_ms'],725)
        self.assertEqual(new['double_press_debounce_ms'],45)
        self.assertEqual(summary['added'],['double_click'])
        self.assertEqual(len(summary['rules']),1)
        same,summary=recipe_update_for_zone(new,{'gesture':'native'},[src('d2','toggle'),src('d2','double_click')])
        self.assertEqual(same,new);self.assertEqual(summary['added'],[]);self.assertEqual(summary['rules'],[])

    def test_wrong_device_channel_transport_not_matched(self):
        for other in (src('d1','toggle'),src('d2','single_l2'),{'kind':'z2m_action','topic':'zigbee2mqtt/d2','subtype':'toggle'}):
            self.assertIsNone(recipe_update_for_zone(zone(other),{'gesture':'native'},[src('d2','toggle'),src('d2','double_click')]))
        z=zone(src('d2','single_l1'))
        self.assertIsNone(recipe_update_for_zone(z,{'gesture':'native'},[src('d2','single_l2'),src('d2','double_l2')]))

    def test_single_only_does_not_remove_existing_double_rule(self):
        z=zone(src('d2','toggle'));z['sources'][0]['preferred_double']='native'
        new,summary=recipe_update_for_zone(z,{'gesture':'single'},[src('d2','toggle')])
        self.assertEqual(new,z)
        self.assertEqual(summary['rules'],[])

    def test_follow_state_is_not_silently_changed(self):
        z=zone({'kind':'entity','entity_id':'binary_sensor.press','press_edge':'both'})
        z['entity_behavior']='follow'
        self.assertIsNone(recipe_update_for_zone(z,{'gesture':'software'},[{'kind':'entity','entity_id':'binary_sensor.press','press_edge':'on'}]))

class RecipeRolloutAPITests(unittest.IsolatedAsyncioTestCase):
    async def test_preview_scopes_model_firmware_mode_and_apply_rechecks(self):
        from unittest.mock import AsyncMock, Mock, patch
        from lightlayer_runtime_test import panel_api as api
        from lightlayer_runtime_test.const import DEFAULTS
        from lightlayer_runtime_test.switch_presets import preset_key
        from types import SimpleNamespace
        h=FakeHA();h.config_entries.async_reload=AsyncMock(return_value=True)
        preset={'device':{'manufacturer':'SONOFF','model':'ZBMINIR2','model_id':'ZBMINIR2','hardware':'A','firmware':'1.1.1','integrations':['mqtt']},'kind':'mqtt_device','actions':['toggle','double_click'],'button':'','domain':'','entity_marker':'','edge':None,'gesture':'native','window_ms':650,'gap_ms':50,'modes':{'external_trigger_mode':['pulse']},'origin':'learned'}
        zones=[]
        for key in ('current','match','other_firmware','other_mode','other_channel','also_match','needs_event'):
            z=zone(src(key,'toggle' if key!='other_channel' else 'toggle_l2'))
            z={**DEFAULTS,**z,'key':key,'name':key,'lights':['light.'+key]}
            zones.append(z)
        h.entry.data={'managed_lights':zones}
        def fp(dev,_):return {**preset['device'],'firmware':'1.2.0' if dev.id=='other_firmware' else '1.1.1'}
        async def info(_h,id):
            return {'id':id,'name':id,'fingerprint':fp(SimpleNamespace(id=id),[]),'settings':{'select.external_trigger_mode':'edge' if id=='other_mode' else 'pulse'},'sources':[src(id,'toggle')]+([] if id=='needs_event' else [src(id,'double_click')])}
        args={'id':1,'entry_id':'demo','preset_id':preset_key(preset),'exclude_light_key':'current'}
        c=Mock()
        with patch.object(api,'preset_library',return_value=SimpleNamespace(snapshot=AsyncMock(return_value=[preset]))),patch.object(api,'_device_info_static',side_effect=lambda h,id:(SimpleNamespace(id=id),[],{},[])),patch.object(api,'_device_entities',return_value=[]),patch.object(api,'device_fingerprint',side_effect=fp),patch.object(api,'_device_info',side_effect=info):
            await api.ws_recipe_updates_preview(h,c,args)
            c.send_error.assert_not_called();plan=c.send_result.call_args.args[1]
            self.assertEqual([x['key'] for x in plan['candidates']],['match','also_match','needs_event'])
            self.assertEqual(plan['candidates'][-1]['status'],'needs_event')
            self.assertEqual(plan['candidates'][-1]['pending'][0]['actions'],['double_click'])
            h.config_entries.async_reload.assert_not_called()
            self.assertEqual(h.entry.options,{})
            invalid={**args,'revision':plan['revision'],'plan_hash':plan['plan_hash'],'light_keys':['other_mode']}
            await api.ws_recipe_updates_apply(h,c,invalid)
            c.send_error.assert_called_once();h.config_entries.async_reload.assert_not_called()
            c.reset_mock()
            valid={**invalid,'light_keys':['match']}
            await api.ws_recipe_updates_apply(h,c,valid)
            c.send_error.assert_not_called();c.send_result.assert_called_once_with(1,{'changed':1})
            after=h.entry.options['managed_lights']
            self.assertEqual(after[0],zones[0]);self.assertEqual(after[2:],zones[2:])
            self.assertEqual(after[1]['rules'][0]['trigger']['gesture'],'double_native')
            self.assertEqual(after[1]['rules'][0]['action'],zones[1]['rules'][0]['action'])
            self.assertEqual(after[1]['rules'][0]['enabled'],zones[1]['rules'][0]['enabled'])
            h.config_entries.async_reload.assert_awaited_once()
            h.services.async_call.assert_not_called()
            c.reset_mock()
            await api.ws_recipe_updates_apply(h,c,valid)
            c.send_error.assert_called_once();self.assertEqual(h.config_entries.async_reload.await_count,1)

    async def test_bundled_mapping_availability_and_explicit_firmware_override(self):
        from unittest.mock import AsyncMock, Mock, patch
        from lightlayer_runtime_test import panel_api as api
        from lightlayer_runtime_test.const import DEFAULTS
        from lightlayer_runtime_test.switch_presets import preset_key
        from types import SimpleNamespace
        h=FakeHA();h.config_entries.async_reload=AsyncMock(return_value=True)
        preset={'device':{'manufacturer':'SONOFF','model':'ZBMINIR2','model_id':'ZBMINIR2','hardware':'A','firmware':'1.1.1','integrations':['mqtt']},'kind':'mqtt_device','actions':['toggle','double_click'],'button':'','domain':'','entity_marker':'','edge':None,'gesture':'native','window_ms':650,'gap_ms':50,'modes':{'external_trigger_mode':['pulse']},'origin':'community'}
        devices={}
        for key in ('exact','already','old_firmware','wrong_mode','wrong_hardware','unlinked','missing_action','wrong_channel','unknown_firmware'):
            devices[key]=SimpleNamespace(id=key,manufacturer='SONOFF',model='ZBMINIR2',model_id='ZBMINIR2',name=key,name_by_user=None)
        fp_map={k:{**preset['device']} for k in devices}
        fp_map['old_firmware']['firmware']='1.0.0'
        fp_map['wrong_hardware']['hardware']='B'
        fp_map['unknown_firmware']['firmware']=''
        fp_map['wrong_mode']['firmware']='1.0.0'
        zones=[]
        for key in devices:
            if key=='unlinked':continue
            z={**DEFAULTS,**zone(src(key,'toggle_l2' if key=='wrong_channel' else 'toggle')),'key':key,'name':key,'lights':['light.'+key]}
            if key=='already':
                z,_=recipe_update_for_zone(z,preset,[src(key,'toggle'),src(key,'double_click')])
            zones.append(z)
        h.entry.data={'managed_lights':zones}
        async def info(_h,id):
            return {'id':id,'name':id,'fingerprint':fp_map[id],'settings':{'select.external_trigger_mode':'edge' if id=='wrong_mode' else 'pulse'},'sources':[src(id,'toggle')]+([] if id=='missing_action' else [src(id,'double_click')])}
        catalog={'available':True,'presets':[{'source':'lab-1','recipe':preset}]}
        local=AsyncMock(return_value=[])
        args={'id':1,'entry_id':'demo','preset_id':preset_key(preset),'exclude_light_key':''}
        c=Mock()
        with patch.object(api,'community_catalog',AsyncMock(return_value=catalog)),patch.object(api,'preset_library',return_value=SimpleNamespace(snapshot=local,converter_reviews=AsyncMock(return_value=[]))),patch.object(api.dr,'async_get',return_value=SimpleNamespace(devices=devices)),patch.object(api,'_device_info_static',side_effect=lambda h,id:(devices[id],[],{},[])),patch.object(api,'_device_entities',return_value=[]),patch.object(api,'device_fingerprint',side_effect=lambda dev,_:fp_map[dev.id]),patch.object(api,'_device_info',side_effect=info):
            await api.ws_recipe_updates_available(h,c,args)
            c.send_error.assert_not_called();summary=c.send_result.call_args.args[1]
            self.assertEqual(summary['update_count'],1)
            self.assertEqual(summary['needs_event_count'],1)
            self.assertEqual(summary['firmware_review_count'],1)
            self.assertEqual(summary['offers'][0]['origin'],'community')
            self.assertEqual(summary['alternatives'],[])
            h.config_entries.async_reload.assert_not_called()
            self.assertEqual(h.entry.options,{})
            c.reset_mock()
            await api.ws_recipe_updates_preview(h,c,args)
            c.send_error.assert_not_called();strict=c.send_result.call_args.args[1]
            self.assertEqual({x['key']:x['status'] for x in strict['candidates']},{'exact':'update','already':'unchanged','missing_action':'needs_event'})
            reasons={x['name']:x['reason'] for x in strict['excluded_devices']}
            self.assertEqual(reasons,{'old_firmware':'firmware','unknown_firmware':'identity','unlinked':'not_linked','wrong_channel':'endpoint','wrong_hardware':'identity','wrong_mode':'input_mode'})
            c.reset_mock()
            await api.ws_recipe_updates_preview(h,c,{**args,'allow_firmware_mismatch':True})
            c.send_error.assert_not_called();preview=c.send_result.call_args.args[1]
            by_key={x['key']:x for x in preview['candidates']}
            self.assertEqual(set(by_key),{'exact','already','old_firmware','missing_action'})
            self.assertEqual(by_key['old_firmware']['firmware_exceptions'],[{'device':'old_firmware','actual':'1.0.0','expected':'1.1.1'}])
            self.assertNotEqual(strict['plan_hash'],preview['plan_hash'])
            c.reset_mock()
            apply={**args,'revision':preview['revision'],'plan_hash':preview['plan_hash'],'light_keys':['old_firmware']}
            # The explicit permission must be present in both preview and apply.
            await api.ws_recipe_updates_apply(h,c,apply)
            c.send_error.assert_called_once();h.config_entries.async_reload.assert_not_called()
            c.reset_mock()
            # A different firmware from the one actually reviewed must invalidate the plan.
            fp_map['old_firmware']['firmware']='1.0.2'
            await api.ws_recipe_updates_apply(h,c,{**apply,'allow_firmware_mismatch':True})
            c.send_error.assert_called_once();h.config_entries.async_reload.assert_not_called()
            c.reset_mock()
            fp_map['old_firmware']['firmware']='1.0.0'
            await api.ws_recipe_updates_apply(h,c,{**apply,'allow_firmware_mismatch':True})
            c.send_error.assert_not_called()
            updated={z['key']:z for z in h.entry.options['managed_lights']}
            self.assertEqual(updated['old_firmware']['sources'][1]['device_id'],'old_firmware')
            self.assertEqual(updated['old_firmware']['rules'][0]['trigger']['gesture'],'double_native')
            for z in zones:
                if z['key']!='old_firmware':self.assertEqual(updated[z['key']],z)
            h.config_entries.async_reload.assert_awaited_once()
            h.services.async_call.assert_not_called()
            c.reset_mock()
            # Locally learned recipe wins recommendations, release remains an alternative.
            local.return_value=[{**preset,'origin':'learned','gesture':'software','actions':['toggle']}]
            await api.ws_recipe_updates_available(h,c,args)
            c.send_error.assert_not_called();summary=c.send_result.call_args.args[1]
            self.assertEqual([x['origin'] for x in summary['offers']],['learned'])
            self.assertEqual([x['origin'] for x in summary['alternatives']],['community'])

    async def test_default_single_recipe_is_not_an_update(self):
        z=zone(src('d1','toggle'))
        new,summary=recipe_update_for_zone(z,{'gesture':'single'},[src('d1','toggle')])
        self.assertEqual(new,z)
        self.assertEqual(summary['input_updates'],0)


    async def test_same_converter_actions_match_across_transports_without_relinking(self):
        from unittest.mock import AsyncMock, Mock, patch
        from lightlayer_runtime_test import panel_api as api
        from lightlayer_runtime_test.const import DEFAULTS
        from lightlayer_runtime_test.switch_presets import preset_key, matching_presets, recipe_source_variants
        from types import SimpleNamespace
        h=FakeHA();h.config_entries.async_reload=AsyncMock(return_value=True)
        preset={'device':{'manufacturer':'SONOFF','model':'Zigbee smart switch','model_id':'ZBMINIR2','hardware':'16','firmware':'1.1.1','integrations':['mqtt']},'kind':'mqtt_device','actions':['toggle','double_click'],'button':'','domain':'','entity_marker':'','edge':None,'gesture':'native','window_ms':650,'gap_ms':50,'modes':{'external_trigger_mode':['pulse']},'origin':'learned'}
        names=('bedroom','kidsroom','needs_update','mixed','missing_trigger','unverified')
        devices={k:SimpleNamespace(id=k,manufacturer='SONOFF',model='Zigbee smart switch',model_id='ZBMINIR2',name=k,name_by_user=None) for k in names}
        def raw(k,a):return {'kind':'z2m_action','topic':'zigbee2mqtt/'+k,'subtype':a}
        def base(k):
            source=src(k,'toggle') if k in ('bedroom','missing_trigger','mixed') else raw(k,'toggle')
            return {**DEFAULTS,**zone(source),'key':k,'name':k,'lights':['light.'+k]}
        zones=[]
        for k in names:
            z=base(k)
            if k in ('bedroom','kidsroom'):
                sources=[src(k,a) if k=='bedroom' else raw(k,a) for a in ('toggle','double_click')]
                z,_=recipe_update_for_zone(z,preset,sources)
            if k=='mixed':z['sources'].append(raw(k,'toggle'))
            zones.append(z)
        h.entry.data={'managed_lights':zones}
        async def info(_h,k):
            return {'id':k,'name':k,'fingerprint':preset['device'],'settings':{'select.external_trigger_mode':'pulse'},'sources':[src(k,'toggle')]+([] if k=='missing_trigger' else [src(k,'double_click')]),'mqtt_topic':'zigbee2mqtt/'+k,'converter_device':{'action_enum':k!='unverified','actions':['toggle','double_click','long_press','switch_on','switch_off']}}
        # Learned and directly advertised actions are resolved to the target, not original, device.
        variants=recipe_source_variants(preset,await info(h,'kidsroom'))
        self.assertEqual([x['sources'][0]['kind'] for x in variants],['mqtt_device','z2m_action'])
        self.assertEqual(variants[1]['sources'],[raw('kidsroom','toggle'),raw('kidsroom','double_click')])
        self.assertEqual(len(matching_presets([preset],await info(h,'kidsroom'))[0]['transport_options']),2)
        self.assertEqual(len(recipe_source_variants(preset,await info(h,'unverified'))),1)
        raw_preset={**preset,'kind':'z2m_action'}
        self.assertEqual(recipe_source_variants(raw_preset,await info(h,'missing_trigger'))[1]['missing'],['double_click'])
        args={'id':1,'entry_id':'demo','preset_id':preset_key(preset),'exclude_light_key':''}
        c=Mock()
        with patch.object(api,'preset_library',return_value=SimpleNamespace(snapshot=AsyncMock(return_value=[preset]))),patch.object(api.dr,'async_get',return_value=SimpleNamespace(devices=devices)),patch.object(api,'_device_info_static',side_effect=lambda h,k:(devices[k],[],{},[])),patch.object(api,'_device_entities',return_value=[]),patch.object(api,'device_fingerprint',return_value=preset['device']),patch.object(api,'_device_info',side_effect=info):
            await api.ws_recipe_updates_preview(h,c,args)
            c.send_error.assert_not_called()
            plan=c.send_result.call_args.args[1]
            self.assertEqual({x['key']:x['status'] for x in plan['candidates']},{'bedroom':'unchanged','kidsroom':'unchanged','needs_update':'update','missing_trigger':'needs_event'})
            self.assertEqual({x['name']:x['reason'] for x in plan['excluded_devices']},{'mixed':'mixed_transport','unverified':'endpoint'})
            await api.ws_recipe_updates_apply(h,c,{**args,'revision':plan['revision'],'plan_hash':plan['plan_hash'],'light_keys':['needs_update']})
            c.send_error.assert_not_called()
            after={z['key']:z for z in h.entry.options['managed_lights']}
            self.assertEqual([s['kind'] for s in after['needs_update']['sources']],['z2m_action','z2m_action'])
            self.assertEqual({s['topic'] for s in after['needs_update']['sources']},{'zigbee2mqtt/needs_update'})
            for z in zones:
                if z['key']!='needs_update':self.assertEqual(z,after[z['key']])
            h.config_entries.async_reload.assert_awaited_once()
            h.services.async_call.assert_not_called()
