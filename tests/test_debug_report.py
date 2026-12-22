import asyncio
import json
import types
import unittest
from unittest.mock import Mock
from test_runtime import FakeHA, SmartZone, DEFAULTS, DOMAIN, ActivityJournal, JOURNALS, double_rule
from lightlayer_runtime_test.const import VERSION
from lightlayer_runtime_test.panel_api import ws_debug_report

class DebugReportTests(unittest.IsolatedAsyncioTestCase):
    async def test_report_contains_exact_rules_and_pending_timer(self):
        h=FakeHA();source={'kind':'entity','entity_id':'binary_sensor.wall','token':'do-not-export'}
        signature='entity|||binary_sensor.wall|'
        rule={'id':'double','name':'Bedtime','enabled':True,'trigger':{'type':'input','source':signature,'gesture':'double_auto'},'when':{'light_state':'on','period':'any','home_mode':'any','cooldown':0},'action':{'type':'delayed_off','duration_seconds':60}}
        config={**DEFAULTS,'key':'room','name':'Room','sources':[source],'lights':['light.room'],'rules':[rule]}
        h.entry.options={'managed_lights':[config],'password':'not-in-report'}
        h.states['binary_sensor.wall']=types.SimpleNamespace(state='on',attributes={'token':'private'})
        h.states['light.room']=types.SimpleNamespace(state='on',attributes={'brightness':128,'secret':'private'})
        h.states['sensor.unrelated']=types.SimpleNamespace(state='private-state',attributes={})
        z=SmartZone(h,'demo',config);z._desired_on=True
        a=ActivityJournal(h,'demo');h.data[DOMAIN].update({JOURNALS:{'demo':a},'demo':[z]})
        z._receive_source(source,'on');self.addCleanup(z._cancel_pending_presses)
        conn=Mock();await ws_debug_report(h,conn,{'id':1,'entry_id':'demo'})
        report=conn.send_result.call_args.args[1];raw=json.dumps(report,allow_nan=False)
        self.assertEqual(report['integration_version'],VERSION)
        self.assertEqual(report['configuration']['zones'][0]['rules'][0]['trigger']['gesture'],'double_auto')
        self.assertEqual(report['runtime'][0]['gesture']['pending_presses'][0]['source'],signature)
        self.assertEqual(report['runtime'][0]['outputs']['light.room']['attributes']['brightness'],128)
        self.assertEqual(report['runtime'][0]['inputs'][0]['entity_state']['state'],'on')
        self.assertIn('input_callback_received',[e['event'] for e in report['journal']['events']])
        for secret in ('do-not-export','not-in-report','private-state','"private"'): self.assertNotIn(secret,raw)
        h.services.async_call.assert_not_called();self.assertTrue(z._pending_presses)

    async def test_fresh_export_and_timer_callback(self):
        h=FakeHA();source={'kind':'mqtt_device','device_id':'d','subtype':'toggle'}
        config={**DEFAULTS,'key':'room','name':'Room','sources':[source],'rules':[double_rule(source,action='off')],'double_press_window_ms':20,'lights':['light.room']}
        h.entry.options={'managed_lights':[config]};z=SmartZone(h,'demo',config)
        a=ActivityJournal(h,'demo');h.data[DOMAIN].update({JOURNALS:{'demo':a},'demo':[z]})
        z._dispatch_input=Mock();z._receive_source(source,'toggle')
        conn=Mock();await ws_debug_report(h,conn,{'id':1,'entry_id':'demo'});old=conn.send_result.call_args.args[1]
        await asyncio.sleep(.05);await ws_debug_report(h,conn,{'id':2,'entry_id':'demo'});new=conn.send_result.call_args.args[1]
        self.assertEqual(new['runtime'][0]['gesture']['pending_presses'],[])
        self.assertIn('gesture_timer_callback',[e['event'] for e in new['journal']['events']])
        self.assertGreater(new['journal']['count'],old['journal']['count']);z._dispatch_input.assert_called_once()

    async def test_unloaded_and_invalid_entry(self):
        h=FakeHA();conn=Mock();await ws_debug_report(h,conn,{'id':1,'entry_id':'demo'})
        report=conn.send_result.call_args.args[1];self.assertFalse(report['journal']['available']);self.assertEqual(report['runtime'],[])
        h.config_entries.async_get_entry=lambda _:None
        await ws_debug_report(h,conn,{'id':2,'entry_id':'bad'});conn.send_error.assert_called_once_with(2,'invalid_entry','Integration entry not found')
