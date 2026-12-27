## LightLayer 1.1.0 RC8

- The wiring picker now illustrates how power reaches the bulb and how Home Assistant sends commands. Both the setup wizard and the light editor explain what happens when the relay or wall switch turns off.
- Device Library brings lights, switches and relays together. Browse devices in your home or supported models and see where each device is used.
- Searchable multi-select fields keep selected items visible as removable chips. Use them for scene scope, output roles, connection filters, shared behaviors, scheme assignments, weekdays and dashboard lights.

### Known issues

- A light may stay on if the room becomes vacant during a manual override or occupancy pause (#116), or if a presence sensor recovers directly to vacant after an outage (#117).
- A manually stopped scene can start again when its trigger entity returns from unavailable to the active state (#118).
