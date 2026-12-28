# LightLayer

<!-- ha-marketplace:exclude-start -->
**Install LightLayer** — start here if you have not installed it yet.

[![Install LightLayer via Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=raimoren&repository=ha-lightlayer&category=integration)

[Installation and setup instructions](#installation)
<!-- ha-marketplace:exclude-end -->

[![Buy Me a Coffee — support LightLayer](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-FFDD00?style=for-the-badge&logo=buymeacoffee&logoColor=000000)](https://buymeacoffee.com/raimoren)

**One managed light, one Home Assistant entity.**

[Česky — instalace a rychlý start](docs/README.cs.md).

Combine smart bulbs, relays, switches and sensors into a consistent lighting control layer, configured from a single sidebar panel. Use generated `light.*` entities in your dashboards and automations instead of maintaining separate device-control automations for each physical light.

> **[LightLayer 1.0.1](https://github.com/raimoren/ha-lightlayer/releases/tag/v1.0.1) is the latest stable release.** This community integration requires Home Assistant 2026.12.0 or later. Back up HA and start with one non-critical light. Hardware combinations vary, so test your own setup before adding more lights.

**1.1.0 RC10** is available as a [prerelease](https://github.com/raimoren/ha-lightlayer/releases/tag/v1.1.0rc10).


LightLayer includes Motion & Presence controls and administrator-only configuration APIs. See the [security review](docs/SECURITY_REVIEW.md) and [security policy](SECURITY.md) for the scope of testing and known limitations.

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

<!-- ha-marketplace:exclude-start -->
### 1. Install through Home Assistant Marketplace

1. Back up Home Assistant. Before updating, export your LightLayer configuration too.
2. Use the install button at the top of this page to open the repository in your Home Assistant. If asked, confirm adding `raimoren/ha-lightlayer` as a custom **Integration** repository. You do not need to wait for inclusion in the default catalog. If the link does not work, open **Settings → Marketplace → Add from link**, paste `https://github.com/raimoren/ha-lightlayer`, and select **Integration** if prompted.
3. Open the LightLayer repository page, leave **Pre-release** off to install the stable release, and select **Install** (or **Update** for an existing installation).
<!-- ha-marketplace:exclude-end -->

### 2. Restart and configure LightLayer

After the installation or update finishes, **restart Home Assistant** and refresh your browser.

For a new installation only, go to **Settings → Devices & services → Add integration → LightLayer**, or use [Configure LightLayer (after installation and restart)](https://my.home-assistant.io/redirect/config_flow_start/?domain=lightlayer). This configuration link does not download the integration and will show an error if LightLayer is not installed yet. For updates, keep your existing integration entry.

Open LightLayer in the sidebar as an administrator. A new controller starts empty. See [gestures, actions and priorities](docs/CONTROLS.md).

### Updating an existing installation

> **Does Marketplace say an older `master` build is up to date?** If the installed version is a number like `8231541`, back up Home Assistant and [open LightLayer in Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=raimoren&repository=ha-lightlayer&category=integration). On the repository page, choose **⋮ → Install another version**. Leave **Pre-release** off and check that `v1.0.0` or a newer stable release is already selected. Choose **Update**, restart Home Assistant and keep your existing integration entry.

If the latest version still shows a short commit ID or you see a 404, choose **Refresh information** in the Marketplace repository menu. See the [upgrade guide](docs/UPGRADE.md).

**New in 1.0.1.** Try the [live wake-up test](docs/USER_GUIDE.md#test-a-saved-wake-up-on-real-lights), [timed switch-off after an HA action](docs/CONTROLS.md#start-a-timer-after-an-ha-action), improved bulb feedback and first-command lighting profiles. See the [upgrade and rollback guide](docs/UPGRADE.md).

### Manual installation

Download [lightlayer_v1.0.1_install.zip](https://github.com/raimoren/ha-lightlayer/releases/download/v1.0.1/lightlayer_v1.0.1_install.zip) and verify its [SHA-256 checksum](https://github.com/raimoren/ha-lightlayer/releases/download/v1.0.1/lightlayer_v1.0.1_install.zip.sha256). Extract the archive and copy only `custom_components/lightlayer/` into your HA configuration directory under `custom_components/`. Restart HA and follow the configuration step above.

Marketplace downloads the separate `lightlayer.zip` package automatically. GitHub counts downloads of each release asset, including updates and retries. The integration sends no installation telemetry. See the [build instructions](docs/PUBLISHING.md#local-build).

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
