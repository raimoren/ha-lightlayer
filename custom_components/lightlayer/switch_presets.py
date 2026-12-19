"""Portable switch recipes and conservative, phase-based learning."""
from __future__ import annotations

import asyncio
from collections import defaultdict
from copy import deepcopy
import logging
import json
from hashlib import sha256
import re

from homeassistant.helpers.storage import Store
from .const import DOMAIN
from .calibration import double_test_report, input_calibration
from .discovery import gesture_source_key, source_identity
from .logic import action_intent
from .switch_catalog import (KINDS, EDGES, fingerprint_key, validate_preset, preset_key)

_LOGGER = logging.getLogger(__name__)
MAX_PRESETS = 400
STORAGE_KEY = f'{DOMAIN}.switch_presets'
def channel_marker(name):
    if not isinstance(name,str):
        return ''
    normalized = re.sub(r'[ _-]+','_',name.strip().lower())
    if normalized in ('l1','l2','switch_l1','switch_l2'):
        return normalized[-2:]
    return normalized if re.fullmatch(r'(?:button|switch|input)_[1-8]|left|right|top|bottom', normalized) else ''


def _unique_entity(info, kind, domain, marker):
    matches = [s for s in info['sources'] if s['kind'] == kind and
               s.get('entity_id','').split('.')[0] == domain]
    if marker:
        matches = [s for s in matches if info.get('entity_markers',{}).get(s['entity_id']) == marker]
    return matches[0] if len(matches) == 1 else None


def resolve_preset(preset, info):
    """Resolve portable selectors to the selected device, never to the original owner."""
    if not info.get('fingerprint') or fingerprint_key(preset['device']) != fingerprint_key(info['fingerprint']):
        return None
    from .switch_library import observed_modes
    current_modes = observed_modes(info.get('settings', {}))
    if (preset['origin'] != 'manual' or preset.get('variant')) and current_modes != preset['modes']:
        return None
    kind, actions = preset['kind'], preset['actions']
    if kind == 'mqtt_device':
        action_map = {s['subtype']: s for s in info['sources'] if s['kind'] == kind and
                      s.get('device_id') == info.get('id')}
        if not all(a in action_map for a in actions):
            return None
        sources = [dict(action_map[a]) for a in actions]
    elif kind == 'tasmota_action':
        if not (info.get('tasmota_profile') or {}).get('portable'):
            return None
        action_map={s['subtype']:s for s in info['sources'] if s['kind']==kind and s.get('device_id')==info.get('id')}
        if not all(a in action_map for a in actions):
            return None
        sources=[dict(action_map[a]) for a in actions]
    elif kind == 'z2m_action':
        if not info.get('mqtt_topic'):
            return None
        sources = [{'kind':kind, 'topic':info['mqtt_topic'], 'subtype':a} for a in actions]
    else:
        entity = _unique_entity(info, kind, preset['domain'], preset['entity_marker'])
        if not entity:
            return None
        if kind == 'entity':
            sources = [{**entity, 'press_edge':preset['edge']}]
        else:
            advertised = info.get('event_types', {}).get(entity['entity_id'], [])
            if not all(a in advertised for a in actions):
                return None
            if preset['button']:
                # Button-discriminated event sources use a single listener.
                sources = [{**entity, 'event_type':'', 'button':preset['button']}]
            else:
                sources = [{**entity, 'event_type':a} for a in actions]
    return {'id':preset_key(preset), 'preset':deepcopy(preset), 'sources':sources}


