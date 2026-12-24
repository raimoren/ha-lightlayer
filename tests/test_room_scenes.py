"""Portable scenes and local gesture dispatch."""
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock, patch
from test_runtime import FakeHA, SmartZone, DEFAULTS, DOMAIN
from lightlayer_runtime_test.room_scenes import edit_scenes, preview, activate
from lightlayer_runtime_test.panel_api import ws_room_scene
from lightlayer_runtime_test.rule_actions import _execute


class Scenes(IsolatedAsyncioTestCase):
    def setUp(self):
        self.h=h=FakeHA()
        self.z=SmartZone(h,'demo',dict(DEFAULTS,key='a',name='Desk',lights=['light.a','light.b'],
            per_light={'light.a':{'role':'desk'}},verify_outputs=False,fade_in=0,fade_out=0,delay_ms=0))
        h.data[DOMAIN]['demo']=[self.z]
        for eid,mode in [('light.a','color_temp'),('light.b','onoff')]:
            h.states[eid]=SimpleNamespace(state='on',attributes={'supported_color_modes':[mode],'min_color_temp_kelvin':2700})
        self.scene=edit_scenes({},'save','',dict(name='Film',brightness=0,kelvin=3000,
            roles={'desk':dict(brightness=25,kelvin=2000),'missing':dict(brightness=45,kelvin=3500)},
            favorites=['area:office']))[0]
        h.entry.options={'room_scenes':[self.scene]}

    async def test_preview_and_gesture(self):
        c=Mock()
        with patch('lightlayer_runtime_test.panel_api._zone_entity_area',return_value='office'):
            await ws_room_scene(self.h,c,dict(id=1,entry_id='demo',operation='preview',scene=self.scene,
                version='',room='area:office'))
        result=c.send_result.call_args.args[1]
        self.assertEqual(result['missing'],['missing'])
        self.assertEqual(result['rows'][0]['kelvin'],2700)
        self.h.services.async_call.assert_not_called()
        await _execute(self.z,{'type':'room_scene','room_scene_id':self.scene['id']},'physical',self.z._generation,True,None)
        calls={c.args[2]['entity_id']:c.args for c in self.h.services.async_call.call_args_list}
        self.assertEqual(calls['light.a'][2]['brightness_pct'],25)
        self.assertEqual(calls['light.b'][1],'turn_off')
        await self.z.async_turn_on()
        await self.z._active_task
        self.assertFalse(self.z._scene_outputs)

    def test_rename_delete_and_capabilities(self):
        data=self.h.entry.options
        sid=self.scene['id']
        renamed=edit_scenes(data,'save',sid,dict(self.scene,name='Cinema',brightness=30))
        self.assertEqual(renamed[0]['id'],sid)
        self.assertIsNone(preview(self.z,renamed[0])[1]['brightness'])
        self.assertFalse(edit_scenes(data,'delete',sid,{}))
        data['managed_lights']=[dict(rules=[dict(action=dict(type='room_scene',room_scene_id=sid))])]
        with self.assertRaises(ValueError):
            edit_scenes(data,'delete',sid,{})
        self.assertTrue(activate(self.z,None,'physical'))
