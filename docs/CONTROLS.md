# Overview controls and targeted review

## User-facing changes

The administration overview is now an operational dashboard as well as a status view. Use ON/OFF buttons, a brightness slider on supported ON lights, and the native more-info dialog for additional controls. A relay-only light has no brightness control. The requested state is not treated as physical confirmation: actual reported state and the existing sequence/error indicators remain visible.

The overview uses `hass.callService('light', ...)` and the generated entity ID from the selected controller. It checks the generated entity's channel metadata, platform when available, availability, supported capabilities, and pending service requests. This is a UI guard, not a new authorization boundary. Native HA permissions and the existing admin-only editor remain unchanged. No direct physical-output service calls, new API endpoints, schema changes, or configuration writes are introduced by these controls.

The household card remains a separate Lovelace card. Its existing resource can be updated to `/lightlayer_frontend/household-card.js?v=1.0.0b7`. Both controls handle HA updates while adjusting brightness and reject a stale commit when the entity becomes unavailable. Color temperature is available through the normal HA entity dialog when reported by the generated light; full RGB control is not exposed by LightLayer's standard light entity.

## Targeted review findings

| Finding | Status |
|---|---|
| Overview was read-only | Fixed: native light service control |
| Shared rule sensor/scene field chosen from a translated label | Fixed: stable identifier separate from label |
| Reported state ignored in some desired-state policies | Fixed in overview and household card |
| Frequent HA updates interrupt household slider interaction | Fixed; commit revalidates availability |
| Generated entities advertise unsupported dimming/color temperature | Fixed based on reported hardware capabilities; configured fallback before discovery |
| Overview search includes action-button text | Fixed: search indexed names, areas, device/trigger/output IDs and schemes |
| Some light-state and accent colors have low contrast | Improved for overview and main primary controls; custom themes vary |
| Registry mapping can become stale after a native HA rename | Common mismatches now rejected; refresh/reload panel after external registry changes |
| Successful service call is not proof of device state | Existing optional verification remains off by default; live reports and failures are separate |

## Remaining gaps before publication

- Actual HA lifecycle, restricted user permissions and hardware interoperability are release gates. Local tests use mocked HA and locale fetches, not a running HA system.
- Visual Lovelace configuration, automatic resource registration and automatic area grouping are not implemented. Manual registration/YAML remain supported.
- Dedicated RGB controls and per-bulb color controls in the standard generated light entity are not supported. The existing color-temperature path and supported While effects are unchanged.
- Occupancy at startup, after a suspended period expires, and recovery from unknown sensor state warrant a separate policy review. The event-driven occupancy engine intentionally does not blindly switch lights on at startup. Beta 5 callback protection remains intact.
- HA-reported device capability metadata can be incomplete or delayed. In that case the virtual light uses configured defaults until authoritative information appears. Native HA capability refresh should be tested on real devices, including mixed bulb groups.
- Indirect feedback loops involving groups/external automations, simultaneous edits from multiple browser sessions, and external entity renames remain important end-to-end cases. A direct feedback-loop guard and configuration rollback already exist.
- A dedicated independent security/supply-chain audit, final attribution and remote Marketplace validation remain outstanding.

## Verification

235 Python regression tests, including seven new hardware-capability tests. Eleven independent browser workflows (ten focused plus one broad regression); the new workflow covers direct commands, request suppression, feedback, rejected calls, brightness updates, unsupported devices, stale mappings, Czech shared rule routing and simulated HA light/dark themes at desktop and mobile sizes. Theme checks are representative, not a full accessibility audit. No live HA or hardware results are claimed.
