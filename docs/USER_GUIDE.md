# User guide

[Previous guide for 1.0.1](https://github.com/raimoren/ha-lightlayer/blob/v1.0.1/docs/USER_GUIDE.md) · [Česky](README.cs.md)

## First run in 1.1.0

Choose **Setup guide** beside **Configuration backups** on an empty Overview or open **Settings → Setup guide**. You can import a JSON backup on the welcome page or start a fresh setup. Choose whether original device entities should remain visible in HA and how to handle switch recipe updates. Keep the originals visible while checking your wiring.

![Welcome page with backup import and setup choices](screenshots/first-run.webp)

On **Your first lighting scheme**, select a saved scheme if available, or choose a room preset. For example, Office starts at 100% in the day, 65% in the evening and 15% at night. Select **Custom** to edit those values. Switching back to a preset replaces custom edits after confirmation.

![Office preset in the scheme step](screenshots/setup-scheme.webp)

| Choose a time basis | How the light picks a profile |
| --- | --- |
| Fixed clock times | Day, Evening and Night start at your chosen times. The last period continues through midnight until the next start. |
| Sunrise / sunset + evening | Use the sun state for daytime and the configured evening and night boundaries after sunset. |
| Sun above horizon | Use Day above the horizon and Night below it. |
| Illuminance sensor | Use a lux sensor, two thresholds and a margin to avoid rapid changes. [Threshold examples](CONTROLS.md#illuminance-schedules) |

Solar and sensor schedules use clock times if the source is missing. For more than three periods choose **Customize periods**. Set a name, weekdays, clock or solar anchor and values for each period. Cover all seven days. Pick **Smooth interpolation** for gradual changes and **Update while ON** to follow them while the light is on.

The transition preview sends no commands. Set the fade duration to zero for an instant change. Give a new shared scheme a name to reuse it, or leave the name blank for a local setup. **Save and resume later** keeps the scheme and switch recipe preference on this controller. Reopen **Setup guide** to continue. Both ways of adding a light also save this checkpoint, so you can retry after cancelling or a failed save. A full backup includes the checkpoint. Device selections in the unsaved light editor are temporary. Saving your first light completes setup. **Finish and configure later** discards the draft.

## Find a device

**Settings → Device Library** shows models with mappings. Filter by **My mappings** for local observations. To connect an actual bulb, switch or relay, use **Choose from Home Assistant** in the light editor. Check the physical supply before accepting a suggested relay.

![Device Library showing an IKEA model and its mappings](screenshots/device-library.webp)


### Renaming an existing managed light

In the light editor's **Entity** section, the saved light name is read-only. Select
**Rename HA entity** to open the same dialog available under **Settings → LightLayer entities → Smart rename**. Save or discard pending configuration edits and finish
active input testing first. Enter the new name, optionally retain the current entity ID
or specify a new one, preview dependencies, and review the exact changes before applying.
The dialog closes on success and the original view remains open. Initial names are still
editable when creating a light.

## Control your lights from the overview

Open LightLayer → Overview (Přehled). Each managed light has ON/OFF controls, a brightness slider when dimming is reported, and a ⋯ button opening the generated light in the normal HA more-info dialog. Use the slider while the light is ON; it commits a command when released or changed with the keyboard. Use the ordinary HA light entity controls for supported color-temperature changes. Commands use the same manual-override and behavior rules as any other HA light command. An accepted service call is not a physical confirmation; the state and diagnostics follow HA reports. Unavailable or stale generated entities cannot be commanded by the overview; reload the panel after external registry changes. The household Lovelace card remains separate and follows ordinary HA entity permissions.

## Pick the wiring type

| Type | Outputs | Important behavior |
|---|---|---|
| Smart relay + conventional light | Switch/relay only | ON/OFF; no bulb brightness, color or gradual dimming |
| Smart relay + smart light | Smart bulb and actual supply relay | Restore relay and wait for HA to report power and bulb readiness on turn-on |
| Directly connected smart light | Smart bulb(s) | Optional physical input; no supply relay |
| Smart light with normal switch | Smart bulb(s), optional independent state input | Cannot software-restore power cut by a conventional switch |

Use the explicit wiring type when you know the wiring. Automatic infers from configured outputs, not electrical topology or the identity of the physical control switch. If a smart bulb has an independent supply relay, link it only when its operation is safe. Keep bulbs powered when OFF is optional and disabled by default; enabling it does not change firmware or force power on at restart.

In automatic mode both output types are offered and LightLayer displays the inferred wiring. With a specific wiring type, only compatible output pickers and applicable settings are shown. Existing selections that do not match a newly selected type are listed for review and explicit removal; switching types never automatically discards them.

For a smart bulb powered by relay B and controlled by switch A, choose the bulbs under **Light outputs** in the new-light wizard (or **Light** in the full editor), choose **Smart bulbs powered through a smart relay**, or use **Use a separate power supply relay**, then add B under **Power supply relay (required)**, and link A under **Physical switch** (or **Switch** in the full editor). Only select relays that actually supply the bulbs. Enable **Keep bulbs powered when switching lights OFF** if you want to keep them reachable while off. Adding a power relay does not add its physical switch as an input or change relay firmware. Save and test normal ON/OFF, including recovery when the supply has been switched off. The switch library treats a separately controlled output as power-only rather than suggesting a competing input binding.

## Bulb capabilities and guided profile check

In the full editor, expand **Light capabilities** under a smart bulb. Automatic follows Home Assistant's current information. You can override dimming, white temperature and native transitions independently. Only enable features the device supports. **Reset capabilities to automatic** preserves brightness scaling, temperature offsets and fade settings. Save the light to apply changes.

For an enabled, saved light, administrators can open **Smart bulbs → Diagnostics → Guided profile check**. Review the planned commands for day, evening, night and switch-off, then copy the result before closing. The check uses a snapshot of the outputs and the first named period in each category, falling back to the category defaults. It does not change the clock, trigger automations, send device commands or verify actual device response. Results are local to the dialog.

## Lighting schemes

Open Lighting schemes and create a shared scheme. Day, Evening and Night values are editable. A simple example is 07:00–18:00 at 85%/4000 K, 18:00–22:00 at 45%/3000 K, and 22:00–07:00 at 15%/2200 K. Choose whether settings apply on turn-on or continuously. LightLayer supports per-attribute manual overrides and explicit resume. Choose the policy in Advanced. See [advanced lighting configuration](FEATURES.md) for named periods, output verification, physical replacement, calibration and the household dashboard card. Only supported attributes are sent. Individual corrections can be configured separately. On each managed light choose the scheme or Custom. Switching back to Custom restores the saved custom values.

## Additional IF conditions in When and shared behaviors

Open a behavior and go to **IF · Optional conditions** (local When behaviors
use the Optional conditions section). Existing lighting period, home mode,
target light state and cooldown are evaluated for each target separately.
Choose **+ Add condition** to also check up to 12 additional conditions:

- **LightLayer light state**: choose a generated managed light from the
  dedicated searchable light picker, then select Is or Is not and the expected
  state.
- **Home Assistant entity state**: choose any other HA entity, including physical
  lights, switches and sensors, from its own searchable picker. Select Is or
  Is not and a known state or enter the expected value.
  Both state conditions fail when the selected entity is unavailable, unknown
  or missing. Existing state conditions automatically use the corresponding
  picker without changing their saved reference.
- **Numeric value**: compare a numeric entity's state with Above, Below,
  At least or At most.
- **Time range**: choose a local-time interval; start is inclusive and end is
  exclusive. An end earlier than the start wraps past midnight.

When there is more than one additional condition, choose **All additional
conditions (AND)** or **Any additional condition (OR)**. Existing per-target
filters must pass either way.

Example: edit the shared **Turn off all** behavior, add LightLayer light state,
choose the generated hallway light (not its relay), select Is and on, then
save the rule with Turn off and the desired targets. Set Target light is
currently to Any state if all chosen targets should be considered. LightLayer
captures the referenced states before fanning out each actual trigger; the
hallway itself may be among the targets without making the remaining targets
fail the hallway check. Run the rule simulation and then verify the physical
switch with the hallway on and off. Simulation reads the current HA entity
states for the additional conditions and does not send commands. Older
LightLayer versions do not enforce these added guards: do not downgrade with
enabled rules that depend on them.

## Example: one-minute bedroom fade

- Link the physical input in Behaviors → Physical inputs. If a button reports ON on press and OFF on release, select Momentary ON press. Use a latching mode only when both transitions represent separate operations.
- Link each physical switch button or relay channel once. Known compatible single, double, triple, hold and release events are included when advertised or detected; choose the event separately when creating a local When or shared behavior. Ordinary presses use the default switch behavior unless assigned elsewhere. For an existing link, use **Refresh available events** once and save; newly detected capabilities are included automatically after a test. Different channels and input transports are never merged.
- Use **Unlink** on the control to remove its linked events from the draft. All local and shared behaviors, including disabled ones, are retained. Link a replacement switch or relink the original control, then click **Save**. If any behavior has a missing input, incompatible gesture or missing hold/release binding, the review dialog names the behavior and offers compatible replacements. A unique compatible replacement with the same gesture may be preselected, but changes are applied only after you confirm. If no compatible option exists, return to configuration and link a suitable switch or explicitly edit the behavior; the save is blocked until the binding is valid. Shared input replacements and the light configuration are saved together. Existing timing settings are preserved when replacing the switch. Validation checks configured mappings, not physical hardware operation; test the switch after saving. For replacing a mapping on the same device, **Switch mapping** also remains available.
- Keep Default switch behavior enabled, with normal Toggle behavior.
- Add When → Physical input → select the same linked input → Double tap (automatic).
- Choose Gradual switch-off; duration 60 seconds; Light state ON; other conditions Any; cooldown 0.
- A single press waits for the detection window (650 ms by default) if software double-tap detection is required. Two recognized presses within the window execute the double behavior. The regular timed OFF action is distinct: Delayed OFF holds brightness until the delay ends. A conventional relay cannot physically dim.
- Test from ON, OFF, and during a fade. Use the live countdown's cancellation control or normal switching when appropriate. External state changes cannot always be attributed to their origin.

### Choose and test the double-tap mode

- **Native / device event:** use when the device reliably emits a double-click action; no software wait is added to single presses.
- **Software:** use when two ordinary press events arrive but there is no usable native double event. The window defaults to 650 ms; the minimum gap defaults to 50 ms.
- **Automatic:** accept either type of event. Software recognition can delay single presses, and native events that follow a recognized software pair are suppressed to avoid duplicate actions.

Select the device in Physical inputs, choose **Test double tap**, and try three isolated presses (pause longer than the window) followed by two or three pairs. Check the live native-event count and software-pair intervals separately. For a momentary button, verify that one press and release do not count as a pair when the correct ON- or OFF-only edge is used. **Finish double-tap test** keeps the report without learning a source or changing settings. Use **Start test → Use detected input** to link an input, separately from this diagnostic. The timing preview temporarily isolates this device’s LightLayer input actions, so learning will not toggle mapped lights. Finish or cancel to restore control (there is also a 90-second timeout); other HA automations or hard-wired relays may still respond independently.

### Reuse a switch recipe

Select the physical device. LightLayer automatically inspects it, looking for a recipe that matches the reported product, firmware, hardware, integration and observed device operating mode. The **Control and mapping** selector combines reusable recipes and converter-advertised inputs. A unique locally verified mapping for one physical control is recommended automatically. If there are multiple channels or equally trusted options, select the correct one yourself. The selected mapping explains its origin and input events; converter mappings and manual profiles are not physically verified. Click **Link control** once to add that control and its supported events to the unsaved draft. Save the light to activate it. Open Discover a switch or button again to add another control. Already linked controls are managed in Linked controls; previously linked inputs and their timing settings are not silently overwritten. Hardware-specific Tasmota, Aqara T2 and Matter setup retains its dedicated controls. Device information and diagnostics are collapsed by default.

If no recipe matches, or the mapping is not working, choose **Learn switch…**. In the popup, click **Start test** and follow the two steps: exactly three isolated presses (at least two seconds apart), followed by two double taps with at least two seconds between pairs. Follow the physical-press and double-tap counter rather than the raw event count; one momentary button press can produce two state changes. Finish the guided test, review the detected mapping, then choose **Link and return**. The popup closes and the current light draft contains the learned control; Save is still required. A verified reusable recipe may be stored locally even before the light is saved. If the mapping is not portable, the input can still be learned for the selected device. A failed double-click test can yield a single-press-only recipe. Basic event capture and the double-tap diagnostic are under Other test methods. Cancel stops the active test without linking a control; no light settings are saved during learning.

Open **Settings → Device Library → Switches → Manage switch recipes** to browse learned, manual and community recipes, learn devices without adding lights, create manual entries, remove saved recipes, or export learned recipes for review. Removing a recipe does not unlink an input. Manual entries are not included in the learned recipe export.

### Reuse previous device observations

The Physical inputs picker labels tested models. Select a device to see the local Switch library summary, matched by its reported product identity, firmware/hardware revision and integration. Normal learning and double-tap tests update the library when finished, without applying previous settings automatically. Use the same physical button and test again if wiring or device mode is different. In Activity history, download the switch library JSON to share model observations without the full household debug report. The exported product metadata should still be reviewed before sharing. Devices matching the bundled community catalog also display Community match and reviewed report counts, independently of local tests. Candidate timing and possible press-edge observations are informational; verify with your own switch before applying settings.

## Presence and wake-up

Use Motion & Presence with an exposed HA binary sensor. Configure optional lux threshold, vacancy delay and manual hold. Use profile brightness rather than an explicit override when you want the central scheme to apply. Wake up accepts a supported timestamp/time, sun, state or event trigger. While applies an effect subject to configured conditions; some effects cannot run on relay-only lights. Avoid multiple behaviors that fight over the same output.

### Check a wake-up

For an alarm, sunrise or sunset, the target time is the end of the fade. A 07:00 alarm with a 30-minute fade starts at 06:30. Save before 06:30. If the planned start has passed, LightLayer records the missed start and leaves the light alone. This also applies after a restart.

Turning a light off shortly before the start no longer blocks a scheduled wake-up. The manual hold still applies to motion, presence and immediate state or event triggers. Manual control during a fade stops it. The option to start only when lights are off still applies.

Check the light card or open its saved Wake up behavior for the source, start, target and latest result. The panel uses Home Assistant's time zone. The last result stays visible when the next alarm is scheduled and resets when the behavior engine reloads. See Activity history for earlier events.

Use **Test behavior** in the editor to play a 10-second simulation of the current draft. Pause, scrub or close it at any time. It previews the brightness and optional color temperature before individual bulb adjustments. It does not send commands, check physical availability or change the scheduled alarm.

### Test a saved wake-up on real lights

Available from **1.0.1**. Start with one non-critical light. Home Assistant automations that react to the bulb changing state may run during a live test.

1. As an administrator, save an enabled **Wake up** behavior. Switch off the bulbs and leave their supply on. Every target must be available and dimmable. Wait for any other effect to finish.
2. Select **Test on real lights…**. Check each output, its brightness range and the color temperature, where supported. Opening this dialog sends no light commands.
3. Choose **Start live test** to run a five-step fade over 10 seconds. Choose **Stop test** to end it early. Closing the dialog requests a stop. The server limits the test even if the browser disconnects.

The test leaves the scheduled alarm and its last result intact. It does not simulate a button press or switch the supply relay. A manual command or a real effect takes priority. LightLayer only switches a bulb off again if it can still attribute the reported state to the test. If the panel cannot confirm the result, check the lights yourself.

## Import a configuration backup

**Full restore** in 1.1.0 requires a complete controller backup and can remove lights missing from the file. Check the preview and reassign missing devices and rooms first. It restores setup progress, Home mode, scenes and visibility. [See what stays local](CONTROLS.md#full-restore-or-selective-import).

### Import selected lights

Use this option for older schema-v4 exports or to keep unrelated lights.

Open **Settings → Configuration backups → Choose JSON file** for the target controller. A review dialog lists each backed-up light by name and labels it **New**, **Update** (matching stable ID with different saved settings), or **No change** (matching normalized saved light configuration). Formatting and omitted defaults do not count as changes. Identical lights are kept intact; they may still be selected for separately opted-in shared sections. Uncheck any lights you want to leave untouched. Use the small warning icon to read which Home Assistant entities are missing or unavailable, or which MQTT devices are missing. These reference warnings do not prevent import. Ordinary configuration validation still rejects malformed backups, overlapping outputs, invalid area assignments, and concurrent edits.

Lighting schemes and shared behaviors are separate opt-in restores, scoped to the selected lights. They may replace existing assignments for those lights; definitions shared with unselected lights are protected by the merge validator. Controller-wide visibility is available only for a complete restore. Cancel closes the review without changing anything, and **Import selected** applies the reviewed selection. Export the current settings first; an import that changes settings or restores optional sections reloads the integration without intentionally switching devices. Importing only unchanged light settings does not require a reload.

## Troubleshooting

| Symptom | First check |
|---|---|
| Neither gesture works | Verify both press and release normalization, then inspect Activity history. Do not treat release as a second press. |
| Double tap not detected | Confirm two input events arrive within the window or that a native double action is linked. |
| Light does not respond after relay outage | Confirm correct supply relay mapping; inspect its state and readiness timeout. |
| Virtual state differs from bulb | Check actual HA device state, external policy and unavailable outputs. State reports can lag. |
| Physical output still visible | Use Device visibility and Reapply visibility; hidden entities remain in the registry. |
| Missing sidebar | Check controller exists, admin access, browser sidebar preferences; restart and hard refresh. |

For debugging first use HA's integration diagnostics (summary). For more detail, open Activity history and download debug logs after reproducing the issue. The last 500 journal events are retained; the detailed report is private by default in the sense that it stays local until you share it, not anonymized. Do not publish personal device IDs, timestamps, configuration files or rename backups.

## Removal

Export configuration and make a full HA backup. Reassign automations/dashboard cards referencing generated lights to suitable physical or replacement entities. Set Device visibility to Visible and reapply; verify original entities are accessible. Remove the controller using HA Devices & services before deleting its custom-component directory. Restart. Removal attempts to restore integration-managed visibility; deleting files first bypasses cleanup. Physical outputs are not intentionally switched as part of removal. If any configuration references or states remain incorrect, restore the backup or repair them manually.

## Interface screenshots

The following screenshots use simulated Home Assistant data, not a real household.

- [Configuration backups](screenshots/configuration-backups.webp)
- [Generated entity manager](screenshots/generated-entities.webp)
- [Named-period schedule](screenshots/named-periods.webp)
- [Timed behavior editor](screenshots/timed-behavior.webp)
- [Household card](screenshots/household-card.webp)


### Update other compatible linked switches

After guided learning or applying a learned recipe, LightLayer reviews other saved lights in the active controller. It only matches the exact reported model, firmware, hardware, integration, input mode and physical channel. Review the proposed missing action links and changes to existing double-click detection mode. Select the lights to update (no-change or unadvertised events are not selectable), and confirm the controller reload. Existing behavior actions, conditions, timing and enabled flags are preserved. Other native Home Assistant automations are not modified. The current light draft must be applied and saved separately. For a compatible MQTT relay missing an advertised event, perform the gesture on that relay and review again. Review linked lights is also available on learned recipes in Switch library.
