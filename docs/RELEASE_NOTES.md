## LightLayer 1.1.0 RC12

- Edit brightness and white temperature on two charts with a shared timeline in the setup guide, shared schemes and individual lights. Drag a point sideways to change its time or vertically to change one value.
- Add a point at an exact minute or select an existing point to edit its values. Schemes now support up to 1,440 named periods. Brightness ranges from 1% to 100%.
- Adjust fade-in and fade-out durations by dragging the chart handles or entering seconds.
- Updated the English and Czech guides and screenshots.

### Known issues

- A light may stay on if the room becomes vacant during a manual override or occupancy pause (#116), or if a presence sensor recovers directly to vacant after an outage (#117).
- A manually stopped scene can start again when its trigger entity returns from unavailable to the active state (#118).
