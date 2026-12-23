"""Read-only Zigbee2MQTT light references shared by the build and the panel."""
from hashlib import sha256
import json
from pathlib import Path
import re

CATALOG = Path(__file__).with_name('light_catalog.json')
CONTROLS = {'state', 'brightness', 'color_temp', 'color_xy', 'color_hs', 'color_rgb', 'white'}
CONFIG = {'power_on_behavior', 'color_power_on_behavior', 'color_temp_startup', 'startup_on_off',
          'min_brightness', 'minimum_brightness', 'minimum_brightness_level', 'max_brightness',
          'dimmer_min_brightness_level', 'min_brightness_threshold', 'on_level', 'current_level_startup'}
VERSION = re.compile(r'[0-9]{1,8}\.[0-9]{1,8}\.[0-9]{1,8}')


def text(value):
    return value if isinstance(value, str) and 0 < len(value) <= 120 and value.isprintable() else ''


def feature(item, inside):
    """Preserve raw converter units. A configurable minimum is not a measured limit."""
    name = text(item.get('name')) or text(item.get('property'))
    prop = text(item.get('property'))
    access = item.get('access')
    if (not prop or type(access) is not int or access not in (1, 2, 3, 5, 7)
            or not (name in CONFIG or inside and name in CONTROLS)):
        return None
    row = dict(name=name, property=prop, access=access, config=name in CONFIG or item.get('category') == 'config')
    lo, hi = item.get('value_min'), item.get('value_max')
    unit = text(item.get('unit'))
    if all(type(v) in (float, int) and 0 <= v <= 1000000 for v in (lo, hi)) and lo <= hi:
        row.update(low=lo, high=hi, unit=unit)
        if name == 'color_temp' and lo >= 1:
            if unit.lower() in ('mired', 'mireds'):
                row['kelvin'] = [round(1e6 / hi), round(1e6 / lo)]
            elif unit.lower() in ('kelvin', 'k'):
                row['kelvin'] = [lo, hi]
    values = item.get('values')
    if isinstance(values, list) and 0 < len(values) <= 32 and all(text(v) for v in values):
        row['values'] = sorted(set(values))
    return row


def extract(exposes):
    """Return one independent feature list per endpoint. Reject ambiguous roots."""
    if not isinstance(exposes, list) or len(exposes) > 1024:
        return {}
    roots, rows = set(), []
    work = [(e, '', False, 0) for e in exposes]
    count = 0
    while work:
        item, port, inside, depth = work.pop()
        count += 1
        if not isinstance(item, dict) or depth > 8 or count > 4096:
            return {}
        if 'endpoint' in item:
            child = text(item['endpoint'])
            if not child or (port and port != child):
                return {}
            port = child
        if item.get('type') == 'light':
            if port in roots:
                return {}
            roots.add(port)
            inside = True
        value = feature(item, inside)
        if value:
            rows.append((port, value, inside))
        children = item.get('features', [])
        if not isinstance(children, list) or len(children) + len(work) > 4096:
            return {}
        work.extend((e, port, inside, depth + 1) for e in children)
    result = {}
    for port in sorted(roots):
        features = [v for ep, v, inside in rows if ep == port or (not inside and not ep)]
        if any(f['name'] in CONTROLS for f in features):
            result[port] = sorted(features, key=lambda x: (x['name'], x['property']))
    return result


def pack(entries, version):
    """Deduplicate identical sets of exposes without merging converter variants."""
    groups, indexes, models = [], {}, []
    for entry in entries:
        for port, features in extract(entry['exposes']).items():
            key = json.dumps(features, sort_keys=True)
            if key not in indexes:
                indexes[key] = len(groups)
                groups.append(features)
            for vendor, model in entry['models']:
                if text(vendor) and text(model):
                    models.append([vendor, model, port, indexes[key], entry['fingerprints']])
    return dict(schema_version=1, converter_version=version, groups=groups, models=sorted(models))


