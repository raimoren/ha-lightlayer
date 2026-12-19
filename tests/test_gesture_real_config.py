"""Exercise saved zone rules and the MQTT callback boundary, not just default When."""
import asyncio
import json
import types
import unittest
from unittest.mock import AsyncMock, Mock, patch
from test_runtime import FakeHA, SmartZone, DEFAULTS, LightEntity
from test_timed_when import mqtt, rule
from lightlayer_runtime_test.panel_api import _normalized_zone
from lightlayer_runtime_test.light import async_setup_entry
from lightlayer_runtime_test.discovery import source_identity
from lightlayer_runtime_test.rules import normalize_rules

class SavedGestureTests(unittest.IsolatedAsyncioTestCase):
    async def configured(self, sources, *, single_first=True, default=False, gesture='double_software'):
        h=FakeHA(); eid='switch.bed'; h.states[eid]=types.SimpleNamespace(state='off',attributes={})
        a=rule(sources[0],'toggle','toggle'); a.update(id='single',name='Single')
        b=rule(sources[0],gesture,'delayed_off',5); b.update(id='double',name='Double')
        raw={**DEFAULTS,'name':'Bedroom','sources':sources,'rules':[a,b] if single_first else [b,a], 'lights':[], 'relay_outputs':[eid], 'default_when_enabled':default,'startup_ignore_seconds':0,'double_press_window_ms':300,'fade_in':0,'fade_out':0}
        h.entry.options={'managed_lights':[json.loads(json.dumps(_normalized_zone(raw,'bed')))]}
        add=Mock(); await async_setup_entry(h,h.entry,add); z=add.call_args.args[0][0]
        # Shorten duration only after the actual saved config was validated.
        next(r for r in z._rules if r['id']=='double')['action']['duration_seconds']=.15
        async def service(domain, cmd, data, **kw): h.states[eid].state='on' if cmd=='turn_on' else 'off'
        h.services.async_call.side_effect=service
        self.addCleanup(z._cancel_pending_presses)
        return h,z,eid

    async def test_saved_two_whens_via_mqtt_callbacks(self):
        from lightlayer_runtime_test.light import mqtt_device_trigger
        for subtype in ('toggle','on_l1'):
            for order in (True,False):
                with self.subTest(subtype=subtype,order=order):
                    src=[mqtt(subtype)] if subtype=='toggle' else [mqtt('on_l1'),mqtt('off_l1')]
                    h,z,eid=await self.configured(src,single_first=order)
                    callbacks={}
                    async def attach(hass,cfg,callback,info): callbacks[cfg['subtype']]=callback;return Mock()
                    h.bus.async_listen=Mock(return_value=Mock())
                    z.async_get_last_state=AsyncMock(return_value=None);z.async_write_ha_state=Mock()
                    with patch.object(LightEntity,'async_added_to_hass',new=AsyncMock(),create=True),patch.object(mqtt_device_trigger,'async_attach_trigger',new=attach):
                        await z.async_added_to_hass()
                    def press(name): callbacks[name]({'trigger':{'payload':name}})
                    press(src[0]['subtype']);await asyncio.sleep(.34);await z._active_task
                    self.assertTrue(z.is_on)
                    # Wait after the single; a pair is a distinct physical gesture.
                    press(src[-1]['subtype']);await asyncio.sleep(.08);press(src[0]['subtype'])
                    self.assertTrue(z._sleep_active);await z._active_task;self.assertFalse(z.is_on)
                    await asyncio.sleep(.06);press(src[-1]['subtype']);await asyncio.sleep(.34);await z._active_task
                    self.assertTrue(z.is_on)
                    self.assertEqual([x.args[1] for x in h.services.async_call.await_args_list],['turn_on','turn_off','turn_on'])

    async def test_explicit_single_cancels_sleep_and_keeps_on(self):
        h,z,eid=await self.configured([mqtt()]); z._desired_on=True;h.states[eid].state='on'
        r=next(r for r in z._rules if r['id']=='double');r['action']['duration_seconds']=1
        z._fire_rule(r,reason='physical'); old=z._active_task;await asyncio.sleep(.01)
        z._receive_source(mqtt(),'toggle');await asyncio.sleep(.34);await z._active_task
        self.assertTrue(old.cancelled());self.assertTrue(z.is_on);self.assertFalse(z._sleep_active)

    async def test_single_does_not_match_another_channel(self):
        h,z,eid=await self.configured([mqtt('on_l1'),mqtt('off_l1'),mqtt('on_l2')]);z._receive_source(mqtt('on_l2'),'on_l2')
        self.assertIsNone(z._active_task)

    async def test_dispatch_error_is_visible(self):
        h,z,eid=await self.configured([mqtt()]); z._fire_rule=Mock(side_effect=RuntimeError('test error'))
        with self.assertLogs('lightlayer_runtime_test.light',level='ERROR'):
            z._receive_source(mqtt(),'toggle');await asyncio.sleep(.34)
        self.assertTrue(any(x['event']=='gesture_dispatch_failed' and x['error']=='test error' for x in z._events))
