"""Branch ownership, relay isolation and HA light lifecycle."""
import asyncio
from copy import deepcopy
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock, patch
from test_runtime import FakeHA, SmartZone, DOMAIN
from lightlayer_runtime_test.light import BranchLight, async_setup_entry
from lightlayer_runtime_test.branches import toggle_plan
from lightlayer_runtime_test.panel_api import _normalized_zone
from lightlayer_runtime_test.configuration import clean_light


def config():
    return dict(name='Bath',key='bath',relay_outputs=['switch.main','switch.power'],
                lights=['light.mirror','light.strip'],sources=[],fade_in=0,fade_out=0,
                relay_delay_ms=0,delay_ms=0,relay_on_settle_ms=0,verify_outputs=False,
                branches=[
                    dict(id='1'*16,name='Main',lights=[],relay='switch.main',keep=False,expose=False),
                    dict(id='2'*16,name='Mirror',lights=['light.mirror'],relay='switch.power',keep=True,expose=True),
                    dict(id='3'*16,name='Strip',lights=['light.strip'],relay='',keep=False,expose=False)])


class BranchTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.h=FakeHA()
        self.calls=[]
        self.settings=_normalized_zone(config(),'bath')
        for eid in self.settings['lights']+self.settings['relay_outputs']:
            self.h.states[eid]=SimpleNamespace(state='off',attributes={'supported_color_modes':['brightness']})
        async def service(domain,action,data,**kwargs):
            eid=data['entity_id']
            self.calls.append((eid,action))
            if eid=='light.mirror' and self.h.states['switch.power'].state!='on':
                raise ValueError('missing power')
            self.h.states[eid].state=action[5:]
        self.h.services.async_call=service
        self.z=SmartZone(self.h,'demo',self.settings)
        self.z._is_added=True
        self.z._needs_adopt=False
        self.z.async_write_ha_state=Mock()
        self.z._settings['power_ready_timeout']=0.01

    async def asyncTearDown(self):
        self.z._stop_runtime()

    def test_roundtrip(self):
        s=self.settings
        self.assertEqual(_normalized_zone(clean_light(s),'bath')['branches'],s['branches'])
        self.assertEqual(_normalized_zone({**config(),'branches':[]},'bath')['branches'],[])
        for change in (dict(relay='switch.power'),dict(id='2'*16),dict(expose='yes'),dict(keep=True),dict(lights=['light.strip'])):
            data=deepcopy(s)
            data['branches'][0].update(change)
            with self.assertRaises(ValueError):
                _normalized_zone(data,'bath')

    def test_rename(self):
        from lightlayer_runtime_test.registry_sync import rewrite_references
        updated=rewrite_references(self.settings,'switch.power','switch.new')
        updated=rewrite_references(updated,'light.mirror','light.renamed')
        row=_normalized_zone(updated,'bath')['branches'][1]
        self.assertEqual((row['relay'],row['lights']),('switch.new',['light.renamed']))

    async def test_power_already_on_has_no_relay_request_or_settle(self):
        z=self.z
        z._settings.update(relay_on_settle_ms=9000,verify_outputs=True)
        self.h.states['switch.power'].state='on'
        with patch('asyncio.sleep') as delay:
            self.assertTrue(await z._ensure_power(z._generation,['light.mirror']))
            delay.assert_not_awaited()
        self.assertEqual(self.calls,[])

    async def test_reappearing_power_does_not_settle(self):
        z=self.z
        z._settings['relay_on_settle_ms']=9000
        self.h.states['switch.power'].state='unavailable'
        async def recover(seconds):
            self.assertLessEqual(seconds,.2)
            self.h.states['switch.power'].state='on'
        with patch('asyncio.sleep',side_effect=recover) as delay:
            self.assertTrue(await z._ensure_power(z._generation,['light.mirror']))
            self.assertEqual(delay.await_count,1)
        self.assertEqual(self.calls,[])

    async def test_supply_command_then_settle_then_bulb_and_reverse_on_off(self):
        z=self.z
        z._settings['relay_on_settle_ms']=750
        row=z._branches[1]
        async def record_delay(seconds):
            if seconds:self.calls.append(('wait',seconds))
        with patch('asyncio.sleep',side_effect=record_delay):
            for on in (True,False):
                await z._drive_outputs(on,0,z._generation,row['lights'],[row['relay']],False)
        self.assertEqual(self.calls,[('switch.power','turn_on'),('wait',.75),
                                     ('light.mirror','turn_on'),('light.mirror','turn_off'),
                                     ('switch.power','turn_off')])

    async def test_switch_input_does_not_supply_a_branch(self):
        source={'kind':'mqtt_device','device_id':'wall','subtype':'toggle'}
        self.h.states['switch.wall']=SimpleNamespace(state='off',attributes={})
        self.z._settings['sources']=[source]
        self.z._receive_source(source,'toggle')
        await self.z._active_task
        self.assertEqual(self.h.states['switch.wall'].state,'off')
        self.assertCountEqual([id for id,_ in self.calls],['switch.main','switch.power','light.mirror','light.strip'])

    async def test_mixed(self):
        z=self.z
        await z.async_turn_on()
        await z._active_task
        self.assertEqual(len(self.calls),4,self.calls)
        self.assertLess(self.calls.index(('switch.power','turn_on')),self.calls.index(('light.mirror','turn_on')))
        await z.async_turn_off()
        await z._active_task
        self.assertFalse(z.is_on)
        self.assertEqual(self.h.states['switch.power'].state,'on')
        self.assertEqual(self.h.states['switch.main'].state,'off')
        self.assertEqual(len(self.calls),7)

    async def test_partial(self):
        self.h.states['switch.power'].state='unavailable'
        await self.z.async_turn_on()
        await self.z._active_task
        self.assertCountEqual(self.calls,[('switch.main','turn_on'),('light.strip','turn_on')])
        self.assertTrue(self.z.is_on)
        self.assertIn('switch.power',self.z._failures)

    async def test_child(self):
        z=self.z
        child=BranchLight(z,z._branches[1],'test:')
        self.h.states['switch.main'].state='on'
        await child.async_turn_on(brightness=80)
        await z._active_task
        self.assertTrue(child.is_on)
        await child.async_turn_off()
        await z._active_task
        self.assertFalse(child.is_on)
        self.assertTrue(z.is_on)
        self.assertEqual(self.calls,[('switch.power','turn_on'),('light.mirror','turn_on'),('light.mirror','turn_off')])

    async def test_toggle(self):
        z=self.z
        self.h.states['switch.main'].state='on'
        for mode,expected in [('any',[False]*3),('all',[True]*3),('first',[False]*3),('individual',[False,True,True])]:
            self.assertEqual(list(toggle_plan(z._branches,mode,z._branch_states()).values()),expected)
        z._settings['branch_toggle']='individual'
        await z.async_toggle()
        await z._active_task
        self.assertEqual(z._branch_states(),[False,True,True])

    async def test_switch_and_scene(self):
        from lightlayer_runtime_test.scene_plan import plan, setting, send
        z=self.z
        z._dispatch_input('wall', 'toggle')
        await z._active_task
        self.assertTrue(all(z._branch_states()))
        target=setting({'mode':'off','fade':0})
        target['outputs']={'light.mirror':setting({'mode':'white','fade':0})}
        outputs,_=plan(z,target)
        self.assertNotIn('switch.power',outputs)
        send(z,outputs)
        await z._active_task
        self.assertEqual(z._branch_states(),[False,True,False])

    async def test_power_on_demand(self):
        z=self.z
        z._branches[1]['keep']=False
        await z.async_turn_on()
        await z._active_task
        await z.async_turn_off()
        await z._active_task
        self.assertLess(self.calls.index(('light.mirror','turn_off')),self.calls.index(('switch.power','turn_off')))

    async def test_registry(self):
        from homeassistant.helpers import entity_registry as er
        self.h.entry.data={'managed_lights':[self.settings]}
        registry=Mock()
        registry.async_get.return_value=None
        entities=[]
        rows=[]
        with patch.object(er,'async_get',return_value=registry),patch.object(er,'async_entries_for_config_entry',return_value=rows):
            await async_setup_entry(self.h,self.h.entry,entities.extend)
            self.assertEqual(len(entities),2)
            uid=entities[1]._attr_unique_id
            rows.append(SimpleNamespace(platform=DOMAIN,domain='light',unique_id=uid,entity_id='light.child'))
            branch=self.settings['branches'][1]
            branch['name']='Renamed'
            entities.clear()
            await async_setup_entry(self.h,self.h.entry,entities.extend)
            self.assertEqual(uid,entities[1]._attr_unique_id)
            registry.async_remove.assert_not_called()
            branch['expose']=False
            entities.clear()
            await async_setup_entry(self.h,self.h.entry,entities.extend)
            self.assertEqual(len(entities),1)
            registry.async_remove.assert_called_once_with('light.child')
