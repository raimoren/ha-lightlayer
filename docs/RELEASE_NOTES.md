## LightLayer 1.1.1

### Lighting schedules

- The setup guide and lighting scheme editor now share the same schedule and transition controls. Choose **Step** or **Smooth** above the graph, including for the three basic periods.
- Create separate schedules for workdays, weekends or any combination of days. Each day belongs to one schedule. Compare schedules on the graph, copy them, move days or merge schedules.
- Mix fixed times, sunrise and sunset offsets and points defined as a percentage of daylight. Preview a date to check short days, overlapping points and seasonal changes. Use separate winter and summer values or blend them by day length.
- Preview brightness, white temperature and fades with filled graphs. Enable color control to set RGB colors at individual points.
- Adjust brightness toward a target illuminance while lights are on. Set limits and ignore stale sensor readings.

### Scenes and backups

- Start from twelve scene presets, capture an individual light or reuse Home Assistant scenes, including Hue scenes available in Home Assistant.
- Activate, stop or toggle individual LightLayer scenes from Home Assistant. Persistent scenes can expose a switch with active, waiting and idle status.
- Manual scene cancellation survives outages. Automatic held scenes can resume without repeating their start actions.
- Full restore can remap missing rooms used only by scenes or favorites and detects conflicting room mappings.

### Known issues

- A light may stay on if the room becomes vacant during a manual override or occupancy pause (#116), or if a presence sensor recovers directly to vacant after an outage (#117).
