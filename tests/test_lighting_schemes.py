"""Shared lighting schemes and topology validation, real backend functions."""
from copy import deepcopy
from datetime import datetime
import unittest
from unittest.mock import AsyncMock, Mock
from test_runtime import FakeHA, DEFAULTS
from lightlayer_runtime_test.shared_model import normalize_shared_profiles, assign_shared_profile, materialize_channels
from lightlayer_runtime_test.logic import validate_lighting_type, get_profile
from lightlayer_runtime_test.panel_api import ws_save_zone, ws_save_shared, ws_delete_zone, _normalized_zone


def zone(key='room', **kw):
    return {**deepcopy(DEFAULTS), 'key':key,'name':key,'lights':['light.'+key], 'behaviors':[], **kw}


def scheme(key='p_main', targets=None, **kw):
    return {'id':key,'name':key,'targets':targets or [],'settings':{'day_brightness':63,'evening_brightness':32,'night_brightness':7,'set_color_temperature':False,**kw}}


class SchemeTests(unittest.IsolatedAsyncioTestCase):
    def test_create_without_targets_and_assign(self):
        zones=[zone(),zone('hall')];raw=[scheme(),scheme('p_alt', ['hall'])];profiles=normalize_shared_profiles(raw,zones,DEFAULTS)
        assigned=assign_shared_profile(profiles,'hall','p_main');self.assertEqual(assigned[0]['targets'],['hall']);self.assertEqual(assigned[1]['targets'],[]);self.assertEqual(profiles[1]['targets'],['hall'])
        assigned=assign_shared_profile(assigned,'room','p_main');effective=materialize_channels(zones,[],assigned)
        self.assertEqual([z['day_brightness'] for z in effective],[63,63]);self.assertEqual([z['set_color_temperature'] for z in effective],[False,False]);self.assertEqual(zones[0]['day_brightness'],85)
        self.assertEqual(get_profile(effective[0],datetime(2026,1,1,1,0))[0],7)
        self.assertEqual(get_profile(effective[0],datetime(2026,1,1,18,0))[0],32)
        unlinked=assign_shared_profile(assigned,'room','');self.assertEqual(materialize_channels(zones,[],unlinked)[0]['day_brightness'],85)
    def test_old_profile_does_not_change_zone_color_option(self):
        raw=scheme(targets=['room']);raw['settings'].pop('set_color_temperature');zones=[zone(set_color_temperature=False)];p=normalize_shared_profiles([raw],zones,DEFAULTS);self.assertNotIn('set_color_temperature',p[0]['settings']);self.assertFalse(materialize_channels(zones,[],p)[0]['set_color_temperature'])
    def test_invalid_assignments(self):
        with self.assertRaises(ValueError):assign_shared_profile([scheme()],'room','missing')
        with self.assertRaises(ValueError):normalize_shared_profiles([scheme(targets=['room']),scheme('alt',['room'])],[zone()],DEFAULTS)
        with self.assertRaises(ValueError):normalize_shared_profiles([scheme(set_color_temperature='false')],[zone()],DEFAULTS)
    def test_types_and_legacy(self):
        for kind,lights,relays in [('SMART_RELAY_NORMAL_LIGHT',[],['switch.r']),('SMART_RELAY_SMART_LIGHT',['light.a'],['switch.r']),('DIRECT_CONNECT_SMART_LIGHT',['light.a'],[]),('SMART_LIGHT_WITH_NORMAL_SWITCH',['light.a'],[])]:
            v=_normalized_zone(zone(lighting_type=kind,lights=lights,relay_outputs=relays),'room');self.assertEqual(v['lighting_type'],kind)
        self.assertEqual(_normalized_zone(zone(),'room')['lighting_type'],'auto')
        for kind,lights,relays in [('SMART_RELAY_NORMAL_LIGHT',['light.a'],['switch.r']),('SMART_RELAY_SMART_LIGHT',['light.a'],[]),('DIRECT_CONNECT_SMART_LIGHT',['light.a'],['switch.r'])]:
            with self.assertRaises(ValueError):_normalized_zone(zone(lighting_type=kind,lights=lights,relay_outputs=relays),'room')
    async def test_zone_save_changes_membership_and_keeps_custom_values(self):
        h=FakeHA();h.config_entries.async_reload=AsyncMock(return_value=True);z=zone(day_brightness=44);h.entry.data={'managed_lights':[z],'lighting_schemes':[scheme()]};c=Mock()
        msg={'id':1,'entry_id':'demo','light_key':'room','zone':z,'profile_id':'p_main','revision':''}
        await ws_save_zone(h,c,msg);c.send_error.assert_not_called();self.assertEqual(h.entry.options['lighting_schemes'][0]['targets'],['room']);self.assertEqual(h.entry.options['managed_lights'][0]['day_brightness'],44)
        await ws_save_zone(h,c,{**msg,'profile_id':''});self.assertEqual(h.entry.options['lighting_schemes'][0]['targets'],[]);self.assertEqual(h.entry.options['managed_lights'][0]['day_brightness'],44);h.services.async_call.assert_not_called()
    async def test_new_zone_with_scheme(self):
        h=FakeHA();h.config_entries.async_reload=AsyncMock(return_value=True);h.entry.data={'managed_lights':[zone()],'lighting_schemes':[scheme()]};c=Mock();await ws_save_zone(h,c,{'id':1,'entry_id':'demo','light_key':'','zone':zone('new'),'profile_id':'p_main','revision':''});c.send_error.assert_not_called();key=h.entry.options['managed_lights'][1]['key'];self.assertEqual(h.entry.options['lighting_schemes'][0]['targets'],[key])
    async def test_central_save_and_delete_last_target(self):
        h=FakeHA();h.config_entries.async_reload=AsyncMock(return_value=True);h.entry.data={'managed_lights':[zone(),zone('other')]};c=Mock();await ws_save_shared(h,c,{'id':1,'entry_id':'demo','rules':[],'profiles':[scheme(targets=['room']),scheme('unused')],'revision':''});c.send_error.assert_not_called();await ws_delete_zone(h,c,{'id':2,'entry_id':'demo','light_key':'room','revision':''});c.send_error.assert_not_called();self.assertEqual([p['targets'] for p in h.entry.options['lighting_schemes']],[[],[]]);h.services.async_call.assert_not_called()


