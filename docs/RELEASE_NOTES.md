## LightLayer 1.1.1 RC1

### Lighting schemes

- Place points at sunrise, sunset, a fixed offset or a percentage of daylight. Preview a date in the Home Assistant time zone and see where points coincide or change order.
- Set winter and summer brightness and white temperature on one timeline. Choose a season manually or blend values automatically by day length.
- Preview brightness, white tones and fades under the curves. Enable color control to set RGB values at individual points.
- Adjust brightness toward a target in lux while lights are on. Set brightness limits, a deadband and the maximum age of sensor readings.

### Scenes

- Start from twelve editable presets, review substitutions for individual bulbs and capture selected lights.
- Favorite and activate Home Assistant scenes, including Hue scenes exposed to HA. Copy available settings for managed outputs into an independent scene.
- Activate, stop or toggle individual LightLayer scenes from HA. Persistent scenes can expose a switch with active, waiting and idle status.
- Manually stopped scenes stay stopped across trigger outages. Automatic held scenes can resume after a restart without repeating start actions.
- Full restores now map missing rooms used only in scene scopes or favorites.

### Known issues

- A light may stay on if the room becomes vacant during a manual override or occupancy pause (#116), or if a presence sensor recovers directly to vacant after an outage (#117).
