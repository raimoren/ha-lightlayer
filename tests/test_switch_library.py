"""Model fingerprint matching, persistent observations and minimized exports."""
import asyncio
import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_runtime import FakeHA, Store
from lightlayer_runtime_test import panel_api
from lightlayer_runtime_test.calibration import double_test_report, input_calibration
from lightlayer_runtime_test.discovery import source_identity
from lightlayer_runtime_test.switch_library import (
    device_fingerprint, find_profile, observed_modes, switch_library, STORAGE_KEY, MAX_RECENT_TESTS,
)


def product(firmware='1.0'):
    return SimpleNamespace(manufacturer='SONOFF', model='ZBMINIR2', sw_version=firmware,
                           hw_version='A', model_id='MINIR2', name_by_user='secret bedroom',
                           serial_number='secret serial', identifiers={('mqtt', 'secret id')})


def fingerprint(firmware='1.0', platform='mqtt'):
    return device_fingerprint(product(firmware), [SimpleNamespace(platform=platform)])


def samples():
    source = {'kind': 'z2m_action', 'topic': 'zigbee2mqtt/secret room', 'subtype': 'single_l1'}
    state = {'kind': 'entity', 'entity_id': 'binary_sensor.secret_switch'}
    return [{'at': at, 'input': item, 'action': action, 'source': source_identity(item)} for at, item, action in
            [(0, source, 'single_l1'), (.18, source, 'single_l1'),
             (.25, {**source, 'subtype':'double_secret_room'}, 'double_secret_room'),
             (1, state, 'on'), (1.1, state, 'off')]]


class LibraryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        Store.data.pop(STORAGE_KEY, None)
        self.addCleanup(Store.data.pop, STORAGE_KEY, None)

    async def test_persistence_matching_and_privacy(self):
        h = FakeHA()
        db = switch_library(h)
        rows = samples()
        report = double_test_report(rows)
        modes = observed_modes({'select.secret_room_operation_mode':'decoupled',
                                'select.secret_room_switch_type':'secret custom'})
        await db.record(fingerprint(), report, len(rows), True, input_calibration(rows), modes)
        await db.record(fingerprint(), double_test_report([]), 0, False, [])
        # New instance mimics a restart.
        snapshot = await switch_library(FakeHA()).snapshot()
        profile = find_profile(snapshot['profiles'], fingerprint())
        self.assertEqual(profile['test_count'], 2)
        self.assertEqual(profile['native_observed_tests'], 1)
        self.assertEqual(profile['software_candidate_tests'], 1)
        self.assertEqual(profile['no_event_tests'], 1)
        self.assertIsNone(find_profile(snapshot['profiles'], fingerprint('2.0')))
        self.assertIsNone(find_profile(snapshot['profiles'], fingerprint(platform='zha')))
        self.assertEqual(profile['recent_tests'][0]['observed_modes'], {'operation_mode':['decoupled']})
        self.assertIn('double', json.dumps(profile))
        self.assertIn('single_l1', json.dumps(profile))
        for secret in ('secret', 'zigbee2mqtt/', 'binary_sensor.', 'source_identity', 'timestamp'):
            self.assertNotIn(secret, json.dumps(snapshot))
        self.assertTrue(any(r['press_edge']=='both' and not r['edge_configured']
                            for r in profile['recent_tests'][0]['observations']))

    async def test_concurrent_updates_and_bounded_history(self):
        db = switch_library(FakeHA())
        report = double_test_report([])
        await asyncio.gather(*(db.record(fingerprint(), report, 0, True, []) for _ in range(20)))
        p = (await db.snapshot())['profiles'][0]
        self.assertEqual(p['test_count'], 20)
        self.assertEqual(len(p['recent_tests']), MAX_RECENT_TESTS)
        self.assertIsNone(await db.record(None, report, 0, True, []))
        self.assertEqual(len((await db.snapshot())['profiles']), 1)

    async def test_save_failure_does_not_create_success(self):
        db = switch_library(FakeHA())
        with patch.object(db.store, 'async_save', new=AsyncMock(side_effect=OSError('disk unavailable'))):
            with self.assertLogs('lightlayer_runtime_test.switch_library', level='WARNING'):
                self.assertIsNone(await db.record(fingerprint(), double_test_report([]), 0, True, []))
        self.assertEqual((await db.snapshot())['profiles'], [])

    async def test_completed_and_cancelled_learning_and_debug_export(self):
        h = FakeHA(); c = Mock(user=SimpleNamespace(id='tester'))
        source = {'kind':'mqtt_device','device_id':'private-device','subtype':'toggle'}
        callbacks = []
        async def attach(_hass, _config, callback, _info):
            callbacks.append(callback)
            return Mock()
        info = {'model':'ZBMINIR2','fingerprint':fingerprint(),'sources':[source],'channel_count':1}
        with patch.object(panel_api, '_device_info', new=AsyncMock(return_value=info)), patch.object(
                panel_api.mqtt_device_trigger, 'async_attach_trigger', new=attach):
            for test_only in (False, True):
                await panel_api.ws_learn_start(h,c,{'id':1,'device_id':'private-device','test_only':test_only})
                with patch.object(panel_api.time, 'monotonic', side_effect=[0,.18]):
                    callbacks[-1]({}); callbacks[-1]({})
                await panel_api.ws_learn_finish(h,c,{'id':2,'assigned':[]})
                self.assertEqual(c.send_result.call_args.args[1]['switch_profile']['test_count'], 1+test_only)
            await panel_api.ws_learn_start(h,c,{'id':3,'device_id':'private-device','test_only':True})
            panel_api.ws_learn_cancel(h,c,{'id':4})
            await panel_api.ws_device_info(h,c,{'id':5,'device_id':'private-device'})
            self.assertEqual(c.send_result.call_args.args[1]['switch_profile']['test_count'],2)
        await panel_api.ws_switch_library(h,c,{'id':6})
        export=c.send_result.call_args.args[1]
        await panel_api.ws_debug_report(h,c,{'id':7,'entry_id':'demo'})
        self.assertEqual(c.send_result.call_args.args[1]['switch_library'],export)
        self.assertNotIn('private-device',json.dumps(export))
        h.services.async_call.assert_not_called()
        self.assertEqual(h.entry.options,{})
