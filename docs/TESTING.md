# Acceptance and compatibility

## LightLayer 1.1.0

| Check | Expected result |
| --- | --- |
| Skip setup on an empty controller. | Setup guide opens alongside the backup shortcut in Overview. |
| Drag a point past another, then edit its time across a page boundary. | The fields follow chronological order and the moved period keeps its values. |
| Move Night to 01:30 in a basic schedule. | Night appears first and keeps its category. |

## LightLayer 1.1.0 RC12

| Check on a test controller | Expected result |
| --- | --- |
| Add a fourth point at 21:15 with brightness 1%. Save and reopen. | All four periods remain. Brightness stays at 1%. |
| Drag a point sideways, then vertically. | Time moves on both graphs. Only the selected value changes vertically. |
| Adjust both fade handles and save. | Durations match the numeric settings after reopening. |

## LightLayer 1.1.0 RC11

The [RC11 build](https://github.com/raimoren/ha-lightlayer/actions/runs/52217952888) passed automated checks. The local suite covered 663 Python tests, 29 Node suites, 21 focused Chromium workflows and a broad browser regression with simulated Home Assistant data.

| Check on a test controller | Expected result |
| --- | --- |
| Choose Office, then Custom. Set named periods, go back and return. | Values survive navigation and appear in the first saved light. |
| Set a color bulb to 25% and 80%, then turn it off. | The fill follows reported brightness and hue. Off is grey. |
| Find a model in Device Library and connect a physical device in the editor. | The library shows mappings and the picker shows available HA devices. |
| Inspect an automation with a templated target. | Validation explains uncertainty without reporting a definite conflict. |

For a saved light, see [guided scenarios](CONTROLS.md#test-scenarios-for-110). Live checks can control real hardware. See [known issues](RELEASE_NOTES.md#known-issues) before testing presence or scenes. [RC1 acceptance](RC1_ACCEPTANCE.md) is a historical record.

## Run locally

Use Python 3.13 or 3.14 and Node.js. Install development dependencies in a virtual environment:

```sh
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
python -m unittest discover -s tests -p 'test_*.py'
node --check custom_components/lightlayer/frontend/panel.js
node --check custom_components/lightlayer/frontend/household-card.js
python tools/run_browser_tests.py
```

If using an installed Chromium binary, set `LIGHTLAYER_CHROMIUM_PATH` to its path. Browser tests write simulated screenshots to the repository root; these are ignored by Git. Each workflow runs in a separate process with a timeout. The retired external-scene browser test is removed because external scene management is no longer a product feature.

## LightLayer 1.0.1 RC1 on a test light

Use a non-critical light and check which HA automations listen to it first. Save a backup before editing rules.

- Save an enabled wake-up, record the next alarm and last outcome, and leave the dimmable bulb off with power connected. Confirm the on-screen preview sends nothing. Review the live plan and play the 10-second fade. Check that the bulb goes off and that the alarm and outcome are unchanged.
- Repeat and use **Stop test** halfway. Try a manual brightness command during a separate test. The test must yield and leave the manual setting alone. Confirm that an unavailable or already lit target blocks a new test.
- With the light on, run a local rule with a harmless automation followed by **Turn off after delay**. Try **In order** and **In parallel**. Repeat with **Gradual switch-off**. Check that cancellation and a newer command during the HA call prevent an old timer from taking over.
- With the optional effects entity enabled, verify that a successful finish reports `completed` with `effect` set to `delayed_off` or `slow_off`. Cancel a running timer and check that it does not report completion.

Record the HA version, bulb model and observed result on [#6](https://github.com/raimoren/ha-lightlayer/issues/6) or [#7](https://github.com/raimoren/ha-lightlayer/issues/7). Omit private logs and household identifiers.

## Manual smoke test on real HA (release gate)

- Fresh install: admin sidebar, add integration, empty controller, ordinary non-admin HA light control; non-admin LightLayer configuration access denied.
- Add direct smart bulb, verify generated light ON/OFF/brightness and temperature only if supported. Test the same controls directly in the LightLayer overview, while an output sequence is running, and after the output reports unavailable. Check that the generated entity ID (not the bulb or relay ID) is used. Check no physical output toggles merely on creation or reload.
- Toggle-only MQTT input: single press, double press (60 s fade), cancellation, single press after OFF.
- Momentary binary sensor: each complete pulse is one press; two pulses trigger double; hold/release and bounce; both edge modes.
- Smart relay + smart bulb: simulate power outage safely on a noncritical light, observe confirmation and readiness, cancel pending ON, ensure no unintended wake on restart; verify keep-powered OFF behavior.
- Relay-only conventional light: ON/OFF and delayed OFF; no unsupported dimming commands.
- Presence, wake-up, while behavior, shared scheme change, manual overrides, and overlapping controller detection.
- Use a dimmable test light and a time-based Wake up rule with a two-minute fade. Turn the light off manually, set the alarm four minutes ahead and verify the start is two minutes away in HA local time. Play and cancel the on-screen simulation before the start. Confirm the bulb stays off until the scheduled start, then interrupt the fade using the switch. Try again with the virtual light and check the recorded reason. Verify that a missed start is reported once and that motion still respects its configured hold.
- Enable verification on one noncritical bulb. Confirm bounded retries, a late acknowledgement, manual cancellation during retry, and no supply cutoff after unconfirmed OFF. Verify brightness and temperature tolerance on real device reports.
- Named periods at midnight, weekday/weekend, actual HA sunrise and sunset, DST transitions, and interpolation while ON. Verify no scheduled light commands to an OFF bulb. Test manual brightness and color independently, timed and explicit resume, external scenes and Adaptive Lighting coexistence.
- Replace a disposable physical output and verify the generated entity ID remains unchanged; test conflict and reload recovery. Confirm input timing against actual momentary/latching devices. Test adaptive vacancy cap, suspension and resume.
- Register the household card resource. Test permitted and restricted ordinary HA users for light ON/OFF, brightness, cancel timed OFF and resume scheme; verify admin panel remains inaccessible to them.
- Rename a generated entity. Check YAML line numbers and dashboard paths. Verify that rename and rollback leave YAML and existing dashboards unchanged.
- Visibility reapply, external entity rename, full backup and configuration import (test all selected sections, partial restore and rejected reload). Test the [one-time preview migration](UPGRADE.md), recording and remapping generated entity IDs and checking configuration settings, dashboard resources, home mode, visibility and rollback. For later same-domain updates, confirm unique IDs and configurations are preserved.
- Remove controller through HA; confirm original visibility restored; reinstall from clean state.
- Download standard HA diagnostics and inspect for identifiers. Keep detailed logs private.

## b12 configuration import acceptance

1. Export a backup; choose a v4 JSON with at least one existing light and one new light, including a nonexistent entity ID in a test light. Confirm merge/create labels, warning hover text, and that Cancel leaves configuration unchanged.
2. Select only the new light. Enable optional scheme/behavior restore if present; verify that only assignments targeting selected lights are included, and controller visibility is disabled for partial imports. Missing references are advisory; invalid or conflicting configurations remain rejected.
3. Import, verify the existing unselected light and settings are preserved, and remove the temporary test light afterward. Check the dialog at mobile width and in the active HA theme.

## b10/b11 switch-library acceptance on real Home Assistant

Begin with a full HA backup and a noncritical device/light. Pause conflicting automations as appropriate. For a same-domain update, retain the existing LightLayer config entry and replace only the component folder, then restart HA and refresh the browser. Confirm the version displayed by the installed private acceptance candidate before testing. Do not edit the live storage files.

| Step | Action | Expected result |
|---|---|---|
| 1 — Unknown device | Add a light, select a previously unlearned switch in Physical inputs. | No preset is silently applied. Guided learning is offered with clear instructions. |
| 2 — Single phase | Start guided learning. Press the same button exactly three times, at least two seconds apart. | Each physical press is counted once; release/bounce does not become an extra press. |
| 3 — Double phase | Continue. Double-press the same button twice, leaving at least two seconds between pairs; finish. | Native double or software double is confirmed only with adequate evidence, otherwise single-only or an explanatory fallback. No new output command is sent by learning. |
| 4 — Apply | Use the learned input. Save the light; test three distinct singles and two double taps. If testing an actual double action, configure and enable an appropriate When behavior on the noncritical light first. | Singles work normally, enabled double action runs once per pair, and an unconfigured/disabled double behavior does not execute. |
| 5 — Reuse | Open Switch library, restart HA, then select the same switch or a second unit with the same reported fingerprint and operating mode. | Learned reusable recipe persists and resolves to the selected device/channel; another unit does not inherit the original device ID or MQTT topic. |
| 6 — Integration isolation | Select a comparable switch with a different integration, firmware, or reported mode, if available. | A learned recipe for MQTT/Zigbee2MQTT is not blindly applied to Matter/ZHA (or vice versa); guided or basic learning remains available for supported input sources. |
| 7 — Failure | Repeat on a device with no double action, or stop after insufficient double evidence. | No double gesture is falsely declared verified; a reliable single-only result can be used. Retry without modifying unrelated light sources. |
| 8 — Library | Learn independently from the light editor; add a manual entry, browse and remove a test entry. | Learned vs manual/untested labels are clear, manual application is explicit, deleting a recipe does not unlink already saved lights. |
| 9 — Reports | Download model observations and learned recipes; separately inspect the private detailed debug export. | Model/integration evidence is present. Portable exports omit concrete device IDs/topics; manual recipes are excluded from learned export. Review all exports before sharing. |
| 10 — Test isolation (b11) | Start guided or double-tap testing with an already linked switch; keep a second switch available. Finish, cancel and repeat, including letting a test expire. | Presses are captured without linked LightLayer actions, pending matching clicks are discarded, other inputs and manual controls still work, and normal switch control resumes without replaying test clicks. Direct hardware/other HA automations are outside LightLayer control. |
| 11 — Existing lights | Verify previously configured input, generated light entity ID, brightness and existing automations on a noncritical light. | No unintended configuration change due to update or learning. |

For a multi-channel switch test each physical channel independently. Record the reported model and integration for each result; if the transport exposes only unsupported bus events, report that rather than marking it supported. Community entries should be added only after real testing and review.

## Compatibility report

Record HA version, LightLayer version, device manufacturer/model and firmware, integration (e.g. Zigbee2MQTT/MQTT), wiring type, press events, output capabilities, scenarios tested and pass/fail. Never list untested models as supported simply because they are present in a test fixture. Avoid personal entity names, device IDs, locations and raw MQTT topics.

Independent test targets: Tasmota state inputs, Sonoff Zigbee relay, Aqara multi-channel relay, IKEA event devices, Shelly power relay, Hue and other dimmable bulbs. These are test targets, not certification claims.

### b15 Lights acceptance

- Review the restored light-card Overview, fixed navigation, area grouping, search/state filters and the separate Lights list/card switch. With no selection the bulk toolbar is absent; select one, multiple, an area or matching results, then clear. Verify scrolling and mobile fit.
- On a noncritical dimmable light, check live power feedback, vertical brightness and a physical switch update. A conventional relay-only light must have no brightness slider.
- Pause one light with a pending double tap or timed effect. Verify no queued or new LightLayer automatic operation; manual HA ON/OFF remains available and another light continues normally. Enable again and verify normal input control. Note that hardware-native fades already sent and external HA automations are outside pause control.
- Select disposable test lights only and confirm/cancel bulk removal; ensure other configurations survive and no physical power command is issued by removal. Export a backup before testing removal.

### b16 native Matter remote acceptance

1. Back up HA and LightLayer. Install the private b16 archive and use a noncritical
   dimmable light. Confirm both remote models are paired to HA's native Matter integration.
2. Learn each dual-button role using two separate single presses. During learning,
   already-linked LightLayer lights must not react; unrelated inputs must still work.
   Cancel a session and check normal operation resumes. Test a single, double,
   triple, long and release rule independently if HA exposes the corresponding events.
3. On the wheel remote, select channel 1, learn press, clockwise and counterclockwise.
   Repeat for channels 2 and 3, using different lights where practical. Check that the
   channel and direction never affect the wrong light. Verify that a multi-notch
   rotation adjusts the corresponding number of reported steps rather than toggling.
4. Test slow turns, rapid turns, brightness limit, color temperature bounds, wheel
   movement while the light is off, and disabled management. Note the actual
   HA event types/counts and any missed events. The normal native HA path may batch
   or drop fast turns; report this rather than assuming a hardware fault.
5. Check reuse of a saved role on a second light, backup/export/import, and existing
   Zigbee toggle/double-tap rules after restart. Never treat mocked results as hardware acceptance.

### b17 switch capabilities, hold dimming and Area synchronization

- The Overview/dashboard is unchanged. Open an individual light and check the
  editor order: Entity, Switch, Light, Scheme, Behaviors, Advanced. Test a new
  light and an existing light.
- Under a linked input's Switch capabilities, use Test capabilities and follow
  the single/double/triple/hold steps (one wheel direction uses rotation only).
  Test one physical control at a time; already-linked LightLayer inputs for the
  selected device are isolated. Confirm that not-tested and not-detected are
  distinct from known unavailable functions. Unavailable gesture choices remain
  visible but cannot be selected. Save results in the private Switch Library.
- Add smart hold dimming only where hold and release were observed in order on
  the same control and where the light is dimmable. Verify OFF → minimum then
  brighten, ON → dim, and configurable OFF at minimum. Release, pause, test mode,
  unload, or another command must stop further dim steps. Repeated hold signals
  cannot extend the 20-second timeout without a release/new press. The interval
  waits for in-flight output sequences, so actual speed depends on HA/device
  responsiveness. State-only inputs without verified native hold/release cannot
  use this feature yet.
- Change a virtual light's HA Area in HA and check the Lights list/editor
  (refresh interval up to about five seconds while open). Change it in
  LightLayer, save, and verify in HA. Move the light in HA during an unrelated
  draft edit; saving must retain the actual Area. For a conflicting explicit
  edit, reload before reselecting. Export a backup and preview it unchanged;
  imported explicit Area changes target only selected virtual lights.

### b19/b20 communication feedback acceptance

- Test dashboard cards and the separate Lights list in light/dark themes and at desktop/mobile widths. A grey dot must remain visible while idle; compare the power and brightness control positions during a slow command, verification, successful completion and service error. The controls must not jump due to transient communication feedback.
- Hover with a pointer, or tap/click the dot. Current communication status and up to five timestamped, relevant events should be displayed in an anchored popover, newest first. Move the pointer away or dismiss the pinned disclosure with a second click or Escape. Inspect keyboard access and OS reduced-motion mode. Keep reported ON/OFF state distinct from service acknowledgement.
- Verify that a different light's events never appear, that missing activity has an explanatory empty state, and that raw payloads/private error reasons are absent from recent history. Full technical history remains available in the admin activity view.

### b21 switch discovery and linked control presentation

- Open an existing light with linked controls; discovery/library is collapsed by default. Expand it, inspect a device, and apply a matching recipe. Cancel the confirmation once (discovery must remain open and the draft unchanged), then accept. Verify the discovery area collapses and the linked controls use the available width. Reopen it to add another device.
- A single-channel MQTT switch with toggle and double_click must appear as one control with two distinct linked actions. Different channels, transports, and ambiguous actions must remain separate. Verify individual unlink actions preserve original action IDs, and a pre-existing double-click rule is not changed or duplicated by applying a preset. Save and test normal and double presses.
- During an active test, a visible status explains why presets cannot be applied, with an explicit Cancel test action. Verify cancel restores normal controls and does not apply the recipe. Check in both desktop and mobile layouts.

### b22 compatible relay recipe updates

- Learn a double-click-capable relay with another same-model, same firmware, same integration and mode linked to a different managed light. Use a disposable light/backup. After guided learning, review matching linked lights, including added action(s), detection-mode changes and unchanged lights. In a light editor, the current draft is excluded from bulk updates: apply the recipe and save that light separately.
- Verify a different firmware, different mode, different channel and transport are not offered as updates. An otherwise compatible MQTT device without advertised double_click must be flagged as needing the input event; press it, then Review again. Entries with unknown firmware are not auto-matched.
- Cancel review; no saved light changes. Select one update, confirm, and verify another remains unchanged. Existing actions, conditions, IDs, rule enabled flags, outputs and timing must remain identical. Check Native double vs Software detection as appropriate. Confirm no native HA automations are edited.
- The operation reloads the active LightLayer controller, which may interrupt ongoing automatic timers or sequences. Test stale preview after unrelated changes, device mode change, reload failure/rollback, and preserved unsaved current-light draft. No control/learning operation should issue an unsolicited output command.


## b28 release acceptance (real hardware; record results before publication)

- [ ] Upgrade from an earlier private candidate without losing existing lights, generated entity IDs, rules, areas, local recipes or dashboard references. Verify a fresh installation and restart.
- [ ] Verify previously working and learned Sonoff ZBMINIR2 and other relay input mappings; guide/test isolation, single/double detection and hold/release where observed.
- [ ] Learn both IKEA BILRESA Matter variants on the native HA integration: independently test each physical button, wheel group and direction. Do not treat Zigbee2MQTT converter declarations as Matter verification.
- [ ] Apply a verified recipe, save and reopen the same light; confirm linked revision and default review policy. Retest a newer recipe with the same fingerprint. Review must show the exact changes; auto may update only an opted-in, unchanged compatible mapping, without changing user timing/rules/outputs. Locally modified, firmware mismatch, mixed transport and active test cases must not silently apply. Remove a recipe and verify existing inputs work; re-link explicitly.
- [ ] Verify configuration import new/update/no-change, backups and restoration, restricted HA account behavior, native entity controls, and both desktop/mobile themes.
- [ ] After visibility approval: add as HACS custom repository, install the approved version, restart, and test HACS update/rollback. Do not claim default HACS inclusion until accepted.

### Release test plan

Update RELEASE_CHANGES in const.py with the candidate version, baseline and changed issues. TestLayer displays unmapped issues separately. A manual verdict never replaces the isolated checks. Pushes to develop and master trigger an isolated run on both supported Core targets. The publication workflow repeats the check for its exact commit and still requires explicit approval. Renew TESTLAYER_ACTIONS before expiry with access to Actions on the test repository only. Missing credentials or incomplete results block publication.
