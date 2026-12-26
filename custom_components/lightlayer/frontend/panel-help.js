/* Contextual field help. All messages are localized in the panel catalog. */
const HELP_FIELDS = [
  [
    [
      "Gesture"
    ],
    "Choose the physical event that starts this behavior. Device double tap uses a reported double event; software double tap combines two ordinary presses within the configured window. Long press and release depend on the linked control’s capabilities."
  ],
  [
    ["Brightness adjustment mode"],
    "First choose how the brightness changes. Then choose its direction and step size or speed."
  ],
  [
    [
      "Brightness direction"
    ],
    "Increase: always brighten. Decrease: always dim. Alternate (dim first): dim on the first press or hold, brighten on the next. In continuous mode, the state-based options brighten from OFF and dim from ON; the full-range option dims to 1% then turns off."
  ],
  [
    [
      "Brightness step (%)",
      "Brightness step (% per notch; signed)"
    ],
    "Percentage points changed per received event, not per second. Example: a step of 5 moves from 40% to 45%. For smooth dimming until release, choose Continuous while held."
  ],
  [
    [
      "Temperature step (K per notch; signed)"
    ],
    "Kelvin change per received event. A negative step makes compatible bulbs warmer, a positive step makes them cooler. The light must be on."
  ],
  [
    [
      "Dimming speed (seconds)"
    ],
    "Approximate time to move through the full brightness range in continuous mode. Smaller values dim or brighten faster. Release stops the change."
  ],
  [
    [
      "Minimum brightness (%)",
      "Minimum fade level (%)"
    ],
    "Lowest brightness used before the fade or hold reaches its lower limit. Some bulbs have a higher physical minimum. 0% represents OFF."
  ],
  [
    [
      "Turn off at minimum brightness"
    ],
    "When enabled, a downward Smart hold switches the light off at its minimum instead of leaving it dimmed. Full-range mode always dims to 1% before OFF."
  ],
  [
    [
      "Cooldown (s)",
      "Cooldown (seconds)"
    ],
    "Minimum time between accepted executions of this behavior. Events during the cooldown do not run it again."
  ],
  [
    [
      "Target light is currently"
    ],
    "Restrict execution to the target light being ON or OFF when the trigger arrives. Any state does not impose this condition."
  ],
  [
    [
      "Period",
      "Lighting period"
    ],
    "A named lighting period selects the brightness, temperature and fades for a time of day. As an IF condition, the behavior runs only in the selected period."
  ],
  [
    [
      "Home mode",
      "Home mode scenario",
      "When mode becomes"
    ],
    "LightLayer household modes can select different lighting settings or restrict behaviors. They are separate from Home Assistant entity states."
  ],
  [
    [
      "Condition type"
    ],
    "Choose a state of a managed LightLayer light, another Home Assistant entity, a numeric comparison or a local time range. Conditions must pass before the action runs."
  ],
  [
    [
      "Comparison",
      "Crosses threshold"
    ],
    "State comparisons match or exclude a state. Numeric comparisons test a value against the threshold; a threshold-crossing trigger runs when the value crosses the selected boundary, not on every update."
  ],
  [
    [
      "Threshold",
      "Matching value"
    ],
    "Boundary or value used for the selected comparison. Use the same unit as the selected entity; for a numeric trigger, crossing the boundary starts the rule."
  ],
  [
    [
      "Hysteresis"
    ],
    "Adds a margin around a numeric threshold so small changes do not repeatedly switch a condition on and off."
  ],
  [
    [
      "Match conditions",
      "Additional conditions"
    ],
    "All means AND: every condition must pass. Any means OR: at least one must pass. Other fixed IF restrictions still apply."
  ],
  [
    [
      "Change to",
      "Changes to",
      "Matching state"
    ],
    "Choose a known state reported by the selected entity or enter an exact custom state. A state trigger reacts when the state changes to that value."
  ],
  [
    [
      "Event type",
      "HA event name",
      "Event type (empty = any)"
    ],
    "Home Assistant event name to listen for. It is not an entity ID. Use the exact name reported by the event source; leave empty only where the form allows any event."
  ],
  [
    [
      "Optional field",
      "Optional event field",
      "Field must equal"
    ],
    "Optionally filter an event by a named data field and its exact matching value. Without a field filter, all events of the selected type can trigger the behavior."
  ],
  [
    [
      "Trigger",
      "When"
    ],
    "Select what starts the behavior: a linked physical control, entity state change, numeric threshold, time, Home Assistant event or LightLayer home-mode change."
  ],
  [
    [
      "Linked input",
      "Physical input",
      "Physical switch"
    ],
    "Select a linked physical button or channel, then select its gesture separately. A device can expose several events without being linked again."
  ],
  [
    [
      "Trigger entity",
      "Entity to watch"
    ],
    "Select the Home Assistant entity whose state or numeric value is monitored. The selected entity determines the available state choices."
  ],
  [
    [
      "Enable default switch behavior"
    ],
    "When enabled, ordinary linked switch events use the default turn-on/off or toggle behavior if no applicable custom action owns that event. Explicit behaviors can override it."
  ],
  [
    [
      "Brightness (0 = scheme)",
      "Brightness % (0 = light default)",
      "Presence brightness (0 = scheme)"
    ],
    "A nonzero value overrides the scheme brightness for this action. 0 means use the current light or scheme default, not turn off."
  ],
  [
    [
      "Color temperature (0 = scheme)",
      "Kelvin (0 = light default)"
    ],
    "Choose the color temperature in kelvins. 0 uses the current default. Lower values are warmer and higher values are cooler; only compatible lights receive temperature changes."
  ],
  [
    [
      "Color temperature (K)",
      "Apply color temperature (Kelvin)",
      "Start color temperature (K)",
      "End color temperature (K)"
    ],
    "Color temperature in kelvins: lower is warmer, higher is cooler. The actual available range depends on the light."
  ],
  [
    [
      "Fade seconds (-1 = light default)",
      "Fade seconds (−1 = default)",
      "Presence fade IN (−1 = zone fade)",
      "Fade IN (s, -1 = inherit)",
      "Fade OUT (s, -1 = inherit)"
    ],
    "Transition duration. −1 inherits the light or scheme default; 0 requests an immediate change. Actual fade support depends on the output."
  ],
  [
    [
      "Fade IN (seconds)",
      "Fade OUT (seconds)",
      "Fade-out duration (seconds)",
      "Fade duration (s)"
    ],
    "How long the requested transition should take. 0 requests an immediate change. Compatible bulbs use hardware or software fades; relay-only outputs cannot dim."
  ],
  [
    [
      "Fade duration (minutes)"
    ],
    "Duration of the sunrise or other gradual lighting effect in minutes. Longer values make the effect more gradual."
  ],
  [
    [
      "Delay before OFF (seconds)"
    ],
    "Time to leave the light on before switching it off. A later manual command can cancel the pending switch-off."
  ],
  [
    [
      "Default fade method",
      "Fade method"
    ],
    "Automatic chooses a strategy for the output. Native asks the bulb to transition, hybrid dims before OFF, start at 1% avoids a bright startup, software sends small steps, and instant sends no fade."
  ],
  [
    [
      "External state changes"
    ],
    "Follow adopts changes made outside LightLayer into the managed light state. Keep independent keeps the desired state separate from external changes."
  ],
  [
    [
      "On restart"
    ],
    "Adopt physical states reads the current outputs after restart; restore saved desired state requests the last saved managed state. Choose according to the desired recovery behavior."
  ],
  [
    [
      "Ignore inputs after HA restart (s)"
    ],
    "Suppress input events for this interval after Home Assistant starts, to avoid responding to startup state reports."
  ],
  [
    [
      "Input debounce (ms)",
      "Button debounce",
      "Switch debounce",
      "Native event debounce"
    ],
    "Minimum gap used to reject repeated reports of the same input. Larger values reduce accidental duplicates but can suppress intentional fast presses."
  ],
  [
    [
      "Double tap window (ms)"
    ],
    "Maximum time between two ordinary presses for software double-tap detection. A longer window makes double tapping easier but can delay a single press."
  ],
  [
    [
      "Double tap minimum gap (ms)",
      "Minimum gap (ms)"
    ],
    "Minimum separation between presses counted as a software double tap. Very close repeated reports are treated as duplicate events."
  ],
  [
    [
      "Physical input mode",
      "For state-based inputs"
    ],
    "State-based controls can toggle on genuine transitions or follow the actual physical ON/OFF position. Use the option that matches the switch behavior."
  ],
  [
    [
      "Input polarity"
    ],
    "Select which reported input state represents a press. It changes event interpretation, not the physical wiring."
  ],
  [
    [
      "Wiring type"
    ],
    "Describes how the managed light is actually connected: smart bulbs with constant supply, bulbs powered through a relay, or conventional lights switched by a relay. Selecting a type does not change physical wiring."
  ],
  [
    [
      "Keep bulbs powered when switching lights OFF",
      "Cut supply power after switching bulbs OFF"
    ],
    "Choose whether smart bulbs keep their supply while virtually OFF or have their power removed after switch-off. Cutting supply can make bulbs unavailable until the relay restores power."
  ],
  [
    [
      "Wait after relay ON (ms)"
    ],
    "Wait after restoring the supply relay before sending commands to the smart bulbs, giving them time to start."
  ],
  [
    [
      "Relay sequence delay (ms)",
      "Between lights (ms)",
      "Additional delay (ms)"
    ],
    "Adds a delay between sequential output commands. A longer delay creates a more gradual sequence but slows completion."
  ],
  [
    [
      "Reverse bulb order when turning OFF",
      "Reverse output order when turning OFF"
    ],
    "Send OFF commands in the opposite order from the normal output sequence. Useful when the lights turn on in a defined sequence."
  ],
  [
    [
      "Delay after first dim command (ms)"
    ],
    "A short wait after the initial low-brightness command before continuing the two-step fade."
  ],
  [
    [
      "Power readiness timeout per stage (s)"
    ],
    "Maximum wait for a power-recovery stage before the controller reports a timeout. It prevents waiting indefinitely for an unavailable output."
  ],
  [
    [
      "Verify output feedback"
    ],
    "Check whether physical outputs report the requested state, brightness and/or temperature. Verification uses the configured tolerances and retry limits."
  ],
  [
    [
      "Feedback timeout (s)"
    ],
    "Time allowed for a physical output to report the requested result before verification times out."
  ],
  [
    [
      "Maximum retries"
    ],
    "Maximum additional attempts after a failed output command or verification. Higher values allow more recovery attempts but can extend completion time."
  ],
  [
    [
      "Brightness tolerance (percentage points)"
    ],
    "Allowed difference between requested and reported brightness during verification, measured in percentage points."
  ],
  [
    [
      "Temperature tolerance (K)"
    ],
    "Allowed difference in kelvins between requested and reported color temperature during verification."
  ],
  [
    [
      "Lighting scheme source"
    ],
    "Choose an existing shared lighting scheme or keep this light’s own local settings. Shared schemes can supply the same time periods and brightness to multiple lights."
  ],
  [
    [
      "Apply scheme changes"
    ],
    "Decide whether the active lighting scheme is applied only when a light turns on, or also updated while it remains on."
  ],
  [
    [
      "Resume automatic scheme"
    ],
    "Choose when the lighting scheme takes control again after a manual brightness or temperature override: next switch-on, a timeout, or manual resumption."
  ],
  [
    [
      "Manual override (min)"
    ],
    "After manual control, pause motion and presence actions and immediate state or event wake-ups for this many minutes. Scheduled wake-ups still start."
  ],
  [
    [
      "Hold duration (minutes)"
    ],
    "How long applicable manual control temporarily overrides automation. This is measured in minutes, not the physical duration of a button press."
  ],
  [
    [
      "Time basis",
      "Time anchor",
      "Between periods"
    ],
    "Choose whether periods use fixed local clock times or an offset from sunrise or sunset, and how settings change between periods. Solar times depend on the Home Assistant location."
  ],
  [
    [
      "Sensor behavior"
    ],
    "Motion mode switches on only when off. Presence mode can restore ON and cancel a pending fade-out when someone returns."
  ],
  [
    [
      "OFF delay after absence (s)",
      "Maximum vacancy delay (s)",
      "Adapt vacancy delay"
    ],
    "Configure how long the light remains on after absence. Adaptive vacancy delay can increase the wait up to the configured maximum; a return can cancel the pending off action."
  ],
  [
    [
      "Illuminance sensor (optional)",
      "Maximum ambient light (lux)"
    ],
    "Use an illuminance sensor to avoid automatic switch-on when the ambient light is already bright enough. The threshold is in lux."
  ],
  [
    [
      "While condition",
      "Do while true"
    ],
    "A While behavior applies its effect while its conditions remain true. It differs from a When behavior, which runs in response to a trigger."
  ],
  [
    [
      "Restore prior state after condition ends"
    ],
    "Restore the output state recorded before the While behavior took control when its condition clears. A manual interruption can supersede the effect."
  ],
  [
    [
      "Start / target time"
    ],
    "Choose when the wake-up fade starts or when it should reach its target. The configured fade duration determines the corresponding start or finish."
  ],
  [
    [
      "Curve"
    ],
    "Select how brightness progresses through the wake-up fade: gradually accelerating or linearly."
  ],
  [
    [
      "Library recipe updates"
    ],
    "Ask before updating shows reviewable changes. Automatic permits compatible library updates. Custom preserves your chosen mapping."
  ],
  [
    [
      "Visibility policy",
      "Individual exception",
      "Hide physical lights in HA",
      "Hide physical relays in HA"
    ],
    "Visibility controls whether physical entities are hidden in Home Assistant. LightLayer still uses them internally; hiding is not disabling or deleting the entity. Individual exceptions override the default policy."
  ],
  [
    [
      "Previous missing entity ID (optional repair)"
    ],
    "Use this only to identify a missing previous entity reference when repairing a rename. It does not create a new Home Assistant entity."
  ]
];
const HELP_ACTIONS = {
  "delayed_off": "Leave the light on for the configured delay, then switch it off.",
  "slow_off": "Gradually dim the light over the chosen duration, then switch it off.",
  "profile": "Apply the selected lighting period’s brightness, temperature and transition settings.",
  "scene": "Activate the selected Home Assistant scene, which controls its own entities.",
  "brightness_step": "Choose an adjustment mode, then its direction and amount or speed. Steps change brightness per event; continuous dimming changes brightness until release.",
  "color_temp_step": "Change color temperature by a signed Kelvin step on compatible lights that are on.",
  "smart_hold": "Ramp brightness continuously while held; release stops it. Requires verified hold and release events.",
  "relay_on": "Turn on the selected assigned relay directly.",
  "relay_off": "Turn off the selected assigned relay directly."
};

