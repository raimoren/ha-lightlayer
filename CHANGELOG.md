# Changelog

## LightLayer 1.1.4rc8

- LightLayer now flags switches that look like device settings when used as relay outputs. Warnings appear in configuration validation, the wiring editor, suggested branches for older lights and backup previews.
- A room hint appears when a relay and its light are assigned to different rooms. You can keep intentional cross-room wiring.
- When changing a relay, you can copy its name to the branch or keep your custom name.
- Full restore now updates both the branch and its output list when you replace a missing relay. The preview checks the replacement before import.

## LightLayer 1.1.4rc7

- **Input source** lets you choose Automatic, Zigbee2MQTT Action or Home Assistant MQTT Device when editing a linked MQTT switch. Existing switches keep their saved source until you change it.
- Automatic prefers direct Zigbee2MQTT actions when they cover all linked gestures. The editor shows the selected route and disables alternatives that would drop gestures or duplicate a mapping.
- Switching sources keeps local gesture actions, hold and release bindings, and linked recipe settings together.

## LightLayer 1.1.4rc6

- **Lighting branches** let one switch control lights with different wiring. In a bathroom, one branch can switch a conventional ceiling light through a relay. Another can power a smart mirror bulb through a different relay. Both respond to the same Bathroom light in Home Assistant.
- Each branch can also have its own HA light entity. You can set the order, delay between branches and what a toggle does when only some lights are on.
- Existing lights open with suggested branches. If several relays could power a bulb, you can choose its supply before saving. Linking a wall switch alone does not assign its relay.
- Relay pickers hide common configuration switches by default. You can show all switches when needed.
- A relay that comes back online already switched on no longer adds a power-up delay.
- Fixed the communication indicator getting stuck on “Verifying output…” after a relay cuts power to a bulb.

## LightLayer 1.1.4rc5

- Free testing captures all gestures from one switch in a single listening session. The timeline and summary distinguish device events from timing estimates.
- Guided testing compares each requested gesture with the signals received. You can retry a gesture or skip it.
- Both modes now share one downloadable report per switch, including attempts with no signal.
- Stopping a test checks for late signals. Idle time between press and release cycles no longer counts as a hold.

## LightLayer 1.1.4rc4

- The new **Switch input tester** in Settings lets you check a switch without linking it to a light. It shows the signals Home Assistant receives, their timing and how LightLayer interprets them.
- Compare native double presses with software detection and adjust the hold threshold for state inputs. These test settings leave your switch configuration unchanged.
- Preview and download a JSON report for a switch support request. Device and entity IDs are excluded. You can choose whether to include the manufacturer, model and firmware.

## LightLayer 1.1.4rc3

- LightLayer now recognizes Hue groups when Home Assistant reports their members as a set. Group commands still require an exact match with the selected lights.
- Updated the security documentation to clarify that Smart Rename and rollback leave YAML and dashboards unchanged. Users update external references manually.

## LightLayer 1.1.4rc2

- Configuration validation detects direct and nested script calls from saved automations on Home Assistant 2026.12.

## LightLayer 1.1.4rc1

- Smart Rename now finds dashboard templates that use dotted state and attribute access, including `states.light.desk.state`.
- Configuration validation follows direct calls to scripts in Home Assistant editor configurations, including scripts with renamed entity IDs. It reports partial coverage when configuration is unavailable or the scan reaches its time limit.
- Dashboard Builder can undo a generated view after Home Assistant reorders object keys. Changes to values or card order still prevent removal.

## LightLayer 1.1.3

- Saving a light or importing a backup now preserves its existing Home Assistant entity ID when its display name changes. You can still change the ID explicitly in the rename dialog.
- Configuration validation uses Home Assistant’s public automation and script references. It identifies potential conflicts without treating a reference as proof that an action ran.
- The panel uses Home Assistant’s dashboard API to locate external references, add a Household view and undo an unchanged view. It checks for intervening edits before saving.
- Updated the English and Czech guides to explain entity IDs and manual reference updates.

## LightLayer 1.1.2

- **Entity renaming** now lists YAML line numbers and dashboard locations for manual updates. LightLayer only renames its own entities and updates its own settings. Previous operations that edited YAML or dashboards can no longer be rolled back from LightLayer.
- **Philips Hue** group commands now use the membership reported by Home Assistant. If the members do not exactly match the requested lights, LightLayer sends individual commands.
- **Wake-up schedules** now use Home Assistant’s loaded time zone to avoid disk access on the event loop.

## 1.1.1rc2

- Choose the days to edit above the schedule chart. Change one day without rewriting the rest of the week or copy a day to selected destinations.

## 1.1.1rc1

- Regulate brightness toward a lux target while lights are on, with configurable limits and sensor freshness checks.
- Start from twelve editable scene presets. Capture a single light, favorite and activate HA scenes or copy readable managed outputs into an independent scene.
- Place points by daylight percentage and preview overlaps on a chosen date. Blend optional winter and summer brightness and white temperature by day length.
- Show the same light fill under fade-in and fade-out curves as under the brightness curve.
- Activate, stop or toggle individual LightLayer scenes in Home Assistant. Persistent scenes can expose a switch with active, waiting and idle status.
- Map missing rooms referenced only by scene scopes or favorites during a full restore. Conflicting scene room mappings are rejected.
- Preview brightness and approximate white tones under the schedule curves. Enable color control to set RGB colors at individual points.
- Edit individual sunrise and sunset offsets on the schedule chart and change the time basis of an existing scheme. Solar previews use the Home Assistant location and time zone.
- Preserve manual scene cancellation across outages. Allow optional restoration of active automatic held scenes without replaying start actions.

## 1.1.0

