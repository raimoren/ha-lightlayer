"""Local security-boundary regressions; real HA permission tests are outstanding."""
import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

from test_runtime import FakeHA, SmartZone, DEFAULTS, DOMAIN, ActivityJournal, JOURNALS
from test_lighting_schemes import zone
from lightlayer_runtime_test.panel_api import _normalized_zone, ws_activity
from lightlayer_runtime_test.entity_manager import _read, _write, discover_yaml_paths, scan_yaml, audit_yaml
from lightlayer_runtime_test.z2m_input import action_from_message, topic_from_bridge_message, _MAX_ACTION_PAYLOAD, _MAX_BRIDGE_PAYLOAD


class SecurityTests(unittest.IsolatedAsyncioTestCase):
    def test_sensitive_paths_and_main_configuration_are_not_editable(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in ('secrets.yaml','SECRETS.yml','credentials.yaml','.storage/private.yaml','ssl/private.yaml','private/info.yaml','custom_components/demo.yaml'):
                file=root/name;file.parent.mkdir(exist_ok=True,parents=True);file.write_text('entity_id: light.old\n')
                with self.assertRaises(ValueError,msg=name):_read(root,name)
                with self.assertRaises(ValueError,msg=name):_write(root,name,'entity_id: light.old\n','entity_id: light.new\n')
            config=root/'configuration.yaml';config.write_text('automation: !include secrets.yaml\nscript: !include_dir_merge_named private\nscene: !include configuration.yaml\n')
            paths,warnings=discover_yaml_paths(root,['secrets.yaml','configuration.yaml'])
            self.assertNotIn('secrets.yaml',paths);self.assertNotIn('configuration.yaml',paths)
            self.assertTrue(warnings)
            files,manual=scan_yaml(root,'light.old','light.new',None,'New',{'secrets.yaml','configuration.yaml'})
            self.assertFalse(files)
            refs,_=audit_yaml(root,{'secrets.yaml':'automation','private/info.yaml':'script'})
            self.assertEqual(refs,[])
            with self.assertRaisesRegex(ValueError,'read-only'):_write(root,'configuration.yaml',config.read_text(),'x')

    def test_link_and_size_guards(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);file=root/'normal.yaml';file.write_text('entity_id: light.old\n')
            (root/'linked.yaml').symlink_to(file)
            with self.assertRaises(ValueError):_read(root,'linked.yaml')
            os.link(file,root/'hardlinked.yaml')
            with self.assertRaisesRegex(ValueError,'linked'):_read(root,'hardlinked.yaml')
            (root/'hardlinked.yaml').unlink()
            self.assertIn('light.old',_read(root,'normal.yaml'))
            with patch('lightlayer_runtime_test.entity_manager.MAX_FILE',4):
                with self.assertRaisesRegex(ValueError,'size'):_read(root,'normal.yaml')
            with self.assertRaises(ValueError):_read(root,'../normal.yaml')
            with self.assertRaises(ValueError):_read(root,str(file))

    def test_mqtt_payload_limits_and_deep_json(self):
        for raw in (' '*(_MAX_ACTION_PAYLOAD+1),'['*2000+']'*2000,b'\xff',None,{'action':'toggle'}):
            self.assertIsNone(action_from_message(NS(payload=raw,retain=False)))
        self.assertIsNone(action_from_message(NS(payload='{"action":"toggle"}',retain=True)))
        self.assertEqual(action_from_message(NS(payload=b'{"action":"toggle"}',retain=False)),'toggle')
        self.assertIsNone(topic_from_bridge_message(' '*(_MAX_BRIDGE_PAYLOAD+1),'0x1234567890123456'))
        self.assertIsNone(topic_from_bridge_message('['*2000+']'*2000,'0x1234567890123456'))
        for friendly in ('test/set','bridge/devices','x'*257,'bad/#'):
            self.assertIsNone(topic_from_bridge_message(json.dumps([{'ieee_address':'0x1234567890123456','friendly_name':friendly}]),'0x1234567890123456'))

    def test_typed_input_validation_and_extra_fields(self):
        for source in ({'kind':'entity','entity_id':'binary_sensor.*'},
                       {'kind':'mqtt_device','device_id':'x|y','subtype':'toggle'},
                       {'kind':'mqtt_device','device_id':'a','subtype':'x'*129},
                       {'kind':'event','entity_id':'event.a','event_type':{'raw':'bad'}}):
            with self.assertRaises(ValueError):_normalized_zone(zone(sources=[source]),'room')
        with self.assertRaises(ValueError):_normalized_zone(zone(lights=['light.bad<id>']),'room')
        v=_normalized_zone(zone(sources=[{'kind':'entity','entity_id':'binary_sensor.wall','press_edge':'on','token':'secret'}],per_light={'light.room':{'fade_in':2,'password':'secret'}}),'room')
        self.assertEqual(v['sources'],[{'kind':'entity','entity_id':'binary_sensor.wall','press_edge':'on'}])
        self.assertEqual(v['per_light'],{'light.room':{'fade_in':2}})

    async def test_public_state_excludes_private_error_details(self):
        h=FakeHA();s={**DEFAULTS,'name':'Room','key':'room','lights':['light.room']};z=SmartZone(h,'demo',s)
        h.entry.data={'managed_lights':[s]};a=ActivityJournal(h,'demo');h.data[DOMAIN].update({JOURNALS:{'demo':a},'demo':[z]})
        z._error='PRIVATE_TOKEN_error';z._record('input_processing_failed',error='PRIVATE_TOKEN_error',traceback='PRIVATE_TOKEN_trace',source='PRIVATE_TOKEN_source')
        z._record('desired_state',reason='physical',value='on')
        z._verification={'light.room':{'status':'failed','reason':'PRIVATE_TOKEN_verification','attempts':1}}
        z._last_gesture_decisions={'rule':{'method':'software','accepted':True,'source':'PRIVATE_TOKEN_source'}}
        raw=json.dumps(z.extra_state_attributes)
        self.assertNotIn('PRIVATE_TOKEN',raw);self.assertIn('physical',raw);self.assertTrue(z.extra_state_attributes['last_error'])
        conn=Mock();await ws_activity(h,conn,{'id':1,'entry_id':'demo'})
        self.assertIn('PRIVATE_TOKEN_trace',json.dumps(conn.send_result.call_args.args[1]));h.services.async_call.assert_not_called()

    def test_journal_is_private_and_atomic(self):
        with patch('lightlayer_runtime_test.runtime.Store') as store:
            ActivityJournal(FakeHA(),'demo')
        self.assertTrue(store.call_args.kwargs['private']);self.assertTrue(store.call_args.kwargs['atomic_writes'])
