"""Input timing, gesture priority and the activity trace."""
import asyncio
import unittest
from unittest.mock import Mock, patch

from test_runtime import DEFAULTS, FakeHA, SmartZone
from test_timed_when import rule
from lightlayer_runtime_test.panel_api import _normalized_zone
from lightlayer_runtime_test.discovery import source_identity


class PressFeedback(unittest.IsolatedAsyncioTestCase):
    def make(self, sources, rules):
        z = SmartZone(FakeHA(), 'demo', {**DEFAULTS, 'sources':sources,
            'lights':['light.a'], 'rules':rules, 'debounce_ms':0})
        z._fire_rule = Mock(return_value=True)
        z._set_desired = Mock()
        self.addCleanup(z._cancel_pending_presses)
        return z

    async def test_native_single_only_and_explicit_gestures(self):
        for action in ('multi_press_2','long_press'):
            for role in ('','button_1'):
                s = dict(kind='event',entity_id='event.wall',remote_role=role)
                single = rule(s,'toggle','on')
                z = self.make([s],[single])
                z._receive_source(s, action)
                z._receive_source(s, 'long_release')
                z._fire_rule.assert_called_once_with(single,reason='physical',**({'count':1} if role else {}))
                self.assertTrue(any(x['event']=='single_press_fallback' for x in z._events))
        other = rule(s,'long','off')
        z = self.make([s],[single,other])
        z._receive_source(s,'long_press')
        self.assertEqual(z._fire_rule.call_args.args[0],other)

    async def test_timing_boundary_and_cancellation(self):
        for edge in ('on','off'):
            s = dict(kind='entity',entity_id='binary_sensor.wall',press_edge=edge,long_press_ms=500)
            short, long = rule(s,'toggle','on'),rule(s,'long','off')
            for elapsed, expected in ((.499,short),(.5,long),(.51,long)):
                z = self.make([s],[short,long])
                with patch('lightlayer_runtime_test.light.time') as clock:
                    clock.monotonic.return_value=100
                    z._receive_source(s,edge)
                    clock.monotonic.return_value=100+elapsed
                    z._receive_source(s,'on' if edge=='off' else 'off')
                z._fire_rule.assert_called_once_with(expected,reason='physical')
            z = self.make([s],[short,long])
            z._receive_source(s,edge)
            z._cancel_pending_presses('unload')
            self.assertFalse(z._measuring)
            z._fire_rule.assert_not_called()

    async def test_held_once_and_software_pair(self):
        s=dict(kind='entity',entity_id='binary_sensor.wall',press_edge='on',long_press_ms=100)
        z=self.make([s],[])
        z._receive_source(s,'on')
        await asyncio.sleep(.14)
        z._receive_source(s,'off')
        z._set_desired.assert_called_once()
        self.assertTrue(any(x['event']=='single_press_fallback' and x['offset_ms']>=95 for x in z._events))
        s.pop('long_press_ms')
        z=self.make([s],[])
        z._receive_source(s,'on')
        z._receive_source(s,'off')
        await asyncio.sleep(.08)
        z._receive_source(s,'on')
        z._set_desired.assert_called_once()

    async def test_trace_follows_async_command_and_validates_ms(self):
        s=dict(kind='entity',entity_id='binary_sensor.wall',press_edge='on',long_press_ms=700)
        cfg={**DEFAULTS,'name':'Room','lights':['light.a'],'sources':[s]}
        self.assertEqual(_normalized_zone(cfg,'r')['sources'][0]['long_press_ms'],700)
        for ms in (-1, 25, 5001, True):
            with self.assertRaises(ValueError):
                _normalized_zone(dict(cfg,sources=[dict(s,long_press_ms=ms)]),'r')
        s.pop('long_press_ms')
        z=self.make([s],[])
        sent=[]
        z._set_desired.side_effect=lambda *a,**kw:sent.append(asyncio.create_task(z._service('light.a','turn_on',transition=2)))
        z._receive_source(s,'on')
        await sent[0]
        start=next(e for e in z._events if e['event']=='input_callback_received')
        request=next(e for e in z._events if e['event']=='output_dispatched')
        self.assertEqual(start['press_id'],request['press_id'])
        self.assertEqual(request['transition_ms'],2000)
        self.assertGreaterEqual(request['offset_ms'],0)
        self.assertIsNone(z._press_trace.get())
