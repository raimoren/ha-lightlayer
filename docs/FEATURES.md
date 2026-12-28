# Lighting features and household card

LightLayer uses schema v4 and stable managed-light keys. Basic schedules are the default. For existing private-preview installations follow [the migration guide](UPGRADE.md). Test these options on a single noncritical light first.

## Verify output commands

Terminal light commands are also monitored in the background after settling and on the minute watchdog. The same retry limit and tolerances apply. This check compares only Home Assistant feedback, not physical measurements. A settled external report is adopted in adopt mode; no supply relay is turned on to correct a bulb. No old command is replayed after restart.

Open a light → Advanced → Command verification. Enable **Verify output feedback**. Set retry limit, timeout, brightness tolerance (percentage points), and temperature tolerance (K). The synchronous check is disabled by default; when enabled the default allows two extra attempts after the original request, a three-second verification window, five percentage points and 200 K of tolerance. Native transitions receive grace time. The overview and debug logs distinguish pending, confirmed, failed and cancelled. Retries send explicit ON/OFF commands, not toggles or power cycles. A late acknowledgement avoids extra traffic, and newer recognized user control cancels the sequence. A failed bulb OFF does not trigger an automatic supply cutoff when verification is enabled.

Confirmation is of HA's *reported* state, not independent electrical measurement. Verification covers normal output commands, terminal timed OFF and continuous scheme adjustments; it does not verify each intermediate Wake up/While effect step. Initial service exceptions are logged, not automatically retried. Missing/unavailable outputs are not blindly retried. A contextless report cannot always be attributed to an external action. A device that reports optimistic state can still falsely appear confirmed. Status resets on reload.

## Manual override

Advanced → Manual scheme override → Resume automatic scheme: next normal switch-on, timed hold, or explicit resume. Explicit brightness and color changes can pause their respective adaptation attributes independently. Continuous refresh targets only bulbs already ON and does not restore supply. Resume clears scheme holds, not occupancy manual holds. If a sequence is active, the refresh can be deferred. Raw device reports are recognized after sequence settling when HA reports the change. Explicit external ON with no attributes conservatively holds both; external OFF is not undone by scheme refresh. Holds reset on integration reload. This is scheme brightness/temperature protection, not full preservation of arbitrary RGB effects across explicit ON commands. Timed resume is evaluated by the periodic runtime (approximately one minute granularity).

**Adaptive Lighting coexistence:** use one authoritative adaptive controller for each attribute. To let Adaptive Lighting manage a bulb, prefer LightLayer's on-turn-on-only scheme or avoid concurrent adaptation; check manual override in the live overview. LightLayer recognizes external HA commands, but has no dedicated Adaptive Lighting API coordination and cannot guarantee that two independent controllers will not fight.

## Advanced lighting schemes

### Interactive schedule editor

Choose **Custom** in the setup guide or light editor, or edit a shared scheme under **Lighting schemes**. Editing the graph only updates the draft. Save the light or scheme when you are ready.

![Brightness and white temperature with matching times](screenshots/schedule-editor.webp)

- Select a point to enter precise values or drag it horizontally to move both tracks in time. Drag vertically to change just the selected value. The fields below the chart follow time order. Moving a point across pages opens its new page. Brightness starts at 1%. Turning off is a separate action.
- Select an empty spot or **+ Add point** to enter a time to the minute. The first addition converts the three fixed periods into named periods. New periods apply to the days on the active tab. Use **Add schedule** to separate days and **Compare schedules** to inspect other tabs.
- The filled area shows brightness and approximate white temperature. Enable **Control colors**, then open a point and choose a color. Clear **Point color** to return to the white settings. Turning off color control preserves the saved colors. RGB-capable bulbs use the selected color instead of Kelvin. Other bulbs use supported white settings. Smooth interpolation blends adjacent RGB points. White and RGB modes switch at the next point.
- Starting with 1.1.1, the chart uses the date and time zone of Home Assistant. Place a point on the chart and select Clock time, Sunrise or Sunset. Enter an offset such as +1:10 or -0:30 (up to three hours either way). Dragging a solar point changes its offset. The stored clock time is used if the event cannot be calculated, for example during polar day.
- Change **Time basis** even after adding periods. Switching to clock times freezes the preview times. Switching back in the same draft restores the anchors. For a saved clock-only scheme the editor proposes sunrise for Day and sunset for Evening. Review individual anchors and weekday assignments before saving. Illuminance schedules still show fallback times. Named periods take precedence over the illuminance sensor.
- Choose fixed values or smooth interpolation. The graph shows the requested settings. Individual bulbs can have narrower limits.

