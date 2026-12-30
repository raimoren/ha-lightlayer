# LightLayer security review

## Current behavior

LightLayer runs inside Home Assistant with the privileges of that process. Its administrator tools can change LightLayer settings and entity registry metadata. Hiding an entity does not restrict access to it.

**Smart rename** changes the ID of a LightLayer entity and updates references in LightLayer settings. The dependency scan reads YAML and accessible dashboards. It reports file names, line numbers and dashboard locations where available. Check unreadable sources separately and edit external references yourself. Rename and rollback both leave YAML and dashboards unchanged. If you roll back, also reverse any manual edits. Automatic rollback is unavailable for older operations that changed external files or dashboards.

**Dashboard Builder** can add a view to a storage dashboard after confirmation. Undo checks that the generated view is unchanged. Reordered object keys are harmless, but changes to values or card order prevent removal.

See [Security and privacy](../SECURITY.md) for reporting guidance and [Controls](CONTROLS.md) for instructions.

## Historical reviews

The notes below describe earlier 1.0.0 prereleases. They record the checks and open questions at the time, including safeguards for an older file editor that has since been removed. The test results apply only to those builds.

### Beta 4 local security review

**Version:** 1.0.0b4 (reviewed against the 1.0.0b3 source archive)

**Status:** targeted source review and local regression testing, not an independent penetration test or security certification. The dedicated external security scanner was unavailable in this environment. No live HA instance, broker, external account, or real device was tested. No attack against a deployed system was performed.

#### Threat model and trust boundaries

LightLayer is installed as Python code inside the Home Assistant process. It necessarily inherits that process's privileges. The review covered administrator access to rules, registry metadata and the former native file editor. Managed lights intentionally delegate control over their selected physical outputs to users permitted to control the generated light. Hidden output entities are not disabled or protected by an access-control boundary. A compromised HA administrator, HA host, MQTT broker, or device that can publish authorized events is outside LightLayer's ability to fully contain.

#### Findings and changes

| Area | Beta 3 observation | Beta 4 change / residual risk |
|---|---|---|
| Diagnostic information exposure | Ordinary HA light attributes contained detailed recent activity, raw exception/traceback fields, gesture source signatures and verification errors. Read access to a managed entity could expose operational details. | Published activity is now an allowlisted status summary; exceptions remain in administrator-only activity/debug APIs. Public verification data omits raw failure reasons. Gesture summaries omit source signatures. The journal requests private, atomic HA storage. Previously recorded state history can still retain earlier details. |
| Entity ownership | The WebSocket preview already checked LightLayer ownership, but internal rename and rollback operations did not consistently enforce the same restriction. | Check ownership inside the manager and recheck before registry mutation, including rollback. External entity operations are refused. User-bound preview tokens are not consumed by another user's failed request. This is defense in depth, not a demonstrated non-admin authorization bypass. |
| Sensitive filesystem scope | YAML dependency discovery accepted configured includes and dashboards; existing path/size checks did not uniformly exclude sensitive filenames or hard links. | Apply a common path allowlist and exclusions to reads, discovery and writes, reject symlinks/hard links, bound actual file reads, and make the main configuration read-only. Name-only renames avoid scanning native files. Unconventional paths and sensitive content in otherwise legitimate automation YAML require care; these checks are not a general filesystem sandbox or a guarantee against hostile concurrent local filesystem mutation. |
| Malformed MQTT messages | Action and device metadata parsing did not explicitly bound payload size or handle excessive JSON nesting. | Bound action messages to 65,536 string/byte units and bridge metadata to 4,194,304 units before decoding, reject deeply nested or malformed JSON and inappropriate discovered topics. No arbitrary service names are derived from raw messages. MQTT authentication and publisher ACLs remain essential. |
| Configuration validation | Unknown physical-input and per-output fields could be retained; some identifier checks only verified a prefix. | Validate output/entity identifiers, bound action discriminators, and retain only supported source/tuning fields when saving or importing. Arbitrary labels and intentionally configured event values remain user-supplied data. Never import an untrusted backup. |
| Interrupted rename transaction | Request cancellation during an approved multi-file rename could interrupt the operation. | Use a tracked, shielded task for apply/rollback. The operation retains its lock and completes after a browser request is cancelled; the existing durable history is written before file changes. HA shutdown, power loss, and conflicts with external editors remain recovery cases. This does not make all HA configuration operations atomic. |
| Frontend injection | The editor and household card render dynamic content with template literals. | Tested representative hostile HTML in the overview, activity history and household card, including a rejected service call. The text was escaped in the tested views. This is not exhaustive XSS coverage. |
| CI credentials | The checkout steps used the default credential persistence setting. | Disable checkout credential persistence. Workflow permissions remain read-only for contents. Dependency and action supply-chain auditing is still required. |

