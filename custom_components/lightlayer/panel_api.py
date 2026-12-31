"""Authenticated WebSocket API for the full-screen LightLayer configuration panel.

Only administrators can discover hardware inputs or change lighting mappings.
A physical input is observed, never actuated, while it is being learned.
Tasmota settings can be changed only by a separate explicitly confirmed review.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import re
import logging
import asyncio
import time
from typing import Any
from types import SimpleNamespace
from uuid import uuid4

try:
    import probatio as vol
except ImportError:
    import voluptuous as vol

from homeassistant.components import websocket_api, mqtt
from homeassistant.components.mqtt import device_trigger as mqtt_device_trigger
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event, async_call_later

from . import tasmota_configure, aqara_t2
from .switch_inventory import relay_settings, aqara_reported_settings, inventory_review_decisions
from .tasmota_rollout import migrate_state_input, compare_device_settings, output_input_proposal
from .tasmota_wizard import parse_console, describe_snapshot, tasmota_profiles, console_result_topic, dimmer_sources, TasmotaGesture, valid_result_topic
from .matter_catalog import MODELS as MATTER_MODELS, describe as describe_matter
from .control_capabilities import PHASES, capability_report, control_library, selected_control
from .const import DEFAULTS, DOMAIN, VERSION, HOME_MODES, RELEASE_CHANGES
from . import controller_backup
from .light_capabilities import OVERRIDE_KEYS, describe_light, kelvin_bounds, runtime_capabilities
from .runtime import home_mode, set_home_mode, journal
from .input_testing import SESSIONS_KEY, TEST_SECONDS, test_scope
from .debug_report import build_debug_report
from .insights import sequence_plan, choose_rule, output_owners, validate_tuning
from .shared_model import materialize_channels
from .input_binding_validation import review_input_bindings, apply_shared_rebindings, require_valid_bindings, require_no_new_local_binding_issues
from .visibility import (output_conflicts, visibility_policy, visibility_inventory,
                         normalize_visibility_policy, async_sync_visibility, configured_references)
from .area_links import should_update_area, get_zone_area, assign_zone_area, zone_unique_id
from .registry_sync import rename_zone_entity, active_registry_sync
from .entity_manager import manager as entity_manager
from .mode_drift import mode_differences
from .mapping_switch import replacement_plan, endpoint_matches
from .discovery import learn_input, source_identity, infer_channel_count, gesture_source_key
from .calibration import input_calibration, double_test_report
from .switch_library import community_catalog, device_fingerprint, find_profile, observed_modes, profile_summary, switch_library
from .switch_catalog import community_summary, fingerprint_key
from .switch_presets import (preset_library, matching_presets, guided_preset, guided_progress, preset_key, validate_preset, channel_marker, resolve_preset, recipe_source_variants, recipe_update_for_zone, duplicate_recipe_matches, firmware_retests, verified_firmware_versions, recipe_content_key)
from .z2m_input import resolve_z2m_device, read_bridge_devices, bridge_device_metadata, bridge_devices_by_ieee, linked_topic_device_ids, action_from_message
from .converter_catalog import converter_catalog, catalog_for_device, advertised_recipes
from .logic import validate_channel_targets, valid_transition, managed_output_conflicts
from .rules import normalize_rules
from .rule_conditions import condition_entity_ids, snapshot_conditions
from .behaviors import normalize_behaviors
from .recipe_links import normalize_links, linked_recipe_update
from .configuration import clean_light, PUBLIC_DEFAULTS, SCHEMA_VERSION, LIGHT_FIELDS
from .shared_model import PROFILE_FIELDS, normalize_shared_rules, normalize_shared_profiles, assign_shared_profile, merge_imported_profiles, merge_imported_rules
from .logic import validate_lighting_type

_LOGGER = logging.getLogger(__name__)
ALLOWED_INPUT_KINDS = frozenset({'mqtt_device', 'z2m_action', 'tasmota_action', 'event', 'entity'})
ALLOWED_SETTINGS = LIGHT_FIELDS


def register_ws(hass: HomeAssistant) -> None:
    for command in (
        ws_preview_sun, ws_panel_data, ws_room_defaults, ws_light_preset, ws_room_scene, ws_dashboard_view, ws_initial_setup, ws_light_library, ws_light_capabilities, ws_guided_profiles, ws_probe, ws_wake_target, ws_effective_day, ws_area_assignments, ws_device_info, ws_switch_library, ws_switch_presets, ws_inventory_review_decision, ws_switch_preset_save, ws_switch_preset_delete, ws_switch_preset_duplicate_resolve, ws_converter_mapping_resolve, ws_aqara_t2_apply, ws_relay_detach_apply, ws_tasmota_inspect, ws_tasmota_read, ws_tasmota_plan, ws_tasmota_apply, ws_recipe_updates_available, ws_recipe_updates_preview, ws_recipe_updates_apply, ws_mapping_switch_preview, ws_mapping_switch_apply, ws_learn_phase, ws_learn_start, ws_learn_status,
        ws_learn_finish, ws_learn_cancel, ws_validate_input_bindings, ws_save_zone, ws_delete_zone, ws_manage_lights,
        ws_save_shared, ws_remove_controller, ws_import_preview, ws_import_backup, ws_wake_test,
        ws_home_mode, ws_activity, ws_external_control, ws_entity_preview, ws_entity_apply, ws_entity_history, ws_entity_rollback, ws_entity_backup, ws_entity_audit, ws_entity_events, ws_debug_report, ws_conflicts, ws_simulate, ws_save_visibility, ws_cancel_sleep_fade, ws_resume_scheme, ws_replace_output, ws_suspend_occupancy,
    ):
        websocket_api.async_register_command(hass, command)


def _get_entry(hass: HomeAssistant, entry_id: str):
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN:
        raise ValueError('Integration entry not found')
    return entry


def _data(entry) -> dict:
    return {**entry.data, **entry.options}


def _channels(entry) -> list[dict]:
    return deepcopy(_data(entry).get('managed_lights', []))


def _zone_entity_area(hass: HomeAssistant, entry_id: str, zone_key: str) -> str | None:
    return get_zone_area(er.async_get(hass), DOMAIN, entry_id, zone_key)


def _set_zone_entity_area(hass: HomeAssistant, entry_id: str,
                          zone_key: str, area_id: str) -> bool:
    # This operation is called only after an explicit Area selection changes.
    # It never moves the physical bulb/relay or overwrites an unrelated HA edit.
    return assign_zone_area(er.async_get(hass), DOMAIN, entry_id, zone_key, area_id)


def _revision(channels: list[dict], rules=None, profiles=None, controls=None) -> str:
    return sha256(json.dumps({'managed_lights': channels, 'shared_behaviors': rules or [],
                             'lighting_schemes': profiles or [],
                             'standalone_controls': controls or []}, sort_keys=True, default=str).encode()).hexdigest()[:20]


def _session_key(connection) -> str:
    return str(connection.user.id)


def _stop_session(hass: HomeAssistant, key: str, expected=None) -> dict | None:
    sessions = hass.data.setdefault(DOMAIN, {}).setdefault(SESSIONS_KEY, {})
    if expected is not None and sessions.get(key) is not expected:
        return None
    session = sessions.pop(key, None)
    if session:
        for unsubscribe in session['unsubs']:
            try:
                unsubscribe()
            except Exception:  # noqa: BLE001 - prevent a leak if one provider fails to detach
                _LOGGER.warning('An input probe could not be detached', exc_info=True)
    return session


def _device_entities(hass, device_id):
    registry = er.async_get(hass)
    return [entry for entry in er.async_entries_for_device(registry, device_id)
            if entry.disabled_by is None]


def _device_info_static(hass, device_id):
    dev = dr.async_get(hass).async_get(device_id)
    if not dev:
        raise ValueError('Device not found')
    entities = _device_entities(hass, device_id)
    relays = [e.entity_id for e in entities if e.domain == 'switch']
    settings = {e.entity_id: hass.states.get(e.entity_id).state if hass.states.get(e.entity_id)
                else 'unavailable' for e in entities if e.domain == 'select' and any(
                term in e.entity_id for term in ('operation_mode', 'detach_relay',
                                                  'external_trigger_mode', 'switch_type'))}
    for e in entities:
        if e.domain != 'select' or e.entity_id in settings:
            continue
        original = re.sub(r'[ -]+', '_', str(getattr(e, 'original_name', '') or '').lower())
        for field in ('external_trigger_mode', 'switch_type', 'operation_mode', 'detach_relay'):
            if original == field or original.startswith(field + '_') or str(getattr(e, 'unique_id', '') or '').lower().endswith(f'_{field}_zigbee2mqtt'):
                state = hass.states.get(e.entity_id)
                settings[f'{field}:{e.entity_id}'] = state.state if state else 'unavailable'
                break
    sources = ([{'kind': 'event', 'entity_id': e.entity_id} for e in entities if e.domain == 'event']
               + [{'kind': 'entity', 'entity_id': e.entity_id} for e in entities
                  if e.domain in ('switch', 'binary_sensor', 'input_boolean')])
    return dev, relays, settings, sources


async def _device_info(hass, device_id, *, bridge_metadata=...):
    dev, relays, settings, sources = _device_info_static(hass, device_id)
    try:
        for trig in await mqtt_device_trigger.async_get_triggers(hass, device_id):
            if trig.get('type') == 'action' and trig.get('subtype'):
                sources.append({'kind': 'mqtt_device', 'device_id': device_id,
                                'subtype': str(trig['subtype'])})
    except (AttributeError, ValueError, TypeError, KeyError):
        _LOGGER.debug('No MQTT device action triggers for %s', device_id, exc_info=True)
    metadata = await resolve_z2m_device(hass, dev) if bridge_metadata is ... else bridge_metadata
    mqtt_topic = metadata['topic'] if metadata else None
    unique = {source_identity(source): source for source in sources}
    actions = [s['subtype'] for s in sources if s['kind'] == 'mqtt_device']
    entities=_device_entities(hass, device_id)
    fp=device_fingerprint(dev,entities)
    tasmota_inputs=[e.entity_id for e in entities if getattr(e,'platform','')=='tasmota'
                    and e.domain in ('binary_sensor','event')]
    tasmota_profile=await tasmota_profiles(hass).get(device_id,fp,tasmota_inputs) if fp and 'tasmota' in fp['integrations'] else None
    if tasmota_profile and tasmota_profile['matches']:
        settings['tasmota_config']=tasmota_profile['signature']
        for source in dimmer_sources(tasmota_profile,device_id):
            unique[source_identity(source)]=source
        tasmota_inputs=tasmota_profile['inputs']
    return {
        'id': device_id,
        'name': dev.name_by_user or dev.name or dev.model or device_id,
        'manufacturer': dev.manufacturer or '', 'model': dev.model or '',
        'fingerprint': fp, 'tasmota_profile':tasmota_profile, 'tasmota_inputs':tasmota_inputs,
        'relays': relays, 'settings': settings, 'mqtt_topic': mqtt_topic,
        'converter_device': metadata['profile'] if metadata else None,
        'relay_settings': relay_settings(hass,metadata['profile'] if metadata else None,entities),
        'aqara_reported_settings': aqara_reported_settings(hass,metadata['profile'] if metadata else None,entities),
        'channel_count': infer_channel_count(dev.model or '', actions, relays),
        'sources': list(unique.values()),
        'entity_markers': {e.entity_id: channel_marker(getattr(e,'original_name',None)) for e in _device_entities(hass, device_id)},
        'matter_profile': describe_matter(hass, dev, _device_entities(hass, device_id)),
        'matter_event_entities': [e.entity_id for e in _device_entities(hass, device_id)
                                  if e.domain == 'event' and getattr(e, 'platform', '') == 'matter'],
        'event_types': {s['entity_id']: list(getattr(hass.states.get(s['entity_id']), 'attributes', {}).get('event_types') or [])
                        for s in sources if s['kind'] == 'event'},
        'recommendation': ('Decouple only the selected relay channel in Zigbee2MQTT before learning.'
                           if 'LLKZMK12LM' in (dev.model or '').upper() else
                           'Enable Detach Relay Mode before learning.'
                           if 'ZBMINIR2' in (dev.model or '').upper() else
                           'Confirm the device reports real physical switch events.'),
    }


@websocket_api.websocket_command({vol.Required('type'): f'{DOMAIN}/area_assignments'})
@websocket_api.require_admin
@callback
def ws_area_assignments(hass,connection,msg):
    areas = sorted(ar.async_get(hass).areas.values(),key=lambda a:a.name.casefold())
    entries = hass.config_entries.async_entries(DOMAIN)
    entities, devices = er.async_get(hass), dr.async_get(hass)
    outputs = {eid for e in entries for z in _channels(e)
               for eid in [*z.get('lights', []), *z.get('relay_outputs', [])]}
    output_rooms = {}
    for eid in outputs:
        entity = entities.async_get(eid)
        if entity:
            device = devices.async_get(entity.device_id) if entity.device_id else None
            output_rooms[eid] = entity.area_id or (device.area_id if device else None)
    connection.send_result(msg['id'],{'output_rooms': output_rooms,
          'areas':[{'id':a.id,'name':a.name} for a in areas],
          'entries':[{'id':e.entry_id,'entity_areas':{z['key']:_zone_entity_area(hass,e.entry_id,z['key'])
                     for z in _channels(e)}} for e in entries]})


def _preview_date(value):
    from datetime import date
    from homeassistant.util import dt as dt_util
    now = dt_util.now()
    if not value:
        return now
    day = date.fromisoformat(value)
    if not 1971 <= day.year <= 2099:
        raise ValueError('Choose a date between 1971 and 2099')
    return now.replace(year=day.year, month=day.month, day=day.day, hour=0,
                       minute=0, second=0, microsecond=0, fold=0)


@websocket_api.websocket_command({vol.Required('type'): f'{DOMAIN}/preview_sun',
                                  vol.Required('date'): str})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_preview_sun(hass, connection, msg):
    from .schedule import solar_calendar
    try:
        connection.send_result(msg['id'], solar_calendar(hass, _preview_date(msg['date'])))
    except ValueError as exc:
        connection.send_error(msg['id'], 'invalid_date', str(exc))


@websocket_api.websocket_command({vol.Required('type'): f'{DOMAIN}/panel_data'})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_panel_data(hass, connection, msg):
    """List config entries and HA devices; no credentials or private config."""
    from .schedule import solar_calendar
    entries = [e for e in hass.config_entries.async_entries(DOMAIN)]
    entities = er.async_get(hass)
    available_areas = sorted(ar.async_get(hass).areas.values(), key=lambda area: area.name.casefold())
    candidate_devices = {e.device_id for e in entities.entities.values()
                         if e.device_id and (e.domain in ('switch', 'event', 'binary_sensor',
                                                         'input_boolean', 'select') or e.platform == 'mqtt')}
    devices = []
    registry = dr.async_get(hass)
    # Resolve raw Zigbee2MQTT addresses for the normal panel, not only after
    # visiting the Switch library. One bounded retained read, only when needed.
    linked_topics = {source['topic'] for entry in entries for zone in _channels(entry)
                     for source in zone.get('sources', [])
                     if source.get('kind') == 'z2m_action' and isinstance(source.get('topic'), str) and source['topic']}
    topic_by_device = {}
    if linked_topics:
        try:
            bridge = await read_bridge_devices(hass)
            topic_by_device = linked_topic_device_ids(registry.devices.values(), bridge, linked_topics)
            candidate_devices.update(topic_by_device)
        except Exception:  # noqa: BLE001 - optional display metadata must not block the panel
            _LOGGER.debug('Could not resolve names for linked Zigbee2MQTT inputs', exc_info=True)
    profiles = (await switch_library(hass).snapshot())['profiles']
    catalog = await community_catalog(hass)
    local_recipes = await preset_library(hass).snapshot()
    presets = [*local_recipes, *(p['recipe'] for p in catalog.get('presets',[]))]
    for device_id in candidate_devices:
        dev = registry.async_get(device_id)
        if dev:
            fingerprint = device_fingerprint(dev, _device_entities(hass, device_id))
            profile = profile_summary(find_profile(profiles, fingerprint))
            devices.append({'id': device_id,
                            'switch_profile': profile, 'fingerprint': fingerprint,
                            'community_switch_profile': community_summary(catalog, fingerprint),
                            'community_catalog_available': catalog['available'],
                            'preset_count': sum(fingerprint is not None and fingerprint_key(p['device']) == fingerprint_key(fingerprint) for p in presets),
                            'name': dev.name_by_user or dev.name or dev.model or device_id,
                            'model': dev.model or '', 'manufacturer': dev.manufacturer or '',
                            'area_id': dev.area_id,
                            'mqtt_topic': topic_by_device.get(device_id)})
    devices.sort(key=lambda d: d['name'].lower())
    connection.send_result(msg['id'], {
        'entries': [{'id': entry.entry_id, 'title': entry.title, 'state': str(entry.state),
                     'schema_version': SCHEMA_VERSION, 'light_count': len(_channels(entry)), 'managed_lights': _channels(entry),
                     'standalone_controls': _data(entry).get('standalone_controls', []),
                     'home_mode': home_mode(entry),
                     'mode_entity_id': entities.async_get_entity_id('select', DOMAIN, f'{DOMAIN}_{entry.entry_id}_home_mode'),
                     'light_entity_ids': {zone.get('key', 'l1'): entities.async_get_entity_id(
                         'light', DOMAIN, f"{DOMAIN}_{entry.entry_id}_{zone.get('key', 'l1')}")
                         for zone in _channels(entry)},
                     'entity_areas': {zone.get('key', 'l1'): _zone_entity_area(
                         hass, entry.entry_id, zone.get('key', 'l1'))
                         for zone in _channels(entry)},
                     'room_scenes': _data(entry).get('room_scenes', []),
                     'room_defaults': _data(entry).get('room_defaults', []),
                     'light_presets': _data(entry).get('light_presets', []),
                     'preset_revision': controller_backup.revision(_data(entry).get('light_presets', [])),
                     'scene_version': _data(entry).get('scene_version',''),
                     'initial_setup': _data(entry).get('initial_setup'),
                     'visibility_policy': visibility_policy(entry),
                     'visibility_entities': visibility_inventory(entry, entities),
                     'shared_behaviors': _data(entry).get('shared_behaviors', []),
                     'lighting_schemes': _data(entry).get('lighting_schemes', []),
                     'revision': _revision(_channels(entry), _data(entry).get('shared_behaviors', []), _data(entry).get('lighting_schemes', []), _data(entry).get('standalone_controls', []))}
                    for entry in entries],
        'devices': devices,
        'switch_presets': local_recipes,
        'control_profiles': await control_library(hass).snapshot(),
        # Entity area overrides device area, as in HA's area targeting model.
        'entity_meta': {
            e.entity_id: {'area_id': e.area_id or (dev.area_id if dev else None),
                          'device_id': e.device_id, 'platform': e.platform,
                          **({'manufacturer': getattr(dev, 'manufacturer', None) or '',
                              'model': getattr(dev, 'model', None) or '',
                              'category': getattr(e, 'entity_category', None)}
                             if e.domain in ('light', 'switch') else {}),
                          'name': e.name or e.original_name or '',
                          'registry_id': e.id,
                          'disabled_by': str(e.disabled_by) if e.disabled_by is not None else None,
                          'hidden_by': str(e.hidden_by) if e.hidden_by is not None else None}
            for e in entities.entities.values()
            if e.disabled_by is None or e.platform == DOMAIN
            for dev in [registry.async_get(e.device_id) if e.device_id else None]
        },
        'areas': [{'id': area.id, 'name': area.name} for area in available_areas],
        'defaults': PUBLIC_DEFAULTS, 'schema_version': SCHEMA_VERSION,
        'solar_calendar': solar_calendar(hass),
        'version': VERSION, 'release_changes': RELEASE_CHANGES, 'home_modes': list(HOME_MODES),
    })


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/light_capabilities',
    vol.Required('entity_ids'): [str],
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_light_capabilities(hass, connection, msg):
    """Return current physical light capability metadata without device commands."""
    ids = msg['entity_ids']
    if not 1 <= len(ids) <= 100 or len(ids) != len(set(ids)) or any(
            not re.fullmatch(r'light\.[a-z0-9_]+', eid) for eid in ids):
        connection.send_error(msg['id'], 'invalid_targets', 'Select 1–100 distinct physical lights')
        return
    entities = er.async_get(hass)
    if any(getattr(entities.async_get(eid), 'platform', None) == DOMAIN for eid in ids):
        connection.send_error(msg['id'], 'invalid_targets', 'Select physical lights, not generated LightLayer entities')
        return
    connection.send_result(msg['id'], {'lights': {
        eid: describe_light(hass.states.get(eid)) for eid in ids
    }})


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/guided_profiles',
    vol.Required('entry_id'): str, vol.Required('light_key'): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_guided_profiles(hass, connection, msg):
    """Plan a fixed set of scenarios against saved settings, without dispatch."""
    from .schedule import category_values
    try:
        entry = _get_entry(hass, msg['entry_id'])
        zones = _channels(entry)
        profiles = normalize_shared_profiles(_data(entry).get('lighting_schemes', []), zones, DEFAULTS)
        zone = next((z for z in materialize_channels(zones, [], profiles)
                     if z['key'] == msg['light_key']), None)
        if not zone or not zone.get('lights') or zone.get('management_enabled') is False:
            raise ValueError('Select an enabled managed light with bulbs')
        settings = {**DEFAULTS, **zone}
        states = _planning_states(hass, settings)
        steps = []
        for period in ('day', 'evening', 'night', 'off'):
            b, k = category_values(settings, period) if period != 'off' else (None, None)
            commands = sequence_plan(settings, period != 'off', brightness=b, kelvin=k, states=states)
            for command in commands:
                command['comparison'] = _profile_comparison(
                    hass.states.get(command['entity']), command, settings)
            steps.append({'period': period, 'commands': commands})
        from .guided_test import scenarios
        connection.send_result(msg['id'], {'dry_run': True, 'version': 1, 'steps': steps,
                                           'scenarios': scenarios(settings, states)})
    except (ValueError, KeyError, TypeError) as exc:
        connection.send_error(msg['id'], 'invalid_scenario', str(exc))


def _profile_comparison(state, command, settings):
    from .verification import matches_report
    if state is None or state.state not in ('on', 'off'):
        return 'unavailable'
    if state.state != command['action']:
        return 'different'
    expected = {key: command[name] for key, name in (
        ('brightness_pct', 'brightness'), ('color_temp_kelvin', 'kelvin'))
        if command.get(name) is not None}
    from math import isfinite
    for target, attribute in (('brightness_pct','brightness'),('color_temp_kelvin','color_temp_kelvin')):
        value = state.attributes.get(attribute)
        if target in expected and (type(value) not in (int, float) or not isfinite(value)):
            return 'unknown'
    matched, _ = matches_report(state, command['action'], expected,
        settings['verify_brightness_tolerance'], settings['verify_kelvin_tolerance'])
    return 'matches' if matched else 'different'


def _planning_states(hass, settings):
    result = {}
    for eid in [*settings['lights'], *settings['relay_outputs']]:
        st = hass.states.get(eid)
        dim, kelvin, native = runtime_capabilities(st, settings.get('per_light', {}).get(eid))
        result[eid] = {'state': st.state if st else 'unavailable', 'transition': native,
                       'dimmable': dim, 'kelvin': kelvin, 'kelvin_bounds': kelvin_bounds(st)}
    return result


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/entity_preview',
    vol.Required('entity_id'): str, vol.Required('registry_id'): str,
    vol.Required('name'): str, vol.Required('rename_id'): bool,
    vol.Optional('repair_from', default=''): str, vol.Optional('target_id', default=''): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_entity_preview(hass, connection, msg):
    try:
        selected = er.async_get(hass).async_get(msg['entity_id'])
        if selected is None or selected.platform != DOMAIN:
            raise ValueError('Entity Manager only renames entities created by LightLayer')
        req = {k: msg[k] for k in ('entity_id','registry_id','name','rename_id')}
        req['repair_from'] = msg.get('repair_from','')
        req['target_id'] = msg.get('target_id','')
        result = await entity_manager(hass).preview(req, connection.user.id)
        connection.send_result(msg['id'], result)
    except ValueError as exc:
        connection.send_error(msg['id'], 'invalid_plan', str(exc))
    except Exception:
        _LOGGER.exception('Entity rename preview failed')
        connection.send_error(msg['id'], 'preview_failed', 'Could not scan configuration; inspect HA logs.')


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/entity_apply',
    vol.Required('token'): str, vol.Required('indices'): [int],
    vol.Required('reload'): bool,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_entity_apply(hass, connection, msg):
    try:
        result = await entity_manager(hass).apply(msg['token'], msg['indices'], msg['reload'], connection.user.id)
        connection.send_result(msg['id'], result)
    except ValueError as exc:
        connection.send_error(msg['id'], 'rename_failed', str(exc))
    except Exception:
        _LOGGER.exception('Entity rename failed')
        connection.send_error(msg['id'], 'rename_failed', 'Review rename history and HA logs before retrying.')


@websocket_api.websocket_command({vol.Required('type'): f'{DOMAIN}/entity_history'})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_entity_history(hass, connection, msg):
    try:
        m=entity_manager(hass)
        connection.send_result(msg['id'], [m.public_record(r) for r in reversed(await m.history())])
    except Exception:
        _LOGGER.exception('Cannot read rename history')
        connection.send_error(msg['id'], 'history_failed', 'Could not load rename history.')


@websocket_api.websocket_command({vol.Required('type'): f'{DOMAIN}/entity_rollback', vol.Required('operation'): str})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_entity_rollback(hass, connection, msg):
    try:
        connection.send_result(msg['id'], await entity_manager(hass).rollback(msg['operation'], connection.user.id))
    except ValueError as exc:
        connection.send_error(msg['id'], 'rollback_failed', str(exc))
    except Exception:
        _LOGGER.exception('Entity rename rollback failed')
        connection.send_error(msg['id'], 'rollback_failed', 'Review history and HA logs.')


@websocket_api.websocket_command({vol.Required('type'): f'{DOMAIN}/entity_backup', vol.Required('operation'): str})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_entity_backup(hass, connection, msg):
    record = next((r for r in await entity_manager(hass).history() if r['id']==msg['operation']),None)
    if record is None:
        connection.send_error(msg['id'], 'missing_backup', 'Backup not found')
    else:
        connection.send_result(msg['id'], record)


@websocket_api.websocket_command({vol.Required('type'): f'{DOMAIN}/entity_events'})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_entity_events(hass, connection, msg):
    registry=er.async_get(hass)
    results=[]
    for r in reversed(hass.data.get(DOMAIN,{}).get('__recent_entity_renames',[])):
        target=registry.async_get(r['new'])
        if target is None or target.platform != DOMAIN:
            continue
        results.append({**r,'repairable':bool(target and target.id==r.get('registry_id') and target.disabled_by is None and not registry.async_get(r['old']) and not hass.states.get(r['old']))})
    connection.send_result(msg['id'], results)


@websocket_api.websocket_command({vol.Required('type'): f'{DOMAIN}/entity_audit'})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_entity_audit(hass, connection, msg):
    try:
        connection.send_result(msg['id'], await entity_manager(hass).audit())
    except Exception:
        _LOGGER.exception('Entity reference audit failed')
        connection.send_error(msg['id'], 'audit_failed', 'Reference audit failed; inspect HA logs')


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/device_info', vol.Required('device_id'): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_device_info(hass, connection, msg):
    try:
        info = await _device_info(hass, msg['device_id'])
    except ValueError as exc:
        connection.send_error(msg['id'], 'invalid_device', str(exc))
        return
    info['switch_profile'] = find_profile((await switch_library(hass).snapshot())['profiles'], info.get('fingerprint'))
    catalog = await community_catalog(hass)
    info['community_switch_profile'] = community_summary(catalog, info.get('fingerprint'))
    info['community_catalog_available'] = catalog['available']
    definitions=await converter_catalog(hass)
    info['converter_model'] = catalog_for_device(definitions, info.get('fingerprint'),info.get('converter_device'))
    info['advertised_recipes'] = advertised_recipes(info)
    if aqara_t2.is_t2(info.get('converter_device')):
        info['aqara_t2'] = {'settings':None,'error':None}
        try:
            async with aqara_t2.Connection(hass,info) as client:
                info['aqara_t2']['settings'] = await client.read()
        except Exception:
            info['aqara_t2']['error'] = 'Could not read the supported Aqara T2 settings from Zigbee2MQTT.'
            _LOGGER.debug('Unable to read Aqara T2 settings',exc_info=True)
    local=await preset_library(hass).snapshot()
    info['presets']=matching_presets([*local,*(p['recipe'] for p in catalog.get('presets',[]))],info)
    info['library_presets']=matching_presets([*local,*(p['recipe'] for p in catalog.get('presets',[]))],info,include_duplicates=True)
    present={p['id'] for p in info['presets']}
    matches=await _duplicate_reviews(hass,catalog,local)
    info['duplicate_matches']=[m for m in matches if m['local_id'] in present]
    info['converter_reviews']=[r for r in await preset_library(hass).converter_reviews(definitions)
                               if r['preset_id'] in present]
    info['firmware_retests']=firmware_retests(local,[{'id':msg['device_id'],'name':info.get('name',msg['device_id']),'fingerprint':info.get('fingerprint'),'modes':observed_modes(info.get('settings',{}))}])
    connection.send_result(msg['id'], info)


@websocket_api.websocket_command({vol.Required('type'):f'{DOMAIN}/aqara_t2_apply',
                                 vol.Required('device_id'):str,vol.Required('channel'):str,
                                 vol.Required('switch_type'):str,vol.Required('expected'):dict,
                                 vol.Required('confirmed'):bool})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_aqara_t2_apply(hass,connection,msg):
    device_id=msg['device_id']
    try:
        if not msg['confirmed']:
            raise ValueError('Explicit confirmation is required.')
        aqara_t2.plan(msg['expected'],msg['channel'],msg['switch_type'])
        async with tasmota_configure.transaction(hass,device_id):
            _tasmota_can_configure(hass,device_id)
            info=await _device_info(hass,device_id)
            _tasmota_can_configure(hass,device_id)
            scope=test_scope(device_id,info)
            key='__aqara_t2_configuration_'+device_id
            sessions=hass.data.setdefault(DOMAIN,{}).setdefault(SESSIONS_KEY,{})
            sessions[key]={'device_id':device_id,'test_scope':scope,'expires_at':time.monotonic()+90,'unsubs':[]}
            try:
                for entry_id,zones in list(hass.data.get(DOMAIN,{}).items()):
                    if not entry_id.startswith('__') and isinstance(zones,list):
                        for zone in [*zones, *hass.data[DOMAIN].get('_standalone', {}).get(entry_id, [])]:
                            zone.cancel_test_input_presses(scope)
                async with aqara_t2.Connection(hass,info) as client:
                    actual=await client.apply(msg['expected'],msg['channel'],msg['switch_type'])
            finally:
                sessions.pop(key,None)
        connection.send_result(msg['id'],{'settings':actual})
    except ValueError as exc:
        connection.send_error(msg['id'],'invalid_configuration',str(exc))
    except Exception:
        _LOGGER.warning('Aqara T2 configuration was not confirmed',exc_info=True)
        connection.send_error(msg['id'],'configuration_failed','Aqara T2 settings may be partially applied. Inspect again before retrying.')


@websocket_api.websocket_command({vol.Required('type'):f'{DOMAIN}/relay_detach_apply',
                                 vol.Required('device_id'):str,vol.Required('expected'):str,
                                 vol.Required('confirmed'):bool})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_relay_detach_apply(hass,connection,msg):
    """Only enable an exactly matched SONOFF ZBMINIR2 configuration switch."""
    device_id=msg['device_id']
    try:
        if not msg['confirmed'] or msg['expected'] != 'false':
            raise ValueError('Explicit review of the current detached-relay setting is required.')
        async with tasmota_configure.transaction(hass,device_id):
            _tasmota_can_configure(hass,device_id)
            info=await _device_info(hass,device_id)
            _tasmota_can_configure(hass,device_id)
            rows=[r for r in info.get('relay_settings',[]) if r['can_apply'] and r['property']=='detach_relay_mode']
            if len(rows)!=1 or rows[0]['actual']!=msg['expected'] or rows[0]['status']!='different':
                raise ValueError('Relay settings changed or are unavailable. Inspect again before applying.')
            row=rows[0]
            scope=test_scope(device_id,info)
            sessions=hass.data.setdefault(DOMAIN,{}).setdefault(SESSIONS_KEY,{})
            key='__relay_configuration_'+device_id
            sessions[key]={'device_id':device_id,'test_scope':scope,'expires_at':time.monotonic()+90,'unsubs':[]}
            try:
                for entry_id,zones in list(hass.data.get(DOMAIN,{}).items()):
                    if not entry_id.startswith('__') and isinstance(zones,list):
                        for zone in [*zones, *hass.data[DOMAIN].get('_standalone', {}).get(entry_id, [])]:
                            zone.cancel_test_input_presses(scope)
                await hass.services.async_call('switch','turn_on',{'entity_id':row['entity_id']},blocking=True)
                for _ in range(20):
                    actual=hass.states.get(row['entity_id'])
                    if actual and actual.state=='on':
                        break
                    await asyncio.sleep(.2)
                else:
                    raise ValueError('The configuration switch did not confirm the change. Inspect again before retrying.')
            finally:
                sessions.pop(key,None)
        connection.send_result(msg['id'],{'settings':{**row,'actual':'true','status':'same'}})
    except ValueError as exc:
        connection.send_error(msg['id'],'invalid_configuration',str(exc))
    except Exception:
        _LOGGER.warning('Detached-relay configuration was not confirmed',exc_info=True)
        connection.send_error(msg['id'],'configuration_failed','The setting may have changed. Inspect again before retrying.')


@websocket_api.websocket_command({vol.Required('type'): f'{DOMAIN}/tasmota_inspect',
                                 vol.Required('device_id'): str,
                                 vol.Required('console_text'): str})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_tasmota_inspect(hass, connection, msg):
    try:
        # Never pass pasted commands, topics or rules to an execution API.
        if msg['device_id'] in tasmota_configure.state(hass)['busy']:
            raise ValueError('A live Tasmota configuration operation is in progress.')
        tasmota_configure.forget_live(hass,msg['device_id'])
        settings=parse_console(msg['console_text'])
        info=await _device_info(hass,msg['device_id'])
        if 'tasmota' not in (info.get('fingerprint') or {}).get('integrations',[]):
            raise ValueError('Select a Tasmota device in Home Assistant.')
        topic=console_result_topic(msg['console_text'])
        native_inputs=[x for x in info.get('tasmota_inputs',[]) if '.' in x]
        report=describe_snapshot(settings,info['fingerprint'],native_inputs,topic)
        if report['matches']:
            await tasmota_profiles(hass).save(msg['device_id'],settings,report['result_topic'])
        connection.send_result(msg['id'],report)
    except (ValueError,TypeError,KeyError) as exc:
        connection.send_error(msg['id'],'invalid_tasmota_config',str(exc))
    except Exception:
        _LOGGER.warning('Unable to inspect Tasmota configuration')
        connection.send_error(msg['id'],'storage_error','Unable to save sanitized Tasmota configuration')



def _tasmota_can_configure(hass, device_id):
    sessions=hass.data.get(DOMAIN,{}).get(SESSIONS_KEY,{})
    if any(s.get('device_id')==device_id and s.get('expires_at',0)>time.monotonic() for s in sessions.values()):
        raise ValueError('Finish the physical input test before configuring this device.')


async def _tasmota_live_info(hass, device_id):
    info=await _device_info(hass,device_id)
    if 'tasmota' not in (info.get('fingerprint') or {}).get('integrations',[]):
        raise ValueError('Select a native Tasmota device in Home Assistant.')
    return info,dr.async_get(hass).async_get(device_id)


async def _tasmota_live_report(hass, device_id, info, settings, route):
    native=[x for x in info.get('tasmota_inputs',[]) if '.' in x]
    report=describe_snapshot(settings,info['fingerprint'],native,route)
    if not report['matches']:
        raise ValueError('Live device model or firmware differs from the Home Assistant registry. Refresh device discovery.')
    await tasmota_profiles(hass).save(device_id,settings,report['result_topic'])
    tasmota_configure.remember_live(hass,device_id,report)
    return {**report,'live':True,'configuration':tasmota_configure.eligibility(settings)}


def _tasmota_error(connection,msg,exc):
    if isinstance(exc,TimeoutError):
        message='Tasmota did not reply in time. Check that the selected device is online and native MQTT discovery is enabled. Manual import is available.'
    elif isinstance(exc,ValueError):
        message=str(exc)
    else:
        _LOGGER.warning('Tasmota MQTT configuration operation failed')
        message='Unable to communicate with Tasmota. Check native MQTT discovery or use the manual import.'
    connection.send_error(msg['id'],'tasmota_configuration',message)


@websocket_api.websocket_command({vol.Required('type'):f'{DOMAIN}/tasmota_read',
                                 vol.Required('device_id'):str})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_tasmota_read(hass,connection,msg):
    device_id=msg['device_id']
    try:
        async with tasmota_configure.transaction(hass,device_id):
            tasmota_configure.forget_live(hass,device_id)
            _tasmota_can_configure(hass,device_id)
            info,device=await _tasmota_live_info(hass,device_id)
            async with tasmota_configure.TasmotaConnection(hass,device) as client:
                settings=await client.read()
                report=await _tasmota_live_report(hass,device_id,info,settings,client.result_topic)
        connection.send_result(msg['id'],report)
    except Exception as exc:
        _tasmota_error(connection,msg,exc)


@websocket_api.websocket_command({vol.Required('type'):f'{DOMAIN}/tasmota_plan',
                                 vol.Required('device_id'):str,
                                 vol.Required('switch_type'):str,
                                 vol.Required('behavior'):str,
                                 vol.Required('polarity'):str})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_tasmota_plan(hass,connection,msg):
    device_id=msg['device_id']
    try:
        async with tasmota_configure.transaction(hass,device_id):
            tasmota_configure.forget_live(hass,device_id)
            _tasmota_can_configure(hass,device_id)
            info,device=await _tasmota_live_info(hass,device_id)
            async with tasmota_configure.TasmotaConnection(hass,device) as client:
                settings=await client.read()
                report=await _tasmota_live_report(hass,device_id,info,settings,client.result_topic)
                plan=tasmota_configure.create_review(hass,_session_key(connection),device_id,settings,client.result_topic,
                    {key:msg[key] for key in ('switch_type','behavior','polarity')})
        connection.send_result(msg['id'],{'plan':plan,'report':report})
    except Exception as exc:
        _tasmota_error(connection,msg,exc)


@websocket_api.websocket_command({vol.Required('type'):f'{DOMAIN}/tasmota_apply',
                                 vol.Required('device_id'):str,vol.Required('token'):str,
                                 vol.Required('confirmed'):bool})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_tasmota_apply(hass,connection,msg):
    device_id=msg['device_id']
    started=[]
    try:
        async with tasmota_configure.transaction(hass,device_id):
            tasmota_configure.forget_live(hass,device_id)
            _tasmota_can_configure(hass,device_id)
            review=tasmota_configure.take_review(hass,_session_key(connection),device_id,msg['token'],msg['confirmed'])
            info,device=await _tasmota_live_info(hass,device_id)
            async with tasmota_configure.TasmotaConnection(hass,device) as client:
                settings=await client.read()
                if (settings!=review['settings'] or client.result_topic!=review['route']
                        or not describe_snapshot(settings,info['fingerprint'],[])['matches']):
                    raise ValueError('Device configuration changed after preview. Review the current settings again.')
                _tasmota_can_configure(hass,device_id)
                # Isolate only this physical switch during the confirmed write.
                key='__tasmota_configuration_'+device_id
                sessions=hass.data.setdefault(DOMAIN,{}).setdefault(SESSIONS_KEY,{})
                scope=test_scope(device_id,info)
                sessions[key]={'device_id':device_id,'test_scope':scope,'expires_at':time.monotonic()+90,'unsubs':[]}
                try:
                    for entry_id,zones in list(hass.data.get(DOMAIN,{}).items()):
                        if not entry_id.startswith('__') and isinstance(zones,list):
                            for zone in [*zones, *hass.data[DOMAIN].get('_standalone', {}).get(entry_id, [])]:
                                zone.cancel_test_input_presses(scope)
                    for change in review['plan']['changes']:
                        started.append(change['command'])
                        await client.write(change)
                    actual=await client.read()
                    if actual!={**settings,**review['plan']['target']}:
                        raise ValueError('Final device settings differ from the reviewed configuration.')
                    report=await _tasmota_live_report(hass,device_id,info,actual,client.result_topic)
                finally:
                    _stop_session(hass,key)
        connection.send_result(msg['id'],{'report':report,'applied':started})
    except Exception as exc:
        if started:
            _LOGGER.warning('Tasmota configuration may be partially applied')
            connection.send_error(msg['id'],'tasmota_partial_configuration',
                'Changes could be partially applied ('+', '.join(started)+'). Read the current device settings again before learning or retrying. No automatic rollback was attempted.')
        else:
            _tasmota_error(connection,msg,exc)


@websocket_api.websocket_command({vol.Required('type'): f'{DOMAIN}/switch_library'})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_switch_library(hass, connection, msg):
    connection.send_result(msg['id'], await switch_library(hass).snapshot())


def _firmware_retest_rows(hass,local):
    known={(p['device']['manufacturer'].casefold(),p['device']['model'].casefold())
           for p in local if p.get('origin')=='learned' and p.get('device')}
    if not known:
        return []
    try:
        devices=list(dr.async_get(hass).devices.values())
    except (AttributeError,TypeError):
        return []
    info=[]
    for dev in devices[:2000]:
        key=(str(getattr(dev,'manufacturer','') or '').casefold(),str(getattr(dev,'model','') or '').casefold())
        if key not in known:
            continue
        try:
            _,_,settings,_=_device_info_static(hass,dev.id)
            fp=device_fingerprint(dev,_device_entities(hass,dev.id))
            info.append({'id':dev.id,'name':dev.name_by_user or dev.name or dev.model or dev.id,
                         'fingerprint':fp,'modes':None if fp and 'tasmota' in fp['integrations'] else observed_modes(settings)})
        except (AttributeError,TypeError,ValueError,KeyError):
            continue
    return firmware_retests(local,info)


async def _duplicate_reviews(hass, catalog, local):
    official=[row['recipe'] for row in catalog.get('presets',[]) if catalog.get('available')]
    matches=duplicate_recipe_matches(local,official)
    if not matches:
        return []
    ignored=await preset_library(hass).ignored_matches()
    return [{**m,'ignored':m['id'] in ignored} for m in matches]


async def _installed_switch_inventory(hass, devices, metadata, presets):
    """Resolve per-device mappings without querying physical switches or writing.
    Only include devices assigned to a saved LightLayer input or relay output.
    """
    linked=set()
    registry=er.async_get(hass)
    topics={m['topic']:device_id for device_id,m in metadata.items() if m and m.get('topic')}
    for entry in hass.config_entries.async_entries(DOMAIN):
        for zone in _channels(entry):
            for source in zone.get('sources', []):
                if source.get('device_id'):
                    linked.add(source['device_id'])
                if source.get('topic') in topics:
                    linked.add(topics[source['topic']])
                if source.get('entity_id'):
                    entity=registry.async_get(source['entity_id'])
                    owner=getattr(entity,'device_id',None)
                    if isinstance(owner,str):
                        linked.add(owner)
            # A switch may also be used directly as a managed light output.
            for entity_id in [*zone.get('relay_outputs', []),
                              *(eid for eid in zone.get('lights', []) if eid.startswith('switch.'))]:
                owner=getattr(registry.async_get(entity_id),'device_id',None)
                if isinstance(owner,str):
                    linked.add(owner)
    candidates=sorted((dev for dev in devices if dev.id in linked),key=lambda dev:dev.id)
    rows=[]
    for dev in candidates[:250]:
        device_id=dev.id
        try:
            info=await _device_info(hass,device_id,bridge_metadata=metadata.get(device_id))
            fp=info.get('fingerprint')
            eligible=[p for p in presets if fp and fingerprint_key(p['device'])==fingerprint_key(fp)]
            row={k:info.get(k) for k in ('id','name','manufacturer','model','fingerprint','mqtt_topic','relays',
                    'sources','settings','relay_settings','aqara_reported_settings','converter_device','matter_profile','matter_event_entities','entity_markers','channel_count')}
            row['area_id']=getattr(dev,'area_id',None)
            row['presets']=matching_presets(eligible,info)
            row['library_presets']=matching_presets(eligible,info,include_duplicates=True)
            row['advertised_recipes']=advertised_recipes(info)
            row['tasmota_live']=tasmota_configure.is_live(hass,device_id,info.get('tasmota_profile'))
            # The library can explain a matching configuration fingerprint
            # without exposing RESULT routing topics, rule text or GPIO data.
            profile=info.get('tasmota_profile') or {}
            if profile.get('matches'):
                safe=profile.get('settings') or {}
                keys=('SetOption114','SetOption73','SetOption32','SwitchDebounce','ButtonDebounce',
                      *(f'SwitchMode{i}' for i in range(1,9)))
                row['tasmota_configuration']={k:safe[k] for k in keys if k in safe and type(safe[k]) in (bool,int)}
            rows.append(row)
        except (AttributeError,KeyError,ValueError,TypeError):
            rows.append({'id':device_id,'name':getattr(dev,'name_by_user',None) or getattr(dev,'name',None) or device_id,
                         'model':getattr(dev,'model','') or '', 'unavailable':True})
    return {'devices':rows,'truncated':len(candidates)>250,'scope':'lightlayer'}


@websocket_api.websocket_command({vol.Required('type'): f'{DOMAIN}/switch_presets',
                                  vol.Optional('catalog_only'): bool, vol.Optional('backup_only'): bool})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_switch_presets(hass, connection, msg):
    if msg.get('backup_only'):
        library = preset_library(hass)
        async with library.lock:
            recipes, ignored, choices = await library._load_state()
        keys = {preset_key(p) for p in recipes}
        connection.send_result(msg['id'], dict(switch_presets=recipes, ignored_matches=ignored,
            converter_choices={k: v for k, v in choices.items() if k in keys}))
        return
    catalog = await community_catalog(hass)
    local_presets=await preset_library(hass).snapshot()
    presets = [*local_presets, *(p['recipe'] for p in catalog.get('presets',[]))]
    definitions = await converter_catalog(hass)
    mappings = {'matter_catalog': MATTER_MODELS, 'converter_catalog': definitions,
                'presets': [{'id': preset_key(p), **p} for p in presets],
                'converter_reviews': await preset_library(hass).converter_reviews(definitions)}
    if msg.get('catalog_only'):
        connection.send_result(msg['id'], mappings)
        return
    duplicates=await _duplicate_reviews(hass,catalog,local_presets)
    bridge = await read_bridge_devices(hass)
    installed = []
    metadata_by_id = {}
    if bridge is not None:
        try:
            devices = list(dr.async_get(hass).devices.values())
        except (AttributeError,TypeError):
            devices = []
        # Include detach-capable devices even if no action enum is declared.
        indexed = bridge_devices_by_ieee(bridge)
        for dev in devices[:2000]:
            metadata = bridge_device_metadata(indexed,dev)
            profile = metadata['profile'] if metadata else None
            if metadata:
                metadata_by_id[dev.id] = metadata
            if profile and (profile['actions'] or profile['relay_modes']):
                installed.append({'id':dev.id,'name':dev.name_by_user or dev.name or dev.model or dev.id,**profile})
    matter_devices = []
    try:
        matter_registry_devices = list(dr.async_get(hass).devices.values())
    except (AttributeError, TypeError):
        matter_registry_devices = []
    for dev in matter_registry_devices[:2000]:
        info = describe_matter(hass, dev, _device_entities(hass, dev.id))
        if info:
            matter_devices.append(info)
    inventory=await _installed_switch_inventory(hass,matter_registry_devices,metadata_by_id,presets)
    connection.send_result(msg['id'], {'inventory_declined':await inventory_review_decisions(hass).snapshot(),'installed_switches':inventory, **mappings, 'matter_devices':matter_devices, 'converter_devices':installed,
        'converter_bridge_available':bridge is not None,'duplicate_matches':duplicates,
        'firmware_retests':_firmware_retest_rows(hass,local_presets),'verified_firmware_versions':verified_firmware_versions(local_presets),
        'local': await switch_library(hass).snapshot(), 'controls': await control_library(hass).snapshot(), 'community_profiles': catalog['profiles'],
        'community_available': catalog['available']})


@websocket_api.websocket_command({vol.Required('type'):f'{DOMAIN}/inventory_review_decision',
                                 vol.Required('key'):str,vol.Required('signature'):str,
                                 vol.Required('decision'):str})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_inventory_review_decision(hass,connection,msg):
    try:
        rows=await inventory_review_decisions(hass).resolve(msg['key'],msg['signature'],msg['decision'])
        connection.send_result(msg['id'],{'declined':rows})
    except ValueError as exc:
        connection.send_error(msg['id'],'invalid_review',str(exc))


@websocket_api.websocket_command({vol.Required('type'): f'{DOMAIN}/switch_preset_save',
                                 vol.Required('preset'): dict,
                                 vol.Optional('base_preset_id'): str,
                                 vol.Optional('variant_name'): str})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_switch_preset_save(hass, connection, msg):
    try:
        # Clients cannot label a hand-entered recipe as verified or community.
        preset = {**msg['preset'], 'origin':'manual'}
        if 'variant' in preset:
            raise ValueError('Recipe variant identity is assigned by the server.')
        if 'base_preset_id' in msg or 'variant_name' in msg:
            base_id=msg.get('base_preset_id','')
            name=msg.get('variant_name','')
            if not isinstance(base_id,str) or not re.fullmatch(r'[0-9a-f]{20}',base_id) or not isinstance(name,str):
                raise ValueError('Invalid base recipe or variant name.')
            catalog=await community_catalog(hass)
            choices=[*await preset_library(hass).snapshot(),*(p['recipe'] for p in catalog.get('presets',[]))]
            base=next((p for p in choices if preset_key(p)==base_id),None)
            if not base:
                raise ValueError('The base recipe no longer exists. Refresh the library.')
            if base['kind']=='tasmota_action' or preset.get('kind')=='tasmota_action':
                # A local copy cannot claim a different physically observed
                # Tasmota configuration, event decoder or channel. Adjust timing
                # only; hardware changes must use the separate live wizard.
                if base['kind']!='tasmota_action' or any(preset.get(k)!=base[k] for k in
                    ('device','kind','actions','button','domain','edge','gesture','modes','entity_marker')):
                    raise ValueError('Tasmota variants can adjust timing only. Learn changed device settings with the wizard.')
            preset['variant']={'id':uuid4().hex[:20], 'base_id':base_id, 'name':' '.join(name.split())}
        validate_preset(preset)
        await preset_library(hass).save(preset)
    except (ValueError, KeyError, TypeError) as exc:
        connection.send_error(msg['id'], 'invalid_preset', str(exc)); return
    except Exception:
        _LOGGER.warning('Unable to save manual switch preset', exc_info=True)
        connection.send_error(msg['id'], 'storage_error', 'Unable to save preset'); return
    connection.send_result(msg['id'], {'saved':True, 'id':preset_key(preset)})


def _recipe_in_use(hass, preset_id):
    return any(link.get('preset_id')==preset_id
               for entry in hass.config_entries.async_entries(DOMAIN)
               for zone in _channels(entry)
               for link in zone.get('recipe_links',[]))


@websocket_api.websocket_command({vol.Required('type'): f'{DOMAIN}/switch_preset_delete',
                                 vol.Required('preset_id'): str})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_switch_preset_delete(hass, connection, msg):
    try:
        if _recipe_in_use(hass,msg['preset_id']):
            connection.send_error(msg['id'], 'recipe_in_use', 'Apply a replacement recipe to every linked light before removing this recipe.')
            return
        deleted = await preset_library(hass).delete(msg['preset_id'])
    except Exception:
        connection.send_error(msg['id'], 'storage_error', 'Unable to delete preset'); return
    connection.send_result(msg['id'], {'deleted':deleted})


@websocket_api.websocket_command({vol.Required('type'): f'{DOMAIN}/switch_preset_duplicate_resolve',
                                 vol.Required('match_id'): str,
                                 vol.Required('decision'): str})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_switch_preset_duplicate_resolve(hass, connection, msg):
    try:
        catalog=await community_catalog(hass)
        if not catalog['available']:
            raise ValueError('Bundled community catalog unavailable')
        official=[row['recipe'] for row in catalog.get('presets',[])]
        if not re.fullmatch(r'[0-9a-f]{64}',msg['match_id']):
            raise ValueError('Invalid recipe match')
        if msg['decision']=='use_official':
            local=await preset_library(hass).snapshot()
            match=next((m for m in duplicate_recipe_matches(local,official) if m['id']==msg['match_id']),None)
            if match and _recipe_in_use(hass,match['local_id']):
                raise ValueError('Apply the bundled recipe to every linked light before removing the local recipe.')
        result=await preset_library(hass).resolve_duplicate(official,msg['match_id'],msg['decision'])
    except (ValueError,KeyError,TypeError) as exc:
        connection.send_error(msg['id'],'invalid_match',str(exc));return
    except Exception:
        _LOGGER.warning('Unable to resolve duplicate recipe',exc_info=True)
        connection.send_error(msg['id'],'storage_error','Unable to save recipe decision');return
    connection.send_result(msg['id'],result)


@websocket_api.websocket_command({vol.Required('type'): f'{DOMAIN}/converter_mapping_resolve',
                                 vol.Required('match_id'): str,
                                 vol.Required('decision'): str})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_converter_mapping_resolve(hass, connection, msg):
    try:
        if not re.fullmatch(r'[0-9a-f]{64}',msg['match_id']):
            raise ValueError('Invalid converter mapping match')
        result=await preset_library(hass).resolve_converter(
            await converter_catalog(hass),msg['match_id'],msg['decision'])
    except (ValueError,KeyError,TypeError) as exc:
        connection.send_error(msg['id'],'invalid_match',str(exc));return
    except Exception:
        _LOGGER.warning('Unable to save converter mapping preference',exc_info=True)
        connection.send_error(msg['id'],'storage_error','Unable to save converter mapping preference');return
    connection.send_result(msg['id'],result)


@websocket_api.websocket_command({vol.Required('type'): f'{DOMAIN}/learn_phase'})
@websocket_api.require_admin
@callback
def ws_learn_phase(hass, connection, msg):
    session = hass.data.get(DOMAIN, {}).get(SESSIONS_KEY, {}).get(_session_key(connection))
    if session and session.get('tasmota_decoder'):
        session['tasmota_decoder'].reset()
    if session and session.get('capability_source'):
        phase = session['phase']
        if phase not in PHASES or phase == PHASES[-1]:
            connection.send_error(msg['id'], 'invalid_phase', 'Finish the capability test'); return
        session['attempted'].add(phase)
        session['phase'] = 'hold' if phase=='double' and session['capability_source']['kind']=='tasmota_action' else PHASES[PHASES.index(phase)+1]
        connection.send_result(msg['id'], {'phase':session['phase']})
        return
    if not session or not session.get('guided') or session.get('phase') != 'single':
        connection.send_error(msg['id'], 'invalid_phase', 'Start the guided single-press test first'); return
    session['phase'] = 'double'
    connection.send_result(msg['id'], {'phase':'double'})


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/learn_start', vol.Required('device_id'): str,
    vol.Optional('probe_id'): str,
    vol.Optional('test_only', default=False): bool,
    vol.Optional('guided', default=False): bool,
    vol.Optional('remote_role', default=''): str,
    vol.Optional('capability_source', default={}): dict,
    vol.Optional('tasmota_input', default=''): str,
    vol.Optional('window_ms', default=650): int,
    vol.Optional('gap_ms', default=50): int,
    vol.Optional('entity_behavior', default='toggle'): str,
    vol.Optional('press_edges', default={}): dict,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_learn_start(hass, connection, msg):
    """Observe an input for up to 90 seconds, without switching the relay."""
    test_only = msg.get('test_only', False)
    guided = msg.get('guided', False) and not test_only
    window, gap = msg.get('window_ms', 650), msg.get('gap_ms', 50)
    behavior, edges = msg.get('entity_behavior', 'toggle'), msg.get('press_edges', {})
    if (type(window) is not int or not 300 <= window <= 1500
                      or type(gap) is not int or not 0 <= gap <= 200
                      or behavior not in ('toggle', 'follow') or not isinstance(edges, dict)
                      or len(edges) > 300 or any(not isinstance(k, str) or v not in ('both', 'on', 'off') for k, v in edges.items())):
        connection.send_error(msg['id'], 'invalid_timing', 'Invalid double-tap timing or press edge')
        return
    key = _session_key(connection)
    probe = msg.get('probe_id')
    if probe is not None and (not test_only or not re.fullmatch('[a-f0-9]{32}', probe)
                              or msg.get('capability_source')):
        connection.send_error(msg['id'], 'invalid_probe', 'Invalid switch test')
        return
    if probe:
        if hass.data.get(DOMAIN, {}).get(SESSIONS_KEY, {}).get(key):
            connection.send_error(msg['id'], 'busy', 'Finish the existing input session first')
            return
    else:
        _stop_session(hass, key)
    try:
        info = await _device_info(hass, msg['device_id'])
    except ValueError as exc:
        connection.send_error(msg['id'], 'invalid_device', str(exc))
        return
    if msg['device_id'] in tasmota_configure.state(hass)['busy']:
        connection.send_error(msg['id'],'tasmota_busy','Finish Tasmota configuration before learning the switch.')
        return
    from .matter_remote import ROLES
    remote_role = msg.get('remote_role', '')
    if remote_role:
        if remote_role not in ROLES or guided or test_only or 'matter' not in (info.get('fingerprint') or {}).get('integrations', []):
            connection.send_error(msg['id'], 'invalid_remote', 'Choose a native Matter remote and valid physical control')
            return
        info['sources'] = [s for s in info['sources'] if s['kind'] == 'event' and s['entity_id'] in info.get('matter_event_entities', [])]
    tasmota_input=msg.get('tasmota_input','')
    capture_sources=[s for s in info['sources'] if s['kind']!='tasmota_action']
    if tasmota_input:
        profile=info.get('tasmota_profile')
        if ((not guided and not probe) or remote_role or msg.get('capability_source') or not profile or not profile.get('matches')
                or tasmota_input not in info.get('tasmota_inputs',[])):
            connection.send_error(msg['id'],'invalid_tasmota_input','Inspect matching Tasmota configuration and choose a physical input')
            return
        if re.fullmatch(r'Switch[1-8]',tasmota_input):
            capture_sources=[s for s in info['sources'] if s['kind']=='tasmota_action' and s['subtype'].endswith('_l'+tasmota_input[-1])]
        else:
            capture_sources=[s for s in info['sources'] if s.get('entity_id')==tasmota_input and s['kind'] in ('event','entity')]
        if not capture_sources or (not tasmota_input.startswith('Switch') and len(capture_sources)!=1):
            connection.send_error(msg['id'],'invalid_tasmota_input','Choose a single physical input')
            return
    cap_source = None
    if msg.get('capability_source'):
        try:
            if remote_role or guided or test_only:
                raise ValueError('Start a separate capability test')
            cap_source = selected_control(msg['capability_source'],info)
            if cap_source['kind']=='tasmota_action':
                capture_sources=[s for s in info['sources'] if gesture_source_key(s)==gesture_source_key(cap_source)]
        except ValueError as exc:
            connection.send_error(msg['id'],'invalid_control',str(exc));return
    session = {'probe_id':probe, 'capability_source':cap_source, 'attempted':set(), 'advertised':info.get('event_types',{}).get(cap_source.get('entity_id'),[]) if cap_source else [],
               'remote_role': remote_role, 'device_id': msg['device_id'], 'model': info['model'],
               'samples': [], 'timed_samples': [], 'sources': info['sources'],
               'unsubs': [], 'test_only': test_only, 'guided': guided, 'phase':'single' if guided or cap_source else None,
               'info':info if guided else None, 'fingerprint': info.get('fingerprint'),
               'test_scope':test_scope(msg['device_id'], info), 'expires_at':time.monotonic()+TEST_SECONDS,
               'observed_modes': observed_modes(info.get('settings', {})),
               'test_settings': {'window_ms': window, 'gap_ms': gap, 'entity_behavior': behavior,
                                 'press_edges': {k: v for k, v in edges.items() if k in {
                                     s.get('entity_id') for s in info['sources'] if s['kind'] == 'entity'}}}}
    sessions = hass.data.setdefault(DOMAIN, {}).setdefault(SESSIONS_KEY, {})
    # A different start may have completed discovery while this one awaited.
    if probe:
        if hass.data.get(DOMAIN, {}).get(SESSIONS_KEY, {}).get(key):
            connection.send_error(msg['id'], 'busy', 'Finish the existing input session first')
            return
    else:
        _stop_session(hass, key)
    sessions[key] = session
    def add_listener(unsubscribe):
        if sessions.get(key) is session:
            session['unsubs'].append(unsubscribe)
        else:
            unsubscribe()
    try:
        # Start the watchdog before any await. The session itself is the lock.
        add_listener(async_call_later(hass, TEST_SECONDS, lambda _now: _stop_session(hass, key, session)))
        # Drop only the selected switch's queued ordinary press, including other
        # controllers using the same physical device. No test event is replayed.
        for entry_id, zones in list(hass.data.get(DOMAIN, {}).items()):
            if not entry_id.startswith("__") and isinstance(zones, list):
                for zone in [*zones, *hass.data[DOMAIN].get('_standalone', {}).get(entry_id, [])]:
                    zone.cancel_test_input_presses(session['test_scope'])
        def capture(item, action=None):
            if sessions.get(key) is not session or len(session['samples']) >= 300: return
            session['samples'].append(dict(item))
            session['timed_samples'].append({'source':source_identity(item),'input':dict(item),
                                             'action':action or item.get('subtype') or item.get('event_type') or 'state', 'at':time.monotonic(),
                                             'phase':session['phase']})
        # Read raw Zigbee2MQTT actions for this specific device when HA's MQTT
        # device triggers are undiscovered (or not firing). A topic is resolved by
        # exact IEEE address from Zigbee2MQTT bridge metadata, never by display name.
        raw_topic = None if tasmota_input else info.get('mqtt_topic')
        if raw_topic:
            @callback
            def on_raw(message):
                action = action_from_message(message)
                if action:
                    capture({'kind': 'z2m_action', 'topic': raw_topic, 'subtype': action}, action)
            try:
                add_listener(await mqtt.async_subscribe(hass, raw_topic, on_raw))
            except Exception:  # noqa: BLE001 - optional capture fallback
                _LOGGER.warning('Could not monitor Zigbee2MQTT topic %s', raw_topic, exc_info=True)
        raw_tasmota=[s for s in capture_sources if s['kind']=='tasmota_action']
        if raw_tasmota:
            base=raw_tasmota[0]
            decoder=TasmotaGesture(base['subtype'][-1])
            by_action={s['subtype']:s for s in raw_tasmota}
            @callback
            def on_tasmota(message):
                action=decoder.feed(message,time.monotonic())
                if action in by_action:
                    capture(by_action[action],action)
            add_listener(await mqtt.async_subscribe(hass,base['topic'],on_tasmota))
            session['tasmota_decoder']=decoder
        for source in capture_sources:
            if source['kind'] == 'mqtt_device':
                cfg = {'platform': 'device', 'domain': 'mqtt', 'type': 'action',
                       'device_id': source['device_id'], 'subtype': source['subtype']}
                @callback
                def on_action(_variables, item=source):
                    capture(item)
                try:
                    unsub = await mqtt_device_trigger.async_attach_trigger(
                        hass, cfg, on_action,
                        {'name': 'LightLayer panel learning',
                         'trigger_data': {'id': 'panel_learning', 'idx': 0}})
                    add_listener(unsub)
                except (ValueError, KeyError, TypeError):
                    _LOGGER.debug('Could not monitor input candidate %s', source, exc_info=True)
            elif source.get('entity_id'):
                @callback
                def on_state(event, item=source):
                    old, new = event.data.get('old_state'), event.data.get('new_state')
                    if old is None or new is None:
                        return
                    if item['kind'] == 'entity' and valid_transition(old.state, new.state):
                        capture(item,new.state)
                    elif (item['kind'] == 'event' and
                          old.state not in ('unknown', 'unavailable') and
                          new.state not in ('unknown', 'unavailable') and old.state != new.state):
                        event_type = new.attributes.get('event_type')
                        if event_type:
                            capture({**item, 'event_type': str(event_type), 'button': str(new.attributes.get('button', ''))},str(event_type))
                add_listener(async_track_state_change_event(
                    hass, [source['entity_id']], on_state))
        if sessions.get(key) is not session:
            connection.send_error(msg['id'], 'not_running', 'Input test was cancelled or timed out')
            return
        if len(session['unsubs']) <= 1:
            raise ValueError('No input listeners could be started')
        connection.send_result(msg['id'], {'started': True, 'candidates': len(capture_sources),
                                            'channel_count': info['channel_count'],
                                            'mqtt_topic': raw_topic, 'inputs_muted':True})
    except asyncio.CancelledError:
        _stop_session(hass, key, session)
        raise
    except Exception:
        _stop_session(hass, key, session)
        _LOGGER.warning('Unable to start input test', exc_info=True)
        connection.send_error(msg['id'], 'test_failed', 'Could not start physical input test')


@websocket_api.websocket_command({vol.Required('type'): f'{DOMAIN}/learn_status', vol.Optional('probe_id'): str})
@websocket_api.require_admin
@callback
def ws_learn_status(hass, connection, msg):
    session = hass.data.get(DOMAIN, {}).get(SESSIONS_KEY, {}).get(_session_key(connection))
    if msg.get('probe_id'):
        if not session or session.get('probe_id') != msg['probe_id']:
            connection.send_result(msg['id'], {'running': False})
            return
        from .calibration import switch_trace
        connection.send_result(msg['id'], {'running': True, 'trace': switch_trace(
            session['timed_samples'], session['test_settings'])})
        return
    progress = None
    if session and session.get('guided'):
        single = [r for r in session['timed_samples'] if r.get('phase') == 'single']
        double = [r for r in session['timed_samples'] if r.get('phase') == 'double']
        progress = guided_progress(session['info'], single, double,
                                   window_ms=session['test_settings']['window_ms'],
                                   gap_ms=session['test_settings']['gap_ms'],
                                   modes=session['observed_modes'])
    control = None
    if session and session.get('capability_source'):
        control=capability_report(session['capability_source'],session['timed_samples'],session['attempted']|{session['phase']},session['advertised'])
    connection.send_result(msg['id'], {'running': bool(session), 'inputs_muted':bool(session),
                                      'guided_progress':progress, 'control_profile':control,
                                      'count': len(session['samples']) if session else 0,
                                      'samples': session['samples'][-8:] if session else [],
                                      'phase':session.get('phase') if session else None,
                                      'phase_count':sum(r.get('phase') == session.get('phase') for r in session['timed_samples']) if session and session.get('guided') else 0,
                                      'calibration': input_calibration(session.get('timed_samples',[])) if session else [],
                                      'double_test': double_test_report(session['timed_samples'], **session['test_settings'])
                                      if session and session.get('test_only') else None})


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/learn_finish',
    vol.Optional('assigned', default=[]): [dict],
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_learn_finish(hass, connection, msg):
    session = _stop_session(hass, _session_key(connection))
    if not session:
        connection.send_error(msg['id'], 'not_running', 'Start a physical switch test first')
        return
    if session.get('capability_source'):
        report=capability_report(session['capability_source'],session['timed_samples'],session['attempted']|{session['phase']},session['advertised'])
        saved=await control_library(hass).record(report)
        connection.send_result(msg['id'],{'result':'capabilities','sources':[],'control_profile':report,'saved':saved})
        return
    if session.get('remote_role'):
        from .matter_remote import learn_remote
        sources, result = learn_remote(session['samples'], msg['assigned'], session['device_id'], session['remote_role'])
        connection.send_result(msg['id'], {'result': result, 'sources': sources, 'sample_count':len(session['samples']), 'remote': True})
        return
    calibration = input_calibration(session['timed_samples'])
    report = double_test_report(session['timed_samples'], **session['test_settings'])
    profile = await switch_library(hass).record(session.get('fingerprint'), report,
        len(session['samples']), session['test_only'], calibration, session['observed_modes'])
    if session.get('guided'):
        single = [r for r in session['timed_samples'] if r.get('phase') == 'single']
        double = [r for r in session['timed_samples'] if r.get('phase') == 'double']
        if session['phase'] != 'double':
            connection.send_result(msg['id'], {'result':'guided_incomplete', 'sources':[], 'switch_profile':profile})
            return
        preset, sources, result = guided_preset(session['info'], single, double,
            window_ms=session['test_settings']['window_ms'], gap_ms=session['test_settings']['gap_ms'],
            modes=session['observed_modes'])
        if preset:
            try:
                await preset_library(hass).save(preset)
            except Exception:
                _LOGGER.warning('Unable to save learned switch recipe', exc_info=True)
                result = 'device_only'
                preset = None
        duplicate=None
        coverage=None
        versions=[]
        equivalent_ids=[]
        if preset:
            try:
                duplicate=next(iter(await _duplicate_reviews(hass,await community_catalog(hass),[preset])),None)
                coverage=next((r for r in await preset_library(hass).converter_reviews(await converter_catalog(hass))
                               if r['preset_id']==preset_key(preset)),None)
                local=await preset_library(hass).snapshot()
                versions=verified_firmware_versions(local).get(preset_key(preset),[])
                content=recipe_content_key(preset,ignore_firmware=True)
                equivalent_ids=[preset_key(p) for p in local if p['origin']=='learned' and recipe_content_key(p,ignore_firmware=True)==content]
            except Exception:
                _LOGGER.debug('Could not check new recipe for duplicates',exc_info=True)
        connection.send_result(msg['id'], {'result':result, 'guided':True, 'sources':sources,'duplicate_match':duplicate,'converter_review':coverage,'verified_firmware_versions':versions,'equivalent_recipe_ids':equivalent_ids,
            'preset':preset, 'preset_id':preset_key(preset) if preset else None, 'preset_revision':recipe_content_key(preset) if preset else None, 'sample_count':len(session['samples']), 'calibration':calibration,
            'double_test':double_test_report(double, **session['test_settings']), 'switch_profile':profile})
        return
    if session.get('test_only'):
        # A diagnostic session must not learn or link any input, even if the
        # caller supplies an assigned-input list or invokes the normal finish API.
        connection.send_result(msg['id'], {'result': 'test_only', 'sources': [],
            'sample_count': len(session['samples']), 'calibration': calibration,
            'double_test': report, 'switch_profile': profile})
        return
    source, result = learn_input(session['samples'], msg['assigned'], session['sources'])
    # On a decoupled dual relay, relay state transitions are not proof that
    # S1/S2 emitted a physical input event. Do not silently learn the relay.
    if (source and source[0]['kind'] == 'entity' and
            source[0].get('entity_id', '').startswith('switch.') and
            'LLKZMK12LM' in str(session.get('model', '')).upper()):
        source, result = [], 'no_physical_action'
    connection.send_result(msg['id'], {
        'sources': source, 'result': result, 'sample_count': len(session['samples']),
        'used_fallback': bool(source and source[0]['kind'] == 'entity'),
        'used_raw_z2m': bool(source and source[0]['kind'] == 'z2m_action'),
        'calibration': calibration, 'switch_profile': profile,
    })


@websocket_api.websocket_command({vol.Required('type'): f'{DOMAIN}/learn_cancel', vol.Optional('probe_id'): str})
@websocket_api.require_admin
@callback
def ws_learn_cancel(hass, connection, msg):
    if msg.get('probe_id'):
        current = hass.data.get(DOMAIN, {}).get(SESSIONS_KEY, {}).get(_session_key(connection))
        if not current or current.get('probe_id') != msg['probe_id']:
            connection.send_result(msg['id'], {'cancelled': False})
            return
    _stop_session(hass, _session_key(connection))
    connection.send_result(msg['id'], {'cancelled': True})


def _normalized_zone(raw: dict, existing_key: str | None, *, standalone=False) -> dict:
    if not isinstance(raw, dict):
        raise ValueError('Zone must be an object')
    raw = {**raw, 'behaviors': raw.get('behaviors', [])}
    values = deepcopy(PUBLIC_DEFAULTS)
    for key, value in raw.items():
        if key in ALLOWED_SETTINGS:
            values[key] = deepcopy(value)
    for field in ('hide_managed_lights', 'hide_managed_relays', 'default_when_enabled', 'keep_relay_power', 'native_group_commands', 'adaptive_profile_spacing', 'external_notify', 'verify_outputs', 'management_enabled', 'expose_runtime'):
        if type(values[field]) is not bool:
            raise ValueError(f'{field} must be true or false')
    key = existing_key or f'l_{uuid4().hex[:12]}'
    values['key'] = key
    if not isinstance(values['light_preset_id'], str) or not re.fullmatch(r'(?:[a-f0-9]{32})?', values['light_preset_id']):
        raise ValueError('Invalid light preset identifier')
    # None: never modify HA's own Area assignment; '': explicitly clear it.
    # A nonempty string is an existing Home Assistant area_id, not a room name.
    area_id = values.get('area_id')
    if area_id is not None and (not isinstance(area_id, str) or len(area_id) > 128):
        raise ValueError('Invalid Home Assistant Area selection')
    name = values.get('name')
    if not isinstance(name, str) or not name.strip() or len(name) > 90:
        raise ValueError('Enter a zone name (up to 90 characters)')
    for setting, prefix in (('lights', 'light.'), ('relay_outputs', 'switch.')):
        seq = values.get(setting)
        if not isinstance(seq, list) or len(seq) > 40 or any(
                not isinstance(e, str) or len(e) > 255 or not re.fullmatch(re.escape(prefix)+r'[a-z0-9_]+', e) for e in seq):
            raise ValueError(f'Invalid {setting} selection')
        if len(set(seq)) != len(seq):
            raise ValueError(f'Duplicate {setting} entry')
    if not standalone:
        validate_lighting_type(values)
        from .branches import validate_branches
        validate_branches(values)
    elif values.get('branches'):
        raise ValueError('Standalone inputs cannot own branches')
    sources = values.get('sources')
    if not isinstance(sources, list) or len(sources) > 30:
        raise ValueError('Invalid input list')
    for source in sources:
        if not isinstance(source, dict) or source.get('kind') not in ALLOWED_INPUT_KINDS:
            raise ValueError('Invalid physical input')
        if type(source.get('expose_gestures', False)) is not bool:
            raise ValueError('Gesture exposure must be true or false')
        if source.get('gesture_mode', 'auto') not in ('auto', 'native', 'software'):
            raise ValueError('Invalid gesture recognition mode')
        if source.get('preferred_double', 'single') not in ('single','native','software'):
            raise ValueError('Invalid preferred double-click mode')
        if 'auto_source' in source and (source['kind'] not in ('mqtt_device', 'z2m_action')
                                        or not isinstance(source['auto_source'], bool)):
            raise ValueError('Invalid automatic input source preference')
        if source.get('press_edge', 'both') not in ('both', 'on', 'off'):
            raise ValueError('Invalid physical input press edge')
        if 'long_press_ms' in source:
            ms = source['long_press_ms']
            if type(ms) is not int or ms != 0 and not 100 <= ms <= 5000:
                raise ValueError('Invalid long press duration')
        if source['kind'] == 'mqtt_device':
            if (not isinstance(source.get('device_id'), str) or not 1 <= len(source['device_id']) <= 128
                    or not isinstance(source.get('subtype'), str) or not 1 <= len(source['subtype']) <= 128
                    or '|' in source['device_id'] or '|' in source['subtype']):
                raise ValueError('Invalid MQTT action source')
        elif source['kind']=='tasmota_action':
            if (not valid_result_topic(source.get('topic')) or not isinstance(source.get('device_id'),str)
                    or not 1<=len(source['device_id'])<=128 or not isinstance(source.get('subtype'),str)
                    or not re.fullmatch(r'(?:toggle|double|hold|release)_l[1-8]',source['subtype'])):
                raise ValueError('Invalid Tasmota dimmer action source')
        elif source['kind'] == 'z2m_action':
            topic, action = source.get('topic'), source.get('subtype')
            if (not isinstance(topic, str) or not topic.startswith('zigbee2mqtt/')
                    or not 1 <= len(topic) <= 256 or any(c in topic for c in '+#\x00')
                    or topic.endswith('/set') or '/bridge/' in topic
                    or not isinstance(action, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,48}', action)):
                raise ValueError('Invalid Zigbee2MQTT physical-action source')
        elif (not isinstance(source.get('entity_id'), str) or len(source['entity_id']) > 255
              or not re.fullmatch(r'[a-z0-9_]+\.[a-z0-9_]+', source['entity_id'])):
            raise ValueError('Invalid entity input')
        if 'remote_role' in source:
            from .matter_remote import ROLES
            if (source['kind'] != 'event' or not isinstance(source['remote_role'], str)
                    or source['remote_role'] not in ROLES or not source['entity_id'].startswith('event.')
                    or source.get('event_type') or source.get('button')):
                raise ValueError('Invalid native Matter remote input')
            if any(other is not source and isinstance(other, dict)
                   and other.get('entity_id') == source['entity_id'] for other in sources):
                raise ValueError('Matter remote endpoint already assigned')
        for field in ('event_type', 'button', 'device_id'):
            if field in source and (not isinstance(source[field], str) or len(source[field]) > 128 or '|' in source[field]):
                raise ValueError('Invalid input discriminator')
    # The source record is not an arbitrary payload or credentials store.
    source_fields = {
        'mqtt_device': {'kind', 'device_id', 'subtype'},
        'z2m_action': {'kind', 'topic', 'subtype'},
        'tasmota_action': {'kind','device_id','topic','subtype'},
        'entity': {'kind', 'entity_id', 'press_edge', 'device_id', 'long_press_ms'},
        'event': {'kind', 'entity_id', 'device_id', 'event_type', 'button', 'remote_role'},
    }
    values['sources'] = sources = [{k: v for k, v in src.items() if k in source_fields[src['kind']] or k in ('preferred_double', 'expose_gestures', 'gesture_mode', 'auto_source')} for src in sources]
    if len({source_identity(s) for s in sources}) != len(sources):
        raise ValueError('Same physical input selected twice')
    values['recipe_links'] = normalize_links(values.get('recipe_links', []), sources)
    values['rules'] = normalize_rules(values.get('rules', []), sources, values['relay_outputs'])
    roles = values.get('output_roles', {})
    if not isinstance(roles, dict) or len(roles) > 40:
        raise ValueError('Invalid output roles')
    for role, settings in roles.items():
        if (not isinstance(role, str) or not 1 <= len(role) <= 48 or role.strip() != role
                or role in ('__proto__', 'constructor', 'prototype')
                or not isinstance(settings, dict)
                or set(settings) - {'brightness_scale', 'kelvin_offset'}):
            raise ValueError('Invalid output role')
        validate_tuning(settings)
    per_light = values.get('per_light', {})
    if not isinstance(per_light, dict) or len(per_light) > 40:
        raise ValueError('Invalid per-light settings')
    for entity, tuning in per_light.items():
        if entity not in values['lights'] or not isinstance(tuning, dict):
            raise ValueError('Invalid per-light adjustment')
        if 'role' in tuning and (not isinstance(tuning['role'], str) or tuning['role'] not in roles):
            raise ValueError('Unknown output role')
        validate_tuning(tuning)
        if 'library_reference' in tuning:
            from .light_library import validate_reference
            validate_reference(tuning['library_reference'])
        for key in OVERRIDE_KEYS:
            if key in tuning and not isinstance(tuning[key], bool):
                raise ValueError(f'Invalid per-light capability override: {key}')
    values['per_light'] = {eid: {k:v for k,v in tuning.items() if k in ('fade_in','fade_out','fade_strategy','extra_delay_ms','brightness_scale','kelvin_offset','role','library_reference',*OVERRIDE_KEYS)} for eid,tuning in per_light.items()}
    if 'verification' in values and (not isinstance(values['verification'], str) or values['verification'] not in ('legacy','verified','unverified','manual')):
        values.pop('verification')
    for p in ('day', 'evening', 'night'):
        bright = values.get(f'{p}_brightness')
        kelvin = values.get(f'{p}_kelvin')
        if isinstance(bright, bool) or not isinstance(bright, (int, float)) or not 1 <= bright <= 100:
            raise ValueError(f'{p.title()} brightness must be 1–100%')
        if isinstance(kelvin, bool) or not isinstance(kelvin, (int, float)) or not 1800 <= kelvin <= 10000:
            raise ValueError(f'{p.title()} temperature must be 1800–10000 K')
        stamp = values.get(f'{p}_start')
        if not isinstance(stamp, str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?', stamp):
            raise ValueError(f'Invalid {p} start time')
    for key, minimum, maximum in (
        ('double_press_window_ms', 300, 1500), ('double_press_debounce_ms', 0, 200),
        ('power_ready_timeout', 1, 120), ('relay_on_settle_ms', 0, 10000), ('relay_delay_ms', 0, 10000),
        ('fade_in', 0, 60), ('fade_out', 0, 60), ('debounce_ms', 0, 5000),
        ('fade_start_delay_ms', 0, 10000),
        ('delay_ms', 0, 60000), ('startup_ignore_seconds', 0, 60), ('min_brightness', 1, 100),
    ):
        value = values.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not minimum <= value <= maximum:
            raise ValueError(f'{key} is out of range ({minimum}–{maximum})')
    if values.get('schedule_mode') not in ('fixed', 'sun', 'sun_binary', 'illuminance'):
        raise ValueError('Invalid lighting schedule mode')
    for field, choices in (
        ('fade_strategy', ('auto', 'native', 'hybrid', 'two_step', 'software', 'instant')),
        ('profile_apply_mode', ('on_turn_on', 'continuous')),
        ('entity_behavior', ('toggle', 'follow')),
        ('startup_policy', ('adopt', 'restore')),
        ('external_policy', ('adopt', 'ignore', 'enforce')),
        *((f'external_{key}', ('inherit', 'adopt', 'ignore', 'enforce'))
          for key in ('on', 'off', 'brightness', 'temperature')),
    ):
        if values.get(field) not in choices:
            raise ValueError(f'Invalid {field}')
    for field in ('set_color_temperature', 'reverse_off'):
        if type(values.get(field)) is not bool:
            raise ValueError(f'{field} must be true or false')
    for field, low, high in (('verify_attempts', 0, 3), ('verify_timeout', 1, 15),
                             ('verify_brightness_tolerance', 1, 20), ('verify_kelvin_tolerance', 50, 1000),
                             ('scheme_hold_minutes', 1, 1440), ('external_limit', 2, 50), ('external_window', 1, 60)):
        if type(values[field]) is not int or not low <= values[field] <= high:
            raise ValueError(f'{field} must be an integer between {low} and {high}')
    if values['scheme_resume'] not in ('next_on', 'timed', 'manual'):
        raise ValueError('Invalid scheme resume mode')
    from .schedule import normalize_schedule
    values.update(normalize_schedule(values))
    values['behaviors'] = normalize_behaviors(values['behaviors'], values)
    return clean_light(values)


def _normalized_control(raw, key):
    """Reuse the input validator, with no route to a default light or relay action."""
    if not isinstance(raw, dict) or not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,60}', key):
        raise ValueError('Invalid standalone control')
    if not raw.get('sources') or any(raw.get(k) for k in ('lights', 'relay_outputs', 'behaviors')):
        raise ValueError('Standalone controls require inputs and cannot have lighting outputs')
    fields = ('name', 'sources', 'rules', 'entity_behavior', 'debounce_ms', 'double_press_window_ms',
              'double_press_debounce_ms', 'startup_ignore_seconds', 'recipe_links', 'management_enabled')
    values = _normalized_zone({**{k:raw[k] for k in fields if k in raw}, 'lights': [],
                               'default_when_enabled': False}, key, standalone=True)
    control = {k: values[k] for k in fields if k in values}
    control.update(key=key, standalone=True, lights=[], relay_outputs=[], behaviors=[], default_when_enabled=False)
    from .rules import validate_action_references
    validate_action_references(control)
    return control


def _normalized_controls(controls, channels):
    if not isinstance(controls, list) or len(controls) > 40:
        raise ValueError('Expected up to 40 standalone controls')
    keys = {z['key'] for z in channels}
    used = set()
    result = []
    for item in controls:
        control = _normalized_control(item, item.get('key') if isinstance(item, dict) else None)
        groups = {gesture_source_key(source) for source in control['sources']}
        if control['key'] in keys or groups & used:
            raise ValueError('Duplicate standalone control or physical endpoint')
        keys.add(control['key'])
        used.update(groups)
        result.append(control)
    return result


async def _write_control(hass, entry, msg, *, delete=False):
    if not msg.get('revision'):
        raise ValueError('Refresh the controller before editing standalone controls')
    controls = list(_data(entry).get('standalone_controls', []))
    key = msg.get('light_key')
    if key or delete:
        idx = next((i for i, c in enumerate(controls) if c['key'] == key), None)
        if idx is None:
            raise ValueError('Standalone control not found')
        if delete:
            controls.pop(idx)
        else:
            controls[idx] = {**msg['zone'], 'key': key}
    else:
        key = 'c_' + uuid4().hex[:12]
        controls.append({**msg['zone'], 'key': key})
    await _apply_options(hass, entry, {'standalone_controls': _normalized_controls(controls, _channels(entry))})
    return key


def _validate_direct_trigger_feedback(hass, entry, channels, shared):
    """Reject direct self-triggering output loops; state IFs are read-only."""
    registry = er.async_get(hass)
    zones = {z['key']: z for z in channels}
    def watches(rule, target_keys, sources):
        if not rule.get('enabled', True):
            return
        trigger = rule.get('trigger') or {}
        entity = trigger.get('entity_id') if trigger.get('type') in ('entity', 'numeric') else None
        if trigger.get('type') == 'input':
            source = next((s for s in sources if source_identity(s) == trigger.get('source')), {})
            if source.get('kind') == 'entity':
                entity = source.get('entity_id')
        if not entity:
            return
        for key in target_keys:
            zone = zones.get(key, {})
            virtual = registry.async_get_entity_id('light', DOMAIN, zone_unique_id(DOMAIN, entry.entry_id, key))
            if entity == virtual or entity in [*zone.get('lights', []), *zone.get('relay_outputs', [])]:
                raise ValueError(f"Behavior {rule.get('name', '')} watches its own controlled output (feedback loop). Use an IF condition instead.")
    for key, zone in zones.items():
        for rule in zone.get('rules', []):
            watches(rule, [key], zone.get('sources', []))
    all_sources = [s for z in channels for s in z.get('sources', [])]
    for rule in shared:
        watches(rule, zones if rule.get('all_lights') else rule.get('targets', []), all_sources)


async def _apply_options(hass, entry, updates, *, behavior_toggle=False):
    """Apply a validated configuration, restoring it if HA rejects the reload.

    Never overwrite a concurrent change made while the reload was in flight.
    No device commands are issued by this helper.
    """
    if {'managed_lights', 'shared_behaviors', 'standalone_controls', 'lighting_schemes'} & updates.keys():
        current = {**_data(entry), **updates}
        channels = current.get('managed_lights', [])
        controls = _normalized_controls(current.get('standalone_controls', []), channels)
        shared = current.get('shared_behaviors', [])
        from .light_presets import validate_library, validate_rooms
        validate_rooms(current.get('room_defaults', []), current.get('lighting_schemes', []),
                       current.get('light_presets', []))
        preset_ids = validate_library(current.get('light_presets', []), current.get('lighting_schemes', []), _normalized_zone)
        if any(z.get('light_preset_id') and z['light_preset_id'] not in preset_ids for z in channels):
            raise ValueError('Linked light preset no longer exists')
        scene_ids = {scene['id'] for scene in current.get('room_scenes', [])}
        for zone in channels:
            for rule in zone.get('rules', []):
                for action in (rule['action'], *rule.get('extra_actions', [])):
                    if action.get('type')=='room_scene' and action.get('room_scene_id') not in scene_ids:
                        raise ValueError('Selected LightLayer scene no longer exists')
        _validate_direct_trigger_feedback(hass, entry, channels, shared)
        from .control_validation import validate_control_routes
        validate_control_routes(current, channels + controls, er.async_get(hass))
    operations = hass.data.setdefault(DOMAIN, {}).setdefault('pending_options_reloads', set())
    if entry.entry_id in operations:
        raise ValueError('Another configuration save is still reloading. Refresh and try again.')
    previous = deepcopy(dict(entry.options))
    attempted = {**previous, **deepcopy(updates)}
    operations.add(entry.entry_id)
    try:
        hass.config_entries.async_update_entry(entry, options=attempted)
    except BaseException:
        operations.discard(entry.entry_id)
        raise

    async def commit_reload():
        toggles = hass.data[DOMAIN].setdefault('behavior_switch_reloads', set())
        if behavior_toggle:
            toggles.add(entry.entry_id)
        try:
            if not await hass.config_entries.async_reload(entry.entry_id):
                raise RuntimeError('Home Assistant rejected the reload')
        except (Exception, asyncio.CancelledError) as exc:
            if dict(entry.options) != attempted:
                raise ValueError('Reload failed and configuration changed concurrently. Refresh and review HA logs.') from exc
            hass.config_entries.async_update_entry(entry, options=previous)
            try:
                if not await hass.config_entries.async_reload(entry.entry_id):
                    raise RuntimeError('Home Assistant rejected the restored configuration')
            except (Exception, asyncio.CancelledError) as restore_exc:
                _LOGGER.exception('Unable to reload restored LightLayer configuration')
                raise ValueError('Saved settings restored, but the original configuration could not be reloaded. Check HA logs.') from restore_exc
            raise ValueError('Home Assistant could not reload the configuration; previous settings restored.') from exc
        finally:
            toggles.discard(entry.entry_id)
            operations.discard(entry.entry_id)

    task = hass.async_create_task(commit_reload())
    def observe(done):
        if not done.cancelled() and (error := done.exception()) is not None:
            _LOGGER.warning('LightLayer configuration reload did not complete successfully: %s', type(error).__name__)
    task.add_done_callback(observe)
    # A browser disconnect must not interrupt a committed settings/reload transaction.
    await asyncio.shield(task)


async def _write_channels(hass, entry, channels, profiles=None, **extra):
    updates = {'managed_lights': channels, **extra}
    if profiles is not None:
        updates['lighting_schemes'] = profiles
    await _apply_options(hass, entry, updates)



def _eligible_rollout_presets(presets):
    """Only valid, verified recipes with an exact firmware can be bulk applied."""
    eligible = []
    for preset in presets:
        try:
            validate_preset(preset)
            if preset['origin'] in ('learned', 'community') and preset['device']['firmware']:
                eligible.append(preset)
        except (ValueError, KeyError, TypeError):
            continue
    return eligible


async def _rollout_preset(hass, preset_id):
    local = _eligible_rollout_presets(await preset_library(hass).snapshot())
    preset = next((p for p in local if p['origin'] == 'learned' and preset_key(p) == preset_id), None)
    if preset:
        return preset
    catalog = await community_catalog(hass)
    return next((p for p in _eligible_rollout_presets(
        [row['recipe'] for row in catalog.get('presets', [])])
        if p['origin'] == 'community' and preset_key(p) == preset_id), None)


def _firmware_only_difference(actual, target):
    return bool(actual and actual.get('firmware') and target.get('firmware')
        and str(actual['firmware']).casefold() != str(target['firmware']).casefold()
        and fingerprint_key({**actual,'firmware':target['firmware']}) == fingerprint_key(target))


async def _recipe_update_plan(hass, entry, preset_id, exclude, *, preset=None, device_cache=None, allow_firmware_mismatch=False, automatic=False, tasmota_review=False, linked_presets=None):
    """Build a bounded read-only plan from a trusted saved or bundled recipe."""
    if preset is None:
        preset = await _rollout_preset(hass, preset_id)
    if not preset:
        raise ValueError('A verified learned or community recipe with a known firmware revision is required')
    if tasmota_review and (automatic or allow_firmware_mismatch or preset['origin']!='learned'
                         or 'tasmota' not in preset['device']['integrations']):
        raise ValueError('Tasmota rollout requires a learned recipe and matching verified firmware')
    if device_cache is None:
        device_cache = {}
    channels = _channels(entry)
    data = _data(entry)
    revision = _revision(channels, data.get('shared_behaviors', []), data.get('lighting_schemes', []), data.get('standalone_controls', []))
    # A mode change requires replacing the old input set, not bulk-adding
    # another gesture to an incompatible linked profile.
    if linked_presets is None:
        linked_presets = {}
        if any(z.get('recipe_links') for z in channels):
            catalog = await community_catalog(hass)
            linked_presets = {preset_key(p): p for p in [*await preset_library(hass).snapshot(), *(r['recipe'] for r in catalog.get('presets', []))]}
    registry = er.async_get(hass)
    device_ids = set()
    raw_topics = False
    for z in channels:
        if z['key'] == exclude:
            continue
        for source in z.get('sources', []):
            if source['kind'] in ('mqtt_device','tasmota_action') and source.get('device_id'):
                device_ids.add(source['device_id'])
            elif source.get('entity_id'):
                entity = registry.async_get(source['entity_id'])
                if entity and entity.device_id:
                    device_ids.add(entity.device_id)
            elif source['kind'] == 'z2m_action':
                raw_topics = True
        if tasmota_review and not z.get('sources'):
            for output in z.get('relay_outputs',[])+z.get('lights',[]):
                entity=registry.async_get(output)
                if entity and entity.device_id and getattr(entity,'platform','')=='tasmota':
                    device_ids.add(entity.device_id)
    # Raw Z2M topics have no device ID in the source; resolve via the actual HA
    # device registry, then require a real matching topic and endpoint.
    if raw_topics and preset['kind'] in ('z2m_action','mqtt_device'):
        for dev in dr.async_get(hass).devices.values():
            if (str(dev.model or '').casefold() == str(preset['device']['model']).casefold() or
                    (preset['device']['model_id'] and str(getattr(dev,'model_id','') or '').casefold()==preset['device']['model_id'].casefold())):
                device_ids.add(dev.id)
    if len(device_ids) > 250:
        raise ValueError('Too many linked devices; narrow the controller before reviewing')
    matching = []
    for device_id in sorted(device_ids):
        try:
            cached = device_cache.get(device_id)
            if cached is None:
                dev, _, _, _ = _device_info_static(hass, device_id)
                fp = device_fingerprint(dev, _device_entities(hass, device_id))
                cached = device_cache[device_id] = {'fingerprint': fp}
            fp = cached['fingerprint']
            override = _firmware_only_difference(fp, preset['device'])
            if not fp or (fingerprint_key(fp) != fingerprint_key(preset['device'])
                          and not (override and allow_firmware_mismatch)):
                continue
            if 'info' not in cached:
                cached['info'] = await _device_info(hass, device_id)
            info = cached['info']
            actual = info.get('fingerprint')
            override = _firmware_only_difference(actual, preset['device'])
            if not actual or (fingerprint_key(actual) != fingerprint_key(preset['device'])
                              and not (override and allow_firmware_mismatch)):
                continue
            effective = {**preset,'device':{**preset['device'],'firmware':actual['firmware']}} if override else preset
            firmware_exception = {'device':info['name'],'actual':actual['firmware'],
                                  'expected':preset['device']['firmware']} if override else None
            if tasmota_review and not tasmota_configure.is_live(hass,device_id,info.get('tasmota_profile')):
                continue
            variants = recipe_source_variants(effective, info)
            if variants:
                matching.append((info['name'], variants, firmware_exception, info))
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    changes = {}
    candidates = []
    shared_sources={r.get('trigger',{}).get('source') for r in data.get('shared_behaviors',[])
                    if r.get('trigger',{}).get('type')=='input'}
    for original in channels:
        if original['key'] == exclude:
            continue
        new = original
        devices = []
        matched_ids=[]
        summary = {'added': [], 'input_updates': 0, 'rules': [], 'recipe_links': 0}
        exceptions = []
        pending = []
        if tasmota_review:
            summary['replaced']=[]
            summary['new_inputs']=False
        for name, variants, exception, info in matching:
            if tasmota_review and len(variants)==1 and not variants[0]['missing']:
                # Determine actual HA registry ownership, including disabled old
                # native state entities. Do not silently link mixed transports.
                owned=[]
                old_entities=set()
                profile=info.get('tasmota_profile') or {}
                gpio=profile.get('settings',{}).get('template',{}).get('gpio',[])
                one_relay=sum(pin in (*range(224,232),*range(256,264)) for pin in gpio)==1
                owned_outputs=[output for output in new.get('relay_outputs',[])+new.get('lights',[])
                               if (entity:=registry.async_get(output)) and entity.device_id==info['id']
                               and getattr(entity,'platform','')=='tasmota']
                for source in new.get('sources',[]):
                    entity=registry.async_get(source['entity_id']) if source.get('entity_id') else None
                    if source.get('device_id')==info['id'] or (entity and entity.device_id==info['id']):
                        owned.append(source)
                        if (source['kind']=='entity' and entity and entity.device_id==info['id']
                                and getattr(entity,'platform','')=='tasmota'
                                and (source['entity_id'].startswith('binary_sensor.') or
                                     (one_relay and source['entity_id'].startswith('switch.')))):
                            old_entities.add(source['entity_id'])
                if old_entities and preset['kind']=='tasmota_action':
                    proposal=migrate_state_input(new,preset,preset_id,variants[0]['sources'],old_entities,shared_sources,info.get('tasmota_profile')) if len(owned)==1 else None
                    if proposal:
                        new,change=proposal
                        devices.append(name)
                        matched_ids.append(info['id'])
                        for field in ('added','rules','replaced'):
                            summary[field].extend(change[field])
                        summary['input_updates']+=change['input_updates']
                        summary['recipe_links']+=change['recipe_links']
                    # Even when migration was refused, do not add a competing raw binding.
                    continue
                if not owned and owned_outputs:
                    proposal=output_input_proposal(new,preset,preset_id,variants[0]['sources'],profile)
                    if proposal:
                        new,change=proposal
                        devices.append(name)
                        matched_ids.append(info['id'])
                        summary['added'].extend(change['added'])
                        summary['new_inputs']=True
                        summary['recipe_links']+=change['recipe_links']
                    continue
                if preset['kind']=='tasmota_action' and any(source['kind']!='tasmota_action' for source in owned):
                    continue
            eligible=[]
            for variant in variants:
                update=recipe_update_for_zone(new,preset,variant['sources'])
                if update is not None:
                    eligible.append((variant,update))
            # Multiple equivalent transports linked to the same endpoint require
            # manual cleanup; applying either could leave duplicate listeners.
            if len(eligible)!=1:
                continue
            variant,_=eligible[0]
            group = gesture_source_key(variant['sources'][0])
            linked = next((l for l in new.get('recipe_links', []) if l['group'] == group), None)
            previous = linked_presets.get(linked['preset_id']) if linked else None
            if previous and mode_differences(previous.get('modes', {}), observed_modes(info.get('settings', {}))):
                continue  # explicit mapping replacement preview handles this case
            update=linked_recipe_update(new,preset,preset_id,variant['sources'],automatic=automatic,firmware_exception=bool(exception))
            if update is None:
                continue
            if exception:
                exceptions.append(exception)
            if variant['missing']:
                if automatic:
                    continue
                pending.append({'device':name,'actions':variant['missing']})
                continue
            new, change = update
            devices.append(name)
            matched_ids.append(info['id'])
            summary['added'].extend(change['added'])
            summary['input_updates'] += change['input_updates']
            summary['rules'].extend(change['rules'])
            summary['recipe_links'] += change.get('recipe_links', 0)
        if devices or pending:
            candidate = {'key': original['key'], 'name': original['name'], 'devices': devices,
                         'status': 'update' if new != original else 'needs_event' if pending else 'unchanged', 'pending':pending, 'firmware_exceptions':exceptions, **summary}
            if tasmota_review:
                candidate['device_ids']=matched_ids
            if new != original:
                # Reject invalid input/rule combinations without rewriting the rest of the light.
                _normalized_zone(new, original['key'])
                changes[original['key']] = new
            candidates.append(candidate)
    plan_hash = sha256(json.dumps({'revision':revision,'preset':preset,'allow_firmware_mismatch':allow_firmware_mismatch,'automatic':automatic,'tasmota_review':tasmota_review,'changes':changes,'candidates':candidates},sort_keys=True,default=str).encode()).hexdigest()
    return channels, changes, {'revision':revision,'plan_hash':plan_hash,'candidates':candidates,
        'recipe': {'device':preset['device'], 'origin':preset['origin'], 'gesture':preset['gesture'],
                   'kind':preset['kind'], 'actions':preset['actions'], 'entity_marker':preset['entity_marker'],
                   'button':preset['button'], 'domain':preset['domain'], 'edge':preset['edge']}}


async def _recipe_unmatched_devices(hass, channels, preset, exclude, cache, allow_firmware_mismatch=False):
    """Explain same-model devices not eligible for this recipe, without linking them."""
    target = preset['device']
    registry = er.async_get(hass)
    try:
        devices = list(dr.async_get(hass).devices.values())
    except (AttributeError, TypeError):
        return []
    def same_model(dev):
        manufacturer = str(getattr(dev, 'manufacturer', '') or '').casefold()
        model = str(getattr(dev, 'model', '') or '').casefold()
        model_id = str(getattr(dev, 'model_id', '') or '').casefold()
        return manufacturer == target['manufacturer'].casefold() and (
            model == target['model'].casefold() or
            bool(model_id and model_id == target['model_id'].casefold()))
    excluded = []
    for dev in sorted((d for d in devices if same_model(d)), key=lambda d: d.id)[:250]:
        name = dev.name_by_user or dev.name or dev.model or dev.id
        cached = cache.get(dev.id, {})
        fp = cached.get('fingerprint') or device_fingerprint(dev, _device_entities(hass, dev.id))
        if not fp:
            continue
        row = {'name': name, 'firmware':fp['firmware'], 'lights':[]}
        info = cached.get('info')
        override = _firmware_only_difference(fp, target)
        try:
            if info is None and (preset['kind'] == 'z2m_action' or fingerprint_key(fp) == fingerprint_key(target) or override):
                info = await _device_info(hass, dev.id)
        except (ValueError, KeyError, TypeError, AttributeError):
            info = None
        def owned(source):
            if source.get('device_id') == dev.id:
                return True
            if source.get('entity_id'):
                entity = registry.async_get(source['entity_id'])
                return bool(entity and entity.device_id == dev.id)
            return bool(info and info.get('mqtt_topic') and source.get('topic') == info['mqtt_topic'])
        linked = [z for z in channels if any(owned(src) for src in z.get('sources', []))]
        row['lights'] = [z['name'] for z in linked]
        active = [z for z in linked if z['key'] != exclude]
        if not linked:
            row['reason'] = 'not_linked'
        elif not active:
            row['reason'] = 'current_light'
        elif fingerprint_key(fp) != fingerprint_key(target) and not override:
            row['reason'] = 'identity'
            row['differences'] = [{'field':k,'actual':fp.get(k,''),'expected':target.get(k,'')}
                for k in ('model','model_id','firmware','hardware','integrations')
                if str(fp.get(k,'')).casefold() != str(target.get(k,'')).casefold()]
        elif info is None:
            row['reason'] = 'unavailable'
        elif observed_modes(info.get('settings', {})) != preset['modes']:
            row['reason'] = 'input_mode'
            row['actual_modes'] = observed_modes(info.get('settings', {}))
            row['expected_modes'] = preset['modes']
        else:
            effective = {**preset,'device':{**target,'firmware':fp['firmware']}} if override else preset
            variants=recipe_source_variants(effective,info)
            counts=[sum(recipe_update_for_zone(z,preset,v['sources']) is not None for v in variants) for z in active]
            if any(count==1 for count in counts):
                if override and not allow_firmware_mismatch:
                    row['reason'] = 'firmware'
                    row['expected_firmware'] = target['firmware']
                    excluded.append(row)
                continue
            row['reason'] = 'mixed_transport' if any(count>1 for count in counts) else 'endpoint' if variants else 'unresolved'
        excluded.append(row)
    return excluded


async def _tasmota_related_devices(hass, channels, preset, cache, exclude, candidates):
    """List linked same-model devices; never query or write physical MQTT here."""
    registry=er.async_get(hass)
    target=preset['device']
    owners={}
    for zone in channels:
        if zone['key']==exclude:
            continue
        for source in zone.get('sources',[]):
            entity=registry.async_get(source['entity_id']) if source.get('entity_id') else None
            device_id=entity.device_id if entity else source.get('device_id')
            if device_id:
                owners.setdefault(device_id,{})[zone['key']]=zone['name']
        # A light already controlled by a different switch does not need a
        # recipe for its power output. Devices linked as inputs were added above.
        if zone.get('sources'):
            continue
        for output in zone.get('relay_outputs',[])+zone.get('lights',[]):
            entity=registry.async_get(output)
            if entity and entity.device_id and getattr(entity,'platform','')=='tasmota':
                owners.setdefault(entity.device_id,{})[zone['key']]=zone['name']
    results=[]
    for device_id,lights in sorted(owners.items())[:250]:
        try:
            dev,_,_,_=_device_info_static(hass,device_id)
            cached=cache.get(device_id,{})
            fp=cached.get('fingerprint') or device_fingerprint(dev,_device_entities(hass,device_id))
            if not fp or 'tasmota' not in fp['integrations']:
                continue
            if (fp['manufacturer'].casefold()!=target['manufacturer'].casefold()
                    or not (fp['model'].casefold()==target['model'].casefold()
                            or fp['model_id'] and fp['model_id'].casefold()==target['model_id'].casefold())):
                continue
            info=cached.get('info')
            # Read a saved snapshot, not live settings, for a different firmware.
            if info is not None:
                profile=info.get('tasmota_profile')
            else:
                native=[e.entity_id for e in _device_entities(hass,device_id)
                        if getattr(e,'platform','')=='tasmota' and e.domain in ('binary_sensor','event')]
                profile=await tasmota_profiles(hass).get(device_id,fp,native)
            live=tasmota_configure.is_live(hass,device_id,profile)
            results.append({'device_id':device_id,'name':dev.name_by_user or dev.name or dev.model or device_id,
                            'lights':sorted(lights.values()),'settings_state':compare_device_settings(preset,profile,live),
                            'manual_lights':sorted(name for key,name in lights.items() if not any(
                                c['key']==key and device_id in c.get('device_ids',[]) for c in candidates)),
                            'firmware':fp['firmware'],'expected_firmware':target['firmware'],
                            'identity_matches':fingerprint_key(fp)==fingerprint_key(target),
                            'firmware_only_difference':_firmware_only_difference(fp,target),
                            'eligible':tasmota_configure.eligibility(profile['settings'])['eligible'] if profile else None})
        except (ValueError,KeyError,AttributeError,TypeError):
            continue
    return results



async def _linked_mode_drift(hass, channels, presets, cache):
    """Report only a mode difference against the recipe actually linked to an input."""
    registry = er.async_get(hass)
    by_id = {preset_key(p): p for p in presets}
    rows = []
    topic_owners = None
    for zone in channels:
        for link in zone.get('recipe_links', []):
            preset = by_id.get(link['preset_id'])
            if not preset or not preset.get('modes') or link.get('policy') == 'custom':
                continue
            sources = [x for x in zone.get('sources', []) if gesture_source_key(x) == link['group']]
            owners = set()
            for source in sources:
                if source.get('device_id'):
                    owners.add(source['device_id'])
                elif source.get('entity_id'):
                    owner = getattr(registry.async_get(source['entity_id']), 'device_id', None)
                    if owner:
                        owners.add(owner)
                elif source.get('topic'):
                    matched = {k for k, v in cache.items()
                               if (v.get('info') or {}).get('mqtt_topic') == source['topic']}
                    if not matched:
                        if topic_owners is None:
                            topic_owners = {}
                            bridge = await read_bridge_devices(hass)
                            if bridge is not None:
                                indexed = bridge_devices_by_ieee(bridge)
                                for dev in list(dr.async_get(hass).devices.values())[:2000]:
                                    metadata = bridge_device_metadata(indexed, dev)
                                    if metadata and metadata.get('topic'):
                                        topic_owners.setdefault(metadata['topic'], set()).add(dev.id)
                        matched = topic_owners.get(source['topic'], set())
                    if len(matched) == 1:
                        owners.update(matched)
            for owner in sorted(owners):
                try:
                    cached = cache.setdefault(owner, {})
                    if not cached.get('info'):
                        cached['info'] = await _device_info(hass, owner)
                    info = cached['info']
                    differences = mode_differences(preset['modes'], observed_modes(info.get('settings', {})))
                    if differences:
                        rows.append({'key':zone['key'], 'light':zone['name'], 'group':link['group'],
                                     'device_id':owner, 'device':info['name'], 'differences':differences})
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
    return rows


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/recipe_updates_available',
    vol.Required('entry_id'): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_recipe_updates_available(hass, connection, msg):
    """Discover outstanding mappings, including newly bundled release recipes.

    Read-only, no learning/actuation. Reuse device inspections across recipes.
    Locally verified recipes take priority over a release's alternative for
    the same selector; the community variant remains explicitly reviewable.
    """
    try:
        entry = _get_entry(hass, msg['entry_id'])
        catalog = await community_catalog(hass)
        local_presets=await preset_library(hass).snapshot()
        duplicates=await _duplicate_reviews(hass,catalog,local_presets)
        coverage=await preset_library(hass).converter_reviews(await converter_catalog(hass))
        exact_ids={m['local_id'] for m in duplicates}
        coverage_count=sum((r['status']=='covered' and not r['decision'] and r['preset_id'] not in exact_ids)
                           or r['stale'] for r in coverage)
        equivalent_ids={m['official_id'] for m in duplicates}
        local = [p for p in _eligible_rollout_presets(local_presets)
                 if p['origin'] == 'learned']
        community = [p for p in _eligible_rollout_presets(
            [row['recipe'] for row in catalog.get('presets', [])]) if p['origin'] == 'community' and preset_key(p) not in equivalent_ids]
        local_selectors = {preset_key(p) for p in local}
        offers, alternatives, automatic_offers = [], [], []
        updates, pending, firmware_review = set(), set(), set()
        cache = {}
        linked_presets={preset_key(p):p for p in [*local_presets, *(row['recipe'] for row in catalog.get('presets', []))]}
        available_ids=set(linked_presets)
        missing_links=[{'light':z['name'],'key':z['key']} for z in _channels(entry)
                       if any(link['policy']!='custom' and link['preset_id'] not in available_ids for link in z.get('recipe_links', []))]
        for preset in [*local, *community]:
            _, _, preview = await _recipe_update_plan(
                hass, entry, preset_key(preset), '', preset=preset, device_cache=cache, linked_presets=linked_presets)
            changed = {c['key'] for c in preview['candidates'] if c['status'] == 'update'}
            if changed and any(link.get('policy')=='auto' for z in _channels(entry) for link in z.get('recipe_links', [])):
                _, auto_changes, auto_preview = await _recipe_update_plan(hass, entry, preset_key(preset), '',
                    preset=preset, device_cache=cache, automatic=True, linked_presets=linked_presets)
                if auto_changes:
                    automatic_offers.append({'preset_id':preset_key(preset), 'revision':auto_preview['revision'],
                        'plan_hash':auto_preview['plan_hash'], 'light_keys':sorted(auto_changes)[:40]})
            missing = {c['key'] for c in preview['candidates'] if c['pending']}
            exceptions = set()
            if any(_firmware_only_difference(cached['fingerprint'],preset['device']) for cached in cache.values()):
                _, _, expanded = await _recipe_update_plan(hass, entry, preset_key(preset), '',
                    preset=preset, device_cache=cache, allow_firmware_mismatch=True, linked_presets=linked_presets)
                exceptions = {c['key'] for c in expanded['candidates']
                              if c['status'] != 'unchanged' and c['firmware_exceptions']}
            if not changed and not missing and not exceptions:
                continue
            row = {'id':preset_key(preset), **preview['recipe'],
                   'update_count':len(changed), 'needs_event_count':len(missing),
                   'firmware_review_count':len(exceptions)}
            if preset['origin'] == 'community' and preset_key({**preset, 'origin':'learned'}) in local_selectors:
                alternatives.append(row)
                continue
            offers.append(row)
            updates.update(changed)
            pending.update(missing)
            firmware_review.update(exceptions)
        mode_drift = await _linked_mode_drift(hass, _channels(entry), [*local_presets, *(row['recipe'] for row in catalog.get('presets', []))], cache)
        connection.send_result(msg['id'], {'offers':offers, 'alternatives':alternatives, 'automatic_offers':automatic_offers, 'missing_links':missing_links, 'mode_drift':mode_drift,
            'update_count':len(updates), 'needs_event_count':len(pending - updates),
            'firmware_review_count':len(firmware_review),
            'community_available':catalog['available'],'duplicate_count':sum(not m['ignored'] for m in duplicates),'converter_review_count':coverage_count,
            'firmware_retest_count':len({r['device_id'] for r in _firmware_retest_rows(hass,local_presets)})})
    except (ValueError, KeyError, TypeError) as exc:
        connection.send_error(msg['id'], 'invalid_config', str(exc))


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/recipe_updates_preview',
    vol.Required('entry_id'): str,
    vol.Required('preset_id'): str,
    vol.Optional('exclude_light_key', default=''): str,
    vol.Optional('allow_firmware_mismatch', default=False): bool,
    vol.Optional('tasmota_review', default=False): bool,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_recipe_updates_preview(hass, connection, msg):
    try:
        entry = _get_entry(hass,msg['entry_id'])
        preset = await _rollout_preset(hass, msg['preset_id'])
        if preset is None:
            raise ValueError('A verified learned or community recipe with a known firmware revision is required')
        cache = {}
        channels, _, preview = await _recipe_update_plan(hass, entry, msg['preset_id'],
            msg.get('exclude_light_key',''), preset=preset, device_cache=cache,
            allow_firmware_mismatch=msg.get('allow_firmware_mismatch',False), tasmota_review=msg.get('tasmota_review',False))
        if msg.get('tasmota_review'):
            preview['excluded_devices']=[]
            preview['tasmota_devices']=await _tasmota_related_devices(hass,channels,preset,cache,msg.get('exclude_light_key',''),preview['candidates'])
        else:
            preview['excluded_devices'] = await _recipe_unmatched_devices(
                hass, channels, preset, msg.get('exclude_light_key',''), cache, msg.get('allow_firmware_mismatch',False))
        connection.send_result(msg['id'], preview)
    except (ValueError, KeyError, TypeError) as exc:
        connection.send_error(msg['id'], 'invalid_config', str(exc))


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/recipe_updates_apply',
    vol.Required('entry_id'): str,
    vol.Required('preset_id'): str,
    vol.Optional('exclude_light_key', default=''): str,
    vol.Optional('allow_firmware_mismatch', default=False): bool,
    vol.Required('revision'): str,
    vol.Required('plan_hash'): str,
    vol.Required('light_keys'): list,
    vol.Optional('automatic', default=False): bool,
    vol.Optional('tasmota_review', default=False): bool,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_recipe_updates_apply(hass, connection, msg):
    try:
        entry = _get_entry(hass,msg['entry_id'])
        automatic = msg.get('automatic',False)
        if automatic and (msg.get('allow_firmware_mismatch') or msg.get('exclude_light_key')):
            raise ValueError('Automatic updates require an exact device and firmware match')
        channels, changes, preview = await _recipe_update_plan(hass,entry,msg['preset_id'],msg.get('exclude_light_key',''),
            allow_firmware_mismatch=msg.get('allow_firmware_mismatch',False), automatic=automatic, tasmota_review=msg.get('tasmota_review',False))
        data = _data(entry)
        revision = _revision(_channels(entry),data.get('shared_behaviors',[]),data.get('lighting_schemes',[]), data.get('standalone_controls', []))
        if msg['revision'] != preview['revision'] or revision != preview['revision'] or msg['plan_hash'] != preview['plan_hash']:
            raise ValueError('Configuration or device capabilities changed. Review the matching lights again.')
        keys = msg['light_keys']
        if not isinstance(keys,list) or not 1 <= len(keys) <= 40 or any(not isinstance(k,str) for k in keys) or len(set(keys)) != len(keys) or not set(keys) <= changes.keys():
            raise ValueError('Select valid reviewed light updates')
        if (automatic or msg.get('tasmota_review')) and any(time.monotonic() < session.get('expires_at', 0) for session in
                             hass.data.get(DOMAIN, {}).get(SESSIONS_KEY, {}).values()):
            raise ValueError('A physical input test is running. Automatic updates are deferred.')
        channels = [changes[z['key']] if z['key'] in keys else z for z in channels]
        normalize_shared_rules(data.get('shared_behaviors',[]),channels)
        await _write_channels(hass, entry, channels)
        connection.send_result(msg['id'], {'changed':len(keys)})
    except (ValueError, KeyError, TypeError) as exc:
        connection.send_error(msg['id'], 'invalid_config', str(exc))


async def _mapping_switch_options(hass, entry, device_id, light_key, group):
    """Offer explicit, exact-profile replacements without actuating the switch."""
    channels = _channels(entry)
    data = _data(entry)
    shared = deepcopy(data.get('shared_behaviors', []))
    revision = _revision(channels, shared, data.get('lighting_schemes', []), data.get('standalone_controls', []))
    zone = next((z for z in channels if z['key'] == light_key), None)
    if not zone:
        raise ValueError('Light no longer exists')
    old = [s for s in zone.get('sources', []) if gesture_source_key(s) == group]
    if not old:
        raise ValueError('The selected input is no longer linked')
    info = await _device_info(hass, device_id)
    if (info.get('fingerprint') or {}).get('integrations') and 'tasmota' in info['fingerprint']['integrations']:
        raise ValueError('Use the dedicated Tasmota switch setup')
    registry = er.async_get(hass)
    def owns(src):
        if src['kind'] == 'z2m_action':
            return bool(info.get('mqtt_topic') and info['mqtt_topic'] == src.get('topic'))
        if src.get('entity_id'):
            return getattr(registry.async_get(src['entity_id']), 'device_id', None) == device_id
        return src.get('device_id') == device_id
    if not all(owns(src) for src in old):
        raise ValueError('The selected device does not own this input')
    actual_modes = observed_modes(info.get('settings', {}))
    local = await preset_library(hass).snapshot()
    catalog = await community_catalog(hass)
    presets = [*local, *(r['recipe'] for r in catalog.get('presets', []))]
    options, plans, blocked = [], {}, []
    seen = set()
    profile = info.get('converter_device') or {}
    # Use a known single-channel converter only for unlabelled cross-transport
    # changes. The generic inferred channel count can overestimate certainty.
    single_channel = profile.get('vendor') == 'SONOFF' and profile.get('model') == 'ZBMINIR2'
    same_device_other_sources = [s for s in zone['sources'] if gesture_source_key(s) != group and owns(s)]
    for preset in presets:
        try:
            validate_preset(preset)
            if preset['modes'] != actual_modes or not info.get('fingerprint') or fingerprint_key(preset['device']) != fingerprint_key(info['fingerprint']):
                continue
            if preset['origin'] == 'manual' and not actual_modes:
                continue  # Unverified profiles without mode evidence cannot establish compatibility.
            pid = preset_key(preset)
            rev = recipe_content_key(preset)
            if (pid, rev) in seen:
                continue
            seen.add((pid, rev))
            for variant in recipe_source_variants(preset, info):
                resolved = variant['sources']
                if not resolved or not all(owns(src) for src in resolved) or not endpoint_matches(old, resolved, single_channel=single_channel):
                    continue
                if variant['missing']:
                    blocked.append({'recipe':pid, 'message':'Matching recipe needs advertised input events. Perform the gesture and refresh.'})
                    continue
                if any(src['kind']=='z2m_action' and profile.get('action_enum') and src['subtype'] not in profile.get('actions', []) for src in resolved):
                    continue
                if {src['kind'] for src in old} != {src['kind'] for src in resolved} and same_device_other_sources:
                    blocked.append({'recipe':pid,'message':'Changing transport would mix input routes on this device. Review all channels first.'})
                    continue
                try:
                    result = replacement_plan(channels, shared, light_key, group, resolved, pid, rev, preset, single_channel=single_channel)
                    if result is None:
                        continue
                    updated, updated_shared, summary = result
                    target = next(z for z in updated if z['key'] == light_key)
                    checked = _normalized_zone(target, light_key)
                    # Preserve every other saved setting exactly as it was.
                    for field in ('sources', 'rules', 'recipe_links'):
                        target[field] = checked[field]
                    normalize_shared_rules(updated_shared, updated)
                    require_no_new_local_binding_issues(channels, updated, shared, updated_shared,
                        _binding_event_types(hass, updated), exclude=(light_key,))
                    digest = sha256(json.dumps({'entry_revision':revision, 'preset':pid, 'preset_revision':rev,
                        'device':device_id, 'settings':info.get('settings', {}), 'fingerprint':info['fingerprint'],
                        'channels':updated, 'shared':updated_shared},sort_keys=True,default=str).encode()).hexdigest()
                    if digest in plans:
                        continue
                    plans[digest] = (updated, updated_shared)
                    options.append({'plan_hash':digest, 'preset_id':pid, 'origin':preset['origin'],
                        'variant':(preset.get('variant') or {}).get('name',''), 'mode':preset['gesture'],
                        'modes':preset['modes'], **summary})
                except (ValueError, KeyError, TypeError) as exc:
                    blocked.append({'recipe':pid,'message':str(exc)})
        except (ValueError, KeyError, TypeError):
            continue
    options.sort(key=lambda r: (r['origin']!='learned', r['origin']=='manual', r['before'][0]['transport']!=r['after'][0]['transport'], r['preset_id'], r['plan_hash']))
    if revision != _revision(_channels(entry), _data(entry).get('shared_behaviors', []), _data(entry).get('lighting_schemes', []), _data(entry).get('standalone_controls', [])):
        raise ValueError('Configuration changed. Review again.')
    return {'revision':revision, 'device':info['name'], 'light':zone['name'], 'modes':actual_modes,
            'options':options[:40], 'blocked':list(dict.fromkeys(r['message'] for r in blocked))[:15]}, plans


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/mapping_switch_preview',
    vol.Required('entry_id'): str, vol.Required('device_id'): str,
    vol.Required('light_key'): str, vol.Required('group'): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_mapping_switch_preview(hass, connection, msg):
    try:
        entry = _get_entry(hass, msg['entry_id'])
        preview, _ = await _mapping_switch_options(hass, entry, msg['device_id'], msg['light_key'], msg['group'])
        connection.send_result(msg['id'], preview)
    except (ValueError, KeyError, TypeError) as exc:
        connection.send_error(msg['id'], 'invalid_config', str(exc))


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/mapping_switch_apply',
    vol.Required('entry_id'): str, vol.Required('device_id'): str,
    vol.Required('light_key'): str, vol.Required('group'): str,
    vol.Required('revision'): str, vol.Required('plan_hash'): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_mapping_switch_apply(hass, connection, msg):
    try:
        entry = _get_entry(hass, msg['entry_id'])
        preview, plans = await _mapping_switch_options(hass, entry, msg['device_id'], msg['light_key'], msg['group'])
        digest = msg['plan_hash']
        if msg['revision'] != preview['revision'] or digest not in {o['plan_hash'] for o in preview['options']}:
            raise ValueError('The switch settings or light configuration changed. Review again.')
        if any(time.monotonic() < session.get('expires_at', 0) for session in hass.data.get(DOMAIN, {}).get(SESSIONS_KEY, {}).values()):
            raise ValueError('Finish the active physical input test first.')
        channels, shared = plans[digest]
        await _write_channels(hass, entry, channels, shared_behaviors=shared)
        connection.send_result(msg['id'], {'saved':True})
    except (ValueError, KeyError, TypeError) as exc:
        connection.send_error(msg['id'], 'invalid_config', str(exc))


def _binding_event_types(hass, channels):
    result = {}
    for zone in channels:
        for source in zone.get('sources', []):
            if source.get('kind') != 'event' or source.get('event_type'):
                continue
            entity = source.get('entity_id')
            if entity in result:
                continue
            state = hass.states.get(entity)
            types = state.attributes.get('event_types') if state else None
            if isinstance(types, (list, tuple)) and all(isinstance(t, str) for t in types):
                result[entity] = list(types)
    return result


def _review_zone_input_bindings(hass, entry, channels, values, replacements, revision, *, include_options):
    current = _data(entry).get('shared_behaviors', [])
    if replacements and not revision:
        raise ValueError('Reload configuration before changing shared behavior bindings.')
    events = _binding_event_types(hass, channels)
    shared = apply_shared_rebindings(current, channels, replacements, events)
    require_no_new_local_binding_issues(_channels(entry), channels, current, shared, events, exclude=(values['key'],))
    return shared, review_input_bindings(values, channels, shared, events, include_options=include_options)


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/validate_input_bindings',
    vol.Required('entry_id'): str,
    vol.Optional('light_key', default=''): str,
    vol.Required('zone'): dict,
    vol.Optional('revision', default=''): str,
    vol.Optional('shared_input_rebindings', default=[]): [dict],
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_validate_input_bindings(hass, connection, msg):
    try:
        entry = _get_entry(hass, msg['entry_id'])
        channels = _channels(entry)
        data = _data(entry)
        if msg['revision'] and msg['revision'] != _revision(channels, data.get('shared_behaviors', []), data.get('lighting_schemes', []), data.get('standalone_controls', [])):
            raise ValueError('Another browser changed this configuration. Reload before saving.')
        key = msg['light_key']
        previous = next((idx for idx, z in enumerate(channels) if z.get('key') == key), None) if key else None
        if key and previous is None:
            raise ValueError('Zone changed or deleted: refresh before saving')
        # Validate source/zone structure before examining rules with dangling sources.
        values = _normalized_zone({**msg['zone'], 'rules': []}, key or None)
        raw_rules = msg['zone'].get('rules', [])
        if not isinstance(raw_rules, list) or len(raw_rules) > 40:
            raise ValueError('Rules must be a list of at most 40 items')
        values['rules'] = raw_rules
        if previous is None:
            channels.append(values)
        else:
            channels[previous] = values
        _, issues = _review_zone_input_bindings(hass, entry, channels, values, msg['shared_input_rebindings'],
                                                msg['revision'], include_options=True)
        connection.send_result(msg['id'], {'issues': issues})
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        connection.send_error(msg['id'], 'invalid_config', str(exc))


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/save_zone',
    vol.Optional('standalone', default=False): bool,
    vol.Required('entry_id'): str,
    vol.Optional('light_key', default=''): str,
    vol.Required('zone'): dict,
    vol.Optional('profile_id'): str,
    vol.Optional('create_scheme'): str,
    vol.Optional('area_changed'): bool,
    vol.Optional('expected_area'): str,
    vol.Optional('revision', default=''): str,
    vol.Optional('remove_shared_rules', default=[]): [str],
    vol.Optional('shared_input_rebindings', default=[]): [dict],
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save_zone(hass, connection, msg):
    try:
        entry = _get_entry(hass, msg['entry_id'])
        channels = _channels(entry)
        if msg['revision'] and msg['revision'] != _revision(channels, _data(entry).get('shared_behaviors', []), _data(entry).get('lighting_schemes', []), _data(entry).get('standalone_controls', [])):
            raise ValueError('Another browser changed this configuration. Reload before saving.')
        if msg.get('standalone'):
            key = await _write_control(hass, entry, msg)
            connection.send_result(msg['id'], {'saved': True, 'light_key': key})
            return
        key = msg['light_key']
        previous = next((idx for idx, z in enumerate(channels) if z.get('key') == key), None) if key else None
        if key and previous is None:
            raise ValueError('Zone changed or deleted: refresh before saving')
        if msg.get('remove_shared_rules'):
            raise ValueError('Saving a light no longer removes shared behaviors. Review and rebind them instead.')
        values = _normalized_zone({**msg['zone'], 'rules': []}, key or None)
        raw_rules = msg['zone'].get('rules', [])
        if not isinstance(raw_rules, list) or len(raw_rules) > 40:
            raise ValueError('Rules must be a list of at most 40 items')
        values['rules'] = raw_rules
        requested_area = values.get('area_id')
        old_area = channels[previous].get('area_id') if previous is not None else None
        name_changed = previous is not None and channels[previous].get('name') != values['name']
        area_changed = should_update_area(old_area, requested_area)
        area_before = _zone_entity_area(hass,entry.entry_id,key) or '' if previous is not None and 'area_changed' in msg else None
        if 'area_changed' in msg:
            if previous is not None and not msg['area_changed']:
                # Registry owns the area; a stale draft must not move this entity.
                values['area_id'] = area_before
                requested_area = None
                area_changed = False
            elif msg['area_changed'] and requested_area is not None:
                if previous is not None and 'expected_area' in msg and area_before != msg['expected_area'] and requested_area != area_before:
                    raise ValueError('Home Assistant Area changed while editing. Reload before changing it.')
                area_changed = previous is None or requested_area != area_before
            else:
                area_changed = False
        if requested_area and ar.async_get(hass).async_get_area(requested_area) is None:
            raise ValueError('Selected Home Assistant Area no longer exists. Reload the page.')
        if previous is None:
            channels.append(values)
        else:
            channels[previous] = values
        replacements = msg.get('shared_input_rebindings', [])
        rules, issues = _review_zone_input_bindings(hass, entry, channels, values, replacements,
                                                   msg['revision'], include_options=False)
        require_valid_bindings(issues)
        values['rules'] = normalize_rules(raw_rules, values['sources'], values['relay_outputs'])
        rules = normalize_shared_rules(rules, channels)
        profiles = normalize_shared_profiles(_data(entry).get('lighting_schemes', []), channels, DEFAULTS)
        if 'profile_id' in msg:
            profiles = assign_shared_profile(profiles, values['key'], msg['profile_id'])
            profiles = normalize_shared_profiles(profiles, channels, DEFAULTS)
        if 'create_scheme' in msg:
            if msg.get('light_key') or msg.get('profile_id') != '':
                raise ValueError('Create a scheme only for a new light with custom settings')
            fields = (*PROFILE_FIELDS, 'schedule_periods', 'lux_control', 'schedule_season', 'schedule_colors', 'schedule_interpolation', 'set_color_temperature')
            profiles = normalize_shared_profiles([*profiles, {
                'name': msg['create_scheme'], 'targets': [values['key']],
                'settings': {k: values[k] for k in fields if k in values},
            }], channels, DEFAULTS)
        error = validate_channel_targets(channels)
        if error:
            raise ValueError('Conflicting or incomplete outputs: ' + error)
        generated = managed_output_conflicts(channels, er.async_get(hass).async_get)
        if generated:
            raise ValueError('Generated LightLayer entities cannot be physical outputs: ' + ', '.join(generated))
        overlap = output_conflicts(hass.config_entries.async_entries(DOMAIN), entry.entry_id, channels)
        if overlap:
            raise ValueError('Another controller already owns: ' + ', '.join(overlap))
        extra = {'shared_behaviors': rules} if replacements else {}
        setup = _data(entry).get('initial_setup') or {}
        if previous is None and (len(channels) == 1 or setup.get('step') == 'summary') and (
                setup.get('state') in ('new', 'active', 'skipped')):
            extra['initial_setup'] = controller_backup.completed_setup(setup.get('imported', False))
        await _write_channels(hass, entry, channels, profiles if 'profile_id' in msg else None, **extra)
        # HA owns its Area registry. Only modify the zone's virtual entity
        # after the user deliberately changes their Area selection here.
        area_applied = True
        renamed_entity_id = None
        rename_warning = None
        if name_changed:
            try:
                renamed_entity_id = rename_zone_entity(hass, entry.entry_id, values['key'], values['name'])
                if renamed_entity_id is None:
                    rename_warning = "Zone saved, but its HA entity is not registered yet. Rename the entity in HA settings."
            except Exception:
                _LOGGER.exception("Zone saved but HA display name update failed")
                rename_warning = "Zone saved, but HA display name could not be updated. Check HA logs."
        if area_changed and area_before is not None and (_zone_entity_area(hass,entry.entry_id,values['key']) or '') not in (area_before,requested_area):
            area_applied = False
        elif area_changed:
            area_applied = _set_zone_entity_area(
                hass, entry.entry_id, values['key'], requested_area
            )
    except (ValueError, TypeError) as exc:
        connection.send_error(msg['id'], 'invalid_config', str(exc))
        return
    except Exception:  # noqa: BLE001
        _LOGGER.exception('Unable to save LightLayer zone')
        connection.send_error(msg['id'], 'save_failed', 'Home Assistant could not reload this configuration')
        return
    connection.send_result(msg['id'], {'saved': True, 'light_key': values['key'],
                                       'area_applied': area_applied, 'renamed_entity_id': renamed_entity_id,
                                       'rename_warning': rename_warning})


async def _restore_controller(hass, entry, msg, channels, profiles, updates):
    from .scene_runtime import runtime

    async def commit():
        manager = runtime(hass, entry.entry_id)
        if manager and manager.runs:
            raise ValueError('Stop running scenes before restoring')
        if controller_backup.revision(_data(entry)) != msg['full_revision']:
            raise ValueError('Controller changed during restore')
        await _write_channels(hass, entry, channels, profiles, **updates)

    library = preset_library(hass)
    async with library.lock:
        current = await library._load_state()
        merged = controller_backup.merge_library(current, msg['backup'])
        if merged == current:
            await commit()
            return
        await library._save_state(*merged)
        try:
            await commit()
        except BaseException:
            await library._save_state(*current)
            raise



@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/room_defaults',
    vol.Required('entry_id'): str, vol.Required('area_id'): str,
    vol.Required('previous'): [dict], vol.Required('settings'): dict,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_room_defaults(hass, connection, msg):
    """Save defaults without rewriting existing lights."""
    from .light_presets import validate_rooms

    try:
        entry = _get_entry(hass, msg['entry_id'])
        data = _data(entry)
        area = msg['area_id']
        if msg['previous'] != data.get('room_defaults', []):
            raise ValueError('Room defaults changed. Reload first.')
        rows = [r for r in msg['previous'] if r['area_id'] != area]
        if msg['settings']:
            if not area or ar.async_get(hass).async_get_area(area) is None:
                raise ValueError('Room no longer exists')
            rows.append({**msg['settings'], 'area_id': area})
        validate_rooms(rows, data.get('lighting_schemes', []), data.get('light_presets', []))
        await _apply_options(hass, entry, {'room_defaults': rows})
        connection.send_result(msg['id'], {'room_defaults': rows})
    except (ValueError, KeyError, TypeError) as exc:
        connection.send_error(msg['id'], 'invalid_room_defaults', str(exc))


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/light_preset',
    vol.Required('entry_id'): str, vol.Required('light_key'): str,
    vol.Required('name'): str, vol.Required('preset_id'): str,
    vol.Optional('edit'): dict, vol.Optional('preset_revision'): str,
    vol.Required('revision'): str, vol.Optional('review'): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_light_preset(hass, connection, msg):
    """Preview and confirm a saved source or a validated portable patch."""
    from .light_presets import edit_preset, propose

    try:
        entry = _get_entry(hass, msg['entry_id'])
        data = _data(entry)
        if msg['revision'] != _revision(_channels(entry), data.get('shared_behaviors'),
                                        data.get('lighting_schemes'), data.get('standalone_controls')):
            raise ValueError('Light configuration changed. Reload first.')
        if 'edit' in msg:
            if msg.get('preset_revision') != controller_backup.revision(data.get('light_presets', [])):
                raise ValueError('Presets changed. Reload first.')
            updates, changes = edit_preset(data, msg['preset_id'], msg['edit'], _normalized_zone)
        else:
            updates, changes = propose(data, msg['light_key'], msg['name'], msg['preset_id'], _normalized_zone)
        token = controller_backup.revision(dict(data=data, key=msg['light_key'], name=msg['name'],
                                                preset=msg['preset_id'], edit=msg.get('edit')))
        if 'review' not in msg:
            connection.send_result(msg['id'], dict(review=token, changes=changes))
            return
        if msg['review'] != token:
            raise ValueError('Review the updated preset before applying it')
        zones = updates['managed_lights']
        normalize_shared_profiles(updates['lighting_schemes'],zones,DEFAULTS)
        shared = normalize_shared_rules(data.get('shared_behaviors', []),zones)
        require_no_new_local_binding_issues(_channels(entry), zones, shared, shared, _binding_event_types(hass, zones))
        await _apply_options(hass, entry, updates)
        connection.send_result(msg['id'], dict(saved=True))
    except (ValueError, KeyError, TypeError) as exc:
        connection.send_error(msg['id'], 'invalid_preset', str(exc))


def _backup_zones(backup, *, restore_standalone=False):
    """Check the backup envelope and stable keys before previewing or importing."""
    if backup.get('controller_backup') == 1:
        if len(json.dumps(backup, ensure_ascii=False).encode()) > 4_000_000:
            raise ValueError('Controller backup exceeds 4 MB')
    elif len(json.dumps(backup)) > 250_000:
        raise ValueError('Backup is too large (maximum 250 KB)')
    if backup.get('schema_version') != SCHEMA_VERSION:
        raise ValueError('This configuration needs the v4 conversion tool before importing.')
    zones = backup.get('managed_lights')
    if not isinstance(zones, list) or len(zones) > 40 or (not zones and not backup.get('standalone_controls') and not restore_standalone and backup.get('controller_backup') != 1):
        raise ValueError('Select a backup containing lights or standalone controls (up to 40 each)')
    keys = set()
    for zone in zones:
        if not isinstance(zone, dict):
            raise ValueError('Invalid zone in backup')
        key = zone.get('key')
        if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,60}', key):
            raise ValueError('Every imported zone needs a stable key')
        if key in keys:
            raise ValueError('Duplicate zone key in backup')
        keys.add(key)
    return zones


def _zone_with_live_area(registry, entry_id, zone):
    if zone is None:
        return None
    entity_id=registry.async_get_entity_id('light',DOMAIN,zone_unique_id(DOMAIN,entry_id,zone['key']))
    if isinstance(entity_id,str) and (registered:=registry.async_get(entity_id)) is not None:
        area=getattr(registered,'area_id',None)
        if area is None or isinstance(area,str):
            return {**zone,'area_id':area or ''}
    return zone


def _import_light_status(previous, zone):
    """Compare the validated saved light settings, not the current HA device state."""
    if previous is None:
        return 'new'
    try:
        # Apply the same defaults and nested validation as the incoming JSON.
        # Dict equality ignores JSON field ordering; list order is significant.
        old = _normalized_zone(previous, zone['key'])
        if zone.get('area_id') is None:
            # Older backup omits area; preserve HA assignment and omitted field semantics.
            if 'area_id' in zone:
                old['area_id'] = None
            else:
                old.pop('area_id',None)
        return 'unchanged' if old == zone else 'update'
    except (ValueError, KeyError, TypeError):
        # A legacy/invalid current configuration must not be reported unchanged.
        return 'update'


def _import_reference_warnings(hass, registry, devices, *, zones=(), rules=()):
    """Read HA state and registry data; hidden/disabled entities still exist."""
    draft = SimpleNamespace(data={'managed_lights': zones, 'shared_behaviors': rules}, options={})
    warnings = []
    for entity_id in sorted(configured_references(draft)):
        state = hass.states.get(entity_id)
        registered = registry.async_get(entity_id)
        if state is None and registered is None:
            warnings.append({'kind': 'missing_entity', 'id': entity_id})
        elif state is None or state.state in ('unknown', 'unavailable'):
            warnings.append({'kind': 'unavailable_entity', 'id': entity_id})
    device_ids = {source['device_id'] for z in zones for source in z.get('sources', [])
                  if source.get('kind') == 'mqtt_device' and source.get('device_id')}
    for device_id in sorted(device_ids):
        if devices.async_get(device_id) is None:
            warnings.append({'kind': 'missing_device', 'id': device_id})
    return warnings


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/import_preview',
    vol.Required('entry_id'): str,
    vol.Required('backup'): dict,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_import_preview(hass, connection, msg):
    """Read-only new/update/unchanged status and reference checks for a backup."""
    try:
        entry = _get_entry(hass, msg['entry_id'])
        data = _data(entry)
        current = _channels(entry)
        existing = {z['key']: z for z in current}
        backup = msg['backup']
        registry, devices = er.async_get(hass), dr.async_get(hass)
        lights = []
        for raw in _backup_zones(backup):
            zone = _normalized_zone(raw, raw['key'])
            previous = _zone_with_live_area(registry,entry.entry_id,existing.get(zone['key']))
            lights.append({'key': zone['key'], 'existing_name': previous['name'] if previous else None,
                           'status': _import_light_status(previous, zone),
                           'warnings': _import_reference_warnings(hass, registry, devices, zones=[zone])})
        # Shared behaviors have their own entity triggers/actions. Preview only
        # explicit reference fields; optional section validation is deferred to
        # the existing import validator if the user chooses to restore it.
        shared = backup.get('shared_behaviors', [])
        shared_warnings = []
        if isinstance(shared, list):
            for rule in shared:
                if (isinstance(rule, dict) and isinstance(rule.get('targets'), list)
                        and all(isinstance(k, str) for k in rule['targets'])
                        and all(isinstance(rule.get(k, {}), dict) for k in ('trigger', 'action'))):
                    shared_warnings.append(_import_reference_warnings(hass, registry, devices, rules=[rule]))
                else:
                    shared_warnings.append([])
        library_error = ''
        if backup.get('controller_backup') == 1:
            library = preset_library(hass)
            async with library.lock:
                state = await library._load_state()
            try:
                controller_backup.merge_library(state, backup)
            except (ValueError, KeyError, TypeError) as exc:
                library_error = str(exc)
            additional = controller_backup.references(backup)
            shared_warnings.append([{'kind': 'missing_entity', 'id': eid} for eid in sorted(additional)
                                    if hass.states.get(eid) is None and registry.async_get(eid) is None])
        connection.send_result(msg['id'], {'lights': lights, 'existing_keys': list(existing),
            'full_revision': controller_backup.revision(data), 'library_error': library_error,
            'shared_warnings': shared_warnings, 'revision': _revision(current, data.get('shared_behaviors', []), data.get('lighting_schemes', []), data.get('standalone_controls', []))})
    except (ValueError, KeyError, TypeError) as exc:
        connection.send_error(msg['id'], 'invalid_backup', str(exc))


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/import_backup',
    vol.Required('entry_id'): str,
    vol.Required('backup'): dict,
    vol.Optional('full_revision'): str,
    vol.Optional('import_profiles', default=False): bool,
    vol.Optional('import_rules', default=False): bool,
    vol.Optional('import_visibility', default=False): bool,
    vol.Optional('restore_standalone', default=False): bool,
    vol.Optional('revision', default=''): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_import_backup(hass, connection, msg):
    """Merge a backup into ONE existing controller, without creating an entry.

    Zones are merged by their stable keys. Unmentioned existing zones and
    shared behaviors and visibility are preserved unless explicitly selected. No relays/lights are intentionally actuated
    during import or reload. Malformed or colliding backups are rejected.
    """
    try:
        entry = _get_entry(hass, msg['entry_id'])
        data = _data(entry)
        current = _channels(entry)
        if msg['revision'] and msg['revision'] != _revision(
                current, data.get('shared_behaviors', []), data.get('lighting_schemes', []), data.get('standalone_controls', [])):
            raise ValueError('Configuration changed in another session. Reload and retry.')
        backup = msg['backup']
        full = 'full_revision' in msg
        if full:
            if msg['full_revision'] != controller_backup.revision(data):
                raise ValueError('Configuration changed after preview. Review the backup again.')
            msg = dict(msg, restore_standalone=True, import_rules=True, import_profiles=True, import_visibility=True)
        raw_zones = _backup_zones(backup, restore_standalone=msg.get('restore_standalone', False))
        merged = deepcopy(current)
        positions = {z['key']: i for i, z in enumerate(merged)}
        incoming = set()
        renames = []
        rename_warnings = []
        area_moves = []
        area_warnings = []
        registry = er.async_get(hass)
        updates = 0
        created = 0
        unchanged = 0
        for zone in raw_zones:
            key = zone['key']
            incoming.add(key)
            clean = _normalized_zone(zone, key)
            if not full and clean.get('light_preset_id'):
                # Keep the effective settings without importing an unreviewed link.
                if not any(row.get('id') == clean['light_preset_id'] and row in data.get('light_presets', [])
                           for row in backup.get('light_presets', [])):
                    clean['light_preset_id'] = ''
            previous = _zone_with_live_area(registry,entry.entry_id,merged[positions[key]]) if key in positions else None
            if previous is not None and _import_light_status(previous,clean)=='unchanged':
                unchanged += 1
                continue
            area = clean.get('area_id')
            if area and ar.async_get(hass).async_get_area(area) is None:
                raise ValueError(f'Home Assistant Area for {clean["name"]} does not exist')
            if area is not None and (previous is None or previous.get('area_id') != area):
                area_moves.append((key,clean['name'],area,previous.get('area_id') if previous else None))
            if previous is not None and area is None and 'area_id' in previous:
                clean['area_id']=previous['area_id']
            if key in positions:
                if merged[positions[key]].get('name') != clean['name']:
                    renames.append((key, clean['name']))
                merged[positions[key]] = clean
                updates += 1
            else:
                merged.append(clean)
                created += 1
        if full:
            by_key = {z['key']: z for z in merged}
            merged = [by_key[z['key']] for z in raw_zones]
        if len(merged) > 40:
            raise ValueError('A controller supports at most 40 zones')
        error = validate_channel_targets(merged)
        if error:
            raise ValueError('Cannot merge zones: ' + error)
        # Avoid accidentally routing a bulb/relay through two separate LightLayer
        # controller instances (a previously reported duplicate-entry issue).
        generated = managed_output_conflicts(merged, er.async_get(hass).async_get)
        if generated:
            raise ValueError('Generated LightLayer entities cannot be physical outputs: ' + ', '.join(generated))
        overlap = output_conflicts(hass.config_entries.async_entries(DOMAIN), entry.entry_id, merged)
        if overlap:
            raise ValueError('Another controller instance already owns these outputs: '
                             + ', '.join(overlap))
        option_updates = {}
        if full:
            option_updates.update(controller_backup.extra_settings(backup, merged))
            for room in set(controller_backup.scene_rooms(option_updates['room_scenes'])):
                if ar.async_get(hass).async_get_area(room) is None:
                    raise ValueError(f'Scene room no longer exists: {room}')
            option_updates['light_presets'] = backup.get('light_presets', [])
            from .light_presets import validate_rooms
            option_updates['room_defaults'] = backup.get('room_defaults', [])
            for room in validate_rooms(option_updates['room_defaults'], backup.get('lighting_schemes', []),
                                       option_updates['light_presets']):
                if ar.async_get(hass).async_get_area(room) is None:
                    raise ValueError(f'Room no longer exists: {room}')
            option_updates['scene_version'] = uuid4().hex
            if backup.get('home_mode') not in HOME_MODES:
                raise ValueError('Invalid home mode')
            option_updates['home_mode'] = backup['home_mode']
        if msg.get('restore_standalone'):
            if not msg.get('revision') or 'standalone_controls' not in backup:
                raise ValueError('Review the backup before restoring standalone controls')
            option_updates['standalone_controls'] = _normalized_controls(backup['standalone_controls'], merged)
        elif not raw_zones:
            raise ValueError('Select lights or enable standalone control restore')
        rules = data.get('shared_behaviors', [])
        if msg.get('import_rules', False):
            if 'shared_behaviors' not in backup:
                raise ValueError('Backup does not contain shared behaviors')
            rules = (normalize_shared_rules(backup['shared_behaviors'], merged) if full else
                     merge_imported_rules(rules, backup['shared_behaviors'], merged, incoming))
            option_updates['shared_behaviors'] = rules
        else:
            normalize_shared_rules(rules, merged)
        profiles = [] if full else normalize_shared_profiles(data.get('lighting_schemes', []), merged, DEFAULTS)
        if msg.get('import_profiles', False):
            if 'lighting_schemes' not in backup:
                raise ValueError('Backup does not contain lighting schemes')
            profiles = (normalize_shared_profiles(backup['lighting_schemes'], merged, DEFAULTS) if full else
                        merge_imported_profiles(profiles, backup['lighting_schemes'], merged, incoming, DEFAULTS))
        visibility_warnings = []
        if msg.get('import_visibility', False):
            if 'visibility_policy' not in backup:
                raise ValueError('Backup does not contain a visibility policy')
            if incoming != {light['key'] for light in merged}:
                raise ValueError('Importing a controller-wide visibility policy requires a backup of all lights in this controller')
            policy = normalize_visibility_policy(backup['visibility_policy'])
            # Registry IDs are installation-specific. Never apply an override to
            # an unrelated HA entity, even if a backup has been edited.
            from types import SimpleNamespace
            draft = SimpleNamespace(entry_id=entry.entry_id, data={**data,
                'managed_lights': merged, 'shared_behaviors': rules,
                'visibility_policy': policy}, options={})
            allowed = {r['registry_id'] for r in visibility_inventory(draft, er.async_get(hass)) if r['registry_id']}
            ignored = set(policy['overrides']) - allowed
            if ignored:
                visibility_warnings.append(f'{len(ignored)} unmatched registry visibility exception(s) omitted')
            policy['overrides'] = {k:v for k,v in policy['overrides'].items() if k in allowed}
            option_updates['visibility_policy'] = policy
        # A full backup can itself be a checkpoint taken before adding the first light.
        if ((full and merged and (option_updates.get('initial_setup') or {}).get('state') != 'completed')
                or (not full and raw_zones and not current)):
            option_updates['initial_setup'] = controller_backup.completed_setup(True)
        # Keep identical lights intact. They remain selected for any explicitly
        # requested shared-section restore; a light-only no-op needs no reload.
        if full:
            await _restore_controller(hass, entry, msg, merged, profiles, option_updates)
        elif created or updates or option_updates or msg.get('import_profiles', False):
            await _write_channels(hass, entry, merged, profiles if msg.get('import_profiles', False) else None, **option_updates)
        for key, name in renames:
            try:
                if not rename_zone_entity(hass, entry.entry_id, key, name):
                    rename_warnings.append(name)
            except Exception:
                _LOGGER.exception('Imported zone saved but HA entity rename failed')
                rename_warnings.append(name)
        for key,name,area,before in area_moves:
            try:
                current_area=_zone_entity_area(hass,entry.entry_id,key) or ''
                if before is not None and current_area not in (before,area):
                    area_warnings.append(name)
                elif not _set_zone_entity_area(hass,entry.entry_id,key,area):
                    area_warnings.append(name)
            except Exception:
                _LOGGER.warning('Imported zone saved but HA Area assignment failed',exc_info=True)
                area_warnings.append(name)
    except (ValueError, KeyError, TypeError) as exc:
        connection.send_error(msg['id'], 'invalid_backup', str(exc))
        return
    except Exception:
        _LOGGER.exception('Unable to import LightLayer backup')
        connection.send_error(msg['id'], 'import_failed', 'Home Assistant could not apply backup')
        return
    connection.send_result(msg['id'], {'merged': True, 'created': created,
                                       'updated': updates, 'unchanged': unchanged, 'total': len(merged), 'profiles_imported': bool(msg.get('import_profiles', False)),
                                       'rules_imported': bool(msg.get('import_rules', False)),
                                       'visibility_imported': bool(msg.get('import_visibility', False)),
                                       'visibility_warnings': visibility_warnings, 'rename_warnings': rename_warnings,'area_warnings':area_warnings})


def _removal_options(entry, channels, keys):
    remain = [z for z in channels if z.get('key') not in keys]
    data = _data(entry)
    rules = []
    for rule in data.get('shared_behaviors', []):
        targets = [key for key in rule.get('targets', []) if key not in keys]
        if targets or rule.get('all_lights'):
            rules.append({**rule, 'targets': targets})
    profiles = [{**profile, 'targets': [key for key in profile.get('targets', []) if key not in keys]}
                for profile in data.get('lighting_schemes', [])]
    normalize_shared_rules(rules, remain)
    normalize_shared_profiles(profiles, remain, DEFAULTS)
    return dict(managed_lights=remain, shared_behaviors=rules, lighting_schemes=profiles)


async def _remove_zones(hass, entry, channels, keys):
    await _apply_options(hass, entry, _removal_options(entry, channels, keys))


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/delete_zone',
    vol.Optional('standalone', default=False): bool,
    vol.Required('entry_id'): str, vol.Required('light_key'): str,
    vol.Optional('revision', default=''): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_delete_zone(hass, connection, msg):
    try:
        entry = _get_entry(hass, msg['entry_id'])
        channels = _channels(entry)
        if msg['revision'] and msg['revision'] != _revision(channels, _data(entry).get('shared_behaviors', []), _data(entry).get('lighting_schemes', []), _data(entry).get('standalone_controls', [])):
            raise ValueError('Another browser changed this configuration. Reload before deleting.')
        if msg.get('standalone'):
            await _write_control(hass, entry, msg, delete=True)
            connection.send_result(msg['id'], {'deleted': True})
            return
        if msg['light_key'] not in {z.get('key') for z in channels}:
            raise ValueError('Zone not found')
        await _remove_zones(hass, entry, channels, {msg['light_key']})
    except (ValueError, TypeError) as exc:
        connection.send_error(msg['id'], 'invalid_config', str(exc))
        return
    except Exception:  # noqa: BLE001
        _LOGGER.exception('Unable to delete LightLayer zone')
        connection.send_error(msg['id'], 'delete_failed', 'Could not reload the configuration')
        return
    connection.send_result(msg['id'], {'deleted': True})


def _restore_removed(hass, entry, channels, receipt):
    """Restore removed rows only if all affected memberships still match."""
    data = _data(entry)
    restored = list(channels)
    if any(z['key'] in receipt['keys'] for z in restored):
        raise ValueError('A removed light has been recreated. Cannot undo.')
    for index, zone in receipt['removed']:
        restored.insert(index, zone)
    if len(restored) > 40 or validate_channel_targets(restored) or managed_output_conflicts(
            restored, er.async_get(hass).async_get) or output_conflicts(
                hass.config_entries.async_entries(DOMAIN), entry.entry_id, restored):
        raise ValueError('Restored lights conflict with current outputs.')
    updates = {'managed_lights': restored}
    for field in ('shared_behaviors', 'lighting_schemes'):
        current = data.get(field, [])
        if current != receipt['after'][field]:
            raise ValueError('Shared settings changed since removal. Cannot undo.')
        updates[field] = receipt['before'][field]
    normalize_shared_rules(updates['shared_behaviors'], restored)
    normalize_shared_profiles(updates['lighting_schemes'], restored, DEFAULTS)
    return updates


def _apply_management(hass, entry, channels, changes, runtime, enabled):
    """Apply one synchronous batch. Roll back flags if a runtime rejects it."""
    if not changes:
        return
    previous = dict(entry.options)
    for z in changes:
        z['management_enabled'] = enabled
    hass.config_entries.async_update_entry(entry, options={**previous, 'managed_lights': channels})
    attempted = []
    try:
        for zone in changes:
            target = runtime[zone['key']]
            attempted.append(target)
            target.set_management_enabled(enabled)
    except Exception:
        hass.config_entries.async_update_entry(entry, options=previous)
        for target in reversed(attempted):
            try:
                target.set_management_enabled(not enabled)
            except Exception:
                _LOGGER.exception('Could not roll back light management state')
        raise



@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/manage_lights',
    vol.Required('entry_id'): str,
    vol.Optional('preview'): bool,
    vol.Optional('token'): str,
    vol.Required('light_keys'): list,
    vol.Required('operation'): str,
    vol.Required('revision'): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_manage_lights(hass, connection, msg):
    """Revision-checked selected-light edits; pause does not reload other lights."""
    try:
        entry = _get_entry(hass, msg['entry_id'])
        channels = _channels(entry)
        data = _data(entry)
        if msg['revision'] != _revision(channels, data.get('shared_behaviors', []), data.get('lighting_schemes', []), data.get('standalone_controls', [])):
            raise ValueError('Another browser changed this configuration. Reload before saving.')
        keys = msg['light_keys']
        if not isinstance(keys, list) or not 1 <= len(keys) <= 40 or any(not isinstance(k, str) or not k for k in keys) or len(set(keys)) != len(keys):
            raise ValueError('Select valid managed lights')
        keys = set(keys)
        operation = msg['operation']
        store = hass.data.setdefault(DOMAIN, {})
        if entry.entry_id in store.get('pending_options_reloads', ()):
            raise ValueError('Configuration is still reloading. Refresh and retry.')
        receipts = store.setdefault('management_undo', {})
        undo = operation == 'undo'
        preview = msg.get('preview', False)
        receipt = receipts.get(entry.entry_id) if undo else {'keys':keys, 'operation':operation}
        if undo:
            if not receipt or receipt['token'] != msg.get('token') or keys != receipt['keys']:
                raise ValueError('The last batch is no longer available.')
            operation = receipt['operation']
        rows = []
        if operation == 'remove' and undo:
            updates = _restore_removed(hass, entry, channels, receipt)
            rows = [{'name':z['name'], 'status':'restore'} for _, z in receipt['removed']]
            if not preview:
                await _apply_options(hass, entry, updates)
            count = len(rows)
        elif not keys <= {z.get('key') for z in channels}:
            raise ValueError('Selected light no longer exists')
        elif operation == 'remove':
            removed = [(i,z) for i,z in enumerate(channels) if z['key'] in keys]
            rows = [{'name':z['name'], 'status':'remove'} for _,z in removed]
            updates = _removal_options(entry, channels, keys)
            if not preview:
                receipt.update(removed=removed, before={k:data.get(k, []) for k in
                    ('shared_behaviors','lighting_schemes')}, after=updates)
                await _apply_options(hass, entry, updates)
            count = len(keys)
        elif operation in ('enable', 'disable'):
            enabled = (operation == 'enable') != undo
            runtime = {z._settings['key']: z for z in store.get(entry.entry_id, [])}
            changes = []
            for z in channels:
                if z['key'] not in keys:
                    continue
                status = 'skip'
                outputs = (z.get('lights', []), z.get('relay_outputs', []))
                if undo and outputs != receipt['outputs'][z['key']]:
                    rows.append({'name':z['name'], 'status':'conflict'})
                    continue
                if z.get('management_enabled', True) != enabled:
                    if z['key'] not in runtime:
                        status = 'unavailable'
                    else:
                        status = 'enable' if enabled else 'disable'
                        changes.append(z)
                rows.append({'name':z['name'], 'status':status})
            count = len(changes)
            if not preview:
                if any(row['status']=='unavailable' for row in rows):
                    raise ValueError('Selected light runtime is unavailable; reload and try again.')
                _apply_management(hass, entry, channels, changes, runtime, enabled)
                if not undo:
                    receipt['keys'] = {z['key'] for z in changes}
                    receipt['outputs'] = {z['key']:(z.get('lights', []), z.get('relay_outputs', []))
                                          for z in changes}
        else:
            raise ValueError('Invalid light management operation')
        if preview:
            connection.send_result(msg['id'], {'rows':rows, 'changed':count})
            return
        result = {'changed':count, 'operation':msg['operation']}
        if undo:
            receipts.pop(entry.entry_id, None)
        elif count:
            receipt['token'] = uuid4().hex
            receipts[entry.entry_id] = receipt
            result.update(token=receipt['token'], keys=sorted(receipt['keys']))
    except (ValueError, TypeError, KeyError) as exc:
        connection.send_error(msg['id'], 'invalid_config', str(exc))
        return
    except Exception:
        _LOGGER.exception('Unable to manage selected LightLayer lights')
        connection.send_error(msg['id'], 'management_failed', 'Could not apply selected light changes. Refresh and check HA logs.')
        return
    connection.send_result(msg['id'], result)


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/save_shared',
    vol.Required('entry_id'): str,
    vol.Required('rules'): list,
    vol.Required('profiles'): list,
    vol.Optional('revision', default=''): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save_shared(hass, connection, msg):
    """Atomically update rules and shared settings without actuating outputs."""
    try:
        entry = _get_entry(hass, msg['entry_id'])
        channels = _channels(entry)
        previous = _data(entry)
        if (msg['revision'] and msg['revision'] !=
                _revision(channels, previous.get('shared_behaviors', []), previous.get('lighting_schemes', []), previous.get('standalone_controls', []))):
            raise ValueError('Settings changed in another browser. Reload to continue.')
        rules = normalize_shared_rules(msg['rules'], channels)
        require_valid_bindings(review_input_bindings({}, channels, rules,
            _binding_event_types(hass, channels), include_local=False, include_options=False))
        require_no_new_local_binding_issues(channels, channels, previous.get('shared_behaviors', []), rules,
            _binding_event_types(hass, channels))
        profiles = normalize_shared_profiles(msg['profiles'], channels, DEFAULTS)
        await _apply_options(hass, entry, dict(shared_behaviors=rules, lighting_schemes=profiles))
    except (ValueError, KeyError, TypeError) as exc:
        connection.send_error(msg['id'], 'invalid_config', str(exc))
        return
    except Exception:  # noqa: BLE001
        _LOGGER.exception('Unable to save LightLayer shared settings')
        connection.send_error(msg['id'], 'save_failed', 'Home Assistant could not apply the shared configuration')
        return
    connection.send_result(msg['id'], {'saved': True, 'rules': len(rules), 'profiles': len(profiles)})


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/remove_controller',
    vol.Required('entry_id'): str,
    vol.Required('confirmation'): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_remove_controller(hass, connection, msg):
    """Remove a single HA config entry after explicit UI confirmation.

    Never remove custom integration files, change relay state or delete other
    controller entries. Native HA entry removal handles virtual entities.
    """
    try:
        entry = _get_entry(hass, msg['entry_id'])
        if msg['confirmation'] != f'REMOVE {entry.entry_id}':
            raise ValueError('Confirmation does not match the selected controller')
        await hass.config_entries.async_remove(entry.entry_id)
    except (ValueError, TypeError) as exc:
        connection.send_error(msg['id'], 'invalid_request', str(exc))
        return
    except Exception:
        _LOGGER.exception('Unable to remove LightLayer entry')
        connection.send_error(msg['id'], 'remove_failed', 'Home Assistant could not remove this controller; see logs')
        return
    connection.send_result(msg['id'], {'removed': True})


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/home_mode', vol.Required('entry_id'): str,
    vol.Required('mode'): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_home_mode(hass, connection, msg):
    try:
        entry = _get_entry(hass, msg['entry_id'])
        changed = set_home_mode(hass, entry, msg['mode'])
    except ValueError as exc:
        connection.send_error(msg['id'], 'invalid_mode', str(exc)); return
    connection.send_result(msg['id'], {'mode': home_mode(entry), 'changed': changed})


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/wake_test',
    vol.Required('entry_id'): str, vol.Required('light_key'): str,
    vol.Required('behavior_id'): str, vol.Required('action'): str,
    vol.Optional('plan_id'): str, vol.Optional('confirm'): bool, vol.Optional('test_id'): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_wake_test(hass, connection, msg):
    """Test only the saved wake-up and outputs of the selected loaded light."""
    try:
        entry = _get_entry(hass, msg['entry_id'])
        zones = hass.data.get(DOMAIN, {}).get(entry.entry_id, [])
        zone = next((z for z in zones if z._settings.get('key', 'l1') == msg['light_key']), None)
        if zone is None:
            raise ValueError('Zone is not loaded')
        result = zone._wake_test.request(_session_key(connection), msg)
    except ValueError as exc:
        connection.send_error(msg['id'], 'invalid_wake_test', str(exc))
        return
    connection.send_result(msg['id'], result)


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/cancel_sleep_fade',
    vol.Required('entry_id'): str, vol.Required('light_key'): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_cancel_sleep_fade(hass, connection, msg):
    try:
        entry = _get_entry(hass, msg['entry_id'])
    except ValueError as exc:
        connection.send_error(msg['id'], 'invalid_entry', str(exc)); return
    zones = hass.data.get(DOMAIN, {}).get(entry.entry_id, [])
    zone = next((z for z in zones if z._settings.get('key', 'l1') == msg['light_key']), None)
    if zone is None:
        connection.send_error(msg['id'], 'unknown_zone', 'Zone is not loaded'); return
    changed = zone.cancel_sleep_fade('user_cancel')
    connection.send_result(msg['id'], {'cancelled': changed, **zone._sleep_snapshot()})


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/activity', vol.Required('entry_id'): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_activity(hass, connection, msg):
    try:
        entry = _get_entry(hass, msg['entry_id'])
    except ValueError as exc:
        connection.send_error(msg['id'], 'invalid_entry', str(exc)); return
    activity = journal(hass, entry.entry_id)
    zones = hass.data.get(DOMAIN, {}).get(entry.entry_id, [])
    connection.send_result(msg['id'], {'events': list(activity.events) if activity else [],
                                      'zones': [z.diagnostic_snapshot() for z in zones]})


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/debug_report', vol.Required('entry_id'): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_debug_report(hass, connection, msg):
    try:
        entry = _get_entry(hass, msg['entry_id'])
    except ValueError as exc:
        connection.send_error(msg['id'], 'invalid_entry', str(exc)); return
    catalog = await community_catalog(hass)
    connection.send_result(msg['id'], build_debug_report(hass, entry, _channels(entry),
        switch_profiles=await switch_library(hass).snapshot(),
        community_catalog={'schema_version': catalog['schema_version'], 'available': catalog['available'],
                           'profile_count': len(catalog['profiles'])},
        switch_presets=await preset_library(hass).snapshot()))


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/conflicts', vol.Required('entry_id'): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_conflicts(hass, connection, msg):
    """Potential conflicts, not an exhaustive program analysis of HA automations."""
    try:
        entry = _get_entry(hass, msg['entry_id'])
    except ValueError as exc:
        connection.send_error(msg['id'], 'invalid_entry', str(exc)); return
    owners = output_owners((e.entry_id, _channels(e)) for e in hass.config_entries.async_entries(DOMAIN))
    own = {eid: links for eid, links in owners.items() if any(x['entry'] == entry.entry_id for x in links)}
    registry, devices = er.async_get(hass), dr.async_get(hass)
    matches = {}
    def add(automation_id, target, via):
        if not hass.states.is_state(automation_id, 'on'): return
        matches.setdefault(automation_id, {}).setdefault(target, set()).add(via)
    metadata = {}
    for eid in own:
        entity = registry.async_get(eid)
        dev = devices.async_get(entity.device_id) if entity and entity.device_id else None
        metadata[eid] = (entity.device_id if entity else None, (entity.area_id if entity else None) or (dev.area_id if dev else None))
    status = 'available'
    actions = {}
    try:
        from homeassistant.components import automation
        for eid, (device_id, area_id) in metadata.items():
            for aid in automation.automations_with_entity(hass, eid): add(aid,eid,'entity reference')
            if device_id:
                for aid in automation.automations_with_device(hass, device_id): add(aid,eid,'device reference')
            if area_id:
                for aid in automation.automations_with_area(hass, area_id): add(aid,eid,'area reference')
        from .conflict_scan import references
        for state in hass.states.async_all('automation'):
            if state.state != 'on' or not state.entity_id.startswith('automation.'):
                continue
            try:
                actions[state.entity_id] = references(automation, 'automation', hass, state.entity_id)
            except (KeyError, AttributeError, TypeError, ValueError):
                status = 'partial'
    except Exception:
        status = 'partial'; _LOGGER.debug('Some automation references could not be inspected', exc_info=True)
    context = {}
    try:
        from .conflict_scan import collect_context, direct_calls
        try:
            calls, partial = await direct_calls(hass, registry, actions)
            if partial:
                status = 'partial'
        except Exception:
            calls = {}
            status = 'partial'
        context = collect_context(hass, registry, devices, metadata, actions, calls)
        if context.pop('partial', False):
            status = 'partial'
        for path in context['paths']:
            root = path['path'][0]
            if root.startswith('automation.') and path['target'] in own:
                add(root, path['target'], ' → '.join(path['path'][1:]) or 'entity reference')
    except Exception:
        status = 'partial'
        _LOGGER.debug('Optional target inspection incomplete', exc_info=True)
    rows = []
    for aid, targets in sorted(matches.items()):
        state = hass.states.get(aid)
        rows.append({'automation':aid, 'name': state.name if state else aid,
                     'targets': [{'entity':eid,'via':sorted(via),'zones':own[eid]} for eid, via in sorted(targets.items())]})
    collisions = [{'entity': eid, 'owners': links} for eid, links in own.items() if len(links)>1]
    unavailable = [eid for eid in own if (s := hass.states.get(eid)) is None or s.state in ('unknown','unavailable')]
    connection.send_result(msg['id'], {**context,'status':status,'automations':rows,'collisions':collisions,'unavailable':unavailable})


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/simulate', vol.Required('entry_id'): str,
    vol.Required('rules'): list, vol.Required('rule_index'): int,
    vol.Optional('mode', default='current'): str,
    vol.Optional('profile', default='current'): str,
    vol.Optional('light_state', default='current'): str,
    vol.Optional('gesture', default='toggle'): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_simulate(hass, connection, msg):
    """Dry run a draft rule as if its trigger occurred. No services/tasks/events.

    This is condition/command planning, not a radio or physical transition test.
    """
    try:
        entry = _get_entry(hass, msg['entry_id'])
        zones = _channels(entry)
        rules = normalize_shared_rules(msg['rules'], zones)
        index = msg['rule_index']
        if not 0 <= index < len(rules): raise ValueError('Select a rule')
        candidate = rules[index]
        if msg['mode'] not in ('current', *HOME_MODES): raise ValueError('Invalid home mode')
        mode = home_mode(entry) if msg['mode']=='current' else msg['mode']
        if candidate['trigger']['type']=='home_mode': mode=candidate['trigger']['mode']
        profile_override = msg.get('profile','current')
        state_override = msg.get('light_state','current')
        gesture = msg.get('gesture','toggle')
        if profile_override not in ('current','day','evening','night') or state_override not in ('current','on','off') or gesture not in ('toggle','on','off','double','long','release'):
            raise ValueError('Invalid simulation scenario')
        if candidate['trigger']['type']=='input' and candidate['trigger'].get('gesture','any')=='any':
            candidate={**candidate,'trigger':{**candidate['trigger'],'gesture':gesture}}
        profiles = normalize_shared_profiles(_data(entry).get('lighting_schemes', []), zones, DEFAULTS)
        effective = materialize_channels(zones,rules,profiles)
        runtime = {z._settings['key']:z for z in hass.data.get(DOMAIN,{}).get(entry.entry_id,[])}
        from homeassistant.util import dt as dt_util
        from .schedule import resolve_schedule, ha_solar, category_values
        sun = hass.states.get('sun.sun')
        above = (sun.state == 'above_horizon') if sun and sun.state in ('above_horizon','below_horizon') else None
        snapshot = snapshot_conditions(hass.states.get, condition_entity_ids(rules + [r for z in zones for r in z.get('rules', [])]), dt_util.now())
        result=[]
        for raw in effective:
            if not candidate.get('all_lights') and raw['key'] not in candidate['targets']: continue
            settings={**DEFAULTS,**raw}; actual=runtime.get(raw['key'])
            target_ids = settings['lights'] or settings['relay_outputs']
            desired = actual.is_on if actual else any(hass.states.is_state(e,'on') for e in target_ids)
            if state_override!='current': desired=state_override=='on'
            active = actual._schedule_values() if actual and settings.get('schedule_mode') == 'illuminance' else resolve_schedule(settings,dt_util.now(),hass=hass,sun_above=above,solar=lambda anchor,date:ha_solar(hass,anchor,date))
            profile = active.category if profile_override=='current' else profile_override
            elapsed = lambda rid: time.monotonic() - (actual._rule_last_fired.get(rid,float('-inf')) if actual else float('-inf'))
            chosen, failure = choose_rule(settings['rules'],candidate,mode=mode,profile=profile,desired=desired,elapsed_for=elapsed,snapshot=snapshot)
            row={'zone':raw['key'],'name':raw['name'],'state':'on' if desired else 'off','profile':profile,'mode':mode,'blocked':failure,'commands':[], 'warnings':[]}
            if chosen:
                action=chosen['action']; kind=action['type']; row['rule']=chosen['name']; row['action']=kind
                effect = actual._behaviors.active if actual else None
                if effect and effect['type'] == 'while':
                    if candidate['trigger']['type'] != 'input':
                        row['blocked'] = 'active While behavior'
                        result.append(row)
                        continue
                    if effect.get('switch_behavior') == 'dismiss_only':
                        row['blocked'] = 'switch dismisses active While behavior only'
                        result.append(row)
                        continue
                if kind in ('scene','relay_on','relay_off'):
                    row['commands']=[{'entity':action.get('scene_entity') or action.get('relay_entity'),'action':kind,'start':0,'duration':0}]
                else:
                    target = not desired if kind=='toggle' else kind!='off'
                    p=action.get('profile',profile) if kind=='profile' else profile
                    state_info=_planning_states(hass, settings)
                    transition=action.get('transition',-1)
                    if target and any(state_info[e]['state'] not in ('on','off') for e in settings['relay_outputs']):
                        row['warnings'].append('An unavailable relay can block subsequent light commands.')
                    b,k = category_values(settings,p) if kind=='profile' or profile_override!='current' else (active.brightness,active.kelvin)
                    row['commands']=sequence_plan(settings,target,transition=transition if transition>=0 else None,
                          brightness=action.get('brightness_pct') or b,kelvin=action.get('kelvin') or k,states=state_info)
            result.append(row)
        connection.send_result(msg['id'],{'mode':mode,'rule':candidate['name'],'zones':result,'dry_run':True,'profile_scenario':profile_override,'state_scenario':state_override})
    except (ValueError, KeyError, TypeError) as exc:
        connection.send_error(msg['id'],'invalid_simulation',str(exc))


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/save_visibility',
    vol.Required('entry_id'): str,
    vol.Required('policy'): dict,
    vol.Required('previous'): dict,
    vol.Required('revision'): str,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save_visibility(hass, connection, msg):
    """Edit registry metadata without restarting a zone or actuating hardware."""
    try:
        entry = _get_entry(hass, msg['entry_id'])
        data = _data(entry)
        if msg['revision'] != _revision(_channels(entry), data.get('shared_behaviors', []), data.get('lighting_schemes', []), data.get('standalone_controls', [])) or normalize_visibility_policy(msg['previous']) != visibility_policy(entry):
            raise ValueError('Configuration changed in another session. Refresh before saving.')
        policy = normalize_visibility_policy(msg['policy'])
        registry = er.async_get(hass)
        allowed = {r['registry_id'] for r in visibility_inventory(entry, registry) if r['registry_id']}
        # Never permit this API to hide an arbitrary entity outside the controller.
        if set(policy['overrides']) - allowed - set(visibility_policy(entry)['overrides']):
            raise ValueError('An entity is no longer assigned to this controller. Refresh before saving.')
        options = dict(entry.options)
        options['visibility_policy'] = policy
        hass.config_entries.async_update_entry(entry, options=options)
        errors = await async_sync_visibility(hass, reapply_entry_id=entry.entry_id)
        connection.send_result(msg['id'], {'saved': True, 'errors': errors})
    except (ValueError, TypeError) as exc:
        connection.send_error(msg['id'], 'invalid_config', str(exc))
    except Exception:
        _LOGGER.exception('Unable to apply LightLayer entity visibility')
        connection.send_error(msg['id'], 'save_failed', 'Could not reconcile visibility. Refresh and check entity settings.')


@websocket_api.websocket_command({vol.Required('type'): f'{DOMAIN}/resume_scheme',
                                 vol.Required('entry_id'): str, vol.Required('light_key'): str})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_resume_scheme(hass, connection, msg):
    try:
        entry = _get_entry(hass,msg['entry_id'])
        light = next((z for z in hass.data.get(DOMAIN,{}).get(entry.entry_id,[]) if z._settings['key']==msg['light_key']),None)
        if light is None: raise ValueError('Managed light is not loaded')
        started = light.resume_scheme()
        connection.send_result(msg['id'],{'resumed':True,'adjustment_started':started})
    except ValueError as exc: connection.send_error(msg['id'],'invalid_light',str(exc))


@websocket_api.websocket_command({vol.Required('type'): f'{DOMAIN}/suspend_occupancy',
                                 vol.Required('entry_id'): str, vol.Required('light_key'): str,
                                 vol.Required('minutes'): int})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_suspend_occupancy(hass, connection, msg):
    try:
        entry = _get_entry(hass,msg['entry_id'])
        light = next((z for z in hass.data.get(DOMAIN,{}).get(entry.entry_id,[]) if z._settings['key']==msg['light_key']),None)
        if light is None or not light._settings.get('motion_entity'): raise ValueError('No active occupancy behavior')
        if type(msg['minutes']) is not int or not -1<=msg['minutes']<=1440: raise ValueError('Invalid suspension duration')
        light.suspend_occupancy(msg['minutes'])
        connection.send_result(msg['id'],{'minutes':msg['minutes']})
    except ValueError as exc: connection.send_error(msg['id'],'invalid_light',str(exc))


@websocket_api.websocket_command({vol.Required('type'): f'{DOMAIN}/replace_output',
                                 vol.Required('entry_id'): str, vol.Required('light_key'): str,
                                 vol.Required('old'): str, vol.Required('new'): str,
                                 vol.Required('revision'): str, vol.Optional('apply',default=False): bool})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_replace_output(hass, connection, msg):
    """Review a same-domain physical replacement; never issue device commands."""
    from .registry_sync import rewrite_references
    from .behaviors import extra_outputs
    try:
        entry = _get_entry(hass,msg['entry_id'])
        data = _data(entry)
        channels = _channels(entry); rules = data.get('shared_behaviors',[]); profiles = data.get('lighting_schemes',[])
        revision = _revision(channels, rules, profiles, data.get('standalone_controls', []))
        if msg['revision'] != revision: raise ValueError('Configuration changed. Refresh and review again.')
        z = next((z for z in channels if z['key']==msg['light_key']),None)
        old,new = msg['old'],msg['new']
        if z is None or old not in z.get('lights',[])+z.get('relay_outputs',[]): raise ValueError('Original output is not owned by this light')
        if old==new or not re.fullmatch(r'(light|switch)\.[a-z0-9_]+',new) or new.split('.')[0]!=old.split('.')[0]: raise ValueError('Choose a different output of the same domain')
        registry = er.async_get(hass)
        ent = registry.async_get(new)
        if ent is None or ent.disabled_by is not None or ent.platform==DOMAIN: raise ValueError('Replacement must be a registered, enabled physical entity')
        # Do not silently adopt a device currently used anywhere in LightLayer.
        for other in hass.config_entries.async_entries(DOMAIN):
            conf=_data(other)
            if any(new in ch.get('lights',[])+ch.get('relay_outputs',[]) or new in extra_outputs(ch) or any(s.get('entity_id')==new for s in ch.get('sources',[])) for ch in conf.get('managed_lights',[])):
                raise ValueError('Replacement is already used by LightLayer')
        rewritten = rewrite_references({'managed_lights':channels,'shared_behaviors':rules},old,new)
        new_channels = [_normalized_zone(ch,ch['key']) for ch in rewritten['managed_lights']]
        new_rules = normalize_shared_rules(rewritten['shared_behaviors'],new_channels)
        error=validate_channel_targets(new_channels)
        if error: raise ValueError('Replacement creates a conflict: '+error)
        if managed_output_conflicts(new_channels,registry.async_get): raise ValueError('Generated lights cannot be outputs')
        if output_conflicts(hass.config_entries.async_entries(DOMAIN),entry.entry_id,new_channels): raise ValueError('Replacement conflicts with another controller')
        def capabilities(eid):
            profile = describe_light(hass.states.get(eid))
            return {**profile, 'transition': profile['native_transition'] is True}
        before,after=capabilities(old),capabilities(new)
        result={'old':old,'new':new,'before':before,'after':after,'revision':revision,
                'changed_lights':sum(a!=b for a,b in zip(channels,rewritten['managed_lights'])),
                'changed_shared_behaviors':sum(a!=b for a,b in zip(rules,rewritten['shared_behaviors'])), 'applied':False}
        if msg.get('apply',False):
            # Keep scheme assignment, stable key, registry entity ID and external HA references.
            await _apply_options(hass, entry, dict(managed_lights=new_channels, shared_behaviors=new_rules))
            result['applied']=True
            activity=journal(hass,entry.entry_id)
            if activity:
                from homeassistant.util import dt as dt_util
                activity.append({'at':dt_util.utcnow().isoformat(),'event':'physical_output_replaced','zone':z['key'],'zone_name':z['name'],'old':old,'new':new})
            try: await async_sync_visibility(hass)
            except Exception: _LOGGER.warning('Replacement saved but visibility sync failed',exc_info=True)
        connection.send_result(msg['id'],result)
    except (ValueError,TypeError,KeyError) as exc: connection.send_error(msg['id'],'invalid_replacement',str(exc))


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/external_control',
    vol.Required('entry_id'): str, vol.Required('light_key'): str,
    vol.Required('output'): str, vol.Required('action'): str, vol.Required('generation'): int,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_external_control(hass, connection, msg):
    try:
        entry = _get_entry(hass, msg['entry_id'])
        zone = next((z for z in hass.data.get(DOMAIN, {}).get(entry.entry_id, [])
                     if z._settings.get('key') == msg['light_key'] and msg['output'] in z._lights), None)
        if not zone:
            raise ValueError('Unknown managed output')
        zone._external.control(msg['output'], msg['action'], msg['generation'])
        connection.send_result(msg['id'], {'ok': True})
    except ValueError as exc:
        connection.send_error(msg['id'], 'invalid_output', str(exc))


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/probe',
    vol.Required('entry_id'): str, vol.Required('light_key'): str,
    vol.Required('output'): str, vol.Required('action'): str,
    vol.Optional('kind'): str, vol.Optional('confirm'): bool, vol.Optional('test_id'): str,
    vol.Optional('sensor'): str,
    vol.Optional('plan_id'): str, vol.Optional('visual'): str, vol.Optional('profile'): dict,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_probe(hass, connection, msg):
    from .probe_profiles import request_probe
    try:
        entry = _get_entry(hass, msg['entry_id'])
        zone = next((z for z in hass.data.get(DOMAIN, {}).get(entry.entry_id, [])
                     if z._settings.get('key', 'l1') == msg['light_key']), None)
        if not zone or not zone.management_enabled:
            raise ValueError('Light not loaded')
        result = await request_probe(zone, (_session_key(connection), id(connection)), msg)
        connection.send_result(msg['id'], result)
    except (ValueError, TypeError) as exc:
        connection.send_error(msg['id'], 'invalid_probe', str(exc))


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/effective_day', vol.Optional('date'): str,
    vol.Required('entry_id'): str, vol.Required('weekday'): int,
    vol.Required('schedule'): dict,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_effective_day(hass, connection, msg):
    from .schedule import effective_day, ha_solar
    try:
        _get_entry(hass, msg['entry_id'])
        result = effective_day(msg['schedule'], _preview_date(msg.get('date')), msg['weekday'],
                               lambda anchor, date: ha_solar(hass, anchor, date))
        connection.send_result(msg['id'], result)
    except (ValueError, TypeError) as exc:
        connection.send_error(msg['id'], 'invalid_schedule', str(exc))


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/wake_target',
    vol.Required('entry_id'): str, vol.Required('rule'): dict,
    vol.Required('schedule'): dict,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_wake_target(hass, connection, msg):
    '''Resolve draft values only. No timer registration or output access.'''
    from .behavior_runtime import wake_target
    try:
        _get_entry(hass, msg['entry_id'])
        profile = normalize_shared_profiles(
            [{'name': 'Preview', 'settings': msg['schedule']}], [], DEFAULTS)[0]
        rule = normalize_behaviors([{**msg['rule'], 'enabled': False}], {'lights': []})[0]
        if rule['type'] != 'wake_up' or rule['wake_target'] != 'profile':
            raise ValueError('Choose a profile wake-up')
        result = wake_target(hass, {**DEFAULTS, **profile['settings']}, rule)
        connection.send_result(msg['id'], {k: result[k] for k in (
            'end_brightness', 'end_kelvin', 'change_color_temp')})
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        connection.send_error(msg['id'], 'invalid_wake_target', str(exc))


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/light_library',
    vol.Optional('catalog_only'): bool,
    vol.Required('entity_ids'): [str],
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_light_library(hass, connection, msg):
    from .light_library import library_snapshot
    ids = msg['entity_ids']
    try:
        if (len(ids) > 40 or len(set(ids)) != len(ids)
                or any(not re.fullmatch(r'light\.[a-z0-9_]+', eid) for eid in ids)):
            raise ValueError('Select up to 40 distinct physical lights')
        result = await library_snapshot(hass, ids, er.async_get(hass), dr.async_get(hass), read_bridge_devices)
        if msg.get('catalog_only'):
            from .probe_profiles import catalog_observations
            outputs = (eid for entry in hass.config_entries.async_entries(DOMAIN)
                       for zone in _channels(entry) for eid in zone.get('lights', []))
            result['observed_models'] = await catalog_observations(hass, outputs)
        connection.send_result(msg['id'], result)
    except ValueError as exc:
        connection.send_error(msg['id'], 'invalid_targets', str(exc))


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/initial_setup',
    vol.Required('entry_id'): str,
    vol.Required('previous'): dict,
    vol.Required('progress'): dict,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_initial_setup(hass, connection, msg):
    """Save setup progress without applying the proposed lighting settings."""
    try:
        entry = _get_entry(hass, msg['entry_id'])
        if entry.entry_id in hass.data.get(DOMAIN, {}).get('pending_options_reloads', set()):
            raise ValueError('Another configuration save is still reloading. Refresh and try again.')
        previous = _data(entry).get('initial_setup') or {}
        if previous != msg['previous'] or previous.get('version', 1) != 1:
            raise ValueError('Setup changed in another session. Refresh before continuing.')
        progress = msg['progress']
        from .controller_backup import validate_cursor
        validate_cursor(progress)
        hass.config_entries.async_update_entry(entry, options={**entry.options, 'initial_setup': progress})
        connection.send_result(msg['id'], progress)
    except ValueError as exc:
        connection.send_error(msg['id'], 'invalid_config', str(exc))


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/dashboard_view',
    vol.Required('entry_id'): str,
    vol.Required('operation'): str,
    vol.Optional('options'): dict,
    vol.Optional('dashboard'): str,
    vol.Optional('confirmed'): bool,
    vol.Optional('preview'): dict,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_dashboard_view(hass, connection, msg):
    """Resolve current registry IDs and never accept arbitrary Lovelace cards."""
    from .dashboard_views import make_view
    try:
        entry = _get_entry(hass, msg['entry_id'])
        operation = msg['operation']
        previous = entry.options.get('dashboard_receipt')
        if operation == 'list':
            connection.send_result(msg['id'], {'receipt': previous})
            return
        registry = er.async_get(hass)
        lights = {z['key']: registry.async_get_entity_id(
            'light', DOMAIN, zone_unique_id(DOMAIN, entry.entry_id, z['key'])) for z in _channels(entry)}
        view = (previous or {}).get('view') if operation == 'forget' else make_view(
            entry.entry_id, msg.get('options', {}), lights)
        if operation == 'preview':
            connection.send_result(msg['id'], {'view': view})
            return
        # The admin panel performs Lovelace operations. Only keep a receipt
        # for an exact LightLayer view so a later undo cannot delete other views.
        path = msg.get('dashboard', '')
        if not msg.get('confirmed') or not view or not re.fullmatch(r'[a-zA-Z0-9_-]+', path):
            raise ValueError('Refresh and confirm the current dashboard preview')
        options = dict(entry.options)
        if operation == 'forget' and previous['dashboard'] == path and msg.get('preview') == view:
            options.pop('dashboard_receipt', None)
        elif operation == 'remember':
            stored = msg.get('preview', {})
            view_path = stored.get('path')
            if (not isinstance(view_path, str) or not re.fullmatch(r'lightlayer-[a-f0-9]{32}', view_path)
                    or stored != {**view, 'path': view_path}):
                raise ValueError('Invalid view receipt')
            options['dashboard_receipt'] = {'dashboard': path, 'view': stored}
        else:
            raise ValueError('Invalid dashboard operation')
        hass.config_entries.async_update_entry(entry, options=options)
        connection.send_result(msg['id'], {'receipt': options.get('dashboard_receipt')})
    except ValueError as exc:
        connection.send_error(msg['id'], 'invalid_config', str(exc))
    except Exception:
        _LOGGER.exception('Dashboard operation failed')
        connection.send_error(msg['id'], 'dashboard_error', 'Check storage dashboard access and configuration.')


@websocket_api.websocket_command({
    vol.Required('type'): f'{DOMAIN}/room_scene',
    vol.Required('entry_id'): str, vol.Required('operation'): str,
    vol.Required('version'): str, vol.Optional('scene_id'): str,
    vol.Optional('scene'): dict, vol.Optional('room'): str,
    vol.Optional('conflict_choice'): str,
    vol.Optional('blockers'): [str],
    vol.Optional('order'): [str],
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_room_scene(hass, connection, msg):
    from .room_scenes import activate, edit_scenes, preview, normalize_scene
    try:
        entry = _get_entry(hass, msg['entry_id'])
        data = _data(entry)
        if entry.entry_id in hass.data.get(DOMAIN,{}).get('pending_options_reloads', ()):
            raise ValueError('Controller is reloading')
        if data.get('scene_version','') != msg['version']:
            raise ValueError('Scenes changed. Refresh first.')
        op, sid = msg['operation'], msg.get('scene_id','')
        from .scene_runtime import runtime
        manager = runtime(hass,entry.entry_id)
        if op=='stop' and manager:
            if sid in manager.runs:
                manager.stop('panel', sid)
            result = dict(rows=[],missing=[],skipped=[])
        elif op in ('save','delete','reorder'):
            if op != 'reorder' and manager and sid in manager.runs:
                raise ValueError('Stop the active scene before editing it')
            if op == 'reorder':
                from .room_scenes import reorder_scenes
                scenes = reorder_scenes(data.get('room_scenes', []), msg.get('order', []))
            else:
                scenes = edit_scenes(data,op,sid,msg.get('scene',{}))
            result = dict(room_scenes=scenes,scene_version=uuid4().hex)
            hass.config_entries.async_update_entry(entry,options={**entry.options,**result})
            if manager:
                manager.configure()
        elif op in ('preview','apply'):
            scene = (normalize_scene(msg.get('scene',{}),sid,_channels(entry)) if op=='preview' else
                     next((s for s in data.get('room_scenes',[]) if s['id']==sid),None))
            if scene and 'targets' in scene and manager:
                plans,result = manager.prepare(scene)
                if op=='apply':
                    choice = msg.get('conflict_choice')
                    conflicts = manager.conflicts(scene,plans)
                    if conflicts and (choice not in ('available','override') or sorted(msg.get('blockers',[]))!=sorted(conflicts)):
                        result.update(conflicts=conflicts, scene_id=sid, available=len(plans)-len(conflicts))
                    else:
                        result = manager.start(sid,'panel',override=bool(conflicts and choice=='override'),
                                               available_only=choice=='available')
                else:
                    if not sid and 'priority' not in msg.get('scene', {}):
                        # Unsaved scenes start below every existing scene, including legacy zero.
                        scene['priority'] = -1
                    result['blocked_by'] = manager.conflicts(scene,plans)
                connection.send_result(msg['id'],result)
                return
            if not scene or 'targets' in scene or not msg.get('room'):
                raise ValueError('Select a scene and a room')
            rows, skipped = [], []
            for zone in hass.data.get(DOMAIN,{}).get(entry.entry_id,[]):
                key = zone._settings['key']
                area = _zone_entity_area(hass,entry.entry_id,key)
                if (f'area:{area}' if area else f'zone:{key}') != msg['room']:
                    continue
                if not zone.management_enabled or not zone._lights or (
                        op=='apply' and activate(zone,scene,'virtual_light')):
                    skipped.append(zone._settings['name'])
                    continue
                rows.extend(preview(zone,scene))
            result = dict(rows=rows, skipped=skipped, missing=sorted(set(scene['roles'])-{r['role'] for r in rows}))
        else:
            raise ValueError('Unknown scene operation')
    except (ValueError,TypeError,KeyError) as exc:
        connection.send_error(msg['id'],'invalid_config',str(exc))
        return
    connection.send_result(msg['id'],result)
