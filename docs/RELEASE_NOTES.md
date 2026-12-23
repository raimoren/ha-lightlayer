# LightLayer 1.0.1

[![Buy Me a Coffee — support LightLayer](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-FFDD00?style=for-the-badge&logo=buymeacoffee&logoColor=000000)](https://buymeacoffee.com/raimoren)

This stable update is for Home Assistant **2026.12.0 or newer**. It includes the changes from 1.0.1 RC1 and RC2. Existing LightLayer entries and settings are retained.

## New in 1.0.1: output feedback and lighting profiles

- Check managed bulb feedback after transitions and periodically. A missed terminal OFF or unexpected brightness/color is retried using the configured retry budget; unavailable bulbs are not blindly commanded. Explicit external control is respected in adopt mode. Supply relays are never cycled to repair a bulb.
- Two-step turn-on now includes the profile color temperature in the first command, together with the starting brightness. Physical power-on behavior before a bulb becomes reachable remains device-dependent.
- Test on real lights: try hybrid fade-out, rapid ON/OFF commands, mixed bulb groups, temporary unavailability and two-step turn-on with contrasting color temperatures. Check Activity and output feedback if the result differs.

## Try a wake-up on a real light

**Test behavior** still previews a draft on screen. For an enabled, saved wake-up, choose **Test on real lights…** as an administrator. Review the bulbs, brightness and color temperature before choosing **Start live test**. The test takes 10 seconds. Use **Stop test** to end it early.

Use an available, dimmable light that is off, with its power supply already on. The test leaves your alarm unchanged. Manual commands take priority. If LightLayer cannot confirm that it still controls a bulb, check the bulb yourself. Other HA automations that react to the bulb may run.

## Start a switch-off timer after an automation

In a local **When** rule, choose **Trigger automation**, then **+ Add action → Turn off after delay** or **Gradual switch-off**. Choose **In order** to start the timer after the HA call returns. Later steps can run as soon as the timer starts. To wait for the end, use the separate effects entity and its `completed` event.

## Install or update

1. Back up HA and export LightLayer settings. Keep the existing integration entry.
2. [Open LightLayer in Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=raimoren&repository=ha-lightlayer&category=integration), leave **Pre-release** off and choose Install or Update to `v1.0.1`. If needed, use **⋮ → Refresh information** and **Install another version**.
3. Restart HA and refresh your browser. For a new installation, [add the integration](https://my.home-assistant.io/redirect/config_flow_start/?domain=lightlayer).

Marketplace uses `lightlayer.zip`. For manual installation, use `lightlayer_v1.0.1_install.zip`. Each archive has its own SHA-256 checksum. Before returning to v1.0.0, remove timers added as secondary actions or restore your pre-RC backup.

Automated tests use simulated devices; individual hardware combinations still need real-device validation. Feedback is welcome on [output feedback #31](https://github.com/raimoren/ha-lightlayer/issues/31) and [first-command profile #32](https://github.com/raimoren/ha-lightlayer/issues/32). Feedback is also welcome on [wake-up testing #6](https://github.com/raimoren/ha-lightlayer/issues/6) and [timed actions #7](https://github.com/raimoren/ha-lightlayer/issues/7).

[Controls guide](https://github.com/raimoren/ha-lightlayer/blob/v1.0.1/docs/CONTROLS.md) · [Český návod](https://github.com/raimoren/ha-lightlayer/blob/v1.0.1/docs/README.cs.md)