def validate_group(features):
    if not isinstance(features, list) or not 1 <= len(features) <= 128:
        raise ValueError('Invalid feature list')
    for f in features:
        if not isinstance(f, dict) or type(f.get('config')) is not bool:
            raise ValueError('Invalid light feature')
        raw = dict(f, category='config' if f['config'] else None,
                   value_min=f.get('low'), value_max=f.get('high'))
        if feature(raw, True) != f:
            raise ValueError('Invalid light feature metadata')


def read_catalog(path=CATALOG):
    if path.stat().st_size > 4_194_304:
        raise ValueError('Oversized light catalog')
    data = json.loads(path.read_text(encoding='utf-8'))
    if (not isinstance(data, dict) or type(data.get('schema_version')) is not int or data['schema_version'] != 1
            or not VERSION.fullmatch(text(data.get('converter_version')))
            or not isinstance(data.get('groups'), list) or not isinstance(data.get('models'), list)
            or not 1 <= len(data['models']) <= 20000):
        raise ValueError('Invalid light catalog')
    for group in data['groups']:
        validate_group(group)
    for row in data['models']:
        if not isinstance(row, list) or len(row) != 5:
            raise ValueError('Invalid light model')
        vendor, model, endpoint, index, fingerprints = row
        if (not text(vendor) or not text(model) or endpoint != text(endpoint)
                or type(index) is not int or not 0 <= index < len(data['groups'])
                or not isinstance(fingerprints, list) or len(fingerprints) > 512
                or any(not isinstance(fp, list) or len(fp) != 3 or not text(fp[0])
                       or any(v != text(v) for v in fp) for fp in fingerprints)):
            raise ValueError('Invalid model identity')
    return data


def _snapshot_catalog():
    catalog = read_catalog()
    catalog['digests'] = [digest(group) for group in catalog['groups']]
    catalog['summaries'] = [row[:4] for row in catalog['models']]
    return catalog


