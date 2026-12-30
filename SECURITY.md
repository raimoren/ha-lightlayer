# Security and privacy

LightLayer is a custom integration with administrator-level configuration access. Only use it on a trusted HA instance, and back up first. The admin editor is not intended for ordinary household users. Use normal HA light entities for dashboard controls.

Do not post exploit details, raw HA configuration, detailed diagnostics, or rename backup files in a public issue. Contact the repository maintainer (@raimoren) through a privately agreed channel. Do not post exploit details even in shared private issues. Once private vulnerability reporting is enabled, use the repository Security tab → Report a vulnerability. Until then contact the maintainer privately. Do not disclose household information or exploit details publicly.

Standard HA diagnostics are deliberately limited to counts and categories. Detailed local LightLayer reports may contain private household metadata and error details. This release has not undergone a comprehensive independent security audit.

## Entity renames and dashboards

Smart rename updates the Home Assistant entity ID of a LightLayer entity and its references in LightLayer settings. It scans YAML and accessible dashboards for the old ID. Review the reported file names, line numbers and dashboard locations, then update those references manually. Check any sources the scan could not read. Neither rename nor rollback writes to YAML or dashboards. If you roll back, reverse any manual edits yourself.

Dashboard Builder is a separate action. After confirmation it can add a view to a storage dashboard. Undo removes the generated view only if it is unchanged.

## Access and sensitive data

LightLayer uses administrator-only WebSocket endpoints for configuration and diagnostics. Ordinary household controls use HA's platform entity service permission checks. Granting control over a managed light also delegates control over its configured physical outputs; hiding an output is not an access-control mechanism. A reader of a managed light may also see underlying device IDs, relay and activity state, input timestamps, and scheduled behavior metadata in entity attributes and recorder history. Grant access only to trusted users; test restricted accounts on the real HA installation.

Recent activity in ordinary HA state attributes is minimized; raw exception details remain in the admin-only detailed logs. Previously recorded state history may still contain older attributes. Review detailed logs and full rename backups before sharing them; they are not anonymized, and arbitrary user-defined strings can contain sensitive data.

Keep older rename backups private. They may contain sensitive Home Assistant configuration. If an earlier operation changed external files or dashboards, automatic rollback is unavailable. Preserve the backup and review the recovery instructions before proceeding. Never restore an untrusted backup.

## Device configuration

MQTT actions are not cryptographically authenticated by LightLayer; protect the HA broker and device network with authentication and appropriate ACLs.

Tasmota configuration writes are administrator-only, bound to a verified native MQTT device MAC and a short-lived, single-use reviewed plan. Only specific switch modes, external detachment and the hold threshold may be written. MQTT identity is not cryptographic device authentication; use a trusted broker and ACLs. Partial device-side writes are possible and must be inspected before retrying.

See [security review](docs/SECURITY_REVIEW.md) for current behavior and the scope of earlier reviews.
