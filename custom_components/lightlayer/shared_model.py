"""Pure validation and expansion of shared zone rules/settings.

The editor stores these once per config entry; the lighting runtime receives
per-zone effective settings and local rule subscriptions.  No HA imports.
"""
from __future__ import annotations

from copy import deepcopy
import re
from uuid import uuid4

from .discovery import source_identity
from .rules import normalize_rules

# Safe, non-hardware shared values. Alarm, sensor, lights, relay outputs,
# startup policies and physical inputs always remain zone-specific.
PROFILE_FIELDS = (
    'day_brightness', 'evening_brightness', 'night_brightness',
    'day_kelvin', 'evening_kelvin', 'night_kelvin',
    'day_start', 'evening_start', 'night_start', 'schedule_mode',
    'schedule_sensor', 'schedule_low', 'schedule_high', 'schedule_margin',
    'fade_in', 'fade_out', 'delay_ms', 'fade_strategy',
    'profile_apply_mode', 'reverse_off',
)


def _id(raw: dict, prefix: str) -> str:
    value = raw.get('id') or f'{prefix}_{uuid4().hex[:12]}'
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,60}', value):
        raise ValueError('Invalid shared item identifier')
    return value


def _targets(raw: dict, zone_keys: set[str]) -> list[str]:
    targets = raw.get('targets')
    if not isinstance(targets, list) or not targets or len(targets) > 40:
        raise ValueError('Select at least one target zone')
    if any(not isinstance(key, str) or key not in zone_keys for key in targets):
        raise ValueError('A selected target zone no longer exists')
    if len(set(targets)) != len(targets):
        raise ValueError('Duplicate target zone')
    return targets


