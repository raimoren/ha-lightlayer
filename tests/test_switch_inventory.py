"""Installed-switch comparisons use saved/HA-reported data, no live relay writes."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch
from test_runtime import FakeHA
from lightlayer_runtime_test import panel_api as api
from lightlayer_runtime_test.switch_inventory import relay_settings, InventoryReviewDecisions

PROFILE={'vendor':'SONOFF','model':'ZBMINIR2','action_enum':True,'actions':['toggle','double_click'],
         'relay_modes':[{'property':'detach_relay_mode','kind':'detach','conditional':False,
                         'values':['false','true'],'detached_values':['true']}]}

def entity(eid, name, category=None, platform='mqtt'):
    return NS(entity_id=eid,domain=eid.split('.')[0],original_name=name,
              unique_id='fixed_'+eid.split('.')[1]+'_zigbee2mqtt',
              entity_category=category,platform=platform,device_id='d')

class InventoryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.h=FakeHA()
        self.power=entity('switch.relay','Relay')
        self.detach=entity('switch.detach_relay_mode','Detach relay mode','config')
        self.h.states[self.power.entity_id]=NS(state='off')
        self.h.states[self.detach.entity_id]=NS(state='off')
        self.entities=[self.power,self.detach]
    def test_exact_setting_only(self):
        rows=relay_settings(self.h,PROFILE,self.entities)
        self.assertEqual(rows[0]['status'],'different')
        self.assertEqual(rows[0]['actual'],'false')
        self.assertEqual(rows[0]['entity_id'],self.detach.entity_id)
        self.assertTrue(rows[0]['can_apply'])
        self.h.states[self.detach.entity_id].state='on'
        self.assertEqual(relay_settings(self.h,PROFILE,self.entities)[0]['status'],'same')
        self.assertEqual(relay_settings(self.h,PROFILE,[self.power])[0]['status'],'unknown')
        duplicate=entity('switch.other','Detach relay mode','config')
        self.assertEqual(relay_settings(self.h,PROFILE,[*self.entities,duplicate])[0]['status'],'unknown')
        self.assertFalse(relay_settings(self.h,{**PROFILE,'model':'Other'},self.entities)[0]['can_apply'])
    async def test_only_confirmed_configuration_entity_can_be_changed(self):
        c=Mock()
        async def service(domain, action, data, **kw):
            self.assertEqual((domain,action,data),('switch','turn_on',{'entity_id':self.detach.entity_id}))
            self.h.states[self.detach.entity_id].state='on'
        self.h.services.async_call.side_effect=service
        async def info(*_,**__):
            return {'id':'d','sources':[],'relay_settings':relay_settings(self.h,PROFILE,self.entities)}
        with patch.object(api,'_device_info',side_effect=info):
            await api.ws_relay_detach_apply(self.h,c,{'id':1,'device_id':'d','expected':'false','confirmed':False})
            self.h.services.async_call.assert_not_called()
            await api.ws_relay_detach_apply(self.h,c,{'id':2,'device_id':'d','expected':'false','confirmed':True})
            self.assertEqual(c.send_result.call_args.args[1]['settings']['status'],'same')
            self.assertEqual(self.h.states[self.power.entity_id].state,'off')
            await api.ws_relay_detach_apply(self.h,c,{'id':3,'device_id':'d','expected':'false','confirmed':True})
            self.h.services.async_call.assert_called_once()
            self.assertIn('changed',c.send_error.call_args.args[2])
    async def test_inventory_only_includes_saved_lightlayer_assignments(self):
        devices=[NS(id=id,name=name,manufacturer=vendor,model=model) for id,name,vendor,model in [
            ('d','Relay','SONOFF','ZBMINIR2'),('u','Unknown linked input','Unknown','X'),
            ('out','Assigned relay','Unknown','Y'),('sw','Switch light output','Other','S'),
            ('t','MQTT input','Other','S'),('m','Linked Matter remote','IKEA','BILRESA'),
            ('unused','Unused identical relay','SONOFF','ZBMINIR2'),('camera','Unused camera','Other','Camera'),
            ('plug','Unused plug','Other','Plug'),('backup','Backup','Home Assistant','Backup'),
            ('remote','Unused remote','IKEA','BILRESA'),('bulb','Light bulb','Other','Bulb')]]
        metadata={'d':{'profile':PROFILE,'topic':'zigbee2mqtt/relay'},
                  'unused':{'profile':PROFILE,'topic':'zigbee2mqtt/unused'},
                  't':{'profile':PROFILE,'topic':'zigbee2mqtt/topic_input'}}
        owners={'event.unknown':'u','switch.output':'out','switch.direct_light':'sw',
                'light.bulb':'bulb','event.matter':'m'}
        registry=NS(async_get=lambda eid:NS(device_id=owners[eid]) if eid in owners else None)
        self.h.entry.options={'managed_lights':[{'sources':[
            {'kind':'mqtt_device','device_id':'d','subtype':'toggle'},
            {'kind':'event','entity_id':'event.unknown'},
            {'kind':'event','entity_id':'event.matter'},
            {'kind':'z2m_action','topic':'zigbee2mqtt/topic_input','subtype':'toggle'}],
            'relay_outputs':['switch.output'],'lights':['switch.direct_light','light.bulb']}]}
        expected={'d','u','out','sw','t','m'}
        async def info(_h,device_id,*,bridge_metadata):
            self.assertIn(device_id,expected)
            self.assertEqual(bridge_metadata,metadata.get(device_id))
            d=next(x for x in devices if x.id==device_id)
            return {'id':d.id,'name':d.name,'model':d.model,'fingerprint':None,
                    'converter_device':(bridge_metadata or {}).get('profile'),
                    'mqtt_topic':(bridge_metadata or {}).get('topic'),'sources':[],'relays':[]}
        with patch.object(api.er,'async_get',return_value=registry),patch.object(api,'_device_info',side_effect=info) as inspected:
            result=await api._installed_switch_inventory(self.h,devices,metadata,[])
            self.assertEqual({d['id'] for d in result['devices']},expected)
            self.assertEqual(inspected.call_count,len(expected))
            self.assertEqual(result['scope'],'lightlayer')
            known=next(d for d in result['devices'] if d['id']=='d')
            self.assertEqual(known['advertised_recipes'][0]['gesture'],'native')
            # Removing the last assignment removes the device, even when a
            # converter, learned recipe, or primary switch entity still exists.
            self.h.entry.options={'managed_lights':[]}
            result=await api._installed_switch_inventory(self.h,devices,metadata,[])
            self.assertEqual(result['devices'],[])
            self.assertEqual(inspected.call_count,len(expected))
        self.h.services.async_call.assert_not_called()

    async def test_tasmota_catalog_snapshot_only_exposes_safe_input_settings(self):
        dev=NS(id='tasmota',name='Relay',manufacturer='Tasmota',model='MINIR4')
        self.h.entry.options={'managed_lights':[{'sources':[{'kind':'tasmota_action','device_id':dev.id}]}]}
        registry=NS(async_get=lambda eid:None)
        profile={'matches':True,'signature':'private-fingerprint','result_topic':'stat/private/RESULT',
                 'settings':{'SwitchMode1':12,'SetOption114':True,'SetOption32':5,'SwitchDebounce':50,
                             'Rule1':'secret contents','SwitchTopic':'private','template':{'gpio':[32]}}}
        async def info(*_,**__):
            return {'id':dev.id,'name':dev.name,'model':dev.model,'fingerprint':None,'sources':[],
                    'relays':[],'tasmota_profile':profile,'settings':{'tasmota_config':'private-fingerprint'}}
        with patch.object(api.er,'async_get',return_value=registry),patch.object(api,'_device_info',side_effect=info):
            inventory=await api._installed_switch_inventory(self.h,[dev],{},[])
            row=inventory['devices'][0]
            self.assertEqual(row['tasmota_configuration'],{'SwitchMode1':12,'SetOption114':True,'SetOption32':5,'SwitchDebounce':50})
            self.assertNotIn('private/RESULT',repr(row))
            self.assertNotIn('secret contents',repr(row))
            self.assertFalse(row['tasmota_live'])
            profile['matches']=False
            row=(await api._installed_switch_inventory(self.h,[dev],{},[]))['devices'][0]
            self.assertNotIn('tasmota_configuration',row)
        self.h.services.async_call.assert_not_called()

    async def test_declined_exact_proposal_persists_and_can_reopen(self):
        decisions=InventoryReviewDecisions(self.h)
        await decisions.store.async_remove()
        self.assertEqual(await decisions.snapshot(),{})
        await decisions.resolve('entry/device/light','before-A|after-B','decline')
        fresh=InventoryReviewDecisions(self.h)
        self.assertEqual(await fresh.snapshot(),{'entry/device/light':'before-A|after-B'})
        # Reopening an older proposal cannot clear a newer decision.
        await fresh.resolve('entry/device/light','different','reopen')
        self.assertIn('entry/device/light',await fresh.snapshot())
        await fresh.resolve('entry/device/light','before-A|after-B','reopen')
        self.assertEqual(await fresh.snapshot(),{})
        with self.assertRaises(ValueError):
            await fresh.resolve('x','y','apply')
