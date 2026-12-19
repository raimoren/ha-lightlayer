"""Reviewed setup for the Aqara LLKZMK12LM Zigbee2MQTT dual relay.

Only exact locally advertised, readable settings are queried. Only the selected
channel's decoupling and the explicitly selected device-wide switch type can be
written. Never change relay power, output mode, interlock or pulse length.
"""
import asyncio
import json
from homeassistant.components import mqtt
from homeassistant.core import callback

FIELDS = {
    'operation_mode_l1': {'control_relay', 'decoupled'},
    'operation_mode_l2': {'control_relay', 'decoupled'},
    'switch_type': {'toggle', 'momentary', 'none'},
    'mode': {'power', 'pulse', 'dry'},
}


def is_t2(profile):
    return bool(profile and profile.get('vendor') == 'Aqara' and profile.get('model') == 'LLKZMK12LM')


def settings_exposes(exposes):
    """Allow only exact, unambiguous readable/writable enum exposures."""
    found = {}
    pending = list(exposes or [])
    for _ in range(4096):
        if not pending:
            break
        item = pending.pop()
        if not isinstance(item, dict):
            continue
        key = item.get('property')
        if isinstance(key, str) and key in FIELDS:
            values = item.get('values')
            access = item.get('access')
            valid = (item.get('type') == 'enum' and type(access) is int and access & 4
                     and (key == 'mode' or access & 2) and isinstance(values, list)
                     and all(isinstance(v, str) for v in values) and set(values) == FIELDS[key])
            found[key] = valid if key not in found else False
        if isinstance(item.get('features'), list):
            pending.extend(item['features'][:256])
    return all(found.get(key) for key in FIELDS)


def compatible(info):
    local = info.get('converter_device') or {}
    return (is_t2(local) and local.get('t2_settings') is True
            and local.get('action_enum') is True
            and {'single_l1', 'single_l2'} <= set(local.get('actions', []))
            and isinstance(info.get('mqtt_topic'), str))


def plan(settings, channel, switch_type):
    if (channel not in ('l1', 'l2') or switch_type not in ('toggle', 'momentary')
            or not isinstance(settings, dict) or set(settings) != set(FIELDS)
            or any(not isinstance(v, str) or v not in FIELDS[k] for k, v in settings.items())):
        raise ValueError('Invalid or incomplete Aqara T2 settings.')
    if settings['mode'] != 'power':
        raise ValueError('Aqara T2 is not in power mode; verify this installation manually.')
    target = {'switch_type': switch_type, 'operation_mode_' + channel: 'decoupled'}
    return {k: v for k, v in target.items() if settings[k] != v}


class Connection:
    """Bounded read/write on the IEEE-resolved Zigbee2MQTT state topic."""
    def __init__(self, hass, info):
        if not compatible(info):
            raise ValueError('The installed Aqara T2 converter does not expose all required settings.')
        self.hass = hass
        self.topic = info['mqtt_topic']
        self.pending = None
        self.unsubscribe = None

    async def __aenter__(self):
        @callback
        def receive(msg):
            if not self.pending or getattr(msg, 'retain', False) or msg.topic != self.topic:
                return
            key, reply = self.pending
            if reply.done():
                return
            try:
                if len(msg.payload) > 65536:
                    return
                data = json.loads(msg.payload)
            except (TypeError, ValueError, RecursionError):
                return
            if isinstance(data, dict) and isinstance(data.get(key), str) and data[key] in FIELDS[key]:
                reply.set_result(data[key])
        self.unsubscribe = await mqtt.async_subscribe(self.hass, self.topic, receive)
        return self

    async def __aexit__(self, *_):
        self.pending = None
        if self.unsubscribe:
            self.unsubscribe()

    async def query(self, key):
        reply = asyncio.get_running_loop().create_future()
        self.pending = (key, reply)
        try:
            await mqtt.async_publish(self.hass, self.topic + '/get', json.dumps({key: ''}), qos=0, retain=False)
            return await asyncio.wait_for(reply, 3)
        finally:
            self.pending = None

    async def read(self):
        return {key: await self.query(key) for key in FIELDS}

    async def apply(self, before, channel, switch_type):
        changes = plan(before, channel, switch_type)
        current = await self.read()
        if current != before:
            raise ValueError('Aqara T2 settings changed after review. Inspect again before applying.')
        for key, value in changes.items():
            await mqtt.async_publish(self.hass, self.topic + '/set', json.dumps({key: value}), qos=0, retain=False)
            if await self.query(key) != value:
                raise ValueError('Aqara T2 change could not be verified. Inspect current settings before retrying.')
        actual = await self.read() if changes else current
        if actual != {**before, **changes}:
            raise ValueError('Aqara T2 settings could not be verified. Inspect current settings before retrying.')
        return actual
