# LightLayer roadmap

**1.0.1** is stable. **1.1.0 RC11** is available for hardware feedback. See [open issues](https://github.com/raimoren/ha-lightlayer/issues) for the current queue and [release notes](RELEASE_NOTES.md) for outstanding bugs. The table tracks acceptance criteria, including work already in the preview.

| Priority | Area | Acceptance criterion |
| --- | --- | --- |
| Priority | Proposal | Acceptance criterion |
| P0 | Real HA lifecycle and hardware test matrix | Fresh install, migration, unload/reload, removal, hidden-output restore, physical gestures and supply recovery on at least two independent HA installations |
| P0 | Verify output state and bounded retry | Distinguish command accepted from observed convergence; cancel retries on new user actions; configurable cap, backoff, transition-aware grace time; never cycle power automatically |
| P0 | Explicit manual override and resume | Per-light status, hold until next switch / timeout / manual resume; manual brightness/color not overwritten; honor scene targets; no false turn-on |
| P1 | Solar and continuous lighting curve, configurable periods | Arbitrary named periods with an editable 24-hour preview, sunset offsets and smooth interpolation; migrate current Day/Evening/Night conditions safely |
| P1 | Output replacement assistant | Swap a physical bulb or relay with explicit confirmation; preserve LightLayer-generated ID; show capability differences and conflicts before commit |
| P1 | Input test assistant and compatibility catalog | Guided single/double press capture, identify pulse vs latching patterns; show measured intervals and suggested press edge without changing firmware |
| P2 | Adaptive occupancy timeout and suspend | Explicitly optional adaptive vacancy time, visible current timeout and temporary suspension; predictable behavior during manual override |
| P2 | Household Lovelace card | Non-admin read/control view using normal HA entity permissions; opt-in room grouping and countdown status; no edit or diagnostic privileges |

For hands-on checks use the [testing guide](TESTING.md). Keep a full HA backup before testing migration or visibility changes. The household card still requires manual resource registration. Avoid competing controllers on the same physical output.
