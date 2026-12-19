"""Portable, validated catalog of reviewed switch observations (no HA dependencies)."""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re

from .logic import action_intent
from .discovery import gesture_source_key

CATALOG_PATH = Path(__file__).with_name('switch_catalog.json')
MAX_BYTES = 4 * 1024 * 1024
MAX_EXPORT_BYTES = 32 * 1024 * 1024
MAX_CATALOG_PROFILES = 500
MAX_REPORTS = 20
KINDS = ('mqtt_device', 'z2m_action', 'tasmota_action', 'event', 'entity')
EDGES = ('on', 'off', 'both')
MODE_KEYS = ('operation_mode', 'detach_relay', 'external_trigger_mode', 'switch_type', 'tasmota_config')
GESTURE_TOKENS = {'on', 'off', 'toggle', 'single', 'click', 'double', 'dbl', '2click', 'triple',
                  'long', 'hold', 'release', 'stop', 'open', 'close', 'longpress', 'longpressstart'}
MODE_VALUES = {'decoupled', 'coupled', 'control_relay', 'detach', 'detached', 'enabled', 'disabled',
               'on', 'off', 'toggle', 'momentary', 'edge', 'pulse', 'state', 'rocker', 'follow'}
DEVICE_FIELDS = ('manufacturer', 'model', 'model_id', 'hardware', 'firmware', 'integrations')
COUNT_FIELDS = ('test_count', 'no_event_tests', 'native_observed_tests', 'software_candidate_tests')
REPORT_FIELDS = ('source', *COUNT_FIELDS, 'recent_test_count', 'timing_settings',
                 'pair_gap_range_ms', 'possible_momentary_edges', 'configured_press_edges',
                 'transports', 'standard_action_patterns', 'observed_modes')


def fingerprint_key(fingerprint):
    return tuple(str(fingerprint.get(k, '')).casefold() for k in DEVICE_FIELDS[:-1]) + (
        tuple(fingerprint.get('integrations', [])),)


def standard_pattern(action):
    if action.lower() in ('multi_press_1', 'multi_press_2', 'initial_press', 'switch_latched'):
        return action.lower()
    tokens = re.split(r'[_-]', action.lower())
    if not 1 <= len(tokens) <= 4 or not set(tokens) & GESTURE_TOKENS:
        return None
    if all(t in GESTURE_TOKENS or re.fullmatch(r'(?:l|s|button|channel)?(?:[1-9]|[12][0-9]|3[0-2])', t)
           or t in ('button', 'channel', 'left', 'right', 'top', 'bottom') for t in tokens):
        return '_'.join(tokens)
    return None


def _require(condition, label):
    if not condition:
        raise ValueError(f'Invalid switch catalog field: {label}')


def _fields(obj, keys, label):
    _require(isinstance(obj, dict) and set(obj) == set(keys), label)


def _integer(value, low, high, label):
    _require(type(value) is int and low <= value <= high, label)


def _list(value, size, label):
    _require(isinstance(value, list) and len(value) <= size, label)


def _enum_list(value, choices, size, label):
    _list(value, size, label)
    _require(all(isinstance(v, str) and v in choices for v in value), label)
    _require(len(value) == len(set(value)), label)


def _patterns(value):
    _list(value, 32, 'standard_action_patterns')
    _require(all(isinstance(v, str) and v and standard_pattern(v) == v for v in value),
             'standard_action_patterns')
    _require(len(value) == len(set(value)), 'standard_action_patterns')


def _modes(value):
    _require(isinstance(value, dict) and set(value) <= set(MODE_KEYS), 'observed_modes')
    for key,modes in value.items():
        if key=='tasmota_config':
            _require(isinstance(modes,list) and 1<=len(modes)<=200
                     and all(isinstance(m,str) and re.fullmatch(r'[0-9a-f]{64}',m) for m in modes)
                     and len(set(modes))==len(modes), 'tasmota configuration signature')
        else:
            _enum_list(modes, MODE_VALUES, len(MODE_VALUES), 'observed_modes')


