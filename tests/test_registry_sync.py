"""Registry event regressions using the actual save/migration code and fake HA."""
import asyncio
from copy import deepcopy
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, AsyncMock, patch
from test_runtime import FakeHA, DEFAULTS, DOMAIN, ActivityJournal, JOURNALS
from lightlayer_runtime_test.discovery import source_identity
from lightlayer_runtime_test.registry_sync import (rewrite_references, choose_zone_entity_id,
    replacement_device, RegistrySync, register_registry_sync, rename_zone_entity)
from lightlayer_runtime_test.panel_api import ws_save_zone, _revision


def rule(source):
    return {'id':'r','name':'Double','enabled':True,'trigger':{'type':'input','source':source_identity(source),'gesture':'double_auto'},'when':{'light_state':'on'},'action':{'type':'delayed_off','duration_seconds':60}}


def zone():
    source={'kind':'entity','entity_id':'binary_sensor.button','press_edge':'on'}
    return {**DEFAULTS,'name':'Room','key':'room','lights':['light.original'], 'relay_outputs':['switch.relay'], 'sources':[source], 'rules':[rule(source)]}

class RegistrySyncTests(unittest.IsolatedAsyncioTestCase):
    def test_rewrites_typed_fields_only(self):
        z=zone();z['motion_entity']='binary_sensor.button';z['behaviors']=[{'type':'motion','motion_entity':'binary_sensor.button'}, {'type':'while','entity_id':'binary_sensor.button','target':'light.original','conditions':[{'entity_id':'binary_sensor.button','empty_value':'binary_sensor.button'}]}];z['per_light']={'light.original':{'fade_in':2}};z['rules'].append({'trigger':{'type':'entity','entity_id':'binary_sensor.button'},'action':{'type':'scene','scene_entity':'scene.old'}});z['rules'].append({'trigger':{'type':'ha_event','field':'text','equals':'binary_sensor.button'},'action':{'type':'off'}});z['rules'].append({'trigger':{'type':'ha_event','field':'entity_id','equals':'binary_sensor.button'},'action':{'type':'off'}})
        shared=deepcopy(z['rules'][0]);shared['trigger']['gesture']='toggle';shared['targets']=['room'];data={'managed_lights':[z],'shared_behaviors':[shared],'lighting_schemes':[{'name':'binary_sensor.button'}]}
        x=rewrite_references(data,'binary_sensor.button','binary_sensor.new');n=x['managed_lights'][0]
        self.assertEqual(n['sources'][0]['press_edge'],'on');self.assertEqual(n['rules'][0]['trigger']['source'],'entity|||binary_sensor.new|');self.assertEqual(x['shared_behaviors'][0]['trigger']['source'],'entity|||binary_sensor.new|');self.assertEqual(n['motion_entity'],'binary_sensor.new');self.assertEqual(n['rules'][1]['trigger']['entity_id'],'binary_sensor.new');self.assertEqual(n['rules'][2]['trigger']['equals'],'binary_sensor.button');self.assertEqual(n['rules'][3]['trigger']['equals'],'binary_sensor.new');self.assertEqual(n['behaviors'][1]['conditions'][0]['empty_value'],'binary_sensor.button');self.assertEqual(n['behaviors'][1]['conditions'][0]['entity_id'],'binary_sensor.new');self.assertEqual(x['lighting_schemes'],data['lighting_schemes']);self.assertEqual(z['sources'][0]['entity_id'],'binary_sensor.button')
        x=rewrite_references(x,'light.original','light.new');n=x['managed_lights'][0];self.assertEqual(n['lights'],['light.new']);self.assertEqual(n['per_light'],{'light.new':{'fade_in':2}});self.assertEqual(n['behaviors'][1]['target'],'light.new');self.assertEqual(n['key'],'room')
        x=rewrite_references(x,'scene.old','scene.new');self.assertEqual(x['managed_lights'][0]['rules'][1]['action']['scene_entity'],'scene.new')
    def test_device_preserves_channel_and_native_topic(self):
        z=zone();src={'kind':'mqtt_device','device_id':'old','subtype':'single_l2'};raw={'kind':'z2m_action','device_id':'old','topic':'zigbee2mqtt/old','subtype':'single_l1'};z['sources']=[src,raw];z['rules']=[rule(src),{**rule(raw),'id':'r2'}];x=rewrite_references({'managed_lights':[z]},'old','new',device=True)['managed_lights'][0];self.assertEqual(x['sources'][0]['device_id'],'new');self.assertEqual(x['rules'][0]['trigger']['source'],'mqtt_device|new|single_l2||');self.assertEqual(x['rules'][1]['trigger']['source'],source_identity(raw));self.assertEqual(x['sources'][1]['topic'],raw['topic'])
    def test_collision_and_registry_name(self):
        reg=NS(async_get=lambda eid:object() if eid=='light.kuchyne' else None);self.assertEqual(choose_zone_entity_id(reg,{'light.kuchyne_2':object()},'light.old','kuchyne'),'light.kuchyne_3');self.assertEqual(choose_zone_entity_id(reg,{},'light.kuchyne','kuchyne'),'light.kuchyne')
    def test_device_replacement_requires_unique_identifier(self):
        d=NS(id='new',identifiers={('mqtt','ieee')});r=NS(devices={'new':d},async_get=lambda _:None);self.assertEqual(replacement_device(r,'old',{('mqtt','ieee')}),'new');self.assertIsNone(replacement_device(r,'old',{('mqtt','other')}));r.devices['other']=NS(id='other',identifiers=d.identifiers);self.assertIsNone(replacement_device(r,'old',d.identifiers))
    async def test_updates_persist_and_reload_once_for_burst(self):
        h=FakeHA();h.entry.state=NS(value='loaded');h.entry.data={'managed_lights':[zone()]};h.entry.options={'home_mode':'sleep'};h.config_entries.async_reload=AsyncMock(return_value=True);j=ActivityJournal(h,'demo');h.data[DOMAIN][JOURNALS]={'demo':j};sync=RegistrySync(h)
        sync.entity_updated(NS(data={'action':'update','old_entity_id':'binary_sensor.button','entity_id':'binary_sensor.new'}));sync.entity_updated(NS(data={'action':'update','old_entity_id':'binary_sensor.new','entity_id':'binary_sensor.final'}));sync.entity_updated(NS(data={'action':'update','old_entity_id':'light.original','entity_id':'light.new'}));await sync.task
        z=h.entry.options['managed_lights'][0];self.assertEqual(z['sources'][0]['entity_id'],'binary_sensor.final');self.assertEqual(z['rules'][0]['trigger']['source'],'entity|||binary_sensor.final|');self.assertEqual(z['lights'],['light.new']);self.assertEqual(h.entry.options['home_mode'],'sleep');h.config_entries.async_reload.assert_awaited_once_with('demo');self.assertEqual(len(j.events),3);h.services.async_call.assert_not_called()
    async def test_ignores_nonrename_and_unrelated_renames(self):
        h=FakeHA();h.entry.data={'managed_lights':[zone()]};h.entry.state=NS(value='loaded');h.config_entries.async_reload=AsyncMock();s=RegistrySync(h);s.entity_updated(NS(data={'action':'update','entity_id':'binary_sensor.button','changes':{'name':'Old'}}));self.assertIsNone(s.task);await s.apply([('sensor.a','sensor.b',False)]);self.assertEqual(h.entry.options,{});h.config_entries.async_reload.assert_not_called()
    async def test_device_recreated_after_removal(self):
        h=FakeHA();z=zone();src={'kind':'mqtt_device','device_id':'old','subtype':'toggle'};z['sources']=[src];z['rules']=[rule(src)];h.entry.data={'managed_lights':[z]};h.entry.state=NS(value='loaded');h.config_entries.async_reload=AsyncMock(return_value=True);s=RegistrySync(h);reg=NS(devices={},async_get=lambda eid:None)
        with patch('lightlayer_runtime_test.registry_sync.dr.async_get',return_value=reg):
            s.device_updated(NS(data={'action':'remove','device_id':'old','device':{'identifiers':[['mqtt','unique']]}}));await s.task;self.assertEqual(h.entry.options,{});reg.devices['new']=NS(id='new',identifiers={('mqtt','unique')});s.device_updated(NS(data={'action':'create','device_id':'new'}));await s.task
        self.assertEqual(h.entry.options['managed_lights'][0]['sources'][0]['device_id'],'new');h.config_entries.async_reload.assert_awaited_once()
    def test_custom_id_survives_name_change(self):
        with patch('lightlayer_runtime_test.registry_sync.er.async_get') as get:
            registry = get.return_value
            registry.async_get_entity_id.return_value = 'light.custom'
            self.assertEqual(rename_zone_entity(FakeHA(),'demo','room','New room'), 'light.custom')
            registry.async_update_entity.assert_called_once_with('light.custom', name='New room')

    async def test_save_rename_only_when_name_changed(self):
        h=FakeHA();z=zone();h.entry.data={'managed_lights':[z]};h.config_entries.async_reload=AsyncMock(return_value=True);c=Mock();msg={'id':1,'entry_id':'demo','light_key':'room','zone':{**z,'name':'New room'},'revision':''}
        with patch('lightlayer_runtime_test.panel_api.rename_zone_entity',return_value='light.new_room') as rename:
            await ws_save_zone(h,c,msg);rename.assert_called_once_with(h,'demo','room','New room');self.assertEqual(c.send_result.call_args.args[1]['renamed_entity_id'],'light.new_room');rename.reset_mock();await ws_save_zone(h,c,msg);rename.assert_not_called()
    async def test_registry_listener_registered_once(self):
        h=FakeHA();h.bus.async_listen=Mock();register_registry_sync(h);register_registry_sync(h);self.assertEqual(h.bus.async_listen.call_count,2)