class SetupTests(unittest.IsolatedAsyncioTestCase):
    async def test_cursor_conflict_and_no_actuation(self):
        from lightlayer_runtime_test.panel_api import ws_initial_setup
        h, c = FakeHA(), Mock()
        h.entry.options = {'lighting_schemes': [scheme()]}
        cursor = dict(version=1, state='active', step='visibility', imported=True)
        msg = dict(id=1, entry_id='demo', previous={}, progress=cursor)
        await ws_initial_setup(h, c, msg)
        c.send_error.assert_not_called()
        self.assertEqual(h.entry.options['initial_setup'], cursor)
        self.assertEqual(h.entry.options['lighting_schemes'], [scheme()])
        await ws_initial_setup(h, c, msg)
        c.send_error.assert_called_once()
        h.services.async_call.assert_not_called()

    async def test_setup_survives_failed_first_save_then_completes(self):
        h, c = FakeHA(), Mock()
        h.config_entries.async_reload = AsyncMock(side_effect=[False, True, True])
        setup = dict(version=1, state='active', step='summary', imported=False,
                     starter=dict(name='Work', scheme_id='', policy='custom', preset='custom', fade_in=2.1))
        h.entry.data = {'managed_lights': []}
        h.entry.options = {'initial_setup': setup}
        msg = dict(id=1, entry_id='demo', light_key='', zone=zone(), profile_id='', revision='')
        await ws_save_zone(h, c, msg)
        c.send_error.assert_called_once()
        self.assertEqual(h.entry.options['initial_setup'], setup)
        c.reset_mock()
        await ws_save_zone(h, c, msg)
        c.send_error.assert_not_called()
        self.assertEqual(h.entry.options['initial_setup']['state'], 'completed')
        self.assertNotIn('starter', h.entry.options['initial_setup'])

    async def test_new_shared_scheme_with_first_light(self):
        h, c = FakeHA(), Mock()
        h.config_entries.async_reload = AsyncMock(return_value=True)
        h.entry.data = {'managed_lights': [], 'lighting_schemes': [scheme()]}
        msg = dict(id=1, entry_id='demo', light_key='', zone=zone(day_brightness=88),
                   profile_id='', create_scheme='Desk', revision='')
        await ws_save_zone(h, c, msg)
        c.send_error.assert_not_called()
        old, new = h.entry.options['lighting_schemes']
        self.assertEqual(old['targets'], [])
        self.assertEqual(new['targets'], [h.entry.options['managed_lights'][0]['key']])
        self.assertEqual(new['settings']['day_brightness'], 88)
        h.services.async_call.assert_not_called()


class OutputRoleTests(unittest.TestCase):
    def test_role_defaults_preserve_per_output_overrides_and_legacy_import(self):
        raw = zone(lights=['light.a','light.b','light.c'],
                   per_light={'light.a': {'role':'ambient'}, 'light.b': {'role':'ambient','brightness_scale':95}},
                   output_roles={'ambient': {'brightness_scale':50,'kelvin_offset':-350}})
        saved = _normalized_zone(raw, 'room')
        actual = materialize_channels([saved], [], [scheme(targets=['room'])])[0]
        self.assertEqual(actual['per_light']['light.a']['brightness_scale'], 50)
        self.assertEqual(actual['per_light']['light.b']['brightness_scale'], 95)
        self.assertEqual(actual['per_light']['light.b']['kelvin_offset'], -350)
        self.assertNotIn('light.c', actual['per_light'])
        self.assertNotIn('brightness_scale', saved['per_light']['light.a'])
        self.assertEqual(_normalized_zone(saved, 'room')['output_roles'], raw['output_roles'])
        self.assertEqual(_normalized_zone(zone(), 'room')['output_roles'], {})

    def test_bad_role_reference_or_settings(self):
        for roles in [{}, {'x':{'brightness_scale':210}}, {'x':{'fade_in':2}}, {'x':{'kelvin_offset':False}}]:
            with self.assertRaises(ValueError):
                _normalized_zone(zone(per_light={'light.room':{'role':'x'}}, output_roles=roles), 'room')
