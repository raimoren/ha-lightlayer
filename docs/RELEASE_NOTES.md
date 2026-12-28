## LightLayer 1.1.0

- Edit brightness and white temperature on a shared timeline. Add points to the minute, drag them to new times and adjust fade durations directly on the charts. The fields below follow each point in time order, including across pages.
- Use up to 1,440 named periods per scheme with weekdays, clock times or solar offsets. Choose fixed values or smooth transitions. Simple schedules can also follow an illuminance sensor.
- Open the setup guide from an empty Overview next to configuration backups. Start with a preset, import settings or build a custom scheme. Copy an existing light or link several lights to one preset.
- Group, collapse and reorder rooms and lights in Overview. The bulb icon shows the reported color and brightness and supports drag-to-dim.
- Create scenes for lights, rooms or the whole home. Drag scenes into priority order, trigger them from Home Assistant and see which scene controls each light.
- Browse built-in and learned device mappings in Device Library. Review bulb capabilities, wiring diagrams and suggested relay matches before saving.
- Set a long-press threshold for inputs that report press and release. A recognized double or long press runs the single action once when it is the only assignment.
- Trace a press from input to Home Assistant feedback. Guided diagnostics can temporarily exercise a light and restore its settings.
- Full controller backups include setup progress, scenes and priorities, presets and visibility settings. Selective import remains available for older exports.

### Known issues

- A light may stay on if the room becomes vacant during a manual override or occupancy pause (#116), or if a presence sensor recovers directly to vacant after an outage (#117).
- A manually stopped scene can start again when its trigger entity returns from unavailable to the active state (#118).
