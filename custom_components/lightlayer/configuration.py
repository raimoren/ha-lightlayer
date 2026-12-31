"""Version 4 configuration: one public format, independent of runtime defaults.

Historical fields are read only by convert_v3, not by normal setup or import.
Stable light keys are identity tokens and are deliberately never regenerated.
"""
from copy import deepcopy
import re
from .const import DEFAULTS, HOME_MODES

SCHEMA_VERSION = 4
REMOVED_FIELDS = frozenset({
    'source_kind', 'off_profile', 'double_action', 'long_action',
    'detect_double_press', 'double_fade_out_seconds', 'scene_entity',
    'motion_entity', 'motion_mode', 'motion_timeout', 'motion_on_brightness',
    'motion_resume', 'lux_fallback', 'lux_max_age', 'motion_adaptive', 'motion_on_limit', 'motion_max_timeout',
    'motion_on_transition', 'lux_entity', 'lux_threshold', 'manual_hold_minutes',
} | {k for k in DEFAULTS if k.startswith(('wakeup_', 'alert_'))})
PUBLIC_DEFAULTS = {k: deepcopy(v) for k, v in DEFAULTS.items() if k not in REMOVED_FIELDS}
PUBLIC_DEFAULTS['behaviors'] = []
PUBLIC_DEFAULTS['recipe_links'] = []
PUBLIC_DEFAULTS.update(branches=[], branch_toggle='any')
LIGHT_FIELDS = frozenset(PUBLIC_DEFAULTS) | {'key', 'name', 'area_id', 'lights', 'verification'}


def clean_light(raw):
    """Discard obsolete fields; do not strip active behavior-specific settings."""
    return {k: deepcopy(v) for k, v in raw.items() if k in LIGHT_FIELDS}


def convert_v3(raw, normalize_light):
    """One-time, side-effect-free migration of modern version-3 backups/entries.

    A legacy shortcut with ambiguous priority is refused rather than silently
    changing switching behavior. Convert that shortcut to an explicit When in
    Alpha 36 first. This also avoids silently interpreting historical wizard data.
    """
    from .behaviors import migrate_behaviors
    from .shared_model import normalize_shared_profiles, normalize_shared_rules
    from .logic import validate_channel_targets
    from .visibility import normalize_visibility_policy
    if not isinstance(raw, dict) or not isinstance(raw.get('channels'), list):
        raise ValueError('Expected an Alpha 35/36 version-3 configuration with channels')
    if len(raw['channels']) > 40:
        raise ValueError('Too many managed lights')
    lights, seen = [], set()
    def rule_v4(rule, local=True):
        r = deepcopy(rule)
        w = r.get('when', {})
        if 'zone_state' in w:
            if 'light_state' in w and w['light_state'] != w['zone_state']:
                raise ValueError('Conflicting state conditions')
            w['light_state'] = w.pop('zone_state')
        if local and r.get('trigger', {}).get('gesture') == 'double':
            r['trigger']['gesture'] = 'double_auto'
        return r
    for old in raw['channels']:
        if not isinstance(old, dict):
            raise ValueError('Invalid managed light')
        key = old.get('key')
        if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,60}', key) or key in seen:
            raise ValueError('Invalid or duplicate stable light key')
        seen.add(key)
        if any(old.get(k, 'ignore') != 'ignore' for k in ('double_action','long_action')):
            raise ValueError(f"{old.get('name', key)}: replace active legacy gesture shortcuts with explicit When behaviors in Alpha 36 before upgrading")
        if bool(old.get('alert_sensor_entity')) != bool(old.get('alert_light_entity')) and 'behaviors' not in old:
            raise ValueError(f"{old.get('name', key)}: incomplete legacy alert")
        current = migrate_behaviors(old)
        current['rules'] = [rule_v4(r) for r in current.get('rules', [])]
        lights.append(normalize_light(clean_light(current), key))
    error = validate_channel_targets(lights)
    if error:
        raise ValueError('Invalid output wiring: ' + error)
    schemes = normalize_shared_profiles(raw.get('shared_profiles', []), lights, DEFAULTS)
    rules = normalize_shared_rules([rule_v4(r, local=False) for r in raw.get('shared_rules', [])], lights)
    mode = raw.get('home_mode', 'home')
    if mode not in HOME_MODES:
        raise ValueError('Invalid home mode')
    return {'schema_version': SCHEMA_VERSION, 'name': raw.get('name', 'LightLayer'),
            'managed_lights': lights, 'lighting_schemes': schemes, 'shared_behaviors': rules,
            'visibility_policy': normalize_visibility_policy(raw.get('visibility_policy', {})), 'home_mode': mode}
