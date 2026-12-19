"""Conservative Zigbee2MQTT action-source lookup and raw event parsing.

Match HA's MQTT device IEEE address to Z2M's retained bridge/devices metadata;
never guess a topic from the device's display name, relay state or model alone.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

_LOGGER = logging.getLogger(__name__)
_MAX_ACTION_PAYLOAD = 65_536
_MAX_BRIDGE_PAYLOAD = 4_194_304
_IEEE = re.compile(r"0x[0-9a-f]{16}", re.I)


def ieee_from_device(device: Any) -> str | None:
    for items in (getattr(device, 'identifiers', ()) or (), getattr(device, 'connections', ()) or ()):
        for item in items:
            for field in item:
                match = _IEEE.search(str(field))
                if match:
                    return match.group(0).lower()
    return None


def _parse_bridge_devices(payload):
    if not isinstance(payload,(str,bytes,bytearray)) or len(payload)>_MAX_BRIDGE_PAYLOAD:
        return None
    try:
        devices=json.loads(payload)
    except (TypeError,ValueError,RecursionError):
        return None
    return devices if isinstance(devices,list) and len(devices)<=20_000 else None


def bridge_devices_by_ieee(devices):
    """Index unique IEEE addresses; ambiguous duplicates remain unresolvable."""
    result={}
    for item in devices or []:
        if not isinstance(item,dict):
            continue
        ieee=str(item.get('ieee_address','')).lower()
        if _IEEE.fullmatch(ieee):
            result[ieee]=None if ieee in result else item
    return result


def _match_bridge_device(devices, ieee):
    if not ieee:
        return None
    if isinstance(devices,dict):
        return devices.get(ieee.lower())
    if not isinstance(devices,list):
        return None
    matches=[d for d in devices if isinstance(d,dict) and str(d.get('ieee_address','')).lower()==ieee.lower()]
    return matches[0] if len(matches)==1 else None


def _safe_topic(device, base):
    if not device or not base or any(ch in base for ch in '+#'):
        return None
    friendly=device.get('friendly_name')
    if not isinstance(friendly,str) or not friendly.strip() or any(ch in friendly for ch in ('+', '#', '\x00')):
        return None
    if friendly.startswith('/') or friendly.endswith('/') or '/bridge/' in ('/'+friendly+'/'):
        return None
    topic=f"{base.rstrip('/')}/{friendly}"
    if len(topic)>256 or topic.endswith('/set'):
        return None
    return topic


def linked_topic_device_ids(devices, bridge, linked_topics, base='zigbee2mqtt'):
    """Resolve saved raw topics to registry IDs for display, without guessing.

    A topic or IEEE shared by more than one device is ambiguous. Never use
    a matching display name to resolve an address, and never change sources.
    """
    if not isinstance(bridge, list) or not linked_topics:
        return {}
    indexed = bridge_devices_by_ieee(bridge)
    # Reject duplicate friendly topics, including those not present in HA.
    topic_counts = {}
    for item in bridge:
        if isinstance(item, dict):
            topic = _safe_topic(item, base)
            if topic in linked_topics:
                topic_counts[topic] = topic_counts.get(topic, 0) + 1
    owners = {}
    for device in devices:
        ieee = ieee_from_device(device)
        topic = _safe_topic(indexed.get(ieee), base)
        if topic is not None and topic_counts.get(topic) == 1:
            owners.setdefault(topic, []).append(device.id)
    return {ids[0]: topic for topic, ids in owners.items() if len(ids) == 1}


def topic_from_bridge_message(payload: str, ieee: str | None, base: str = 'zigbee2mqtt') -> str | None:
    return _safe_topic(_match_bridge_device(_parse_bridge_devices(payload),ieee),base)


def action_from_message(message: Any) -> str | None:
    """Return only a fresh, non-empty action. Do not treat state as a press."""
    if getattr(message, 'retain', False):
        return None
    raw = getattr(message, 'payload', None)
    if not isinstance(raw, (str, bytes, bytearray)) or len(raw) > _MAX_ACTION_PAYLOAD:
        return None
    try:
        payload = json.loads(raw)
    except (ValueError, TypeError, UnicodeDecodeError, RecursionError):
        return None
    if not isinstance(payload, dict):
        return None
    value = payload.get('action')
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,48}', value):
        return None
    return value


async def read_bridge_devices(hass: Any, *, base: str='zigbee2mqtt', timeout: float=2.0):
    """Read one bounded snapshot of local retained converter metadata; no publish."""
    if not base or any(ch in base for ch in '+#'):
        return None
    from homeassistant.components import mqtt
    from homeassistant.core import callback
    loop=asyncio.get_running_loop()
    future=loop.create_future()

    @callback
    def on_metadata(message):
        devices=_parse_bridge_devices(message.payload)
        if devices is not None and not future.done():
            future.set_result(devices)
    try:
        unsubscribe=await mqtt.async_subscribe(hass,f"{base.rstrip('/')}/bridge/devices",on_metadata)
    except Exception:  # noqa: BLE001 - broker may be unavailable
        _LOGGER.debug('Unable to access Zigbee2MQTT bridge metadata',exc_info=True)
        return None
    try:
        return await asyncio.wait_for(future,timeout)
    except TimeoutError:
        return None
    finally:
        unsubscribe()


def bridge_device_metadata(devices, device, base='zigbee2mqtt'):
    """Identify by exact IEEE, never by device display name or product model."""
    from .converter_catalog import local_converter_profile
    item=_match_bridge_device(devices,ieee_from_device(device))
    if item is None:
        return None
    topic=_safe_topic(item,base)
    return {'topic':topic,'profile':local_converter_profile(item)}


async def resolve_z2m_device(hass: Any, device: Any, *, base='zigbee2mqtt',timeout=2.0):
    if not ieee_from_device(device):
        return None
    return bridge_device_metadata(await read_bridge_devices(hass,base=base,timeout=timeout),device,base)


async def resolve_z2m_topic(hass: Any, device: Any, *, base: str='zigbee2mqtt',timeout:float=2.0) -> str | None:
    metadata=await resolve_z2m_device(hass,device,base=base,timeout=timeout)
    return metadata['topic'] if metadata else None
