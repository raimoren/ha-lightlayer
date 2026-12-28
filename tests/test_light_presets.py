"""Light preset propagation and validation through the admin endpoint."""
import unittest
from unittest.mock import AsyncMock, Mock
from test_runtime import FakeHA
from test_lighting_schemes import zone, scheme
from lightlayer_runtime_test.panel_api import ws_light_preset, _revision, _normalized_zone
from lightlayer_runtime_test.light_presets import propose, validate_library


class Presets(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.data = dict(managed_lights=[zone(), zone('hall'), zone('office')],
                         lighting_schemes=[scheme('home', ['room'])])
        self.options, _ = propose(self.data, 'room', 'Main', '', _normalized_zone)
        self.row = self.options['light_presets'][0]
        for z in self.options['managed_lights']:
            z['light_preset_id'] = self.row['id']

    def test_inherit_and_override(self):
        a,b,c = self.options['managed_lights']
        a.update(fade_in=1, external_off='inherit')
        c['fade_in'] = 3
        updated, changes = propose(self.options,'room','',self.row['id'],_normalized_zone)
        self.assertEqual(changes,[dict(name='hall',fields=['fade_in'])])
        self.assertEqual([z['fade_in'] for z in updated['managed_lights']], [1,1,3])
        self.assertEqual(b['fade_in'],2)
        self.assertEqual(updated['managed_lights'][1]['lights'],['light.hall'])

    def test_motion_binding_is_local(self):
        a,b,_ = self.data['managed_lights']
        for z in (a,b):
            z['behaviors'] = [dict(type='motion',name='Motion',motion_entity='binary_sensor.'+z['key'],motion_timeout=80)]
        options,_ = propose(self.data,'room','Motion','',_normalized_zone)
        a,b,_ = options['managed_lights']
        b['light_preset_id'] = a['light_preset_id']
        a['behaviors'][0]['motion_timeout'] = 35
        updated,_ = propose(options,'room','',a['light_preset_id'],_normalized_zone)
        motion = updated['managed_lights'][1]['behaviors'][0]
        self.assertEqual(motion['motion_timeout'],35)
        self.assertEqual(motion['motion_entity'],'binary_sensor.hall')

    def test_incompatible_wiring(self):
        self.options['managed_lights'][0].update(lighting_type='SMART_RELAY_NORMAL_LIGHT', lights=[], relay_outputs=['switch.main'])
        with self.assertRaises(ValueError):
            propose(self.options,'room','',self.row['id'],_normalized_zone)
        self.assertEqual(self.options['managed_lights'][1]['lighting_type'],'auto')

    def test_hardware_rejected(self):
        self.row['settings']['sources'] = []
        with self.assertRaises(ValueError):
            validate_library([self.row],self.options['lighting_schemes'],_normalized_zone)

    async def test_confirmation(self):
        hass, connection = FakeHA(), Mock()
        hass.entry.data = self.data
        hass.config_entries.async_reload = AsyncMock(return_value=True)
        msg = dict(id=1,entry_id='demo',name='Preset',preset_id='',light_key='room',
                   revision=_revision(self.data['managed_lights'],[],self.data['lighting_schemes']))
        await ws_light_preset(hass,connection,msg)
        connection.send_error.assert_not_called()
        token = connection.send_result.call_args.args[1]['review']
        await ws_light_preset(hass,connection,dict(msg,review='expired'))
        connection.send_error.assert_called_once()
        hass.config_entries.async_reload.assert_not_called()
        connection.reset_mock()
        await ws_light_preset(hass,connection,dict(msg,review=token))
        connection.send_error.assert_not_called()
        self.assertEqual(hass.entry.options['light_presets'][0]['name'],'Preset')

    async def test_room_defaults_save_and_conflict(self):
        from unittest.mock import patch
        from lightlayer_runtime_test.panel_api import ws_room_defaults, ar
        from lightlayer_runtime_test.light_presets import validate_rooms
        hass, connection = FakeHA(), Mock()
        hass.entry.data = self.options
        hass.config_entries.async_reload = AsyncMock(return_value=True)
        settings = dict(preset_id=self.row['id'], scheme_id='home', motion={'motion_timeout':0})
        msg = dict(id=1,entry_id='demo',area_id='kitchen',previous=[],settings=settings)
        with patch.object(ar, 'async_get', return_value=Mock()):
            await ws_room_defaults(hass,connection,msg)
            connection.send_error.assert_not_called()
            self.assertEqual(hass.entry.options['room_defaults'],[dict(settings,area_id='kitchen')])
            self.assertNotIn('managed_lights',hass.entry.options)
            await ws_room_defaults(hass,connection,msg)
            connection.send_error.assert_called_once()
            hass.config_entries.async_reload.assert_awaited_once()
        row = dict(settings,area_id='kitchen')
        for rows in ([row,row],[dict(row,scheme_id='removed')],[dict(row,preset_id='gone')],
                     [dict(row,motion={'motion_entity':'binary_sensor.pir'})],
                     [dict(row,motion={'motion_timeout':False})]):
            with self.assertRaises(ValueError):
                validate_rooms(rows,self.options['lighting_schemes'],[self.row])

    def test_direct_creation_does_not_require_a_light(self):
        from lightlayer_runtime_test.light_presets import edit_preset
        patch = dict(name='Quiet',scheme_id='',motion={},settings={'fade_in':4})
        result, changes = edit_preset({},'',patch,_normalized_zone)
        self.assertEqual(changes,[])
        self.assertEqual(result['managed_lights'],[])
        self.assertEqual(result['light_presets'][0]['settings']['fade_in'],4)
        for settings in ({'lights':['light.other']},{'schedule_sensor':'sensor.new'},
                         {'lux_control':{'sensor':'sensor.new'}},{'fade_in':-1}):
            with self.assertRaises(ValueError):
                edit_preset({},'',dict(patch,settings=settings),_normalized_zone)

    async def test_direct_preview_and_confirmation(self):
        from lightlayer_runtime_test.controller_backup import revision
        hass, connection = FakeHA(), Mock()
        self.options['managed_lights'][2]['fade_in']=7
        hass.entry.data=self.options
        hass.config_entries.async_reload=AsyncMock(return_value=True)
        edit=dict(name='Soft',scheme_id='home',motion={},settings={'fade_in':4})
        msg=dict(id=1,entry_id='demo',name='Soft',light_key='',preset_id=self.row['id'],edit=edit,
                 preset_revision=revision(self.options['light_presets']),
                 revision=_revision(self.options['managed_lights'],[],self.options['lighting_schemes']))
        await ws_light_preset(hass,connection,msg)
        connection.send_error.assert_not_called()
        result=connection.send_result.call_args.args[1]
        self.assertEqual([x['details'][0]['after'] for x in result['changes']],[4,4,7])
        self.assertTrue(result['changes'][2]['details'][0]['override'])
        self.assertFalse(hass.entry.options)
        for stale in (dict(msg,review=result['review'],edit=dict(edit,name='Other')),
                      dict(msg,preset_revision='outdated')):
            await ws_light_preset(hass,connection,stale)
        self.assertEqual(connection.send_error.call_count,2)
        hass.config_entries.async_reload.assert_not_called()
        await ws_light_preset(hass,connection,dict(msg,review=result['review']))
        self.assertEqual([z['fade_in'] for z in hass.entry.options['managed_lights']],[4,4,7])
        self.assertEqual(hass.entry.options['light_presets'][0]['name'],'Soft')
