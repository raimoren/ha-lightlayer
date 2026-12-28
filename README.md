# LightLayer

<!-- ha-marketplace:exclude-start -->
**Install LightLayer** — start here if you have not installed it yet.

[![Install LightLayer via Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=raimoren&repository=ha-lightlayer&category=integration)

[Installation and setup instructions](#installation)
<!-- ha-marketplace:exclude-end -->

[![Buy Me a Coffee — support LightLayer](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-FFDD00?style=for-the-badge&logo=buymeacoffee&logoColor=000000)](https://buymeacoffee.com/raimoren)

**One managed light, one Home Assistant entity.**

[Česky — instalace a rychlý start](docs/README.cs.md).

If a wall switch controls a relay and three smart bulbs, you can give the whole fixture one name in Home Assistant. Use that light on a dashboard, set a double press to run a curtain automation and let a motion sensor turn the light on at a lower brightness at night.

**Home Assistant 2026.12.0 or later** · English and Czech · [Apache 2.0](LICENSE)

| Choose a version | What to expect |
| --- | --- |
| [1.0.1 stable](https://github.com/raimoren/ha-lightlayer/releases/tag/v1.0.1) | Leave **Pre-release** off in Marketplace. Start here for everyday use. |
| [1.1.0 RC12](https://github.com/raimoren/ha-lightlayer/releases/tag/v1.1.0rc12) | [Interactive schedule and fade charts](docs/FEATURES.md#interactive-schedule-editor-rc12). Enable **Pre-release** and select `v1.1.0rc12`. Review [known issues](docs/RELEASE_NOTES.md#known-issues) before upgrading. |

## What it does

- **Connect your hardware.** Use a conventional light on a relay, a permanently powered smart bulb or smart bulbs with a separate supply relay. Confirm the wiring yourself before linking a relay.
- **Decide what a press does.** [Combine a light command, an automation and an event](docs/CONTROLS.md) or use a switch without a light.
- **Choose how lights turn on.** Set brightness and white temperature, add motion and presence rules or preview a wake-up fade. Each bulb uses the settings it supports.
- **See what happened.** Check reported states, connections and activity history before changing a rule. Home Assistant can acknowledge a command before the bulb responds.

## Preview of 1.1.0

All screenshots below show **RC11 with simulated devices**. [Stable documentation](https://github.com/raimoren/ha-lightlayer/tree/v1.0.1/docs) follows the 1.0.1 interface.

![LightLayer Overview with six lights grouped into Kitchen and Living room](docs/screenshots/overview-dark.webp)

[Light theme](docs/screenshots/overview.webp) · [Mobile, light](docs/screenshots/overview-mobile.webp) · [Mobile, dark](docs/screenshots/overview-dark-mobile.webp) · [Household Lovelace card](docs/screenshots/household-card.webp)

| In the panel | What you can do |
| --- | --- |
| [Setup guide](docs/USER_GUIDE.md#first-run-in-110) | Import a backup or start from a room preset. Customize time, sun, illuminance or weekday schedules. |
| [Lights](docs/OVERVIEW.md#lights-list) | Drag the filling bulb to change brightness. Use the power switch beside it for on and off. |
| [Device Library](docs/CONTROLS.md#device-support-and-timing) | Compare built-in and learned mappings for lights, switches and relays. Select actual devices in the light editor. |
| [Scenes](docs/CONTROLS.md#scenes-and-automation) | Let a projector activate Cinema, select rooms or lights and drag scenes into priority order. |
| [Diagnostics](docs/CONTROLS.md#light-diagnostics) | Compare input, command and feedback timing. Run guided checks on a saved light. |

![Lights list showing brightness, a relay output and a blue bulb](docs/screenshots/lights.webp)

LightLayer runs locally without a separate account. It cannot verify physical wiring. Review [security limitations](docs/SECURITY_REVIEW.md) before changing entity references or device settings.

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

**Using RC12?** Start with [the setup guide](docs/USER_GUIDE.md#first-run-in-110) to import settings or prepare the first scheme. If you skip it, reopen **Settings → Setup guide**.

1. Select **+ New light** in Overview or **+ Add light** in Lights to launch the setup wizard. Enter a familiar name and room, then choose the bulbs and/or relay outputs. The wizard guides you through optional physical inputs, lighting scheme, extra behaviors, and final review. Use **Open full editor** at any point for advanced options.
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

[Join the Home Assistant Community discussion](https://community.home-assistant.io/t/lightlayer-centralized-lighting-management-for-home-assistant/1040406) to share your setup or ask a question.

[Report a bug or request a feature](https://github.com/raimoren/ha-lightlayer/issues/new/choose) using GitHub’s issue forms. Include HA/LightLayer versions, a hardware model, wiring type, input kind, expected versus actual behavior and the privacy-minimized HA diagnostic report. Use the private channel agreed with a maintainer if more detailed logs are necessary. See [SECURITY.md](SECURITY.md) for security issues.

See the [roadmap](docs/ROADMAP.md) and [contribution guide](CONTRIBUTING.md).

### Voluntary support

[☕ Buy Me a Coffee](https://buymeacoffee.com/raimoren) — support future development, testing, documentation and maintenance. LightLayer's Apache-2.0 license does not depend on financial contributions. Support is entirely optional and does not buy early access or guaranteed technical support. Financial contributions are received through the maintainer's Czech-registered s.r.o.

## License

LightLayer is licensed under the [Apache License 2.0](LICENSE) (`Apache-2.0`). See [NOTICE](NOTICE) and [licensing and third-party software](docs/LICENSING.md).

Release candidates and stable releases have separate validation and publication requirements; see [PUBLISHING.md](docs/PUBLISHING.md).

## Languages

English and Czech are available. The panel and household card follow the HA user language. For additional languages see [Translation guide](docs/TRANSLATIONS.md). Technical logs remain unchanged.
