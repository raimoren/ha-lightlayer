"""Guided probes use the existing HA boundary and real ownership checks."""
import asyncio
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch, Mock

from test_runtime import FakeHA, SmartZone, DOMAIN, DEFAULTS, Store
from test_behaviors import state
from lightlayer_runtime_test import guided_test, probe_profiles
from lightlayer_runtime_test.panel_api import ws_probe


class ProbeTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.h = FakeHA()
        self.attr = dict(supported_color_modes=['color_temp'], supported_features=32,
                         min_color_temp_kelvin=2200, max_color_temp_kelvin=4600)
        self.h.states['light.a'] = state('off', **self.attr)
        self.h.states['light.b'] = state('on', **self.attr)
        self.z = SmartZone(self.h,'demo',{**DEFAULTS,'key':'z','lights':['light.a','light.b']})
        self.z._is_added = True
        self.z._needs_adopt = False
        self.z.async_write_ha_state = Mock()
        self.h.data[DOMAIN]['demo'] = [self.z]
        self.h.services.async_call.side_effect = self.echo
        self.test = self.z._wake_test
        self.conn = Mock()
        self.conn.user.id = 'admin'
        self.addCleanup(self.z._stop_runtime)
        self.enterContext(patch.object(guided_test, 'HOLD', .03))
        self.enterContext(patch.dict(Store.data, clear=True))
        self.enterContext(patch.object(probe_profiles,'identity',return_value=('local','a'*64)))

    async def echo(self,domain,op,data,*,context,blocking):
        eid=data['entity_id']
        old=self.h.states[eid]
        attrs=dict(self.attr)
        if 'brightness' in data:
            attrs['brightness']=data['brightness']
        if 'brightness_pct' in data:
            attrs['brightness']=round(data['brightness_pct']*2.55)
        if 'color_temp_kelvin' in data:
            attrs['color_temp_kelvin']=data['color_temp_kelvin']
        new=state('on' if op=='turn_on' else 'off',**attrs)
        new.context=context
        self.h.states[eid]=new
        self.z._target_changed(SimpleNamespace(data=dict(entity_id=eid,old_state=old,new_state=new)))

    async def call(self,action,kind='min_3',error=False,**kw):
        self.conn.reset_mock()
        await ws_probe(self.h,self.conn,dict(id=1,entry_id='demo',light_key='z',action=action,
                                            output='light.a',kind=kind)|kw)
        if error:
            self.conn.send_error.assert_called_once()
            return
        self.conn.send_error.assert_not_called()
        return self.conn.send_result.call_args.args[1]

    async def start(self,kind='min_3'):
        p=await self.call('preview',kind)
        return await self.call('start',kind,plan_id=p['plan_id'],confirm=True)

    async def test_confirmation_scope_and_storage(self):
        p=await self.call('preview','cool')
        self.assertEqual(p['desired']['color_temp_kelvin'],4600)
        await self.call('start','cool',plan_id=p['plan_id'],error=True)
        await self.call('start','warm',plan_id=p['plan_id'],confirm=True,error=True)
        await self.call('preview',output='light.b',error=True)
        await self.call('preview',output='light.other',error=True)
        self.h.services.async_call.assert_not_called()
        run=await self.start()
        await self.call('preview',error=True)
        await self.test._task
        r=await self.call('status',test_id=run['test_id'])
        self.assertEqual((r['state'],r['restore'],r['matched']),('completed','restored',True))
        self.assertEqual([x.args[2]['entity_id'] for x in self.h.services.async_call.await_args_list],['light.a']*2)
        data=await self.call('save',test_id=r['test_id'],visual='yes')
        self.assertEqual(data['suggest']['lowest_visible'],3)
        profile=data['profile']
        self.assertNotIn('light.a',str(profile))
        for bad in [dict(profile,token='x'),dict(profile,model_key='b'*64),dict(profile,observations={'min_3':'bad'})]:
            await self.call('review',profile=bad,error=True)
        await self.call('import',profile=profile,error=True)
        await self.call('review',profile=profile)
        ref=await self.call('import',profile=profile,confirm=True)
        self.assertEqual(ref['reference'],{'min_3':'yes'})
        self.assertFalse((await self.call('reset'))['records'])
        self.assertEqual(self.h.services.async_call.await_count,2)

    async def test_interruption_and_stale_plan(self):
        p=await self.call('preview')
        self.z._generation+=1
        await self.call('start',plan_id=p['plan_id'],confirm=True,error=True)
        run=await self.start('fade')
        await asyncio.sleep(.01)
        self.test.interrupt()
        await asyncio.gather(self.test._task,return_exceptions=True)
        self.h.services.async_call.assert_awaited_once()
        self.assertEqual((await self.call('status',test_id=run['test_id']))['restore'],'skipped')

    async def test_disconnect_stop_and_missing(self):
        for action in ('cancelled','disconnected'):
            with patch.object(guided_test,'LEASE',0 if action=='disconnected' else 3):
                run=await self.start()
                await asyncio.sleep(.01)
                if action=='cancelled':
                    await self.call('stop',test_id=run['test_id'])
                await self.test._task
                r=await self.call('status',test_id=run['test_id'])
                self.assertEqual((r['state'],r['restore']),(action,'restored'))
        self.h.states['light.a']=state('unavailable')
        await self.call('preview',error=True)

    async def test_timeout_unowned(self):
        self.h.services.async_call.side_effect=TimeoutError
        run=await self.start()
        await self.test._task
        r=await self.call('status',test_id=run['test_id'])
        self.assertEqual((r['state'],r['restore']),('timeout','skipped'))
        self.h.services.async_call.assert_awaited_once()

    def test_isolated_wake_motion_and_external(self):
        from test_behaviors import settings, wake
        s=settings([wake(duration_minutes=12),dict(type='motion',id='m',name='Motion',
            motion_entity='binary_sensor.desk',motion_timeout=80)])
        s['external_off']='enforce'
        snapshots={'light.a':{'state':'on','dimmable':True,'kelvin':True,'transition':True}}
        items=guided_test.scenarios(s,snapshots)
        self.assertEqual([x['period'] for x in items],['wake','presence','external','recovery'])
        self.assertEqual([c['elapsed'] for c in items[0]['commands']],[0,360,720])
        self.assertEqual(items[1]['commands'][-1]['elapsed'],80)
        self.assertEqual(items[2]['decision'],'enforce')
        self.assertEqual(snapshots['light.a']['state'],'on')
        self.h.services.async_call.assert_not_called()

    async def test_unavailable_or_unrelated_owner_before_restore(self):
        run=await self.start('start')
        await asyncio.sleep(.01)
        self.h.states['light.a']=state('unavailable')
        await self.test._task
        r=await self.call('status',test_id=run['test_id'])
        self.assertEqual(r['restore'],'skipped')
        self.h.services.async_call.assert_awaited_once()

    async def test_group_and_replaced_output_blocked(self):
        plan=await self.call('preview')
        with patch.object(probe_profiles,'identity',return_value=('another', 'a'*64)):
            await self.call('start',confirm=True,plan_id=plan['plan_id'],error=True)
        self.h.states['light.a'].attributes['entity_id']=['light.c','light.d']
        await self.call('preview',error=True)
        self.h.services.async_call.assert_not_called()


    async def test_latency_comparison(self):
        self.enterContext(patch.object(guided_test, 'DARK_PAUSE', 0))
        self.h.states['sensor.lux'] = state('1', device_class='illuminance')
        self.z._events.extend([
            dict(event='input_received', press_id='one', offset_ms=.4),
            dict(event='output_dispatched', press_id='one', light='light.a', operation='turn_on', offset_ms=12, at='now'),
            dict(event='output_state_reported', press_id='two', light='light.a', state='on', offset_ms=50),
            dict(event='output_state_reported', press_id='one', light='light.a', state='on', offset_ms=154),
        ])
        await self.call('preview','timing',sensor='light.b',error=True)
        p = await self.call('preview','timing',sensor='sensor.lux')
        await self.call('start','timing',confirm=True,plan_id=p['plan_id'],error=True)
        async def echo_lux(domain, op, data, **kw):
            await self.echo(domain,op,data,**kw)
            self.h.states['sensor.lux'].state = '40' if op=='turn_on' else '1'
        self.h.services.async_call.side_effect = echo_lux
        run = await self.call('start','timing',sensor='sensor.lux',confirm=True,plan_id=p['plan_id'])
        for step in self.test._report['steps']:
            step['seconds'] = 0
        await self.test._task
        r = await self.call('status',test_id=run['test_id'])
        self.assertEqual(r['press']['on'],154)
        self.assertEqual(r['restore'],'restored')
        self.assertTrue(all(o['lux_ms'] is not None for o in r['observations']))
        calls = self.h.services.async_call.await_args_list
        self.assertEqual(calls[0].args[2], {'entity_id':'light.a'})
        self.assertEqual([c.args[1] for c in calls], ['turn_on','turn_off']*len(p['steps']))

    async def test_suite_is_read_only(self):
        from lightlayer_runtime_test.suite_110 import LIVE
        suite = await self.call('suite')
        self.assertEqual({c['id'] for c in suite['cases'] if c['mode']=='live'}, set(LIVE))
        self.assertEqual(len({c['issue'] for c in suite['cases']}),21)
        self.assertEqual([x['action'] for x in suite['examples']['presence']['commands']],['on','off'])
        self.h.services.async_call.assert_not_called()
        await self.call('suite', output='light.other', error=True)

    async def test_temporary_scenarios_restore_off(self):
        from copy import deepcopy
        from lightlayer_runtime_test import suite_110
        original = deepcopy(self.z._settings)
        self.z._output_intents['light.b'] = dict(confirmed=True)
        self.enterContext(patch.object(guided_test, 'DARK_PAUSE', 0))
        for kind in suite_110.LIVE:
            with self.subTest(kind=kind):
                plan = await self.call('preview', kind)
                self.assertEqual(plan['initial'], 'off')
                if kind=='wake_off':
                    self.assertEqual(plan['seconds'],25)
                    self.assertEqual(plan['steps'][-1]['seconds'],10)
                if kind=='wake_return':
                    self.assertEqual(plan['seconds'],30)
                run = await self.start(kind)
                # Compress only the test clock after the server has validated the plan.
                for step in self.test._report['steps']:
                    step['seconds'] = 0
                await self.test._task
                r = await self.call('status',test_id=run['test_id'])
                self.assertEqual((r['state'], r['restore']), ('completed','restored'))
                self.assertEqual(len(r['observations']),len(plan['steps']))
                self.assertTrue(all(x['matched'] for x in r['observations']))
                self.assertEqual(self.h.states['light.a'].state,'off')
                await self.call('save',test_id=run['test_id'],visual='yes',error=True)
        self.assertEqual(self.z._settings,original)
        self.assertTrue(self.z._output_intents['light.b']['confirmed'])

    async def test_lit_restore_and_stale_snapshot(self):
        self.h.states['light.a']=state('on',**self.attr,color_mode='color_temp',
                                       color_temp_kelvin=3400,brightness=147)
        preview = await self.call('preview','levels')
        self.h.states['light.a'].attributes['brightness']=148
        await self.call('start','levels',confirm=True,plan_id=preview['plan_id'],error=True)
        await self.call('preview','wake_off',error=True)
        self.h.services.async_call.assert_not_called()
        run = await self.start('levels')
        await asyncio.sleep(.01)
        await self.call('stop',test_id=run['test_id'])
        await self.test._task
        r = await self.call('status',test_id=run['test_id'])
        self.assertEqual((r['state'],r['restore']),('cancelled','restored'))
        current = self.h.states['light.a']
        self.assertEqual(current.state,'on')
        self.assertEqual(current.attributes['brightness'],148)
        self.assertEqual(current.attributes['color_temp_kelvin'],3400)

    async def test_lost_ownership_and_unsupported_color(self):
        self.h.states['light.a']=state('on',**self.attr,color_mode='hs',brightness=123)
        await self.call('preview','levels',error=True)
        self.h.states['light.a']=state('off',**self.attr)
        run=await self.start('wake_return')
        await asyncio.sleep(.01)
        self.h.states['light.a']=state('on',**self.attr,brightness=222)
        await self.test._task
        r=await self.call('status',test_id=run['test_id'])
        self.assertEqual(r['restore'],'skipped')
        self.h.services.async_call.assert_awaited_once()
        await self.call('status',test_id=run['test_id'],output='light.b',error=True)