#### Verified baseline controls

- The source registers the sidebar panel as administrator-only and decorates every registered configuration WebSocket command with `websocket_api.require_admin`. This was checked by an AST-based test; the real WebSocket authorization behavior has not been exercised on an HA server.
- The household card invokes normal HA light services and two LightLayer platform entity services (resume scheme and cancel timed OFF). The platform entity service registration delegates entity permission enforcement to HA. LightLayer's own administrative API is not used by that card. Real tests with restricted HA accounts are still required.
- The normal HA diagnostics export returns counts and fixed enumerations. Full Activity history, detailed debug reports and rename backups are sensitive even when no credentials are intentionally collected. Do not publish these artifacts.
- Existing generated-output loop guards, typed rules, limited retries, reviewed file selections, stale-plan checks and rollback validation remain in place.

#### Local verification

- 224 Python tests passed, including ownership changes, sensitive path and link exclusion, MQTT bounds, typed input validation, minimized state attributes and disconnect behavior.
- Nine Chromium workflows passed (eight existing workflows plus the new representative hostile-text regression).
- Python compilation, JavaScript syntax and package validation passed.
- Schema-v4 settings and gradual OFF rules are covered by regression fixtures; no household configuration or detailed logs are part of the distributable package.

#### Release gates still outstanding

1. On a disposable real HA installation, exercise every configuration endpoint with an ordinary non-admin account, including direct WebSocket requests; verify read and write rejection and check the household entity services against HA control permissions.
2. Test install/reload/uninstall and cancellation/shutdown while a rename or configuration import is in progress. Inspect backups and recovery with a failed reload and a concurrent external configuration edit.
3. Run an independent source and dependency/supply-chain review, including the actual GitHub workflow and pinned release dependencies. Test remaining frontend rendering paths for injection.
4. Test physical-device control with authenticated MQTT, deliberately invalid/retained messages, state mismatches and manual interruption. Confirm safe relay behavior with real hardware.
5. Confirm final attribution and the private vulnerability reporting channel before publication; Apache-2.0 has been selected. Do not expose the beta HA instance to untrusted users or publish detailed diagnostic data.

The review does not certify LightLayer as secure, establish the absence of vulnerabilities, or replace a real HA authorization test. Keep it a beta candidate until those checks pass.


### b28 release preparation scope

The historical beta 4 review above is not a full review of subsequent changes. The b28 simulated regressions also cover administrative registration, input test isolation, configuration validation, recipe mapping provenance and opt-in compatible updates. The automatic mapping path rechecks configuration and device/firmware compatibility, does not update during an active physical input test, and retains rollback on reload failure. A fresh live HA authorization test (including a restricted account), real-device acceptance, independent review of the later changes, and repository history/privacy review remain required before public distribution. Never publish personal HA backups, private diagnostic exports, or unreviewed learned profiles.


### RC1 targeted local review

Two separate static and regression reviewers examined b74 configuration, input routing, privilege boundaries and installation contents. Findings addressed for RC1: shared-source claims affecting another zone's explicit input rules; direct self-output triggers on configuration writes; browser-disconnect-safe options reloads; prevention of evicting unfinished rename recovery backups. Indirect HA automation/group feedback loops, pre-existing invalid saved rules, device writes interrupted by shutdown, live restricted-account authorization, external asset rights and repository history remain acceptance/review items. MQTT physical testing and comprehensive independent penetration/dependency review have not been performed. All registered configuration WebSocket handlers were checked for admin decorators; native diagnostics and representative escaping are regression tested.
