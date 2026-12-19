# LightLayer 1.0.0rc1 — first release candidate

LightLayer is a custom Home Assistant integration that combines smart bulbs, relays, switches and sensors into managed lights. This first release candidate incorporates acceptance feedback on dimming and focuses on predictable control and configuration integrity. It is an early preview, not a stable release or a claim of hardware certification.

## Brightness adjustment
- Select Adjust brightness once, then choose Step per event or Continuous while held. The selected mode controls whether step size or dimming speed and limits appear. Shared behaviors remain step-only. Saved rules keep the same underlying action and settings. The editor remembers both modes’ settings while editing.

## Contextual help
- Small question-mark help icons next to technical fields. Hover or focus to see a short explanation, or tap/click to keep it open; Escape or clicking outside dismisses it. Help for technical selectors lists the available options in dropdown order, each with a separate heading and explanation. Longer explanations use short paragraphs. Brightness direction reflects only the selected adjustment mode. English and Czech descriptions are included. Configuration and runtime behavior are unchanged.

## Verified hold and release
- Fix hold verification when repeated hold events are followed immediately by release, and recognize compound long-press labels without changing stored source IDs. Retest the linked control after upgrading; previously saved unverified tests are not assumed to be verified.
- Alternate brightness steps on a repeating long press retain direction until the linked release; the next press reverses. A three-second idle gap recovers if a release is lost. Adjust brightness remains event-based; Smart hold dimming ramps continuously.
- Verified hold/release mappings are linked to the unsaved draft and Smart hold shows an explicit disabled reason.

## Continuous dimming
- Smart hold dimming offers Off → brighten, on → dim to off. Starting from OFF turns on at 1% (0% is OFF) and increases while held. Starting from ON dims to 1%, then turns OFF if the hold continues. Releasing at any level stops the ramp. Existing alternating and configurable-minimum modes remain unchanged.
- Convert an existing local Long press rule directly to Smart hold dimming after verifying hold and release via Test capabilities. No new duplicate rule is necessary. A long-press notification without release cannot provide continuous hold-to-dim.

## Alternating direction
- Adjust brightness now offers Increase, Decrease and Alternate (dim first) with a positive step size. Each accepted event applies one step; the light must already be on. Alternation changes direction at brightness limits to avoid a no-op.
- Smart hold dimming also offers Alternate (dim first) for verified hold/release pairs. Existing state-based dimming remains the default. Each hold session uses one direction; the next hold reverses it. Runtime direction resets on integration reload or restart. Existing saved settings and signed steps remain compatible.

## Configuration and control
- One link per physical input/channel; available gestures are chosen in behaviors.
- Searchable selections for physical inputs and entities; conditions distinguish LightLayer-managed lights from other HA entities. Multiple IF conditions are supported.
- Consistent device labels and connection maps; review incompatible switch-mode mappings and explicitly apply an existing compatible mapping.
- Guided learning in a dialog with reviewed results and cancellation. Existing rules remain intact when a control is removed; save identifies unresolved mappings instead of deleting rules.
- Central lighting schemes, shared behaviors, scheduled and occupancy functions and household light controls.

## Release candidate hardening
- Cross-light input binding validation and direct self-trigger feedback prevention for new configuration writes.
- Configuration reloads survive browser cancellation; unresolved rename recovery backups are not silently evicted.
- Versioned module split and localization/package validation; automated regression suites and CI.

## Install and test
Declared minimum target: Home Assistant 2026.12.0. Back up HA and LightLayer, start with a non-critical light and use the [upgrade instructions](UPGRADE.md) and [RC1 acceptance record](RC1_ACCEPTANCE.md). Do not use any detached relay as a sole critical control path. Device behavior, firmware, authorization, migration and HACS integration require real installation acceptance; direct and indirect interactions with external automations require review. See [security and privacy](../SECURITY.md) and [publication gates](PUBLISHING.md).

Source publication and a packaged prerelease are separate steps. Publish a GitHub prerelease only after the release checks pass; stable 1.0.0 requires separate approval.
