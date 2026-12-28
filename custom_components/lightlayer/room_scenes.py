"""Portable scenes. Resolve roles against the current managed outputs at use time."""
from uuid import uuid4

from .logic import scaled_profile, clamp
from .light_capabilities import kelvin_bounds


def normalize_scene(raw, scene_id, zones=()):
    def values(row):
        if not isinstance(row, dict):
            raise ValueError('Invalid scene values')
        b, k = row.get('brightness'), row.get('kelvin')
        if type(b) is not int or not 0 <= b <= 100 or type(k) is not int or not 1800 <= k <= 10000:
            raise ValueError('Expected brightness 0–100 and temperature 1800–10000 K')
        return dict(brightness=b, kelvin=k)

    name, roles, favorites = raw.get('name'), raw.get('roles', {}), raw.get('favorites', [])
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 60:
        raise ValueError('Enter a scene name')
    if not isinstance(roles, dict) or len(roles)>40 or any(
            not isinstance(r,str) or not 1<=len(r.strip())<=48 or r in ('__proto__','constructor','prototype')
            for r in roles):
        raise ValueError('Invalid roles')
    if not isinstance(favorites,list) or len(favorites)>40 or any(
            not isinstance(a,str) or not 1<=len(a)<=128 for a in favorites):
        raise ValueError('Invalid favorite rooms')
    if 'targets' in raw:
        from .scene_plan import normalize
        return dict(id=scene_id or uuid4().hex,name=name.strip(),favorites=list(dict.fromkeys(favorites)),roles={},
                    **normalize(raw,zones))
    return dict(id=scene_id or uuid4().hex, name=name.strip(), **values(raw),
                roles={r:values(v) for r,v in roles.items()}, favorites=list(dict.fromkeys(favorites)))


def reorder_scenes(scenes, order):
    ids = {s['id'] for s in scenes if 'targets' in s}
    if not ids or len(order) != len(ids) or set(order) != ids:
        raise ValueError('Include every targeted scene exactly once')
    ranks = {sid: 100-i for i, sid in enumerate(order)}
    return [dict(s, priority=ranks[s['id']]) if 'targets' in s else s for s in scenes]


def edit_scenes(data, operation, scene_id, raw):
    scenes = data.get('room_scenes', [])
    if scene_id and not any(s['id']==scene_id for s in scenes):
        raise ValueError('Scene no longer exists')
    if operation == 'delete' and scene_id:
        for zone in data.get('managed_lights', []):
            for rule in zone.get('rules', []):
                if any(a.get('type')=='room_scene' and a.get('room_scene_id')==scene_id
                       for a in [rule['action'], *rule.get('extra_actions', [])]):
                    raise ValueError('Remove the scene from its assigned actions first')
        return [s for s in scenes if s['id']!=scene_id]
    if operation != 'save' or (not scene_id and len(scenes)>=40):
        raise ValueError('Invalid operation or scene limit reached')
    scene = normalize_scene(raw, scene_id, data.get('managed_lights',[]))
    if scene.get('source') and any(s['id']!=scene_id and s.get('source')==scene['source']
                                    and s['match']==scene['match'] for s in scenes):
        raise ValueError('This entity state already activates another scene')
    if any(s['id']!=scene_id and s['name'].casefold()==scene['name'].casefold() for s in scenes):
        raise ValueError('Scene name already exists')
    if 'targets' in scene and 'priority' not in raw:
        priorities = {s['id']: s.get('priority', 50) for s in scenes if 'targets' in s}
        if scene_id in priorities:
            scene['priority'] = priorities[scene_id]
        elif priorities and min(priorities.values()) == 0:
            # Make space below the lowest legacy priority without breaking ties.
            levels = sorted(set(priorities.values()))
            scenes = [dict(s, priority=1+levels.index(priorities[s['id']]))
                      if 'targets' in s else s for s in scenes]
            scene['priority'] = 0
        else:
            scene['priority'] = min(priorities.values(), default=51)-1
    if scene_id:
        return [scene if s['id']==scene_id else s for s in scenes]
    return [*scenes, scene]


def resolve(zone, scene):
    return {eid:scene['roles'].get(zone._settings.get('per_light',{}).get(eid,{}).get('role'),scene)
            for eid in zone._lights}


def preview(zone, scene):
    rows = []
    for eid, value in resolve(zone,scene).items():
        state = zone.hass.states.get(eid)
        tuning = zone._settings.get('per_light', {}).get(eid,{})
        row = dict(entity=eid, role=tuning.get('role'), available=bool(state and state.state in ('on','off')))
        if value['brightness']:
            b,k = scaled_profile(value['brightness'],value['kelvin'],tuning)
            dim,temp,_ = zone._capabilities(eid)
            row.update(brightness=b if dim else None,kelvin=int(clamp(k,*kelvin_bounds(state))) if temp else None)
        else:
            row.update(brightness=0)
        rows.append(row)
    return rows


def activate(zone, scene, reason):
    from .rule_actions import _lighting_action_guard
    if not scene or not zone.management_enabled or not zone._lights:
        return 'scene_unavailable'
    if skip := _lighting_action_guard(zone, reason):
        return skip
    outputs = resolve(zone, scene)
    active = next((v for v in outputs.values() if v['brightness']), None)
    zone._set_desired(bool(active), brightness_pct=active['brightness'] if active else None,
                      kelvin=active['kelvin'] if active else None, reason=reason,
                      apply_color_temperature=True, scene_outputs=outputs)
    return None
