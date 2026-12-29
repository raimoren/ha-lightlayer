"""Read-only indirect action diagnostics."""
import unittest
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock, patch
import sys
from test_runtime import FakeHA, ws_conflicts
from lightlayer_runtime_test.conflict_scan import inspect_paths, collect_context


class ConflictTests(unittest.TestCase):
    def scan(self, actions, scripts=None, **kwargs):
        return inspect_paths({'light.a':('device','office')},
            {'light.a':'office','light.b':'hall'}, {'automation.watch':actions},
            scripts or {}, {'scene.movie':['light.a','light.b']},
            {'switch.adaptive':['light.a']}, **kwargs)

    def test_paths_and_other_room(self):
        paths=self.scan([{'choose':[{'sequence':[{'action':'script.start'}]}]}],
            {'script.start':[{'service':'scene.turn_on','target':{'entity_id':'scene.movie'}}]})['paths']
        chain=['automation.watch','script.start','scene.movie']
        self.assertIn(dict(path=chain,reason='outside',target='light.b'),paths)
        self.assertIn(dict(path=chain,reason='scene',target='light.a'),paths)
        self.assertIn(dict(path=['switch.adaptive'],reason='adaptive',target='light.a'),paths)

    def test_unresolved_templates_and_cycles(self):
        paths=self.scan([{'action':'script.turn_on','target':{'entity_id':['script.test','script.missing']}},
                         {'action':'light.turn_on','target':{'entity_id':'{{ private.value }}'}},
                         {'action':'switch.turn_on','target':{'area_id':'office'}}],
                        {'script.test':[{'action':'script.test'}]})['paths']
        self.assertTrue({'cycle','dynamic','unresolved'} <= {p['reason'] for p in paths})
        self.assertNotIn('private',repr(paths))
        self.assertFalse(any(p['reason']=='action' for p in paths))

    def test_bounds_and_disabled_actions(self):
        scripts={f'script.s{i}':[{'action':f'script.s{i+1}'}] for i in range(12)}
        result=self.scan([{'action':'script.s0'},{'enabled':False,'action':'light.toggle','entity_id':'light.a'}],scripts)
        self.assertIn('depth',{p['reason'] for p in result['paths']})
        self.assertFalse(any(p['reason']=='action' for p in result['paths']))
        self.assertTrue(self.scan([{'action':'script.s0'}],scripts,limit=2)['truncated'])

    def test_context_without_optional_components(self):
        h=FakeHA()
        h.states.async_all=lambda:[]
        self.assertEqual(collect_context(h,Mock(),Mock(),{},{}),
                         {'paths':[],'trace_entities':[],'truncated':False})
        h.states.async_all=lambda:[Obj(entity_id='switch.adaptive',attributes={'configuration':{'lights':['light.a']}},state='on'),
                                   Obj(entity_id='sensor.traces',attributes={},state='unknown')]
        registry=Mock()
        registry.async_get.side_effect=lambda eid:Obj(platform='tracelayer' if eid.startswith('sensor.') else 'adaptive_lighting')
        result=collect_context(h,registry,Mock(),{'light.a':(None,None)},{})
        self.assertEqual(result['trace_entities'],['sensor.traces'])
        self.assertEqual(result['paths'][0]['reason'],'adaptive')
        h.services.async_call.assert_not_called()


class AutomationTests(unittest.IsolatedAsyncioTestCase):
    async def test_disabled_automation_is_excluded(self):
        await self.check_chain(False)

    async def test_direct_service_with_renamed_script(self):
        await self.check_chain(True)

    async def check_chain(self, direct):
        h=FakeHA()
        h.entry.data={'managed_lights':[dict(key='a',name='Desk',lights=['light.a'])]}
        h.states=Mock()
        h.states.is_state.side_effect=lambda eid,state:eid=='automation.enabled'
        h.states.async_all.return_value=[
            Obj(entity_id='automation.enabled', state='on'),
            Obj(entity_id='automation.disabled', state='off'),
            Obj(entity_id='script.room', state='off')]
        h.states.get.return_value=Obj(name='Room',state='on')
        api, scripts = Mock(), Mock()
        api.automations_with_entity.return_value=[]
        api.entities_in_automation.return_value=[] if direct else ['script.room']
        h.states.get.return_value.attributes={'id':'demo'}
        api.async_get_config_editor.return_value.async_get=AsyncMock(return_value={
            'actions':[{'choose':[{'sequence':[{'action':'script.original','data':{'secret':'PRIVATE'}}]}]}]
        } if direct else None)
        scripts.async_get_config_editor.return_value.async_get=AsyncMock(return_value={
            'sequence':[{'service':'script.original','enabled':False}]})
        scripts.entities_in_script.return_value=['light.a']
        api.devices_in_automation.return_value=api.areas_in_automation.return_value=[]
        scripts.devices_in_script.return_value=scripts.areas_in_script.return_value=[]
        c=Mock()
        with patch.object(sys.modules['homeassistant.components'],'automation',api,create=True), \
                patch.object(sys.modules['homeassistant.components'],'script',scripts,create=True), \
                patch('lightlayer_runtime_test.panel_api.er.async_get') as reg:
            reg.return_value.async_get.side_effect=lambda eid:Obj(unique_id='original') if eid=='script.room' else None
            await ws_conflicts(h,c,dict(entry_id='demo',id=1))
        data=c.send_result.call_args.args[1]
        self.assertEqual([x['automation'] for x in data['automations']],['automation.enabled'])
        self.assertNotIn('automation.disabled',repr(data))
        self.assertNotIn('PRIVATE',repr(data))
        self.assertNotIn('cycle',repr(data))
        self.assertEqual(data['status'],'available' if direct else 'partial')
        self.assertIn(dict(path=['automation.enabled','script.room'], reason='reference',target='light.a'), data['paths'])
        h.services.async_call.assert_not_called()


    async def test_stable_core_snapshot(self):
        from lightlayer_runtime_test.conflict_scan import direct_calls
        h = FakeHA()
        h.states = Mock()
        h.states.async_all.return_value = [Obj(entity_id='script.renamed')]
        h.states.get.return_value.attributes = {'id': '42'}
        registry = Mock()
        registry.async_get.return_value.unique_id = 'original'
        reader = AsyncMock(return_value={
            'automation lab': [{'id': 42, 'action': [{'if': [], 'then': [
                {'service': 'script.original', 'data': {'secret': 'PRIVATE'}}]}]}],
            'script': {'original': {'sequence': [{'action': 'script.original', 'enabled': False}]}},
        })
        components = sys.modules['homeassistant.components']
        with patch.dict(sys.modules, {'homeassistant.config': Obj(async_hass_config_yaml=reader)}), \
                patch.object(components, 'automation', Obj(), create=True), \
                patch.object(components, 'script', Obj(), create=True):
            calls, partial = await direct_calls(h, registry, {'automation.lab': None})
        reader.assert_awaited_once_with(h)
        self.assertFalse(partial)
        self.assertEqual(calls, {'automation.lab': {'script.renamed'}, 'script.renamed': set()})