def _device(value):
    _fields(value, DEVICE_FIELDS, 'device')
    for k in DEVICE_FIELDS[:-1]:
        v = value[k]
        _require(isinstance(v, str) and len(v) <= 120 and v == ' '.join(v.split())
                 and all(c.isprintable() for c in v), k)
    _require(bool(value['manufacturer']) and bool(value['model']), 'product identity')
    integrations = value['integrations']
    _list(integrations, 12, 'integrations')
    _require(all(isinstance(v, str) and re.fullmatch(r'[a-z0-9_]{1,60}', v)
                 for v in integrations), 'integrations')
    _require(integrations == sorted(set(integrations)), 'integrations')


def _counts(value):
    _integer(value['test_count'], 1, 1_000_000, 'test_count')
    for k in COUNT_FIELDS[1:]:
        _integer(value[k], 0, value['test_count'], k)
    _require(value['native_observed_tests'] <= value['test_count'] - value['no_event_tests']
             and value['software_candidate_tests'] <= value['test_count'] - value['no_event_tests'],
             'event counters')


def _timing(window, gap):
    _integer(window, 300, 1500, 'window_ms')
    _integer(gap, 0, 200, 'gap_ms')


def _source(value):
    _require(isinstance(value, str) and bool(re.fullmatch(r'(?:issue|lab|review)-[1-9][0-9]{0,8}', value)),
             'source (use issue-N, lab-N or review-N without personal information)')


def _report(value):
    _fields(value, REPORT_FIELDS, 'report')
    _source(value['source'])
    _counts(value)
    _integer(value['recent_test_count'], 0, min(12, value['test_count']), 'recent_test_count')
    _list(value['timing_settings'], 12, 'timing_settings')
    settings = set()
    for setting in value['timing_settings']:
        _fields(setting, ('window_ms', 'gap_ms'), 'timing_setting')
        _timing(setting['window_ms'], setting['gap_ms'])
        pair = (setting['window_ms'], setting['gap_ms'])
        _require(pair not in settings, 'duplicate timing_setting')
        settings.add(pair)
    _require(len(settings) <= value['recent_test_count'], 'timing settings exceed recent tests')
    range_ms = value['pair_gap_range_ms']
    if range_ms is not None:
        _require(isinstance(range_ms, list) and len(range_ms) == 2, 'pair_gap_range_ms')
        for n in range_ms:
            _integer(n, 0, 1500, 'pair_gap_range_ms')
        _require(range_ms[0] <= range_ms[1] and bool(settings)
                 and range_ms[1] <= max(w for w, _ in settings), 'pair_gap_range_ms')
    _require(not settings or value['software_candidate_tests'] > 0, 'software timing without observation')
    _enum_list(value['possible_momentary_edges'], ('on', 'off'), 2, 'possible_momentary_edges')
    _enum_list(value['configured_press_edges'], EDGES, 3, 'configured_press_edges')
    _enum_list(value['transports'], KINDS, len(KINDS), 'transports')
    _patterns(value['standard_action_patterns'])
    _modes(value['observed_modes'])


FIELDS = {'device', 'kind', 'actions', 'button', 'domain', 'edge', 'gesture', 'window_ms',
          'gap_ms', 'modes', 'origin', 'entity_marker'}
# The event and state entity must be independently identifiable on a new unit.
# Never infer a relay output as a switch input.
DOMAINS = ('event', 'binary_sensor', 'input_boolean')
GESTURES = ('single', 'native', 'software')