![Fade in and fade out on a shared scale in seconds](screenshots/fade-editor.webp)

Drag a fade endpoint or change the duration below it. The two graphs share a scale that adjusts to the longer duration. Use the numeric fields or sliders to set a longer time, up to 60 seconds. Instant mode ignores saved durations.

### Named periods

Open Lighting schemes (or a light's Custom scheme) → Customize periods. LightLayer supports up to 1,440 named periods per scheme, each with a clock time or sunrise/sunset offset (-180 to +180 minutes), a fallback clock time, days assigned by schedule, brightness and Kelvin. Each start lasts until the next start across midnight. At least one period must start on each weekday; names and identical starts must be distinct. Actual solar timing uses HA's location/date. If unavailable, the configured clock fallback is used. The chart uses solar events calculated by HA even when sun.sun is missing. Actual effective period is shown in live status. Overlapping solar/clock starts are resolved deterministically in configured order.

Choose fixed values or linear interpolation. Enable Update while ON for ongoing adjustment; otherwise the curve is sampled at switch-on. Each period retains a Day/Evening/Night category so existing conditions still work. An explicit Apply lighting period action selects the first matching named period in that category (or the basic value if no match). Special home modes can still be handled by Shared behaviors; there is no automatic mode-to-scheme assignment yet.

## Replace physical output

Save or discard your draft. Open Devices and expand Replace physical output under an existing output. Choose a same-domain registered, enabled output that is not already assigned. Review availability and reported capabilities, then confirm. The generated light ID, stable key, scheme assignment and LightLayer references remain. No physical commands are intentionally issued. The config entry reload may interrupt running actions. This does not rewire a relay, rewrite native HA references, replace an input, or inspect third-party configuration. Make a full backup first.

## Input timing and occupancy

During the existing learning/test capture, try three separate single presses with pauses, then a quick double tap. Input timing shows observed actions, intervals, possible ON/OFF press edge, and native double events. Apply a suggestion only after verifying the physical button behavior. No device firmware changes are performed; timing cannot always distinguish latching from momentary behavior.

For a dedicated observation-only test, select a device in Physical inputs and choose **Test double tap**. Press one button three times with pauses longer than the configured window, then try two or three double taps with pauses between pairs. The report shows observed native double-type events and independent software-pair counts, measured intervals, and ignored events for each physical channel and event transport. Do not add the two counts: devices may report both. Unconfigured state inputs show both-edge, ON-only and OFF-only interpretations rather than guessing which edge is the press. Compare single-press behavior to double taps before selecting the appropriate edge. The test uses the draft timing settings, not an actual behavior execution; it neither links an input nor modifies configuration or sends output commands. During any physical-input learning or observation test, LightLayer temporarily suppresses the selected device’s mapped input actions (including matching input rules in other controllers), discards queued gestures for that device, and continues recording observations. Finish/cancel restores control, with a 90-second automatic timeout. Other HA controls, external automations, existing unrelated behaviors and hard-wired relays are not disabled. Missing native events are not proof that the device lacks native support. Use normal learning to link observed inputs.

Motion & Presence has an optional adaptive vacancy delay: the configured delay is the floor; quick presence returning within 60 seconds of an automatic OFF increases the next delay up to the configured cap. Longer gaps decrease it towards the floor. Pause 30 min / Resume are available in Overview. Suspension cancels a pending vacancy timer, not a fade already in progress. Resume does not immediately switch lights; new sensor events drive behavior. Learned delay and suspension reset on reload.

## Switch library

Completed normal learning and dedicated double-tap tests accumulate locally in Home Assistant storage, keyed by reported manufacturer, model, model identifier, hardware/firmware and integration combination. The device picker marks previously tested profiles; selection shows the matching profile's test totals, native evidence, software pair candidates and empty captures. Missing product identity is not guessed. Different firmware/integrations are separate profiles, and even an exact match is not proof of identical wiring or switch mode.

The database includes bounded recent test summaries (12 per profile, up to 200 most recently tested profiles), aggregate counters, timing settings and measured intervals, normalized gestures and restricted standard action patterns (e.g. double_l1), transport and press-edge interpretations, potential momentary edges, and recognized device-mode enumerations when available. Alternative ON/OFF interpretations and duplicated transports are independent evidence, not proof of a physical double tap. Cancelling or timing out does not add a completed test. It does not retain source or entity IDs, MQTT topics, device names, arbitrary raw action labels, serials or absolute event timestamps. Product metadata is integration-provided; review it before sharing.

In Activity history choose **Download switch library** to export only these model observations as JSON. The full **Download debug logs** report also includes the installation-wide library, but still includes controller and household configuration elsewhere; share the smaller library export when contributing device information. Data persists across HA restarts. There is no automatic upload or automatic setting change. The bundled community catalog is separate from the local database.

### Community catalog

Each release ships `custom_components/lightlayer/switch_catalog.json`. This is a separate, read-only catalog validated at release time and loaded locally, with no network fetch. The device picker displays Community match for exact reported product/firmware/hardware/integration matches. Selection shows the local test counts separately from the community report counts, plus observed candidate timing settings and press interpretations where available. Firmware or mode changes may affect behavior; no profile automatically configures an input, and reports are not independent device counts or proof of native support.

The catalog initially contains no records until actual reviewed test exports are contributed. Maintainers can add or replace reviewed snapshots using the offline curator described in [SWITCH_CATALOG.md](SWITCH_CATALOG.md). Invalid or missing bundled data does not prevent local learning. The debug report includes catalog availability and profile count separately; the local library export never includes community observations.

### Reusable switch recipes and guided learning

Physical inputs automatically inspect a selected switch. Matching recipes appear with the exact channel/action, input transport, detected gesture mode and timing. Choose **Use preset** to fill the light draft without a hardware test. Existing sources and their light-wide timing settings are not silently replaced. The new input remains inactive until the light is saved. A preset can propose a disabled double-click behavior with the learned native/software mode; choose its action and enable it separately.

If no recipe resolves (e.g. different firmware, integration, observed operating mode, or missing action/endpoint), choose **Start guided learning**. Press one button exactly three times with at least two seconds between presses, then perform two double taps with two seconds between pairs. The live guided progress separates press and release edges and displays native/software double-tap counts independently. A reliable single phase is required before a reusable recipe is saved; unconfirmed double gestures remain single-only. The guided recipe uses an existing MQTT trigger, device-specific Zigbee2MQTT topic, or a uniquely identifiable HA event/state entity. Where an integration provides a generic endpoint marker (Button 1, Button 2, etc.), the marker can distinguish multiple entities. If the same-device source is usable but not portable, learning can still offer it for this light. Basic learning remains available. Relay state alone is not automatically stored as a reusable preset.

**Settings → Device Library → Switches → Manage switch recipes** shows local learned recipes, manual untested entries, and bundled reviewed community recipes; test a device without creating any light; add a manual recipe with exact model identity and transport/actions; delete local recipe records without altering linked lights; and download learned recipes for separate review. Manual entries are explicitly labeled, never promoted to learned evidence, and require you to select them explicitly. Community recipes only become reusable when a maintainer separately reviews a portable learned mapping alongside its corresponding observations. Unknown integration paths (for example a device that exposes only a vendor bus event unsupported by the current listeners) require learning or direct entity linking; a model match alone is insufficient.

## Household dashboard (optional Lovelace card)

For 1.1.0, in HA dashboard resources add `/lightlayer_frontend/household-card.js?v=1.1.0` as a **JavaScript module**. Refresh the browser after registering the resource. Use the following YAML as a starting point for a Manual card.

```yaml
type: custom:lightlayer-household-card
title: Home lighting
entities:
  - entity: light.your_managed_light
    name: Bedroom
    group: Upstairs
  - entity: light.your_other_managed_light
    name: Hallway
    group: Downstairs
```

Replace the illustrative IDs with the generated HA entities, not the physical bulbs. Supports 1–40 managed light entities, groups, ON/OFF, brightness when supported, more-info, timer cancellation and scheme resume. The card uses regular HA service calls and the permission-checked LightLayer entity actions `lightlayer.resume_scheme` and `lightlayer.cancel_timed_off`; no admin editor API is needed. It has no automatic dashboard installation or visual configuration editor yet. A non-LightLayer entity is not controllable through the card. Test permissions on your installation.

## Hardware checks

Follow the [Home Assistant and hardware checklist](TESTING.md) before relying on these features. Automated tests use simulated devices and browser fixtures. Verify physical controls, permissions and device responses on your own installation.

## Lights management

The Lights sidebar destination contains the complete list, grouped by the virtual light's HA Area. Search and state filters, expandable area groups, and a compact list or detailed cards view are available. The list has reported ON/OFF switches and vertical brightness sliders for dimmable lights. Select matching lights or a group to reveal the sticky action bar: Turn on, Turn off, Enable, Disable, Remove. Remove is confirmed, checks the saved configuration revision, and reloads the controller once. Review shared input dependencies before removing a light.

Enable/Disable is distinct from ON/OFF: disabling management pauses LightLayer-originated inputs, rules, occupancy, timed effects and continuous scheme adjustments for that managed light. It retains the HA entity and saved configuration and does not send a new power command. Existing manual HA service calls still work, including external automations using the generated entity. A hard-wired relay, an external automation or a hardware-native fade already sent cannot be canceled by the pause. Re-enabling resumes normal configured automation, including current applicable conditions. Other managed lights' timers are not reloaded by enable/disable. Older saved lights default to enabled.

### Native Matter remotes (b16 acceptance candidate)

IKEA BILRESA dual-button (E2489) and scroll-wheel (E2490) remotes can be
learned from Home Assistant's native Matter event entities. In the light editor,
open **Physical inputs**, select and inspect the Matter remote, and use **Matter
remote learning**. Choose a button or wheel channel and direction/press, then
perform that exact control twice, with a pause between events. Confirm with
**Use detected input**. No LightLayer input actions are executed for the tested
device while the session is active. The learned endpoint is linked to the draft
light and a local When behavior is created; save the light to activate it.
Previously learned endpoints on saved lights can be reused without learning
again.

A button defaults to single-press toggle; additional When rules can select
native double, triple, long press or release when the remote and HA report them.
Wheel directions default to ±5 percentage points of brightness per reported
notch; edit the When action to change the signed step or use a signed Kelvin
step instead (e.g. +200 K / −200 K). Relative adjustments never turn on an
off light. A light without the corresponding capability ignores the adjustment.
All three wheel channels are independently learned; no assumptions are made
about HA entity names or endpoint ordering.

This uses completed native HA events, not direct Matter cluster subscriptions.
It does not promise immediate single clicks, continuous hold-to-dim or
lossless fast-wheel rotation. Long press/release are discrete configurable
gestures when exposed by HA. The b16 build needs real Matter-over-Thread
hardware testing.

### Restored dashboard overview (b18)

The main Overview again shows the b14-style cards for all managed lights, with live power and brightness controls, state metrics, search and Area filters, and expandable details and connections. The compact Lights page remains available for grouped management, selection and bulk actions. HA Area changes refresh either view. Sidebar navigation remains fixed and does not duplicate light entries.

### Switch configuration updates

The Overview shows recommended mapping updates for the active controller. Choose **Manage switch recipes** to review learned and bundled community recipes (including new release mappings); no changes happen automatically. Already-current lights are collapsed. Other matching-model devices are listed with the reason they were excluded. If only known firmware versions differ, select **Review different firmware**, review the actual and recipe versions, manually select those lights and confirm; hardware, identity, integration, observed input mode and physical endpoint checks remain required. Retest every firmware exception on hardware. Local learned recipes take priority in recommendations; alternative community mappings are explicitly reviewable. The current light draft is excluded when reviewing in its editor.

### Converter-backed switch library

Settings → Device Library → Switches → Manage switch recipes contains a searchable bundled catalog of 844 action-capable or relay-separation-related model/vendor entries from zigbee-herdsman-converters 26.143.0. This includes branded variants; a listed model may have multiple hardware/firmware-specific definitions. Bundled action lists are possible model actions, not promises for every firmware. Known Sonoff gates are shown explicitly. The unified Device catalog can be filtered by provider and searched by model or advertised action. 115 model/vendor entries declare full relay detachment or smart-bulb mode; model details also show scene-mode, procedure-dependent or partial decoupling capabilities. In total 155 model/vendor entries declare a relay-separation-related setting. Nested and endpoint-specific properties and their advertised values are included, including conditional Bosch and Shelly settings sampled using synthetic cached attributes/endpoints at build time. Scene mode is not proof of constant power, and a declaration does not establish that the mode is currently enabled. Devices without an action enum require guided learning. No relay modes are changed by the library. When Zigbee2MQTT uses the default base topic, LightLayer also reads its retained bridge device metadata and matches exact IEEE identities to show the installed converter’s action enum and reported firmware. Custom bridge base topics are not discovered automatically in this version. No data leaves HA.

Inspect a switch from the library or a light. When a local action enum is available, choose an advertised single/double action group for the correct physical endpoint. The mapping is only added to the draft after confirmation; save and physically test it. Existing input transports are not mixed. Advertised actions are not treated as verified hold/release capabilities, learned recipes or bulk update recommendations. The verified learned/community recipe workflow remains separate.

### Switch library review and firmware retests

The Switch library has an installed-switch list, a unified supplied Device catalog, My recipes, and Review & updates. Select Extend profile on a reusable recipe to create a named local copy with editable mapping, timing and expected modes. These variants remain untested; Tasmota copies retain the observed configuration and allow timing adjustments only. The catalog groups learned, manual and community recipes plus Zigbee2MQTT and Matter references by exact model identity, with providers clearly identified. Open a model to review firmware, configuration variants, reported settings and current saved input mapping. Installed rows link to the corresponding model and light configuration. A linked recipe is distinguished from matching inputs and a modified or custom configuration. Browsing is read-only. A full equivalent learned and bundled recipe is identified using the complete device fingerprint (including known firmware), transport, endpoint, actions, gesture, observed input modes and timing. Keep the local recipe to dismiss that exact match persistently, or explicitly remove it in favor of the bundled counterpart. A stale match cannot delete a changed recipe, and neither decision changes linked lights. A converter action declaration by itself is not a full recipe. The private bundled reviewed-recipe catalog may be empty; converter capabilities are available separately.

When Home Assistant reports a known device with an untested firmware for a learned input, the overview and firmware retest review show the reminder even if a linked light would otherwise be unchanged. Select Retest for the appropriate physical button, using the reference recipe timing. Matching independently learned complete recipes show their verified firmware versions together, while the actual saved recipes remain exact-version entries. Differences remain separate. An unknown future patch version is not automatically considered verified; metadata must be refreshed by Home Assistant after the firmware update.

### Library recipe links (b28)

Applying a verified learned or bundled recipe records its identity and revision for that physical input group. Existing lights keep their working mappings until a recipe is explicitly linked or a reviewed change is applied. Ask before updating is the default; Custom keeps the adopted mapping independent of the library. Automatic checks run when the admin overview or library is opened and only adopt an exact device/firmware, unchanged, non-destructive mapping with no explicit rule conversion. A successful update reloads the controller. Missing library entries leave the current mapping intact and can be re-linked by applying another preset. Timing and existing rule actions remain local to each light. IKEA BILRESA E2489 and E2490 are also searchable in the Zigbee2MQTT capability tab; Matter controls require native event learning.

## Control one scene from Home Assistant

Choose a LightLayer scene entity as the target of **lightlayer.activate_scene**, **lightlayer.deactivate_scene** or **lightlayer.toggle_scene**. The entity identifies the controller and scene. For example, to end Cinema without stopping Reading, use the actual entity ID from Home Assistant.

```yaml
action: lightlayer.deactivate_scene
target:
  entity_id: scene.lightlayer_cinema
```

In **Scenes → Scene automation**, enable **Expose a scene switch in Home Assistant** for any duration except Apply once. The switch is on only while the scene controls at least one light. Check the **scene_status** attribute for **active**, **waiting** or **idle**. Turning off or toggling a waiting scene cancels its request. Repeated activation preserves the current timer. A higher-priority scene can block a new request. Ending a scene respects its finish setting and other active scenes. Native scene activation and the selector remain available.

During a full backup restore, map missing rooms listed with scene names, including favorite rooms. Keep mapped rooms distinct if a scene relies on them. If a replacement room is missing, create it in Home Assistant and reopen the preview.

## Scene recovery

Scene sources normally require a confirmed change into the selected state. An outage alone does not reset manual cancellation. A scene can also match when linked. Opt-in restoration resumes a previously active automatic **Keep active** scene after restart if its source still matches. It does not replay start automations. Timed scenes are not restored.

## Occupancy in 1.2.0 development builds

After a manual hold or timed pause, LightLayer checks for a confirmed vacant sensor and starts the usual OFF delay. Choose **Wait for the next sensor change** for the previous behavior, or turn off immediately if vacant. A manual hold can also last until the next manual action. Explicit pauses can last 1–1,440 minutes or until switch-on. **Resume** clears the hold and pause.

Unknown occupancy never means vacant. A recovered reading must remain stable for two seconds. Missing illuminance is ignored by default as in 1.1.0. Alternative policies block activation, use a recent measurement within a configured age limit, or allow only Evening and Night. An unavailable threshold entity blocks activation.
