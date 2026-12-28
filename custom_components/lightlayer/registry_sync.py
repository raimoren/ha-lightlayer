"""Keep LightLayer references synchronized with authoritative HA registry changes.

Zone keys and HA unique_ids never change. Only explicitly typed reference
fields are rewritten; arbitrary event payloads, names and MQTT topics are not.
"""
from __future__ import annotations

import asyncio
from copy import deepcopy
import logging

from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er, device_registry as dr

from .area_links import zone_unique_id
from .const import DOMAIN
from .discovery import source_identity
from .logic import validate_channel_targets
from .shared_model import normalize_shared_rules
from .rules import normalize_rules
from .runtime import journal

_LOGGER = logging.getLogger(__name__)
_KEY = '__registry_sync'
_ENTITY_FIELDS = ('entity_id', 'source_entity', 'motion_entity', 'lux_entity',
                  'scene_entity', 'relay_entity', 'wakeup_alarm_entity',
                  'wakeup_alarm_event', 'alert_sensor_entity', 'alert_light_entity',
                  'cancel_event', 'target')


def rewrite_references(data, old, new, *, device=False):
    """Return a copy, with exact references and learned signatures updated together."""
    result = deepcopy(data)
    signatures = {}
    zones = result.get('managed_lights', [result]) + result.get('standalone_controls', [])
    def field(obj, key):
        if obj.get(key) == old:
            obj[key] = new
    for z in zones:
        for source in z.get('sources', []):
            before = source_identity(source)
            if device:
                field(source, 'device_id')
            else:
                field(source, 'entity_id')
            after = source_identity(source)
            if before != after:
                signatures[before] = after
        if device:
            field(z, 'source_device')
            # Legacy learned MQTT source has no sources array.
            if z.get('source_device') == new and not z.get('sources'):
                signatures[source_identity({'kind':'mqtt_device','device_id':old,'subtype':z.get('action_subtype','toggle')})] = source_identity({'kind':'mqtt_device','device_id':new,'subtype':z.get('action_subtype','toggle')})
        else:
            for k in _ENTITY_FIELDS:
                field(z, k)
            for k in ('lights', 'relay_outputs'):
                if k in z:
                    z[k] = [new if x == old else x for x in z[k]]
            tuning = z.get('per_light', {})
            if old in tuning:
                if new in tuning:
                    raise ValueError('Renamed entity conflicts with existing per-light tuning')
                tuning[new] = tuning.pop(old)
            for b in z.get('behaviors', []):
                for k in _ENTITY_FIELDS:
                    field(b, k)
                if 'motion_additional' in b:
                    extra = [new if x == old else x for x in b['motion_additional']]
                    if len(set(extra)) != len(extra) or b.get('motion_entity') in extra:
                        raise ValueError('Renamed sensor conflicts with another presence sensor')
                    b['motion_additional'] = extra
                for condition in b.get('conditions', []):
                    field(condition, 'entity_id')
    for r in [r for z in zones for r in z.get('rules', [])] + result.get('shared_behaviors', []):
        trigger = r.get('trigger', {})
        action = r.get('action', {})
        if trigger.get('type') == 'input' and trigger.get('source') in signatures:
            trigger['source'] = signatures[trigger['source']]
        if action.get('type') == 'smart_hold' and action.get('release_source') in signatures:
            action['release_source'] = signatures[action['release_source']]
        if not device:
            field(trigger, 'entity_id')
            for step in (action, *r.get('extra_actions', [])):
                for name in ('scene_entity', 'relay_entity', 'automation_entity', 'script_entity'):
                    field(step, name)
            for condition in r.get('when', {}).get('conditions', []):
                field(condition, 'entity_id')
        # Only explicitly typed event filters, not arbitrary event text.
        if trigger.get('type') == 'ha_event' and trigger.get('field') == ('device_id' if device else 'entity_id'):
            field(trigger, 'equals')
    return result


def choose_zone_entity_id(registry, states, current, slug):
    """Do not steal an ID registered to another entity or present in HA states."""
    domain = current.split('.', 1)[0]
    base = f'{domain}.{slug or "smart_lights"}'
    candidate, i = base, 1
    while candidate != current and (registry.async_get(candidate) is not None or states.get(candidate) is not None):
        i += 1
        candidate = f'{base}_{i}'
    return candidate


