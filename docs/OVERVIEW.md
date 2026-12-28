# Overview and Lights

In 1.1.0, **Overview** groups lights by room. Use **Group by** to change the grouping or remove it. Collapse sections you do not need. Drag a handle beside a section or light to change its position, or focus the handle and use arrow keys. This order affects the display only. Each grouping is saved separately for this browser, controller and user.

![Overview with two rooms](screenshots/overview.webp)

## Lights list

Open **Lights → List** for compact controls. The bulb fills from the bottom as reported brightness rises. Grey indicates off, yellow is the default for white light and colored bulbs can show their reported hue. Check the state text if feedback is unavailable. Use the power switch to turn a light on or off. For a dimmable light that is on, drag vertically or focus the slider and use arrow keys. The percentage updates as you drag. Releasing sends the command.

![Brightness and power controls](screenshots/lights.webp)

## Overview cards

The overview is designed for everyday operation as well as administration. The explicit reported state (ON, OFF or unavailable) is retained, independently of the Turn on / Turn off buttons and command progress. The two commands remain distinct, including during pending OFF or a fade. Brightness, when supported, is shown in a single row; unknown or OFF brightness is shown as a dash rather than a stale percentage. The more-info button opens the normal generated HA light entity.

## Information hierarchy

Always visible: name, room, wiring type, scheme assignment, reported state, output count, supported power/brightness controls, configuration and more-info buttons. The current scheme values, active behavior, attention summary, pause/resume controls, next wake-up, latest event and timed OFF countdown/cancellation appear when relevant. The communication dot is grey while idle, pulses while sending or verifying, and shows a red warning on error. Hover or click/tap the dot to see the current status and up to five recent, privacy-minimized communication events for that light. The indicator and popover do not insert a new layout row. The same indicator is present in the compact Lights list.

**Details & connections** contains verification results, requested versus reported state, supply status, individual physical output states, last fade and double-tap decisions, complete recent activity context, input/behavior counts and the existing connections diagram. The disclosure remains open during live updates. The Activity link and full configuration editor remain directly accessible. The full status panel in the configuration editor has not been condensed.

Rows stretch to their own tallest card; unrelated rows and mobile cards do not inherit that height. Cards still align within each desktop row. The household Lovelace card layout is unchanged. English and Czech are supported.

## Verification

Earlier mocked candidates passed Python and Chromium regressions. See the [testing checklist](TESTING.md) and commit-specific CI for current evidence. The dashboard test verifies reported state independently of commands, unavailable/stale mappings, disabled brightness, active fade cancellation, scheme and occupancy resume, diagnostic disclosure and live updates, themes and 320/390px mobile widths. Tests use simulated HA state and service responses; live hardware and restricted-user tests remain outstanding.

For current installation and migration, see [UPGRADE.md](UPGRADE.md). For the household card, use the [resource URL for your version](UPGRADE.md). The import preview checks HA entity/device references without changing configuration; existing Motion & Presence and security protections remain in place.
