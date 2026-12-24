"""Playback aggregation and safe handoff using the real zone action path."""
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from test_runtime import DEFAULTS, FakeHA, SmartZone
from lightlayer_runtime_test.media import MediaSession
from lightlayer_runtime_test.shared_model import normalize_shared_rules


def player(name, state, source='TV'):
    return SimpleNamespace(entity_id='media_player.'+name, state=state, attributes={'source':source})


class PlaybackTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.h = FakeHA()
        self.players = [player('a','off')]
        self.h.states.async_all = lambda domain: self.players
        self.z = SmartZone(self.h,'demo',{**DEFAULTS,'lights':['light.a'],'key':'z','name':'Test'})
        self.z.async_write_ha_state = Mock()
        self.z._is_added = True
        self.z._apply_outputs = AsyncMock()
        self.z._desired_on = False
        self.raw = dict(id='cinema', name='Cinema', targets=['z'],
                        trigger=dict(type='media',restore=True,media_source='TV'),
                        action=dict(type='on',brightness_pct=15))
        self.cancel = Mock()
        self.rules = self.normalize([self.raw])
        self.session = MediaSession(self.z, self.rules, self.later)

    def normalize(self, rules):
        return normalize_shared_rules(rules, [{'key':'z'}])

    def later(self, delay, fn):
        self.assertEqual(delay, 1)
        return self.cancel

    async def change(self, *players, settle=True):
        self.players = players
        self.session.change(SimpleNamespace(data={'entity_id':'media_player.a'}))
        if settle and self.session.cancel:
            self.session.apply(None)
            if self.z._active_task:
                await self.z._active_task

    async def test_source_and_restore(self):
        await self.change(player('a','playing','DVD'))
        self.assertFalse(self.z._desired_on)
        await self.change(player('a','playing'))
        self.assertEqual(self.z._brightness_pct,15)
        await self.change(player('a','unavailable'))
        self.assertTrue(self.z._desired_on)
        await self.change(player('a','playing'))
        self.assertEqual(self.z._generation,1)
        await self.change(player('a','playing','DVD'))
        self.assertFalse(self.z._desired_on)

    async def test_multi_player_and_pause_debounce(self):
        await self.change(player('a','playing'))
        await self.change(player('a','paused'),settle=False)
        await self.change(player('a','playing'))
        self.cancel.assert_called_once()
        await self.change(player('a','off'),player('b','playing'))
        self.assertEqual(self.z._generation,1)
        await self.change(player('b','idle'))
        self.assertFalse(self.z._desired_on)

    async def test_hold_and_loss_of_ownership(self):
        self.z._manual_until = time.monotonic()+60
        await self.change(player('a','playing'))
        self.assertFalse(self.z._desired_on)
        self.z._manual_until = 0
        await self.change(player('a','idle'))
        await self.change(player('a','playing'))
        self.z._set_desired(True,brightness_pct=80,reason='motion')
        await self.z._active_task
        await self.change(player('a','off'))
        self.assertEqual(self.z._brightness_pct,80)
        self.assertTrue(self.z._desired_on)

    async def test_explicit_pause_and_off(self):
        for state in ('paused','off'):
            self.session.rules.extend(self.normalize([{**self.raw,'id':state,
                'trigger':dict(type='media',playback=state,entity_id='media_player.a'),
                'action':dict(type='on',brightness_pct=70)}]))
        self.session = MediaSession(self.z,self.rules,self.later)
        await self.change(player('a','playing'))
        await self.change(player('a','paused'))
        self.assertEqual(self.z._brightness_pct,70)
        await self.change(player('a','off'))
        self.assertTrue(self.z._desired_on)
        self.assertIsNone(self.session.owner)

    async def test_intervening_command_and_missing_source_at_shutdown(self):
        await self.change(player('a','playing'),settle=False)
        self.z._generation += 1
        self.session.apply(None)
        self.assertFalse(self.z._desired_on)
        await self.change(player('a','idle'))
        await self.change(player('a','playing'))
        await self.change(player('a','off',None))
        self.assertEqual(self.session.current, ('off',))
        self.assertFalse(self.z._desired_on)

    def test_bad_filter(self):
        for patch in [{'entity_id':'switch.x'},{'debounce':-1},{'restore':'false'},{'playback':'unknown'}]:
            with self.assertRaises(ValueError):
                self.normalize([{**self.raw,'trigger':{**self.raw['trigger'],**patch}}])