def owned_zone(hass, registry_entry):
    """Resolve an LightLayer virtual light by its immutable registry identity."""
    if getattr(registry_entry, 'platform', None) != DOMAIN:
        return None
    uid = getattr(registry_entry, 'unique_id', None)
    for entry in hass.config_entries.async_entries(DOMAIN):
        data = {**entry.data, **entry.options}
        for zone in data.get('managed_lights', []):
            if uid == zone_unique_id(DOMAIN, entry.entry_id, zone.get('key', 'l1')):
                return {'entry_id': entry.entry_id, 'key': zone.get('key', 'l1'), 'name': zone.get('name', 'Smart lights')}
    return None


def rename_zone_entity(hass, entry_id, key, name):
    """Apply a deliberate zone rename via HA's public entity registry API."""
    from homeassistant.util import slugify
    registry = er.async_get(hass)
    current = registry.async_get_entity_id('light', DOMAIN, zone_unique_id(DOMAIN, entry_id, key))
    if not current:
        return None
    slug = slugify(name).strip('_') or 'smart_lights'
    target = choose_zone_entity_id(registry, hass.states, current, slug)
    changes = {'name': name}
    if target != current:
        changes['new_entity_id'] = target
    registry.async_update_entity(current, **changes)
    return target



def _identifiers(value):
    return {tuple(x) for x in (value or ()) if isinstance(x, (tuple, list)) and len(x) == 2 and all(isinstance(y, str) and y for y in x)}


def replacement_device(registry, old, identifiers):
    """Only a unique match to an authoritative registry identifier; never a name."""
    if not identifiers or registry.async_get(old) is not None:
        return None
    candidates = [d.id for d in registry.devices.values() if d.id != old and identifiers & _identifiers(d.identifiers)]
    return candidates[0] if len(candidates) == 1 else None


