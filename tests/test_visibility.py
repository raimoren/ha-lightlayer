"""Exercise the real visibility policy with a fake HA registry and durable store."""
from dataclasses import dataclass, replace
from types import SimpleNamespace
import unittest
from test_runtime import Store
from lightlayer_runtime_test.visibility import reconcile, desired_entities, output_conflicts, requested_outputs
from lightlayer_runtime_test.area_links import zone_unique_id
from lightlayer_runtime_test.const import DOMAIN
from lightlayer_runtime_test.panel_api import _normalized_zone

@dataclass(frozen=True)
class Entity:
    id: str
    entity_id: str
    platform: str = 'mqtt'
    disabled_by: str | None = None
    hidden_by: str | None = None

class Registry:
    def __init__(self):
        self.entities = {}
        self.replacements = {}
        self.updates = []
    def add(self, eid, rid=None, **kw):
        item = Entity(rid or eid, eid, **kw)
        self.entities[eid] = item
        return item
    def async_get(self, eid): return self.entities.get(eid)
    def async_get_entity_id(self, domain, platform, unique_id): return self.replacements.get(unique_id)
    def async_update_entity(self, eid, **changes):
        assert set(changes) == {'hidden_by'}, changes
        self.updates.append((eid, changes))
        self.entities[eid] = replace(self.entities[eid], **changes)
    def rename(self, old, new): self.entities[new] = replace(self.entities.pop(old), entity_id=new)

class VisibilityTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.reg=Registry()
        self.reg.add('light.a', 'physical1')
        self.reg.add('switch.a', 'physical2')
        self.reg.add('light.alert', 'physical3')
        self.reg.add('light.zone', 'virtual', platform=DOMAIN)
        self.reg.replacements[zone_unique_id(DOMAIN,'entry','zone')]='light.zone'
        self.zone={'key':'zone','name':'Test','lights':['light.a'],'relay_outputs':['switch.a'],'alert_light_entity':'light.alert','hide_managed_lights':True,'hide_managed_relays':False}
        self.entry=SimpleNamespace(entry_id='entry',data={'managed_lights':[self.zone]},options={},disabled_by=None)
        self.store=Store(None,1,'visibility_test')
        Store.data.pop(self.store.key,None)
    async def sync(self,exclude=None):
        return await reconcile(self.reg,self.store,desired_entities([self.entry],self.reg,exclude), 'integration')
    async def test_only_opted_in_outputs_are_hidden_and_not_disabled(self):
        self.assertEqual(await self.sync(),[])
        self.assertEqual(self.reg.async_get('light.a').hidden_by,'integration')
        for eid in ['switch.a','light.zone','light.alert']:
            self.assertIsNone(self.reg.async_get(eid).hidden_by)
        self.assertIsNone(self.reg.async_get('light.a').disabled_by)
        self.zone['hide_managed_relays']=True
        await self.sync();self.assertEqual(self.reg.async_get('switch.a').hidden_by,'integration')
    async def test_restore_when_option_cleared(self):
        await self.sync();self.zone['hide_managed_lights']=False;await self.sync()
        self.assertIsNone(self.reg.async_get('light.a').hidden_by)
        self.assertEqual((await self.store.async_load())['claims'],{})
    async def test_preexisting_hidden_entities_are_not_claimed_or_restored(self):
        for hider in ['user','integration']:
            self.zone['hide_managed_lights']=True
            self.reg.async_update_entity('light.a',hidden_by=hider)
            await self.sync();self.zone['hide_managed_lights']=False;await self.sync()
            self.assertEqual(self.reg.async_get('light.a').hidden_by,hider)
    async def test_user_unhide_is_not_overridden(self):
        await self.sync();self.reg.async_update_entity('light.a',hidden_by=None)
        await self.sync();self.assertIsNone(self.reg.async_get('light.a').hidden_by)
    async def test_user_hiding_after_claim_is_preserved(self):
        await self.sync();self.reg.async_update_entity('light.a',hidden_by='user')
        await self.sync(exclude='entry');self.assertEqual(self.reg.async_get('light.a').hidden_by,'user')
    async def test_rename_restores_original_registry_id_not_reused_entity_name(self):
        await self.sync();self.reg.rename('light.a','light.b');self.reg.add('light.a','different')
        await self.sync(exclude='entry')
        self.assertIsNone(self.reg.async_get('light.b').hidden_by)
        self.assertIsNone(self.reg.async_get('light.a').hidden_by)
    async def test_removed_or_disabled_controller_restores_outputs(self):
        await self.sync();self.entry.disabled_by='user';await self.sync()
        self.assertIsNone(self.reg.async_get('light.a').hidden_by)
        self.entry.disabled_by=None;await self.sync();self.entry.data['managed_lights']=[];await self.sync()
        self.assertIsNone(self.reg.async_get('light.a').hidden_by)
    async def test_no_replacement_no_hide(self):
        self.reg.replacements.clear();await self.sync()
        self.assertIsNone(self.reg.async_get('light.a').hidden_by)
    async def test_disabled_replacement_restores(self):
        await self.sync();self.reg.entities['light.zone']=replace(self.reg.entities['light.zone'],disabled_by='user')
        await self.sync();self.assertIsNone(self.reg.async_get('light.a').hidden_by)
    async def test_store_failure_does_not_hide_untracked(self):
        class FailedStore(Store):
            async def async_save(self,data): raise OSError('disk error')
        with self.assertLogs('lightlayer_runtime_test.visibility',level='WARNING'):
            errors=await reconcile(self.reg,FailedStore(None,1,'failed_visibility'),desired_entities([self.entry],self.reg),'integration')
        self.assertEqual(errors,['light.a']);self.assertIsNone(self.reg.async_get('light.a').hidden_by)
    def test_cross_controller_conflicts_include_alert_outputs(self):
        other=SimpleNamespace(entry_id='other',data={'managed_lights':[{'lights':[],'behaviors':[{'type':'while','target':'light.a'}]}]},options={})
        self.assertEqual(output_conflicts([self.entry,other],'entry',[self.zone]),['light.a'])
    def test_strict_opt_in_validation(self):
        with self.assertRaisesRegex(ValueError,'hide_managed_lights'):
            _normalized_zone({'hide_managed_lights':'false'},None)
        self.assertEqual(requested_outputs({'lights':['light.a'],'hide_managed_lights':'true'}),set())

    async def test_global_hide_includes_inputs_sensors_and_rule_targets(self):
        for eid in ['binary_sensor.input','sensor.lux','sensor.alarm','binary_sensor.water','scene.evening','sensor.rule']:
            self.reg.add(eid)
        self.zone.update(sources=[{'kind':'entity','entity_id':'binary_sensor.input'}],lux_entity='sensor.lux',wakeup_alarm_entity='sensor.alarm',alert_sensor_entity='binary_sensor.water',scene_entity='scene.evening')
        self.entry.options.update(visibility_policy={'default':'hide','overrides':{}})
        self.entry.data['shared_behaviors']=[{'targets':['zone'],'trigger':{'type':'numeric','entity_id':'sensor.rule'},'action':{'type':'on'}}]
        self.reg.add('switch.unrelated')
        await self.sync()
        for eid in ['light.a','switch.a','light.alert','binary_sensor.input','sensor.lux','sensor.alarm','binary_sensor.water','scene.evening','sensor.rule']:
            self.assertEqual(self.reg.async_get(eid).hidden_by,'integration',eid)
            self.assertIsNone(self.reg.async_get(eid).disabled_by)
        for eid in ['light.zone','switch.unrelated']:
            self.assertIsNone(self.reg.async_get(eid).hidden_by)

    async def test_individual_exception_overrides_both_global_defaults(self):
        self.entry.options['visibility_policy']={'default':'hide','overrides':{'physical1':'visible'}}
        await self.sync()
        self.assertIsNone(self.reg.async_get('light.a').hidden_by)
        self.assertEqual(self.reg.async_get('switch.a').hidden_by,'integration')
        self.entry.options['visibility_policy']={'default':'visible','overrides':{'physical1':'hide'}}
        await self.sync()
        self.assertEqual(self.reg.async_get('light.a').hidden_by,'integration')
        self.assertIsNone(self.reg.async_get('switch.a').hidden_by)

    async def test_new_and_removed_references_inherit_global_policy(self):
        self.entry.options['visibility_policy']={'default':'hide','overrides':{}}
        await self.sync()
        self.reg.add('sensor.new')
        self.zone['motion_entity']='sensor.new'
        await self.sync()
        self.assertEqual(self.reg.async_get('sensor.new').hidden_by,'integration')
        del self.zone['motion_entity']
        await self.sync()
        self.assertIsNone(self.reg.async_get('sensor.new').hidden_by)

    async def test_shared_input_keep_visible_wins_across_entries(self):
        self.reg.add('binary_sensor.shared','shared')
        self.zone['sources']=[{'kind':'entity','entity_id':'binary_sensor.shared'}]
        self.entry.options['visibility_policy']={'default':'hide','overrides':{}}
        other=SimpleNamespace(entry_id='other',disabled_by=None,data={'managed_lights':[{'key':'z','sources':[{'kind':'entity','entity_id':'binary_sensor.shared'}]}]},options={'visibility_policy':{'default':'hide','overrides':{'shared':'visible'}}})
        desired=desired_entities([self.entry,other],self.reg)
        self.assertNotIn('shared',desired)
        self.assertIn('physical1',desired)

    async def test_explicit_hide_does_not_hide_unregistered_replacement(self):
        self.entry.options['visibility_policy']={'default':'hide','overrides':{'physical1':'hide'}}
        self.reg.replacements.clear()
        await self.sync()
        self.assertIsNone(self.reg.async_get('light.a').hidden_by)

    async def test_visibility_inventory_includes_already_hidden_input(self):
        from lightlayer_runtime_test.visibility import visibility_inventory
        self.reg.add('binary_sensor.shared',hidden_by='user')
        self.zone['sources']=[{'kind':'entity','entity_id':'binary_sensor.shared'}]
        row=next(r for r in visibility_inventory(self.entry,self.reg) if r['entity_id']=='binary_sensor.shared')
        self.assertEqual(row['hidden_by'],'user')
        self.assertEqual(row['roles'],['Physical input'])
        self.assertTrue(row['eligible'])

    async def test_websocket_policy_save_no_service_or_reload(self):
        from unittest.mock import Mock, AsyncMock, patch
        from test_runtime import FakeHA
        from lightlayer_runtime_test.panel_api import ws_save_visibility, _revision
        h=FakeHA();h.entry.data={'managed_lights':[self.zone]};h.entry.options={}
        conn=Mock()
        msg={'id':1,'entry_id':'demo','policy':{'default':'hide','overrides':{'physical1':'visible'}},'previous':{'default':'zone','overrides':{}},'revision':_revision([self.zone])}
        with patch('lightlayer_runtime_test.panel_api.er.async_get',return_value=self.reg),patch('lightlayer_runtime_test.panel_api.async_sync_visibility',new_callable=AsyncMock,return_value=[]):
            await ws_save_visibility(h,conn,msg)
            conn.send_error.assert_not_called();self.assertEqual(h.entry.options['visibility_policy'],msg['policy']);h.services.async_call.assert_not_called()
            conn.reset_mock();await ws_save_visibility(h,conn,msg);conn.send_error.assert_called_once()
            conn.reset_mock();msg['previous']=h.entry.options['visibility_policy'];msg['policy']={'default':'hide','overrides':{'unrelated':'hide'}};await ws_save_visibility(h,conn,msg);conn.send_error.assert_called_once()

    async def test_explicit_reapply_restores_hidden_claim_after_manual_unhide(self):
        await self.sync()
        self.reg.async_update_entity('light.a',hidden_by=None)
        await self.sync()
        self.assertIsNone(self.reg.async_get('light.a').hidden_by)
        await reconcile(self.reg,self.store,desired_entities([self.entry],self.reg),'integration',reapply_ids={'physical1'})
        self.assertEqual(self.reg.async_get('light.a').hidden_by,'integration')
        self.assertIsNone(self.reg.async_get('light.a').disabled_by)

    async def test_reapply_respects_keep_visible_and_missing_replacement(self):
        await self.sync()
        self.reg.async_update_entity('light.a',hidden_by=None)
        self.entry.options['visibility_policy']={'default':'hide','overrides':{'physical1':'visible'}}
        await reconcile(self.reg,self.store,desired_entities([self.entry],self.reg),'integration',reapply_ids={'physical1'})
        self.assertIsNone(self.reg.async_get('light.a').hidden_by)
        self.entry.options['visibility_policy']['overrides']={}
        self.reg.replacements.clear()
        await reconcile(self.reg,self.store,desired_entities([self.entry],self.reg),'integration',reapply_ids={'physical1'})
        self.assertIsNone(self.reg.async_get('light.a').hidden_by)
