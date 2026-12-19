"""Local, bounded model-level switch observations; never dispatch or learn inputs."""
from __future__ import annotations

import asyncio
from copy import deepcopy
import logging
import re

from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .logic import action_intent
from .switch_catalog import (KINDS, EDGES, MODE_KEYS, GESTURE_TOKENS, MODE_VALUES,
                             fingerprint_key as _key, standard_pattern as _standard_pattern,
                             read_catalog)

_LOGGER = logging.getLogger(__name__)
LIBRARY_KEY = '__switch_library'
STORAGE_KEY = f'{DOMAIN}.switch_library'
MAX_PROFILES = 200
MAX_RECENT_TESTS = 12


def _metadata(value):
    # Product registry metadata only, not device names, serials or identifiers.
    return ' '.join(value.split())[:120] if isinstance(value, str) else ''


def device_fingerprint(device, entities):
    """Match exact reported product/firmware and integration combination."""
    manufacturer = _metadata(getattr(device, 'manufacturer', None))
    model = _metadata(getattr(device, 'model', None))
    if not manufacturer or not model:
        return None
    platforms = sorted({p.lower() for e in entities if isinstance(p := getattr(e, 'platform', None), str)
                        and re.fullmatch(r'[a-zA-Z0-9_]{1,60}', p)})[:12]
    return {'manufacturer': manufacturer, 'model': model,
            'model_id': _metadata(getattr(device, 'model_id', None)),
            'hardware': _metadata(getattr(device, 'hw_version', None)),
            'firmware': _metadata(getattr(device, 'sw_version', None)),
            'integrations': platforms}


def _observed_action(action):
    tokens = re.split(r'[_-]', action.lower())
    if not set(tokens) & GESTURE_TOKENS and action.lower() not in ('multi_press_1', 'multi_press_2', 'initial_press', 'switch_latched'):
        return 'other'
    # Never retain custom event labels, channel names or raw MQTT actions.
    return action_intent(action)


def observed_modes(settings):
    # Retain only known mode categories and enumeration values, not entity names.
    result = {}
    for key, value in settings.items():
        if key=='tasmota_config':
            if isinstance(value,str) and re.fullmatch(r'[0-9a-f]{64}',value):
                result[key]={value}
            continue
        if isinstance(value, str) and value.lower() in MODE_VALUES:
            for field in MODE_KEYS:
                if field!='tasmota_config' and field in key:
                    result.setdefault(field, set()).add(value.lower())
    return {k: sorted(v) for k, v in result.items()}


def summarize_test(report, sample_count, test_only, calibration, modes=None):
    """Strip all source identifiers, action strings and absolute event times."""
    groups = {}
    for row in report.get('rows', []):
        kind = row.get('input', {}).get('kind')
        if kind not in KINDS:
            continue
        edge = row.get('edge') if row.get('edge') in EDGES else None
        known = bool(row.get('edge_known'))
        g = groups.setdefault((kind, edge, known), {'transport': kind, 'press_edge': edge,
            'edge_configured': known, 'endpoints_observed': 0, 'native_events': 0,
            'software_pairs': 0, 'ignored_edges_or_duplicates': 0, 'actions': set(), 'standard_action_patterns': set(), 'pair_gaps_ms': []})
        g['endpoints_observed'] += 1
        g['native_events'] += row['native_count']
        g['software_pairs'] += row['software_count']
        g['ignored_edges_or_duplicates'] += row['ignored_count']
        g['actions'].update(_observed_action(a) for a in row.get('actions', []))
        g['actions'].update(_observed_action(a) for a in row.get('native_actions', []))
        g['standard_action_patterns'].update(pattern for a in
            [*row.get('actions', []), *row.get('native_actions', [])] if (pattern := _standard_pattern(a)))
        g['pair_gaps_ms'].extend(row.get('gaps_ms', []))
    rows = []
    for g in groups.values():
        g['actions'] = sorted(g['actions'])
        g['standard_action_patterns'] = sorted(g['standard_action_patterns'])[:32]
        g['pair_gaps_ms'] = g['pair_gaps_ms'][-12:]
        rows.append(g)
    return {'test': 'double_tap' if test_only else 'learning', 'events_observed': sample_count,
            'window_ms': report['window_ms'], 'gap_ms': report['gap_ms'],
            'entity_behavior': report.get('entity_behavior', 'toggle'), 'observed_modes': modes or {},
            'possible_momentary_edges': sorted({r['suggested_press_edge'] for r in calibration
                                               if r.get('suggested_press_edge') in ('on', 'off')}),
            'observations': rows}


class SwitchLibrary:
    """One local store per HA installation; save completed tests atomically."""
    def __init__(self, hass):
        self.store = Store(hass, 1, STORAGE_KEY, private=True, atomic_writes=True)
        self.lock = asyncio.Lock()

    async def _load(self):
        data = await self.store.async_load() or {}
        return deepcopy(data.get('profiles', []))[-MAX_PROFILES:]

    async def snapshot(self):
        async with self.lock:
            try:
                return {'schema_version': 1, 'profiles': await self._load(), 'available': True}
            except Exception:
                _LOGGER.warning('Unable to read LightLayer switch library', exc_info=True)
                return {'schema_version': 1, 'profiles': [], 'available': False}

    async def record(self, fingerprint, report, sample_count, test_only, calibration, modes=None):
        if not fingerprint:
            return None
        evidence = summarize_test(report, sample_count, test_only, calibration, modes)
        async with self.lock:
            try:
                profiles = await self._load()
                profile = next((p for p in profiles if _key(p['device']) == _key(fingerprint)), None)
                if profile:
                    profiles.remove(profile)
                else:
                    profile = {'device': fingerprint, 'test_count': 0, 'no_event_tests': 0,
                               'native_observed_tests': 0, 'software_candidate_tests': 0,
                               'recent_tests': []}
                profile['test_count'] += 1
                profile['no_event_tests'] += not sample_count
                profile['native_observed_tests'] += any(r['native_events'] for r in evidence['observations'])
                profile['software_candidate_tests'] += any(r['software_pairs'] for r in evidence['observations'])
                profile['recent_tests'] = (profile['recent_tests'] + [evidence])[-MAX_RECENT_TESTS:]
                profiles.append(profile)
                await self.store.async_save({'profiles': profiles[-MAX_PROFILES:]})
                return deepcopy(profile)
            except Exception:
                # A diagnostics storage failure must not prevent normal input learning.
                _LOGGER.warning('Unable to save LightLayer switch observation', exc_info=True)
                return None


def profile_summary(profile):
    if profile:
        return {k: deepcopy(profile[k]) for k in ('device', 'test_count', 'no_event_tests',
                'native_observed_tests', 'software_candidate_tests')}
    return None


def find_profile(profiles, fingerprint):
    if fingerprint:
        return next((p for p in profiles if _key(p['device']) == _key(fingerprint)), None)
    return None


def switch_library(hass):
    data = hass.data.setdefault(DOMAIN, {})
    if LIBRARY_KEY not in data:
        data[LIBRARY_KEY] = SwitchLibrary(hass)
    return data[LIBRARY_KEY]


async def community_catalog(hass):
    """Read the bundled catalog once, away from HA's event loop; fail closed."""
    data = hass.data.setdefault(DOMAIN, {})
    key = '__community_switch_catalog'
    if key not in data:
        try:
            catalog = await hass.async_add_executor_job(read_catalog)
            data[key] = {**catalog, 'available': True}
        except Exception:
            _LOGGER.warning('Unable to load bundled LightLayer switch catalog', exc_info=True)
            data[key] = {'schema_version': 1, 'profiles': [], 'available': False}
    return data[key]