const HELP_BRIGHTNESS_MODES = {
  brightness_step: "Change brightness by a set percentage per received event while the light is on.",
  smart_hold: "Hold to gradually brighten or dim; release to stop. Requires verified long press and release events, and an individual dimmable light."
};

// Option explanations are keyed by field and actual option value, not by translated text.
const HELP_SELECTS = [
  [["Brightness direction"],
    "Choose which way brightness changes.", {
      "increase": "Always brighten.",
      "decrease": "Always dim.",
      "alternate": "Dim on the first press or hold; brighten on the next. Repeated events during the same hold keep their direction.",
      "state_full_range": "OFF: start at 1% and brighten while held. ON: dim to 1%, then switch off if still held. Release stops the change.",
      "state": "Brighten when starting from OFF; dim when starting from ON. Uses the configured minimum brightness and switch-off setting.",
    }],
  [["Gesture"],
    "Choose the reported event that starts this behavior.", {
      "toggle": "An ordinary press or switch event.",
      "on": "A reported ON input event.",
      "off": "A reported OFF input event.",
      "double_auto": "Use a device double event when supported, otherwise detect two ordinary presses.",
      "double_software": "Combine two ordinary presses within the double-tap window.",
      "double_native": "Use the double event reported by the device.",
      "double": "Use the double event reported by the device.",
      "triple": "Use the device’s reported triple press.",
      "long": "Use the device’s reported hold event. Availability depends on the linked control.",
      "release": "Use the event sent when the held control is released.",
      "rotate": "Use the reported wheel rotation event.",
      "any": "Use any supported event from the selected input mapping.",
    }],
  [["Default fade method", "Fade method"],
    "Choose how a brightness transition is performed.", {
      "auto": "Let LightLayer choose a strategy for the output.",
      "native": "Ask the compatible smart bulb to perform the transition.",
      "hybrid": "Dim the bulb before switching it off.",
      "two_step": "Start at 1% before fading up to the requested brightness.",
      "software": "Send a series of small brightness changes.",
      "instant": "Request an immediate change without a fade.",
    }],
  [["External state changes"],
    "Choose how LightLayer handles changes made outside it.", {
      "adopt": "Adopt physical output changes into the managed light’s state.",
      "ignore": "Keep the managed desired state separate from external changes.",
    }],
  [["On restart"],
    "Choose how the managed light recovers after a restart.", {
      "adopt": "Read the current state from the physical outputs.",
      "restore": "Request the last saved managed state.",
    }],
  [["For state-based inputs"],
    "Choose how physical state changes control the light.", {
      "toggle": "Each genuine transition toggles the managed light.",
      "follow": "The managed light follows the physical ON/OFF position.",
    }],
  [["Physical input mode"],
    "Choose which state transition counts as a press.", {
      "both": "Both ON and OFF transitions count as switch events.",
      "on": "Only the transition to ON counts as a press.",
      "off": "Only the transition to OFF counts as a press.",
    }],
  [["Input polarity"],
    "Interpret the reported input state; this does not change the wiring.", {
      "normal": "Use the reported input polarity.",
      "inverted": "Reverse the interpretation of ON and OFF.",
    }],
  [["Wiring type"],
    "Describe the actual wiring; selecting a type does not change the physical connection.", {
      "auto": "Infer the lighting type from the selected outputs.",
      "SMART_RELAY_NORMAL_LIGHT": "A smart relay switches a conventional light.",
      "SMART_RELAY_SMART_LIGHT": "A smart relay controls the power supply to a smart light.",
      "DIRECT_CONNECT_SMART_LIGHT": "A smart light is permanently powered and controlled electronically.",
      "SMART_LIGHT_WITH_NORMAL_SWITCH": "A normal switch controls power to a smart light.",
    }],
  [["Apply scheme changes"],
    "Choose when the current scheme settings are applied.", {
      "on_turn_on": "Apply the scheme when the light switches on.",
      "continuous": "Update the settings while the light stays on.",
    }],
  [["Resume automatic scheme"],
    "Choose when a manual override ends.", {
      "next_on": "Resume when the light next switches from OFF to ON.",
      "timed": "Resume after the configured hold duration.",
      "manual": "Keep the override until you manually resume the scheme.",
    }],
  [["Time basis"],
    "Choose how lighting periods are scheduled. Solar times use the Home Assistant location.", {
      "fixed": "Use the configured local clock times.",
      "sun": "Use sunrise and sunset plus the configured evening period.",
      "sun_binary": "Use Day when the sun is above the horizon and Night otherwise.",
    }],
  [["Time anchor"],
    "Choose what determines the start of this period.", {
      "clock": "Start at a fixed local clock time.",
      "sunrise": "Start relative to sunrise, with the configured offset.",
      "sunset": "Start relative to sunset, with the configured offset.",
    }],
  [["Between periods"],
    "Choose how settings change from one period to the next.", {
      "step": "Keep the period values fixed until the next period starts.",
      "linear": "Gradually interpolate values between period start times.",
    }],
  [["Sensor behavior"],
    "Choose how occupancy affects the light.", {
      "standard": "Switch on only if the light is off.",
      "presence": "Restore ON and cancel a pending fade-out when someone returns.",
    }],
  [["Curve"],
    "Choose how brightness progresses through the wake-up fade.", {
      "ease_in": "Start slowly and increase the rate of brightening.",
      "linear": "Change brightness at a steady rate.",
    }],
  [["Library recipe updates"],
    "Choose what happens when a newer compatible mapping is available.", {
      "review": "Show proposed changes for review before applying them.",
      "auto": "Allow compatible library updates.",
      "custom": "Keep your selected custom mapping.",
    }],
  [["Visibility policy"],
    "Set the default visibility of used entities. Hidden entities remain enabled and usable.", {
      "zone": "Use each light’s individual visibility settings.",
      "hide": "Hide used entities in Home Assistant.",
      "visible": "Keep used entities visible in Home Assistant.",
    }],
  [["Individual exception"],
    "Override the default visibility policy for this entity.", {
      "inherit": "Follow the default policy.",
      "hide": "Hide this entity in Home Assistant, without disabling it.",
      "visible": "Keep this entity visible even if the default is to hide it.",
    }],
  [["Match conditions", "Additional conditions"],
    "Other fixed IF restrictions still apply.", {
      "all": "Every listed condition must pass.",
      "any": "At least one listed condition must pass.",
    }],
  [["Condition type"],
    "Choose what this IF condition checks before the action runs.", {
      "lightlayer_state": "Check the state of a managed LightLayer light.",
      "state": "Check the state of another Home Assistant entity.",
      "numeric": "Compare a numeric value with a threshold.",
      "time": "Check whether the current local time is within the range.",
    }],
  [["Comparison", "Crosses threshold"],
    "A threshold-crossing trigger runs only when the boundary is crossed. A condition checks the current value.", {
      "is": "The state must match the selected value.",
      "is_not": "The state must differ from the selected value.",
      "equals": "The state must match the selected value.",
      "above": "The numeric value must be greater than the threshold.",
      "below": "The numeric value must be less than the threshold.",
      "at_least": "The value must be equal to or above the threshold.",
      "at_most": "The value must be equal to or below the threshold.",
      "on": "The entity must report ON.",
      "off": "The entity must report OFF.",
    }],
  [["Trigger", "When"],
    "Choose the event that starts the behavior.", {
      "input": "React to a linked physical control and its selected gesture.",
      "entity": "React when the selected entity changes state.",
      "numeric": "React when a numeric value crosses the configured threshold.",
      "time": "Run at the configured local time.",
      "ha_event": "React to the selected Home Assistant event.",
      "home_mode": "React when LightLayer changes to the selected home mode.",
    }],
];

