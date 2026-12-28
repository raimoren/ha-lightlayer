## LightLayer 1.1.1 RC4

- Switch between **Step** and **Smooth** directly above the graph in the setup guide, shared lighting schemes and individual light settings. The graph updates immediately.
- Smooth now works with the basic day, evening and night periods, including schedules based on sunrise and sunset. Brightness, white temperature and compatible colors blend between points. Lux thresholds still switch in steps.
- The selected mode stays in place when adding points or splitting the week into separate schedules.

### Known issues

- A light may stay on if the room becomes vacant during a manual override or occupancy pause (#116), or if a presence sensor recovers directly to vacant after an outage (#117).