def validate_preset(preset):
    _require(isinstance(preset, dict) and set(preset) in (FIELDS,FIELDS|{'variant'}), 'preset')
    variant=preset.get('variant')
    if 'variant' in preset:
        _require(preset['origin']=='manual' and isinstance(variant,dict) and set(variant)=={'id','base_id','name'}, 'local recipe variant')
        _require(all(isinstance(variant[k],str) and re.fullmatch(r'[0-9a-f]{20}',variant[k]) for k in ('id','base_id')), 'variant identity')
        _require(isinstance(variant['name'],str) and 1<=len(variant['name'])<=80 and variant['name']==' '.join(variant['name'].split()), 'variant name')
    _device(preset['device'])
    _require(bool(preset['device']['integrations']), 'preset integration')
    kind = preset['kind']
    _require(kind in KINDS and preset['origin'] in ('learned', 'manual', 'community'), 'preset origin/transport')
    _require(preset['gesture'] in GESTURES, 'preset gesture')
    _timing(preset['window_ms'], preset['gap_ms'])
    _modes(preset['modes'])
    if 'tasmota_config' in preset['modes']:
        _require('tasmota' in preset['device']['integrations'] and len(preset['modes']['tasmota_config'])==1,
                 'preset tasmota configuration')
    if kind=='tasmota_action':
        _require('tasmota' in preset['device']['integrations'] and 'tasmota_config' in preset['modes'] and (preset['origin']!='manual' or variant), 'Tasmota dimmer recipe requires observed configuration')
    actions = preset['actions']
    _require(isinstance(actions, list) and len(actions) <= 16
             and all(isinstance(a, str) and a and standard_pattern(a) is not None for a in actions), 'preset actions')
    _require(len(actions) == len(set(actions)), 'duplicate preset actions')
    if kind=='tasmota_action':
        _require(all(re.fullmatch(r'(?:toggle|double)_l[1-8]',a) for a in actions), 'Tasmota dimmer action')
    marker = preset['entity_marker']
    _require(isinstance(marker, str) and (not marker or re.fullmatch(r'(?:button|switch|input)_[1-8]|left|right|top|bottom', marker)), 'preset entity marker')
    _require(not marker or kind in ('event','entity'), 'entity marker transport')
    button = preset['button']
    _require(isinstance(button, str) and (not button or re.fullmatch(r'(?:[1-9]|[12][0-9]|3[0-2]|left|right|top|bottom)', button)), 'preset button')
    if kind == 'entity':
        _require(preset['domain'] in ('binary_sensor', 'input_boolean') and preset['edge'] in EDGES
                 and not actions and not button and preset['gesture'] != 'native', 'state preset')
    else:
        _require(bool(actions) and preset['edge'] is None, 'action preset')
        _require(any(action_intent(a) in ('on', 'off', 'toggle') for a in actions), 'ordinary action')
        _require(preset['gesture'] != 'native' or any(action_intent(a) == 'double' for a in actions), 'native action')
        _require((kind == 'event' and preset['domain'] == 'event') or
                 (kind in ('mqtt_device', 'z2m_action', 'tasmota_action') and not preset['domain'] and not button), 'preset selector')
        _require(all(action_intent(a) in ('on', 'off', 'toggle', 'double') for a in actions), 'supported preset actions')
        # For wildcard button selection, the runtime's identity is per button.
        # Otherwise all selected actions must be in the same gesture family.
        dummy = [{'kind': kind, 'device_id':'x', 'topic':'x', 'entity_id':'event.x',
                  'subtype': a, 'event_type': a, 'button': button} for a in actions]
        _require(len({gesture_source_key(s) for s in dummy}) == 1, 'mixed preset channels')
    return preset


def preset_key(preset):
    """Stable selector identity, excluding observations and timing."""
    kind = preset['kind']
    dummy = {'kind':kind, 'device_id':'x', 'topic':'x', 'entity_id': 'event.x',
             'subtype':preset['actions'][0] if preset['actions'] else '',
             'event_type':preset['actions'][0] if preset['actions'] else '', 'button':preset['button']}
    key = [fingerprint_key(preset['device']), kind, preset['domain'], preset['entity_marker'], gesture_source_key(dummy), preset['modes'], preset['origin']]
    if preset.get('variant'):
        key.append(preset['variant']['id'])
    return sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:20]