class RegistrySync:
    def __init__(self, hass):
        self.hass = hass
        self.queue = []
        self.removed_devices = {}
        self.task = None
        self.dirty = False
        self.apply_lock = asyncio.Lock()

    @callback
    def entity_updated(self, event):
        d = event.data
        old, new = d.get('old_entity_id'), d.get('entity_id')
        if d.get('action') == 'update' and old and new and old != new and old.split('.')[0] == new.split('.')[0]:
            from datetime import datetime, timezone
            recent = self.hass.data.setdefault(DOMAIN, {}).setdefault('__recent_entity_renames', [])
            try:
                registry_id = getattr(er.async_get(self.hass).async_get(new),'id',None)
            except Exception:
                registry_id = None
            recent.append({'old':old,'new':new,'registry_id':registry_id if isinstance(registry_id,str) else None,'at':datetime.now(timezone.utc).isoformat()})
            del recent[:-50]
            self.queue.append((old, new, False))
            self.schedule()

    @callback
    def device_updated(self, event):
        d = event.data
        if d.get('action') == 'remove':
            identifiers = _identifiers((d.get('device') or {}).get('identifiers'))
            if identifiers and d.get('device_id'):
                self.removed_devices[d['device_id']] = identifiers
                # Bounded in-memory history; no automatic guesses after a restart.
                if len(self.removed_devices) > 256:
                    self.removed_devices.pop(next(iter(self.removed_devices)))
        if d.get('action') in ('create', 'update', 'remove') and self.removed_devices:
            self.schedule()

    @callback
    def schedule(self):
        self.dirty = True
        if self.task is None or self.task.done():
            self.task = self.hass.async_create_task(self.run())

    async def run(self):
        # Registry events often arrive in a burst (HA bulk rename/device recreation).
        while True:
            await asyncio.sleep(.2)
            self.dirty = False
            queue, self.queue = self.queue, []
            if self.removed_devices:
                registry = dr.async_get(self.hass)
                for old, ids in list(self.removed_devices.items()):
                    new = replacement_device(registry, old, ids)
                    if new:
                        queue.append((old, new, True))
                        del self.removed_devices[old]
            if queue:
                await self.apply(queue)
            if not self.dirty:
                return

    async def apply(self, changes, *, zone_rename=None):
        async with self.apply_lock:
            return await self._apply(changes, zone_rename=zone_rename)

    async def _apply(self, changes, *, zone_rename=None):
        entries = self.hass.config_entries.async_entries(DOMAIN)
        plans = []
        errors = []
        for entry in entries:
            original = {**entry.data, **entry.options}
            updated = original
            applied = []
            try:
                for old, new, device in changes:
                    candidate = rewrite_references(updated, old, new, device=device)
                    if candidate != updated:
                        applied.append((old, new, device))
                        updated = candidate
                if zone_rename and entry.entry_id == zone_rename['entry_id']:
                    updated = deepcopy(updated)
                    zone = next((z for z in updated.get('managed_lights', []) if z.get('key') == zone_rename['key']), None)
                    if zone is None:
                        raise ValueError('Lighting zone missing during rename')
                    zone['name'] = zone_rename['name']
                if updated == original:
                    continue
                if 'managed_lights' in updated:
                    error = validate_channel_targets(updated['managed_lights'])
                    if error:
                        raise ValueError(error)
                    normalize_shared_rules(updated.get('shared_behaviors', []), updated['managed_lights'])
                    for zone in updated['managed_lights'] + updated.get('standalone_controls', []):
                        sources = zone.get('sources', [])
                        normalize_rules(zone.get('rules', []), sources, zone.get('relay_outputs', []))
                        if len({source_identity(s) for s in sources}) != len(sources):
                            raise ValueError('Duplicate learned input after registry change')
                options = {**entry.options, **{k: v for k, v in updated.items() if original.get(k) != v}}
                plans.append((entry, options, applied, updated))
            except Exception:
                _LOGGER.exception('Cannot safely migrate registry references for %s', entry.entry_id)
                errors.append(f"{getattr(entry, 'title', entry.entry_id)}: reference validation failed")
        # Do not introduce duplicate output ownership across entries.
        from .visibility import zone_outputs
        owners = {}
        blocked = set()
        by_entry = {e.entry_id: data for e, _, _, data in plans}
        for e in entries:
            data = by_entry.get(e.entry_id, {**e.data, **e.options})
            for zone in data.get('managed_lights', []):
                for eid in zone_outputs(zone):
                    previous = owners.setdefault(eid, e.entry_id)
                    if previous != e.entry_id:
                        blocked.update((previous, e.entry_id))
        reloads = []
        for entry, options, applied, _ in plans:
            if entry.entry_id in blocked:
                _LOGGER.error('Registry reference migration blocked by output ownership conflict: %s', entry.entry_id)
                errors.append(f'{entry.entry_id}: output ownership conflict')
                continue
            self.hass.config_entries.async_update_entry(entry, options=options)
            activity = journal(self.hass, entry.entry_id)
            for old, new, device in applied:
                if activity:
                    from datetime import datetime, timezone
                    activity.append({'at':datetime.now(timezone.utc).isoformat(),'event':'registry_reference_updated','zone':'','zone_name':'Controller','old_id':old,'new_id':new,'kind':'device' if device else 'entity'})
                _LOGGER.info('Updated LightLayer reference %s -> %s', old, new)
            if getattr(entry, 'state', None) is not None and getattr(entry.state, 'value', str(entry.state)).lower() == 'loaded':
                reloads.append(entry.entry_id)
        for entry_id in reloads:
            try:
                if not await self.hass.config_entries.async_reload(entry_id):
                    _LOGGER.error('LightLayer references saved, but reload failed for %s', entry_id)
                    errors.append(f'{entry_id}: references saved but reload failed')
            except Exception:
                _LOGGER.exception('LightLayer references saved, but reload failed for %s', entry_id)
                errors.append(f'{entry_id}: references saved but reload failed')
        return errors


@callback
def register_registry_sync(hass):
    data = hass.data.setdefault(DOMAIN, {})
    if _KEY in data:
        return
    sync = data[_KEY] = RegistrySync(hass)
    hass.bus.async_listen('entity_registry_updated', sync.entity_updated)
    hass.bus.async_listen('device_registry_updated', sync.device_updated)


def active_registry_sync(hass):
    return hass.data.get(DOMAIN, {}).get(_KEY) or RegistrySync(hass)
