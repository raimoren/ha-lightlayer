# Configuration reliability

LightLayer uses schema v4. The managed-light key and controller entry ID remain stable during same-domain updates. For current installation and migration, follow [UPGRADE.md](UPGRADE.md).

## Completed

- Normal operation uses explicit When, Wake up, While and Motion & Presence behaviors. The redundant flat wake-up/alert task engines and default double/long gesture shortcuts are removed. A one-time conversion from v3 is still available; old active gesture shortcuts must be converted into explicit behaviors before migrating.
- The retired standalone scene-renaming handler is deleted. Scene activation, scene reference discovery and reviewed native HA dependency edits remain supported. Entity Manager is still restricted to generated LightLayer entities in the public UI/API.
- A common configuration write helper attempts recovery if a reload raises or returns false. If the saved options changed concurrently, the recovery refuses to overwrite the newer settings. A failed recovery is reported in HA logs and requires manual review. This is not a HA-wide transaction; reloads may interrupt active effects.
- **Import selected** merges lights by stable key and supports earlier schema-v4 files. Shared definitions used by unselected lights are protected. **Full restore** requires a complete controller backup. It also restores Home mode, scenes, setup progress and visibility. It does not recreate HA devices, external automations or running effects. [Restore scope](CONTROLS.md#full-restore-or-selective-import)
- Configuration validation rejects invalid boolean flags, invalid time strings and direct shared-behavior state feedback into managed outputs. Non-finite device feedback cannot confirm output verification. Verification pending statuses are retired on cancellation and unload. Detailed debug configuration reports use public schema fields rather than old flat settings.

## Local verification

See [current regression results](https://github.com/raimoren/ha-lightlayer/actions/workflows/test.yml). The tests use simulated HA boundaries. No actual device commands are intentionally sent by backup import itself, but HA reload behavior and startup automations can affect physical devices. Follow TESTING.md on a noncritical installation.

## Intentionally retained / release gates

- One-time migration code, stable identity keys, and internal occupancy/runtime helpers remain. This is a targeted cleanup, not a complete rewrite or a blanket assertion that every possible code path is tested.
- The existing named lighting periods, adaptive vacancy, manual holds, physical output replacement and household card remain available. Automatic Home Mode to scheme assignment and dedicated Adaptive Lighting coordination are future enhancements, not partially enabled controls. Register the household card resource manually as described in FEATURES.md. There is no visual card configuration editor or automatic dashboard write.
- Automated checks use simulated devices. Follow [the testing checklist](TESTING.md) to verify setup, reloads and physical controls on your own hardware. See the [security review](SECURITY_REVIEW.md) for its scope and limitations.