def recipe_source_variants(preset, info):
    """Preserve the linked Zigbee transport when the installed converter proves
    the same action tokens belong to the same device. Never guess HA triggers.
    """
    from .switch_library import observed_modes
    fp=info.get('fingerprint')
    if not fp or fingerprint_key(fp)!=fingerprint_key(preset['device']):
        return []
    if (preset['origin']!='manual' or preset.get('variant')) and observed_modes(info.get('settings',{}))!=preset['modes']:
        return []
    kinds=[preset['kind']]
    local=info.get('converter_device') or {}
    if (preset['kind'] in ('mqtt_device','z2m_action') and info.get('mqtt_topic')
            and local.get('action_enum') and set(preset['actions']) <= set(local.get('actions',[]))):
        kinds.append('z2m_action' if preset['kind']=='mqtt_device' else 'mqtt_device')
    variants=[]
    for kind in kinds:
        effective={**preset,'kind':kind}
        resolved=resolve_preset(effective,info)
        if resolved:
            variants.append({'sources':resolved['sources'],'missing':[]})
        elif kind=='mqtt_device':
            advertised={s.get('subtype') for s in info.get('sources',[]) if s['kind']=='mqtt_device' and s.get('device_id')==info.get('id')}
            missing=[a for a in preset['actions'] if a not in advertised]
            if missing:
                variants.append({'sources':[{'kind':kind,'device_id':info['id'],'subtype':a} for a in preset['actions']],
                                 'missing':missing})
    return variants


def recipe_update_for_zone(zone, preset, resolved_sources):
    """Plan a recipe update for an already linked, identical physical endpoint.

    Preserve wiring, outputs, input identities, rule actions/guards/enabled flags,
    and zone-wide timing (which may apply to other switches). Never add a
    behavior or remove a source; a single-only recipe cannot revoke capability.
    """
    if not resolved_sources or (preset.get('kind') == 'entity' or resolved_sources[0]['kind'] == 'entity') and zone.get('entity_behavior') == 'follow':
        return None
    families = {gesture_source_key(source) for source in resolved_sources}
    if len(families) != 1:
        return None
    linked = [source for source in zone.get('sources', []) if gesture_source_key(source) in families]
    if not linked:
        return None
    new = deepcopy(zone)
    summary = {'added': [], 'input_updates': 0, 'rules': []}
    by_id = {source_identity(source): source for source in new.get('sources', [])}
    mode = preset['gesture']
    for source in resolved_sources:
        identity = source_identity(source)
        if identity not in by_id:
            candidate = {**source, 'preferred_double': mode}
            new['sources'].append(candidate)
            by_id[identity] = candidate
            summary['added'].append(source.get('subtype') or source.get('event_type') or source.get('entity_id') or source['kind'])
        else:
            current = by_id[identity]
            before = deepcopy(current)
            if source['kind'] == 'entity' and source.get('press_edge'):
                current['press_edge'] = source['press_edge']
            if mode != 'single':
                current['preferred_double'] = mode
            if current != before:
                summary['input_updates'] += 1
    if mode in ('native', 'software'):
        linked_ids = {source_identity(source) for source in linked}
        target = 'double_native' if mode == 'native' else 'double_software'
        for rule in new.get('rules', []):
            trigger = rule.get('trigger', {})
            old = trigger.get('gesture')
            if (trigger.get('type') == 'input' and trigger.get('source') in linked_ids
                    and old in ('double', 'double_auto', 'double_native', 'double_software')
                    and old != target):
                trigger['gesture'] = target
                summary['rules'].append({'name': rule.get('name', ''), 'from': old, 'to': target, 'enabled': rule.get('enabled', True)})
    return new, summary


def _action_rows(rows):
    return [r for r in rows if action_intent(r['action']) in ('on', 'off', 'toggle')]


def _isolated(rows, window):
    return len(rows) == 3 and all((b['at']-a['at'])*1000 > window for a,b in zip(rows, rows[1:]))


