"""LightLayer 1.1.0 acceptance scenarios. Never accept payloads from the client."""
from .schedule import category_values

LIVE = ('timing', 'wake_off', 'wake_return', 'wake_profile', 'levels', 'occupancy', 'stop_early')
FADE = 15
HOLD = 10


def snapshot(state):
    """Only take over an already lit bulb when its white state is reproducible."""
    if state.state == 'off':
        return {}
    a = state.attributes
    raw = a.get('brightness')
    mode = a.get('color_mode')
    if (state.state != 'on' or mode not in ('brightness', 'color_temp')
            or type(raw) is not int or not 1 <= raw <= 255
            or a.get('effect') not in (None, '', 'off', 'None')):
        raise ValueError('Switch the bulb off before testing')
    restore = {'brightness': raw}
    if mode == 'color_temp':
        k = a.get('color_temp_kelvin')
        if type(k) is not int or not 1000 <= k <= 20000:
            raise ValueError('Missing white temperature')
        restore['color_temp_kelvin'] = k
    return restore


def prepare(test, eid, kind):
    z = test.zone
    state = z.hass.states.get(eid)
    original = snapshot(state)
    if original and kind in ('wake_off', 'occupancy'):
        raise ValueError('Start with the bulb off')
    white = bool(z._settings.get('set_color_temperature') and
                 (not original or 'color_temp_kelvin' in original))
    if 'color_temp_kelvin' in original and not z._capabilities(eid)[1]:
        raise ValueError('Cannot restore white temperature')

    def target(b, k):
        attrs = z._scheme_payload(eid, state, (b, k if white else None))
        attrs.pop('transition', None)
        if 'brightness_pct' not in attrs:
            raise ValueError('Brightness required')
        return attrs

    def profile():
        current = z._schedule_values()
        return target(current.brightness, current.kelvin)

    if kind == 'levels':
        steps = [(4, target(*category_values(z._settings, p))) for p in ('day','evening','night')]
    elif kind == 'occupancy':
        steps = [(6, target(25, 3000))]
    else:
        active = profile() if kind in ('wake_return', 'wake_profile') else None
        rule = dict(start_brightness=3, end_brightness=35, start_kelvin=2300,
                    end_kelvin=3200, change_color_temp=white)
        steps = []
        for i in range(6):
            b, k = test._values(rule, eid, i / 5)
            attrs = {'brightness_pct': b}
            if k is not None:
                attrs['color_temp_kelvin'] = k
            if kind == 'wake_profile':
                for key, end in active.items():
                    start = steps[0][1].get(key, end) if steps else attrs.get(key, end)
                    attrs[key] = round(start + (end-start)*i/5)
            steps.append((FADE/5 if i < 5 else HOLD, attrs))
        if kind == 'wake_return':
            start = steps[-1][1]
            steps[-1] = (HOLD + .5, start)
            for i in range(1, 5):
                steps.append((.5 if i < 4 else 3, {
                    key: round(start.get(key, end)+(end-start.get(key, end))*i/4)
                    for key, end in active.items()}))
    return dict(original=original, initial=state.state, seconds=sum(s for s,_ in steps),
                desired=steps[-1][1], steps=[dict(seconds=s, desired=a) for s,a in steps])


def suite(settings, states, eid):
    """Run isolated examples using the real planner and a single output snapshot."""
    from .guided_test import scenarios

    demo = dict(settings, lights=[eid], relay_outputs=[], behaviors=[],
                motion_entity='binary_sensor.example', motion_timeout=6,
                motion_mode='presence', motion_on_brightness=25)
    samples = scenarios(demo, {eid: states[eid]})
    examples = {s['period']: s for s in samples}
    return dict(version='1.1.0', cases=CASES, examples=examples)

