"""Regression tests for the completed backup and configuration write paths."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
import asyncio
from unittest.mock import AsyncMock, Mock, patch

from test_runtime import FakeHA
from test_lighting_schemes import zone
from lightlayer_runtime_test.panel_api import ws_import_backup, ws_save_shared, _apply_options, _validate_direct_trigger_feedback
from lightlayer_runtime_test.shared_model import merge_imported_rules, normalize_shared_rules
from lightlayer_runtime_test.verification import matches_report


def rule(key='r_one', targets=None, **kw):
    return {'id': key, 'name': key, 'enabled': True, 'targets': targets or ['room'],
            'trigger': {'type': 'time', 'at': '07:00'}, 'when': {},
            'action': {'type': 'on'}, **kw}


class CleanupTests(unittest.IsolatedAsyncioTestCase):
    async def test_complete_backup_restores_all_selected_sections(self):
        h = FakeHA()
        h.entry.data = {'managed_lights': [zone()], 'shared_behaviors': [rule('old')],
                        'visibility_policy': {'default': 'visible', 'overrides': {}}}
        h.config_entries.async_reload = AsyncMock(return_value=True)
        c = Mock()
        backup = {'schema_version': 4, 'managed_lights': [zone()], 'lighting_schemes': [],
                  'shared_behaviors': [rule('new')],
                  'visibility_policy': {'default': 'hide', 'overrides': {'matched': 'visible', 'unrelated': 'hide'}}}
        with patch('lightlayer_runtime_test.panel_api.visibility_inventory', return_value=[{'registry_id': 'matched'}]):
            await ws_import_backup(h, c, {'id': 1, 'entry_id': 'demo', 'backup': backup,
                                          'revision': '', 'import_rules': True, 'import_profiles': True,
                                          'import_visibility': True})
        c.send_error.assert_not_called()
        result = c.send_result.call_args.args[1]
        self.assertEqual(result['updated'], 0)
        self.assertEqual(result['unchanged'], 1)
        self.assertTrue(result['visibility_warnings'])
        self.assertEqual(h.entry.options['shared_behaviors'][0]['id'], 'new')
        self.assertEqual(h.entry.options['lighting_schemes'], [])
        self.assertEqual(h.entry.options['visibility_policy'], {'default': 'hide', 'overrides': {'matched': 'visible'}})
        h.config_entries.async_reload.assert_awaited_once()
        h.services.async_call.assert_not_called()

    async def test_partial_visibility_restore_rejected_without_writes(self):
        h = FakeHA()
        h.entry.data = {'managed_lights': [zone(), zone('outside')]}
        h.config_entries.async_reload = AsyncMock(return_value=True)
        c = Mock()
        await ws_import_backup(h, c, {'id': 1, 'entry_id': 'demo', 'revision': '',
            'backup': {'schema_version': 4, 'managed_lights': [zone()], 'visibility_policy': {'default': 'hide'}},
            'import_visibility': True})
        c.send_error.assert_called_once()
        self.assertEqual(h.entry.options, {})
        h.config_entries.async_reload.assert_not_called()

    def test_partial_rule_restore_preserves_unrelated_targets(self):
        channels = [zone(), zone('outside')]
        existing = [rule('old'), rule('mixed', ['room', 'outside']), rule('external', ['outside'])]
        restored = merge_imported_rules(existing, [rule('mixed'), rule('new')], channels, {'room'})
        self.assertEqual({r['id']: set(r['targets']) for r in restored},
                         {'mixed': {'room', 'outside'}, 'external': {'outside'}, 'new': {'room'}})
        with self.assertRaisesRegex(ValueError, 'outside'):
            merge_imported_rules(existing, [rule('mixed', action={'type': 'off'})], channels, {'room'})

    def test_full_restore_uses_backup_order_and_replaces_removed_inputs(self):
        # The old source may have been removed from the imported light.
        existing = [rule('old', trigger={'type': 'input', 'source': 'no-longer-present'})]
        result = merge_imported_rules(existing, [rule('b'), rule('a')], [zone()], {'room'})
        self.assertEqual([r['id'] for r in result], ['b', 'a'])

    async def test_browser_disconnect_does_not_cancel_committed_reload(self):
        h = FakeHA()
        started, release = asyncio.Event(), asyncio.Event()
        async def reload(_):
            started.set()
            await release.wait()
            return True
        h.config_entries.async_reload = AsyncMock(side_effect=reload)
        requested = {'managed_lights':[zone('new')]}
        task=asyncio.create_task(_apply_options(h,h.entry,requested))
        await started.wait()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        with self.assertRaisesRegex(ValueError,'still reloading'):
            await _apply_options(h,h.entry,{'unrelated':3})
        release.set()
        for _ in range(10):
            await asyncio.sleep(0)
            if not h.data['lightlayer']['pending_options_reloads']:
                break
        self.assertFalse(h.data['lightlayer']['pending_options_reloads'])
        self.assertEqual(h.entry.options,requested)

    def test_direct_generated_state_trigger_rejected_but_if_allowed(self):
        h=FakeHA(); z=zone()
        r=rule(trigger={'type':'entity','entity_id':'light.generated','to':'on'})
        registry=Mock();registry.async_get_entity_id.return_value='light.generated'
        with patch('lightlayer_runtime_test.panel_api.er.async_get',return_value=registry):
            with self.assertRaisesRegex(ValueError,'feedback loop'):
                _validate_direct_trigger_feedback(h,h.entry,[z],[r])
            _validate_direct_trigger_feedback(h,h.entry,[z],[rule(when={'conditions':[{'type':'state','entity_id':'light.generated','compare':'is','state':'on'}]})])

    async def test_failed_reload_restores_previous_options(self):
        h = FakeHA()
        h.entry.options = {'managed_lights': [zone()], 'unrelated': 7}
        previous = deepcopy(h.entry.options)
        h.config_entries.async_reload = AsyncMock(side_effect=[False, True])
        with self.assertRaisesRegex(ValueError, 'previous settings restored'):
            await _apply_options(h, h.entry, {'managed_lights': [zone('new')]})
        self.assertEqual(h.entry.options, previous)
        self.assertEqual(h.config_entries.async_reload.await_count, 2)

    async def test_shared_save_failure_rolls_back(self):
        h = FakeHA()
        h.entry.data = {'managed_lights': [zone()]}
        h.config_entries.async_reload = AsyncMock(side_effect=[RuntimeError('reload failed'), True])
        c = Mock()
        await ws_save_shared(h, c, {'id': 1, 'entry_id': 'demo', 'revision': '',
                                   'rules': [rule()], 'profiles': []})
        self.assertIn('previous settings restored', c.send_error.call_args.args[2])
        self.assertEqual(h.entry.options, {})

    async def test_reload_failure_does_not_overwrite_concurrent_change(self):
        h = FakeHA()
        async def reload(_):
            h.entry.options = {'concurrent': True}
            return False
        h.config_entries.async_reload = AsyncMock(side_effect=reload)
        with self.assertRaisesRegex(ValueError, 'concurrently'):
            await _apply_options(h, h.entry, {'managed_lights': [zone()]})
        self.assertEqual(h.entry.options, {'concurrent': True})

    def test_feedback_and_invalid_enabled_rejected_on_every_shared_path(self):
        for trigger in ({'type': 'entity', 'entity_id': 'light.room', 'to': 'on'},
                        {'type': 'numeric', 'entity_id': 'light.room', 'threshold': 2}):
            with self.assertRaisesRegex(ValueError, 'feedback loop'):
                normalize_shared_rules([rule(trigger=trigger)], [zone()])
        with self.assertRaisesRegex(ValueError, 'enabled'):
            normalize_shared_rules([rule(enabled='false')], [zone()])

    def test_nonfinite_feedback_is_not_confirmation(self):
        for value in (float('nan'), float('inf'), -float('inf')):
            state = SimpleNamespace(state='on', attributes={'brightness': value})
            self.assertFalse(matches_report(state, 'on', {'brightness_pct': 50})[0])


class DynamicScopeTests(unittest.TestCase):
    def test_expands_only_at_runtime_and_survives_reload(self):
        from lightlayer_runtime_test.shared_model import materialize_channels
        import json
        dynamic = {**rule(), 'all_lights': True, 'targets': []}
        explicit = rule('explicit')
        saved = normalize_shared_rules([dynamic, explicit], [zone()])
        self.assertEqual(saved[0]['targets'], [])
        self.assertNotIn('all_lights', saved[1])
        channels = [zone(), zone('new')]
        restored = merge_imported_rules([], json.loads(json.dumps(saved)), channels, {'room', 'new'})
        self.assertEqual(restored, saved)
        result = materialize_channels(channels, restored, [])
        self.assertEqual([[r['id'] for r in z['rules']] for z in result],
                         [['r_one', 'explicit'], ['r_one']])
        self.assertNotIn('all_lights', result[1]['rules'][0])
        self.assertEqual(normalize_shared_rules(saved[:1], []), saved[:1])
        self.assertEqual(normalize_shared_rules(saved[:1], channels[1:]), saved[:1])
        self.assertEqual(merge_imported_rules(saved, [], channels, {'room'}), saved[:1])
        with self.assertRaises(ValueError):
            merge_imported_rules([], saved[:1], channels, {'room'})

    def test_scope_is_explicit_and_never_used_for_scene_or_relay(self):
        for invalid in [rule(all_lights=True), rule(all_lights='true'),
                        *[{**rule(), 'targets': [], 'all_lights': True, 'action': {'type': kind}}
                          for kind in ('scene', 'relay_on', 'relay_off')]]:
            with self.assertRaises(ValueError):
                normalize_shared_rules([invalid], [zone()])