def validate_catalog(catalog):
    _require(isinstance(catalog,dict) and set(catalog) in ({'schema_version','profiles'},{'schema_version','profiles','presets'}), 'catalog')
    _integer(catalog['schema_version'], 1, 1, 'schema_version')
    _list(catalog['profiles'], MAX_CATALOG_PROFILES, 'profiles')
    keys = set()
    for profile in catalog['profiles']:
        _fields(profile, ('device', 'reports'), 'profile')
        _device(profile['device'])
        key = fingerprint_key(profile['device'])
        _require(key not in keys, 'duplicate fingerprint')
        keys.add(key)
        _list(profile['reports'], MAX_REPORTS, 'reports')
        _require(bool(profile['reports']), 'empty reports')
        sources = set()
        for report in profile['reports']:
            _report(report)
            _require(report['source'] not in sources, 'duplicate report source')
            sources.add(report['source'])
    recipes = catalog.get('presets', [])
    _list(recipes, 400, 'catalog presets')
    recipe_keys = set()
    for entry in recipes:
        _fields(entry, ('source', 'recipe'), 'catalog preset')
        _source(entry['source'])
        recipe = validate_preset(entry['recipe'])
        _require(recipe['origin'] == 'community', 'reviewed recipe origin')
        report = next((r for p in catalog['profiles'] if fingerprint_key(p['device']) == fingerprint_key(recipe['device'])
                       for r in p['reports'] if r['source'] == entry['source']), None)
        _require(report is not None, 'recipe requires corresponding reviewed report')
        _require(recipe['gesture'] != 'native' or report['native_observed_tests'] > 0, 'native recipe evidence')
        _require(recipe['gesture'] != 'software' or report['software_candidate_tests'] > 0, 'software recipe evidence')
        _require(all(standard_pattern(a) in report['standard_action_patterns'] for a in recipe['actions']),
                 'recipe action missing from reviewed observations')
        key = preset_key(recipe)
        _require(key not in recipe_keys, 'duplicate catalog recipe')
        recipe_keys.add(key)
    return catalog


def add_reviewed_recipe(catalog, recipe, source, *, replace=False):
    result = deepcopy(validate_catalog(catalog))
    validate_preset(recipe)
    _require(recipe['origin'] == 'learned', 'only learned recipes may be contributed')
    _source(source)
    entry = {'source':source, 'recipe':{**deepcopy(recipe), 'origin':'community'}}
    recipes = result.setdefault('presets', [])
    key = preset_key(entry['recipe'])
    existing = next((p for p in recipes if preset_key(p['recipe']) == key), None)
    if existing is not None:
        _require(replace, 'existing recipe requires explicit replacement')
        recipes.remove(existing)
    recipes.append(entry)
    return validate_catalog(result)


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result, 'duplicate JSON key')
        result[key] = value
    return result


def read_json(path, *, max_bytes=MAX_BYTES):
    with Path(path).open('rb') as f:
        data = f.read(max_bytes + 1)
    _require(len(data) <= max_bytes, 'file size')
    return json.loads(data, object_pairs_hook=_unique_pairs)


def read_catalog(path=CATALOG_PATH):
    return validate_catalog(read_json(path))


def build_reviewed_report(profile, source):
    """Derive a minimized summary from one selected local export profile."""
    _fields(profile, ('device', *COUNT_FIELDS, 'recent_tests'), 'export profile')
    _device(profile['device'])
    _counts(profile)
    _source(source)
    recent = profile['recent_tests']
    _list(recent, min(profile['test_count'], 12), 'recent_tests')
    settings, gaps, possible, configured, transports, patterns, modes = set(), [], set(), set(), set(), set(), {}
    recent_empty = recent_native = recent_software = 0
    for test in recent:
        _fields(test, ('test', 'events_observed', 'window_ms', 'gap_ms', 'entity_behavior',
                       'observed_modes', 'possible_momentary_edges', 'observations'), 'test')
        _require(test['test'] in ('learning', 'double_tap') and test['entity_behavior'] in ('toggle', 'follow'), 'test')
        _integer(test['events_observed'], 0, 300, 'events_observed')
        _timing(test['window_ms'], test['gap_ms'])
        _modes(test['observed_modes'])
        _enum_list(test['possible_momentary_edges'], ('on', 'off'), 2, 'possible_momentary_edges')
        possible.update(test['possible_momentary_edges'])
        for key, values in test['observed_modes'].items():
            modes.setdefault(key, set()).update(values)
        _list(test['observations'], 24, 'observations')
        recent_empty += not test['events_observed']
        _require(bool(test['events_observed']) or not test['observations'], 'observations without events')
        native = software = False
        for row in test['observations']:
            _fields(row, ('transport', 'press_edge', 'edge_configured', 'endpoints_observed',
                          'native_events', 'software_pairs', 'ignored_edges_or_duplicates',
                          'actions', 'standard_action_patterns', 'pair_gaps_ms'), 'observation')
            _require(row['transport'] in KINDS and (row['press_edge'] is None or row['press_edge'] in EDGES)
                     and type(row['edge_configured']) is bool, 'transport/edge')
            for k in ('endpoints_observed', 'native_events', 'software_pairs', 'ignored_edges_or_duplicates'):
                _integer(row[k], 0, test['events_observed'], k)
            _enum_list(row['actions'], ('on', 'off', 'toggle', 'double', 'release', 'long', 'other'), 7, 'actions')
            _patterns(row['standard_action_patterns'])
            _list(row['pair_gaps_ms'], 12, 'pair_gaps_ms')
            _require(len(row['pair_gaps_ms']) <= row['software_pairs'], 'pair_gaps_ms')
            for gap in row['pair_gaps_ms']:
                _integer(gap, 0, test['window_ms'], 'pair_gaps_ms')
            transports.add(row['transport'])
            patterns.update(row['standard_action_patterns'])
            if row['edge_configured'] and row['press_edge']:
                configured.add(row['press_edge'])
            native |= bool(row['native_events'])
            software |= bool(row['software_pairs'])
            gaps.extend(row['pair_gaps_ms'])
        recent_native += native
        recent_software += software
        if software:
            settings.add((test['window_ms'], test['gap_ms']))
    _require(recent_empty <= profile['no_event_tests'] and recent_native <= profile['native_observed_tests']
             and recent_software <= profile['software_candidate_tests'], 'recent test counters')
    report = {'source': source, **{k: profile[k] for k in COUNT_FIELDS}, 'recent_test_count': len(recent),
              'timing_settings': [{'window_ms': w, 'gap_ms': g} for w, g in sorted(settings)],
              'pair_gap_range_ms': [min(gaps), max(gaps)] if gaps else None,
              'possible_momentary_edges': sorted(possible), 'configured_press_edges': sorted(configured),
              'transports': sorted(transports), 'standard_action_patterns': sorted(patterns)[:32],
              'observed_modes': {k: sorted(v) for k, v in modes.items()}}
    _report(report)
    return report


