"""Pure refactor and end-to-end mocked HA transaction tests."""
import tempfile
import asyncio
from pathlib import Path
from copy import deepcopy
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, AsyncMock, patch
from test_runtime import FakeHA, Store, mod
from test_registry_sync import zone
from lightlayer_runtime_test.entity_manager import EntityManager, yaml_plan, dashboard_plan, scan_yaml, discover_yaml_paths, _write, _extract_ids


class RefactorTests(unittest.TestCase):
    def test_yaml_only_typed_exact_references_and_comments(self):
        text='''# scene.old stays in comment
- alias: scene.old
  triggers:
    - trigger: state
      entity_id: [scene.old, scene.old_extra]
  actions:
    - action: scene.turn_on
      target: {entity_id: 'scene.old'} # keep this
    - action: notify.test
      data:
        message: "{{ states('scene.old') }}"
    - action: script.run
      data: !secret my_secret
'''
        new,edits,manual=yaml_plan(text,'scene.old','scene.new',category='automation')
        self.assertEqual(len(edits),2);self.assertEqual(len(manual),2)
        self.assertIn('entity_id: [scene.new, scene.old_extra]',new);self.assertIn('# keep this',new);self.assertIn("states('scene.old')",new);self.assertIn('!secret my_secret',new);self.assertIn('# scene.old stays',new)
    def test_scene_source_name_and_mapping_keys(self):
        text='- id: "stable"\n  name: Old\n  entities:\n    light.old: {state: on}\n'
        after,edits,manual=yaml_plan(text,'light.old','light.new',category='scene',scene_uid='stable',name='Večerní scéna')
        self.assertIn('light.new:',after);self.assertIn('"Večerní scéna"',after);self.assertEqual(len(edits),2);self.assertFalse(manual)
        original='- id: "stable"\n  name: Old\n  entities: {light.old: on, light.new: off}\n'
        after,edits,manual=yaml_plan(original,'light.old','light.new',category='scene')
        self.assertEqual(after,original);self.assertTrue(manual)
    def test_anchors_and_duplicates_are_not_written(self):
        for text in ['x: &x {entity_id: light.old}\ny: *x\n','entity_id: light.old\nentity_id: light.a\n']:
            after,edits,manual=yaml_plan(text,'light.old','light.new',category='script');self.assertEqual(after,text);self.assertFalse(edits);self.assertTrue(manual)
    def test_dashboard_custom_card_and_template_manual(self):
        data={'views':[{'cards':[{'type':'entities','entities':['light.old',{'entity':'light.old'}]},{'type':'custom:test','entity':'light.old'},{'type':'markdown','content':'{{ states("light.old") }}'}]}]}
        after,edits,manual=dashboard_plan(data,'light.old','light.new');self.assertEqual(len(edits),2);self.assertEqual(len(manual),2);self.assertEqual(after['views'][0]['cards'][1]['entity'],'light.old');self.assertEqual(len(_extract_ids(after,'dashboard')),2)
    def test_direct_include_and_link_protection(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'configuration.yaml').write_text('automation: !include automations_extra.yaml\n');(root/'automations_extra.yaml').write_text('entity_id: light.old\n');(root/'misc.yaml').write_text('entity_id: light.old\n');(root/'linked.yaml').symlink_to(root/'automations_extra.yaml');files,manual=scan_yaml(root,'light.old','light.new',None,'New',set());self.assertEqual([x['source'] for x in files],['automations_extra.yaml']);self.assertTrue(any(x['source']=='misc.yaml' for x in manual))
            with self.assertRaises(ValueError):_write(root,'linked.yaml','entity_id: light.old\n','x')


class TransactionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.h=FakeHA();self.h.config=NS(config_dir=self.tmp.name);self.h.async_add_executor_job=self.executor;self.h.entry.data={'managed_lights':[zone()]};self.h.entry.state=NS(value='loaded');self.h.config_entries.async_reload=AsyncMock(return_value=True)
        self.regdata={'light.original':NS(id='stable',name=None,unique_id='unique',platform='lightlayer',disabled_by=None,entity_id='light.original')}
        def update(eid,**kw):
            e=self.regdata.pop(eid);e.name=kw['name'];e.entity_id=kw.get('new_entity_id',eid);self.regdata[e.entity_id]=e;return e
        self.reg=NS(async_get=lambda eid:self.regdata.get(eid),async_update_entity=Mock(side_effect=update));self.p=patch('lightlayer_runtime_test.entity_manager.er.async_get',return_value=self.reg);self.p.start();self.addCleanup(self.p.stop)
        self.slug=patch('homeassistant.util.slugify',create=True,side_effect=lambda n:n.lower().replace(' ','_'));self.slug.start();self.addCleanup(self.slug.stop)
        self.check=AsyncMock(return_value=None);mod('homeassistant.config',async_check_ha_config_file=self.check)
        self.original='- alias: Test\n  actions:\n    - action: light.turn_on\n      target: {entity_id: light.original}\n';(self.root/'automations.yaml').write_text(self.original)
        self.dash={'views':[{'cards':[{'type':'light','entity':'light.original'}]}]};self.dashboard=NS(mode='storage',async_load=AsyncMock(side_effect=lambda force:deepcopy(self.dash)),async_save=AsyncMock(side_effect=lambda data:setattr(self,'dash',deepcopy(data))));self.h.data['lovelace']=NS(dashboards={'home':self.dashboard})
        self.manager=EntityManager(self.h);Store.data.pop(self.manager.store.key,None);self.addCleanup(Store.data.pop,self.manager.store.key,None)
        self.req={'entity_id':'light.original','registry_id':'stable','name':'New Light','rename_id':True}
    async def executor(self,func,*args):return func(*args)
    async def plan(self):return await self.manager.preview(self.req,'admin')
    async def test_apply_and_rollback_all(self):
        p=await self.plan();self.assertEqual(len(p['files']),2);self.assertEqual(p['new'],'light.new_light');self.assertNotIn('before',p['files'][0]);result=await self.manager.apply(p['token'],[0,1],True,'admin');self.assertEqual(result['status'],'applied');self.assertIn('light.new_light',(self.root/'automations.yaml').read_text());self.assertEqual(self.dash['views'][0]['cards'][0]['entity'],'light.new_light');self.assertEqual(self.h.entry.options['managed_lights'][0]['lights'],['light.new_light']);self.assertEqual(self.regdata['light.new_light'].id,'stable');self.h.services.async_call.assert_awaited_once_with('automation','reload',{},blocking=True)
        result=await self.manager.rollback(result['id'],'admin');self.assertEqual(result['status'],'rolled_back');self.assertEqual((self.root/'automations.yaml').read_text(),self.original);self.assertEqual(self.h.entry.options['managed_lights'][0]['lights'],['light.original']);self.assertEqual(self.dash['views'][0]['cards'][0]['entity'],'light.original');self.assertIsNone(self.regdata['light.original'].name)
    async def test_stale_preview_and_other_user_rejected(self):
        p=await self.plan();(self.root/'automations.yaml').write_text(self.original+'# other edit\n')
        with self.assertRaisesRegex(ValueError,'changed since preview'):await self.manager.apply(p['token'],[0],False,'admin')
        p=await self.plan()
        with self.assertRaisesRegex(ValueError,'expired'):await self.manager.apply(p['token'],[0],False,'other')
        self.reg.async_update_entity.assert_not_called()
    async def test_config_check_failure_restores_yaml_and_dashboard(self):
        p=await self.plan();self.check.side_effect=[None,'invalid']
        with self.assertRaisesRegex(ValueError,'configuration check failed'):await self.manager.apply(p['token'],[0,1],False,'admin')
        self.assertEqual((self.root/'automations.yaml').read_text(),self.original);self.assertEqual(self.dash['views'][0]['cards'][0]['entity'],'light.original');self.reg.async_update_entity.assert_not_called();self.assertEqual((await self.manager.history())[-1]['status'],'failed')
    async def test_rollback_refuses_new_file_edit(self):
        p=await self.plan();r=await self.manager.apply(p['token'],[0,1],False,'admin');file=self.root/'automations.yaml';file.write_text(file.read_text()+'# later\n')
        with self.assertRaisesRegex(ValueError,'changed'):await self.manager.rollback(r['id'],'admin')
        self.assertIn('light.new_light',self.regdata);self.assertTrue(file.read_text().endswith('# later\n'))
    async def test_repair_existing_target_without_renaming(self):
        (self.root/'automations.yaml').write_text(self.original.replace('light.original','light.missing'))
        self.req['repair_from']='light.missing';p=await self.plan();self.assertTrue(p['repair']);self.assertEqual(p['new'],'light.original');r=await self.manager.apply(p['token'],[0],False,'admin');self.reg.async_update_entity.assert_not_called();self.assertIn('light.original',(self.root/'automations.yaml').read_text());await self.manager.rollback(r['id'],'admin');self.assertIn('light.missing',(self.root/'automations.yaml').read_text())
    async def test_audit_missing_not_unavailable(self):
        (self.root/'automations.yaml').write_text(self.original.replace('light.original','light.missing'));self.h.states['switch.relay']=NS(state='unavailable');a=await self.manager.audit();self.assertTrue(any(x['entity_id']=='light.missing' for x in a['items']));self.assertFalse(any(x['entity_id']=='switch.relay' for x in a['items']))

    async def test_exact_target_and_collision(self):
        self.req['target_id']='light.explicit_id';p=await self.plan();self.assertEqual(p['new'],'light.explicit_id')
        self.regdata['light.explicit_id']=NS(id='other')
        with self.assertRaisesRegex(ValueError,'occupied'):await self.plan()
        self.req['target_id']='switch.wrong_domain'
        with self.assertRaisesRegex(ValueError,'same domain'):await self.plan()
    async def test_unfinished_rename_backups_are_never_evicted(self):
        unfinished=[{'id':f'pending-{i}','old':f'light.old_{i}','new':f'light.new_{i}','status':'pending'} for i in range(10)]
        await self.manager.store.async_save(deepcopy(unfinished))
        p=await self.plan()
        with self.assertRaisesRegex(ValueError,'Unfinished rename backups'):
            await self.manager.apply(p['token'],[0,1],False,'admin')
        self.assertEqual(await self.manager.history(),unfinished)
        self.assertEqual((self.root/'automations.yaml').read_text(),self.original)
        self.reg.async_update_entity.assert_not_called()

    async def test_backup_failure_prevents_writes(self):
        p=await self.plan();self.manager.store.async_save=AsyncMock(side_effect=OSError('disk full'))
        with self.assertRaises(OSError):await self.manager.apply(p['token'],[0,1],False,'admin')
        self.reg.async_update_entity.assert_not_called();self.assertEqual((self.root/'automations.yaml').read_text(),self.original);self.dashboard.async_save.assert_not_called()

    async def test_external_scene_backend_refused(self):
        self.regdata={'scene.original':NS(id='stable',name=None,unique_id='scene-stable',platform='homeassistant',disabled_by=None,entity_id='scene.original')}
        self.req={'entity_id':'scene.original','registry_id':'stable','name':'New Scene','rename_id':True}
        with self.assertRaisesRegex(ValueError, 'only renames entities created'):
            await self.plan()
        self.reg.async_update_entity.assert_not_called()

    async def test_ownership_change_between_preview_and_apply_refused(self):
        p=await self.plan();self.regdata['light.original'].platform='mqtt'
        with self.assertRaisesRegex(ValueError, 'only renames entities created'):
            await self.manager.apply(p['token'],[0,1],True,'admin')
        self.reg.async_update_entity.assert_not_called()
        self.assertEqual((self.root/'automations.yaml').read_text(),self.original)

    async def test_other_user_does_not_consume_plan(self):
        p=await self.plan()
        with self.assertRaisesRegex(ValueError,'expired'):
            await self.manager.apply(p['token'],[],False,'other')
        result=await self.manager.apply(p['token'],[],False,'admin')
        self.assertEqual(result['status'],'applied')

    async def test_rollback_rejects_non_owned_current_entity(self):
        p=await self.plan();result=await self.manager.apply(p['token'],[0],False,'admin')
        self.regdata['light.new_light'].platform='mqtt'
        self.reg.async_update_entity.reset_mock()
        with self.assertRaisesRegex(ValueError,'Registry changed'):
            await self.manager.rollback(result['id'],'admin')
        self.reg.async_update_entity.assert_not_called()
        self.assertIn('light.new_light',(self.root/'automations.yaml').read_text())

    async def test_disconnect_does_not_cancel_approved_rename(self):
        p=await self.plan();started=asyncio.Event();resume=asyncio.Event();write=self.manager._write_item
        async def paused(item,reverse=False):
            started.set();await resume.wait();await write(item,reverse)
        self.manager._write_item=paused
        task=asyncio.create_task(self.manager.apply(p['token'],[0],False,'admin'))
        await asyncio.wait_for(started.wait(),1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):await task
        self.assertEqual(len(self.manager._commits),1)
        resume.set();await asyncio.wait_for(asyncio.gather(*list(self.manager._commits)),2)
        self.assertEqual((await self.manager.history())[-1]['status'],'applied')
        self.assertIn('light.new_light',(self.root/'automations.yaml').read_text())

    async def test_name_only_does_not_scan_native_files(self):
        self.req['rename_id']=False
        with patch('lightlayer_runtime_test.entity_manager.scan_yaml',side_effect=AssertionError('unexpected scan')):
            p=await self.plan();self.assertEqual(p['files'],[])

