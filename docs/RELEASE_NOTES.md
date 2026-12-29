## LightLayer 1.1.2

- **Entity renaming** now lists YAML line numbers and dashboard locations for manual updates. LightLayer only renames its own entities and updates its own settings. Previous operations that edited YAML or dashboards can no longer be rolled back from LightLayer.
- **Philips Hue** group commands now use the membership reported by Home Assistant. If the members do not exactly match the requested lights, LightLayer sends individual commands.
- **Wake-up schedules** now use Home Assistant’s loaded time zone to avoid disk access on the event loop.
