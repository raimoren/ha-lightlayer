# LightLayer panel design

LightLayer runs inside Home Assistant. People need to check a light quickly, understand what controls it and make deliberate changes. Keep the existing desktop sidebar, compact mobile navigation, grouped cards and native HA theme. The Household card is a smaller control surface for everyday use.

## Interaction rules

- Overview answers “what is on and why?” Keep reported state, pending command and manual overrides distinct. Keep power controls still while communication indicators change. An accepted command does not prove that a bulb responded.
- Lights is for management. Keep search, area and status together. Indicate the selected List or Cards view visually and with `aria-pressed`. Show bulk actions only when there is a selection. Retain the selected count, scope preview and confirmation for destructive changes.
- A scene row starts with its name and scope. Keep Preview, Apply and Edit grouped with that scene. Keep order editing separate from activation. A drag needs an equivalent keyboard action. Explain which light yields and name the winning scene.
- In editors, lead with common options. Group unusual controls under the relevant disclosure. Put short help beside the field and long explanations in the guide. Never bury an error or the consequences of saving under a collapsed section.
- Distinguish a draft, a simulation and a live action in words. Use one primary action per task. Keep cancellation easy to find. Preserve confirmation, recovery and undo behavior.
- Use concrete verbs and sentence case in both English and Czech. Use the existing locale helpers, escape dynamic names and allow long names to wrap. A room name or entity ID may be much longer than the example data.

## Reuse the panel system

| Purpose | Existing convention |
| --- | --- |
| Canvas and cards | HA `--primary-background-color`, `--card-background-color` and `--secondary-background-color` |
| Text and dividers | HA `--primary-text-color`, `--lightlayer-muted` and `--lightlayer-line` |
| Emphasis | `--lightlayer-accent` for focus and selection. Use the existing lightly tinted primary button. Mix accent and foreground for small text where needed. |
| Feedback | HA state, warning and error colors plus a text label. Use `--ll-warning-text` for visibility warnings. |
| Type | Roboto with Arial and sans-serif fallbacks. Page titles around 24–26 px, section headings 16–18 px, controls 14–16 px and hints 12–13 px. Reserve smaller type for secondary metadata. |
| Rhythm | 6–8 px within action groups, 12–16 px between related elements, 16–24 px between sections. Follow adjacent components. |
| Shape | Existing rounded cards and framed fields. Use dividers for repeated rows. Reserve shadows for elevated menus, dialogs and sticky actions. |

Prefer shared rules in `frontend/panel-styles.js` under `custom_components/lightlayer`. Use existing `.page-title`, `.card`, `.field`, `.inline`, `.btn`, `.hint` and `.filterbar` patterns. The Household card has its own shadow root and uses the same HA tokens. Keep view helpers outside the size-limited panel entry module. Update live values in place when possible.

## Responsive and accessible behavior

- At 850 px and below, keep primary and expanded Settings destinations in one horizontal strip. Reveal the current destination. Keep the editor vertically scrollable, including with a sticky save bar.
- At 650 px and below, give search a full row. Wrap filters before their values disappear. Stack scene actions below the name. Never hide overflow to mask a broken layout.
- Aim for 44 px frequent touch controls. Keep compact targets at least 24 by 24 CSS px or provide equivalent spacing or a larger label. Avoid shrinking essential text to fit.
- Prefer native buttons, labels, inputs, summaries and dialogs. Bind labels explicitly. Give repeated icon buttons the action and the target name. Keep the help button separate from the label.
- Preserve visible focus through navigation and view switches. Mark the current page and pressed states. Announce errors and success once. Respect reduced motion. Do not rely on color, hover or dragging alone.
- Check normal text at 4.5:1 contrast, large text and essential control boundaries at 3:1. Test both HA themes and custom accent colors.

## Before merging a UI change

Render the real component with the mocked HA harness. Check narrow phone, tablet and desktop layouts in English and Czech, light and dark. Exercise keyboard-only navigation, long names, disabled controls, empty results, pending state, errors and cancellation. Verify that navigation and preview do not send light commands. Add regression assertions for the changed path and run the [browser suite](tools/run_browser_tests.py). Record anything that still needs a real HA device.

See the [panel audit](docs/UI_AUDIT_1.1.0.md) for measured examples.
