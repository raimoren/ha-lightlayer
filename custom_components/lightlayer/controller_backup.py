"""Validate persistent controller state separately from selective v4 imports."""
from hashlib import sha256
import json
import re

from .room_scenes import normalize_scene
from .switch_presets import MAX_PRESETS, preset_key, validate_preset


def references(backup):
    """Extra references outside the light and common behavior preview."""
    def walk(item):
        if isinstance(item, list):
            for row in item:
                yield from walk(row)
        elif isinstance(item, dict):
            for field, value in item.items():
                if field.endswith('_entity') or field in (
                    'entity_id', 'source', 'on_start', 'on_end', 'threshold', 'lux_threshold',
                    'sensor', 'schedule_sensor', 'schedule_low', 'schedule_high'
                ):
                    if isinstance(value, str) and re.fullmatch(r'[a-z_]+\.[a-z0-9_]+', value):
                        yield value
                yield from walk(value)
    return {eid for field in ('managed_lights', 'shared_behaviors', 'lighting_schemes', 'standalone_controls', 'room_scenes', 'light_presets', 'initial_setup')
            for eid in walk(backup.get(field))}


def scene_rooms(scenes):
    for scene in scenes:
        yield from scene.get('favorites', [])
        scope = scene.get('scope', 'custom')
        for token in scope if isinstance(scope, list) else [scope]:
            if token.startswith('area:'):
                yield token[5:]


def revision(data):
    # Include sections outside the light editor's optimistic concurrency token.
    return sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


def validate_cursor(progress):
    if progress == {'version': 1, 'state': 'new', 'step': 'welcome'}:
        return progress
    if (not isinstance(progress, dict) or type(progress.get('version')) is not int
            or progress['version'] != 1
            or progress.get('state') not in ('active', 'skipped', 'completed')
            or progress.get('step') not in ('welcome', 'configuration', 'visibility', 'summary')
            or type(progress.get('imported')) is not bool
            or set(progress) - {'starter'} != {'version', 'step', 'state', 'imported'}):
        raise ValueError('Invalid setup progress')
    if 'starter' in progress:
        from .const import DEFAULTS
        from .shared_model import PROFILE_FIELDS, _valid_profiles
        starter = progress['starter']
        if (progress['state'] == 'completed' or not isinstance(starter, dict)
                or starter.get('policy') not in ('review', 'custom')
                or not isinstance(starter.get('name'), str) or len(starter['name']) > 90
                or not isinstance(starter.get('scheme_id'), str)
                or not re.fullmatch(r'[A-Za-z0-9_-]{0,60}', starter['scheme_id'])
                or not isinstance(starter.get('preset'), str)
                or not re.fullmatch(r'custom|[0-9]{0,2}', starter['preset'])
                or set(starter) - set(PROFILE_FIELDS) - {
                    'name', 'scheme_id', 'policy', 'preset', 'schedule_periods',
                    'schedule_interpolation', 'schedule_colors', 'schedule_season',
                    'set_color_temperature', 'lux_control'}):
            raise ValueError('Invalid first-light defaults')
        try:
            _valid_profiles(starter, DEFAULTS)
        except (TypeError, AttributeError, KeyError) as exc:
            raise ValueError('Invalid first-light scheme') from exc
    return progress


def completed_setup(imported=False):
    return dict(version=1, state='completed', step='summary', imported=imported)


def extra_settings(backup, zones):
    if (backup.get('controller_backup') != 1 or
            not {'initial_setup', 'room_scenes', 'visibility_policy', 'lighting_schemes',
                 'shared_behaviors', 'standalone_controls', 'switch_presets'} <= backup.keys()):
        raise ValueError('A complete controller backup is required')
    scenes = backup['room_scenes']
    if not isinstance(scenes, list) or len(scenes) > 40:
        raise ValueError('Invalid scene list')
    result = []
    ids, names, triggers = set(), set(), set()
    for raw in scenes:
        sid = raw.get('id') if isinstance(raw, dict) else None
        if not isinstance(sid, str) or not re.fullmatch('[a-zA-Z0-9_-]{1,60}', sid) or sid in ids:
            raise ValueError('Invalid or duplicate scene identifier')
        scene = normalize_scene(raw, sid, zones)
        name = scene['name'].casefold()
        trigger = (scene.get('source'), scene.get('match'))
        if name in names or (trigger[0] and trigger in triggers):
            raise ValueError('Duplicate scene name or activation')
        ids.add(sid)
        names.add(name)
        triggers.add(trigger)
        result.append(scene)
    progress = backup['initial_setup']
    return dict(room_scenes=result, initial_setup=None if progress is None else validate_cursor(progress))


def merge_recipes(current, incoming):
    """The recipe store is shared. Never evict or silently change another controller's recipes."""
    if not isinstance(incoming, list) or len(incoming) > MAX_PRESETS:
        raise ValueError('Invalid switch presets')
    recipes = {preset_key(p): p for p in current}
    for recipe in incoming:
        if not isinstance(recipe, dict):
            raise ValueError('Invalid switch preset')
        validate_preset(recipe)
        key = preset_key(recipe)
        if key in recipes and recipes[key] != recipe:
            raise ValueError('A different switch preset already exists for this device')
        recipes[key] = recipe
    if len(recipes) > MAX_PRESETS:
        raise ValueError('Not enough space in the switch library')
    return list(recipes.values())


def merge_library(state, backup):
    """Merge shared preferences without replacing existing decisions or evicting entries."""
    current, ignored, choices = state
    incoming = backup['switch_presets']
    recipes = merge_recipes(current, incoming)
    matches = backup.get('ignored_matches', [])
    decisions = backup.get('converter_choices', {})
    if (not isinstance(matches, list) or len(matches) > MAX_PRESETS
            or not isinstance(decisions, dict) or len(decisions) > MAX_PRESETS
            or any(not isinstance(m, str) or not re.fullmatch('[0-9a-f]{64}', m) for m in matches)):
        raise ValueError('Invalid switch library preferences')
    combined = list(dict.fromkeys([*ignored, *matches]))
    if len(combined) > MAX_PRESETS:
        raise ValueError('Not enough space for ignored switch matches')
    keys = {preset_key(p) for p in incoming}
    result = dict(choices)
    for key, choice in decisions.items():
        if (key not in keys or not isinstance(choice, dict) or set(choice) != {'id', 'decision'}
                or choice['decision'] not in ('adopted', 'kept') or not isinstance(choice['id'], str)
                or not re.fullmatch('[0-9a-f]{64}', choice['id'])):
            raise ValueError('Invalid converter decision or missing switch preset')
        if key in choices and choices[key] != choice:
            raise ValueError(f'Conflicting converter decision for switch preset {key}')
        result[key] = choice
    return recipes, combined, result
