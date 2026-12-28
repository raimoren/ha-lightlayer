## LightLayer 1.1.1 RC3

- The setup guide, lighting schemes and individual lights now show one tab per schedule. Each weekday belongs to one schedule. Edits apply to all days listed on the active tab.
- Start with one schedule for the week. Copy it for weekends or selected days, rename it, move days between schedules or merge them. Copies stay independent even when their values match.
- Compare schedules on the same charts. Dashed lines show other schedules, color strips show their colors and the pointer shows values at the same time.
- Exact point settings are grouped in a collapsible list below the charts.

### Known issues

- A light may stay on if the room becomes vacant during a manual override or occupancy pause (#116), or if a presence sensor recovers directly to vacant after an outage (#117).
