"""Reviewed offline catalog matching, contribution validation, and local separation."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_runtime import FakeHA, Store
from test_switch_library import fingerprint, samples
from lightlayer_runtime_test import panel_api
from lightlayer_runtime_test.calibration import double_test_report, input_calibration
from lightlayer_runtime_test.switch_library import switch_library, STORAGE_KEY, community_catalog
from lightlayer_runtime_test.switch_catalog import (
    CATALOG_PATH, add_reviewed_profile, community_summary, read_catalog, read_json, validate_catalog,
)


class CommunityCatalogTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        Store.data.pop(STORAGE_KEY, None)
        self.addCleanup(Store.data.pop, STORAGE_KEY, None)
        self.hass = FakeHA()
        self.db = switch_library(self.hass)
        rows = samples()
        self.profile = await self.db.record(fingerprint(), double_test_report(rows), len(rows), True,
                                            input_calibration(rows), {'operation_mode': ['decoupled']})
        self.empty = {'schema_version': 1, 'profiles': []}

    async def test_real_export_shape_curates_and_matches_exactly(self):
        catalog = add_reviewed_profile(self.empty, self.profile, 'lab-1')
        result = community_summary(catalog, fingerprint())
        self.assertEqual(result['report_count'], 1)
        self.assertEqual(result['native_observed_reports'], 1)
        self.assertEqual(result['software_candidate_reports'], 1)
        self.assertEqual(result['timing_settings'], [{'window_ms':650,'gap_ms':50}])
        self.assertIn('single_l1', result['standard_action_patterns'])
        self.assertIn('lab-1', result['source_ids'])
        self.assertIsNone(community_summary(catalog, fingerprint('2.0')))
        self.assertIsNone(community_summary(catalog, fingerprint(platform='zha')))
        self.assertNotIn('secret', json.dumps(catalog))
        self.assertEqual(self.empty['profiles'], [])

    async def test_repeat_snapshot_replace_not_inflate(self):
        catalog = add_reviewed_profile(self.empty, self.profile, 'issue-2')
        with self.assertRaises(ValueError):
            add_reviewed_profile(catalog, self.profile, 'issue-2')
        p = deepcopy(self.profile)
        p['test_count'] += 1
        updated = add_reviewed_profile(catalog, p, 'issue-2', replace=True)
        self.assertEqual(len(updated['profiles'][0]['reports']), 1)
        self.assertEqual(updated['profiles'][0]['reports'][0]['test_count'], 2)
        second = add_reviewed_profile(updated, self.profile, 'lab-3')
        summary = community_summary(second, fingerprint())
        self.assertEqual(summary['report_count'], 2)
        self.assertEqual(summary['native_observed_reports'], 2)
        self.assertNotIn('test_count', summary)

    async def test_reject_private_unknown_fields_and_impossible_counters(self):
        for mutate in (
            lambda p: p['device'].update({'entity_id':'binary_sensor.private'}),
            lambda p: p['recent_tests'][0]['observations'][0].update({'topic':'private'}),
            lambda p: p['recent_tests'][0]['observations'][0]['standard_action_patterns'].append('double_private'),
            lambda p: p.update({'test_count':True}),
            lambda p: p.update({'native_observed_tests':2}),
            lambda p: p['recent_tests'][0].update({'window_ms':999999}),
        ):
            p = deepcopy(self.profile); mutate(p)
            with self.assertRaises(ValueError):
                add_reviewed_profile(self.empty, p, 'review-1')
        with self.assertRaises(ValueError):
            add_reviewed_profile(self.empty, self.profile, 'private-name')
        bundled = add_reviewed_profile(self.empty, self.profile, 'lab-1')
        bundled['profiles'].append(deepcopy(bundled['profiles'][0]))
        with self.assertRaises(ValueError):
            validate_catalog(bundled)

    async def test_file_reader_and_bundled_schema(self):
        self.assertEqual(read_catalog(CATALOG_PATH)['schema_version'], 1)
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)/'catalog.json'
            p.write_text('{"schema_version":1,"schema_version":1,"profiles":[]}')
            with self.assertRaises(ValueError):
                read_json(p)
            p.write_text(json.dumps(add_reviewed_profile(self.empty, self.profile, 'review-1')))
            self.assertEqual(len(read_catalog(p)['profiles']), 1)
            with self.assertRaises(ValueError):
                read_json(p, max_bytes=10)

    async def test_curator_command_requires_review_and_preserves_catalog_on_error(self):
        tool = Path(__file__).resolve().parents[1] / 'tools' / 'switch_catalog.py'
        with tempfile.TemporaryDirectory() as folder:
            export = Path(folder)/'export.json'
            export.write_text(json.dumps(await self.db.snapshot()))
            catalog = Path(folder)/'catalog.json'
            catalog.write_text(json.dumps(self.empty))
            cmd = [sys.executable, str(tool), '--catalog', str(catalog)]
            def run(*args):
                return subprocess.run([*cmd, *args], capture_output=True, text=True)
            self.assertIn('"profile": 0', run('inspect',str(export)).stdout)
            args = ('add',str(export),'--profile','0','--source','lab-5')
            self.assertNotEqual(run(*args).returncode,0)
            self.assertEqual(read_catalog(catalog), self.empty)
            self.assertEqual(run(*args,'--reviewed').returncode,0)
            after = catalog.read_bytes()
            self.assertNotEqual(run(*args,'--reviewed').returncode,0)
            self.assertEqual(catalog.read_bytes(),after)
            self.assertEqual(run(*args,'--reviewed','--replace').returncode,0)
            self.assertEqual(run('validate').returncode,0)
            self.assertEqual(len(read_catalog(catalog)['profiles'][0]['reports']),1)

    async def test_missing_catalog_fails_closed_local_learning_works(self):
        with patch.object(self.hass, 'async_add_executor_job', new=AsyncMock(side_effect=ValueError('bad catalog'))):
            with self.assertLogs('lightlayer_runtime_test.switch_library', level='WARNING'):
                catalog = await community_catalog(self.hass)
        self.assertFalse(catalog['available'])
        self.assertEqual(catalog['profiles'], [])
        self.assertEqual((await self.db.snapshot())['profiles'][0]['test_count'], 1)

    async def test_device_info_and_debug_keep_community_separate(self):
        catalog = {**add_reviewed_profile(self.empty, self.profile, 'lab-2'), 'available': True}
        info = {'model':'ZBMINIR2','fingerprint':fingerprint(),'sources':[],'channel_count':1}
        conn = Mock()
        with patch.object(panel_api, 'community_catalog', new=AsyncMock(return_value=catalog)), patch.object(
                panel_api, '_device_info', new=AsyncMock(return_value=info)):
            await panel_api.ws_device_info(self.hass, conn, {'id':1,'device_id':'private'})
            detail = conn.send_result.call_args.args[1]
            self.assertEqual(detail['switch_profile']['test_count'], 1)
            self.assertEqual(detail['community_switch_profile']['report_count'], 1)
            await panel_api.ws_debug_report(self.hass, conn, {'id':2,'entry_id':'demo'})
            debug = conn.send_result.call_args.args[1]
            self.assertEqual(debug['community_switch_catalog']['profile_count'], 1)
            self.assertEqual(debug['switch_library']['profiles'][0]['test_count'], 1)
            await panel_api.ws_switch_library(self.hass,conn,{'id':3})
            self.assertNotIn('community_switch_catalog',conn.send_result.call_args.args[1])
        self.hass.services.async_call.assert_not_called()
        self.assertEqual(self.hass.entry.options, {})