def guided_preset(info, single, double, *, window_ms=650, gap_ms=50, modes=None):
    """Only reuse an unambiguous three-single-press capture. Double evidence is optional."""
    fingerprint = info.get('fingerprint')
    reusable = bool(fingerprint and fingerprint.get('integrations') and
                    (not info.get('tasmota_profile') or info['tasmota_profile']['portable']))
    groups = defaultdict(list)
    for row in single:
        groups[gesture_source_key(row['input'])].append(row)
    for kind in KINDS:
        candidates = []
        for family, rows in groups.items():
            rows = sorted(rows, key=lambda r:r['at'])
            item = rows[0]['input']
            if item['kind'] != kind:
                continue
            if kind == 'entity':
                # Relay state cannot establish a portable physical-button recipe.
                if item.get('entity_id','').split('.')[0] not in ('binary_sensor','input_boolean'):
                    continue
                suggestion = next((r.get('suggested_press_edge') for r in input_calibration(rows)
                                   if r.get('suggested_press_edge')), None)
                edge = suggestion or 'both'
                ordinary = [r for r in rows if edge == 'both' or r['action'] == edge]
            else:
                edge = None
                if any(action_intent(r['action']) == 'double' for r in rows):
                    continue
                ordinary = _action_rows(rows)
            if _isolated(ordinary, window_ms):
                candidates.append((family, item, rows, ordinary, edge))
        # Prefer discrete-event transport; do not pick a winner among buttons.
        if len(candidates) > 1:
            return None, [], 'ambiguous'
        if not candidates:
            continue
        family, item, rows, ordinary, edge = candidates[0]
        if any(key != family and group[0]['input']['kind'] == kind and _action_rows(group)
               for key, group in groups.items()):
            # A different ordinary endpoint appeared during the single phase.
            return None, [], 'ambiguous'
        matched = [r for r in double if gesture_source_key(r['input']) == family]
        config = {'window_ms':window_ms, 'gap_ms':gap_ms, 'entity_behavior':'toggle',
                  'press_edges':{item.get('entity_id'):edge} if edge else {}}
        replay = double_test_report(matched, **config)['rows']
        native = sum(r['native_count'] for r in replay)
        pairs = sum(r['software_count'] for r in replay)
        # Native events require two observations; software requires exactly two pairs/four activations.
        other_endpoint = any(r['input']['kind'] == kind and gesture_source_key(r['input']) != family
                             and action_intent(r['action']) in ('toggle','on','off','double') for r in double)
        native_rows = sorted((r for r in matched if action_intent(r['action']) == 'double'), key=lambda r:r['at'])
        ordinary_double = sorted(([r for r in matched if edge == 'both' or r['action'] == edge]
                                  if kind == 'entity' else _action_rows(matched)), key=lambda r:r['at'])
        good_native = native == 2 and not other_endpoint and len(native_rows) == 2 and (
                native_rows[1]['at'] - native_rows[0]['at'])*1000 > window_ms and all(
                'triple' not in r['action'].lower() for r in native_rows)
        good_soft = not other_endpoint and pairs == 2 and sum(r['ordinary_count'] for r in replay) == 4 and (
                len(ordinary_double) == 4 and (ordinary_double[2]['at']-ordinary_double[1]['at'])*1000 > window_ms)
        gesture = 'native' if good_native else 'software' if good_soft else 'single'
        actions = sorted({r['action'] for r in ordinary}) if kind != 'entity' else []
        if gesture == 'native':
            actions += sorted({r['action'] for r in matched if action_intent(r['action']) == 'double'})
        if gesture == 'software' and kind != 'entity':
            actions = sorted(set(actions) | {r['action'] for r in matched if action_intent(r['action']) in ('on','off','toggle')})
        preset = {'device':fingerprint, 'kind':kind, 'actions':list(dict.fromkeys(actions)),
                  'button':str(item.get('button','')), 'domain':item.get('entity_id','').split('.')[0] if kind in ('entity','event') else '',
                  'entity_marker':info.get('entity_markers',{}).get(item.get('entity_id'),'') if kind in ('entity','event') else '',
                  'edge':edge, 'gesture':gesture, 'window_ms':window_ms, 'gap_ms':gap_ms,
                  'modes':modes or {}, 'origin':'learned'}
        if reusable:
            try:
                validate_preset(preset)
                resolved = resolve_preset(preset, info)
            except (ValueError, TypeError):
                resolved = None
        else:
            resolved = None
        if resolved:
            return preset, resolved['sources'], 'verified'
        # The observed source may still be linked on this device. A portable
        # recipe cannot safely locate multiple indistinguishable HA entities.
        sources = []
        for r in [*ordinary, *matched]:
            src = r['input']
            if kind == 'entity':
                sources = [{**item, 'press_edge':edge}]
                break
            if r['action'] not in actions:
                continue
            src = dict(src)
            if kind == 'event' and item.get('button'):
                src['event_type'] = ''
            if source_identity(src) not in {source_identity(s) for s in sources}:
                sources.append(src)
        return None, sources, 'device_only'
    return None, [], 'not_enough'


