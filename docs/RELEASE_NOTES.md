## LightLayer 1.1.0 RC11

- Choose a room preset on the lighting scheme page of the setup wizard. Use it as shown, reuse an existing scheme or customize clock times, solar schedules, illuminance thresholds and named periods by weekday.
- The first light now keeps custom periods, interpolation and transition settings from the wizard.
- In the lights list, a bulb fills from the bottom to show brightness. It turns grey when off and shows the reported hue for colored lights. Drag the bulb to adjust brightness on dimmable lights.
- Settings now labels generated entities **LightLayer entities** and gives **Device Library** its own icon. Configuration validation explains when an action or target cannot be determined and why that alone does not confirm a conflict.

### Known issues

- A light may stay on if the room becomes vacant during a manual override or occupancy pause (#116), or if a presence sensor recovers directly to vacant after an outage (#117).
- A manually stopped scene can start again when its trigger entity returns from unavailable to the active state (#118).
