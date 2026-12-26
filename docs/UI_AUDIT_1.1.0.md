# LightLayer UI and UX audit

26 December 2026 · [Issue #76](https://github.com/raimoren/ha-lightlayer/issues/76) · [Baseline](https://github.com/raimoren/ha-lightlayer/commit/cde4a221e54341464bd27af7e613329e334676d4)

## Audit health

| Dimension | Before | After | Evidence |
| --- | ---: | ---: | --- |
| Accessibility | 2 | 3 | Associated form labels, current page, focus restoration, alert semantics and reduced motion |
| Performance | 2 | 2 | Full editor rebuilds remain expensive |
| Theming | 2 | 3 | List filters and secondary actions now follow the HA theme |
| Responsive design | 2 | 3 | Expanded Settings fits in the navigation strip and filters retain legible width |
| Implementation integrity | 3 | 3 | Shared patterns retained, some CSS duplication remains |
| **Total** | **11/20** | **14/20** | **Good with remaining work** |

These are manual rubric scores informed by inspection and measurements. They are not an automated WCAG certification.

**Implementation integrity passes.** The panel has a consistent HA-specific structure with live state, device relationships and deliberate preview steps. The style scan flagged Roboto, the callout edge and the connection node border. Keep all three for continuity with the existing panel. The more consequential failures were loss of working space and controls whose meaning disappeared at small widths.

## Scope and method

A Chromium harness used the repository's browser fixtures with a simulated HA boundary, three managed lights and two overlapping scenes. It rendered 16 destinations at 320, 360, 390, 768, 1024 and 1440 CSS px, height 880. English and Czech, light and dark were sampled across this matrix. The 96 cases per pass check editor and document overflow. Screenshots were inspected at representative widths. No horizontal page overflow was found in the final matrix. Nested navigation can intentionally scroll.

| Work area | Surfaces checked | Main observation |
| --- | --- | --- |
| Daily use | Overview, Lights, standalone controls | The existing grouping and explicit state labels work well. Search competed with filters for space. |
| Configuration | Light editor, shared behaviors, lighting schemes, scenes | Detailed settings already use disclosures. The editor needs programmatic labels and lighter rendering. |
| Administration | Entities, visibility, configuration backups | Large navigation and low-contrast warnings competed with important actions. |
| Diagnostics | Connections, switch library, activity, configuration validation | Keep grouped filters and explicit diagnostics. Maintain clear focus when navigating between views. |
| Getting started | Setup guide, dashboard builder | Both destinations lacked current-page styling and semantics. |
| Embedded control | Household card, reviewed separately through source and browser tests | Power and brightness have target names. Repeated More information buttons lacked that context. |

Additional regression coverage includes first run, import and backups, pickers, field help, live updates, guided wake-up, schemes, dashboards, device libraries, localization and security. No physical lights, assistive technology session, native HA WebView or exhaustive third-party theme testing was available.

## Findings and disposition

Paths below are relative to `custom_components/lightlayer/frontend`. Line numbers identify starting points in this revision.

| Severity | Location and category | User impact, action and verification |
| --- | --- | --- |
| P1 | `panel-styles.js` mobile sidebar and `panel-actions.js:205` · responsive | At 768 × 880 in Czech, opening Configuration backups left 134 px of usable editor height. The compact navigation restores 750 px. At 360 × 880 the editor grew from 481 to 749 px. Keyboard tests cover both widths. |
| P1 | `panel-help.js:666` · accessibility, WCAG 1.3.1 | Visible sibling labels for the power timeout, day start and brightness lacked a form association. Connect unbound adjacent controls without overriding existing labels. Browser and DOM tests verify the associations. |
| P1 | `panel.js:2321` and `.filterbar` · responsive | At 390 px the Overview area picker was 26 px wide. It now wraps to 358 px. Regression checks cover 320, 390 and 768 px. |
| P2 | `panel.js:2516` and `panel-styles.js:413` · theming | Native white filters broke dark mode. List and Cards looked identical. Apply shared field colors, spacing and a selected treatment. Preserve keyboard focus after switching. |
| P2 | `panel.js:2643` · accessibility, WCAG 2.4.3 and 4.1.3 | Replacing the shadow tree dropped navigation focus. Mark the current page, restore sidebar focus and give feedback status or alert semantics. Verify on keyboard navigation. |
| P2 | `panel-styles.js` accent and warning rules · WCAG 1.4.3 | On #fafafa, the small #03a9f4 Overview heading had about 2.52:1 contrast. Mixing with #212121 gives about 6.43:1. Review other theme combinations separately. |
| P2 | `panel-actions.js:294` and `.scene-row` · responsive | Buttons wrapped beside compressed scene names. Place actions under the name on phones and name each action group. Existing apply, preview and override logic stays intact. |
| P2 | `household-card.js:46` and panel control styles · accessibility | Repeated details buttons were ambiguous. Include the light name and enlarge the target. Preserve native keyboard controls and suppress panel transitions for reduced motion. |
| P2 open | `panel.js:2643` · performance | A hall editor contained about 1,300 elements. Twelve forced render and layout samples at 390 px took roughly 25–57 ms after changes versus 35–44 ms before. This noisy synthetic sample cannot establish an improvement. Profile on a low-end client and update expensive sections incrementally. |
| P3 open | `panel-styles.js` · maintainability | Repeated breakpoint and button rules make later changes fragile. Consolidate only with per-view visual comparisons. |

## Recommended follow-up

1. **P2** · `$impeccable optimize` · Profile the light editor during actual field changes, preserving drafts, keyboard focus and open sections.
2. **P2** · `$impeccable audit` · Check screen reader announcements, focus and touch behavior in the companion app and high-contrast themes.
3. **P3** · `$impeccable polish` · Review shared layout rules against [DESIGN.md](../DESIGN.md) before further consolidation.
