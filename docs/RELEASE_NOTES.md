## LightLayer 1.1.0 RC1

### Setup and devices

- A first-run guide covers importing settings, entity visibility, adding a light and choosing a lighting scheme. The editor links to Home Assistant entity details and explains relay power settings. (#36)
- LightLayer detects bulb capabilities, shows which profile settings each bulb can use and supports manual corrections. The Light Library adds local model information, guided calibration and a read-only profile preview. (#33, #34, #35)
- Bulk changes show a preview and support undo for the last batch. Connections can be grouped by light, switch, behavior or gesture and filtered by multiple rooms. (#56, #37)

### Profiles and controls

- Wake-up fades can target the profile at alarm time or hold fixed values. A timed hold can end by turning the light off or returning to its profile. (#27)
- Common behaviors can include future lights automatically. Media playback can trigger lighting changes, individual behaviors can expose HA switches and continuous presence can have a time limit. (#30, #49, #54, #52)
- The schedule preview shows local solar boundaries. Output roles let bulbs share adjustments while retaining individual overrides. (#47, #48)
- Reusable LightLayer scenes support room favorites and switch gestures. Rainbow and Aurora effects have configurable start and finish actions. (#53, #55)
- The dashboard builder provides compact and full previews, automatic inclusion of new lights, YAML export and optional FloorLayer navigation. (#51)

### Reliability and diagnostics

- Separate policies handle external power, brightness and temperature changes. Diagnostics highlight mismatches, repeated conflicts and possible overlaps with scripts and scenes. (#42, #50)
- LightLayer measures output response times and can adapt profile update spacing. Matching commands can use a verified native light group with per-bulb feedback. (#45, #46)
