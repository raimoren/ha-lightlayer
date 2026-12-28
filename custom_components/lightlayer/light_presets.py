"""Portable light settings. Hardware ownership and executable actions stay local."""
from copy import deepcopy
import re
from uuid import uuid4

from .const import DEFAULTS
from .shared_model import PROFILE_FIELDS, assign_shared_profile

FIELDS = (*PROFILE_FIELDS, 'schedule_periods', 'lux_control', 'schedule_season', 'schedule_colors', 'schedule_interpolation', 'set_color_temperature',
          'lighting_type', 'entity_behavior', 'default_when_enabled', 'debounce_ms',
          'double_press_window_ms', 'double_press_debounce_ms', 'startup_ignore_seconds',
          'min_brightness', 'fade_start_delay_ms', 'startup_policy', 'external_policy',
          'external_on', 'external_off', 'external_brightness', 'external_temperature',
          'external_notify', 'external_limit', 'external_window', 'hide_managed_lights',
          'hide_managed_relays', 'relay_on_settle_ms', 'relay_delay_ms', 'keep_relay_power',
          'power_ready_timeout', 'native_group_commands', 'adaptive_profile_spacing',
          'verify_outputs', 'verify_attempts', 'verify_timeout', 'verify_brightness_tolerance',
          'verify_kelvin_tolerance', 'scheme_resume', 'scheme_hold_minutes')
MOTION = ('motion_mode', 'motion_timeout', 'motion_on_brightness', 'motion_on_transition',
          'motion_adaptive', 'motion_on_limit', 'motion_max_timeout', 'manual_hold_minutes')


def scheme(zone, profiles):
    return next((p['id'] for p in profiles if zone['key'] in p['targets']), '')


def movement(zone):
    return next((b for b in zone.get('behaviors', []) if b.get('type') == 'motion'), None)


def capture(zone, profiles):
    motion = movement(zone)
    return dict(settings={key: deepcopy(zone.get(key, DEFAULTS[key])) for key in FIELDS},
                scheme_id=scheme(zone, profiles),
                motion={k: motion.get(k, DEFAULTS[k]) for k in MOTION} if motion else {})


def validate_library(rows, profiles, normalize):
    if not isinstance(rows, list) or len(rows) > 40:
        raise ValueError('Use up to 40 light presets')
    names, ids = set(), set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != {'id','name','settings','scheme_id','motion'}:
            raise ValueError('Invalid light preset')
        key, name, settings, motion = row['id'], row['name'], row['settings'], row['motion']
        if not isinstance(key, str) or not re.fullmatch('[a-f0-9]{32}',key) or key in ids:
            raise ValueError('Invalid light preset ID')
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 60 or name.casefold() in names:
            raise ValueError('Give every light preset a distinct name')
        if row['scheme_id'] not in ['', *(p['id'] for p in profiles)]:
            raise ValueError('Lighting scheme used by a light preset is missing')
        if not isinstance(settings,dict) or set(settings)!=set(FIELDS) or not isinstance(motion,dict) or (motion and set(motion)!=set(MOTION)):
            raise ValueError('Invalid light preset settings')
        kind = settings['lighting_type']
        sample = dict(settings, name=name, lights=[] if kind=='SMART_RELAY_NORMAL_LIGHT' else ['light.sample'],
                      relay_outputs=['switch.sample'] if kind in ('SMART_RELAY_SMART_LIGHT','SMART_RELAY_NORMAL_LIGHT') else [],
                      behaviors=[dict(motion, type='motion',name='Motion',motion_entity='binary_sensor.sample')] if motion else [])
        normalize(sample,'sample')
        names.add(name.casefold())
        ids.add(key)
    return ids


def propose(data, source_key, name, preset_id, normalize):
    zones = deepcopy(data.get('managed_lights', []))
    profiles = deepcopy(data.get('lighting_schemes', []))
    rows = deepcopy(data.get('light_presets', []))
    source = next((z for z in zones if z['key']==source_key), None)
    if not source:
        raise ValueError('Select a saved light')
    previous = next((p for p in rows if p['id']==preset_id), None)
    if preset_id and (not previous or source.get('light_preset_id') != preset_id):
        raise ValueError('Light preset changed')
    row = dict(id=preset_id or uuid4().hex, name=previous['name'] if previous else name.strip(),
               **capture(source, profiles))
    changes = []
    if not previous:
        rows.append(row)
        source['light_preset_id'] = row['id']
        changes.append(dict(name=source['name'], fields=['light_preset_id']))
    else:
        rows[rows.index(previous)] = row
        for change in _propagate(zones, profiles, previous, row, normalize, source_key):
            fields = [item['field'] for item in change['details'] if not item['override']]
            if fields:
                changes.append(dict(name=change['name'], fields=fields))
    validate_library(rows,profiles,normalize)
    return dict(managed_lights=zones, lighting_schemes=profiles, light_presets=rows), changes


