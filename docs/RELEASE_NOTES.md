# LightLayer 1.0.0rc2 — Marketplace validation

This second public release candidate fixes the remaining Marketplace validation warnings. LightLayer remains a prerelease, not a stable 1.0.0 release.

## Changes

- Declare the Home Assistant lighting systems integration category in the manifest and require it in the public package check.
- Upgrade GitHub Actions to Node.js 24-compatible versions across the Marketplace, Hassfest, regression and publication workflows.
- Update the version consistently in integration metadata, the frontend module cache keys, and documentation.

There are no changes to light control behavior, saved configuration or migration requirements. See the [RC1 release notes](https://github.com/raimoren/ha-lightlayer/releases/tag/v1.0.0rc1) for the initial feature set.

## Installing or updating

Declared minimum target: Home Assistant 2026.12.0. Existing RC1 users can update through the HACS custom repository with prereleases enabled. Back up Home Assistant and export LightLayer settings before updating; restart Home Assistant and refresh the browser afterwards. Retain the existing integration entry and configuration.

Report problems through [GitHub Issues](https://github.com/raimoren/ha-lightlayer/issues/new/choose). See the [upgrade instructions](https://github.com/raimoren/ha-lightlayer/blob/master/docs/UPGRADE.md) for manual installation and rollback guidance. Hardware-specific behavior still requires real-device testing.