def _valid_profiles(profile: dict, defaults: dict) -> dict:
    out = {}
    for key in PROFILE_FIELDS:
        value = profile.get(key, defaults[key])
        if key.endswith('_brightness'):
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not 1 <= value <= 100:
                raise ValueError(f'{key} must be 1–100%')
        elif key.endswith('_kelvin'):
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not 1800 <= value <= 10000:
                raise ValueError(f'{key} must be 1800–10000 K')
        elif key.endswith('_start'):
            if not isinstance(value, str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?', value):
                raise ValueError(f'{key} needs a valid HH:MM')
        elif key in ('fade_in', 'fade_out'):
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= value <= 60:
                raise ValueError(f'{key} must be 0–60 seconds')
        elif key == 'delay_ms':
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= value <= 60000:
                raise ValueError(f'{key} must be 0–60000 ms')
        elif key == 'schedule_mode':
            if value not in ('fixed', 'sun', 'sun_binary', 'illuminance'):
                raise ValueError('Invalid schedule mode')
        elif key == 'profile_apply_mode':
            if value not in ('on_turn_on', 'continuous'):
                raise ValueError('Invalid profile update mode')
        elif key == 'fade_strategy':
            if value not in ('auto', 'native', 'hybrid', 'two_step', 'software', 'instant'):
                raise ValueError('Invalid transition method')
        elif key == 'reverse_off':
            if not isinstance(value, bool):
                raise ValueError('Reverse OFF must be true or false')
        out[key] = value
    if 'set_color_temperature' in profile:
        if type(profile['set_color_temperature']) is not bool:
            raise ValueError('Apply color temperature must be true or false')
        out['set_color_temperature'] = profile['set_color_temperature']
    from .schedule import normalize_schedule
    out.update(normalize_schedule(profile))
    return out


def assign_shared_profile(profiles: list[dict], zone_key: str, profile_id: str) -> list[dict]:
    """Move a zone atomically; empty ID means custom, unused schemes survive."""
    if profile_id and not any(p['id'] == profile_id for p in profiles):
        raise ValueError('Selected lighting scheme no longer exists')
    result = deepcopy(profiles)
    for profile in result:
        targets = profile['targets']
        if profile['id'] == profile_id:
            if zone_key not in targets:
                targets.append(zone_key)
        elif zone_key in targets:
            targets.remove(zone_key)
    return result


def normalize_shared_profiles(raw: object, channels: list[dict], defaults: dict) -> list[dict]:
    if not isinstance(raw, list) or len(raw) > 30:
        raise ValueError('Shared settings must be a list of at most 30 presets')
    keys = {zone['key'] for zone in channels}
    result, assigned, seen = [], set(), set()
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError('Invalid shared settings preset')
        pid = _id(item, 'p')
        if pid in seen:
            raise ValueError('Duplicate settings preset ID')
        seen.add(pid)
        title = item.get('name', '')
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 90:
            raise ValueError('Give every shared settings preset a name')
        targets = item.get('targets', [])
        if targets != []:
            targets = _targets(item, keys)
        if set(targets) & assigned:
            raise ValueError('A zone cannot use two shared settings presets')
        assigned.update(targets)
        settings = item.get('settings')
        if not isinstance(settings, dict):
            raise ValueError('Shared settings must be an object')
        result.append({'id': pid, 'name': title.strip(), 'targets': targets,
                       'settings': _valid_profiles(settings, defaults)})
    return result


def normalize_shared_rules(raw: object, channels: list[dict]) -> list[dict]:
    if not isinstance(raw, list) or len(raw) > 80:
        raise ValueError('Rules must be a list of at most 80 items')
    zone_by_key = {z['key']: z for z in channels}
    # Inputs can be learnt once in a source zone and then assigned to any target zone.
    every_source = {source_identity(source): source for z in channels for source in z.get('sources', [])}
    from .behaviors import extra_outputs
    output_ids = {eid for z in channels for eid in [*z.get('lights', []), *z.get('relay_outputs', []), *extra_outputs(z)]}
    seen, result = set(), []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError('Invalid shared rule')
        dynamic = item.get('all_lights', False)
        if type(dynamic) is not bool or (dynamic and item.get('targets', []) != []):
            raise ValueError('Choose all lights or specific lights')
        targets = list(zone_by_key) if dynamic else _targets(item, set(zone_by_key))
        rid = _id(item, 'r')
        if rid in seen:
            raise ValueError('Duplicate rule ID')
        seen.add(rid)
        if item.get('action', {}).get('type') in ('relay_on', 'relay_off', 'scene') and (dynamic or len(targets) > 1):
            raise ValueError('Direct relay and scene actions require a single target zone')
        # Validate each target's action against its own relays, but accept any
        # physically learnt source across zones. A rule is not a new output.
        valid = None
        for key in targets or [None]:
            normalized = normalize_rules([{**item, 'id': rid}], list(every_source.values()),
                                         zone_by_key.get(key, {}).get('relay_outputs', []), local=False)[0]
            if valid is None:
                valid = normalized
        trigger = valid['trigger']
        if trigger['type'] in ('entity', 'numeric') and trigger.get('entity_id') in output_ids:
            raise ValueError('A shared behavior cannot watch a controlled output state (feedback loop)')
        if trigger['type'] == 'input' and every_source[trigger['source']].get('kind') == 'entity' and every_source[trigger['source']].get('entity_id') in output_ids:
            raise ValueError('A physical input cannot be a controlled output')
        result.append({**valid, 'targets': [], 'all_lights': True} if dynamic else {**valid, 'targets': targets})
    return result


def materialize_channels(channels: list[dict], shared_rules: list[dict],
                         shared_profiles: list[dict]) -> list[dict]:
    """Produce transient per-zone runtime settings; do not mutate saved zones."""
    sources = {source_identity(s): s for z in channels for s in z.get('sources', [])}
    results = []
    # Any enabled shared rule owns its physical input. The original source zone
    # must not also perform its implicit/default toggle unless explicitly chosen
    # as a target of that rule.
    claimed_sources = {r['trigger']['source'] for r in shared_rules
                       if r.get('enabled', True) and r['trigger']['type'] == 'input'}
    for original in channels:
        z = deepcopy(original)
        z.setdefault('rules', [])
        key = z['key']
        for profile in shared_profiles:
            if key in profile['targets']:
                z.update(profile['settings'])
                z['active_lighting_scheme'] = profile['name']
        # Only runtime copies inherit role corrections. Keep the saved per-output
        # overrides sparse so removing a role restores the original profile.
        for tuning in z.get('per_light', {}).values():
            role = z.get('output_roles', {}).get(tuning.get('role'), {})
            for field in ('brightness_scale', 'kelvin_offset'):
                if field in role:
                    tuning.setdefault(field, role[field])
        own_sources = {source_identity(s) for s in z.get('sources', [])}
        rule_only = [ident for ident in own_sources if ident in claimed_sources]
        for rule in shared_rules:
            if not rule.get('all_lights') and key not in rule['targets']:
                continue
            z.setdefault('rules', []).append({k: deepcopy(v) for k, v in rule.items() if k not in ('targets', 'all_lights')})
            trig = rule['trigger']
            if trig['type'] == 'input' and trig['source'] not in own_sources:
                src = sources.get(trig['source'])
                if src is None:
                    continue  # Validated before saving; guard against corrupt legacy data.
                z.setdefault('sources', []).append(deepcopy(src))
                own_sources.add(trig['source'])
                rule_only.append(trig['source'])
        z['_rule_only_sources'] = list(dict.fromkeys(rule_only))
        results.append(z)
    return results


def merge_imported_profiles(existing, imported, channels, incoming, defaults):
    """Import scheme membership only for imported zones, preserving other zones."""
    incoming_profiles = normalize_shared_profiles(imported, channels, defaults)
    incoming = set(incoming)
    if incoming == {light['key'] for light in channels}:
        return incoming_profiles
    current = normalize_shared_profiles(existing, channels, defaults)
    if any(set(p['targets']) - incoming for p in incoming_profiles):
        raise ValueError('Imported lighting schemes may only target zones in this backup')
    result = []
    by_id = {p['id']: p for p in incoming_profiles}
    for p in current:
        outside = [key for key in p['targets'] if key not in incoming]
        if p['id'] in by_id:
            new = by_id.pop(p['id'])
            if outside and (p['settings'] != new['settings'] or p['name'] != new['name']):
                raise ValueError('Imported scheme would change a zone outside this backup: ' + p['name'])
            result.append({**new, 'targets': outside + new['targets']})
        else:
            result.append({**p, 'targets': outside})
    result.extend(by_id.values())
    return normalize_shared_profiles(result, channels, defaults)


def merge_imported_rules(existing, imported, channels, incoming):
    """Merge only memberships of lights present in the backup.

    Rules for unrelated lights retain their IDs and definitions. A mixed-scope
    rule may be reused only when its definition is identical.
    """
    incoming = set(incoming)
    restored = normalize_shared_rules(imported, channels)
    # Full restore uses the backup's order and need not validate superseded rules.
    if incoming == {light['key'] for light in channels}:
        return restored
    # Do not validate replaced rules against potentially changed inputs.
    current = normalize_shared_rules([rule for rule in existing
                                      if rule.get('all_lights') or set(rule['targets']) - incoming], channels)
    if any(rule.get('all_lights') or set(rule['targets']) - incoming for rule in restored):
        raise ValueError('Imported shared behaviors may only target lights in this backup')
    by_id = {rule['id']: rule for rule in restored}
    result = []
    for rule in current:
        outside = [key for key in rule['targets'] if key not in incoming]
        new = by_id.pop(rule['id'], None)
        if rule.get('all_lights'):
            if new is not None:
                raise ValueError('Partial import cannot replace an all-lights behavior')
            result.append(rule)
            continue
        if new is not None:
            if outside and ({k: v for k, v in rule.items() if k != 'targets'}
                            != {k: v for k, v in new.items() if k != 'targets'}):
                raise ValueError('Imported shared behavior would change a light outside this backup: ' + rule['name'])
            result.append({**new, 'targets': outside + new['targets']})
        elif outside:
            result.append({**rule, 'targets': outside})
    result.extend(by_id.values())
    return normalize_shared_rules(result, channels)
