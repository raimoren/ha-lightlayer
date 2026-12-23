## Added

- Administrators can preview a saved wake-up on real lights for 10 seconds without changing the next alarm. Manual controls take priority. (#6)
- Local rules can now start a delayed or gradual switch-off after triggering a Home Assistant automation. (#7)

## Fixed

- LightLayer now checks the reported bulb state after transitions and periodically retries missed commands within the configured retry limit. Supply relays stay on during retries. (#31)
- Two-step turn-on now applies the profile’s color temperature with the initial brightness, reducing flashes of the previous color. (#32)
