# Regenerating the converter capability index

The offline index is generated from the upstream MIT-licensed zigbee-herdsman-converters package, not copied device documentation. It contains factual vendor/model identities, exact published action tokens and reviewed firmware gates. The implementation is not shipped with HA. Attribution and the upstream MIT license are included in NOTICE and the component licenses directory.

Current build: 26.143.0; 4,774 base definitions processed, zero evaluator errors, 844 model/vendor entries with advertised actions or relay-mode metadata (including branded variants); 155 entries declare relay-separation-related modes, including 115 that declare detachment or smart-bulb settings. Eight conditional definitions are examined using reviewed synthetic probes. Global exposes use the upstream dummy device API; they represent possible model actions. Three reviewed Sonoff firmware rules are checked against the actual converter just below and at their minimum firmware. Other firmware dependencies may exist and are not inferred globally.

To regenerate in a development environment with Node.js 24 and npm registry access:

```sh
npm ci --prefix tools/converter-catalog-build --ignore-scripts
node tools/generate_converter_catalog.cjs tools/converter-catalog-build
python tools/switch_catalog.py validate
```

For a version update, pin the new package version and update its lockfile in tools/converter-catalog-build, run the generator, review the index diff, verify the firmware rules against upstream, and update the regression expectations. Do not execute arbitrary third-party converters on the HA host just to enumerate capabilities. On HA, the installed Zigbee2MQTT bridge has already evaluated its converter definitions for real devices; its local action enum is preferred for advertised draft mappings. An advertised capability never becomes a learned recipe without a physical test. IKEA BILRESA E2489 and E2490 are searchable in a dedicated converter filter; Matter over Thread uses native HA events and needs physical learning.

## Adopting covered learned mappings

LightLayer compares the exact learned action subset against the bundled model and
known firmware gates. When all learned actions are covered and identity is
unambiguous, Review & updates offers **Use bundled mapping** or **Keep my recipe**.
Extra catalog actions are not added; the original firmware, mode, timing,
source transport, rule behavior and recipe identity/revision are preserved.
The adopted mapping appears under Bundled recipes, with the original learned
snapshot kept privately as a pinned fallback and physical evidence. Restore the
local recipe without changing light configuration. The learned export still
includes this snapshot. This adoption is not a new verification or a new
community recipe. If catalog coverage is lost or the recipe is relearned with
different content, the local mapping remains active and a review is shown.
Only explicit user choices change the preference.

## Light profiles

With Python 3 available, use the same locked npm installation to build both
indexes in one pass. Run these commands from the repository root.

```sh
npm ci --prefix tools/converter-catalog-build --ignore-scripts
node tools/generate_converter_catalog.cjs tools/converter-catalog-build custom_components/lightlayer/converter_catalog.json custom_components/lightlayer/light_catalog.json
python tools/switch_catalog.py validate
```

Version 26.143.0 yields 2,187 light rows from 2,095 vendor/model pairs and
250 distinct feature groups. Review the counts, fingerprints and changed
ranges before accepting a new catalog. Identical feature sets share storage.
A model can have multiple rows for endpoints or converter variants. Each
row stores vendor, model, endpoint, feature group index and a list of
[model ID, manufacturer, firmware] constraints. Unspecified fields are empty.
Dummy device exposes can omit conditional features. Catalog data is advisory.

Home Assistant remains authoritative for automatic control. The editor reads
the retained bridge/devices metadata only on opening the library for MQTT
lights with a known IEEE address. Direct matching currently requires the
default Zigbee2MQTT base topic and a recognizable discovery unique ID.
An ambiguous endpoint, missing bridge or firmware mismatch can prevent an
automatic match. Search the offline catalog to inspect other variants.
Configuration ranges describe legal settings, not measured physical limits.

A saved reference freezes the version and descriptive features in per-light
settings and travels in the standard backup. New catalog versions never
replace it automatically. User capability overrides and calibration remain
independent. No converter code runs in Home Assistant.
