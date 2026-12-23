# LightLayer 1.1.0 development branch

Work in `feature/1.1.0` while 1.0.1 RC2 is being tested. Do not merge this
branch into `develop` or `master`, publish a release or install this branch as
RC2. Keep the 1.0.1 hardware acceptance issues open; fixes to that candidate are
made on their own branches and merged back into this branch after review.
The existing manifest version remains the baseline until the first 1.1.0
development package is deliberately prepared.

## Planned implementation order

| Issue | Scope | Initial status |
| --- | --- | --- |
| #33 | Normalize HA light capability metadata, expose read-only discovery, then editor/wizard display, safe prefills, overrides and bounds | Backend foundation in progress |
| #30 | Dynamic all-lights membership for Common Behaviors, with explicit membership compatibility and safe import | Planned |
| #27 | Wake-up targets: fixed or active profile; timed/indefinite hold and expiry choice | Planned |
| #34 | Light Library, local/offline Zigbee2MQTT converter capability profiles, review and confidence | Planned; depends on #33 |
| #35 | Explicit guided physical capability tests, calibration and reusable verified profiles | Planned; depends on #33 and #34 |
| #36 | Extensible first-run setup, import, entity visibility, first-light tour and detailed profile guidance | Planned; uses #33 |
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

Open work: connect capability descriptions to the wizard and full editor;
present per-bulb/aggregate support and source; review prefills, bounds and
explicit override/reset persistence; test UI and import compatibility. This
slice does not claim #33 is complete.
