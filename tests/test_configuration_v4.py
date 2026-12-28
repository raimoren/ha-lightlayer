"""One-time v3 upgrade, strict v4 import and stable identities."""
import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from test_runtime import FakeHA, DEFAULTS, DOMAIN, Store, mod
from lightlayer_runtime_test.configuration import convert_v3, REMOVED_FIELDS
from lightlayer_runtime_test.panel_api import _normalized_zone, ws_import_backup
from lightlayer_runtime_test.light import SmartZone, async_setup_entry
from lightlayer_runtime_test.shared_model import materialize_channels


def previous():
    z={**DEFAULTS,'key':'z_old','name':'Bedroom','lights':['light.original'],
       'sources':[{'kind':'entity','entity_id':'binary_sensor.wall','press_edge':'on'}],
       'rules':[{'id':'bedtime','name':'Bedtime','enabled':True,'trigger':{'type':'input','source':'entity|||binary_sensor.wall|','gesture':'double_auto'},'when':{'zone_state':'on'},'action':{'type':'slow_off','duration_seconds':60}}],
       'behaviors':[{'id':'alarm','name':'Wake up','type':'wake_up','enabled':False,'entity_id':'sensor.alarm'}]}
    return {'name':'Home','channels':[z],'shared_profiles':[{'id':'p_main','name':'Home','targets':['z_old'],'settings':{'day_brightness':63}}], 'shared_rules':[], 'visibility_policy':{'default':'hide','overrides':{}},'home_mode':'sleep'}