def add_reviewed_profile(catalog, profile, source, *, replace=False):
    """One review ID per fingerprint; updates replace, never sum, earlier snapshots."""
    result = deepcopy(validate_catalog(catalog))
    report = build_reviewed_report(profile, source)
    key = fingerprint_key(profile['device'])
    target = next((p for p in result['profiles'] if fingerprint_key(p['device']) == key), None)
    if target is None:
        target = {'device': deepcopy(profile['device']), 'reports': []}
        result['profiles'].append(target)
    existing = next((r for r in target['reports'] if r['source'] == source), None)
    if existing is not None:
        if not replace:
            raise ValueError('This review source already exists for the device profile; use --replace to update it.')
        target['reports'].remove(existing)
    target['reports'].append(report)
    target['reports'].sort(key=lambda r: r['source'])
    result['profiles'].sort(key=lambda p: fingerprint_key(p['device']))
    return validate_catalog(result)


def community_summary(catalog, fingerprint):
    if not fingerprint:
        return None
    matched = next((p for p in catalog['profiles']
                    if fingerprint_key(p['device']) == fingerprint_key(fingerprint)), None)
    if not matched:
        return None
    # Reports are submitted snapshots, not independent hardware samples. Never sum their test counts.
    reports = matched['reports']
    settings = sorted({(s['window_ms'], s['gap_ms']) for r in reports for s in r['timing_settings']})
    intervals = [v for r in reports for v in (r['pair_gap_range_ms'] or [])]
    modes = {}
    for r in reports:
        for k, values in r['observed_modes'].items():
            modes.setdefault(k, set()).update(values)
    return {'device': deepcopy(matched['device']), 'report_count': len(reports),
            'native_observed_reports': sum(r['native_observed_tests'] > 0 for r in reports),
            'software_candidate_reports': sum(r['software_candidate_tests'] > 0 for r in reports),
            'timing_settings': [{'window_ms': w, 'gap_ms': g} for w, g in settings[:12]],
            'timing_settings_count': len(settings),
            'pair_gap_range_ms': [min(intervals), max(intervals)] if intervals else None,
            'possible_momentary_edges': sorted({e for r in reports for e in r['possible_momentary_edges']}),
            'standard_action_patterns': sorted({a for r in reports for a in r['standard_action_patterns']})[:32],
            'observed_modes': {k: sorted(v) for k, v in modes.items()},
            'source_ids': [r['source'] for r in reports]}


if __name__ == '__main__':
    print(f"Validated {len(read_catalog()['profiles'])} reviewed switch profiles.")
