# Controls, gestures and actions

[Česky](CONTROLS.cs.md)

A double press can dim the office light and run a script to close the blinds. If you want Home Assistant to decide what to do with the blinds, publish the gesture and use it as an automation trigger.

## Run a lighting action and a script together

1. Open a light in LightLayer and link the switch. Add a local **When** behavior, select the input and choose **Double tap (auto)**.
2. Select the light's turn-on action and set the brightness.
3. Select **+ Add action → Run script** and pick the blinds script. You can also use **Trigger automation**.
4. Under **Run actions**, choose **In parallel** or **In order**. Save and double-press the switch.

The first eligible gesture rule wins. Put actions that should run together in that one rule. Conditions and cooldown apply to the whole list. The primary action can have up to eight additional actions. Only one action can directly control the light. Check whether a scene or external automation in the same list also writes to that light.

- **In parallel** starts actions independently.
- **In order** waits for normal light commands to be sent and for each HA service call to return. Native light transitions may still be in progress. Wake-up effects, gradual switch-off and delayed switch-off count as started immediately. A script started via `script.turn_on` can still be running when the next action starts. For chains that need to wait for script completion, use an HA script.
- **Trigger automation** uses `automation.trigger` and checks the automation's conditions unless you opt into **Skip automation conditions**. Disabled automations are skipped either way. Direct invocation does not provide the original trigger's data.
- A missing target or service failure is recorded and other actions can continue. Pausing management or unloading LightLayer cancels queued steps. Scripts already started in HA can keep running.

## Start a timer after an HA action

In **1.0.1**, a local **When** rule can run an automation and then start a timer. For example, have a double press start an evening routine and leave the hallway light on for another 30 seconds.

1. Choose **Trigger automation** and select the routine.
2. Select **+ Add action → Turn off after delay**, enter 30 seconds and choose **In order**. For a fade, select **Gradual switch-off** instead. The allowed duration is 5 to 3,600 seconds.
3. Save and try the rule with the light on. The timer starts when the HA service call returns. **In parallel** starts the timer alongside the call.

Only one action in the rule may control the light. The timer skips a light that is already off. A new light command while the HA call is pending can invalidate the timer, including a change made by the automation itself. An error in one action does not automatically stop the others.

