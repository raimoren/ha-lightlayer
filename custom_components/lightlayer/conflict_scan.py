"""Read-only, bounded inspection of literal HA action paths.

The panel gets only entity IDs and reason codes. Templates are never evaluated
and configuration, service data and trace payloads never leave the backend.
"""
from collections.abc import Mapping
import re
from typing import NamedTuple

_ENTITY = re.compile(r'[a-z_]+\.[a-z0-9_]+')
_BRANCHES = ('sequence', 'parallel', 'choose', 'default', 'then', 'else', 'repeat')


class References(NamedTuple):
    """HA references can be conditions, triggers or actions."""
    entities: list
    devices: list
    areas: list


def references(api, kind, hass, eid):
    return References(*(getattr(api, f'{field}_in_{kind}')(hass, eid)
                        for field in ('entities', 'devices', 'areas')))


def inspect_paths(owned, areas, automations, scripts, scenes, adaptive, *, limit=20000):
    """Expand enabled roots. Keep independently callable scripts and scenes visible."""
    results = {}
    uncertain = {}
    truncated = False

    def report(chain, reason, target=''):
        nonlocal truncated
        rows = results if target else uncertain
        if len(rows) >= (300 if target else 60):
            truncated = True
            return
        rows[chain, reason, target] = {'path': list(chain), 'reason': reason, 'target': target}

    def targets(node, field, chain):
        for part in (node, node.get('target'), node.get('data'), node.get('service_data')):
            if part is None:
                continue
            if not isinstance(part, Mapping):
                report(chain, 'dynamic')
                continue
            if 'label_id' in part or 'floor_id' in part:
                report(chain, 'dynamic')
            raw = part.get(field, [])
            if isinstance(raw, str):
                raw = raw.split(',')
            if not isinstance(raw, (tuple, list, set)):
                report(chain, 'dynamic')
                continue
            for value in raw:
                if not isinstance(value, str) or '{' in value or '}' in value:
                    report(chain, 'dynamic')
                elif value.strip():
                    yield value.strip()

    def follow(eid, chain):
        nonlocal limit, truncated
        limit -= 1
        if limit < 0:
            truncated = True
            return
        if not isinstance(eid, str) or not _ENTITY.fullmatch(eid):
            report(chain, 'dynamic')
            return
        if eid in chain or len(chain) >= 8:
            report(chain+(eid,), 'cycle' if eid in chain else 'depth')
            return
        path = chain+(eid,)
        if eid in scripts:
            walk(scripts[eid], path, 0)
        elif eid in scenes:
            members = scenes[eid]
            if not members:
                if chain:
                    report(path, 'unresolved')
                return
            rooms = {areas.get(x) for x in members if x in owned} - {None, ''}
            for member in members:
                limit -= 1
                if limit < 0:
                    truncated = True
                    return
                if member in owned:
                    report(path, 'scene', member)
                if rooms and areas.get(member) and any(room != areas[member] for room in rooms):
                    report(path, 'outside', member)
        else:
            report(path, 'unresolved')

    def walk(node, chain, level):
        nonlocal limit, truncated
        limit -= 1
        if limit < 0 or level > 32:
            truncated = True
            return
        if isinstance(node, References):
            for target in node.entities:
                if isinstance(target, str) and target.startswith(('script.', 'scene.')):
                    follow(target, chain)
                    if limit < 0:
                        return
            entities, devices, rooms = map(set, node)
            for eid, (device, room) in owned.items():
                if eid in entities or (device and device in devices) or (room and room in rooms):
                    report(chain, 'reference', eid)
            return
        if isinstance(node, (list, tuple)):
            for child in node:
                if limit < 0:
                    break
                walk(child, chain, level+1)
            return
        if not isinstance(node, Mapping) or node.get('enabled') is False:
            return
        service = node.get('action', node.get('service', ''))
        if not isinstance(service, str) or '{' in service:
            report(chain, 'dynamic')
        elif service.startswith('script.') and service not in ('script.turn_on', 'script.turn_off',
                                                                'script.toggle', 'script.reload'):
            follow(service, chain)
        elif service in ('script.turn_on', 'script.toggle', 'scene.turn_on', 'scene.toggle',
                         'homeassistant.turn_on', 'homeassistant.toggle', 'homeassistant.turn_off',
                         'scene.apply') or service.startswith(('light.', 'switch.')) or (
                node.get('domain') in ('light', 'switch') and node.get('type') in ('turn_on','turn_off','toggle')):
            entities = set(targets(node, 'entity_id', chain))
            if service == 'scene.apply':
                data = node.get('data')
                inline = data.get('entities') if isinstance(data, Mapping) else None
                if isinstance(inline, Mapping):
                    entities.update(k for k in inline if isinstance(k,str))
                else:
                    report(chain, 'dynamic')
            devices = set(targets(node, 'device_id', chain))
            rooms = set(targets(node, 'area_id', chain))
            if not entities and not devices and not rooms:
                report(chain, 'dynamic')
            for eid in sorted(entities):
                if eid.startswith(('script.', 'scene.')) and service != 'homeassistant.turn_off':
                    follow(eid, chain)
            if service.startswith(('script.', 'scene.')) and service != 'scene.apply':
                return
            for eid, (device, room) in owned.items():
                if service.startswith(('light.', 'switch.')) and eid.partition('.')[0] != service.partition('.')[0]:
                    continue
                if eid in entities or 'all' in entities or device in devices or room in rooms:
                    report(chain, 'action', eid)
        for key in _BRANCHES:
            if key in node:
                walk(node[key], chain, level+1)

    for eid, config in automations.items():
        walk(config, (eid,), 0)
    for eid in (*scripts, *scenes):
        if limit < 0:
            break
        follow(eid, ())
    for switch, members in adaptive.items():
        for eid in members:
            if eid in owned:
                report((switch,), 'adaptive', eid)
    return {'paths': [*results.values(), *uncertain.values()], 'truncated': truncated}


