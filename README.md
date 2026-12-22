# LightLayer

**One managed light, one Home Assistant entity.**

[Česky — instalace a rychlý start](docs/README.cs.md).

Combine smart bulbs, relays, switches and sensors into a consistent lighting control layer, configured from a single sidebar panel. Use generated `light.*` entities in your dashboards and automations instead of maintaining separate device-control automations for each physical light.

> **Release candidate — 1.0.0rc3.** [Read the RC3 release notes](https://github.com/raimoren/ha-lightlayer/releases/tag/v1.0.0rc3). Experimental custom integration, not an official Home Assistant component. Back up HA and begin with one non-critical light. Minimum declared compatibility target: HA 2026.12.0. Earlier versions and different hardware combinations have not been independently validated.


LightLayer includes Motion & Presence controls and administrator-only configuration APIs. See the [security review](docs/SECURITY_REVIEW.md) and [security policy](SECURITY.md) for verified scope and remaining release gates.

![First light setup — simulated Home Assistant data](docs/screenshots/first-run.webp)

## What it does

- A single double press can control the light, run an HA script or automation, and publish an event. [Set up a control with or without a light](docs/CONTROLS.md).
- Preview a wake-up, check its next scheduled start and choose which effect takes priority. Optional status and effect entities let HA automations react when a wake-up finishes.

- Direct control from the LightLayer overview: ON/OFF, supported brightness, native HA more-info and live status, without opening the configuration editor. A separate area-grouped Lights list adds compact controls and selected-light bulk ON/OFF, enable/disable and removal. Communication status and recent summaries are available from the dot next to power controls.

- Managed HA lights: one or more smart bulbs, a conventional relay-controlled light, or smart bulbs with a dedicated power relay.
- Central lighting schemes: three simple periods or up to 24 named periods with weekday selection, clock/solar starts, and optional smooth interpolation. Individual lights can use custom settings.
- Behaviors: When, Wake up, While, Motion & Presence; native or software double taps; cancellable delayed or gradual switch-off.
- Physical input learning for HA entity state changes, events, MQTT device triggers and Zigbee2MQTT action topics. Momentary inputs can ignore the release edge. Guided single/double-tap learning stores verified, integration-specific recipes locally. Native Matter multi-press, hold/release and wheel roles can be learned when HA exposes the corresponding events; actual BILRESA hardware acceptance is pending. Optional smart hold dimming requires observed hold and release support. The Switch library supports reusable presets, manual entries and reviewed community recipes. Link verified recipes to physical inputs with review, automatic compatible updates, or custom mapping policies. A separate Zigbee2MQTT capability index lists advertised actions and relay separation modes; capabilities are not hardware verification.
- Power recovery for explicitly linked relays and observed state synchronization with the physical devices. Capability-aware transition previews and per-output overrides.
- Optional verification of reported terminal output state with bounded retries, independent manual brightness/color holds, and explicit scheme resume.
- Reviewed physical output replacement, input timing calibration, adaptive vacancy delay, and an opt-in household Lovelace card.
- Live overview, connection map, activity history, configuration validation, configuration backups and diagnostics. Import preview distinguishes new, updated and unchanged lights. HA Area assignment is synchronized with the generated entity.
- Generated entity renaming and reviewed dependency updates. Optional device visibility management.

LightLayer does not require a separate cloud account. It does not flash relay firmware or discover physical power wiring automatically. Supported device settings can be changed only through an explicitly reviewed setup. A command acknowledged by HA does not prove that the device acted.



![LightLayer lighting overview — English, simulated Home Assistant data](docs/screenshots/overview.webp)

[Dark theme](docs/screenshots/overview-dark.webp) · [Mobile (light)](docs/screenshots/overview-mobile.webp) · [Mobile (dark)](docs/screenshots/overview-dark-mobile.webp) · [Household Lovelace card](docs/screenshots/household-card.webp)

## Installation

### Home Assistant Marketplace

[![Open LightLayer in Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=raimoren&repository=ha-lightlayer&category=integration)

1. Back up Home Assistant. Before updating, export your LightLayer configuration too.
2. Open LightLayer with the button above. If prompted, add `raimoren/ha-lightlayer` as a custom **Integration** repository.
3. Select **Install** or **Update**, restart Home Assistant and refresh your browser. Until the first stable release, the default install uses the RC3 code from `master` and may show a short commit ID. If an earlier update failed with a 404 for `master/lightlayer.zip`, open the repository menu and choose **Refresh information** before retrying.
4. For a new installation, add LightLayer under **Settings → Devices & services → Add integration** or use this button after the restart. For updates, keep your current integration entry.

[![Set up LightLayer in Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=lightlayer)

Open LightLayer in the sidebar as an administrator. A new controller starts empty. See [gestures, actions and priorities](docs/CONTROLS.md).

If **Read release announcement** opens a 404 for a short commit ID, use the [RC3 release notes](https://github.com/raimoren/ha-lightlayer/releases/tag/v1.0.0rc3). The update dialog can mistake the commit ID for a release tag.

**Choosing a version.** Use the repository menu in Marketplace to select a published release. RC3 is a prerelease. Once a stable version is available, leave **Pre-release** off to stay on stable releases. The `develop` branch is for ongoing work. Back up before changing versions and retain the previous configuration for rollback.

### Manual installation

Download [lightlayer_v1.0.0rc3_install.zip](https://github.com/raimoren/ha-lightlayer/releases/download/v1.0.0rc3/lightlayer_v1.0.0rc3_install.zip) from [GitHub Releases](https://github.com/raimoren/ha-lightlayer/releases/tag/v1.0.0rc3). Extract it and copy only `custom_components/lightlayer/` into your HA configuration directory under `custom_components/`. Restart HA and follow step 4 above. Each package has a matching SHA-256 checksum.

The tagged RC3 release uses the separate `lightlayer.zip` asset. GitHub counts asset downloads, including updates and retries. Installations from the `master` archive are excluded. The integration sends no installation telemetry. See the [build instructions](docs/PUBLISHING.md#local-build).

**Existing private-preview installations:** follow the [migration guide](docs/UPGRADE.md) before installation. Do not run two controllers over the same physical outputs. Future updates using the LightLayer domain retain the existing configuration entry.

## Configure your first light

1. Select **Add light** to launch the setup wizard. Enter a familiar name and room, then choose the bulbs and/or relay outputs. The wizard guides you through optional physical inputs, lighting scheme, extra behaviors, and final review. Use **Open full editor** at any point for advanced options.
2. Select the real HA light/relay outputs. Never link an unrelated relay or a generated LightLayer light as an output. If a relay physically supplies a bulb, explicitly link it and verify its wiring. Configure detached/smart-bulb mode on the device itself if applicable.
3. Choose a central scheme or Custom. For the first test use the normal default switch behavior, and optionally link a physical input. For a momentary binary sensor, select the press edge (ON or OFF), not both edges.
4. Save. Test the generated HA entity with ON and OFF, then test the input. Disable conflicting control automations explicitly; LightLayer does not disable other automations for you. Only then consider hiding physical outputs.


![Lighting scheme editor — simulated Home Assistant data](docs/screenshots/lighting-schemes.webp)

See [the overview guide](docs/OVERVIEW.md) for dashboard controls and layout, and [the household card guide](docs/FEATURES.md) for Lovelace setup and configuration options. See the [user guide](docs/USER_GUIDE.md) for a one-minute bedtime fade, presence, relay supply and troubleshooting. Use [the testing checklist](docs/TESTING.md) before relying on LightLayer across your home.

## Existing installations

LightLayer uses schema v4 configuration exports. For existing preview installs, the [migration guide](docs/UPGRADE.md) explains how to preserve settings, review entity references, update dashboard resources and roll back safely.

## Safety, privacy and limitations

- The editor and its configuration-changing WebSocket commands require HA administrator permissions. Ordinary HA light controls retain normal HA permissions.
- Direct generated LightLayer entities cannot be physical outputs, including on configuration import and startup. Indirect loops through groups or external automations still require review.
- Native configuration dependency edits are experimental and unchecked by default. Review the plan, make a full HA backup and select only the files you want to modify. Native YAML/dashboard changes are not a single HA transaction. Unsupported templates/cards/integration-specific references require manual review.
- Hiding an entity is not a security boundary or the same as disabling it. Existing references may continue working.
- Never use LightLayer for safety-critical or emergency lighting. Do not rely on software to restore a relay that physically cannot be controlled. No automatic power cycling of disconnected devices is implemented.
- Standard HA diagnostics contain counts and fixed categories, not names or device IDs. The detailed LightLayer debug export includes names, IDs, timings, rules and possibly private error details. Review it before sharing; do not attach full configuration exports or rename backups to public issues.
- HA and actual device reports can be delayed or inaccurate. Hardware and real HA integration testing are still required.

## Support and contributions

[Report a bug or request a feature](https://github.com/raimoren/ha-lightlayer/issues/new/choose) using GitHub’s issue forms. Include HA/LightLayer versions, a hardware model, wiring type, input kind, expected versus actual behavior and the privacy-minimized HA diagnostic report. Use the private channel agreed with a maintainer if more detailed logs are necessary. See [SECURITY.md](SECURITY.md) for security issues.

See the [roadmap](docs/ROADMAP.md) and [contribution guide](CONTRIBUTING.md).

### Voluntary support

[☕ Buy Me a Coffee](https://buymeacoffee.com/raimoren) — support future development, testing, documentation and maintenance. LightLayer's Apache-2.0 license does not depend on financial contributions. Support is entirely optional and does not buy early access or guaranteed technical support. Financial contributions are received through the maintainer's Czech-registered s.r.o.

## License

LightLayer is licensed under the [Apache License 2.0](LICENSE) (`Apache-2.0`). See [NOTICE](NOTICE) and [licensing and third-party software](docs/LICENSING.md).

Release candidates and stable releases have separate validation and publication requirements; see [PUBLISHING.md](docs/PUBLISHING.md).

## Languages

English and Czech are available. The panel and household card follow the HA user language. For additional languages see [Translation guide](docs/TRANSLATIONS.md). Technical logs remain unchanged.
