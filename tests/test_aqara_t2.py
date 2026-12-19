"""Aqara T2 reviewed settings: exact converter, independent channels and readback."""
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from test_runtime import FakeHA
from lightlayer_runtime_test import aqara_t2 as aq, converter_catalog as cc

def exposes():
    return [{'property':k,'type':'enum','access':7,'values':sorted(v)} for k,v in aq.FIELDS.items()]+[
        {'property':'action','type':'enum','access':1,'values':['single_l1','single_l2']}]

def info():
    device={'supported':True,'definition':{'vendor':'Aqara','model':'LLKZMK12LM','exposes':exposes()}}
    return {'converter_device':cc.local_converter_profile(device),'mqtt_topic':'zigbee2mqtt/private/relay'}

BASE={'switch_type':'momentary','operation_mode_l1':'control_relay','operation_mode_l2':'control_relay','mode':'power'}

class AqaraTests(unittest.IsolatedAsyncioTestCase):
    def test_exact_converter_and_explicit_targets(self):
        self.assertTrue(aq.compatible(info()))
        for key in ('operation_mode_l1','operation_mode_l2','switch_type','mode'):
            self.assertFalse(aq.settings_exposes([x for x in exposes() if x['property']!=key]))
        self.assertFalse(aq.settings_exposes(exposes()+[exposes()[0]]))
        ex=exposes();ex[0]['access']=3
        self.assertFalse(aq.settings_exposes(ex))
        self.assertEqual(aq.plan(BASE,'l1','momentary'),{'operation_mode_l1':'decoupled'})
        self.assertEqual(aq.plan(BASE,'l2','toggle'),{'switch_type':'toggle','operation_mode_l2':'decoupled'})
        self.assertEqual(aq.plan({**BASE,'operation_mode_l1':'decoupled'},'l1','momentary'),{})
        for settings,channel,kind in [({**BASE,'mode':'dry'},'l1','momentary'),(BASE,'l3','momentary'),(BASE,'l1','none'),({**BASE,'state':'ON'},'l1','toggle')]:
            with self.assertRaises(ValueError): aq.plan(settings,channel,kind)

    async def test_read_only_no_change_stale_and_selected_channel_write(self):
        h=FakeHA();source=info();topic=source['mqtt_topic'];values=dict(BASE);messages=[];listeners={}
        async def sub(hass,route,handler):
            listeners[route]=handler
            return lambda:listeners.pop(route,None)
        async def pub(hass,route,body,**opts):
            command=route.rsplit('/',1)[1]
            payload=json.loads(body);key,value=next(iter(payload.items()))
            self.assertEqual(route,topic+'/'+command);self.assertFalse(opts['retain'])
            messages.append((command,key,value))
            if command=='set':
                values[key]=value
            else:
                listeners[topic](SimpleNamespace(topic=topic,payload=json.dumps({key:values[key]}),retain=False))
        with patch.object(aq.mqtt,'async_subscribe',sub,create=True),patch.object(aq.mqtt,'async_publish',pub,create=True):
            async with aq.Connection(h,source) as client:
                self.assertEqual(await client.read(),BASE)
                self.assertFalse(any(c=='set' for c,k,v in messages))
                result=await client.apply(BASE,'l1','momentary')
                self.assertEqual(result,{**BASE,'operation_mode_l1':'decoupled'})
                self.assertEqual([x for x in messages if x[0]=='set'],[('set','operation_mode_l1','decoupled')])
                messages.clear()
                await client.apply(result,'l1','momentary')
                self.assertFalse(any(c=='set' for c,k,v in messages))
                with self.assertRaisesRegex(ValueError,'changed after review'):
                    await client.apply(BASE,'l2','momentary')
                self.assertFalse(any(c=='set' for c,k,v in messages))
        self.assertFalse(listeners)
