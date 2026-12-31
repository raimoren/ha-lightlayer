## LightLayer 1.1.4rc6

- **Lighting branches** let one switch control lights with different wiring. In a bathroom, one branch can switch a conventional ceiling light through a relay. Another can power a smart mirror bulb through a different relay. Both respond to the same Bathroom light in Home Assistant.
- Each branch can also have its own HA light entity. You can set the order, delay between branches and what a toggle does when only some lights are on.
- Existing lights open with suggested branches. If several relays could power a bulb, you can choose its supply before saving. Linking a wall switch alone does not assign its relay.
- Relay pickers hide common configuration switches by default. You can show all switches when needed.
- A relay that comes back online already switched on no longer adds a power-up delay.
- Fixed the communication indicator getting stuck on “Verifying output…” after a relay cuts power to a bulb.
