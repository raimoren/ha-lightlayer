# LightLayer 1.0.0rc1 — acceptance record (updated from RC1)

Status: **release candidate; live acceptance pending.** Feature freeze: only correctness, privacy, security, accessibility, compatibility and documentation fixes until 1.0.0. The automated test suite uses mocked HA state and simulated events. It is not a substitute for testing devices. Begin with a non-critical light that has a usable physical fallback.

## Release gates

- [ ] Final candidate commit: Python 3.13/3.14, Node regression, real Chromium mocked workflows, Hassfest and package checks all green. Record run links and commit.
- [ ] Clean installation, upgrade and rollback on real HA 2026.12.0; two independent installations recommended.
- [ ] Complete the device and UI acceptance below and run a seven-day pilot without unexplained switching, lost behavior, failed reload or unsafe device setting changes.
- [ ] Review privacy and asset rights across the entire repository history, issue/PR conversations and artifacts, not just the ZIP. Confirm license, security contact and vulnerability reporting.
- [ ] Owner explicitly approves public visibility, reviewed master merge, prerelease and HACS custom install. HACS validation after visibility change must actually run (private skip does not count).
- [ ] Approve stable 1.0.0 separately after RC issues are fixed and acceptance repeated.

## Record (fill in locally)

| Item | Result |
|---|---|
| Candidate build / SHA-256 | |
| HA Core / installation type | |
| Browser / OS / viewport | |
| Switch integration / model / firmware / mode | |
| Tester (optional pseudonym), date | |
| RC issues / steps to reproduce | |

Do not include household entity names, device identifiers, tokens or detailed exports in public reports.

## Real HA test matrix

Mark each PASS / FAIL / NOT TESTED. A failed gate blocks stable publication; mark variants you do not own NOT TESTED, not PASS.

| Scenario | Expected | Result |
|---|---|---|
| Fresh installation | Discover integration; panel loads; create a light and control it; restart restores configuration | |
| Upgrade b74 / RC1 | No loss of entity IDs, channels, rules (including double click), conditions, timing, schemes, areas or assignments | |
| Alternating brightness | At 50%, step 10: successive long events produce 40%, 50%, 40%; fixed signed steps remain unchanged; verify shared and local rules | |
| Merged brightness editor | Saved step and hold rules display Adjust brightness and the correct mode; switching modes preserves rule identity and draft values; continuous mode requires a verified pair and is not offered for shared behaviors | |
| Contextual help | Technical settings show small help icons; hover/focus/tap reveals accurate descriptions with separate option headings in selector order and short paragraphs; Escape/outside click closes them, narrow viewport stays in bounds, and no configuration values change | |
| Repeating long press | Capability test detects ordered hold and release even if the last repeated hold is close to release. Alternating step direction remains constant during hold; next press reverses; another channel release does not end the hold | |
| Full-range Smart hold | From OFF starts at 1% and brightens; release pauses, next hold dims to 1% then OFF unless released. No repeated restart before release. Verify conversion from a long-press rule and custom minimum preservation | |
| Alternating Smart hold | Hold dims, release stops, next hold brightens without jumping to minimum, repeated hold events do not reverse; test at boundaries and with light off | |
| Earlier preview migration | Backup before migration, retained original on failure, no duplicate entities or output ownership | |
| Backup/restore | Preview and import; reject stale or corrupt data; verify rules, shared profiles and retained existing data | |
| Rollback/uninstall | Restore pre-upgrade HA backup and b74 package; restart; verify original controls; removal does not command relays | |
| Edge → pulse / pulse → edge | Mode drift visible; existing compatible mapping offered; review exact remap, no unrelated edits; test single and double | |
| Native vs software double | Native event acts once; software detection respects timing, no other channel interference; ordinary press still works | |
| Replace switch with double support | Retain disabled/enabled rules, conditions, timing, actions; review missing bindings; explicitly rebind; save only valid config | |
| Shared input remap | Other light's existing double behavior remains intact or save is blocked with the affected name | |
| Separate channels | Link one physical channel once; other channel remains independent; refresh available gestures | |
| Unlink | One action per control, keeps rules; saving unresolved bindings is blocked with named review; cancel preserves original | |
| Learning popup | Start, cancel, expiry, repeated start, return to configuration; only tested device is paused; normal inputs resume | |
| Search and state selection | Keyboard/mouse/mobile search; known entity state list; blank and disabled until selected; custom value as applicable | |
| Multiple IFs | ALL/ANY as configured; hallway managed-light ON condition distinct from HA entity state; unknown state fails closed; fan-out uses pre-action state | |
| Feedback loop | Own controlled output as state trigger rejected on save; same output as an IF allowed; review indirect HA automations | |
| Save interrupted / reload failure | Disconnect after confirmed save; reload completes or previous settings restored; no stale overwrite; inspect logs | |
| Relay and smart bulb variants | Test conventional relay, powered bulb, detached mode, sensor and sensor unavailable cases; verify physical fallback | |
| Power / MQTT outage | No unintended relay command or restoring dangerous states; reconnect recovers; no control guarantee while HA offline | |
| Day/evening/night and timed behaviors | Scheduled trigger, fade, presence, manual override and restart work as configured | |
| Restricted HA account | Direct admin WebSocket calls denied, household entity services respect HA permissions; inspect allowed state metadata | |
| Device configuration and rename recovery | Review explicit changes; stale plan rejected; failure/partial outcome visible; unfinished backups retained | |
| Desktop / mobile EN and CS | Panel modules load, maps use consistent labels, selectors/dialogs work; no clipped critical controls or errors | |
| HACS (after approval) | Install as custom repository, update RC to next build, verify removal and icon/metadata | |

## Recovery

Create a full HA backup and a private LightLayer export before updating. Keep the prior installer. Stop testing if a light switches unexpectedly, input learning does not release, or a relay stops responding. Restore the original wiring/control mode only through the supported vendor interface and follow [upgrade guide](UPGRADE.md). Do not edit HA storage files or reset firmware blindly. For an interrupted entity rename, keep the durable recovery record and download the appropriate private backup before any manual recovery; review native HA settings and logs. Backups and detailed reports can contain sensitive data.

## Public release

No public tag, release, merge, or visibility change is authorized by RC1 packaging. Follow [publication gates](PUBLISHING.md). 