let sentenceSegmenter;
function helpParagraphs(message) {
  // Retain short, focused prose; use sentence boundaries for longer localized
  // descriptions. The fallback keeps abbreviations and decimal values intact.
  if (message.length <= 130) return [message];
  if (typeof Intl.Segmenter === 'function') {
    sentenceSegmenter ??= new Intl.Segmenter(undefined,{granularity:'sentence'});
    return [...sentenceSegmenter.segment(message)]
      .map(part=>part.segment.trim()).filter(Boolean);
  }
  return message.split(/(?<=[.!?])\s+(?=[\p{Lu}])/u).filter(Boolean);
}

function helpLabelText(label) {
  // Wrapped selects contain all their option text: use only the label itself.
  const copy = label.cloneNode(true);
  copy.querySelectorAll('input,select,textarea,button,svg,.picker,.state-combo,.field-help-tip').forEach(el => el.remove());
  return copy.textContent.trim().replace(/\s+/g, ' ');
}
function helpControl(label) {
  const own = label.control || label.querySelector('select,input,textarea');
  if (own) return own;
  const next = label.nextElementSibling;
  return next?.matches('select,input,textarea') ? next : next?.querySelector('select,input,textarea');
}

export function clearFieldHelp(panel) {
  panel._fieldHelpCleanup?.();
  panel._fieldHelpCleanup = null;
}