# ID, issue, mode and localized texts are deliberately independent of the UI.
CASES = [
    dict(id='timing', issue=100, mode='live', title="Light diagnostics",
         action="Press the physical switch once to turn on, then turn off and wait for the bulb to settle. The test will switch it on and off several times.",
         expected="Compare the last switch press with isolated commands. HA feedback does not prove the bulb emitted light. A lux increase can include sensor latency or other light sources."),
    dict(id='wake_off', issue=27, mode='live', title="Wake up and turn off",
         action="Start with the bulb off. Watch a 15 s stepped fade and a 10 s hold.",
         expected="The bulb reaches the target and goes completely dark after the hold."),
    dict(id='wake_return', issue=27, mode='live', title="Wake up and resume the profile",
         action="Watch the last steps after the 10 s hold. The profile is sampled at preview and checked at start.",
         expected="The level approaches the profile over 2 s before the original state returns."),
    dict(id='wake_profile', issue=27, mode='live', title="Wake directly into the profile",
         action="Compare the final step with the displayed profile target.",
         expected="The fade ends at the profile value, then the original state returns."),
    dict(id='stop_early', issue=35, mode='live', title="Cancel during a fade",
         action="Press Stop after the second step.",
         expected="The sequence stops and restores the original bulb state without a later restart."),
    dict(id='levels', issue=33, mode='live', title="Three daily profiles",
         action="Watch day, evening and night for four seconds each.",
         expected="The bulb follows the preview with its own limits. Its original state returns."),
    dict(id='occupancy', issue=52, mode='live', title="Short occupancy output check",
         action="Start from OFF. This checks only the bulb response without firing a sensor.",
         expected="The light stays on for six seconds and switches off."),
    dict(id='presence', issue=52, mode='simulation', title="Presence and vacancy plan",
         action="Review the commands for a temporary sensor and six-second timeout.",
         expected="The plan shows ON then OFF. The physical light stays unchanged."),
    dict(id='external', issue=42, mode='simulation', title="External OFF policy",
         action="Compare the decision below with your saved policy for external OFF.",
         expected="The planner respects the selected policy and retry limit without sending a command."),
    dict(id='external_real', issue=42, mode='manual', title="External control through Zigbee2MQTT",
         action="With the light on, change brightness then switch off via Zigbee2MQTT. Check Activity and restore the light yourself.",
         expected="Each change follows its own policy without a command loop."),
    dict(id='calibration', issue=35, mode='manual', title="Calibration and visual verdict",
         action="Use Test one bulb on a dark dimmable bulb. Try a low level and record visibility.",
         expected="The verdict is saved separately and tuning stays unchanged."),
    dict(id='library', issue=34, mode='manual', title="Bulb model match",
         action="Compare the Light Library suggestion with the HA model. Cancel the review.",
         expected="The source and confidence are visible. No settings change."),
    dict(id='setup', issue=36, mode='manual', title="First light and visibility",
         action="Use a clean test instance only. Review import, visibility and the first light tour.",
         expected="Defaults and exceptions match the HA entity registry."),
    dict(id='all', issue=30, mode='manual', title="Future lights",
         action="In an isolated controller add a light after selecting all lights for a common behavior.",
         expected="The new light participates automatically. Explicit selections stay unchanged."),
    dict(id='connections', issue=37, mode='manual', title="Filter connections",
         action="Select two rooms and group connections by gesture. Clear filters afterwards.",
         expected="Both rooms appear and clearing restores the full list."),
    dict(id='latency', issue=45, mode='manual', title="Feedback timing",
         action="Check output diagnostics after several brightness changes. Restore the initial brightness.",
         expected="Only confirmed changes contribute to the displayed response time."),
    dict(id='group', issue=46, mode='manual', title="Native group dispatch",
         action="Use a verified test group. Compare identical commands with different levels per bulb. Restore the group.",
         expected="Mixed commands are dispatched individually and feedback is per bulb."),
    dict(id='schedule', issue=47, mode='manual', title="Sunset boundary",
         action="Preview sunset plus 15 minutes. Compare with local HA time and cancel edits.",
         expected="The timeline includes the offset on the correct day."),
    dict(id='roles', issue=48, mode='manual', title="Role and exception",
         action="Preview two outputs with one role and a single individual override. Cancel edits.",
         expected="The override affects only the selected bulb."),
    dict(id='media', issue=49, mode='manual', title="Playback and manual override",
         action="With restore enabled, briefly pause within the delay, resume, adjust the light manually and stop playback.",
         expected="The brief pause is ignored and the manual change wins."),
    dict(id='conflicts', issue=50, mode='manual', title="Conflict diagnostics",
         action="Inspect a known script or scene that also controls the output.",
         expected="Diagnostics show the potential overlap without executing anything."),
    dict(id='dashboard', issue=51, mode='manual', title="Dashboard preview and undo",
         action="Preview both layouts. On a test dashboard create a new view and undo it.",
         expected="Existing views are unchanged and only the new view disappears."),
    dict(id='stuck', issue=52, mode='manual', title="Continuously active sensor",
         action="On a test light with a one-minute limit keep the sensor active until expiry. Clear it and trigger again.",
         expected="The light turns off at the limit and waits for a new activation."),
    dict(id='favorites', issue=53, mode='manual', title="Room favorites",
         action="Preview a favorite scene with role overrides in one room.",
         expected="The shortcut belongs to this room and unrelated lights are excluded."),
    dict(id='switch', issue=54, mode='manual', title="Behavior switch",
         action="Disable a test behavior in HA. Trigger it, re-enable it and trigger again.",
         expected="Only the new event runs. No old events are replayed."),
    dict(id='effects', issue=55, mode='manual', title="Aurora from OFF",
         action="Use a powered RGB test bulb with a short Aurora and restore enabled. Compare both start modes.",
         expected="Only-if-on skips the bulb. Default start runs the effect then returns to OFF."),
    dict(id='bulk', issue=56, mode='manual', title="Bulk preview and undo",
         action="Preview a change on two test lights. Cancel, repeat, apply and immediately undo.",
         expected="Both lights retain their original individual values."),
]
