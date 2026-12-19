"""A learning probe must capture switch events without operating linked lights."""
import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from test_runtime import FakeHA, SmartZone, DEFAULTS, DOMAIN, double_rule
from lightlayer_runtime_test import panel_api

SRC = {'kind':'entity','entity_id':'binary_sensor.press','press_edge':'on'}
OTHER = {'kind':'entity','entity_id':'binary_sensor.other','press_edge':'on'}
INFO = {'id':'d1','model':'Test','sources':[SRC], 'channel_count':1, 'mqtt_topic':'zigbee2mqtt/test'}


def zone(hass, src, key, *, double=False):
    z = SmartZone(hass, 'demo', {**DEFAULTS,'name':key,'key':key,'lights':['light.'+key],
        'sources':[src], 'rules':[double_rule(src)] if double else [],
        'double_press_window_ms':300,'double_press_debounce_ms':0,'debounce_ms':0})
    z._set_desired = Mock()
    return z


class InputLockTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.h = FakeHA()
        self.c = Mock(user=SimpleNamespace(id='a'))
        self.z = zone(self.h, SRC, 'first', double=True)
        self.z2 = zone(self.h, SRC, 'second')
        self.other = zone(self.h, OTHER, 'other')
        self.h.data[DOMAIN]['demo'] = [self.z,self.z2,self.other]
        self.callbacks = []
        self.unsub = Mock()
        self.capture = lambda hass, entities, cb: (self.callbacks.append(cb),self.unsub)[1]
        self.addCleanup(panel_api._stop_session,self.h,'a')
        self.addCleanup(panel_api._stop_session,self.h,'b')
        for z in (self.z,self.z2,self.other):
            self.addCleanup(z._cancel_pending_presses)

    async def start(self, connection=None, **extra):
        with patch.object(panel_api,'_device_info',new=AsyncMock(return_value=INFO)), \
             patch.object(panel_api,'async_track_state_change_event',new=self.capture), \
             patch.object(panel_api.mqtt,'async_subscribe',new=AsyncMock(return_value=Mock()),create=True):
            await panel_api.ws_learn_start(self.h,connection or self.c,{'id':1,'device_id':'d1',**extra})

    async def test_observe_without_switching_and_restore_on_finish(self):
        self.z._receive_source(SRC,'on')
        self.assertTrue(self.z._pending_presses)
        await self.start(guided=True)
        self.assertFalse(self.z._pending_presses)
        for action in ['on','off','on','off']:
            self.z._receive_source(SRC,action)
            self.z2._receive_source(SRC,action)
            self.callbacks[-1](SimpleNamespace(data={'old_state':SimpleNamespace(state='off' if action=='on' else 'on'),'new_state':SimpleNamespace(state=action)}))
        self.other._receive_source(OTHER,'on')
        self.other._set_desired.assert_called_once()
        panel_api.ws_learn_status(self.h,self.c,{'id':2})
        self.assertEqual(self.c.send_result.call_args.args[1]['count'],4)
        await asyncio.sleep(.31)
        self.z._set_desired.assert_not_called()
        self.z2._set_desired.assert_not_called()
        self.assertTrue(any(e['event']=='input_test_suppressed' for e in self.z._events))
        await panel_api.ws_learn_finish(self.h,self.c,{'id':3})
        self.z2._receive_source(SRC,'on')
        self.z2._set_desired.assert_called_once()

    async def test_scoped_device_transports_and_overlapping_tests(self):
        mqtt={'kind':'mqtt_device','device_id':'d1','subtype':'single_l2'}
        raw={'kind':'z2m_action','topic':'zigbee2mqtt/test','subtype':'toggle'}
        other={'kind':'mqtt_device','device_id':'d2','subtype':'toggle'}
        for i,src in enumerate((mqtt,raw,other)):
            self.h.data[DOMAIN]['demo'].append(zone(self.h,src,'extra'+str(i)))
        a,b,c=self.h.data[DOMAIN]['demo'][-3:]
        await self.start(test_only=True)
        conn_b=Mock(user=SimpleNamespace(id='b'))
        await self.start(conn_b)
        panel_api.ws_learn_cancel(self.h,self.c,{'id':3})
        for z,src in [(a,mqtt),(b,raw),(c,other)]: z._receive_source(src,'toggle')
        a._set_desired.assert_not_called();b._set_desired.assert_not_called();c._set_desired.assert_called_once()
        panel_api.ws_learn_cancel(self.h,conn_b,{'id':4})
        a._receive_source(mqtt,'toggle');b._receive_source(raw,'toggle')
        a._set_desired.assert_called_once();b._set_desired.assert_called_once()

    async def test_timeout_and_failed_setup_release(self):
        timeout=[]
        def later(h,seconds,cb):
            timeout.append(cb);return Mock()
        with patch.object(panel_api,'async_call_later',new=later):
            await self.start(test_only=True)
        self.z2._receive_source(SRC,'on');self.z2._set_desired.assert_not_called()
        timeout[0](None)
        self.z2._receive_source(SRC,'on');self.z2._set_desired.assert_called_once()
        self.z2._set_desired.reset_mock()
        with patch.object(panel_api,'_device_info',new=AsyncMock(return_value={**INFO,'mqtt_topic':None})), \
             patch.object(panel_api,'async_track_state_change_event',side_effect=RuntimeError('subscription failed')):
            await panel_api.ws_learn_start(self.h,self.c,{'id':1,'device_id':'d1'})
        self.c.send_error.assert_called()
        self.z2._receive_source(SRC,'on');self.z2._set_desired.assert_called_once()
