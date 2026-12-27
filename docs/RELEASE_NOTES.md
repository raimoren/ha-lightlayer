## LightLayer 1.1.0 RC7

- Lighting schemes can use an illuminance sensor to choose Day, Evening or Night. Numeric conditions and light thresholds can follow values from other Home Assistant entities.
- Full controller backups now include setup progress, scenes and their priorities, presets, visibility settings and the Overview layout. Restore previews show missing devices and rooms so you can reassign them. Selective imports remain available.
- Light Diagnostics compares switch timing, direct Home Assistant commands, brightness, white temperature and fades. An optional lux sensor helps distinguish the reported state from the first measured change in light.
- Scenes can cover several rooms and individual lights at once. New lights in a selected room are included automatically.
- Add light can copy an existing light with new device assignments or use a linked Light Preset. Preview changes across linked lights, keep individual overrides or unlink a light while retaining its settings.