class MigrationTests(unittest.IsolatedAsyncioTestCase):
    def test_converter_keeps_identity_and_behavior(self):
        raw=previous();saved=deepcopy(raw);new=convert_v3(raw,_normalized_zone)
        self.assertEqual(raw,saved)
        self.assertEqual(new['schema_version'],4)
        self.assertFalse(set(new)&{'channels','shared_profiles','shared_rules'})
        a=new['managed_lights'][0];old=raw['channels'][0]
        self.assertFalse(set(a)&REMOVED_FIELDS)
        for k in ('key','name','lights','sources','relay_outputs'):self.assertEqual(a[k],old[k])
        self.assertEqual(a['rules'][0]['when']['light_state'],'on')
        self.assertEqual(a['rules'][0]['action'],old['rules'][0]['action'])
        self.assertFalse(a['behaviors'][0]['enabled'])
        self.assertEqual(new['home_mode'],'sleep')
        h=FakeHA();effective=materialize_channels(new['managed_lights'],new['shared_behaviors'],new['lighting_schemes'])[0]
        self.assertEqual(effective['day_brightness'],63)
        self.assertEqual(SmartZone(h,'demo',effective)._attr_unique_id,SmartZone(h,'demo',old)._attr_unique_id)
    def test_active_shortcut_refused(self):
        raw=previous();raw['channels'][0]['double_action']='slow_off'
        with self.assertRaisesRegex(ValueError,'legacy gesture shortcuts'):convert_v3(raw,_normalized_zone)
    def test_duplicate_identity_refused(self):
        raw=previous();raw['channels'].append(deepcopy(raw['channels'][0]))
        with self.assertRaisesRegex(ValueError,'duplicate stable'):convert_v3(raw,_normalized_zone)
    async def test_v4_setup_and_import(self):
        h=FakeHA();h.entry.data=convert_v3(previous(),_normalized_zone);h.config_entries.async_reload=AsyncMock(return_value=True)
        add=Mock();await async_setup_entry(h,h.entry,add)
        z=add.call_args.args[0][0];self.assertEqual(z._settings['day_brightness'],63)
        self.assertEqual(z._rules[0]['when']['light_state'],'on')
        c=Mock();await ws_import_backup(h,c,{'id':1,'entry_id':'demo','backup':previous(),'revision':''});c.send_error.assert_called_once();h.config_entries.async_reload.assert_not_called()
        c.reset_mock();await ws_import_backup(h,c,{'id':2,'entry_id':'demo','backup':h.entry.data,'revision':'','import_profiles':True});c.send_error.assert_not_called();self.assertEqual(len(h.entry.options['managed_lights']),1)
        self.assertFalse(set(h.entry.options['managed_lights'][0])&REMOVED_FIELDS);h.services.async_call.assert_not_called()
    async def test_migration_hook_backup_first_and_idempotent(self):
        # Import actual integration entry hook with the mocked HA setup boundary.
        mod('homeassistant.components.panel_custom',async_register_panel=AsyncMock())
        mod('homeassistant.components.http',StaticPathConfig=Mock())
        import importlib.util,sys
        from test_runtime import ROOT
        spec=importlib.util.spec_from_file_location('lightlayer_runtime_test.integration_entry',ROOT/'__init__.py')
        module=importlib.util.module_from_spec(spec);module.__package__="lightlayer_runtime_test";spec.loader.exec_module(module)
        h=FakeHA();h.entry.version=3;h.entry.data=previous();h.entry.options={'home_mode':'away'}
        before=deepcopy(h.entry.data)
        def update(e,**kw):
            self.assertEqual(Store.data[f'{DOMAIN}.demo.before_v4']['data'],before)
            for k,v in kw.items():setattr(e,k,v)
        h.config_entries.async_update_entry=Mock(side_effect=update)
        self.assertTrue(await module.async_migrate_entry(h,h.entry))
        self.assertEqual(h.entry.version,4);self.assertEqual(h.entry.options,{});self.assertEqual(h.entry.data['home_mode'],'away')
        self.assertTrue(await module.async_migrate_entry(h,h.entry));h.config_entries.async_update_entry.assert_called_once();h.services.async_call.assert_not_called()
        h.entry.version=3;h.entry.data=previous();h.config_entries.async_update_entry.reset_mock()
        with patch.object(Store,'async_save',new=AsyncMock(side_effect=OSError('backup failed'))), self.assertLogs(module.__name__,level='ERROR'):
            self.assertFalse(await module.async_migrate_entry(h,h.entry))
        h.config_entries.async_update_entry.assert_not_called();self.assertEqual(h.entry.data,previous())

    async def test_pause_actions_use_core_validation_and_light_targets(self):
        import importlib.util
        import sys
        from test_runtime import ROOT

        with patch.dict(sys.modules, {'voluptuous': None}):
            register = Mock()
            mod('homeassistant.helpers.service', async_register_platform_entity_service=register)
            mod('homeassistant.components.panel_custom', async_register_panel=AsyncMock())
            mod('homeassistant.components.http', StaticPathConfig=Mock())
            validators = mod('probatio', Optional=lambda key, **kw: key, In=tuple,
                             All=lambda *args: args, Range=lambda **kw: kw)
            spec = importlib.util.spec_from_file_location('lightlayer_runtime_test.integration_entry', ROOT/'__init__.py', submodule_search_locations=None)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            h = FakeHA()
            h.http = SimpleNamespace(async_register_static_paths=AsyncMock())
            with patch.object(module, 'register_ws'), patch.object(module, 'register_registry_sync'):
                self.assertTrue(await module.async_setup(h, {}))
            self.assertIs(module.vol, validators)
            actions = {call.args[2]: call.kwargs for call in register.call_args_list}
            for name in ('pause_automation', 'resume_automation'):
                action = actions[name]
                self.assertEqual(action['entity_domain'], 'light')
                self.assertEqual(action['func'], 'async_' + name)
                self.assertTrue(callable(getattr(SmartZone, action['func'])))
                self.assertEqual(action['schema']['scope'], ('both', 'occupancy', 'scheme'))
            self.assertEqual(actions['pause_automation']['schema']['duration'], (int, {'min':0, 'max':86400}))
            self.assertNotIn('duration', actions['resume_automation']['schema'])
            h.services.async_call.assert_not_called()

    async def test_preview_domain_guard_blocks_setup_before_forwarding(self):
        from lightlayer_runtime_test.migration import PREVIEW_DOMAIN, preview_entry_exists
        from lightlayer_runtime_test.logic import managed_output_conflicts
        import importlib.util
        from test_runtime import ROOT
        mod('homeassistant.components.panel_custom',async_register_panel=AsyncMock())
        mod('homeassistant.components.http',StaticPathConfig=Mock())
        spec=importlib.util.spec_from_file_location('lightlayer_runtime_test.integration_entry',ROOT/'__init__.py')
        module=importlib.util.module_from_spec(spec);module.__package__="lightlayer_runtime_test";spec.loader.exec_module(module)
        h=FakeHA()
        old=SimpleNamespace(domain=PREVIEW_DOMAIN, entry_id='preview')
        h.config_entries.async_entries=lambda domain:[old] if domain==PREVIEW_DOMAIN else [h.entry]
        h.config_entries.async_forward_entry_setups=AsyncMock()
        self.assertTrue(preview_entry_exists(h))
        with self.assertLogs(module.__name__,level='ERROR'):
            self.assertFalse(await module.async_setup_entry(h,h.entry))
        h.config_entries.async_forward_entry_setups.assert_not_awaited()
        h.services.async_call.assert_not_called()
        h.config_entries.async_entries=lambda domain:[h.entry] if domain==DOMAIN else []
        self.assertFalse(preview_entry_exists(h))
        zone={'lights':['light.preview','light.generated','light.real']}
        registry={'light.preview':SimpleNamespace(platform=PREVIEW_DOMAIN),
                  'light.generated':SimpleNamespace(platform=DOMAIN),
                  'light.real':SimpleNamespace(platform='mqtt')}
        self.assertEqual(managed_output_conflicts([zone], registry.get),['light.generated','light.preview'])

    async def test_preview_export_restores_all_v4_sections_with_new_domain(self):
        h=FakeHA()
        backup=convert_v3(previous(),_normalized_zone)
        tuning={'light.original':{'cap_brightness':True,'cap_transition':False,'kelvin_offset':100}}
        backup['managed_lights'][0]['per_light']=tuning
        h.entry.data={'schema_version':4,'managed_lights':[],'shared_behaviors':[],
                      'lighting_schemes':[],'visibility_policy':{'default':'visible','overrides':{}}}
        h.config_entries.async_reload=AsyncMock(return_value=True)
        c=Mock()
        await ws_import_backup(h,c,{'id':1,'entry_id':'demo','backup':backup,'revision':'',
                                    'import_profiles':True,'import_rules':True,'import_visibility':True})
        c.send_error.assert_not_called()
        self.assertEqual(h.entry.options['managed_lights'][0]['per_light'],tuning)
        self.assertEqual(h.entry.options['managed_lights'][0]['key'],'z_old')
        self.assertEqual(h.entry.options['managed_lights'][0]['lights'],['light.original'])
        self.assertEqual(h.entry.options['lighting_schemes'][0]['id'],'p_main')
        self.assertEqual(h.entry.options['visibility_policy']['default'],'hide')
        h.services.async_call.assert_not_called()
