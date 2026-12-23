# LightLayer 1.1.0 development branch

Based on stable 1.0.1. Development continues on `feature/1.1.0`.
The manifest retains the stable baseline until the first development package.
Keep outstanding hardware checks open.

## Planned implementation order

| Issue | Scope | Initial status |
| --- | --- | --- |
| #33 | Normalize HA light capability metadata, expose read-only discovery, then editor/wizard display, safe prefills, overrides and bounds | Backend foundation in progress |
| #30 | Dynamic all-lights membership for Common Behaviors, with explicit membership compatibility and safe import | Planned |
| #27 | Wake-up targets: fixed or active profile; timed/indefinite hold and expiry choice | Planned |
| #34 | Light Library, local/offline Zigbee2MQTT converter capability profiles, review and confidence | Planned; depends on #33 |
| #35 | Explicit guided physical capability tests, calibration and reusable verified profiles | Planned; depends on #33 and #34 |
| #36 | Extensible first-run setup, import, entity visibility, first-light tour and detailed profile guidance | Planned; uses #33 |
| #42 | Independent policies for external changes and mismatch or recurring conflict warnings | Planned |
| #37 | Connections grouping and multi-select filters | Planned; uses #30 |

## First implementation slice: #33

A pure `light_capabilities` module normalizes advertised HA color modes and
feature masks, reports availability separately, distinguishes unknown from
unsupported capabilities, validates temperature bounds and identifies an
observed brightness fallback separately from advertised support. RGB and
effect discovery do not introduce runtime color or effect commands.

The admin-only `lightlayer/light_capabilities` WebSocket command accepts
`entity_ids` (1–100 distinct physical `light.*` IDs) and returns live data
without actuating any devices or storing identifying data. Generated LightLayer
entities cannot be queried as physical outputs. Runtime and dry-run fade
planning use the same normalized capability functions.

The output step in the wizard and the full editor display per-bulb HA
capabilities and group counts. Explicitly unsupported brightness and temperature
corrections are disabled only for available devices. Existing corrections
are retained. Commands and wake-up tests share validated Kelvin limits.

Automatic selectors display detected support without persisting guesses.
Per-output boolean overrides for dimming, temperature and native transitions
survive v4 import. Resetting them leaves numeric tuning intact. The admin
profile walkthrough runs four read-only scenarios with the same planner as
the shared-rule simulator and offers a local summary of user verdicts.
This first walkthrough covers explicit profile application, not sensor or
clock injection, live actuation, or autonomous verification. Hardware
validation and wider guided scenario coverage remain open.

## Output feedback and automatic profile spacing (#45)

Activity history shows a per-output summary of the last 20 completed or
interrupted sequences in memory. Refresh history to update the snapshot.
A sequence starts when LL begins applying a target. Its measured endpoint
is the HA last_updated timestamp of the matching state seen by verification.
That state can include later attribute updates. These times include fades
and retries and cannot establish the physical response time of a bulb.
Already matching states, invalid timestamps, cancellations, unavailable
devices and failures do not contribute to the median. Reload clears history.

Adaptive spacing is off by default. In the advanced reliability settings
it applies only to automatic profile refreshes of already lit outputs.
Three consecutive timed results exceeding the requested fade by more than
one second add a 50 ms gap after that bulb. Each additional slow result
adds 50 ms up to 250 ms. Each timely result removes 50 ms. The total
extra wait is capped at one second per refresh. New commands interrupt
the refresh. Target and supply states are checked again after waiting.

## External changes (#42)

In advanced reliability settings choose a default and independent overrides
for ON, OFF, brightness and white temperature. Rules start after a managed
output has a confirmed target. Follow accepts changes, independent keeps the
request and shows deviations, and opt-in enforcement can re-light a bulb.
Power edges are evaluated separately from attribute changes. RGB restoration
is unavailable. A schedule refresh cannot re-energize a dark output.

Reports settle for 800 ms. Each correction checks ownership and supply again,
uses the configured retry count (zero disables sending), and backs off.
The default third conflict on a field within five minutes suspends correction.
A suspended or exhausted mismatch requires convergence or a fresh LL command.
History is local to the running instance. Activity shows the most recent
result per output and field. Context-linked service calls are distinguished
from unknown reports. Optional persistent notifications are rate limited.
An administrator can pause corrections until the next command, resume them,
or accept a reported state without saving it to a profile.

## Editor conventions

