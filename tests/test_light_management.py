"""Managed light pause is distinct from physical power; bulk config edits are scoped."""
import asyncio
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock
from test_runtime import FakeHA, SmartZone, DEFAULTS, DOMAIN
from lightlayer_runtime_test.panel_api import _normalized_zone, _revision, ws_delete_zone
from lightlayer_runtime_test import panel_api


def settings(key, **extra):
    return {**DEFAULTS, 'key': key, 'name': key, 'lights': [f'light.{key}'],
            'sources': [{'kind':'mqtt_device','device_id':key,'subtype':'toggle'}], **extra}

class LightManagementTests(unittest.IsolatedAsyncioTestCase):
    async def test_saved_pause_blocks_physical_input_and_keeps_manual_control(self):
        h=FakeHA(); z=SmartZone(h,'demo',settings('a',management_enabled=False))
        z._apply_outputs=AsyncMock()
        z._receive_source(z._settings['sources'][0],'toggle')
        await asyncio.sleep(0)
        self.assertFalse(z._desired_on)
        z._apply_outputs.assert_not_called()
        await z.async_turn_on()
        await z._active_task
        self.assertTrue(z._desired_on)
        z._apply_outputs.assert_awaited_once()

    async def test_paused_rule_cannot_issue_direct_scene_action(self):
        h=FakeHA(); z=SmartZone(h,'demo',settings('a',management_enabled=False))
        rule={'id':'scene','name':'Scene','when':{},'action':{'type':'scene','scene_entity':'scene.room'}}
        self.assertFalse(z._fire_rule(rule,reason='time'))
        await asyncio.sleep(0)
        h.services.async_call.assert_not_called()

    def test_backup_validation_preserves_pause_and_defaults_old_lights_to_enabled(self):
        self.assertIs(_normalized_zone(settings('a',management_enabled=False),'a').get('management_enabled'),False)
        self.assertIs(_normalized_zone(settings('a'),'a').get('management_enabled'),True)
        with self.assertRaises(ValueError):
            _normalized_zone(settings('a',management_enabled='false'),'a')

    async def test_bulk_pause_updates_only_selected_zone_without_reload_or_commands(self):
        h=FakeHA(); h.entry.data={'managed_lights':[settings('a'),settings('b')]}
        h.config_entries.async_reload=AsyncMock(return_value=True)
        a,b=[SmartZone(h,'demo',deepcopy(s)) for s in h.entry.data['managed_lights']]
        h.data[DOMAIN]['demo']=[a,b]
        c=Mock(); cmd=getattr(panel_api,'ws_manage_lights',None)
        self.assertIsNotNone(cmd,'Missing bulk management endpoint')
        args={'id':1,'entry_id':'demo','light_keys':['a'],'operation':'disable','revision':_revision(h.entry.data['managed_lights'])}
        await cmd(h,c,args)
        c.send_error.assert_not_called()
        self.assertFalse(h.entry.options['managed_lights'][0]['management_enabled'])
        self.assertEqual(h.entry.options['managed_lights'][1],h.entry.data['managed_lights'][1])
        self.assertFalse(a._settings['management_enabled']); self.assertIsNot(b._settings.get('management_enabled'),False)
        h.config_entries.async_reload.assert_not_called(); h.services.async_call.assert_not_called()
        # Invalid/stale requests never partially apply.
        previous=deepcopy(h.entry.options); c.reset_mock()
        await cmd(h,c,{**args,'operation':'enable','light_keys':['a','missing']})
        c.send_error.assert_called_once(); self.assertEqual(h.entry.options,previous)

    async def test_pause_cancels_pending_press_and_effect_unsubscribe_only_once(self):
        h=FakeHA(); z=SmartZone(h,'demo',settings('a'))
        cancelled=[]
        def unsubscribe():
            if cancelled: raise RuntimeError('already unsubscribed')
            cancelled.append(True)
        z._behaviors.unsubs.append(unsubscribe)
        cancelled_press=Mock()
        z._pending_presses['input']=(cancelled_press,'input','toggle',0)
        z.set_management_enabled(False)
        self.assertEqual(z._pending_presses,{})
        cancelled_press.assert_called_once()
        z._behaviors.close()  # Home Assistant later unloads a paused zone.
        self.assertEqual(cancelled,[True])
        h.services.async_call.assert_not_called()
        z.set_management_enabled(True)
        self.assertTrue(z.management_enabled)

    async def test_bulk_remove_targets_only_selected_with_one_reload(self):
        h=FakeHA(); h.entry.data={'managed_lights':[settings('a'),settings('b'),settings('c')]}
        h.config_entries.async_reload=AsyncMock(return_value=True)
        c=Mock(); cmd=getattr(panel_api,'ws_manage_lights',None)
        self.assertIsNotNone(cmd,'Missing bulk management endpoint')
        await cmd(h,c,{'id':1,'entry_id':'demo','light_keys':['a','c'],'operation':'remove','revision':_revision(h.entry.data['managed_lights'])})
        c.send_error.assert_not_called(); self.assertEqual([z['key'] for z in h.entry.options['managed_lights']],['b'])
        h.config_entries.async_reload.assert_awaited_once(); h.services.async_call.assert_not_called()

    async def test_batch_preview_undo_keeps_newer_settings(self):
        h=FakeHA()
        lights=[settings('a'),settings('b',management_enabled=False),settings('c')]
        h.entry.data={'managed_lights':lights}
        h.data[DOMAIN]['demo']=[SmartZone(h,'demo',deepcopy(z)) for z in lights]
        c=Mock()
        args=dict(id=1,entry_id='demo',light_keys=['a','b','c'],operation='disable',revision=_revision(lights))
        await panel_api.ws_manage_lights(h,c,dict(args,preview=True))
        self.assertEqual([x['status'] for x in c.send_result.call_args.args[1]['rows']],['disable','skip','disable'])
        self.assertFalse(h.entry.options)
        await panel_api.ws_manage_lights(h,c,args)
        result=c.send_result.call_args.args[1]
        self.assertEqual(result['keys'],['a','c'])
        saved=h.entry.options['managed_lights']
        saved[0]['name']='Updated'
        saved[2]['management_enabled']=True
        undo=dict(args,light_keys=result['keys'],token=result['token'],operation='undo',revision=_revision(saved))
        await panel_api.ws_manage_lights(h,c,undo)
        c.send_error.assert_not_called()
        self.assertEqual(c.send_result.call_args.args[1]['changed'],1)
        self.assertEqual(h.entry.options['managed_lights'][0]['name'],'Updated')
        self.assertFalse(h.entry.options['managed_lights'][1]['management_enabled'])
        await panel_api.ws_manage_lights(h,c,dict(undo,revision=_revision(h.entry.options['managed_lights'])))
        c.send_error.assert_called_once()

    async def test_remove_undo_preserves_other_light(self):
        h=FakeHA()
        lights=[settings('a'),settings('b')]
        h.entry.data={'managed_lights':lights}
        h.config_entries.async_reload=AsyncMock(return_value=True)
        args=dict(id=1,entry_id='demo',light_keys=['a'],operation='remove',revision=_revision(lights))
        c=Mock()
        await panel_api.ws_manage_lights(h,c,args)
        saved=h.entry.options['managed_lights']
        saved[0]['name']='Other'
        await panel_api.ws_manage_lights(h,c,dict(args,token=c.send_result.call_args.args[1]['token'],
            operation='undo',revision=_revision(saved)))
        c.send_error.assert_not_called()
        self.assertEqual([z['name'] for z in h.entry.options['managed_lights']],['a','Other'])

    async def test_runtime_failure_rolls_back_batch(self):
        h=FakeHA()
        lights=[settings('a'),settings('b')]
        h.entry.data={'managed_lights':lights}
        a,b=[SmartZone(h,'demo',deepcopy(z)) for z in lights]
        h.data[DOMAIN]['demo']=[a,b]
        b.set_management_enabled=Mock(side_effect=[RuntimeError('failed'),None])
        c=Mock()
        with self.assertLogs(panel_api._LOGGER,level='ERROR'):
            await panel_api.ws_manage_lights(h,c,dict(id=1,entry_id='demo',light_keys=['a','b'],
                operation='disable',revision=_revision(lights)))
        c.send_error.assert_called_once()
        self.assertTrue(a.management_enabled)
        self.assertFalse(h.entry.options)