The next step can run as soon as the timer starts. To wait for the end, enable [behavior status](#observe-a-light-from-ha), select the light’s effects entity in an HA **Event received** trigger and choose `completed`. Check the event entity’s `effect` attribute for `delayed_off` or `slow_off`. Use the bulb’s state as a separate check if physical confirmation matters.

## Publish gestures to Home Assistant

On a linked control, enable **Publish gestures to Home Assistant** and save. Find its `event.*` entity in the LightLayer integration. A physical control linked to multiple lights publishes each gesture once. Publication works without a local rule and even if the local rule's conditions fail. Input learning, testing and the startup ignore interval suppress actions.

**Double tap (auto)** prefers a learned device double press. For compatible single-press inputs, LightLayer can recognize a double press in software. Software recognition waits for the double-tap window to expire before confirming a single press. Keep the recognition method consistent across lights linked to one control. Tasmota and dedicated Matter remote roles use device gestures.

In Home Assistant, choose the [Event received](https://www.home-assistant.io/triggers/event.received/) trigger, select the entity and choose `double_press`. Replace both example entity IDs with your own.

```yaml
alias: Close office blinds on double press
triggers:
  - trigger: event.received
    target:
      entity_id: event.lightlayer_office_1_gestures
    options:
      event_type:
        - double_press
actions:
  - action: cover.close_cover
    target:
      entity_id: cover.office_blinds
```

Depending on the control, other event types include `single_press`, `triple_press`, `long_press`, `release` and `rotate`. The `method` and `count` attributes provide diagnostic details. The entity state is the time of the last gesture. Two consecutive double presses change the timestamp but leave `event_type` unchanged, so watching that attribute alone will miss repeats.

**Use one route per automation.** If the automation listens for the event, omit its direct call from LightLayer. The same gesture can still control a light and call another script directly. If several lights share one switch, configure each direct call on only one light. Avoid feeding an automation's output back into its own input.

## Use a standalone control

Open **Standalone controls → + Add control**, name it and link at least one input. To publish events only, enable gesture publication and select **Save control**. No rule is required. You can also add a **When** behavior triggered by an input to run an automation or script or change the home mode. LightLayer creates no virtual light for a standalone control. If a button already belongs to a light, configure gestures on that light.

## Other local actions

- **Start behavior** targets an enabled **Wake up** or **While** behavior on this light. While conditions must currently match, and higher priorities take precedence. Manual light commands can interrupt an effect.
- **Stop behavior** targets a specific active behavior. To cancel a timer, choose **Delayed or gradual switch-off**.
- **Set home mode** updates the selected controller. A rule triggered by a home-mode change cannot set home mode itself.
- **Apply scheme once** turns the light on with the selected scheme's current values, leaving its saved assignment intact.

Direct calls and action lists are local to prevent a shared rule from calling the same service for every target light.

---

## Earlier review of overview controls

### User-facing changes

The administration overview is now an operational dashboard as well as a status view. Use ON/OFF buttons, a brightness slider on supported ON lights, and the native more-info dialog for additional controls. A relay-only light has no brightness control. The requested state is not treated as physical confirmation: actual reported state and the existing sequence/error indicators remain visible.

The overview uses `hass.callService('light', ...)` and the generated entity ID from the selected controller. It checks the generated entity's channel metadata, platform when available, availability, supported capabilities, and pending service requests. This is a UI guard, not a new authorization boundary. Native HA permissions and the existing admin-only editor remain unchanged. No direct physical-output service calls, new API endpoints, schema changes, or configuration writes are introduced by these controls.

The household card remains a separate Lovelace card. Its existing resource can be updated to `/lightlayer_frontend/household-card.js?v=1.1.0rc10`. Both controls handle HA updates while adjusting brightness and reject a stale commit when the entity becomes unavailable. Color temperature is available through the normal HA entity dialog when reported by the generated light; full RGB control is not exposed by LightLayer's standard light entity.

### Targeted review findings

| Finding | Status |
|---|---|
| Overview was read-only | Fixed: native light service control |
| Shared rule sensor/scene field chosen from a translated label | Fixed: stable identifier separate from label |
| Reported state ignored in some desired-state policies | Fixed in overview and household card |
| Frequent HA updates interrupt household slider interaction | Fixed; commit revalidates availability |
| Generated entities advertise unsupported dimming/color temperature | Fixed based on reported hardware capabilities; configured fallback before discovery |
| Overview search includes action-button text | Fixed: search indexed names, areas, device/trigger/output IDs and schemes |
| Some light-state and accent colors have low contrast | Improved for overview and main primary controls; custom themes vary |
| Registry mapping can become stale after a native HA rename | Common mismatches now rejected; refresh/reload panel after external registry changes |
| Successful service call is not proof of device state | Existing optional verification remains off by default; live reports and failures are separate |

### Remaining gaps before publication

- Actual HA lifecycle, restricted user permissions and hardware interoperability are release gates. Local tests use mocked HA and locale fetches, not a running HA system.
- Visual Lovelace configuration, automatic resource registration and automatic area grouping are not implemented. Manual registration/YAML remain supported.
- Dedicated RGB controls and per-bulb color controls in the standard generated light entity are not supported. The existing color-temperature path and supported While effects are unchanged.
- Occupancy at startup, after a suspended period expires, and recovery from unknown sensor state warrant a separate policy review. The event-driven occupancy engine intentionally does not blindly switch lights on at startup. Beta 5 callback protection remains intact.
- HA-reported device capability metadata can be incomplete or delayed. In that case the virtual light uses configured defaults until authoritative information appears. Native HA capability refresh should be tested on real devices, including mixed bulb groups.
- Indirect feedback loops involving groups/external automations, simultaneous edits from multiple browser sessions, and external entity renames remain important end-to-end cases. A direct feedback-loop guard and configuration rollback already exist.
- A dedicated independent security/supply-chain audit, final attribution and remote Marketplace validation remain outstanding.

### Verification

235 Python regression tests, including seven new hardware-capability tests. Eleven independent browser workflows (ten focused plus one broad regression); the new workflow covers direct commands, request suppression, feedback, rejected calls, brightness updates, unsupported devices, stale mappings, Czech shared rule routing and simulated HA light/dark themes at desktop and mobile sizes. Theme checks are representative, not a full accessibility audit. No live HA or hardware results are claimed.

## When behaviors overlap

Manual light controls can interrupt the running effect. By default, While alerts have priority 80, wake-ups 50, timed switch-off 40 and motion or presence 20. Higher values win. Set a behavior's priority from 1 to 100. Equal priorities follow saved order. An active timed switch-off has a fixed priority and wins ties. Adaptive scheme updates wait for effects to finish.

Motion therefore leaves a wake-up running by default. A scheduled alarm skipped during an alert is never replayed. While conditions are checked again on changes. Manual dismissal suppresses an alert until its condition clears. Cancelling an effect does not issue an extra turn-on command. A While condition ending normally honors the configured restore option.

### Observe a light from HA

In the light's advanced settings, enable **Expose behavior status in Home Assistant**. The optional sensor reports `idle`, `wake_up`, `while`, `slow_off` or `delayed_off`. It includes active behavior, manual hold, occupancy suspension, scheme and period, scheme overrides, timed switch-off and the next scheduled alarm. Remaining seconds are sampled on minute ticks. Use `sleep_fade_ends_at` for a precise countdown.

Use the separate effects event entity to listen for `completed`, `cancelled`, `skipped` or `failed`. To react only to a successful wake-up, filter for `completed` and the attribute `effect: wake_up`. Completion means the command sequence finished. Check the physical light's state if the automation needs confirmation from the bulb. Pausing management makes status unavailable. Reloading does not publish an outcome for the interrupted run.

## Output roles

Open the full light editor and expand **Output roles** under Smart bulbs.
Assign Main, Accent, Ambient, Orientation or a custom name to one or more
bulbs. Roles belong to this managed light. A supply relay has no dimming role.

For example, set Ambient to 50% scale and −300 K. A profile requesting
80% and 3000 K now gives those bulbs 40% and 2700 K. An individual 75%
scale replaces the role scale, giving that bulb 60% and still 2700 K.
Clear an individual field to inherit it again. Unassigned bulbs keep their
own adjustments. The preview shows each period before saving. Unsupported
attributes are omitted and white temperature stays within device limits.

## Media playback

In Shared behaviors, choose Media playback and create one rule per playback
state. Leave the player blank to watch all players or select a specific one.
The source filter matches the exact source name. After the configured delay,
playing wins over paused, then idle (stopped), then off. The first matching
rule whose conditions pass runs. A brief pause can be ignored by setting
the delay to one or two seconds.

Enable Restore previous light state on a playing or paused light action
to return to the original values on stop, off or leaving the source.
A matching stop or off action takes precedence. Manual holds, newer commands
and changed light values prevent stale restoration. Unavailable is not off.

## Inspect competing actions

Settings → Configuration validation can follow enabled automations through
scripts and scenes. A script or scene listed independently may be called
manually. Its presence does not prove that it changed a light. Open a path
to inspect the entities in Home Assistant. The scan marks dynamic targets,
missing calls and cycles as uncertain. It stops after eight linked entities
or when the scan budget is reached. The room warning compares known areas
of scene members with the areas of managed outputs.

Active Adaptive Lighting switches are checked when their light list is
available. TraceLayer entity links appear only when present. Neither
integration is required. The scan never executes actions or templates.

## Continuous lighting limit

Expand **Continuous lighting limit** inside Motion & Presence. Zero disables
the limit. A positive value counts minutes from a sensor turning an unlit
light on. A brief absence followed by renewed motion keeps the original
deadline. The ordinary vacancy delay can still switch the light off earlier.

When the limit expires, Activity records why the light turned off. A sensor
that remains active must clear before it can reactivate the light. Manual
control cancels the limit. After a restart, the timer resumes from the saved
start time only if Home Assistant restored that sensor's occupancy data.

## Build a dashboard view

Open Settings → Dashboard builder. Choose all current and future lights
on this controller or select up to 40 registered lights. Compact mode hides
sliders and status details. Enter an optional local FloorLayer view path.
Previewing the Household card does not send commands. Download YAML for
manual installation or register the Household card module and confirm Add
view on an existing storage dashboard. Automatic or YAML dashboards cannot
be written here. Undo applies only to the last view created by this controller
and refuses to remove a view edited in Home Assistant.

### LightLayer scenes

Open Lights → LightLayer scenes. Select a room or an unassigned managed light.
Set default brightness and white temperature, then override any named output
roles. Zero brightness turns that output off. Preview lists missing roles,
unavailable bulbs and unsupported values without sending commands.
A favorite appears as a shortcut for the selected room. Applying a room scene
skips paused and relay-only lights. A local When action applies the same
portable scene only to its managed light. Remove those assignments before
deleting the scene. Home Assistant scene actions keep their own entity picker.

### Color effects

In a local When rule select Color effect and one assigned color bulb. Choose
Rainbow or Aurora, brightness (1–100%) and duration (5–300 seconds).

- **Start** turns the selected bulb on by default. Choose Only if already on to
  skip a dark bulb. Unavailable bulbs are skipped. The effect never switches
  a supply relay or other bulbs in the room.
- **Finish** restores the original state by default, including OFF. You can
  instead apply the profile in effect at the end, switch off, or keep the last
  color and brightness. The profile uses the bulb's own tuning and limits.
- A manual change, OFF, pause, unload or a replacement light command cancels
  the finish action.

Rainbow prefers a native loop with a stop option. Keep last color and
brightness uses software steps so the last color stays fixed. Software
effects send at most one animation frame every two seconds. Only one effect
runs per managed light.

## Physical outputs and lighting schemes

In the light editor, open **Light**. Select an entity ID to open its Home Assistant details. **Replace this bulb** or **Replace this relay** lets you compare a replacement before confirming. The virtual light and scheme stay in place. Check any external automations referencing the old physical entity separately.

For smart bulbs with a supply relay, turning the light on restores the supply first. **Power settings** controls whether the relay stays on when the bulbs turn off. Device visibility lists defaults and individual exceptions. Hidden outputs still work in LightLayer.

**Lighting scheme** lists limitations per bulb. A mixed group keeps settings that at least one bulb can use. An unsupported setting is disabled without clearing the saved value. If native transitions are unavailable on a dimmable bulb, select Software steps to enable fade durations.

## Test scenarios for 1.1.0

Open a saved managed light as an administrator. Under Smart bulbs → Diagnostics
choose Test scenarios and a physical output. Save edits first. The selector
shows progress for this bulb. Results stay in the current browser tab when
session storage is available. Export before closing the tab or repeating a
scenario. Notes are included verbatim in the local JSON file.

- Simulation runs a planner with isolated inputs and sends no commands.
- Live tests show the actual output, targets, timing and original state
  before confirmation. Use a non-critical bulb you can see. Real commands
  may trigger other HA automations. Neither the alarm nor your configuration
  is edited. These short sequences exercise output behavior independently
  of the real scheduler and sensor triggers.
- Manual checks describe the steps and expected result. Undo manual changes
  yourself. Return to this tab to record your verdict.

For wake-up with timed OFF and the short occupancy check, start with the bulb
off and its supply on. Other live sequences also accept a steady dimmed or
white-temperature bulb with readable settings. Turn off RGB bulbs first.
Stop requests recovery. Lost heartbeats also end the run. A competing command
takes priority, including during recovery. If control is lost or the device
does not report the expected state, inspect the bulb directly. A restart of HA
during a test can prevent recovery. Restoring OFF cannot restore the bulb's
internal last-on memory.

## Setup, scenes and press timing

Import a JSON backup on the welcome page or start guided setup. Choose visibility and a room preset, then preview brightness, white temperature and fades before saving your first light. The preview sends no commands. Open Scenes to manage room favorites.

When only a single press is assigned, a recognized double or long press runs it once. Explicit gestures keep their own actions. For momentary entities select the active edge and set the long press threshold (100–5000 ms). Release before the threshold for a short press. Zero keeps immediate response. Devices that send only a completed gesture decide the duration themselves.

Open Activity and expand Press timing after refreshing history. Offsets start at the input callback. Compare the gesture decision, relay waits and outgoing request with matching HA reports. Transition time is requested duration. HA can report ON before a fade ends or omit the matching context entirely.

## Scenes and automation

Choose **LightLayer scenes → New scene**, select managed lights across rooms and preview their outputs. Start from a preset, enter values manually or capture the selected lights from HA. Capture replaces draft values. Individual bulbs override the light settings. Leave unchanged skips a bulb. RGB and effects depend on reported capabilities. Room presets can still run in a chosen room or seed a new targeted scene.

For Cinema, choose **Keep active** and **Restore previous state**. Under **Scene automation**, enter the projector entity, for example `switch.projector`, and match `on` (or `playing` on a media player). Entering this state starts Cinema, leaving it stops Cinema. Unknown and unavailable states are ignored. Saving and loading do not replay actions. Optional start and end automations must be enabled and meet their own conditions.

Choose selected lights, an HA area or the entire controller. Membership is resolved at activation. In **Scene order**, drag Cinema above Quiet or use the arrows. Cinema takes the living room while Quiet keeps the rest of the home. With Quiet first, Cinema waits for Quiet to end and checks the projector again. The preview assumes all scenes are running without overrides. ✓ marks controlled lights and arrows point to the winning scene. Saving updates active scenes too. New scenes start at the bottom. A scene only fires its start automation once it controls at least one light.

A blocked manual attempt in the panel opens a dialog. Cancel discards the request. Apply to available lights excludes conflicting lights for this run. Override temporarily takes precedence until the scene stops without changing saved priorities. A one-shot override stays active until stopped. HA service calls and switch gestures cannot open this dialog. Fully blocked manual requests are never queued.

Apply once ends after dispatch without restoring. Until next action yields to the next command. Temporary and Keep active suppress ordinary motion and profile changes. A manual command wins over restoration for the affected light. End options restore known prior values, apply the current profile, turn off or release control. Active sessions and snapshots are discarded at restart.

Call `scene.turn_on` on a targeted scene or use `select.select_option` on **LightLayer Scene**. Its `options` attribute contains the names and `—` to stop all scenes. Stop individual scenes in the panel. The selector shows the highest-ranked active scene. Its `active_scenes`, `waiting_scene_ids`, `override_scene_ids` and `scene_by_light` attributes expose concurrent activity. Portable presets without fixed targets remain separate. The event `lightlayer_scene_changed` includes `entry_id`, `scene_id`, `name`, `phase` (`started` or `ended`) and `reason`. These events describe session changes and cannot confirm physical illumination.

## Overview order

Drag the dotted handle beside a section heading or light name. Use arrow keys on a focused handle, or tap it to move the item or restore the default order. Light order is local to each section. Your browser remembers each grouping separately for your user and controller. Reordering never changes wiring or the bulb switching sequence.

## Device support and timing

Open **Settings → Device Library** to browse mapped light, switch and relay models. For bulbs, local observations show saved test results for matching hardware and firmware. They never change the behavior of another bulb. Choose **My mappings** for local recipes or **Built-in mappings** for bundled support. A model can have both. Open its name for mapping details. Relay entries require a relay mode mapping. **Manage switch recipes** opens learning and review.

In the editor or wizard, **Choose from Home Assistant** opens a picker for the current field. Adding an output changes the draft. Inspect a switch before linking it. **Light Library** in the output section still lets you compare the selected bulb with a catalog reference.

Expand **Profile by bulb** in a scheme or light to check dimming and white temperature. Hover over the heading for a quick preview. An explicit device override takes precedence over reported support.

For one light, open **Switch → Press timing**, press the switch and refresh. Compare the time to send a request with the first ON report. The clock starts when LightLayer receives the event. Home Assistant cannot measure the first visible light.

## Edit linked devices

Choose **Edit** beside a switch or bulb. **Apply to draft** keeps the changes in the light draft. **Cancel** or Escape restores the draft as it was when the dialog opened. Save the light when finished.

### Illuminance schedules

Choose **Illuminance sensor** as the time basis of a three-period scheme. By default, below 20 lx is Night, above 200 lx is Day and the range in between is Evening. With 5 lx hysteresis, Night lasts until 25 lx and resumes below 15 lx. Keep the margin below the lower threshold and below half the gap. A missing or invalid reading uses the clock times. LightLayer reads current lux on start and when selecting a period. Continuous updates use the existing minute check.

### Entity thresholds

In a numeric trigger, an additional numeric IF condition, the Motion & Presence ambient light limit or either illuminance boundary, choose **Fixed number** or **Value of an entity**. Select an `input_number`, `number` or `sensor` in the same units. Only a change of the watched value can trigger the rule. LightLayer compares both readings with the current threshold. Shared IF conditions use one snapshot across targets.

If a threshold is missing or nonnumeric, the trigger or condition does not match and a motion limit blocks turn-on. A scheme uses clock times while its thresholds are unavailable, reversed or too close for its hysteresis.

### Full restore or selective import

Choose a controller backup in Configuration backups or Setup. **Import selected** keeps other lights and supports older v4 files. **Full restore** uses the entire new backup, including scenes, setup progress, Home mode and visibility. Check the lights that will be removed and reassign missing entities and rooms before confirming. Back up the current controller first.

LightLayer adds missing switch recipes without replacing conflicting recipes in the installation. Overview layout is restored for the current browser and user. This does not recreate HA devices, external automations, test history, timers or active scenes. Keep a Home Assistant backup for installation-wide data.

### Light diagnostics

In a saved light, open **Diagnostics → Light diagnostics**. Switch on with the physical button, switch off again and let the bulb settle. Select a powered, dimmable bulb and optionally a nearby illuminance sensor. Check the preview and confirm only when repeated switching is safe. HA automations may respond.

The last recorded switch press uses input time as zero. Each isolated test starts from OFF with its own clock. Compare a bare HA call, 25% brightness, supported white temperature, the instant scheme and a native fade up to ten seconds if configured. Use the actual switch trace for software or multi-step fades. HA ON is an upper bound measured after the service returns and ON is reported. Lux marks the first observed rise by at least 1 lx and 5% after acknowledgement. A slow sensor or other light sources can skew this result. The test stops on lost ownership and never overrides a newer command to restore the bulb.

### Selecting several items

In scenes, Connections filters, scheme assignments, shared behaviors, weekdays and dashboard views, open the field and type to filter. Choose several items without closing the list. Use the arrow keys and Enter, or click a row. Remove a chip with × or press Backspace in an empty search. Escape or a click outside closes the list. Select all adds the matching options. The separate all-lights setting also includes future lights.

### Scene scope

Select several rooms and individual lights in the same dropdown. Room membership is checked on activation, so new lights inherit the scene default. An explicitly selected light stays in scope when moved to another room. Each light is addressed once. Choose **Entire controller** to replace the selection or remove a selection using its × button. Overlapping scenes share targets. Their priority order determines which wins when both are active.

### Copy a light or use a Light Preset

In **Add light → Start from**, choose **Copy existing light** for a one-time copy. Give it a new name, select the room and map the outputs and sensors. Link physical switches again and review any input rules before saving. The copy keeps its shared lighting scheme, so edits to that scheme still affect both lights.

To share future settings, open a saved light and choose **Entity → Light Presets → Save as preset**. Choose this preset in **Add light**. After selecting devices, you can skip to review. Save any local changes before selecting **Update preset from saved light**. Review the affected lights and fields. Values that differ from the previous preset stay local. The update reuses motion timing on lights with a motion sensor. Physical controls, device assignments and executable actions remain local.

**Reset to preset** replaces local tuning. **Unlink** keeps the current settings. Save the light to confirm either operation. A full backup preserves presets and links. Selective imports detach a link when the matching preset is unavailable.

## Find the supply relay

With automatic wiring or a smart relay and smart bulbs, choose the bulbs and link their switch. In the wizard you can leave the relay empty until this step. If LightLayer finds one matching output on the same device and channel, check that it powers **all selected bulbs**. For detached inputs, keeping power on lets the bulbs stay reachable. Choose **Use this relay** to change the draft or dismiss the suggestion. Review or remove the relay under Outputs before saving. If the match is unclear, choose the relay manually.