class IdentityTests(IsolatedAsyncioTestCase):
    async def test_exact_firmware_and_endpoint_without_private_ids(self):
        device=SimpleNamespace(manufacturer='Example',model='L',sw_version='1')
        entry=SimpleNamespace(platform='mqtt',id='private',entity_id='light.home',
                              device_id='secret',capabilities={})
        registry=Mock()
        registry.async_get.return_value=entry
        devices=Mock()
        devices.async_get.return_value=device
        with patch.object(probe_profiles.er,'async_get',return_value=registry), \
             patch.object(probe_profiles.dr,'async_get',return_value=devices), \
             patch.object(probe_profiles.er,'async_entries_for_device',create=True,return_value=[entry]) as rows:
            key=probe_profiles.identity(None,'light.home')[1]
            self.assertEqual(len(key),64)
            hass=FakeHA()
            with patch.dict(Store.data,{DOMAIN+'.probe_profiles':{
                    'secret/private':dict(model_key=key,records={'fade':{'visual':'yes'}})}}):
                catalog=await probe_profiles.catalog_observations(hass,['light.home','light.home'])
                self.assertEqual(catalog,[dict(vendor='Example',model='L',platform='mqtt',
                                               firmware='1',observations={'fade':'yes'})])
                device.sw_version='2'
                self.assertEqual(await probe_profiles.catalog_observations(hass,['light.home']),[])
            self.assertNotEqual(probe_profiles.identity(None,'light.home')[1],key)
            rows.return_value=[entry,entry]
            self.assertIsNone(probe_profiles.identity(None,'light.home')[1])
            entry.capabilities={'endpoint_id':1}
            other=probe_profiles.identity(None,'light.home')[1]
            entry.capabilities={'endpoint_id':2}
            self.assertNotEqual(probe_profiles.identity(None,'light.home')[1],other)
