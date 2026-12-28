"""Opt-in visibility of managed outputs; never disable or actuate an entity.

A durable ownership ledger distinguishes our changes from entities that were
already hidden. The registry ID (not the mutable entity_id) identifies claims.
"""
from __future__ import annotations

import asyncio
import logging
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from .area_links import zone_unique_id
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
_LOCK = '__visibility_lock'


from .behaviors import extra_outputs

def zone_outputs(zone):
    return set(zone.get('lights', [])) | set(zone.get('relay_outputs', [])) | extra_outputs(zone)


def requested_outputs(zone):
    # Alert-only outputs are intentionally not hidden: they are not replaced
    # by the normal virtual light's on/off controls.
    return (set(zone.get('lights', [])) if zone.get('hide_managed_lights') is True else set()) | (
        set(zone.get('relay_outputs', [])) if zone.get('hide_managed_relays') is True else set())


def configured_channels(entry):
    data = {**entry.data, **entry.options}
    return data.get('managed_lights', [])


def output_conflicts(entries, entry_id, channels):
    wanted = set().union(*(zone_outputs(z) for z in channels))
    occupied = set().union(*(zone_outputs(z) for e in entries if e.entry_id != entry_id
                             for z in configured_channels(e)))
    return sorted(wanted & occupied)


# Controller-wide policy. Overrides are keyed by stable entity registry ID,
# never by a mutable entity name. "visible" releases only our own claim.
VISIBILITY_DEFAULTS = frozenset({'zone', 'hide', 'visible'})


def visibility_policy(entry):
    raw = {**entry.data, **entry.options}.get('visibility_policy', {})
    return normalize_visibility_policy(raw)


def normalize_visibility_policy(raw):
    if not isinstance(raw, dict):
        raise ValueError('Visibility policy must be an object')
    default = raw.get('default', 'zone')
    overrides = raw.get('overrides', {})
    if default not in VISIBILITY_DEFAULTS or not isinstance(overrides, dict) or len(overrides) > 4000:
        raise ValueError('Invalid visibility settings')
    if any(not isinstance(k, str) or not 1 <= len(k) <= 128 or v not in ('hide', 'visible')
           for k, v in overrides.items()):
        raise ValueError('Invalid entity visibility exception')
    return {'default': default, 'overrides': dict(overrides)}


def _reference(refs, eid, role, zone):
    if isinstance(eid, str) and '.' in eid and eid:
        item = refs.setdefault(eid, {'roles': set(), 'zones': set()})
        item['roles'].add(role)
        if zone:
            item['zones'].add(zone)


def _rule_references(refs, rule, zone):
    # Only explicit entity fields, never strings such as event payloads.
    trigger, action = rule.get('trigger', {}), rule.get('action', {})
    _reference(refs, trigger.get('entity_id'), 'Rule trigger', zone)
    for step in (action, *rule.get('extra_actions', [])):
        for field, role in (('scene_entity', 'Scene'), ('relay_entity', 'Relay output'),
                            ('automation_entity', 'Automation'), ('script_entity', 'Script')):
            _reference(refs, step.get(field), role, zone)
    for condition in rule.get('when', {}).get('conditions', []):
        _reference(refs, condition.get('entity_id'), 'Rule condition', zone)


def configured_references(entry):
    """All explicitly configured entity IDs, including non-output references."""
    refs = {}
    for z in [*configured_channels(entry), *{**entry.data, **entry.options}.get('standalone_controls', [])]:
        key = z.get('key', 'l1')
        for field, role in (('lights', 'Light output'), ('relay_outputs', 'Relay output')):
            for eid in z.get(field, []):
                _reference(refs, eid, role, key)
        for field, role in (('motion_entity', 'Presence'), ('lux_entity', 'Illuminance'),
                            ('scene_entity', 'Scene'), ('wakeup_alarm_entity', 'Alarm'),
                            ('alert_sensor_entity', 'Alert sensor'), ('alert_light_entity', 'Alert light')):
            _reference(refs, z.get(field), role, key)
        for source in z.get('sources', []):
            _reference(refs, source.get('entity_id'), 'Physical input', key)
        for b in z.get('behaviors', []):
            if b['type']=='motion':
                for sensor in [b.get('motion_entity'), *b.get('motion_additional', [])]:
                    _reference(refs,sensor,'Presence',key)
                _reference(refs,b.get('lux_entity'),'Illuminance',key)
                continue
            _reference(refs, b.get('entity_id'), 'Wake-up trigger' if b['type']=='wake_up' else 'While condition', key)
            _reference(refs, b.get('cancel_event'), 'Alarm event', key)
            _reference(refs, b.get('target'), 'While output', key)
            for c in b.get('conditions',[]): _reference(refs,c.get('entity_id'),'While condition',key)
        for rule in z.get('rules', []):
            _rule_references(refs, rule, key)
    for rule in {**entry.data, **entry.options}.get('shared_behaviors', []):
        keys = [z['key'] for z in configured_channels(entry)] if rule.get('all_lights') else rule.get('targets', [])
        for key in keys:
            _rule_references(refs, rule, key)
    return refs


