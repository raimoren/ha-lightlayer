## LightLayer 1.1.0 RC9

- When you link a switch, LightLayer can suggest the relay that powers your smart bulbs. Confirm the wiring before adding the relay to the draft. Ambiguous channels and outputs already in use are skipped.
- Wiring diagrams show when the relay turns on and when the bulb receives its command.
- Fixed overlapping filters, match counts and device descriptions in the light editor and setup wizard.

### Known issues

- A light may stay on if the room becomes vacant during a manual override or occupancy pause (#116), or if a presence sensor recovers directly to vacant after an outage (#117).
- A manually stopped scene can start again when its trigger entity returns from unavailable to the active state (#118).