def validate_rooms(rows, profiles, presets):
    """Room defaults never contain device bindings or executable actions."""
    if not isinstance(rows, list) or len(rows) > 256:
        raise ValueError('Invalid room defaults')
    rooms = set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != {'area_id', 'scheme_id', 'preset_id', 'motion'}:
            raise ValueError('Invalid room settings')
        room = row['area_id']
        if not isinstance(room, str) or not room or room in rooms:
            raise ValueError('Choose a distinct room')
        rooms.add(room)
        if row['scheme_id'] not in ['', *(p['id'] for p in profiles)]:
            raise ValueError('Lighting scheme is used by room defaults')
        if row['preset_id'] not in ['', *(p['id'] for p in presets)]:
            raise ValueError('Light preset is used by room defaults')
        motion = row['motion']
        limits = {'motion_timeout': 7200, 'motion_on_brightness': 100, 'manual_hold_minutes': 1440}
        if not isinstance(motion, dict) or any(
                k not in limits or type(v) is not int or not 0 <= v <= limits[k]
                for k, v in motion.items()):
            raise ValueError('Invalid room motion settings')
    return rooms


# Direct changes use an allowlist. Device identifiers, wiring and custom schedules
# remain in the full editor and cannot be introduced through this endpoint.
EDITABLE = frozenset({
    'day_brightness', 'evening_brightness', 'night_brightness',
    'day_kelvin', 'evening_kelvin', 'night_kelvin',
    'day_start', 'evening_start', 'night_start', 'fade_in', 'fade_out',
    'fade_strategy', 'delay_ms', 'profile_apply_mode', 'reverse_off',
    'min_brightness', 'set_color_temperature', 'scheme_resume', 'scheme_hold_minutes',
    'debounce_ms', 'double_press_window_ms', 'double_press_debounce_ms',
    'startup_ignore_seconds', 'startup_policy', 'fade_start_delay_ms',
    'external_policy', 'external_notify', 'external_limit', 'external_window',
    'verify_outputs', 'verify_attempts', 'verify_timeout',
    'verify_brightness_tolerance', 'verify_kelvin_tolerance',
})


def edit_preset(data, preset_id, patch, normalize):
    """Build a review from a fresh controller snapshot without a sample light."""
    rows = deepcopy(data.get('light_presets', []))
    zones = deepcopy(data.get('managed_lights', []))
    profiles = deepcopy(data.get('lighting_schemes', []))
    previous = next((p for p in rows if p['id'] == preset_id), None)
    if preset_id and not previous:
        raise ValueError('Light preset changed')
    if set(patch) != {'name','settings','scheme_id','motion'} or not isinstance(patch['name'], str):
        raise ValueError('Invalid light preset')
    settings, motion = patch['settings'], patch['motion']
    if (not isinstance(settings, dict) or set(settings) - EDITABLE
            or not isinstance(motion, dict) or set(motion) - set(MOTION)):
        raise ValueError('Only portable settings can be edited')
    row = deepcopy(previous) if previous else dict(id=uuid4().hex, **capture({}, []))
    row.update(name=patch['name'].strip(), scheme_id=patch['scheme_id'])
    row['settings'].update(settings)
    if motion:
        row['motion'] = {**{k:DEFAULTS[k] for k in MOTION}, **row['motion'], **motion}
    if previous:
        rows[rows.index(previous)] = row
    else:
        rows.append(row)
    validate_library(rows, profiles, normalize)
    changes = _propagate(zones, profiles, previous, row, normalize) if previous else []
    return dict(managed_lights=zones, lighting_schemes=profiles, light_presets=rows), changes


def _propagate(zones, profiles, previous, row, normalize, source_key=None):
    """Update only inherited values. Return field-level decisions for review."""
    changes = []
    for index, zone in enumerate(zones):
        if zone.get('light_preset_id') != row['id'] or zone['key'] == source_key:
            continue
        details = []
        for group, target in [('settings',zone), ('motion',movement(zone))]:
            if not target:
                continue
            for key, new in row[group].items():
                if key in ('schedule_sensor', 'lux_control') or (
                        key in ('schedule_low', 'schedule_high') and
                        any(isinstance(v, str) for v in (previous[group].get(key), new, target.get(key)))):
                    continue
                old = previous[group].get(key, DEFAULTS[key])
                if old == new:
                    continue
                actual = target.get(key, DEFAULTS[key])
                inherit = actual == old
                details.append(dict(field=key, before=actual, after=new if inherit else actual,
                                    override=not inherit))
                if inherit:
                    target[key] = deepcopy(new)
        if row['scheme_id'] != previous['scheme_id']:
            actual = scheme(zone,profiles)
            inherit = actual == previous['scheme_id']
            details.append(dict(field='scheme_id', before=actual,
                                after=row['scheme_id'] if inherit else actual, override=not inherit))
            if inherit:
                profiles[:] = assign_shared_profile(profiles,zone['key'],row['scheme_id'])
        if any(not item['override'] for item in details):
            zones[index] = normalize(zone,zone['key'])
        changes.append(dict(name=zone['name'],key=zone['key'],details=details))
    return changes