class OwnedEntityTests(TransactionTests):
    # Run only these new tests, not the inherited transaction suite.
    def setUp(self):
        super().setUp()
        self.regdata['light.original'].platform='lightlayer'
        self.regdata['light.original'].unique_id='lightlayer_demo_room'
        self.h.entry.data['managed_lights'][0]['lights']=['light.physical']

    async def test_owned_zone_name_and_id_and_rollback(self):
        old_name=self.h.entry.data['managed_lights'][0]['name']
        self.req['target_id']='light.my_custom_zone'
        p=await self.plan();self.assertEqual(p['owner']['key'],'room')
        self.assertTrue(any(x['kind']=='zone rename' for x in p['lightlayer']))
        r=await self.manager.apply(p['token'],[0,1],False,'admin')
        self.assertFalse(any('migration failed' in x for x in r['warnings']))
        z=self.h.entry.options['managed_lights'][0]
        self.assertEqual(z['name'],'New Light');self.assertEqual(z['key'],'room');self.assertEqual(z['lights'],['light.physical'])
        self.assertEqual(self.regdata['light.my_custom_zone'].unique_id,'lightlayer_demo_room')
        self.assertIn('light.my_custom_zone',(self.root/'automations.yaml').read_text())
        await self.manager.rollback(r['id'],'admin');self.assertEqual(self.h.entry.options['managed_lights'][0]['name'],old_name)
        self.assertIn('light.original',self.regdata)

    async def test_owned_zone_name_only(self):
        self.req['rename_id']=False;p=await self.plan();self.assertEqual(p['new'],'light.original');r=await self.manager.apply(p['token'],[],False,'admin');self.assertEqual(r['status'],'applied');self.assertEqual(self.h.entry.options['managed_lights'][0]['name'],'New Light');self.assertIn('light.original',self.regdata)

    async def test_owned_home_mode_rename_does_not_change_zone(self):
        self.regdata['select.home_mode']=NS(id='mode',name='Home Mode',unique_id='lightlayer_demo_home_mode',platform='lightlayer',disabled_by='user',entity_id='select.home_mode')
        self.req={'entity_id':'select.home_mode','registry_id':'mode','name':'House state','rename_id':True}
        p=await self.plan();self.assertIsNone(p['owner']);await self.manager.apply(p['token'],[],False,'admin');self.assertIn('select.house_state',self.regdata);self.assertEqual(self.h.entry.options,{})

# unittest discovers inherited test methods too; keep the existing baseline
# tests on their original fixture and run only our own three here.
for _name in TransactionTests.__dict__:
    if _name.startswith('test_'):
        setattr(OwnedEntityTests,_name,None)