def guided_progress(info, single, double, *, window_ms=650, gap_ms=50, modes=None):
    """Live per-channel progress; raw edges are not physical button presses.

    Before an endpoint/edge is known, do not claim a physical count. The final
    guided validator remains the only authority for verified reusable gestures.
    """
    _, sources, _ = guided_preset(info, single, [], window_ms=window_ms,
                                         gap_ms=gap_ms, modes=modes)
    if sources:
        item = sources[0]
        family = gesture_source_key(item)
        edge = item.get('press_edge') if item['kind'] == 'entity' else None
        matched = [r for r in double if gesture_source_key(r['input']) == family]
        replay = double_test_report(matched, window_ms=window_ms, gap_ms=gap_ms,
                                    press_edges={item.get('entity_id'):edge} if edge else {})['rows']
        native = sum(r['native_count'] for r in replay)
        software = sum(r['software_count'] for r in replay)
        final, _, _ = guided_preset(info, single, double, window_ms=window_ms,
                                    gap_ms=gap_ms, modes=modes)
        return {'single_count':3, 'single_verified':True, 'native_count':native, 'software_count':software,
                'double_count':max(native, software),
                'double_verified':bool(final and final['gesture'] in ('native','software'))}
    # While the single phase is incomplete, display only a unique, identifiable
    # channel's ordinary press count. A binary pulse's edge remains unknown
    # until calibration sees repeated full pulses; never count releases as clicks.
    groups = defaultdict(list)
    for row in single:
        groups[gesture_source_key(row['input'])].append(row)
    for kind in KINDS:
        candidates = [rows for rows in groups.values() if rows[0]['input']['kind'] == kind and _action_rows(rows)]
        if len(candidates) != 1:
            if candidates:
                break
            continue
        rows = candidates[0]
        if kind == 'entity':
            edge = next((r.get('suggested_press_edge') for r in input_calibration(rows)
                         if r.get('suggested_press_edge')), None)
            if not edge:
                break
            rows = [r for r in rows if r['action'] == edge]
        else:
            rows = _action_rows(rows)
        return {'single_count':len(rows), 'single_verified':False, 'native_count':0, 'software_count':0,
                'double_count':0, 'double_verified':False}
    return {'single_count':None, 'single_verified':False, 'native_count':0, 'software_count':0,
            'double_count':0, 'double_verified':False}


def recipe_content_key(preset, *, ignore_firmware=False):
    """Complete semantic configuration, independent of origin and list order.

    Unlike preset_key, this includes actions, timing, edge and gesture. Keep
    transports distinct: converter capability alone is not a reviewed recipe.
    """
    validate_preset(preset)
    value={k:v for k,v in preset.items() if k not in ('origin','device','actions','modes')}
    device={**preset['device'],'firmware':''} if ignore_firmware else preset['device']
    value.update(device=fingerprint_key(device),actions=sorted(preset['actions']),
                 modes={k:sorted(v) for k,v in preset['modes'].items()})
    return sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def duplicate_recipe_matches(local, official, ignored=()):
    """Only learned recipes with exact reviewed counterparts can be replaced."""
    by_content={}
    for p in official:
        try:
            if p['origin']=='community':
                by_content[recipe_content_key(p)]=p
        except (ValueError,TypeError,KeyError):
            continue
    matches=[]
    for p in local:
        try:
            if p['origin']!='learned' or not p['device']['firmware']:
                continue
            content=recipe_content_key(p)
            other=by_content.get(content)
            if other is None:
                continue
            local_id,official_id=preset_key(p),preset_key(other)
            match_id=sha256(json.dumps([local_id,official_id,content]).encode()).hexdigest()
            matches.append({'id':match_id,'local_id':local_id,'official_id':official_id,
                            'local':deepcopy(p),'official':deepcopy(other),'ignored':match_id in ignored})
        except (ValueError,TypeError,KeyError):
            continue
    return matches


