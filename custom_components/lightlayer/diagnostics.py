"""Privacy-minimized native Home Assistant diagnostics.

The administrator-only detailed export remains available in Activity history.
Do not include arbitrary names, IDs, event details, rule values or timestamps here.
"""
from collections import Counter
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from .const import DOMAIN, VERSION
from .configuration import SCHEMA_VERSION


def _enum(value, allowed):
    return value if isinstance(value, str) and value in allowed else 'other'


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict:
    """Return only counts and fixed enumerations; no household identifiers."""
    conf = {**entry.data, **entry.options}
    lights = conf.get('managed_lights', [])
    runtime = hass.data.get(DOMAIN, {}).get(entry.entry_id, [])
    input_kinds = Counter(_enum(s.get('kind'), ('entity', 'mqtt_device', 'z2m_action', 'tasmota_action', 'event'))
                          for light in lights for s in light.get('sources', []))
    behavior_types = Counter(_enum(b.get('type'), ('wake_up', 'while', 'motion'))
                             for light in lights for b in light.get('behaviors', []))
    observed = Counter(_enum(z._observed_state(), ('on', 'off', 'unknown')) for z in runtime)
    return {
        'integration_version': VERSION,
        'schema_version': SCHEMA_VERSION,
        'configuration': {
            'managed_light_count': len(lights),
            'smart_light_output_count': sum(len(light.get('lights', [])) for light in lights),
            'relay_output_count': sum(len(light.get('relay_outputs', [])) for light in lights),
            'lighting_scheme_count': len(conf.get('lighting_schemes', [])),
            'local_rule_count': sum(len(light.get('rules', [])) for light in lights),
            'shared_behavior_count': len(conf.get('shared_behaviors', [])),
            'input_kinds': dict(input_kinds),
            'behavior_types': dict(behavior_types),
        },
        'runtime': {
            'loaded_light_count': len(runtime),
            'observed_states': dict(observed),
            'lights_with_recorded_errors': sum(bool(z._failures or z._error) for z in runtime),
            'lights_with_pending_gestures': sum(bool(z._pending_presses) for z in runtime),
        },
        'privacy': 'Summary only. Detailed diagnostics are separately available in Activity history; review those before sharing.',
    }
