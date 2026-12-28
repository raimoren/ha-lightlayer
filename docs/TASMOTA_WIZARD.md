# Tasmota learning wizard

Open Settings → Device Library → Switches → Manage switch recipes → Installed switches and open the review for a Tasmota
device, or inspect a Tasmota device in a light's Switch section. LightLayer attempts to read the selected device
automatically through native Tasmota MQTT discovery. It uses the MAC registered
by HA and verifies the responding device before reading the current settings.
Only standard MQTT prefixes and full-topic structure are supported.
During the live read and recipe refresh, only the checking status appears;
the wizard or matching recipe appears once complete. If the automatic device
read fails, expand **Manual fallback: import from console** and
copy the read-only Backlog command, then paste the responses from just that
device. Do not paste a full backup or passwords. Pasted commands are never
executed. The manual import is hidden when a successful live read is available.

## Configure the external switch

Choose the physical switch type, expected behavior and polarity, then select
**Review proposed settings**. The recommended momentary push-button setup
uses SwitchMode 11 (normal) or 12 (inverted), SetOption114 1 (external
switch detached) and SetOption32 5 (500 ms hold threshold). A momentary
on/off-only input or a latching switch uses mode 15/16 to report switch state;
select press-edge, toggle or follow behavior in LightLayer after learning.
Latching switches do not offer hold dimming or double press.

The review shows current and target values, including unchanged settings.
Nothing is written until an administrator explicitly confirms the plan.
If all settings already match, there is nothing to apply. Plans expire after
two minutes; LightLayer reads the device again before writing and refuses
a changed configuration. Automatic configuration is limited to a verified
simple active user template with one recognizable external Switch GPIO and
no active or unknown custom topics/rules. Unknown or multi-input templates
remain manual-only. This is intentionally conservative for the first beta.

SetOption114 is device-wide; it detaches external inputs from relay power
outputs. SetOption32 changes the device-wide hold threshold, including
onboard-button reset timing. GPIO, module, firmware, rules, debounce, onboard
button detachment and power outputs are not configured. Test a non-critical
light first: an external switch may stop controlling its previous load until
learning and linking are complete. Existing LightLayer input events for the
selected device are paused during the confirmed write, but external
automations and wired relays are not paused. A failure can leave a partial
configuration; re-read before retrying. No automatic rollback or migration of
existing mappings is attempted. Real physical testing remains required.

The parser accepts firmware and module/template responses, GPIO assignments,
switch modes, debounce and selected options, and enabled/disabled indicators
for rules and custom button/switch topics. Only sanitized values are saved in
private Home Assistant storage, not raw logs, addresses or rule bodies. For dimmer
mode only, the exact RESULT routing topic is saved separately (see below). The reported model/template and firmware must match the HA device.

Choose a native Tasmota binary sensor or event entity and run the existing
two-phase isolated guided test (single press and double tap). Relay output
entities are not eligible. Device mode does not prove single/double/hold
events; actual HA state changes and events determine the learned behavior.
A button coupled to a relay may still switch it physically during tests.

A complete, matching, detached configuration without active custom rules or
topics can yield a portable *learned* recipe after successful testing. The
recipe's configuration signature covers the imported input settings and
template, and is matched in addition to the precise HA device fingerprint
(including firmware). Incomplete or custom snapshots are tested device-only.
Two devices with matching models but different imported configuration cannot
reuse the wizard recipe. A saved snapshot is not continuously live, so refresh after a
firmware or input-mode change; physical retesting remains necessary. The
configuration signature excludes firmware itself, which is independently
tracked by the recipe. No existing light behavior changes from importing a
snapshot or merely testing a switch.

See [Tasmota Commands](https://tasmota.github.io/docs/Commands/) and
[Buttons and Switches](https://tasmota.github.io/docs/Buttons-and-Switches/).

## Dimming and double press (SwitchMode 11/12)

For a detached, momentary input already configured in mode 11 or 12, the wizard resolves the exact local `stat/…/RESULT` routing topic from verified native discovery or the diagnostic export. This topic is stored separately from the configuration hash and excluded from portable recipes. Select the corresponding Switch1–Switch8 and perform the three singles/two doubles. The decoder uses `TOGGLE` followed by `POWER_CLEAR` for a completed single; `POWER_100` supersedes a pending single, and `POWER_INCREMENT` / `POWER_RELEASE` report hold and release. `POWER_INV` does not independently control the light. Retained MQTT messages are ignored.

Apply the learned input to one light, remove any old transport binding for the same physical control (do not mix native HA and direct MQTT), and add the native double-click behavior. In Linked inputs → Switch capabilities, test single, double and hold/release, then add smart hold dimming. With smart hold enabled, brightness increases from off and decreases from on; a missing repeat heartbeat stops dimming after about 1.2–1.6 seconds. Rules are never created or changed by inspecting settings. Only the explicitly confirmed configuration operation sends allowlisted settings. Refresh after firmware, topic or mode changes. Real HA hardware testing remains required.

## Finish learning and reuse the recipe

After guided learning, the setup closes and the completion report shows the learned mapping. If a compatible learned recipe already exists, the normal setup shows the preset and a **Configure / retest** button rather than opening the wizard. In Switch library → Tasmota, select **Review linked lights** for either a new or previously saved learned recipe.

The review includes lights already linked to the device and lights whose managed relay or light output belongs to the same native Tasmota device. An exact learned recipe can be used after a recent live read (ten minutes; the preview and apply are rechecked). New input associations and replacement of a single native state input are optional and not preselected. Existing outputs, light timing and local rule actions/conditions are retained; rule triggers are remapped only when compatible. Shared rule references, follow-position inputs, mixed/ambiguous inputs and custom links are not migrated automatically. Inspect flagged lights manually.

The same-model device list distinguishes saved settings, live settings match, and actual mismatches. **Check live settings** reads without changing the device. For eligible devices, **Review settings with wizard** opens the normal configuration review, suggests the learned switch type/polarity if known, and requires separate confirmation. The wizard changes only supported switch settings; if the full settings signature or firmware still differs, learn the target independently. Do not copy raw MQTT topics, light actions, or output configuration across devices. Physical retesting is required.