export function bindFieldHelp(panel) {
  clearFieldHelp(panel);
  const root = panel.shadowRoot, doc = root?.ownerDocument, win = doc?.defaultView;
  if (!win) return;
  const translate = (key, vars) => panel._t(key, vars);
  const topics = new Map(HELP_FIELDS.flatMap(([labels, body]) =>
    labels.map(label => [translate(label).trim().replace(/\s+/g, ' '), body])));
  const selectTopics = new Map(HELP_SELECTS.flatMap(([labels, intro, options]) =>
    labels.map(label => [translate(label).trim().replace(/\s+/g,' '), {intro,options}])));
  const controller = new win.AbortController(), signal = controller.signal;
  const on = (el, event, fn, options={}) => el.addEventListener(event, fn, {...options, signal});
  let active = null, pinned = false, timer = null, index = 0;
  const cancelHide = () => { if (timer !== null) win.clearTimeout(timer); timer = null; };
  const close = () => {
    cancelHide();
    if (!active) return;
    const {button,tip} = active;
    active = null; pinned = false;
    button.setAttribute('aria-expanded','false');
    try { if (tip.matches(':popover-open')) tip.hidePopover(); } catch (_) { /* Older WebView. */ }
    tip.hidden = true;
  };
  const position = () => {
    if (!active) return;
    const {button,tip} = active, anchor = button.getBoundingClientRect();
    const width = doc.documentElement.clientWidth || win.innerWidth;
    const height = doc.documentElement.clientHeight || win.innerHeight;
    if (anchor.bottom < 0 || anchor.top > height || anchor.right < 0 || anchor.left > width) { close(); return; }
    const below = height - anchor.bottom - 8, above = anchor.top - 8, gap = 6;
    tip.style.maxHeight = Math.max(70, Math.min(440, height-16)) + 'px';
    tip.style.maxWidth = Math.max(100,Math.min(360,width-16)) + 'px';
    let bounds = tip.getBoundingClientRect();
    // Prefer the side of the icon so the associated field remains usable.
    // On a narrow viewport choose the larger vertical space instead.
    const right = anchor.right+gap+bounds.width <= width-8;
    const left = anchor.left-gap-bounds.width >= 8;
    let x, top;
    if (right || left) {
      x = right ? anchor.right+gap : anchor.left-gap-bounds.width;
      top = anchor.top;
    } else {
      tip.style.maxHeight = Math.max(70,Math.min(440,Math.max(above,below)-gap))+'px';
      bounds = tip.getBoundingClientRect();
      x = anchor.left;
      top = below >= bounds.height+gap || below >= above ? anchor.bottom+gap : anchor.top-bounds.height-gap;
    }
    tip.style.left = Math.max(8,Math.min(x,width-bounds.width-8)) + 'px';
    tip.style.top = Math.max(8,Math.min(top,height-bounds.height-8)) + 'px';
  };
  const show = (entry, pin=false) => {
    cancelHide();
    if (active !== entry) {
      close();
      active = entry;
      entry.tip.hidden = false;
      if (typeof entry.tip.showPopover === 'function') {
        try { entry.tip.showPopover(); } catch (_) {
          entry.tip.removeAttribute('popover'); // Fixed-position fallback.
        }
      }
      entry.button.setAttribute('aria-expanded','true');
    }
    if (pin) pinned = true;
    position();
  };
  const queueHide = entry => {
    cancelHide();
    if (active !== entry || pinned) return;
    timer = win.setTimeout(() => {
      if (active === entry && !pinned && root.activeElement !== entry.button
          && !entry.button.matches(':hover') && !entry.tip.matches(':hover')) close();
    },180);
  };
  let fieldIndex = 0;
  for (const label of root.querySelectorAll('label')) {
    if (label.closest('.field-help-label')) continue;
    const control = helpControl(label);
    if (!control) continue;
    const title = helpLabelText(label);
    if (!title) continue;
    // Associate plain sibling labels even when no help topic exists.
    if (!label.control && !label.htmlFor && label.nextElementSibling === control &&
        control.matches('select,textarea,input:not([type=hidden])') && !control.labels?.length) {
      if (!control.id) control.id = 'll-field-' + (++fieldIndex);
      if (root.getElementById(control.id) === control) label.htmlFor = control.id;
    }
    let message = topics.get(title);
    let modes = [];
    if (title === translate('Action') && control.tagName === 'SELECT') {
      message = 'Choose what happens when the trigger matches and the IF conditions pass.';
      modes = [...control.options].filter(option => Object.hasOwn(HELP_ACTIONS,option.value)).map(option => ({
        title:option.textContent.trim(), description:HELP_ACTIONS[option.value]
      }));
    }
    if (title === translate('Brightness adjustment mode') && control.tagName === 'SELECT') {
      modes = [...control.options].filter(option => Object.hasOwn(HELP_BRIGHTNESS_MODES,option.value)).map(option => ({
        title:option.textContent.trim(), description:HELP_BRIGHTNESS_MODES[option.value]
      }));
    }
    const selectTopic = selectTopics.get(title);
    if (selectTopic && control.tagName === 'SELECT') {
      const entries = [...(control.options||[])].filter(option => Object.hasOwn(selectTopic.options,option.value)).map(option => ({
        title:option.textContent.trim(), description:selectTopic.options[option.value]
      }));
      if (entries.length) {
        message = selectTopic.intro;
        modes = entries;
      }
    }
    if (!message) continue;
    // Keep the label association and actual input in place. The button is a
    // sibling of the label, not a nested control inside it.
    const wrap = doc.createElement('div');
    wrap.className = 'field-help-label' + (label.contains(control) ? ' field-help-wrapped' : '');
    label.before(wrap);
    wrap.append(label);
    const button = doc.createElement('button');
    button.type = 'button'; button.className = 'field-help-button';
    button.setAttribute('data-field-help','');
    button.setAttribute('aria-label',translate('Help for {0}',{0:title}));
    button.setAttribute('aria-expanded','false');
    button.textContent = '?';
    const tip = doc.createElement('div');
    tip.id = 'lightlayer-field-help-' + (++index);
    tip.className = 'field-help-tip';
    tip.setAttribute('role','tooltip');
    if (typeof tip.showPopover === 'function') tip.setAttribute('popover','manual');
    tip.hidden = true;
    const heading = doc.createElement('strong'); heading.textContent = title; tip.append(heading);
    for (const body of helpParagraphs(translate(message))) {
      const paragraph = doc.createElement('p'); paragraph.textContent = body; tip.append(paragraph);
    }
    if (modes.length) {
      const list = doc.createElement('dl');
      for (const mode of modes) {
        const name = doc.createElement('dt'), description = doc.createElement('dd');
        name.textContent = mode.title; description.textContent = translate(mode.description);
        list.append(name,description);
      }
      tip.append(list);
    }
    button.setAttribute('aria-describedby',tip.id);
    button.setAttribute('aria-controls',tip.id);
    wrap.append(button,tip);
    const entry = {button,tip};
    on(button,'pointerenter',e=>{ if(e.pointerType!=='touch') show(entry); });
    on(button,'pointerleave',()=>queueHide(entry));
    on(tip,'pointerenter',cancelHide);
    on(tip,'pointerleave',()=>queueHide(entry));
    on(button,'focus',()=>show(entry));
    on(button,'blur',()=>queueHide(entry));
    on(button,'click',e=>{
      e.preventDefault(); e.stopPropagation();
      if(active===entry && pinned) close(); else show(entry,true);
    });
  }
  on(doc,'pointerdown',e=>{
    if(active && !e.composedPath().includes(active.button) && !e.composedPath().includes(active.tip)) close();
  },{capture:true});
  on(doc,'keydown',e=>{if(e.key==='Escape'&&active){e.preventDefault();e.stopPropagation();close();}},{capture:true});
  on(root,'scroll',e=>{if(active&&!active.tip.contains(e.target))position();},{capture:true});
  on(win,'resize',position);
  panel._fieldHelpCleanup = () => {close();controller.abort();};
}
