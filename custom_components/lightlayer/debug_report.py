"""Read-only, controller-scoped support report; no global HA logs or MQTT payloads."""
from copy import deepcopy
from datetime import datetime, timezone
import platform

from homeassistant import const as ha_const

from .const import DOMAIN, VERSION
from .configuration import LIGHT_FIELDS
from .runtime import home_mode, journal
from .discovery import source_identity, gesture_source_key

# Never copy arbitrary config-entry data or whole state attribute dictionaries.
_SOURCE_FIELDS = ('kind', 'device_id', 'subtype', 'entity_id', 'event_type', 'topic', 'button', 'press_edge', 'preferred_double')
_STATE_ATTRS = ('brightness', 'color_temp_kelvin', 'color_mode', 'supported_color_modes',
                'supported_features', 'event_type', 'button')
_SENSITIVE = {'password', 'passwd', 'token', 'access_token', 'refresh_token', 'api_key',
              'secret', 'authorization', 'credentials', 'username', 'client_secret'}


def _clean(value):
    if isinstance(value, dict):
        return {str(k): ('**REDACTED**' if str(k).lower() in _SENSITIVE else _clean(v))
                for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_clean(v) for v in value]
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    return str(value)


def _state(hass, entity_id):
    state = hass.states.get(entity_id)
    if state is None:
        return {'state': 'missing'}
    attrs = getattr(state, 'attributes', {})
    return {'state': state.state,
            'attributes': {k: attrs[k] for k in _STATE_ATTRS if k in attrs},
            'last_changed': getattr(state, 'last_changed', None),
            'last_updated': getattr(state, 'last_updated', None)}


def _config(zone):
    keys = LIGHT_FIELDS | {'active_lighting_scheme'}
    result = {k: deepcopy(zone[k]) for k in sorted(keys) if k in zone}
    result['sources'] = [{k: s[k] for k in _SOURCE_FIELDS if k in s}
                         for s in zone.get('sources', [])]
    return result


def build_debug_report(hass, entry, channels, *, switch_profiles=None, community_catalog=None, switch_presets=None):
    """Export the latest available journal and runtime without changing lights."""
    activity = journal(hass, entry.entry_id)
    events = list(activity.events) if activity is not None else []
    runtimes = hass.data.get(DOMAIN, {}).get(entry.entry_id, [])
    return _clean({
        'report_type': 'lightlayer_debug', 'schema_version': 1,
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'integration_version': VERSION,
        'switch_library': switch_profiles,
        'community_switch_catalog': community_catalog,
        'switch_presets': switch_presets,
        'home_assistant_version': getattr(ha_const, '__version__', 'unknown'),
        'python_version': platform.python_version(),
        'controller': {'entry_id': entry.entry_id, 'name': getattr(entry, 'title', ''),
                       'state': str(getattr(entry, 'state', 'unknown')), 'home_mode': home_mode(entry)},
        'configuration': {'zones': [_config(c) for c in channels],
                          'shared_behaviors': {**entry.data, **entry.options}.get('shared_behaviors', []),
                          'lighting_schemes': {**entry.data, **entry.options}.get('lighting_schemes', [])},
        'journal': {'available': activity is not None, 'count': len(events),
                    'capacity': activity.events.maxlen if activity is not None else 500,
                    'oldest_at': events[0].get('at') if events else None,
                    'newest_at': events[-1].get('at') if events else None,
                    'events': events},
        'runtime': [{'snapshot': z.diagnostic_snapshot(),
                     'effective_configuration': _config(z._settings),
                     'gesture': z.gesture_debug_snapshot(),
                     'inputs': [{'source': source_identity(s), 'family': gesture_source_key(s),
                                 'entity_state': _state(hass, s['entity_id']) if s.get('entity_id') else None}
                                for s in z._settings.get('sources', [])],
                     'occupancy': {
                         'motion_sensor': z._settings.get('motion_entity') or None,
                         'motion_state': _state(hass, z._settings['motion_entity'])
                                         if z._settings.get('motion_entity') else None,
                         'lux_sensor': z._settings.get('lux_entity') or None,
                         'lux_state': _state(hass, z._settings['lux_entity'])
                                      if z._settings.get('lux_entity') else None,
                         'vacancy_task_running': bool(z._motion_task and not z._motion_task.done()),
                     },
                     'outputs': {eid: _state(hass, eid) for eid in [*z._lights, *z._relay_outputs]}}
                    for z in runtimes],
        'privacy': 'Contains zone/entity names, device IDs, configured rules, timestamps and error messages. The switch library contains product metadata and summarized test evidence across this HA installation. Review before sharing. No global HA logs, raw MQTT payloads or credentials are intentionally collected.',
    })
