## LightLayer 1.1.4rc7

- **Input source** lets you choose Automatic, Zigbee2MQTT Action or Home Assistant MQTT Device when editing a linked MQTT switch. Existing switches keep their saved source until you change it.
- Automatic prefers direct Zigbee2MQTT actions when they cover all linked gestures. The editor shows the selected route and disables alternatives that would drop gestures or duplicate a mapping.
- Switching sources keeps local gesture actions, hold and release bindings, and linked recipe settings together.