Keep everyday controls in the ordinary light editor. Put specialist options
under the existing collapsed Advanced section in short, named groups.
Use a summary to identify custom settings. Reveal dependent controls only
when their feature or output type is relevant. Hiding controls must preserve
saved values. Keep active warnings visible in the overview and put detail
and recovery actions in Activity. Check the narrow mobile layout and that
a field change preserves the open section.

## Guided checks (#35)

Smart bulbs → Diagnostics keeps the simulation separate from a real probe.
The simulation compares four saved profile commands with a single HA snapshot.
Version 1 adds an accelerated three-point wake-up when configured, a presence
and absence example for enabled occupancy, and expected policy outcomes for
external OFF and loss of availability. These are isolated planner examples.
The report omits household identifiers. It does not fire real sensors or
exercise other automations.

Live tests require an administrator, a fresh preview and explicit consent
for one available, initially OFF dimmable output. Avoid critical lighting.
A real state change can trigger other HA automations. Choose a low level,
advertised warm/cool endpoint, native fade or turn-on at 25 percent.
Turn-on checks for flashing from OFF with power present. Supply relays,
mains recovery and startup configuration are never changed.

Each probe lasts about five seconds. The browser refreshes a three-second
lease. An expired session or cancellation requests a safe return to OFF.
Only a matching test context allows restoration. Missing context, an
interruption or failed restoration can leave the light on. Check it directly.
OFF restoration does not promise to restore a bulb's internal last-on memory.

Only a completed probe followed by a visual verdict saves a local sample.
Private storage retains the latest sample per probe and output. Time is
elapsed time until matching HA feedback. A suggested minimum is the lowest
tested level marked visible. Recommendations never change tuning.
The optional JSON reference contains a model/firmware/platform/endpoint
fingerprint and visual verdicts only. Review it before copying or importing.
Ambiguous multi-output devices and missing product metadata disable transfer.
No automatic sharing, telemetry, applied overrides or device rebinding.
Physical performance and context propagation require real-device checks.

## Effective day preview (#47)

For named periods use the weekday selector and Use HA times. The editor sends
only the draft periods, interpolation and weekday to an admin-only planner.
It resolves today or the next occurrence of the chosen weekday in HA local
time. Times include UTC offsets. Today's reference is now, other days start
at local midnight. The chart uses elapsed seconds and both sides of each
boundary, including days with a clock change. Solar offsets can move a start
to another date. Fallback times and simultaneous shadowed periods are marked.
The normal clock preview stays available while editing incomplete drafts.

## Native group commands (#46)

Advanced feedback settings for a multi-bulb light include an opt-in group
command. The default is off. Hue v2 requires matching HA entities and bridge
resource IDs. Zigbee2MQTT requires the default base topic, HA discovery
membership and matching online bridge inventories with unambiguous endpoints.
The optimization covers single-command ON and OFF sequences. Other sequences,
mixed payloads, staggered starts and uncertain membership keep individual
dispatch. Verification and bounded retries always use the physical outputs.
A timeout can mean partial delivery, so the group command is never replayed.

## All lights in shared behaviors (#30)

The optional all_lights flag stores an empty target list. Each setup expands
it over this controller's managed lights before the usual rule evaluation.
Existing explicit selections keep their original scope. Scene and direct
relay actions still require one explicit target. Full restores retain dynamic
membership. Partial restores skip incoming dynamic rules and preserve existing
ones to avoid changing behavior outside the selection.

## Wake-up targets (#27)

The profile option resolves the assigned schedule at the end of the fade in
Home Assistant local time. The editor uses the draft schedule. The ten-second
live test uses the saved settings and never starts a hold or consumes an alarm.

New fixed wake-ups keep their target until the next action by default. Existing
wake-ups without a hold setting retain the previous immediate handoff. A timed
hold starts after the final fade step and lasts 1–1440 minutes. Expiry either
uses normal OFF handling or blends into the then-current profile over two
seconds, skipping dark bulbs. A new light command cancels the hold or blend.
Reloading the integration cancels pending actions instead of replaying them.

## Light Library (#34)

Open Light Library in the smart bulb section of the light editor. Choose an
output to inspect HA capabilities and local converter data, or search for a
manufacturer and model. Selecting a reference changes only the draft until
the light is saved. See [catalog generation](CONVERTER_CATALOG.md) for
coverage and matching limits.

## Project tracking

Move a card to In Progress when work starts and In Review for automated checks.
Use Fixed after implementation and checks pass. Use Ready for Testing only
when a release candidate contains the change. A failed hardware check goes
to Reopened. User confirmation moves it to Verified. Move to Done only when
the stable release ships, because this column closes the issue.
