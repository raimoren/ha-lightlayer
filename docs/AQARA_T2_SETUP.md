# Aqara dual relay T2 (LLKZMK12LM)

This device is supported by the installed Zigbee2MQTT converter when its
exact Aqara model, action enum and readable/writable settings match the
documented definition. See [Zigbee2MQTT’s LLKZMK12LM documentation](https://www.zigbee2mqtt.io/devices/LLKZMK12LM.html).

In Settings → Device Library → Switches → Manage switch recipes → Installed switches, open the device's
review, or choose it in the light's Switch section. LightLayer reads current settings from its IEEE-matched MQTT route;
there is no configuration write during inspection.

- L1: `single_l1`, `operation_mode_l1 = decoupled`.
- L2: `single_l2`, `operation_mode_l2 = decoupled`.
- Choose the actual external switch type, momentary or latching (toggle).
  The switch type is shared by both channels, so verify both controls before
  changing it. The default retains a valid current physical switch type.
- Each channel shows its existing managed-light input assignments, including
  direct Zigbee2MQTT and HA MQTT triggers. Already linked inputs are unchanged.
  An exact device-owned relay output labelled L1 or L2 can suggest its existing
  managed light; use the advertised input on that light and save the draft. Each
  channel independently compares device settings with the proposed settings
  and the light's actual input mapping with the advertised single press.
  Matching inputs need no reapplication. If a known channel lacks the
  advertised single press, review and add that input to the existing light
  draft, preserving local gestures, rules, timing and recipe-link metadata.
  Unclear channel identities, existing entity listeners and multiple possible
  destinations require review in the light editor. Only unassigned channels
  show the full light picker. Physically test after linking.
- Otherwise review the exact current and proposed values, then explicitly
  confirm. LightLayer re-reads before writing and verifies the reported
  settings afterward. Only the chosen channel and the expressly selected
  switch type can change. If a change fails, inspect again before retrying.

This wizard does not change relay power, interlock, power-on behavior,
pulse length or output mode. Automatic changes and direct preset linking
are intentionally unavailable in dry/pulse mode or if the live settings
cannot be read. Detachment can interrupt direct control until LightLayer is
configured. Other HA automations may still react. Do not use for
safety-critical or unknown loads.

The converter declares only single-press actions; no native double press
or hold mapping is supplied. Learn and test any additional capabilities.
Converter-advertised inputs are not physically tested recipes. With a matching
advertised mapping and compatible settings, no guided learning is required
for those gestures. Optional guided learning remains available for diagnostics
and additional gestures; physically test the switch after linking.
