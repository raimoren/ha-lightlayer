## LightLayer 1.1.0 RC10

- Device Library now lists mapped light, switch and relay models. Each model appears once, even when it has both built-in and local mappings.
- Filter by **Built-in mappings** or **My mappings** to find supported models, saved switch recipes and local bulb observations for matching hardware and firmware.
- Use **Choose from Home Assistant** in the light editor or wizard to select a physical device.

### Known issues

- A light may stay on if the room becomes vacant during a manual override or occupancy pause (#116), or if a presence sensor recovers directly to vacant after an outage (#117).
- A manually stopped scene can start again when its trigger entity returns from unavailable to the active state (#118).