- Edit brightness and white temperature on a shared timeline. Add points to the minute, drag them to new times and adjust fade durations directly on the charts. The fields below follow each point in time order, including across pages.
- Use up to 1,440 named periods per scheme with weekdays, clock times or solar offsets. Choose fixed values or smooth transitions. Simple schedules can also follow an illuminance sensor.
- Open the setup guide from an empty Overview next to configuration backups. Start with a preset, import settings or build a custom scheme. Copy an existing light or link several lights to one preset.
- Group, collapse and reorder rooms and lights in Overview. The bulb icon shows the reported color and brightness and supports drag-to-dim.
- Create scenes for lights, rooms or the whole home. Drag scenes into priority order, trigger them from Home Assistant and see which scene controls each light.
- Browse built-in and learned device mappings in Device Library. Review bulb capabilities, wiring diagrams and suggested relay matches before saving.
- Set a long-press threshold for inputs that report press and release. A recognized double or long press runs the single action once when it is the only assignment.
- Trace a press from input to Home Assistant feedback. Guided diagnostics can temporarily exercise a light and restore its settings.
- Full controller backups include setup progress, scenes and priorities, presets and visibility settings. Selective import remains available for older exports.

## 1.1.0rc12

- Edit brightness and white temperature on two charts with a shared timeline in the setup guide, shared schemes and individual lights. Drag a point sideways to change its time or vertically to change one value.
- Add a point at an exact minute or select an existing point to edit its values. Schemes now support up to 1,440 named periods. Brightness ranges from 1% to 100%.
- Adjust fade-in and fade-out durations by dragging the chart handles or entering seconds.
- Updated the English and Czech guides and screenshots.

## 1.1.0rc11

- Choose a room preset on the lighting scheme page of the setup wizard. Use it as shown, reuse an existing scheme or customize clock times, solar schedules, illuminance thresholds and named periods by weekday.
- The first light now keeps custom periods, interpolation and transition settings from the wizard.
- In the lights list, a bulb fills from the bottom to show brightness. It turns grey when off and shows the reported hue for colored lights. Drag the bulb to adjust brightness on dimmable lights.
- Settings now labels generated entities **LightLayer entities** and gives **Device Library** its own icon. Configuration validation explains when an action or target cannot be determined and why that alone does not confirm a conflict.

## 1.1.0rc10

- Device Library now lists mapped light, switch and relay models. Each model appears once, even when it has both built-in and local mappings.
- Filter by **Built-in mappings** or **My mappings** to find supported models, saved switch recipes and local bulb observations for matching hardware and firmware.
- Use **Choose from Home Assistant** in the light editor or wizard to select a physical device.

## 1.1.0rc9

- When you link a switch, LightLayer can suggest the relay that powers your smart bulbs. Confirm the wiring before adding the relay to the draft. Ambiguous channels and outputs already in use are skipped.
- Wiring diagrams show when the relay turns on and when the bulb receives its command.
- Fixed overlapping filters, match counts and device descriptions in the light editor and setup wizard.

## 1.1.0rc8

- The wiring picker now illustrates how power reaches the bulb and how Home Assistant sends commands. Both the setup wizard and the light editor explain what happens when the relay or wall switch turns off.
- Device Library brings lights, switches and relays together. Browse devices in your home or supported models and see where each device is used.
- Searchable multi-select fields keep selected items visible as removable chips. Use them for scene scope, output roles, connection filters, shared behaviors, scheme assignments, weekdays and dashboard lights.

## 1.1.0rc7

- Lighting schemes can use an illuminance sensor to choose Day, Evening or Night. Numeric conditions and light thresholds can follow values from other Home Assistant entities.
- Full controller backups now include setup progress, scenes and their priorities, presets, visibility settings and the Overview layout. Restore previews show missing devices and rooms so you can reassign them. Selective imports remain available.
- Light Diagnostics compares switch timing, direct Home Assistant commands, brightness, white temperature and fades. An optional lux sensor helps distinguish the reported state from the first measured change in light.
- Scenes can cover several rooms and individual lights at once. New lights in a selected room are included automatically.
- Add light can copy an existing light with new device assignments or use a linked Light Preset. Preview changes across linked lights, keep individual overrides or unlink a light while retaining its settings.

## 1.1.0rc6

- Drag Overview sections and light cards directly by their handles. Tap a handle for move and reset options, or use the arrow keys. Existing saved orders are preserved.
- The navigation item and page heading for LightLayer scenes are now simply Scenes.
- Open Light Library from Settings to search the Zigbee2MQTT catalog. The light editor shows capabilities beside bulbs, relays and switches.
- Profile by bulb shows which outputs can apply dimming, white temperature and fade-in settings in both shared schemes and individual lights.
- Connections preview shows the actual Home Assistant destination for automation, script and scene actions. A gesture that only triggers an automation no longer points to the bulb.
- Open Press timing in a light’s Switch section to see the events and command timings for that light.

## 1.1.0rc5

- Reorder sections and the lights within each section in Overview by dragging or using the arrows. Your browser remembers the order separately for each grouping, including the ungrouped view. Display order does not change the bulb switching sequence.
- Linked switches and bulbs now appear in compact lists. Choose Edit to open device settings in a dialog. Apply changes to the light draft or cancel to keep your earlier edits.

## 1.1.0rc4

- Overview groups lights by room, lighting scheme or wiring, or shows a flat list. It remembers the grouping and which sections you collapsed.
- Scenes can control individual lights, rooms or the whole home. Set brightness, white temperature, color or supported effects. Choose how long a scene stays active and what happens when it ends.
- Start scenes from a Home Assistant entity state, a LightLayer switch action, a scene entity or the LightLayer scene selector. Scenes can run automations on start and end and publish state changes to Home Assistant.
- Drag scenes into priority order and preview which scene controls each light. A blocked manual activation offers a temporary override. A waiting automatic scene checks its trigger again before taking over.
- Settings takes less space on phones and tablets. Filters, scene actions, keyboard focus, form labels and the Household card are easier to use.
- Changing verification or manual hold settings keeps the light editor in place. Unchanged previews and shared styles are reused.

## 1.1.0rc3

