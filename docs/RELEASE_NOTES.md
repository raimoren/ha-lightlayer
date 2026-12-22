# LightLayer 1.0.0rc3

For Home Assistant 2026.12.0 and newer. This is a release candidate for testing.

## Try these changes

- **Wake-up after a manual switch-off.** A scheduled wake-up can now start during the occupancy hold. The alarm time is the end of the fade. Save the alarm before the fade starts. See the next start, the latest result and a ten-second on-screen preview. Manual control can still stop the effect.
- **One double press, several actions.** Control a light and call an HA automation or script together or in sequence. Optionally publish one `double_press` event from native or software recognition. You can also add a standalone button without creating a light.
- **Automation helpers.** Start or stop a behavior, cancel a timed switch-off, change home mode or apply a lighting scheme once.
- **Priorities and status.** Choose which behavior wins and optionally expose per-light status and separate completion, cancellation, skip and failure events. New event and status entities are opt-in.

Read the [controls guide](https://github.com/raimoren/ha-lightlayer/blob/v1.0.0rc3/docs/CONTROLS.md) or [český návod](https://github.com/raimoren/ha-lightlayer/blob/v1.0.0rc3/docs/README.cs.md).

## Install or update

Back up HA and export LightLayer settings first. [Open Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=raimoren&repository=ha-lightlayer&category=integration), enable prereleases and choose v1.0.0rc3. Marketplace downloads `lightlayer.zip`. For manual installation, extract `lightlayer_v1.0.0rc3_install.zip` and copy the included `custom_components/lightlayer/` folder. Restart HA and refresh your browser. Keep the existing LightLayer entry when updating.

Test one non-critical light first. Share [feedback](https://github.com/raimoren/ha-lightlayer/issues/new/choose) with your HA version, device model and the gesture or behavior you tried. Leave out household identifiers and credentials.