def _firmware_selector(preset):
    return preset_key({**preset,'device':{**preset['device'],'firmware':''}})


def verified_firmware_versions(local):
    """Only versions with independently learned identical full content."""
    groups=defaultdict(list)
    for p in local:
        try:
            if p['origin']=='learned' and p['device']['firmware']:
                groups[recipe_content_key(p,ignore_firmware=True)].append(p)
        except (ValueError,TypeError,KeyError):
            continue
    return {preset_key(p): sorted({r['device']['firmware'] for r in group})
            for group in groups.values() for p in group}


def firmware_retests(local, devices):
    """Identify untested reported firmware for a known learned selector.
    Unknown models / firmware are not guessed. A new firmware recipe closes
    that selector's reminder even if the observed behavior differs.
    """
    learned=[]
    for p in local:
        try:
            if p['origin']=='learned' and p['device']['firmware']:
                validate_preset(p)
                learned.append(p)
        except (ValueError,TypeError,KeyError):
            continue
    by_device=defaultdict(list)
    for p in learned:
        by_device[fingerprint_key({**p['device'],'firmware':''})].append(p)
    rows=[]
    for dev in devices:
        fp=dev.get('fingerprint')
        if not fp or not fp.get('firmware'):
            continue
        peers=by_device.get(fingerprint_key({**fp,'firmware':''}),[])
        old=[p for p in peers if p['device']['firmware']!=fp['firmware']]
        current=[p for p in peers if p['device']['firmware']==fp['firmware']]
        modes=dev.get('modes')
        same_mode=[p for p in old if modes is None or p['modes']==modes]
        # If the input mode changed as well, only request additional learning
        # when nothing has been verified for this firmware/current mode.
        relevant=same_mode or (old if not any(modes is None or p['modes']==modes for p in current) else [])
        verified={_firmware_selector(p) for p in current}
        grouped=defaultdict(list)
        for p in relevant:
            selector=_firmware_selector(p)
            if selector not in verified:
                grouped[selector].append(p)
        for versions in grouped.values():
            # Most recently saved recipe is the suggested reference; all
            # observed previous firmware versions are displayed separately.
            latest=versions[-1]
            rows.append({'device_id':dev['id'],'name':dev['name'],'firmware':fp['firmware'],
                         'previous_versions':sorted({p['device']['firmware'] for p in versions}),
                         'preset_id':preset_key(latest),'preset':deepcopy(latest),
                         'mode_changed':modes is not None and latest['modes']!=modes})
    return rows