def digest(features):
    return sha256(json.dumps(features, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def reference(row, group, version):
    """Pin descriptive data, never runtime overrides or local device identifiers."""
    return dict(vendor=row[0], model=row[1], endpoint=row[2], version=version,
                features=group, digest=digest(group))


def validate_reference(ref):
    if (not isinstance(ref, dict) or set(ref) != {'vendor', 'model', 'endpoint', 'version', 'features', 'digest'}
            or not text(ref['vendor']) or not text(ref['model']) or ref['endpoint'] != text(ref['endpoint'])
            or not VERSION.fullmatch(text(ref['version']))):
        raise ValueError('Invalid light reference')
    validate_group(ref['features'])
    if ref['digest'] != digest(ref['features']) or len(json.dumps(ref)) > 32768:
        raise ValueError('Invalid light reference contents')


def conflicts(ha, features):
    """Only compare positive, writable converter declarations with HA evidence."""
    result = set()
    for f in features:
        if f['config'] or not f['access'] & 2:
            continue
        key = {'brightness': 'brightness', 'color_temp': 'color_temperature',
               'color_xy': 'rgb_color', 'color_hs': 'rgb_color', 'color_rgb': 'rgb_color'}.get(f['name'])
        if key and ha.get(key) is False:
            result.add(key)
        if 'kelvin' in f:
            for bound, value in zip(('min_color_temp_kelvin', 'max_color_temp_kelvin'), f['kelvin']):
                if ha.get(bound) and abs(ha[bound] - value) > 25:
                    result.add('kelvin')
    return sorted(result)


def match(catalog, ha, vendor, model, firmware, port, bridge=None):
    """Never use a catalog suggestion as proof of HA command support."""
    live, model_id, maker = {}, '', ''
    warnings = set()
    if isinstance(bridge, dict) and bridge.get('supported') is True and not bridge.get('disabled'):
        definition = bridge.get('definition')
        if isinstance(definition, dict) and text(definition.get('vendor')) and text(definition.get('model')):
            vendor, model = definition['vendor'], definition['model']
            model_id = text(bridge.get('model_id'))
            maker = text(bridge.get('manufacturer'))
            actual = text(bridge.get('software_build_id'))
            if firmware and actual and firmware != actual:
                warnings.add('firmware')
            firmware = actual or firmware
            live = extract(definition.get('exposes'))
    candidates = []
    for i, (brand, sku, ep, group, identities) in enumerate(catalog['models']):
        if not model or model.casefold() != sku.casefold() or (vendor and vendor.casefold() != brand.casefold()):
            continue
        if port is None or ep != port:
            warnings.add('endpoint')
            continue
        if model_id and identities:
            hits = [fp for fp in identities if fp[0] == model_id and (not fp[1] or fp[1] == maker)]
            if not hits:
                warnings.add('identity')
                continue
            if not any(not fp[2] or fp[2] == firmware for fp in hits):
                warnings.add('firmware')
                continue
        candidates.append(i)
    if candidates:
        warnings.discard('endpoint')
    if len(candidates) > 1:
        warnings.add('ambiguous')
    index = candidates[0] if len(candidates) == 1 else None
    local = live.get(port, [])
    if live and not local:
        warnings.add('endpoint')
    fallback = catalog['groups'][catalog['models'][index][3]] if index is not None else []
    if local and fallback and local != fallback:
        warnings.add('catalog')
    features = local or fallback
    return dict(ha=ha, vendor=vendor, model=model, firmware=firmware, endpoint=port,
                source='bridge' if local else 'suggestion' if fallback else 'ha',
                features=features, index=index,
                conflicts=sorted(warnings.union(conflicts(ha, features))))


async def library_snapshot(hass, ids, entities, devices, read_bridge):
    from .const import DOMAIN
    from .light_capabilities import describe_light
    from .z2m_input import ieee_from_device, bridge_devices_by_ieee
    cache = hass.data.setdefault(DOMAIN, {})
    if '_light_catalog' not in cache:
        try:
            cache['_light_catalog'] = await hass.async_add_executor_job(_snapshot_catalog)
        except (ValueError, OSError, TypeError, RecursionError):
            cache['_light_catalog'] = dict(groups=[], models=[], summaries=[], digests=[], converter_version='')
    catalog = cache['_light_catalog']
    requested = {eid: entities.async_get(eid) for eid in ids}
    if any(getattr(e, 'platform', None) == DOMAIN for e in requested.values()):
        raise ValueError('Select physical light outputs')
    records = {}
    for eid, entry in requested.items():
        device = devices.async_get(entry.device_id) if entry and entry.device_id else None
        addr = ieee_from_device(device) if device and entry.platform == 'mqtt' else None
        records[eid] = (device, addr)
    bridge = {}
    if any(addr for _, addr in records.values()):
        try:
            bridge = bridge_devices_by_ieee(await read_bridge(hass))
        except (RuntimeError, ValueError, TypeError, ImportError):
            pass
    installed = {}
    for eid, (device, addr) in records.items():
        entry = requested[eid]
        port = None
        if addr:
            uid = text(entry.unique_id)
            m = re.fullmatch(re.escape(addr) + r'_light(?:_([A-Za-z0-9_-]+))?_zigbee2mqtt', uid)
            if m:
                port = m[1] or ''
        ha = describe_light(hass.states.get(eid))
        vendor = text(getattr(device, 'manufacturer', None))
        model = text(getattr(device, 'model_id', None)) or text(getattr(device, 'model', None))
        firmware = text(getattr(device, 'sw_version', None))
        installed[eid] = match(catalog, ha, vendor, model, firmware, port,
                               bridge.get(addr) if port is not None else None)
    return dict(installed=installed, version=catalog['converter_version'], groups=catalog['groups'],
                digests=catalog['digests'], models=catalog['summaries'])
