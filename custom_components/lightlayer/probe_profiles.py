"""Private per-output records and a strict, opt-in portable observation format."""
import asyncio
from hashlib import sha256
import json
import re
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .guided_test import LEVELS, probes
from .light_capabilities import describe_light

KEY = '_probe_profiles'
KINDS = {f'min_{i}' for i in LEVELS} | {'warm','cool','fade','start'}
VERDICTS = ('yes','no','unknown')


def identity(hass, eid):
    registry = er.async_get(hass)
    entry = registry.async_get(eid)
    device_id = getattr(entry, 'device_id', None)
    if not isinstance(device_id, str) or not device_id:
        return eid, None
    local = device_id + '/' + str(entry.id)
    device = dr.async_get(hass).async_get(device_id)
    if not device:
        return local, None
    fields = [getattr(device, k, None) for k in ('manufacturer','model','sw_version')]
    fields.append(entry.platform)
    if not all(isinstance(v, str) and v.strip() for v in fields):
        return local, None
    # Only use a known endpoint. Entity names and unique IDs must stay local.
    candidates = [e for e in er.async_entries_for_device(registry, device_id)
                  if e.entity_id.startswith('light.')]
    endpoint = getattr(entry, 'capabilities', None) or {}
    port = endpoint.get('endpoint_id') if isinstance(endpoint, dict) else None
    if type(port) is not int or not 1 <= port <= 255:
        if len(candidates) != 1 or candidates[0].entity_id != eid:
            return local, None
        port = 'single'
    key = sha256(json.dumps([*fields, port], ensure_ascii=True).encode()).hexdigest()
    return local, key


def portable(key, records):
    if not key:
        return None
    return {'version': 1, 'model_key': key, 'observations': {
        k: v['visual'] for k,v in records.items() if k in KINDS and v['visual'] in VERDICTS}}


def validate_profile(profile, key):
    if (not key or not isinstance(profile, dict) or set(profile) != {'version','model_key','observations'}
            or type(profile['version']) is not int or profile['version'] != 1
            or profile['model_key'] != key or not re.fullmatch('[a-f0-9]{64}', key)):
        raise ValueError('Incompatible profile')
    rows = profile['observations']
    if (not isinstance(rows, dict) or not rows or not set(rows) <= KINDS
            or any(v not in VERDICTS for v in rows.values())):
        raise ValueError('Invalid observations')
    return dict(rows)


def recommendations(rows):
    levels = [v for v in LEVELS if rows.get(f'min_{v}', {}).get('visual') == 'yes']
    fade = rows.get('fade', {}).get('visual')
    samples = [r for r in rows.values() if r.get('matched') and r.get('visual') == 'yes']
    def tolerance(sent, reported, factor, limit):
        errors = [abs(r['desired'][sent] - r['reported'][reported]*factor)
                  for r in samples if sent in r['desired'] and reported in r['reported']]
        return min(limit, max(1, round(max(errors))+1)) if len(errors) >= 2 else None
    return {'lowest_visible': min(levels) if levels else None,
            'brightness_tolerance': tolerance('brightness_pct','brightness',100/255,20),
            'kelvin_tolerance': tolerance('color_temp_kelvin','color_temp_kelvin',1,1000),
            'fade': {'yes':'native','no':'software'}.get(fade),
            'timeout': max((min(15, r['ms']//1000+2) for r in rows.values()
                            if r.get('matched') and r.get('ms') is not None), default=None)}


class Profiles:
    def __init__(self, hass):
        self.lock = asyncio.Lock()
        self.store = Store(hass, 1, DOMAIN+'.probe_profiles', private=True, atomic_writes=True)

    async def request(self, zone, owner, msg, *, planner=None):
        eid = msg['output']
        if eid not in zone._lights:
            raise ValueError('Unknown bulb')
        test = zone._wake_test
        action = msg['action']
        if action in ('preview','start','status','stop'):
            if action in ('preview','start'):
                signature = identity(zone.hass, eid)
                if action == 'start' and getattr(test, '_review_output', None) != signature:
                    raise ValueError('Output changed')
            result = test.probe_request(owner, msg, planner=planner)
            if action == 'preview':
                test._review_output = signature
            elif action == 'start':
                test._tested_output = signature
            return result
        async with self.lock:
            data = await self.store.async_load() or {}
            local, key = identity(zone.hass, eid)
            item = dict(data.get(local, {}))
            if item.get('model_key') != key:
                item = {}
            rows = dict(item.get('records', {}))
            if action == 'save':
                report = test._report
                if (not report or 'steps' in report or test._tested_output != (local, key) or owner != test._operator or msg.get('test_id') != report['test_id']
                        or report['output'] != eid or report['state'] != 'completed'
                        or msg.get('visual') not in VERDICTS):
                    raise ValueError('Completed test required')
                kind = report['kind']
                rows[kind] = {k:report[k] for k in ('desired','sent','reported','matched','ms')}
                rows[kind]['visual'] = msg['visual']
            elif action == 'reset':
                rows.clear()
                item.clear()
            elif action in ('review','import'):
                candidate = validate_profile(msg.get('profile'), key)
                if action == 'review':
                    test._reference_review = (owner, local, key, candidate)
                    return {'review': candidate}
                if (msg.get('confirm') is not True or getattr(test, '_reference_review', None)
                        != (owner, local, key, candidate)):
                    raise ValueError('Confirm import')
                test._reference_review = None
                item['reference'] = candidate
            elif action != 'read':
                raise ValueError('Invalid action')
            if action != 'read':
                updated = dict(data)
                if action == 'reset':
                    updated.pop(local, None)
                else:
                    updated[local] = dict(item, model_key=key, records=rows)
                await self.store.async_save(updated)
            return {'records': rows, 'suggest': recommendations(rows),
                    'profile': portable(key, rows) if rows else None,
                    'reference': item.get('reference', {}), 'options': probes(zone, eid),
                    'advertised': describe_light(zone.hass.states.get(eid))}


def _profiles(hass):
    runtime = hass.data[DOMAIN]
    if KEY not in runtime:
        runtime[KEY] = Profiles(hass)
    return runtime[KEY]


async def catalog_observations(hass, outputs):
    """Summarize saved visual checks only for matching hardware, without entity IDs."""
    profiles = _profiles(hass)
    async with profiles.lock:
        data = await profiles.store.async_load() or {}
    if not data:
        return []
    registry, devices = er.async_get(hass), dr.async_get(hass)
    result = []
    for eid in sorted(set(outputs)):
        entry = registry.async_get(eid)
        if not entry or not entry.device_id or f'{entry.device_id}/{entry.id}' not in data:
            continue
        local, key = identity(hass, eid)
        item = data[local]
        if not key or key != item.get('model_key'):
            continue
        observations = portable(key, item.get('records', {}))['observations']
        if not observations:
            continue
        device = devices.async_get(entry.device_id)
        caps = entry.capabilities or {}
        row = dict(vendor=device.manufacturer, model=getattr(device, 'model_id', None) or device.model,
                   firmware=device.sw_version, platform=entry.platform, observations=observations)
        if isinstance(caps, dict) and type(caps.get('endpoint_id')) is int and 1 <= caps['endpoint_id'] <= 255:
            row['endpoint'] = caps['endpoint_id']
        if row not in result:
            result.append(row)
    return result


async def request_probe(zone, owner, msg, *, planner=None):
    return await _profiles(zone.hass).request(zone, owner, msg, planner=planner)