- Scenes now have their own section for managing room favorites. (#53)
- Switches with only a single press assigned run that action once on a recognized double or long press. Explicit gesture actions keep their assignments. (#65)
- Momentary inputs that report both press and release now support a long press threshold in milliseconds. Earlier releases count as short presses. (#65)
- Press timing in Activity shows how LightLayer recognized a gesture, what it waited for, when it sent commands, requested fade durations and matching state reports from Home Assistant. (#45)
- Guided setup now starts with a choice between importing a JSON backup and configuring a first light. It explains visibility and recipe updates, offers room presets and previews a lighting profile with adjustable fade times. (#36)

## 1.1.0rc2

- LightLayer now includes a guided test panel in English and Czech. It shows which bulb will respond, the planned values and timing, and the values Home Assistant reports. (#35)
- Temporary lighting sequences leave saved settings and alarms unchanged. LightLayer can restore the original brightness and white temperature of supported bulbs, respects intervening commands and reports when restoration could not be confirmed.
- Results and notes can be exported as a local JSON file. Automatic observations omit entity IDs and room names.
- Feedback from a diagnostic run no longer clears confirmed output targets for the managed light.

## 1.1.0rc1

### Setup and devices

- A first-run guide covers importing settings, entity visibility, adding a light and choosing a lighting scheme. The editor links to Home Assistant entity details and explains relay power settings. (#36)
- LightLayer detects bulb capabilities, shows which profile settings each bulb can use and supports manual corrections. The Light Library adds local model information, guided calibration and a read-only profile preview. (#33, #34, #35)
- Bulk changes show a preview and support undo for the last batch. Connections can be grouped by light, switch, behavior or gesture and filtered by multiple rooms. (#56, #37)

### Profiles and controls

- Wake-up fades can target the profile at alarm time or hold fixed values. A timed hold can end by turning the light off or returning to its profile. (#27)
- Common behaviors can include future lights automatically. Media playback can trigger lighting changes, individual behaviors can expose HA switches and continuous presence can have a time limit. (#30, #49, #54, #52)
- The schedule preview shows local solar boundaries. Output roles let bulbs share adjustments while retaining individual overrides. (#47, #48)
- Reusable LightLayer scenes support room favorites and switch gestures. Rainbow and Aurora effects have configurable start and finish actions. (#53, #55)
- The dashboard builder provides compact and full previews, automatic inclusion of new lights, YAML export and optional FloorLayer navigation. (#51)

### Reliability and diagnostics

- Separate policies handle external power, brightness and temperature changes. Diagnostics highlight mismatches, repeated conflicts and possible overlaps with scripts and scenes. (#42, #50)
- LightLayer measures output response times and can adapt profile update spacing. Matching commands can use a verified native light group with per-bulb feedback. (#45, #46)

## 1.0.1 — stable release

- Promote 1.0.1 RC1 and RC2 to the stable channel: live wake-up tests, timed switch-off after HA actions, terminal bulb feedback and first-command profiles (#6, #7, #31, #32).
- Update installation and rollback guides and frontend cache versions. No additional lighting behavior changes from RC2.

## 1.0.1rc2 — output feedback and first-command profiles

- Monitor terminal bulb commands after settling, using state events and the existing minute watchdog. Retry mismatched feedback within the configured budget without cycling supply relays; yield to recognized external control in adopt mode.
- Apply the requested color temperature in the initial two-step turn-on command, alongside the intentional starting brightness.
- Add regression tests for missing OFF feedback, retry bounds, recovery, external changes and first turn-on payloads.

## 1.0.1rc1 — live wake-up tests and timed switch-off sequences

- Add a separate, administrator-confirmed 10-second test for saved wake-ups. Check each target before starting and yield to manual commands. Keep the on-screen simulation and the next alarm unchanged.
- Allow a gradual or delayed switch-off after a Home Assistant action in a local rule. Skip a waiting timer if a newer command takes over. Document how to use the completion event in HA.
- Add English and Czech controls, installation and rollback guidance, and automated coverage for cancellation, loss of confirmation and ordering.

## 1.0.0 — first stable release

- Install or update directly from Home Assistant Marketplace on HA 2026.12.0 and newer. The default channel now offers a stable version and the dedicated `lightlayer.zip` asset.
- Keep the lighting behavior and configuration format from RC3. Existing LightLayer users can update in place. The earlier private preview domain still needs the [migration steps](docs/UPGRADE.md).
- Remove the temporary archive fallback for branch installs. Validate the package layout and frontend version before publication.

## 1.0.0rc3 — wake-ups, control gestures and HA actions

- Offer a dedicated Marketplace ZIP with a separate manual installation bundle. Add direct Marketplace and setup links, plus release selection instructions.
- Publish optional normalized gesture events for linked and standalone controls. Combine a light action with HA scripts and automations in parallel or in order. Add one-shot schemes, home mode, activation and cancellation.
- Add behavior priorities and opt-in per-light status and lifecycle entities. Reject direct feedback on input bindings and preserve gesture exposure on remapping.
- Preserve the last requested dimming step on release or pause. Handle fresh first events without replaying stale presses.

- Fix scheduled Wake up fades being skipped after a manual light command. Timestamp, sunrise and sunset triggers now work during the occupancy hold. Manual control still interrupts a running fade.
- Show the start, target time and last outcome of each wake-up in the panel. Record missed starts and unavailable sources in Activity history. Use **Test behavior** to preview a draft fade on screen without changing lights or alarms.

## 1.0.0rc2 — Marketplace validation

- Declare the Home Assistant lighting systems integration category and check it in public package validation.
- Upgrade GitHub Actions to Node.js 24-compatible versions across regression, Hassfest, Marketplace and release workflows.
- Refresh release metadata and frontend module versions. No changes to light control behavior, saved configuration or migration requirements.

## 1.0.0rc1 — first release candidate

- Consolidate the private preview into one release-ready baseline, with the current configuration workflow, tests, documentation and frontend.
- Merge event-based brightness steps and continuous hold dimming into Adjust brightness, with a choice of adjustment mode and direction. Preserve saved actions and conditions.
- Support alternating step/hold direction and full-range hold dimming. Verified hold and release are required for continuous dimming. Repeated hold messages keep a single direction until release.
- Add localized contextual help next to technical fields, with option-specific headings and descriptions in dropdown order, readable spacing, and short paragraphs. Brightness-direction help matches the selected step or continuous mode.
- Keep rules when switching or unlinking inputs; validate unresolved mappings at save and offer compatible rebindings.
- Reject newly introduced cross-light binding conflicts and direct self-trigger feedback; keep managed lights valid as IF conditions.
- Keep committed reloads running after browser disconnect, prevent overlapping reload transactions and retain unresolved rename backups.
- Validate versioned frontend modules, translations and installer metadata; define regression, Hassfest and HACS checks.
- Establish master/develop with release and feature branches on demand, plus structured GitHub bug and feature reports.
- Public visibility, prerelease publication and real HA/hardware acceptance remain separate approval gates.

## Unreleased — private acceptance candidate (1.0.0b74)

- Unlink physical controls without deleting any local or shared behaviors. Retain existing light timing and entity mode when replacing a control. Save performs a read-only input binding review and repeats validation before writing: identify missing inputs, unsupported gestures and incompatible smart hold mappings by behavior name; offer compatible replacements without silently changing the gesture. Save local and explicitly accepted shared rebindings atomically under the existing revision check. Block save until unresolved bindings are corrected. No automatic rule removal or configuration migration.

## Unreleased — private acceptance candidate (1.0.0b73)

- Consolidate reusable switch recipes and converter-advertised inputs into one mapping selector with a single Link control action. Prefer a unique compatible locally verified mapping; show other mappings with provenance and do not guess between physical channels. Keep hardware-specific setup and diagnostic information separate. Move guided learning, basic event capture, double-tap diagnostics and linked-control capability tests into an in-place dialog; review the learned mapping and link it to the current unsaved light before returning. Cancel stops listening, and learning does not save the light. Existing configuration and runtime formats are unchanged.

## Unreleased — private acceptance candidate (1.0.0b72)

- Fix a frontend initialization error on saved lights with physical outputs: the output-replacement button reused the picker wrapper attribute, causing a null select dereference before action handlers (including Unlink) were registered. Use a distinct replacement attribute, restrict picker initialization to actual wrappers, and register action handlers first. Show unlink and dependent shared-rule confirmation dialogs inside the panel rather than using browser-native confirmations. No saved configuration migration is required.

## Unreleased — private acceptance candidate (1.0.0b71)

- Link one physical switch/button/channel rather than individual events. Automatically include unambiguous supported events advertised by the selected transport or confirmed by capability tests. Keep distinct physical endpoints and transport mappings separate; retain exact event identities and existing behavior references. Show one linked-control card and one Unlink action per control; refresh available events for existing links in one step. Wildcard HA event inputs use their reported event types in the gesture selector. Existing configurations remain unchanged until saved.

## Unreleased — private acceptance candidate (1.0.0b70)

- Fix unlinking physical inputs referenced by local or shared behaviors. Review named affected local rules before changing the draft; shared rules that lose their last input require explicit confirmation on Save and are removed atomically with the input. Preserve rules whose input remains linked elsewhere and prune unused recipe links. No device commands or hardware settings are changed.

## Unreleased — private acceptance candidate (1.0.0b69)

- Split additional state IF conditions into separate searchable LightLayer managed-light and Home Assistant entity selections. Keep physical and other HA lights in the entity picker, show managed lights with compact names and an area/state indicator, and automatically classify existing conditions using their registered entity IDs. No configuration or runtime migration is required.

## Unreleased — private acceptance candidate (1.0.0b68)

- Add up to 12 editable IF conditions to local When and shared behaviors: any HA entity state (equal/not equal), numeric comparisons, and local-time ranges including overnight. Combine additional conditions with ALL/ANY, in addition to existing per-target filters. A single subscription fans out each actual trigger with a pre-action state snapshot, so one target cannot invalidate another target’s shared condition by acting first. Rule graphs, simulation, reference inventory and entity renames include the additional guards. Existing rules need no migration; older releases do not enforce the new guards.

## Unreleased — private acceptance candidate (1.0.0b67)

- Resolve names for existing direct Zigbee2MQTT action sources in the normal panel using exact IEEE-to-registry matching. Use the same device name in input pickers, linked input groups and graph headings. Fall back to the configured MQTT friendly name without its transport prefix when metadata is unavailable; preserve full topic identities, listeners and gesture mappings.

## Unreleased — private acceptance candidate (1.0.0b66)

- Select a physical device/channel once in local and shared behaviors, then select a supported gesture. Resolve the linked event internally; preserve saved mappings until edited. Replace separate search and selection controls with a consistent searchable combobox for device, input and entity pickers, while preserving filters and known/custom state entry.

## Unreleased — private acceptance candidate (1.0.0b65)

- Offer explicit existing-recipe replacement when switch input modes change. Preview current and replacement actions and local/shared behavior relinks, remove obsolete input listeners, validate the device and configuration again before applying, and preserve output settings and behavior actions. Reject ambiguous endpoint or gesture changes instead of guessing.

## Unreleased — private acceptance candidate (1.0.0b64)

- Surface reported switch input-mode changes against linked learned recipes in Overview, Switch library and light input settings. Review compatible mappings or relearn the physical input; never automatically change hardware settings or guess a replacement event.

## Unreleased — private acceptance candidate (1.0.0b62)

- Show all known trigger states in an explicit dropdown, while retaining custom state entry.

## Unreleased — private acceptance candidate (1.0.0b61)

- Show device names without raw action identifiers in connection maps; present recognized channels and gestures separately. Preserve internal trigger identifiers.

## Unreleased — private acceptance candidate (1.0.0b59)

- Unify connection map typography, device-first trigger layout and flat content styling across default, custom and shared rules. Preserve live state and navigation.

## Unreleased — private acceptance candidate (1.0.0b58)

- Present default switch and custom When triggers with a consistent title and detail layout in Connections preview. Rename saved managed lights in a shared modal from either the light editor or Home Assistant entities, preserving dependency review, backup, optional ID changes and the current view. Save or discard pending configuration before renaming; new-light names remain editable until first save.

## Unreleased — private acceptance candidate (1.0.0b57)

- Align shared searchable entity pickers and actions, plus parallel output cards and simple form fields. Display only the relevant output controls for the selected wiring type in guided setup and the full editor. Preserve incompatible selections for explicit removal, require both outputs for relay-powered smart bulbs, and offer an explicit shortcut to add an independent supply relay.

## Unreleased — private acceptance candidate (1.0.0b56)

- Separate the physical control switch from the optional smart-bulb power supply relay in guided setup and the full editor. Select a supply relay independently, keep bulbs powered when off if desired, and prevent incidental switch-library input proposals for a power-only relay on an already controlled light. Existing light settings are preserved.

## Unreleased — private acceptance candidate (1.0.0b55)

- Clarify new-light room selection: choose an explicit HA area, leave unassigned, or automatically use the common room of selected physical outputs. Show the resulting choice in the output step and final review, preserve explicit choices, and keep existing virtual-light area synchronization unchanged.

## Unreleased — private acceptance candidate (1.0.0b54)

- Add a six-step guided new-light setup, with plain-language wiring options, optional physical switch setup, scheme and behavior choices, draft-preserving back navigation, and a final review. Reuse existing switch learning, output pickers and save validation. The full editor remains available.

## Unreleased — private acceptance candidate (1.0.0b53)

- Show the existing default switch behavior under Behaviors and the actual assigned, disabled or unassigned action beside each linked gesture. Assign an optional gesture directly, with the new rule disabled until configured. Connections preview and Connections list no longer show unassigned double presses as default toggle routes. Existing rules, hardware settings and runtime behavior are unchanged.

## Unreleased — private acceptance candidate (1.0.0b52)

- Organize model details around configuration profiles and a compact provider capability comparison. Show readable gestures, profile input assignments, firmware evidence, and separate expandable technical sources and firmware rules. Preserve per-variant advertised evidence, existing profile review and apply safeguards, and compact installed configuration rows. Separate catalog rendering into a versioned module to preserve the panel loading size budget.

## Unreleased — private acceptance candidate (1.0.0b51)

- Classify adopted converter mappings in Device catalog while keeping the verified local recipe identity and fallback. My recipes retains learned and extended profiles not adopted from the library. Move configurations in use below profile details as compact expandable rows; offer exact matching library settings and reviewed updates without changing hardware automatically. Hide obsolete restore actions for identical adopted mappings and show timing appropriate to the gesture.

## Unreleased — private acceptance candidate (1.0.0b50)

- Simplify installed switches: mapping provenance is plain text, the row action menu contains configuration details and compatible profile choices, and Review appears for pending device or mapping differences. Clearly distinguish converter or Matter action matches from linked recipes. Choose a matching profile from the review page without changing existing light behavior.

## Unreleased — private acceptance candidate (1.0.0b49)

- Extend a saved profile into a separate named local variant. Edit supported input mappings, gesture detection, timings and expected hardware modes without altering the original; Tasmota variants can adjust timing only while retaining the observed configuration fingerprint. Apply exact matching variants directly after reviewing light-wide timing, or select the untested preset in a light’s Switch editor. Variant links have custom update policies.

## Unreleased — private acceptance candidate (1.0.0b48)

- Add explicit links for matching existing inputs, including selecting an independently bundled compatible recipe while retaining local behavior. Offer optional removal of an identical unused local recipe after applying the bundled one; prevent deletion while any light still references it. Separate learned and manual model recipes from the supplied device catalog. Keep Tasmota live verification safeguards, but show matching saved snapshots without an expiry warning.

## Unreleased — private acceptance candidate (1.0.0b47)

- Combine provider reference catalogs and reusable learned/manual/community recipes into one searchable model catalog with provider filters. Installed switches show saved or matching library input mappings and link to their exact current light configuration, recipe details, firmware, timing, reported hardware settings and provider-specific variants. Keep references, linked recipes, inferred matches and custom mappings distinct. Browsing does not modify device or light settings.

## Unreleased — private acceptance candidate (1.0.0b46)

- Review exact single-channel installed converter mappings even when Home Assistant has discovered only a subset of MQTT device triggers. Explicitly replace the old trigger with the direct Zigbee2MQTT action stream, preserving local rule references, timing, outputs and existing behavior actions. Mixed, incomplete and shared-reference changes remain blocked. Review is accessible from each linked control and applies directly, returning to the origin or installed-switch list.

## Unreleased — private acceptance candidate (1.0.0b45)

- Isolate the panel loading regression reported after b44: split unchanged styles out of the oversized entry module, leaving the switch review functionality intact. Test the actual versioned ES modules over HTTP from an extracted installation archive. Real HA loading must still be verified.

## Unreleased — private acceptance candidate (1.0.0b44)

- Installed-switch reviews show current and proposed mappings, exact added inputs and gesture/rule changes, and explicit Apply changes or Keep current actions. Save the selected light directly with its current revision after rechecking the device. Exact declined proposals persist locally and remain dismissed until the relevant mapping, settings, recipe or firmware changes; reopen manually from the collapsed review. Ambiguous transports and shared-rule changes remain manual. Relay outputs on a light are not missing physical input mappings when that channel is already mapped elsewhere.

## Unreleased — private acceptance candidate (1.0.0b43)

- Limit the installed-switch inventory to saved LightLayer input assignments and switch/relay outputs. Unused Home Assistant devices are available only through explicit device discovery; compatible but unused models no longer appear in this inventory.

## Unreleased — private acceptance candidate (1.0.0b42)

- Switch library opens on an installed-device inventory across integrations, with separate reported hardware and saved light-input comparison, search, filters and device-specific review. Reference catalogs no longer duplicate installed devices. Known mappings use explicit review and application; learning is for unknown devices, retests or troubleshooting. Exact supported SONOFF detach settings can be reviewed and applied without writing relay power. Incomplete hardware readings remain marked for inspection.

## Unreleased — private acceptance candidate (1.0.0b41)

- Separate Aqara device-settings comparison from each associated light’s input-mapping comparison. Show No change, New, Update or Review; allow explicit draft-only application of a missing advertised single input on a known channel. Never reapply matching inputs or remove local gestures, rules, timing or recipe links. Mixed or uncertain input transports remain review-only.

## Unreleased — private acceptance candidate (1.0.0b40)

- Recognize installed-converter input mappings alongside compatible saved recipes. Replace the misleading no-recipe prompt with a compact mapping status and optional collapsed learning, including required Aqara setting review where applicable. Keep learning visible for unknown devices, transport conflicts, active tests and firmware retests. Converter advertisements still do not constitute physical verification.

## Unreleased — private acceptance candidate (1.0.0b39)

- Show existing Aqara T2 light assignments separately for L1 and L2. Existing MQTT inputs are left intact; a single exact channel-specific relay output suggests its owning light. Uncertain channels and existing entity listeners are review-only. Only unassigned inputs show the full light picker.

## Unreleased — private acceptance candidate (1.0.0b38)

- Preserve the selected destination light while Aqara T2 setup is refreshed; regression coverage exercises the real light-editor transition and explicitly rerenders the picker before linking.

## Unreleased — private acceptance candidate (1.0.0b37)

- Add reviewed Zigbee2MQTT setup for Aqara LLKZMK12LM: read current switch type, both operation modes and work mode; compare each channel with the intended detached input; use a matching single-press input directly on a selected light draft. Confirm and read back only the selected relay's decoupling and, if requested, the shared physical switch type. No writes in non-power mode, on unavailable settings, or if settings changed since review. Never copy relay power, output mode, interlock or pulse length. Physical tests remain required.

## Unreleased — private acceptance candidate (1.0.0b36)

- Preserve the inspected switch when entering or returning to Learning & tests, and re-read Tasmota settings on entry. Regression coverage verifies both generic guided learning navigation and Tasmota live refresh; corrects the b35 browser regression.

## Unreleased — private acceptance candidate (1.0.0b35)

- Unify switch learning under Learning & tests, using the device-specific Tasmota wizard automatically and preserving generic learning and test history for other devices. Wait for live Tasmota configuration and refreshed recipes before showing setup or match results. Manual console import appears only when the automatic read fails and disappears after a successful read.

## Unreleased — private acceptance candidate (1.0.0b34)

- Complete Tasmota learning with a compact result and explicit linked-light review. Matching learned recipes hide the configuration wizard until requested. Offer new learned inputs for lights using the same managed relay output, and a reviewed migration of a single unambiguous old native state listener while preserving local rule actions and outputs. Do not select additions or replacements by default. List other linked same-model devices, distinguish cached versus recent live settings, and open the existing per-device configuration wizard for differences. Different firmware and ambiguous/shared inputs require separate review or learning.

## Unreleased — private acceptance candidate (1.0.0b33)

- Read Tasmota input configuration directly over native MQTT discovery and verify the live device MAC. Review momentary versus latching input presets, polarity and exact setting changes; no-change plans do not write. An administrator must explicitly confirm a short-lived review, and current settings must still match. Only a verified single-switch simple user template with no custom rules/topics can receive allowlisted settings. Re-read and verify each change; stop on failure and require physical learning. Manual console import remains available.

## Unreleased — private acceptance candidate (1.0.0b32)

- Tasmota SwitchMode 11/12: exact private RESULT-topic learning, confirmed single presses, native double presses, hold and release; repeated dimming stops on release or lost heartbeat. Re-import the configuration and run the physical test before switching transport.

## Unreleased — private acceptance candidate (1.0.0b31)

- Add a Tasmota learning wizard in Switch library and light setup: copy read-only queries, import console responses, inspect switch modes and detachment, validate reported device/firmware, select a native HA input, then run isolated guided learning. Store only sanitized configuration snapshots privately. Never execute pasted commands or retain credentials or rule text; b31 does not retain topics, while b32 adds private dimmer RESULT routing. Complete, matching, detached configurations without active custom rules/topics can yield a reusable physically tested recipe tied to the exact configuration signature and firmware. Other captures remain device-only.

## Unreleased — private acceptance candidate (1.0.0b30)

- Review learned Zigbee2MQTT action subsets against bundled converter capabilities and firmware gates. Explicitly adopt a covered mapping or retain the learned recipe. Adopted mappings move to Bundled recipes with local timing, firmware, mode, transport and a reversible pinned fallback; recipe IDs/revisions and existing lights are unchanged. Missing/ambiguous capabilities cannot be adopted. Catalog changes never silently alter light behavior.

## Unreleased — private acceptance candidate (1.0.0b29)

- Add a separate Matter switch library with live HA GenericSwitch event capabilities and six documented references: IKEA BILRESA dual button and scroll wheel, TUO Smart Button and Aqara W100, H1 and T1. Documented E2490 firmware and exact endpoint IDs can suggest wheel controls; otherwise learn the physical role. No automatic changes to existing lights or hardware.
- Disable unsupported native gestures based on actual HA event declarations, keeping advertised capabilities distinct from tested capabilities. Native initial-press-only controls have a separate explicit mapping.

## Unreleased — private acceptance candidate (1.0.0b28)

- Attach an adopted, verified library recipe to each physical input group with a stable recipe ID and semantic revision. Keep a working local mapping. Choose review (default), automatic compatible updates, or custom. Automatic updates are checked when the admin overview or Switch library is opened; a changed firmware, locally edited mapping, missing action or rule conversion requires review. Preserve light outputs, timing and explicit rule actions/conditions. Missing recipes are reported without deleting active input mappings.
- Make the existing IKEA BILRESA E2489/E2490 Zigbee2MQTT capability entries discoverable by name and a dedicated filter. Native Matter over Thread uses actual Home Assistant event learning, not Zigbee2MQTT mappings.

## Unreleased — private acceptance candidate (1.0.0b27)

- Split the Switch library into My recipes, Bundled recipes, Zigbee2MQTT, Learning & tests, and Review & updates. Exact duplicates between a learned and a reviewed bundled recipe are flagged in the library, dashboard and device setup; the user can keep the local recipe (persistent, reversible dismissal) or explicitly remove it in favor of the matching bundled recipe. The server verifies the complete recipe under a storage lock before removal; installed lights are not changed. Converter action declarations alone do not qualify as a full matching recipe.
- Flag reported firmware versions not yet independently learned for a known device or input, including when existing light configurations need no updates. Retesting uses the previous recipe timing; identical complete learned mappings display their verified firmware versions while each exact-version record is preserved. Different mappings stay separate, and unseen patch versions remain unverified. No automatic changes to relay modes or existing light automations.

## Unreleased — private acceptance candidate (1.0.0b26)

- Expanded the Zigbee2MQTT converter library to 844 model/vendor entries from all 4,774 upstream definitions (26.143.0). Of these, 155 expose relay-separation-related settings: 115 explicitly declare detachment or smart-bulb mode and 40 declare scene-mode or a physical procedure. Partial decoupling is labeled separately. Added reviewed synthetic cached-attribute/endpoint probes for eight conditional Bosch and Shelly definitions.
- The Switch library defaults to detached-relay and smart-bulb models, with filters for scene/partial/procedure modes and all converter switches. Displays exact per-channel property names and advertised values, firmware gates, and conditional capabilities. Installed definitions take priority; models without an action enum remain visible but need physical learning. No device settings are changed and no unverified learned recipes are created.

## Unreleased — private acceptance candidate (1.0.0b25)

- Match learned switch mappings across Home Assistant MQTT device actions and direct Zigbee2MQTT action topics when the installed converter explicitly advertises all the same action tokens for the matching device identity and mode. Retain the already-linked transport, identify unchanged configurations, and flag missing HA triggers or mixed transports rather than silently creating duplicate input listeners. Existing behavior rules, timing and outputs are preserved.

## Unreleased — private acceptance candidate (1.0.0b24)

- Generated an offline, searchable capability index of 830 action-capable model/vendor entries from all 4,774 definitions in zigbee-herdsman-converters 26.143.0, including branded variants and explicit Sonoff firmware gates for ZBMINIR2, MINI-ZB2GS and MINI-ZB2GS-L. The upstream implementation is not bundled.
- Read retained local Zigbee2MQTT bridge definitions by exact IEEE identity to display installed device firmware and actually advertised action enums. Local capabilities take precedence over model-level possibilities, which remain unverified. No internet access or uploads from HA.
- Allow explicitly selecting advertised single/double action groups from the actual local converter in a light draft, using one transport, retaining timing and existing behaviors. Unknown/hold/release actions are displayed but not guessed as toggles. No learned/community records or automatic bulk changes are created; physical retesting remains necessary.

## Unreleased — private acceptance candidate (1.0.0b23)

- Overview shows outstanding switch mapping updates for the selected controller; the Switch library retains a reviewable queue from learned and bundled community recipes. Already-current lights are collapsed and excluded from update counts. Matching locally learned recipes take precedence over alternative release recipes.
- Explicit review explains why other devices of the same model were excluded. Firmware-only differences can be reviewed as an exception; those lights start unchecked and require explicit confirmation. Unknown firmware, different hardware/model/integration/mode or incompatible endpoint still prevent bulk application. Actual firmware is included in the stale-plan check.

## Unreleased — private acceptance candidate (1.0.0b22)

- After guided learning or applying a learned relay recipe, review compatible linked lights in the current LightLayer controller. Exact identity, firmware, hardware, integration, observed mode, transport and endpoint must match. MQTT devices missing an advertised gesture are marked for manual observation, not automatically linked.
- Preview changes / no change, select individual lights or all eligible updates, and confirm before the controller reloads. Add verified action links and update existing double-click detection mode without changing action, conditions, enabled flags, output mappings or per-light timing. No native HA automation edits and no automatic write during learning. Stale plans are rejected and failed reloads use the existing rollback.

## Unreleased — private acceptance candidate (1.0.0b21)

- Switch discovery and library details collapse after applying a preset or learned recipe, and start collapsed for a light with linked inputs. Reopen to discover or learn another device; an active test remains accessible with an explicit cancel action.
- Group known actions of the same physical endpoint in the light editor, while retaining individual action links and original behavior conditions. Distinct channels and transports remain separate. Only offer one double-click behavior shortcut per group; show when a double-click rule already exists.

## Unreleased — private acceptance candidate (1.0.0b20)

- Idle communication dot stays visible in grey. Hover or tap/click it on Dashboard and Lights for the current communication status and the latest five relevant runtime summaries, when available. The details are scoped to the managed light, timestamped and do not display raw payloads or failure reasons from event history.
- Updated release documentation and retained the fixed-size indicator; no change to hardware command dispatch or learning.

## Unreleased — private acceptance candidate (1.0.0b19)

- Replaced inline power/brightness command progress with a fixed-size pulsing communication dot on the dashboard and Lights list (static when reduced motion is enabled). A red warning opens the error details without pushing nearby controls.
- Kept physical reported state and active behavior feedback visible. Output verification, requested vs. reported state and supply recovery diagnostics remain available in Details & connections; compact activity and status lines retain their height during communication.

## Unreleased — private acceptance candidate (1.0.0b18)

- Restored the b14-style Lighting overview dashboard with all managed-light cards, live power/brightness controls, searchable area and state filters, expandable connections, activity and shared configuration links. The separate compact Lights list, bulk management actions, and fixed sidebar remain unchanged.
- HA Area updates also refresh the restored overview while it is open.

## Unreleased — private acceptance candidate (1.0.0b17)

- HA Area (room) assignments are authoritative, refreshed in the light editor and Lights list, preserved on unrelated edits, and included in backup comparison/restore. Conflicting explicit edits are rejected.
- Rearranged individual light configuration: Entity, Switch, Light, lighting scheme, behaviors and advanced. Dashboard Overview and Lights list unchanged.
- Per-control capability tests distinguish detected, unavailable, not detected and not tested. Private device-specific observations are saved separately from anonymous model reports. Known unavailable choices remain visible but disabled.
- Smart hold dimming is an optional local behavior enabled from verified hold and release observations. An off light starts at minimum and brightens; an on light dims, optionally turning off at the minimum. Release, management pause, testing, manual commands and a bounded timeout stop the dimming.
- Recognize triple press separately from double on native Zigbee/event inputs. Existing users with triple-as-double rules should review their bindings.

## Unreleased — private acceptance candidate (1.0.0b16)

- Learn native Matter event controls for dual-button and three-channel wheel remotes, including IKEA BILRESA. Each role is confirmed by two isolated physical events; learned controls can be reused from saved lights.
- Native single, double, triple, long and release events route independently from wheel rotation counts. Rotation can trigger editable signed brightness or color-temperature steps, without turning off lights on.
- Native event delivery is limited by Home Assistant; fast wheel motion may arrive in batches or be missed. Real Matter-over-Thread hardware acceptance is required.

## Unreleased — private acceptance candidate (1.0.0b15)

- Added a compact Lights page grouped by HA area with search, live status, vertical brightness and direct managed-light power controls. Overview shows summary, active actions, warnings and upcoming wake-up actions; sidebar navigation no longer duplicates the light list. Detailed cards remain an optional Lights view.
- Select lights or matching area/filter results for ordered On, Off, Enable, Disable and Remove actions. The toolbar is hidden without a selection and sticky while scrolling. Removal is confirmed and revision-checked.
- Per-light management pause preserves configuration and manual HA controls while suppressing LightLayer automatic actions. It cancels pending gestures, timers and automatic output sequences without reloading unrelated lights; native commands already sent and outside automations cannot be undone. Re-enabling resumes normal behavior. Older configurations default to enabled.

## Unreleased — private acceptance candidate (1.0.0b14)

- Includes all b13 import-preview and Settings changes, plus Hassfest compatibility fixes: optional Lovelace setup ordering, valid options translations, config-entry-only configuration schema and canonical manifest key order.
- No changes to lighting rules, gesture behavior or backup schema from b13.

## Unreleased — private acceptance candidate (1.0.0b13)

- JSON import previews distinguish new, updated and unchanged saved light configuration, with actual counts after importing. Identical selected lights are kept intact; a light-only no-op needs no controller reload. Optional shared schemes, behaviors and visibility remain separately selectable.
- Home Assistant entities, device visibility, connections, switch library, activity, configuration validation and backups are grouped under a collapsible Settings section.

## Unreleased — private acceptance candidate (1.0.0b12)

- In-panel configuration import preview replaces browser confirmation dialogs. Select individual lights, see stable-ID merge/update versus create status, and optionally restore shared schemes, shared behaviors and controller-wide visibility.
- Read-only Home Assistant reference checks show missing or unavailable entities and missing MQTT device IDs as non-blocking warnings. Selected lights are imported using the reviewed configuration revision; existing validation and unrelated lights remain protected.

## Unreleased — private acceptance candidate (1.0.0b11)

- Physical input learning, guided learning and double-tap observation tests temporarily isolate the selected device’s LightLayer input paths, including existing linked lights in other controllers. Captures continue, queued matching gestures are discarded, and no test clicks are replayed. Normal controls return on finish/cancel or a bounded 90-second timeout.
- Guided progress distinguishes physical presses and candidate double taps from raw ON/OFF edges using the same capture/validation logic. Final gesture validation is unchanged.
- LightLayer isolation does not detach a hard-wired relay, stop external HA automations, or cancel unrelated existing light behaviors.

## Unreleased — private acceptance candidate (1.0.0b10)

- Automatic matching of switch recipes by reported device identity, integration, firmware/hardware and known operating mode; explicit use of the matched channel.
- Guided capture of three single presses and two double taps, distinguishing native events from software pairs; conservative single-only and device-only fallbacks.
- Persistent local switch library with learned and explicitly untested manual entries, observation-only double-tap tests, model-level compatibility observations and privacy-minimized recipe/observation exports.
- Bundled schema-validated community catalog, initially empty until physical test evidence is reviewed. No external fetch or automatic upload.
- Existing light configuration and domain are retained; the frontend build version is updated for cache invalidation. An optional double-click behavior is added disabled, until explicitly configured and enabled.

Real Home Assistant and hardware acceptance remain outstanding. This candidate is not a public release.

## Unreleased — development baseline (1.0.0b9)

- Managed Home Assistant lights, physical switches, relay supply and input gestures.
- Shared lighting schemes, motion and presence, timed switch-off, wake-up and alert behaviors.
- Direct overview and optional household dashboard controls, including explicit reported status and supported brightness.
- English and Czech localization, responsive light/dark layouts and configuration backups.
- Administrator-only configuration, validation, diagnostic privacy safeguards and a documented one-time migration for private preview installations.

The first release will be prepared only after the owner approves public visibility and the release candidate. Apache-2.0 has been selected; verify attribution before publication. See [testing](docs/TESTING.md) and [publication process](docs/PUBLISHING.md).