class PresetLibrary:
    def __init__(self, hass):
        self.store = Store(hass, 1, STORAGE_KEY, private=True, atomic_writes=True)
        self.lock = asyncio.Lock()

    async def _load_state(self):
        data=await self.store.async_load() or {}
        entries=deepcopy(data.get('presets',[]))[-MAX_PRESETS:]
        ignored=data.get('ignored_matches',[])
        ignored=[x for x in ignored[-MAX_PRESETS:] if isinstance(x,str) and re.fullmatch(r'[0-9a-f]{64}',x)] if isinstance(ignored,list) else []
        raw_choices=data.get('converter_choices',{})
        choices={k:dict(v) for k,v in raw_choices.items()
                 if isinstance(k,str) and re.fullmatch(r'[0-9a-f]{20}',k)
                 and isinstance(v,dict) and set(v)=={'id','decision'}
                 and isinstance(v['id'],str) and re.fullmatch(r'[0-9a-f]{64}',v['id'])
                 and v['decision'] in ('adopted','kept')} if isinstance(raw_choices,dict) else {}
        return entries,ignored,choices

    async def _save_state(self, entries, ignored, choices):
        entries=entries[-MAX_PRESETS:]
        keys={preset_key(p) for p in entries}
        await self.store.async_save({'presets':entries,'ignored_matches':ignored[-MAX_PRESETS:],
                                     'converter_choices':{k:v for k,v in choices.items() if k in keys}})

    async def snapshot(self):
        async with self.lock:
            try:
                entries,_,_=await self._load_state()
                return entries
            except Exception:
                _LOGGER.warning('Unable to load switch presets', exc_info=True)
                return []

    async def ignored_matches(self):
        async with self.lock:
            _,ignored,_=await self._load_state()
            return set(ignored)

    async def save(self, preset):
        validate_preset(preset)
        async with self.lock:
            entries,ignored,choices=await self._load_state()
            entries=[p for p in entries if preset_key(p)!=preset_key(preset)]
            entries.append(deepcopy(preset))
            await self._save_state(entries,ignored,choices)
        return preset

    async def delete(self, key):
        async with self.lock:
            entries,ignored,choices=await self._load_state()
            filtered=[p for p in entries if preset_key(p)!=key]
            if len(filtered)==len(entries):
                return False
            await self._save_state(filtered,ignored,choices)
            return True

    async def converter_reviews(self, catalog):
        from .converter_reviews import converter_reviews
        async with self.lock:
            entries,_,choices=await self._load_state()
            return converter_reviews(entries,catalog,choices)

    async def resolve_converter(self, catalog, match_id, decision):
        """Store a preference atomically without changing any recipe or light."""
        from .converter_reviews import converter_reviews
        if decision not in ('use_bundled','keep_local','reopen'):
            raise ValueError('Invalid converter mapping decision')
        async with self.lock:
            entries,ignored,choices=await self._load_state()
            row=next((r for r in converter_reviews(entries,catalog,choices) if r['id']==match_id),None)
            if not row or (decision!='reopen' and row['status']!='covered'):
                raise ValueError('Converter mapping has changed. Refresh the library and review again.')
            key=row['preset_id']
            if decision=='reopen':
                choices.pop(key,None)
            else:
                choices[key]={'id':match_id,'decision':'adopted' if decision=='use_bundled' else 'kept'}
            await self._save_state(entries,ignored,choices)
            return {'decision':decision,'preset_id':key,'match_id':match_id}

    async def resolve_duplicate(self, official, match_id, decision):
        """Revalidate both complete recipes under the storage lock before
        changing a local preference; never mutate HA lights or the catalog.
        """
        if decision not in ('use_official','keep_local','reopen'):
            raise ValueError('Invalid recipe decision')
        async with self.lock:
            entries,ignored,choices=await self._load_state()
            match=next((m for m in duplicate_recipe_matches(entries,official,ignored) if m['id']==match_id),None)
            if not match:
                raise ValueError('Recipe match has changed. Refresh the library and review again.')
            if decision=='use_official':
                entries=[p for p in entries if preset_key(p)!=match['local_id']]
                ignored=[x for x in ignored if x!=match_id]
            elif decision=='keep_local':
                ignored=[x for x in ignored if x!=match_id]+[match_id]
            else:
                ignored=[x for x in ignored if x!=match_id]
            await self._save_state(entries,ignored,choices)
            return {'decision':decision,'local_id':match['local_id'],'official_id':match['official_id'],'official':match['official']}


def preset_library(hass):
    data = hass.data.setdefault(DOMAIN, {})
    if '__switch_presets' not in data:
        data['__switch_presets'] = PresetLibrary(hass)
    return data['__switch_presets']


def matching_presets(entries, info, *, include_duplicates=False):
    results = []
    # Equivalent shipped recipes remain visible in the library, but the
    # device's chooser should use a learned recipe until explicitly removed.
    duplicates={m['official_id'] for m in duplicate_recipe_matches(entries,entries)}
    for p in entries:
        try:
            validate_preset(p)
            if not include_duplicates and p['origin']=='community' and preset_key(p) in duplicates:
                continue
            variants=[v['sources'] for v in recipe_source_variants(p,info) if not v['missing']]
            if variants:
                results.append({'id':preset_key(p),'revision':recipe_content_key(p),'preset':deepcopy(p),'sources':variants[0],
                                'transport_options':variants})
        except (ValueError, KeyError, TypeError):
            continue
    return sorted(results, key=lambda r:(r['preset']['origin'] == 'manual', r['preset']['kind'], r['id']))
