"""One-bulb latency comparison. No configuration edits or synthetic button events."""
from math import isfinite

from .insights import fade_duration


def lux(states, sensor):
    if not sensor:
        return None
    state = states.get(sensor)
    if state is None or state.attributes.get('device_class') != 'illuminance':
        return None
    try:
        value = float(state.state)
    except (ValueError, TypeError):
        return None
    return value if isfinite(value) and value >= 0 else None


def plan(zone, eid, sensor):
    state = zone.hass.states.get(eid)
    if state.state != 'off':
        raise ValueError('Start from OFF')
    if sensor and (not sensor.startswith('sensor.') or lux(zone.hass.states, sensor) is None):
        raise ValueError('Choose an available illuminance sensor')
    current = zone._schedule_values()
    profile = zone._scheme_payload(eid, state, (current.brightness, current.kelvin
                                               if zone._settings['set_color_temperature'] else None, current.rgb))
    profile.pop('transition', None)
    if 'brightness_pct' not in profile:
        raise ValueError('Dimming required')
    steps = [dict(label='direct', seconds=4, desired={}),
             dict(label='brightness', seconds=4, desired={'brightness_pct': 25})]
    if 'color_temp_kelvin' in profile:
        steps.append(dict(label='white', seconds=4, desired=dict(profile, brightness_pct=25)))
    steps.append(dict(label='instant', seconds=4, desired=profile))
    tuning = zone._settings.get('per_light', {}).get(eid, {})
    duration = fade_duration(zone._settings, eid, True, zone._settings['fade_in'])
    decision = zone._fade_plan(eid, state, tuning, True, duration, False)[-1]
    if decision['method'] == 'native' and 0 < duration <= 10:
        steps.append(dict(label='native', seconds=duration+4, desired=dict(profile, transition=duration)))
    return dict(method=decision['method'], original={}, initial='off', sensor=sensor, steps=steps,
                seconds=sum(s['seconds'] for s in steps) + len(steps)-1,
                desired=profile)


def last_press(zone, eid):
    """Match only the same output and press, excluding reconciliation timers."""
    from .runtime import journal
    history = journal(zone.hass, zone._entry_id)
    events = ([e for e in history.events if e.get('zone') == zone._settings['key']]
              if history else list(zone._events))
    for event in reversed(events):
        if (event.get('event') != 'output_dispatched' or event.get('light') != eid
                or event.get('operation') != 'turn_on' or not event.get('press_id')):
            continue
        trace = [e for e in events if e.get('press_id') == event['press_id']]
        feedback = next((e['offset_ms'] for e in trace if e['event'] == 'output_state_reported'
                         and e.get('light') == eid and e.get('state') == 'on'
                         and e['offset_ms'] >= event['offset_ms']), None)
        return dict(at=event['at'], dispatch=event['offset_ms'], on=feedback,
                    transition=event.get('transition_ms'), gesture=next((
                        e['offset_ms'] for e in trace if e['event'] == 'input_received'), None))
    return None