def _replacement_ready(registry, entry, zone):
    eid = registry.async_get_entity_id('light', DOMAIN, zone_unique_id(DOMAIN, entry.entry_id, zone.get('key', 'l1')))
    replacement = registry.async_get(eid) if eid else None
    return replacement is not None and replacement.disabled_by is None and replacement.hidden_by is None


def visibility_inventory(entry, registry):
    """UI inventory includes hidden and unavailable references, never virtual outputs."""
    policy = visibility_policy(entry)
    zones = configured_channels(entry)
    ready = {z.get('key', 'l1') for z in zones if _replacement_ready(registry, entry, z)}
    legacy = set().union(*(requested_outputs(z) for z in zones if z.get('key', 'l1') in ready))
    result = []
    for eid, ref in sorted(configured_references(entry).items()):
        item = registry.async_get(eid)
        if item and item.platform == DOMAIN:
            continue
        rid = item.id if item else None
        override = policy['overrides'].get(rid, 'inherit')
        wanted = override == 'hide' or (override == 'inherit' and (policy['default'] == 'hide' or (policy['default'] == 'zone' and eid in legacy)))
        # Never hide a normal output until its replacement is available.
        output_zones = {z.get('key', 'l1') for z in zones if eid in set(z.get('lights', [])) | set(z.get('relay_outputs', []))}
        eligible = bool(item and item.disabled_by is None and output_zones <= ready)
        result.append({'entity_id': eid, 'registry_id': rid, 'roles': sorted(ref['roles']),
                       'zones': sorted(ref['zones']), 'eligible': eligible,
                       'legacy_hide': eid in legacy, 'override': override,
                       'requested_hide': wanted, 'hidden_by': str(item.hidden_by) if item and item.hidden_by is not None else None})
    return result


def desired_entities(entries, registry, exclude=None):
    """Explicit keep-visible wins across controllers sharing the same input."""
    desired, keep = {}, set()
    for entry in entries:
        if entry.entry_id == exclude or getattr(entry, 'disabled_by', None) is not None:
            continue
        policy = visibility_policy(entry)
        for row in visibility_inventory(entry, registry):
            rid = row['registry_id']
            if not rid:
                continue
            if row['override'] == 'visible' or (row['override'] == 'inherit' and policy['default'] == 'visible'):
                keep.add(rid)
            elif row['eligible'] and row['requested_hide']:
                desired[rid] = registry.async_get(row['entity_id'])
    return {rid: item for rid, item in desired.items() if rid not in keep}


async def reconcile(registry, store, desired, hider, *, reapply_ids=()):
    """Persist before hiding, restore before releasing. Manual changes win.

    If the process crashes between recording and hiding, leave the entity
    visible rather than guessing that a subsequent manual unhide was ours.
    """
    stored = await store.async_load() or {}
    claims = dict(stored.get('claims', {}))
    registry_by_id = {item.id: item for item in registry.entities.values()}
    errors = []
    for rid in list(claims):
        if rid in desired:
            continue
        item = registry_by_id.get(rid)
        try:
            if item and item.hidden_by == hider:
                registry.async_update_entity(item.entity_id, hidden_by=None)
            del claims[rid]
            await store.async_save({'claims': claims.copy()})
        except Exception:
            errors.append(claims.get(rid, {}).get('entity_id', rid))
            _LOGGER.warning('Could not restore managed entity visibility', exc_info=True)
    for rid, item in desired.items():
        # Explicit reapplication can reclaim a visible entity. Background sync respects manual unhide.
        if item.hidden_by is not None or (rid in claims and rid not in reapply_ids):
            continue
        # Remember only entities that were visible when explicitly opted in.
        try:
            claims[rid] = {'entity_id': item.entity_id}
            await store.async_save({'claims': claims.copy()})
            current = registry.async_get(item.entity_id)
            if current is None or current.id != rid or current.hidden_by is not None:
                del claims[rid]
                await store.async_save({'claims': claims.copy()})
                continue
            registry.async_update_entity(item.entity_id, hidden_by=hider)
        except Exception:
            errors.append(item.entity_id)
            _LOGGER.warning('Could not hide managed entity %s', item.entity_id, exc_info=True)
    return errors


async def async_sync_visibility(hass, exclude=None, *, reapply_entry_id=None):
    """Apply registry metadata only, serialized across controller entries."""
    lock = hass.data.setdefault(DOMAIN, {}).setdefault(_LOCK, asyncio.Lock())
    async with lock:
        registry = er.async_get(hass)
        entries = hass.config_entries.async_entries(DOMAIN)
        store = Store(hass, 1, f'{DOMAIN}.visibility')
        reapply_ids = {row['registry_id'] for entry in entries if entry.entry_id == reapply_entry_id
                       for row in visibility_inventory(entry, registry) if row['requested_hide'] and row['eligible']}
        return await reconcile(registry, store, desired_entities(entries, registry, exclude),
                               er.RegistryEntryHider.INTEGRATION, reapply_ids=reapply_ids)
