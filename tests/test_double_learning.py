"""Read-only double-tap observation tests with isolated transports and inputs."""
import unittest
from unittest.mock import AsyncMock, Mock, patch
from types import SimpleNamespace
from test_runtime import FakeHA, DOMAIN
from lightlayer_runtime_test.calibration import double_test_report
from lightlayer_runtime_test.discovery import source_identity
from lightlayer_runtime_test import panel_api


def mqtt(action, device='dual'):
    return {'kind': 'mqtt_device', 'device_id': device, 'subtype': action}


def event(item, at, action=None):
    return {'input': item, 'source': source_identity(item), 'at': at,
            'action': action if action is not None else item['subtype']}


class DoublePreviewTests(unittest.TestCase):
    def test_complementary_actions_and_native_alias(self):
        rows = [event(mqtt('on_l1'), 0), event(mqtt('off_l1'), 0.18),
                event(mqtt('dbl-l1'), 0.25), event(mqtt('on_l1'), 2)]
        r = double_test_report(rows)['rows'][0]
        self.assertEqual(r['native_actions'], ['dbl-l1'])
        self.assertEqual(r['software_count'], 1)
        self.assertEqual(r['gaps_ms'], [180])

    def test_channel_device_and_transport_never_pair(self):
        rows = [event(mqtt('on_l1'), 0), event(mqtt('off_l2'), 0.1),
                event(mqtt('off_l1', 'other'), 0.2),
                event({'kind': 'z2m_action', 'topic': 'test', 'subtype': 'off_l1'}, 0.25)]
        result = double_test_report(rows)['rows']
        self.assertEqual(len(result), 4)
        self.assertTrue(all(r['software_count'] == 0 for r in result))

    def test_same_event_entity_different_buttons(self):
        a={'kind':'event','entity_id':'event.switch','button':'1','event_type':'single'}
        b={**a,'button':'2'}
        rows=[event(a,0,'single'),event(b,.15,'single'),event({**a,'event_type':'double'},.3,'double')]
        result=double_test_report(rows)['rows']
        self.assertEqual(len(result),2)
        self.assertEqual([r['software_count'] for r in result],[0,0])
        self.assertEqual(result[0]['native_count'],1)

    def test_duplicate_and_expired_window(self):
        s = mqtt('toggle')
        result = double_test_report([event(s, t) for t in (0, .01, .7, 1.0, 3.0)],
                                    window_ms=350, gap_ms=50)['rows'][0]
        self.assertEqual(result['ignored_count'], 1)
        self.assertEqual(result['gaps_ms'], [300])

    def test_unknown_momentary_edge_is_not_guessed(self):
        s={'kind':'entity','entity_id':'binary_sensor.test'}
        samples=[event(s,0,'on'),event(s,.12,'off')]
        result={r['edge']:r for r in double_test_report(samples)['rows']}
        self.assertEqual(result['both']['software_count'], 1)
        self.assertEqual(result['on']['software_count'], 0)
        self.assertEqual(result['off']['software_count'], 0)
        self.assertTrue(all(not r['edge_known'] for r in result.values()))

    def test_configured_edge_and_follow(self):
        s={'kind':'entity','entity_id':'binary_sensor.test'}
        rows=[event(s,0,'on'),event(s,.1,'off'),event(s,.3,'on'),event(s,.4,'off')]
        edges={s['entity_id']:'on'}
        result=double_test_report(rows,press_edges=edges)['rows']
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]['edge'],'on')
        self.assertEqual(result[0]['gaps_ms'],[300])
        self.assertEqual(result[0]['ignored_count'],2)
        follow=double_test_report(rows,press_edges=edges,entity_behavior='follow')['rows'][0]
        self.assertEqual(follow['edge'],'both')
        self.assertEqual(follow['software_count'],2)

    def test_long_cancels_pending_native_is_ignored_for_software(self):
        rows=[event(mqtt('single_l1'),0),event(mqtt('double_l1'),.1),event(mqtt('single_l1'),.2),
              event(mqtt('single_l1'),2),event(mqtt('hold_l1'),2.1),event(mqtt('single_l1'),2.2)]
        r=double_test_report(rows)['rows'][0]
        self.assertEqual(r['software_count'],1)
        self.assertEqual(r['native_count'],1)


class DoubleLearningWebsocketTests(unittest.IsolatedAsyncioTestCase):
    async def test_observation_status_finish_never_learns_or_controls(self):
        h=FakeHA(); c=Mock(user=SimpleNamespace(id='tester'))
        src=mqtt('toggle'); callbacks=[]; unsubscribe=Mock()
        async def attach(_hass, _config, callback, _info):
            callbacks.append(callback)
            return unsubscribe
        info={'model':'Test','sources':[src],'channel_count':1}
        with patch.object(panel_api,'_device_info',new=AsyncMock(return_value=info)), patch.object(panel_api.mqtt_device_trigger,'async_attach_trigger',new=attach):
            await panel_api.ws_learn_start(h,c,{'id':1,'device_id':'dual','test_only':True,'window_ms':650,'gap_ms':50})
        try:
            with patch.object(panel_api.time,'monotonic',side_effect=[0,.18]):
                callbacks[0]({});callbacks[0]({})
            panel_api.ws_learn_status(h,c,{'id':2})
            self.assertEqual(c.send_result.call_args.args[1]['double_test']['rows'][0]['software_count'],1)
            with patch.object(panel_api,'learn_input') as learn:
                await panel_api.ws_learn_finish(h,c,{'id':3,'assigned':[]})
                learn.assert_not_called()
            result=c.send_result.call_args.args[1]
            self.assertEqual(result['result'],'test_only')
            self.assertEqual(result['sources'],[])
            self.assertEqual(result['double_test']['rows'][0]['gaps_ms'],[180])
            unsubscribe.assert_called_once()
            self.assertEqual(h.entry.options,{})
            h.services.async_call.assert_not_called()
            panel_api.ws_learn_status(h,c,{'id':4})
            self.assertFalse(c.send_result.call_args.args[1]['running'])
        finally:
            panel_api._stop_session(h,'tester')

    async def test_invalid_timing_has_no_listeners(self):
        h=FakeHA();c=Mock(user=SimpleNamespace(id='tester'))
        with patch.object(panel_api,'_device_info',new=AsyncMock()) as info:
            await panel_api.ws_learn_start(h,c,{'id':1,'device_id':'dual','test_only':True,'window_ms':10})
            info.assert_not_called()
            c.send_error.assert_called_once()
        self.assertEqual(h.data[DOMAIN],{})
