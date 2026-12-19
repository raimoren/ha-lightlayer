"""Read-only installed-switch inventory and conservative relay-setting comparison."""
from __future__ import annotations

import re
import asyncio

from homeassistant.helpers.storage import Store

from .const import DOMAIN


def _normal(value):
    return re.sub(r'[ -]+', '_', str(value or '').strip().lower())


def _matching_settings(entities,key):
    return [entity for entity in entities
            if entity.domain in ('switch','select')
            and getattr(entity,'platform','') == 'mqtt'
            and (_normal(getattr(entity,'original_name','')) == key
                 or str(getattr(entity,'unique_id','') or '').lower().endswith(f'_{key}_zigbee2mqtt'))]


def aqara_reported_settings(hass, profile, entities):
    """Report only unambiguous HA state for the installed T2 converter."""
    if not profile or profile.get('vendor') != 'Aqara' or profile.get('model') != 'LLKZMK12LM':
        return None
    values = {}
    for key,allowed in {'mode':{'power','pulse'},'switch_type':{'momentary','toggle'},
                        'operation_mode_l1':{'control_relay','decoupled'},
                        'operation_mode_l2':{'control_relay','decoupled'}}.items():
        matches = _matching_settings(entities,key)
        if len(matches) != 1 or matches[0].domain != 'select':
            return None
        value = getattr(hass.states.get(matches[0].entity_id),'state',None)
        if value not in allowed:
            return None
        values[key] = value
    return values


def relay_settings(hass, profile, entities):
    """Match only exact device-owned MQTT setting entities, never relay power.

    HA state is a reported value, not a physical readback. Missing/ambiguous
    properties remain unknown. Generic converter declarations are not write
    authorizations; only the explicitly supported SONOFF detach switch may be
    changed through its own unambiguous HA configuration entity.
    """
    rows = []
    for mode in (profile or {}).get('relay_modes', []):
        key = mode['property']
        if mode.get('kind') != 'detach' or mode.get('conditional') or not re.fullmatch(r'[a-z][a-z0-9_]*', key):
            continue
        matches = _matching_settings(entities,key)
        actual = None
        entity = matches[0] if len(matches) == 1 else None
        if entity is not None:
            state = hass.states.get(entity.entity_id)
            value = str(getattr(state, 'state', '') or '').lower()
            if entity.domain == 'switch' and set(mode['values']) == {'false', 'true'}:
                value = {'on':'true', 'off':'false'}.get(value, '')
            if value in mode['values']:
                actual = value
        expected = mode['detached_values']
        writable = bool(entity is not None and entity.domain == 'switch' and
                        (profile or {}).get('vendor') == 'SONOFF' and profile.get('model') == 'ZBMINIR2' and
                        key == 'detach_relay_mode' and set(mode['values']) == {'false','true'} and
                        expected == ['true'] and actual is not None)
        rows.append({'property':key, 'actual':actual, 'expected':expected,
                     'status':'unknown' if actual is None else 'same' if actual in expected else 'different',
                     'entity_id':entity.entity_id if entity else None, 'can_apply':writable})
    return rows

class InventoryReviewDecisions:
    """Persist only exact declined proposals, not a blanket device exclusion."""
    def __init__(self,hass):
        self.store=Store(hass,1,f'{DOMAIN}.inventory_review_decisions',private=True,atomic_writes=True)
        self.lock=asyncio.Lock()

    async def _read(self):
        raw=await self.store.async_load() or {}
        rows=raw.get('declined',{})
        return {k:v for k,v in rows.items() if isinstance(k,str) and 0<len(k)<=2048
                and isinstance(v,str) and 0<len(v)<=16384} if isinstance(rows,dict) else {}

    async def snapshot(self):
        async with self.lock:
            return await self._read()

    async def resolve(self,key,signature,decision):
        if not isinstance(key,str) or not 0<len(key)<=2048 or not isinstance(signature,str) or not 0<len(signature)<=16384:
            raise ValueError('Invalid review identity')
        if decision not in ('decline','reopen'):
            raise ValueError('Invalid review decision')
        async with self.lock:
            rows=await self._read()
            if decision=='decline':
                rows.pop(key,None)
                rows[key]=signature
            elif rows.get(key)==signature:
                rows.pop(key,None)
            rows=dict(list(rows.items())[-500:])
            await self.store.async_save({'declined':rows})
            return rows


def inventory_review_decisions(hass):
    data=hass.data.setdefault(DOMAIN,{})
    if '__inventory_review_decisions' not in data:
        data['__inventory_review_decisions']=InventoryReviewDecisions(hass)
    return data['__inventory_review_decisions']
