"""Controller restore is opt-in and separate from the existing merge operation."""
import unittest
from unittest.mock import Mock, AsyncMock, patch

from test_runtime import FakeHA
from test_lighting_schemes import zone, scheme
from lightlayer_runtime_test import controller_backup as backup
from lightlayer_runtime_test.panel_api import ws_import_backup, _revision


class FullRestore(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.h = FakeHA()
        self.h.entry.data = dict(managed_lights=[zone('previous')], room_scenes=[],
                                 lighting_schemes=[scheme('old', ['previous'])])
        self.h.config_entries.async_reload = AsyncMock(return_value=True)
        self.c = Mock()
        self.payload = dict(schema_version=4, controller_backup=1, managed_lights=[zone()],
                            shared_behaviors=[], lighting_schemes=[scheme('new', ['room'])],
                            initial_setup=dict(version=1, step='configuration', state='completed', imported=True),
                            visibility_policy=dict(default='zone', overrides={}), home_mode='sleep',
                            standalone_controls=[], switch_presets=[],
                            room_scenes=[dict(id='cinema', name='Cinema', scope='all', targets={}, priority=93)])
        data = self.h.entry.data
        self.msg = dict(id=1, entry_id='demo', backup=self.payload,
                        revision=_revision(data['managed_lights'], [], data['lighting_schemes']),
                        full_revision=backup.revision(data))

    async def test_first_light_checkpoint_round_trip(self):
        starter = dict(policy='custom', preset='custom', name='Desk', scheme_id='',
                       schedule_interpolation='linear', day_brightness=88, fade_out=1.5,
                       lux_control=dict(sensor='sensor.desk'))
        checkpoint = dict(version=1, step='summary', state='active', imported=False, starter=starter)
        self.payload.update(managed_lights=[], lighting_schemes=[], room_scenes=[], initial_setup=checkpoint)
        with patch('lightlayer_runtime_test.panel_api.visibility_inventory',return_value=[]):
            await ws_import_backup(self.h,self.c,self.msg)
        self.c.send_error.assert_not_called()
        self.assertIn('sensor.desk', backup.references(self.payload))
        self.assertEqual(self.h.entry.options['initial_setup'], checkpoint)
        for invalid in [dict(lights=['light.a']),dict(day_brightness=0),dict(policy='invalid')]:
            with self.assertRaises(ValueError):
                backup.validate_cursor(dict(checkpoint, starter={**starter, **invalid}))

    async def test_restore_seasonal_daylight_and_feedback(self):
        point = dict(name='Noon',time='12:00',anchor='daylight',offset=50,
                     brightness=70,kelvin=3500,winter={'brightness':95},summer={'kelvin':4200})
        config = dict(schedule_periods=[point],schedule_season='auto',
                      profile_apply_mode='continuous',lux_control=dict(sensor='sensor.desk',target=320))
        self.payload['lighting_schemes'][0]['settings'].update(config)
        self.payload['managed_lights'][0].update(config)
        with patch('lightlayer_runtime_test.panel_api.visibility_inventory',return_value=[]):
            await ws_import_backup(self.h,self.c,self.msg)
        self.c.send_error.assert_not_called()
        result = self.h.entry.options
        for row in (result['managed_lights'][0],result['lighting_schemes'][0]['settings']):
            self.assertEqual(row['schedule_season'],'auto')
            self.assertEqual(row['lux_control']['target'],320)
            for key, value in point.items():
                self.assertEqual(row['schedule_periods'][0][key],value)
        self.h.services.async_call.assert_not_called()

    async def test_preset_round_trip(self):
        from lightlayer_runtime_test.light_presets import propose
        from lightlayer_runtime_test.panel_api import _normalized_zone
        self.payload.update(propose(self.payload,'room','Bedroom','',_normalized_zone)[0])
        with patch('lightlayer_runtime_test.panel_api.visibility_inventory',return_value=[]):
            await ws_import_backup(self.h,self.c,self.msg)
        self.c.send_error.assert_not_called()
        result = self.h.entry.options
        self.assertEqual(result['light_presets'],self.payload['light_presets'])
        self.assertEqual(result['managed_lights'][0]['light_preset_id'],result['light_presets'][0]['id'])

    async def test_replace(self):
        with patch('lightlayer_runtime_test.panel_api.visibility_inventory',return_value=[]):
            await ws_import_backup(self.h,self.c,self.msg)
        self.c.send_error.assert_not_called()
        result = self.h.entry.options
        self.assertEqual([z['key'] for z in result['managed_lights']], ['room'])
        self.assertEqual(result['room_scenes'][0]['priority'], 93)
        self.assertEqual(result['lighting_schemes'][0]['id'], 'new')
        self.assertEqual(result['initial_setup'], self.payload['initial_setup'])
        self.assertEqual(result['home_mode'], 'sleep')
        self.h.services.async_call.assert_not_called()

    async def test_stale_or_invalid_rejected_before_write(self):
        for changed in [dict(initial_setup={'state':'junk'}), dict(room_scenes=self.payload['room_scenes']*2),
                        dict(room_scenes=[dict(self.payload['room_scenes'][0],targets={'missing':{}})]),
                        dict(controller_backup=0)]:
            await ws_import_backup(self.h,self.c,dict(self.msg,backup={**self.payload,**changed}))
        self.h.entry.data['scene_version']='changed'
        await ws_import_backup(self.h,self.c,self.msg)
        self.assertEqual(self.c.send_error.call_count,5)
        self.h.config_entries.async_reload.assert_not_called()

    async def test_scene_only_rooms_and_rollback(self):
        self.payload['room_scenes'][0].update(scope=['area:office','light:room'],favorites=['hall'])
        self.payload['room_scenes'].append(dict(id='old',name='Old',favorites=['hall'],brightness=60,kelvin=3100))
        registry = Mock()
        registry.async_get_area.side_effect = lambda room: None if room == 'hall' else room
        with patch('lightlayer_runtime_test.panel_api.ar.async_get',return_value=registry), patch(
                'lightlayer_runtime_test.panel_api.visibility_inventory',return_value=[]):
            await ws_import_backup(self.h,self.c,self.msg)
            self.c.send_error.assert_called_once()
            self.h.config_entries.async_reload.assert_not_called()
            registry.async_get_area.side_effect = lambda room: room
            self.h.config_entries.async_reload.side_effect = [False,True,True]
            await ws_import_backup(self.h,self.c,self.msg)
            self.assertEqual(self.h.entry.options,{})
            await ws_import_backup(self.h,self.c,self.msg)
        scenes = self.h.entry.options['room_scenes']
        self.assertEqual(scenes[0]['scope'],['area:office','light:room'])
        self.assertEqual([s['favorites'] for s in scenes],[['hall'],['hall']])

    def test_bad_library(self):
        with self.assertRaises(ValueError):
            backup.merge_recipes([], [None])

    async def test_library_restore_conflict_and_rollback(self):
        from test_switch_presets import device_info, row, mqtt, guided_preset
        from lightlayer_runtime_test.switch_presets import preset_library, preset_key
        from lightlayer_runtime_test.panel_api import ws_switch_presets, ws_import_preview
        preset, _, _ = guided_preset(device_info(), [row(mqtt('single_l1'), t) for t in (0,2,4)],
                                     [row(mqtt('double_l1'), t) for t in (7,10)])
        key = preset_key(preset)
        choice = {key: dict(id='a'*64, decision='kept')}
        library = preset_library(self.h)
        with patch.dict(library.store.data, {}, clear=True), patch(
                'lightlayer_runtime_test.panel_api.visibility_inventory',return_value=[]):
            await library._save_state([preset], ['b'*64], choice)
            await ws_switch_presets(self.h,self.c,dict(id=1, backup_only=True))
            self.payload.update(self.c.send_result.call_args.args[1])
            await library._save_state([], ['c'*64], {})
            self.h.config_entries.async_reload.side_effect = [False, True, True]
            await ws_import_backup(self.h,self.c,self.msg)
            self.c.send_error.assert_called_once()
            self.assertEqual(await library._load_state(), ([], ['c'*64], {}))
            self.c.reset_mock()
            await ws_import_backup(self.h,self.c,self.msg)
            self.c.send_error.assert_not_called()
            state = await library._load_state()
            self.assertEqual(state, ([preset], ['c'*64,'b'*64], choice))
            self.assertEqual(backup.merge_library(state, {'switch_presets':[]}), state)
            self.payload['converter_choices']={key:dict(id='a'*64, decision='adopted')}
            with patch('homeassistant.helpers.entity_registry.async_get'), patch(
                    'homeassistant.helpers.device_registry.async_get'):
                await ws_import_preview(self.h,self.c,self.msg)
            self.assertIn('Conflicting', self.c.send_result.call_args.args[1]['library_error'])
            with self.assertRaises(ValueError):
                backup.merge_library(state, self.payload)
            self.assertEqual(await library._load_state(), state)
            for bad in [dict(ignored_matches=['bad']), dict(ignored_matches=['d'*64]*(backup.MAX_PRESETS+1)),
                        dict(converter_choices=choice)]:
                with self.assertRaises(ValueError):
                    backup.merge_library(state,dict(switch_presets=[],**bad))
