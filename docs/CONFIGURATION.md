# Configuration reliability

LightLayer uses schema v4. The managed-light key and controller entry ID remain stable during same-domain updates. For current installation and migration, follow [UPGRADE.md](UPGRADE.md).

## Completed

- Normal operation uses explicit When, Wake up, While and Motion & Presence behaviors. The redundant flat wake-up/alert task engines and default double/long gesture shortcuts are removed. A one-time conversion from v3 is still available; old active gesture shortcuts must be converted into explicit behaviors before migrating.
- The retired standalone scene-renaming handler is deleted. Scene activation, scene reference discovery and reviewed native HA dependency edits remain supported. Entity Manager is still restricted to generated LightLayer entities in the public UI/API.
- A common configuration write helper attempts recovery if a reload raises or returns false. If the saved options changed concurrently, the recovery refuses to overwrite the newer settings. A failed recovery is reported in HA logs and requires manual review. This is not a HA-wide transaction; reloads may interrupt active effects.
- Import can restore the sections already provided by Export configuration: managed lights, lighting schemes, shared behaviors and visibility policy. Lights are merged by stable key. The optional sections must be selected explicitly. Full-scope restore replaces the selected rule/scheme lists; partial restore preserves unrelated memberships and rejects changes that would alter a shared definition used outside the import. Visibility is controller-wide, so its restore requires full light coverage. Unknown registry-specific exceptions are omitted. The current Home Mode is not changed by import. Use a full HA backup for complete restoration.
- Configuration validation rejects invalid boolean flags, invalid time strings and direct shared-behavior state feedback into managed outputs. Non-finite device feedback cannot confirm output verification. Verification pending statuses are retired on cancellation and unload. Detailed debug configuration reports use public schema fields rather than old flat settings.

## Local verification

213 Python regression tests passed, plus seven focused Chromium workflows and the broad Chromium regression. The tests use simulated HA boundaries. No actual device commands are intentionally sent by backup import itself, but HA reload behavior and startup automations can affect physical devices. Follow TESTING.md on a noncritical installation.

## Intentionally retained / release gates

- One-time migration code, stable identity keys, and internal occupancy/runtime helpers remain. This is a targeted cleanup, not a complete rewrite or a blanket assertion that every possible code path is tested.
- The existing named lighting periods, adaptive vacancy, manual holds, physical output replacement and household card remain available. Automatic Home Mode to scheme assignment and dedicated Adaptive Lighting coordination are future enhancements, not partially enabled controls. Register the household card resource manually as described in FEATURES.md. There is no visual card configuration editor or automatic dashboard write.
- Real HA lifecycle, independent physical hardware tests, a comprehensive security review, remote CI/Marketplace validation and final attribution review remain release gates. Apache-2.0 has been selected. The package is a beta candidate, not an independently certified stable release.
