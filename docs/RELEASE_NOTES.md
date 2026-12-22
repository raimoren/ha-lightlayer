# LightLayer 1.0.0

This is the first stable release of LightLayer for **Home Assistant 2026.12.0 or newer**. It brings smart bulbs, detached relays, switches and sensors into one panel. You can use the resulting light entities in Home Assistant dashboards and automations.

> **Upgrading from `master`?** Marketplace may show a numeric commit like `8231541` as up to date. Back up Home Assistant and [open LightLayer in Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=raimoren&repository=ha-lightlayer&category=integration). On the repository page, choose **⋮ → Install another version**. Leave **Pre-release** off and check that `v1.0.0` is already selected. Choose **Update**, restart Home Assistant and keep your existing integration entry.

- Assign single, double and long presses. One double press can control a light and also run an automation or publish a gesture event.
- Set brightness and color temperature for different times of day. Use motion, presence and other conditions to decide when lights turn on.
- Preview a wake-up fade, see when it will start and check its most recent result. Manual control can interrupt a running fade.
- Check which switches, sensors and outputs are connected on the map.

## Install or update

1. Back up Home Assistant. If you already use LightLayer, export your settings and keep your integration entry. The lighting behavior and configuration format are unchanged from RC3.
2. [Open LightLayer in Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=raimoren&repository=ha-lightlayer&category=integration). Add it as a custom integration repository if prompted. Leave **Pre-release** off and choose **Install** or **Update**. If the **latest** version still shows a commit ID, use **Refresh information** in the repository menu.
3. Restart Home Assistant and refresh your browser. For a new installation, [add the LightLayer integration](https://my.home-assistant.io/redirect/config_flow_start/?domain=lightlayer).

Marketplace uses `lightlayer.zip`. For manual installation, extract `lightlayer_v1.0.0_install.zip` and copy the included `custom_components/lightlayer/` folder. Each ZIP has its own SHA-256 checksum. If your installation still uses the private preview domain `smart_light_controller`, follow the [migration guide](https://github.com/raimoren/ha-lightlayer/blob/v1.0.0/docs/UPGRADE.md) first.

[Controls guide](https://github.com/raimoren/ha-lightlayer/blob/v1.0.0/docs/CONTROLS.md) · [Český návod](https://github.com/raimoren/ha-lightlayer/blob/v1.0.0/docs/README.cs.md) · [Report a problem](https://github.com/raimoren/ha-lightlayer/issues/new/choose)
