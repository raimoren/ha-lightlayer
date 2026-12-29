## LightLayer 1.1.4rc2

- Smart Rename now finds dashboard templates that use dotted state and attribute access, including `states.light.desk.state`.
- Configuration validation follows direct calls to scripts on Home Assistant 2026.12 and newer, including scripts with renamed entity IDs. It reports partial coverage when configuration is unavailable or the scan reaches its time limit.
- Dashboard Builder can undo a generated view after Home Assistant reorders object keys. Changes to values or card order still prevent removal.
