"""Explicit, ordered wiring. Flat lists remain the physical ownership index."""
import re


def validate_branches(zone):
    branches = zone.get('branches', [])
    if not isinstance(branches, list) or len(branches) > 80:
        raise ValueError('Invalid lighting branches')
    if zone.get('branch_toggle', 'any') not in ('any', 'all', 'first', 'individual'):
        raise ValueError('Invalid branch toggle mode')
    if not branches:
        return
    if zone.get('standalone') or zone.get('lighting_type', 'auto') != 'auto':
        raise ValueError('Branches require automatic wiring')
    keys, names, lights, relays = set(), set(), [], []
    for row in branches:
        if not isinstance(row, dict) or set(row) != {'id','name','lights','relay','keep','expose'}:
            raise ValueError('Invalid branch fields')
        key, name, bulbs, relay = (row[k] for k in ('id','name','lights','relay'))
        if not isinstance(key, str) or not re.fullmatch('[a-f0-9]{16}', key) or key in keys:
            raise ValueError('Invalid or duplicate branch ID')
        if not isinstance(name, str) or not name.strip() or len(name)>64 or name.strip().casefold() in names:
            raise ValueError('Enter a unique branch name')
        if not isinstance(bulbs, list) or not isinstance(relay, str) or not (bulbs or relay):
            raise ValueError('Each branch needs a physical output')
        if type(row['expose']) is not bool or type(row['keep']) is not bool or (row['keep'] and not (bulbs and relay)):
            raise ValueError('Invalid branch settings')
        keys.add(key)
        names.add(name.strip().casefold())
        lights.extend(bulbs)
        if relay:
            relays.append(relay)
    if lights != zone.get('lights', []) or relays != zone.get('relay_outputs', []):
        raise ValueError('Branch wiring does not match the physical outputs')
    if len(set(lights)) != len(lights) or len(set(relays)) != len(relays):
        raise ValueError('Each output must belong to exactly one branch')


def observed(hass, row):
    relay = row['relay']
    if relay and hass.states.is_state(relay, 'off'):
        return 'off'
    states = [getattr(hass.states.get(e), 'state', None) for e in row['lights'] or [relay]]
    if 'on' in states:
        return 'on'
    return 'off' if all(s == 'off' for s in states) else 'unknown'


def toggle_plan(rows, mode, states):
    if mode == 'individual':
        return {r['id']: not s for r, s in zip(rows, states, strict=True)}
    on = states[0] if mode == 'first' else all(states) if mode == 'all' else any(states)
    return {r['id']: not on for r in rows}
