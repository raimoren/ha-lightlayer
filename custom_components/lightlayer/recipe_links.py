"""Track the provenance of each physical input without changing runtime bindings."""
from copy import deepcopy
import re
from .discovery import gesture_source_key, source_identity
from .switch_presets import recipe_content_key, recipe_update_for_zone

POLICIES = ('review', 'auto', 'custom')


def mapping_snapshot(sources, group):
    return sorted([[source_identity(s), s.get('preferred_double') or '', s.get('press_edge') or '']
                   for s in sources if gesture_source_key(s) == group])


def normalize_links(raw, sources):
    """Prune unlinked endpoints, retain the adopted baseline after manual edits."""
    if not isinstance(raw, list) or len(raw) > 40:
        raise ValueError('Invalid library recipe links')
    groups = {gesture_source_key(s) for s in sources}
    result, seen = [], set()
    for link in raw:
        if not isinstance(link, dict):
            raise ValueError('Invalid library recipe link')
        group, preset_id, revision, policy, baseline = (link.get(k) for k in ('group','preset_id','revision','policy','baseline'))
        if (not isinstance(group, str) or not 1 <= len(group) <= 1024
                or not isinstance(preset_id, str) or not re.fullmatch('[a-f0-9]{20}', preset_id)
                or not isinstance(revision, str) or not re.fullmatch('[a-f0-9]{64}', revision)
                or policy not in POLICIES or not isinstance(baseline, list) or not 1 <= len(baseline) <= 40
                or any(not isinstance(row, list) or len(row) != 3 or
                       not isinstance(row[0], str) or not 1 <= len(row[0]) <= 1024 or
                       row[1] not in ('','single','native','software') or row[2] not in ('','on','off','both')
                       for row in baseline)):
            raise ValueError('Invalid library recipe link')
        if group in seen:
            raise ValueError('Duplicate library recipe link')
        seen.add(group)
        if group in groups:
            result.append(dict(group=group, preset_id=preset_id, revision=revision, policy=policy, baseline=sorted(baseline)))
    return sorted(result, key=lambda x: x['group'])


def linked_recipe_update(zone, preset, preset_id, sources, *, automatic=False, firmware_exception=False):
    """Plan a revision adoption. Never guess a legacy binding or auto-replace a custom one."""
    update = recipe_update_for_zone(zone, preset, sources)
    if update is None:
        return None
    new, summary = update
    group = gesture_source_key(sources[0])
    link = next((x for x in zone.get('recipe_links', []) if x['group'] == group), None)
    revision = recipe_content_key(preset)
    if link and link['policy'] == 'custom':
        return None
    if automatic and (firmware_exception or not link or link['policy'] != 'auto'
                      or link['preset_id'] != preset_id or link['revision'] == revision):
        return None
    if link and link['preset_id'] == preset_id and link['revision'] == revision:
        return deepcopy(zone), dict(added=[], input_updates=0, rules=[])
    if automatic:
        # Only an unmodified, additive mapping can be adopted unattended. Never
        # rewrite an explicit When trigger, remove a gesture, or downgrade it.
        old = mapping_snapshot(zone['sources'], group)
        expected = {source_identity(s) for s in sources}
        if (old != link['baseline'] or summary['rules'] or
                not {row[0] for row in old} <= expected or
                (preset['gesture'] == 'single' and any(r[1] in ('native','software') for r in old))):
            return None
    # Leave already-equivalent legacy mappings untouched. Explicit use of a
    # preset in the editor is how a user links such a light.
    if new == zone and (not link or (link['preset_id'] != preset_id and link['revision'] != revision)):
        return new, summary
    policy = link['policy'] if link and not firmware_exception and link['preset_id'] == preset_id else 'review'
    links = [x for x in new.get('recipe_links', []) if x['group'] != group]
    links.append(dict(group=group, preset_id=preset_id, revision=revision, policy=policy,
                      baseline=mapping_snapshot(new['sources'], group)))
    new['recipe_links'] = normalize_links(links, new['sources'])
    summary['recipe_links'] = 1
    return new, summary
