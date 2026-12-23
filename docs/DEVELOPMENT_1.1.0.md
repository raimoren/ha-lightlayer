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
