# Roadmap — after the first beta

RC1 is feature-frozen: prioritize regression fixes, safe configuration migration and live acceptance. Defer feature expansion until stable 1.0.0. See [RC1 acceptance](RC1_ACCEPTANCE.md).

Most features below are implemented, with scope documented in [FEATURES.md](FEATURES.md); all live-HA and physical acceptance criteria remain unverified. No competitor code is incorporated. LightLayer should remain a managed-light abstraction rather than a collection of unrelated HA tools.

| Priority | Proposal | Inspiration / rationale | Acceptance criterion |
|---|---|---|---|
| P0 | Real HA lifecycle and hardware test matrix | All projects; reliability before expansion | Fresh install, migration, unload/reload, removal, hidden-output restore, physical gestures and supply recovery on at least two independent HA installations |
| P0 | Verify output state and bounded retry | [HA Light Controller](https://github.com/L3DigitalNet/ha-light-controller) verifies reported values with tolerances and retries | Distinguish command accepted from observed convergence; cancel retries on new user actions; configurable cap, backoff, transition-aware grace time; never cycle power automatically |
| P0 | Explicit manual override and resume | [Adaptive Lighting](https://github.com/basnijholt/adaptive-lighting) separates manual control from adaptation | Per-light status, hold until next switch / timeout / manual resume; manual brightness/color not overwritten; honor scene targets; no false turn-on |
| P1 | Solar and continuous lighting curve, configurable periods | [Adaptive Lighting](https://github.com/basnijholt/adaptive-lighting) and [FLARE](https://github.com/danrspencer/flare) | Arbitrary named periods with an editable 24-hour preview, sunset offsets and smooth interpolation; migrate current Day/Evening/Night conditions safely |
| P1 | Output replacement assistant | [Lighting Manager](https://github.com/hsolgaard/lighting-manager) addresses replacing bulbs while keeping references | Swap a physical bulb or relay with explicit confirmation; preserve LightLayer-generated ID; show capability differences and conflicts before commit |
| P1 | Input test assistant and compatibility catalog | Existing input learner and gesture debugging | Guided single/double press capture, identify pulse vs latching patterns; show measured intervals and suggested press edge without changing firmware |
| P2 | Adaptive occupancy timeout and suspend | [Light Manager](https://github.com/dvbit/lightmanager) | Explicitly optional adaptive vacancy time, visible current timeout and temporary suspension; predictable behavior during manual override |
| P2 | Household Lovelace card | [Lighting Manager](https://github.com/hsolgaard/lighting-manager) | Non-admin read/control view using normal HA entity permissions; opt-in room grouping and countdown status; no edit or diagnostic privileges |

Avoid automatic relay factory reset/power cycling, broad HA administration, paid feature gating, and adding multiple incompatible control engines. Investigate coexistence with Adaptive Lighting; two active controllers must not silently overwrite each other. First milestone: independent testers and reliable switching, not feature parity.

## Remaining before stable release

- [ ] **P0 · [Restore Marketplace ZIP downloads for 1.0.0](https://github.com/raimoren/ha-lightlayer/issues/16).** Restore `"zip_release": true` and `"filename": "lightlayer.zip"` in `hacs.json`, remove the temporary RC3 validation exception and follow the [stable release checklist](PUBLISHING.md#stable-100-marketplace-checklist).

Real HA lifecycle and independent hardware tests, dedicated Adaptive Lighting coexistence validation (no coordination API implemented), source security review, remote CI and Marketplace validation, final attribution review (Apache-2.0 selected). Further schedule work: per-home-mode scheme selection and more flexible behavior conditions. Household card setup remains manual. Input calibration reports timing rather than running a staged hardware test wizard.