def _script_calls(sequence, services):
    """Only inspect literal action names in executable branches."""
    pending = [(sequence, 0)]
    found = set()
    budget = 2000
    while pending:
        node, depth = pending.pop()
        budget -= 1
        if budget < 0 or depth > 32:
            raise ValueError("Script scan limit")
        if isinstance(node, list):
            if len(node) > budget:
                raise ValueError("Script scan limit")
            pending.extend((child, depth + 1) for child in node)
        elif isinstance(node, Mapping) and node.get("enabled") is not False:
            action = node.get("action", node.get("service"))
            if isinstance(action, str) and action in services:
                found.add(services[action])
            pending.extend((node[key], depth + 1) for key in _BRANCHES if key in node)
    return found


async def _saved_sequences(hass, sources, scripts):
    """Core 2026.12 has no config editor helper. Read one HA snapshot, including packages."""
    from homeassistant.config import async_hass_config_yaml

    config = await async_hass_config_yaml(hass)
    by_id = {}
    sequences = {}
    for name, section in config.items():
        domain = name.split(" ", 1)[0]
        if domain == "automation":
            for item in section if isinstance(section, list) else [section]:
                if isinstance(item, Mapping) and item.get("id") is not None:
                    key = str(item["id"])
                    # Ambiguous IDs cannot establish a path.
                    by_id[key] = None if key in by_id else item.get("actions", item.get("action"))
        elif domain == "script" and isinstance(section, Mapping):
            for key, item in section.items():
                if isinstance(item, Mapping):
                    sequences[key] = None if key in sequences else item.get("sequence")
    result = {eid: sequences.get(key) for eid, key in scripts.items()}
    for eid in sources:
        state = hass.states.get(eid)
        key = state.attributes.get("id") if state else None
        result[eid] = by_id.get(str(key)) if key is not None else None
    return result


