"""Automatic Tasmota configuration: prove safe discovery, review and write scope."""
import json
import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

from test_tasmota_wizard import FP, ROWS, console
from lightlayer_runtime_test.tasmota_wizard import parse_console
from lightlayer_runtime_test import tasmota_configure as cfg

MAC='AABBCCDDEEFF'
DISC={'mac':MAC,'t':'private_device','ft':'%prefix%/%topic%/','tp':['cmnd','stat','tele']}
DEVICE=SimpleNamespace(connections={('mac','aa:bb:cc:dd:ee:ff')})
TOPIC='stat/private_device/RESULT'

class ConfigureTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.settings=parse_console(console())
        self.settings.update({f'SwitchMode{i}':0 for i in range(2,9)})

    def test_recommendation_exact_diff_and_no_change(self):
        p=cfg.recommend(self.settings,'momentary','dimmer','inverted')
        self.assertEqual(p['changes'],[
            {'command':'SetOption32','before':40,'after':5},
            {'command':'SwitchMode1','before':2,'after':12}])
        self.assertEqual(cfg.recommend({**self.settings,'SwitchMode1':12,'SetOption32':5},'momentary','dimmer','inverted')['changes'],[])
        p=cfg.recommend(self.settings,'latching','follow','normal')
        self.assertEqual(p['changes'],[{'command':'SwitchMode1','before':2,'after':15}])
        for bad in ({'Rule1':True},{'SwitchTopic':True},{'module_id':1},
                    {'template':{**self.settings['template'],'gpio':[160,161]}},
                    {'SetOption114':None}):
            with self.assertRaises(ValueError):cfg.recommend({**self.settings,**bad},'momentary','dimmer','normal')
        with self.assertRaises(ValueError):cfg.recommend(self.settings,'latching','dimmer','normal')

    def test_route_requires_exact_identity_and_literal_standard_topics(self):
        self.assertEqual(cfg.device_mac(DEVICE),MAC)
        self.assertEqual(cfg.discovery_route(DISC,MAC),'private_device')
        for d in ({**DISC,'mac':'000000000000'},{**DISC,'t':'+'},{**DISC,'ft':'%topic%/%prefix%/'},{**DISC,'tp':['cmd','state','tele']}):
            with self.assertRaises(ValueError):cfg.discovery_route(d,MAC)

    async def test_mqtt_read_then_confirmed_write_and_readback(self):
        # A simulated standard native discovery and device reporting current settings.
        rows=deepcopy(ROWS)+[{f'SwitchMode{i}':0} for i in range(2,9)]
        replies={next(iter(r)):r for r in rows if 'GPIO' not in r or 'NAME' in r}
        replies.update({'Template':next(r for r in rows if 'NAME' in r),
                        'Status5':{'StatusNET':{'Mac':'AA:BB:CC:DD:EE:FF'}},
                        'Status2':rows[0]})
        live_mac=MAC
        listeners={};sent=[]
        async def subscribe(hass,topic,callback):
            listeners[topic]=callback
            if topic.startswith('tasmota/discovery/'):
                callback(SimpleNamespace(topic=topic,payload=json.dumps(DISC),retain=True))
            return lambda:listeners.pop(topic,None)
        async def publish(hass,topic,payload,**kwargs):
            sent.append((topic,payload,kwargs))
            name=topic.rsplit('/',1)[1]
            key='Status'+payload if name=='Status' else name
            if name in ('SwitchMode1','SetOption32') and payload:
                replies[name]={name:int(payload)}
            r=replies[key]
            if key=='Status5':r={'StatusNET':{'Mac':live_mac}}
            rtopic='stat/private_device/'+(key.upper() if name=='Status' else 'RESULT')
            listeners['stat/private_device/+'](SimpleNamespace(topic=rtopic,payload=json.dumps(r),retain=False))
        with patch.object(cfg.mqtt,'async_subscribe',subscribe,create=True),patch.object(cfg.mqtt,'async_publish',publish,create=True):
            async with cfg.TasmotaConnection(object(),DEVICE) as conn:
                settings=await conn.read()
                self.assertEqual(settings,self.settings)
                self.assertFalse(any(value and not topic.endswith('/Status') for topic,value,_ in sent))
                changes=cfg.recommend(settings,'momentary','dimmer','inverted')['changes']
                for change in changes:await conn.write(change)
                self.assertEqual((await conn.read())['SwitchMode1'],12)
            self.assertFalse(listeners)
            writes=[(t.rsplit('/',1)[-1],v) for t,v,_ in sent if v and not t.endswith('/Status')]
            self.assertEqual(writes,[('SetOption32','5'),('SwitchMode1','12')])
            self.assertTrue(all(k['retain'] is False for _,_,k in sent))
            live_mac='000000000000'
            async with cfg.TasmotaConnection(object(),DEVICE) as conn:
                with self.assertRaises(ValueError):await conn.read()

    def test_review_bound_to_owner_device_and_expiry_and_single_use(self):
        from test_runtime import FakeHA
        h=FakeHA();choices={'switch_type':'momentary','behavior':'dimmer','polarity':'inverted'}
        review=cfg.create_review(h,'admin','dev',self.settings,TOPIC,choices)
        token=review['token']
        for owner,device,confirmed in [('other','dev',True),('admin','other',True),('admin','dev',False)]:
            with self.assertRaises(ValueError):cfg.take_review(h,owner,device,token,confirmed)
        self.assertEqual(cfg.take_review(h,'admin','dev',token,True)['settings'],self.settings)
        with self.assertRaises(ValueError):cfg.take_review(h,'admin','dev',token,True)
        token=cfg.create_review(h,'admin','dev',self.settings,TOPIC,choices)['token']
        cfg.state(h)['reviews'][token]['expires']=0
        with self.assertRaises(ValueError):cfg.take_review(h,'admin','dev',token,True)

    async def test_api_does_not_apply_changed_or_unconfirmed_review(self):
        from test_runtime import FakeHA
        from lightlayer_runtime_test import panel_api as api
        from unittest.mock import AsyncMock, Mock
        h=FakeHA();connection=Mock();connection.user.id='admin'
        info={'fingerprint':FP,'sources':[],'tasmota_inputs':[]}
        client=AsyncMock();client.result_topic=TOPIC;client.__aenter__.return_value=client
        client.read.return_value=deepcopy(self.settings)
        choices={'switch_type':'momentary','behavior':'dimmer','polarity':'inverted'}
        with patch.object(api,'_tasmota_live_info',AsyncMock(return_value=(info,DEVICE))),patch.object(cfg,'TasmotaConnection',return_value=client),patch.object(api,'_tasmota_live_report',AsyncMock(return_value={'live':True})):
            await api.ws_tasmota_plan(h,connection,{'id':1,'device_id':'d',**choices})
            plan=connection.send_result.call_args.args[1]['plan']
            client.write.assert_not_awaited()
            await api.ws_tasmota_apply(h,connection,{'id':2,'device_id':'d','token':plan['token'],'confirmed':False})
            client.write.assert_not_awaited()
            client.read.return_value={**self.settings,'SwitchMode1':3}
            await api.ws_tasmota_apply(h,connection,{'id':3,'device_id':'d','token':plan['token'],'confirmed':True})
            client.write.assert_not_awaited()
            self.assertIn('changed after preview',connection.send_error.call_args.args[2])
            client.read.return_value=deepcopy(self.settings)
            await api.ws_tasmota_plan(h,connection,{'id':4,'device_id':'d',**choices})
            plan=connection.send_result.call_args.args[1]['plan']
            client.read.side_effect=[deepcopy(self.settings),{**self.settings,**plan['target']}]
            await api.ws_tasmota_apply(h,connection,{'id':5,'device_id':'d','token':plan['token'],'confirmed':True})
            self.assertEqual([x.args[0] for x in client.write.await_args_list],plan['changes'])
            self.assertEqual(connection.send_result.call_args.args[1]['applied'],['SetOption32','SwitchMode1'])
            self.assertFalse(h.data['lightlayer']['__panel_learning_sessions'])

    async def test_partial_apply_stops_and_releases_isolation(self):
        from test_runtime import FakeHA
        from lightlayer_runtime_test import panel_api as api
        from unittest.mock import AsyncMock, Mock
        h=FakeHA();connection=Mock();connection.user.id='admin'
        info={'fingerprint':FP,'sources':[],'tasmota_inputs':[]}
        client=AsyncMock();client.result_topic=TOPIC;client.__aenter__.return_value=client
        settings={**self.settings,'SetOption114':False}
        client.read.return_value=settings
        client.write.side_effect=TimeoutError()
        plan=cfg.create_review(h,'admin','d',settings,TOPIC,{'switch_type':'momentary','behavior':'dimmer','polarity':'inverted'})
        with patch.object(api,'_tasmota_live_info',AsyncMock(return_value=(info,DEVICE))),patch.object(cfg,'TasmotaConnection',return_value=client):
            await api.ws_tasmota_apply(h,connection,{'id':1,'device_id':'d','token':plan['token'],'confirmed':True})
        self.assertEqual(client.write.await_count,1)
        self.assertEqual(client.write.call_args.args[0]['command'],'SetOption114')
        self.assertEqual(connection.send_error.call_args.args[1],'tasmota_partial_configuration')
        self.assertFalse(h.data['lightlayer']['__panel_learning_sessions'])
        self.assertFalse(cfg.state(h)['busy'])