async def direct_calls(hass, registry, automations):
    """Supplement public HA references during an explicit admin scan only."""
    import asyncio
    from homeassistant.components import automation, script

    keys = {}
    services = {}
    for state in hass.states.async_all("script"):
        eid = state.entity_id
        if not eid.startswith("script."):
            continue
        key = getattr(registry.async_get(eid), "unique_id", None) or eid.split(".", 1)[1]
        keys[eid] = key
        services[f"script.{key}"] = eid
    if not services:
        return {}, False

    calls = {}
    partial = False
    # Each public editor lookup can read a file. Bound the total scan time.
    try:
        async with asyncio.timeout(3):
            saved = None
            fallback = None
            if not all(hasattr(api, "async_get_config_editor") for api in (automation, script)):
                saved = await _saved_sequences(hass, automations, keys)
            for eid in (*automations, *keys):
                try:
                    if saved is not None:
                        sequence = saved.get(eid)
                    elif eid in keys:
                        config = await script.async_get_config_editor(hass).async_get(keys[eid])
                        sequence = config.get("sequence") if config else None
                    else:
                        key = hass.states.get(eid).attributes.get("id")
                        config = await automation.async_get_config_editor(hass).async_get(str(key)) if key else None
                        sequence = config.get("actions", config.get("action")) if config else None
                    # Editor storage excludes YAML packages, even on newer Core.
                    if sequence is None and saved is None:
                        if fallback is None:
                            fallback = await _saved_sequences(hass, automations, keys)
                        sequence = fallback.get(eid)
                    if sequence is None:
                        partial = True
                        continue
                    calls[eid] = _script_calls(sequence, services)
                except Exception:
                    # An unavailable editor or malformed item must not hide HA references.
                    partial = True
    except Exception:  # Timeout or unreadable HA configuration. Keep public references.
        partial = True
    return calls, partial


def collect_context(hass, registry, devices, metadata, automations, calls=None):
    """Read loaded components only. Missing optional integrations are harmless."""
    scripts = {}
    partial = False
    try:
        from homeassistant.components import script
    except ImportError:
        script = None
    scenes, adaptive, areas, trace = {}, {}, {}, []
    try:
        from homeassistant.components.homeassistant.scene import entities_in_scene
    except ImportError:
        entities_in_scene = None
    for state in hass.states.async_all():
        eid = state.entity_id
        if eid.startswith('script.'):
            try:
                scripts[eid] = references(script, 'script', hass, eid)
            except (KeyError, AttributeError, TypeError, ValueError):
                partial = True
        if eid.startswith('scene.'):
            members = state.attributes.get('entity_id')
            if not members and entities_in_scene:
                try:
                    members = entities_in_scene(hass, eid)
                except (KeyError, AttributeError, TypeError):
                    members = []
            if isinstance(members, str):
                members = [members]
            scenes[eid] = [x for x in (members or []) if isinstance(x,str) and _ENTITY.fullmatch(x)]
            for member in scenes[eid]:
                entity = registry.async_get(member)
                if entity:
                    device = devices.async_get(entity.device_id) if entity.device_id else None
                    areas[member] = entity.area_id or getattr(device, 'area_id', None)
        if not eid.startswith(('switch.', 'sensor.', 'binary_sensor.')):
            continue
        entity = registry.async_get(eid)
        platform = getattr(entity, 'platform', None)
        if platform == 'tracelayer':
            trace.append(eid)
        if platform == 'adaptive_lighting' and state.state == 'on':
            config = state.attributes.get('configuration')
            lights = state.attributes.get('lights') or (config.get('lights') if isinstance(config, Mapping) else None)
            if isinstance(lights, (list, tuple, set)):
                adaptive[eid] = [x for x in lights if isinstance(x, str)]
    for eid, targets in (calls or {}).items():
        sources = scripts if eid.startswith('script.') else automations
        if targets and eid in sources:
            refs = sources[eid]
            sources[eid] = refs._replace(entities=sorted(set(refs.entities) | targets))
    return {**inspect_paths(metadata, areas, automations, scripts, scenes, adaptive),
            'trace_entities': sorted(trace)[:10], **({'partial':True} if partial else {})}
