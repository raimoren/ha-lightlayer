"""Virtual light zone engine. Source events and target entities are decoupled.

Does not change a device's electrical detach mode or issue startup commands.
Optionally links a learned physical input to HA switch entities in software.
One in-flight generation owns the output sequence; a new event cancels it.
"""
from __future__ import annotations

from .color_effect import ColorEffect
from .branches import observed, toggle_plan, validate_branches

import asyncio
from contextvars import ContextVar
from uuid import uuid4
from inspect import isawaitable
from collections import deque
from datetime import datetime, timedelta
from functools import partial
import logging
import time
import traceback
from typing import Any, Callable

from homeassistant.components.light import (
    ATTR_BRIGHTNESS, ATTR_COLOR_TEMP_KELVIN, ATTR_TRANSITION,
    ColorMode, LightEntity, LightEntityFeature,
)
from homeassistant.components.mqtt import device_trigger as mqtt_device_trigger
from homeassistant.components import mqtt
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_CALL_SERVICE, STATE_OFF, STATE_ON
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import (async_track_state_change_event, async_track_time_interval,
                                          async_call_later)
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util

from .const import DEFAULTS, DOMAIN, MODE_EVENT
from .light_capabilities import COLOR_MODES_RGB, kelvin_bounds, reported_modes, runtime_capabilities
from .insights import condition_failure, fade_duration
from .runtime import home_mode, journal
from .runtime_entities import notify_runtime
from .input_testing import input_test_active, matches_test_scope
from .verification import OutputFeedback
from .external import ExternalChanges, ATTRS, differences, policy
from .privacy import public_activity, public_verification
from .discovery import source_identity, gesture_source_key
from .gesture_events import exposed_gestures, publish_gesture, register_gesture_inputs
from .tasmota_wizard import TasmotaGesture
from .z2m_input import action_from_message
from .rules import LINKED_ACTIONS, TIMED_ACTIONS, input_matches, entity_matches, time_matches
from .rule_actions import recursive_action, run_rule_actions
from .rule_conditions import condition_entity_ids, snapshot_conditions, threshold_value
from .rule_dispatch import RuleDispatch
from .native_groups import find_group, subscribe_inventory
from .light_capabilities import reported_modes
from .shared_model import materialize_channels, normalize_shared_profiles, normalize_shared_rules
from .behaviors import normalize_behaviors, motion_runtime_settings
from .behavior_runtime import BehaviorEngine
from .guided_test import GuidedTest
from .logic import (
    action_intent, clamp, debounce_accept,
    independent_sources, light_command, scaled_profile, valid_transition,
    validate_channel_targets, managed_output_conflicts,
)

_LOGGER = logging.getLogger(__name__)

# Legacy local Double rules also use automatic recognition. Shared rules keep
# their existing routing and native-only semantics.
_DOUBLE_GESTURES = frozenset(('double', 'double_auto', 'double_software', 'double_native'))
_SOFTWARE_DOUBLE_GESTURES = frozenset(('double', 'double_auto', 'double_software'))
_NATIVE_DOUBLE_GESTURES = frozenset(('double', 'double_auto', 'double_native'))
_SLEEP_ATTRIBUTES = ('brightness', 'color_temp_kelvin', 'color_temp', 'hs_color', 'rgb_color',
                     'rgbw_color', 'rgbww_color', 'xy_color', 'effect', 'color_mode')


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    data = {**entry.data, **entry.options}
    channels = data['managed_lights']
    channels = [{**z, 'behaviors': normalize_behaviors(z.get('behaviors', []), z)} for z in channels]
    for channel in channels:
        validate_branches(channel)
    conflict = validate_channel_targets(channels)
    if conflict:
        _LOGGER.error('Refusing unsafe or invalid zone wiring for %s: %s', entry.entry_id, conflict)
        raise ValueError(f'Unsafe LightLayer configuration: {conflict}')
    from homeassistant.helpers import entity_registry as er
    generated = managed_output_conflicts(channels, er.async_get(hass).async_get)
    if generated:
        raise ValueError('Generated LightLayer entities cannot be physical outputs: ' + ', '.join(generated))
    shared_rules = normalize_shared_rules(data.get('shared_behaviors', []), channels)
    shared_profiles = normalize_shared_profiles(data.get('lighting_schemes', []), channels, DEFAULTS)
    effective_channels = materialize_channels(channels, shared_rules, shared_profiles)
    from .control_validation import validate_control_routes
    controls = []
    if data.get('standalone_controls'):
        from .panel_api import _normalized_controls
        controls = _normalized_controls(data['standalone_controls'], channels)
    validate_control_routes(data, channels + controls, er.async_get(hass))
    enabled_rules = [r for channel in effective_channels + controls for r in channel.get('rules', []) if r.get('enabled', True)]
    dispatch = (RuleDispatch(hass.states.get, condition_entity_ids(enabled_rules), dt_util.now, callback)
                if any(r.get('when', {}).get('conditions') for r in enabled_rules) else None)
    # A shared rule suppresses its owner's default toggle and copies the input
    # to its targets. Only the original linked control owns event exposure.
    zones = [SmartZone(hass, entry.entry_id, {**DEFAULTS, **channel}, dispatch=dispatch,
                       gesture_settings=original)
             for original, channel in zip(channels, effective_channels, strict=True)]
    runtime = hass.data.setdefault(DOMAIN, {})
    if controls:
        # Only attach physical input listeners. No LightEntity registration,
        # state restoration, occupancy timers or output listeners for controls.
        standalone = [SmartZone(hass, entry.entry_id, c, dispatch=dispatch) for c in controls if c['management_enabled']]
        def detach():
            for control in runtime.get('_standalone', {}).pop(entry.entry_id, []):
                control._stop_runtime()
        runtime.setdefault('_standalone', {})[entry.entry_id] = standalone
        entry.async_on_unload(detach)
        try:
            for control in standalone:
                control._needs_adopt = False
                control._accept_inputs_after = time.monotonic() + control._settings['startup_ignore_seconds']
                await control._attach_inputs()
        except BaseException:
            detach()
            raise
    runtime[entry.entry_id] = zones
    prefix = f'{DOMAIN}:{entry.entry_id}:branch:'
    children = [BranchLight(zone, row, prefix) for zone in zones
                for row in zone._branches if row['expose']]
    active = {child._attr_unique_id for child in children}
    registry = er.async_get(hass)
    for row in er.async_entries_for_config_entry(registry, entry.entry_id):
        if (row.platform == DOMAIN and row.domain == 'light' and
                row.unique_id.startswith(prefix) and row.unique_id not in active):
            registry.async_remove(row.entity_id)
    async_add_entities([*zones, *children])


class SmartZone(LightEntity, RestoreEntity):
    _attr_should_poll = False
    _attr_min_color_temp_kelvin = 1800
    _attr_max_color_temp_kelvin = 10000
    _attr_has_entity_name = False

    def __init__(self, hass: HomeAssistant, entry_id: str, settings: dict, *,
                 dispatch=None, gesture_settings=None) -> None:
        settings = motion_runtime_settings({**DEFAULTS, **settings})
        self.hass = hass
        self._entry_id = entry_id
        self._rule_dispatch = dispatch
        self._press_trace = ContextVar('lightlayer_press', default=None)
        self._press_contexts = deque(maxlen=64)
        self._measuring = {}
        self._single_history = {}
        self._settings = settings
        primary = settings.get('motion_entity')
        self._motion_snapshot = None
        self._motion_ids = [primary, *settings.get('motion_additional', [])] if primary else []
        self._motion_required = (len(self._motion_ids) if settings.get('motion_match') == 'all'
                                 else settings.get('motion_minimum', 1) if settings.get('motion_match') == 'minimum'
                                 else 1)
        self._motion_identity = (primary if len(self._motion_ids) <= 1 else
                                 str(self._motion_required) + ':' + ','.join(sorted(self._motion_ids)))
        self._lights: list[str] = list(settings.get('lights', []))
        # Each relay output must be an independently addressable HA switch entity.
        # Never bind the same entity as both a physical state input and an output.
        self._relay_outputs: list[str] = list(settings.get('relay_outputs', []))
        self._branches = settings.get('branches', [])
        self._branch_lock = asyncio.Lock()
        self._branch_plan = {}
        self._branch_locks = {eid: asyncio.Lock() for eid in self._relay_outputs} if self._branches else {}
        self._relay_lock = asyncio.Lock()
        self._state_reconcile_cancel = None
        self._output_intents: dict[str, dict] = {}
        self._output_repair_task = None
        self._attr_unique_id = f'{DOMAIN}_{entry_id}_{settings.get("key", "l1")}'
        self._attr_name = settings.get('name', 'Smart lights')
        self._scene_owner = None
        self._desired_on = False
        self._needs_adopt = settings.get('startup_policy', 'adopt') == 'adopt'
        self._brightness_pct = int(settings['day_brightness'])
        self._kelvin = int(settings['day_kelvin'])
        self._profile = ''
        self._manual_until = 0.0
        self._scheme_hold: dict[str, float] = {}
        self._scheme_hold_reason = None
        self._scheme_rgb = None
        self._lux_sample = None
        self._scheme_last_values = None
        self._schedule_cache = None
        self._lux_period = None
        self._scheme_resume_pending = False
        self._own_output_contexts: deque[str] = deque(maxlen=256)
        self._feedback = OutputFeedback()
        self._external = ExternalChanges(self)
        self._verification: dict[str, dict] = {}
        self._profile_refresh_generation = -1
        self._last_event: dict[str, float] = {}
        self._last_fade_decisions: dict[str, dict] = {}
        self._last_gesture_decisions: dict[str, dict] = {}
        self._last_synthetic_double: dict[str, float] = {}
        self._pending_presses: dict[str, tuple[Callable[[], None], str, str, float]] = {}
        self._slow_off_generation = -1
        self._hold_off = False
        self._sleep_deadline: float | None = None
        self._sleep_end_at: str | None = None
        self._sleep_status = 'idle'
        self._sleep_cancel_reason: str | None = None
        self._sleep_contexts: set[str] = set()
        self._sleep_expected: dict[str, dict] = {}
        self._rules: list[dict] = list(settings.get('rules', []))
        self._rule_last_fired: dict[str, float] = {}
        self._next_dim_direction: dict[tuple[str, str], int] = {}
        self._step_hold_sessions: dict[str, dict] = {}
        self._rule_daily: dict[str, str] = {}
        self._rule_only_sources: set[str] = set(settings.get('_rule_only_sources', []))
        self._gesture_endpoints = exposed_gestures(settings if gesture_settings is None else gesture_settings)
        self._accept_inputs_after = 0.0
        self._suppressed = 0
        self._generation = 0
        self._scheme_color_override: tuple[int, bool] | None = None
        self._suppress_target_until = 0.0
        self._active_task: asyncio.Task | None = None
        self._active_reason = None
        self._rule_service_tasks: set[asyncio.Task] = set()
        self._pending_timed_off: object | None = None
        self._motion_task: asyncio.Task | None = None
        self._occupancy_started = None
        self._occupancy_cancel = None
        self._occupancy_locked = False
        self._resume_cancel = self._recovery_cancel = None
        self._occupancy_epoch = 0
        self._last_lux = None
        self._automation_pauses = {}
        self._occupancy_suspended_until = 0.0
        self._motion_vacant_since = None
        self._motion_current_timeout = float(self._settings.get('motion_timeout',120))
        self._motion_recent_off = None
        self._bridge_inventory = None
        self._unsubscribe: list = []
        self._tasmota_decoders = {}
        self._events: deque[dict] = deque(maxlen=20)
        self._last_request = self._last_block = self._request_rule = None
        self._vacancy_deadline = None
        self._failures: dict[str, int] = {}
        self._error: str | None = None
        self._last_input_at: str | None = None
        self._is_added = False
        self._behaviors = BehaviorEngine(self, settings.get('behaviors', []))
        self._color_effect = ColorEffect(self)
        self._wake_test = GuidedTest(self)
        self._hold_dim = None
        self._held_control = None

    @property
    def management_enabled(self) -> bool:
        return self._settings.get('management_enabled', True) is not False

    @callback
    def set_management_enabled(self, enabled: bool) -> None:
        """Pause this light's automation without changing its physical power or HA entity."""
        if self.management_enabled == enabled:
            return
        self._settings['management_enabled'] = enabled
        if not enabled:
            if self._scene_owner:
                self._scene_owner.interrupt(self,'paused')
            self._cancel_occupancy_limit()
            self._cancel_presence_checks()
            self._wake_test.interrupt()
            self._color_effect.stop('paused')
            self._stop_hold_dim('management_disabled', clear=True)
            self._step_hold_sessions.clear()
            self._cancel_pending_presses('management_disabled')
            self._behaviors.close()
            self.cancel_sleep_fade('management_disabled')
            for task in self._rule_service_tasks:
                task.cancel()
            if self._motion_task and not self._motion_task.done():
                self._motion_task.cancel()
            if self._active_task and not self._active_task.done() and self._active_reason != 'virtual_light':
                self._generation += 1
                self._cancel_pending_verification()
                self._active_task.cancel()
                self._active_task = None
                self._suppress_target_until = 0
                self._sync_from_targets()
        else:
            # Recreate effect subscriptions and timers; do not replay presses or missed times.
            self._accept_inputs_after = time.monotonic() + float(self._settings.get('startup_ignore_seconds', 2))
            self._behaviors = BehaviorEngine(self, self._settings.get('behaviors', []))
            if self._is_added:
                self._behaviors.start()
        self._record('management_enabled' if enabled else 'management_disabled')

    def _run_rule_service(self, rule, actions, reason, pending_output=None):
        # A newer request must win even if an earlier HA call returns first.
        timer_request = None
        if any(action['type'] in TIMED_ACTIONS for action in actions):
            timer_request = self._pending_timed_off = object()
        task = self.hass.async_create_task(run_rule_actions(
            self, rule, actions, reason, pending_output=pending_output, generation=self._generation,
            timer_request=timer_request))
        self._rule_service_tasks.add(task)
        task.add_done_callback(self._rule_service_tasks.discard)

    @property
    def is_on(self) -> bool:
        # The command intent is separate from the reported physical state.
        if self._is_added and self._follow_power():
            return self._observed_state() == STATE_ON
        return self._desired_on

    @property
    def available(self) -> bool:
        # Keep the virtual control usable when a known supply relay can restore power.
        return (not self._is_added or self._observed_state() != 'unknown'
                or any(not self._is_missing(eid) for eid in self._relay_outputs))

    def _powered(self, entity_id):
        if not self._branches:
            return all(self.hass.states.is_state(r, STATE_ON) for r in self._relay_outputs)
        return all(not b['relay'] or self.hass.states.is_state(b['relay'], STATE_ON)
                   for b in self._branches if entity_id in b['lights'])

    def _branch_states(self):
        running = self._active_task and not self._active_task.done()
        return [self._branch_plan[b['id']] if running and b['id'] in self._branch_plan
                else observed(self.hass, b) == STATE_ON for b in self._branches]

    def _toggle_branches(self, **kwargs):
        plan = toggle_plan(self._branches, self._settings.get('branch_toggle','any'), self._branch_states())
        self._set_desired(any(plan.values()), branch_plan=plan, **kwargs)

    async def async_toggle(self, **kwargs):
        if self._branches:
            self._toggle_branches(transition=kwargs.get(ATTR_TRANSITION))
        else:
            await super().async_toggle(**kwargs)

    def _observed_state(self) -> str:
        if self._branches:
            states = [observed(self.hass, row) for row in self._branches]
            return STATE_ON if STATE_ON in states else STATE_OFF if STATE_OFF in states else 'unknown'
        if self._lights and self._relay_outputs and all(
                self.hass.states.is_state(eid, STATE_OFF) for eid in self._relay_outputs):
            return STATE_OFF
        states = [self.hass.states.get(eid) for eid in (self._lights or self._relay_outputs)]
        if any(st is not None and st.state == STATE_ON for st in states):
            return STATE_ON
        if states and all(st is not None and st.state == STATE_OFF for st in states):
            return STATE_OFF
        return 'unknown'

    def _keep_relay_power(self) -> bool:
        return bool(self._lights and self._settings.get('keep_relay_power', False))

    @staticmethod
    def _reported_modes(state) -> set[str]:
        """Use explicit HA capabilities, not the mere presence of a null attribute."""
        return reported_modes(state)

    @property
    def supported_color_modes(self) -> set[ColorMode]:
        if not self._lights:
            return {ColorMode.ONOFF}
        known = []
        for eid in self._lights:
            modes = self._reported_modes(self.hass.states.get(eid))
            tuning = self._settings.get('per_light', {}).get(eid, {})
            if 'cap_brightness' in tuning or 'cap_temperature' in tuning:
                dim, temp, _ = self._capabilities(eid)
                if temp:
                    modes = {'color_temp'}
                elif dim:
                    modes = {'brightness'}
                elif modes or 'cap_brightness' in tuning:
                    modes = {'onoff'}
            known.append(modes)
        known = [modes for modes in known if modes]
        color_enabled = self._settings.get('set_color_temperature', True)
        if known:
            if color_enabled and any('color_temp' in modes for modes in known):
                return {ColorMode.COLOR_TEMP}
            if any(modes - {'onoff'} for modes in known):
                return {ColorMode.BRIGHTNESS}
            return {ColorMode.ONOFF}
        # HA may not have loaded the hardware yet. Preserve the configured
        # interface until authoritative capabilities become available.
        return {ColorMode.COLOR_TEMP if color_enabled else ColorMode.BRIGHTNESS}

    @property
    def supported_features(self) -> LightEntityFeature:
        return (LightEntityFeature(0) if self.supported_color_modes == {ColorMode.ONOFF}
                else LightEntityFeature.TRANSITION)

    @property
    def brightness(self) -> int | None:
        if self.supported_color_modes == {ColorMode.ONOFF} or not self.is_on:
            return None
        return round(clamp(self._brightness_pct * 255 / 100, 1, 255))

    @property
    def color_mode(self) -> ColorMode | None:
        return next(iter(self.supported_color_modes)) if self.is_on else None

    @property
    def color_temp_kelvin(self) -> int | None:
        return self._kelvin if self.is_on and ColorMode.COLOR_TEMP in self.supported_color_modes else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            'management_enabled': self.management_enabled,
            'lightlayer_controller': self._entry_id,
            'desired_state': 'on' if self._desired_on else 'off',
            'observed_state': self._observed_state(),
            'keep_relay_power': self._keep_relay_power(),
            **self._sleep_snapshot(),
            'target_lights': self._lights,
            'relay_outputs': self._relay_outputs,
            'relay_states': {relay: (self.hass.states.get(relay).state
                                    if self.hass.states.get(relay) else 'unavailable')
                             for relay in self._relay_outputs},
            'input_count': len(self._settings.get('sources', [])),
            'active_behavior': self._behaviors.active['name'] if self._behaviors.active else None,
            'enabled_rules': sum(bool(r.get('enabled', True)) for r in self._rules),
            'input_verification': self._settings.get('verification', 'legacy'),
            'active_profile': self._profile,
            'last_input': self._last_input_at,
            'last_error': 'Output or control error — see Activity history' if self._error else None,
            'unavailable_targets': [light for light in self._lights if self._is_missing(light)],
            'ignored_input_count': self._suppressed,
            'external_change_at': getattr(self, '_last_external_change', None),
            'last_light_request': self._last_request,
            'last_blocked_request': self._last_block,
            'winning_scene': getattr(self._scene_owner, 'winners', {}).get(self),
            'vacancy_off_at': self._vacancy_deadline if self._motion_task and not (
                self._motion_task.done() or self._motion_task.cancelling()) else None,
            'recent_activity': public_activity(list(self._events)[-8:]),
            'last_fade_decisions': self._last_fade_decisions.copy(),
            'last_gesture_decisions': {rid: {k: v for k, v in decision.items() if k != 'source'}
                                       for rid, decision in self._last_gesture_decisions.items()},
            'pending_press_count': len(self._pending_presses),
            'output_sequence_running': bool(self._active_task and not self._active_task.done()),
            'manual_override_active': time.monotonic() < self._manual_until or bool(self._held_scheme_attributes()),
            'automation_pauses': {
                key: -1 if cancel is None else max(1, round(end - time.monotonic()))
                for key, (end, cancel) in self._automation_pauses.items()
            },
            **self._scheme_status(), 'output_verification': public_verification(self._verification),
            'external_warning': self._external.warning(),
            'channel': self._settings.get('key', 'l1'),
            **self._behavior_summary(),
            'occupancy_mode': self._settings.get('motion_mode', 'standard'),
            **self._occupancy_status(), **self._presence_summary(),
        }

    def diagnostic_snapshot(self) -> dict:
        return {'name': self._attr_name, 'key': self._settings.get('key'),
                'state': 'on' if self.is_on else 'off',
                'observed_state': self._observed_state(), 'desired_state': 'on' if self._desired_on else 'off',
                **self._sleep_snapshot(),
                'profile': self._profile, 'targets': self._lights,
                **self._scheme_status(), **self._occupancy_status(), 'output_verification': dict(self._verification),
                'output_feedback': self._feedback.snapshot(),
                'external_changes': self._external.snapshot(),
                'relay_outputs': self._relay_outputs,
                'relay_states': {relay: (state.state if (state := self.hass.states.get(relay)) else 'missing')
                                 for relay in self._relay_outputs},
                'failures': self._failures, 'last_error': self._error,
                'ignored_events': self._suppressed, 'events': list(self._events),
                'last_fade_decisions': self._last_fade_decisions.copy(),
                'last_gesture_decisions': self._last_gesture_decisions.copy(),
                **self._behavior_summary()}

    def _behavior_summary(self) -> dict[str, Any]:
        """Expose actual modular effect status; no legacy flat alert state."""
        engine = self._behaviors
        active = engine.active
        wakeups = [r for r in engine.rules if r['type'] == 'wake_up']
        status = ('holding' if engine.holding else 'running' if active and active['type'] == 'wake_up'
                  else 'scheduled' if engine.timers else 'ready' if wakeups else 'disabled')
        return {'wake_up_status': status,
                'wake_up_next_alarm': min((engine.keys[rid] for rid in engine.timers
                                           if engine.keys.get(rid)), default=None),
                'behaviors': engine.statuses()}

    def gesture_debug_snapshot(self) -> dict:
        now = time.monotonic()
        return {
            'generation': self._generation, 'added_to_ha': self._is_added,
            'startup_ignore_remaining_ms': max(0, round((self._accept_inputs_after - now) * 1000)),
            'last_input_at': self._last_input_at,
            'pending_presses': [{'family': key, 'source': item[1], 'intent': item[2],
                                 'age_ms': round((now - item[3]) * 1000)}
                                for key, item in self._pending_presses.items()],
            'last_event_age_ms': {key: round((now - at) * 1000) for key, at in self._last_event.items()},
            'rule_only_sources': sorted(self._rule_only_sources),
            'effective_rules': self._rules,
            'subscription_count': len(self._unsubscribe),
            'output_task_running': bool(self._active_task and not self._active_task.done()),
        }

    def _record(self, event: str, *, publish: bool = True, **detail: Any) -> None:
        trace = self._press_trace.get()
        if trace:
            detail.update(press_id=trace[0], offset_ms=round((time.monotonic()-trace[1])*1000, 1))
        item = {'at': dt_util.utcnow().isoformat(), 'event': event, **detail}
        self._events.append(item)
        if event == 'external_change_adopted':
            self._last_external_change = item['at']
        if event in ('desired_state', 'external_light_state_adopted', 'behavior_wakeup_completed'):
            self._last_request = public_activity([item])[0]
            if event == 'desired_state' and self._request_rule:
                self._last_request['rule'] = self._request_rule['name'][:90]
            if event == 'desired_state' and detail.get('reason') in ('scene', 'occupancy_limit', 'wake_hold_expired'):
                self._last_request['reason'] = detail['reason']
        elif event in ('motion_ignored_manual_override', 'motion_ignored_suspended',
                       'motion_ignored_priority', 'motion_ignored_bright_room', 'motion_ignored_missing_lux',
                       'lux_threshold_unavailable', 'rule_cooldown_skipped', 'rule_condition_skipped',
                       'behavior_wakeup_skipped', 'behavior_skipped', 'scene_request_blocked'):
            self._last_block = public_activity([item])[0]
            # Do not publish arbitrary condition strings, alarm data or entity IDs.
            failure = detail.get('condition', '')
            if isinstance(failure, str) and failure.startswith('condition '):
                index = failure.split(':', 1)[0].split()[-1]
                if index.isdecimal() and len(index) <= 3:
                    self._last_block['index'] = int(index)
            if failure == 'conditions: none matched':
                self._last_block['condition'] = 'none_matched'
            if detail.get('reason') in ('another_behavior_active', 'manual_override',
                    'startup_state_unknown', 'lights_already_on_or_unavailable',
                    'no_dimmable_light', 'alarm_elapsed', 'start_missed'):
                self._last_block['reason'] = detail['reason']
        notify_runtime(self, event, **detail)
        activity = journal(self.hass, self._entry_id)
        if activity:
            activity.append({**item, 'zone': self._settings.get('key'), 'zone_name': self._attr_name, 'generation': self._generation})
        if publish and self._is_added:
            try:
                self.async_write_ha_state()
            except Exception:
                _LOGGER.exception('Unable to publish LightLayer activity for %s', self._attr_name)

    def _is_missing(self, light: str) -> bool:
        state = self.hass.states.get(light)
        return state is None or state.state not in (STATE_ON, STATE_OFF)

    def _follow_power(self):
        return policy(self._settings, self._observed_state()) == 'adopt'

    def _sync_from_targets(self) -> bool:
        observed = self._observed_state()
        if observed == 'unknown':
            return False
        if observed == STATE_OFF:
            self._cancel_occupancy_limit()
        self._desired_on = observed == STATE_ON
        return True

    def _reconcile_idle(self, *, force=False) -> None:
        if (not self._follow_power()
                or self._hold_dim or self._sleep_active or self._behaviors.active or self._behaviors.restoring
                or (self._active_task and not self._active_task.done())):
            return
        if not force and time.monotonic() < self._suppress_target_until:
            return
        if any(intent["generation"] == self._generation and not intent["confirmed"]
               for intent in self._output_intents.values()):
            return  # A failed acknowledgement is not a new external command.
        old = self._desired_on
        if self._sync_from_targets():
            self._needs_adopt = False
            self._sleep_sync_brightness()
            if old != self._desired_on:
                self._record('external_light_state_adopted', observed_state=self._observed_state())
        elif self._observed_state() == 'unknown':
            # Never let an unconfirmed ON intent block the next physical toggle.
            self._desired_on = False
        self._publish_runtime_status()

    def _schedule_state_reconcile(self) -> None:
        if not self._is_added:
            return
        if self._state_reconcile_cancel:
            self._state_reconcile_cancel()
        generation = self._generation
        @callback
        def reconcile(_now):
            self._state_reconcile_cancel = None
            if generation == self._generation:
                self._check_output_intents()
                self._reconcile_idle(force=True)
                # Recheck even the last retry after its feedback window.
                if any(i['generation'] == generation and (not i['confirmed'] or i.get('settling'))
                       and i['ready'] > time.monotonic() for i in self._output_intents.values()):
                    self._schedule_state_reconcile()
        now = time.monotonic()
        ready = min((i['ready'] for i in self._output_intents.values()
                     if i['generation'] == generation and (not i['confirmed'] or i.get('settling')) and i['ready'] > now),
                    default=now)
        self._state_reconcile_cancel = async_call_later(
            self.hass, max(0, max(self._suppress_target_until, ready) - now), reconcile)

    async def _listen_rule_trigger(self, key, connect, receiver):
        """Share exact input subscriptions only when an additional IF guard exists."""
        if self._rule_dispatch is not None:
            unsub = await self._rule_dispatch.subscribe(key, connect, receiver)
        else:
            result = connect(receiver)
            unsub = await result if isawaitable(result) else result
        self._unsubscribe.append(unsub)

    async def _attach_inputs(self) -> None:
        attached = set()
        def mark_attached(source):
            signature = source_identity(source)
            attached.add(signature)
            self._record('input_attached', source=signature)

        sources=independent_sources(self._settings.get('sources', []))
        tasmota_groups={}
        for source in sources:
            if source['kind']=='tasmota_action':
                tasmota_groups.setdefault(gesture_source_key(source),[]).append(source)
        for family, group in tasmota_groups.items():
            base=group[0]
            decoder=TasmotaGesture(base['subtype'][-1])
            self._tasmota_decoders[family]=decoder
            by_action={s['subtype']:s for s in group}
            @callback
            def on_tasmota(message, decoder=decoder, base=base, by_action=by_action):
                if (not self.management_enabled or input_test_active(self.hass,base)
                        or time.monotonic()<self._accept_inputs_after):
                    decoder.reset()
                    return
                action=decoder.feed(message,time.monotonic())
                if action in by_action:
                    self._receive_source(by_action[action],action)
            try:
                await self._listen_rule_trigger(('tasmota_topic', base['topic']),
                                               lambda cb: mqtt.async_subscribe(self.hass, base['topic'], cb), on_tasmota)
                for source in group:
                    mark_attached(source)
            except Exception:
                _LOGGER.exception('Unable to attach Tasmota dimmer input')
                for source in group:
                    self._record('input_attach_failed',source=source_identity(source))
        for source in sources:
            if source.get('kind') == 'mqtt_device':
                cfg = {'platform': 'device', 'domain': 'mqtt', 'type': 'action',
                       'device_id': source['device_id'], 'subtype': source['subtype']}
                @callback
                def on_mqtt(_run_variables, item=source) -> None:
                    trigger = _run_variables.get('trigger') if isinstance(_run_variables, dict) else None
                    if isinstance(trigger, dict) and trigger.get('retain'):
                        return
                    self._receive_source(item, item['subtype'])
                try:
                    await self._listen_rule_trigger(('mqtt_device', source_identity(source)),
                        lambda cb: mqtt_device_trigger.async_attach_trigger(
                            self.hass, cfg, cb,
                            {'name': self._attr_name, 'trigger_data': {'id': 'lightlayer', 'idx': 0}}),
                        on_mqtt)
                    mark_attached(source)
                except Exception as exc:  # noqa: BLE001 - preserve other input subscriptions
                    self._record('input_attach_failed', source=source_identity(source), error=str(exc))
                    _LOGGER.exception('Unable to attach input %s', source)
            elif source.get('kind') == 'z2m_action':
                @callback
                def on_z2m_message(message, item=source) -> None:
                    action = action_from_message(message)
                    if action == item.get('subtype'):
                        self._receive_source(item, action)
                try:
                    await self._listen_rule_trigger(('z2m_topic', source['topic']),
                        lambda cb: mqtt.async_subscribe(self.hass, source['topic'], cb), on_z2m_message)
                    mark_attached(source)
                except Exception as exc:  # noqa: BLE001 - report unhealthy source
                    self._record('input_attach_failed', source=source.get('topic'), error=str(exc))
                    _LOGGER.exception('Unable to attach Zigbee2MQTT input %s', source)
            elif source.get('entity_id'):
                if source['entity_id'].startswith('event.'):
                    from homeassistant.helpers import entity_registry as er
                    row = er.async_get(self.hass).async_get(source['entity_id'])
                    if row and row.platform == DOMAIN:
                        self._record('input_attach_failed', source=source_identity(source))
                        continue
                @callback
                def on_state(event, item=source, attached_at=dt_util.utcnow()) -> None:
                    old = event.data.get('old_state')
                    new = event.data.get('new_state')
                    if old is None or new is None:
                        return
                    if item['kind'] == 'entity':
                        if valid_transition(old.state, new.state):
                            self._receive_source(item, new.state)
                    elif (old.state != 'unavailable'
                          and new.state not in ('unknown', 'unavailable')
                          and old.state != new.state):
                        if old.state == 'unknown':
                            # Before a first press HA has no event timestamp.
                            # Reject restored history and events from startup.
                            try:
                                occurred = datetime.fromisoformat(new.state)
                                age = (dt_util.utcnow() - occurred).total_seconds()
                            except (TypeError, ValueError, OverflowError):
                                return
                            if occurred < attached_at or not 0 <= age <= min(5, time.monotonic() - self._accept_inputs_after):
                                return
                        etype = new.attributes.get('event_type')
                        if etype and (not item.get('event_type') or etype == item['event_type']):
                            if item.get('button') and str(new.attributes.get('button', '')) != str(item['button']):
                                return
                            self._receive_source(item, str(etype))
                await self._listen_rule_trigger(('state', source['entity_id']),
                    lambda cb: async_track_state_change_event(self.hass, [source['entity_id']], cb), on_state)
                mark_attached(source)
        if self._gesture_endpoints:
            self._unsubscribe.append(register_gesture_inputs(self, attached))

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._is_added = True
        self._accept_inputs_after = time.monotonic() + float(self._settings.get('startup_ignore_seconds', 2))
        if self._settings.get('native_group_commands') and len(self._lights) > 1:
            try:
                self._bridge_inventory = await subscribe_inventory(self.hass, self._lights, self._unsubscribe)
            except Exception:
                _LOGGER.debug('Group inventory unavailable', exc_info=True)
        previous = await self.async_get_last_state()
        if previous is not None and previous.state in (STATE_ON, STATE_OFF):
            self._desired_on = previous.state == STATE_ON
            if previous.attributes.get('brightness') is not None:
                self._brightness_pct = round(previous.attributes['brightness'] / 255 * 100)
            if previous.attributes.get('color_temp_kelvin') is not None:
                self._kelvin = int(previous.attributes['color_temp_kelvin'])
        if self._needs_adopt and self._sync_from_targets():
            self._needs_adopt = False
        self._profile = self._current_profile()
        p = self._schedule_values()
        self._scheme_last_values = (p.brightness, p.kelvin if self._settings.get('set_color_temperature') else None, p.rgb)

        await self._attach_inputs()

        # Additional declarative trigger routes. Event subscriptions are scoped to
        # this zone, registered once, and removed on unloading the entity.
        for rule in self._rules:
            if not rule.get('enabled', True):
                continue
            trig = rule['trigger']
            if trig['type'] in ('entity', 'numeric'):
                @callback
                def on_rule_entity(event, item=rule):
                    if time.monotonic() < self._accept_inputs_after:
                        return
                    before = event.data.get('old_state')
                    after = event.data.get('new_state')
                    if before is None or after is None:
                        return
                    if entity_matches(item['trigger'], before.state, after.state, self.hass.states):
                        source = {'kind':'entity', 'entity_id':item['trigger']['entity_id']}
                        if input_test_active(self.hass, source):
                            self._record('input_test_suppressed', source=source_identity(source), action=after.state)
                            return
                        self._fire_rule(item, reason='entity')
                await self._listen_rule_trigger(('state', trig['entity_id']),
                    lambda cb: async_track_state_change_event(self.hass, [trig['entity_id']], cb), on_rule_entity)
            elif trig['type'] == 'ha_event':
                @callback
                def on_rule_event(event, item=rule):
                    if time.monotonic() < self._accept_inputs_after:
                        return
                    rule_trigger = item['trigger']
                    field = rule_trigger.get('field')
                    if field and str(event.data.get(field, '')) != rule_trigger.get('equals', ''):
                        return
                    if (input_test_active(self.hass, {'kind':'mqtt_device','device_id':event.data.get('device_id')})
                            or input_test_active(self.hass, {'kind':'event','entity_id':event.data.get('entity_id')})):
                        self._record('input_test_suppressed', action='event')
                        return
                    self._fire_rule(item, reason='event')
                await self._listen_rule_trigger(('event', trig['event_type']),
                    lambda cb: self.hass.bus.async_listen(trig['event_type'], cb), on_rule_event)

        media_rules = [r for r in self._rules if r.get('enabled', True) and r['trigger']['type'] == 'media']
        if media_rules:
            from .media import MediaSession
            session = MediaSession(self, media_rules,
                lambda delay, fn: async_call_later(self.hass, delay, callback(lambda now: fn(now))))
            @callback
            def media_changed(event):
                session.change(event)
            await self._listen_rule_trigger(('media',),
                lambda cb: self.hass.bus.async_listen('state_changed', cb), media_changed)
            self._unsubscribe.append(session.close)

        mode_rules = [r for r in self._rules if r.get('enabled', True)
                      and r['trigger']['type'] == 'home_mode']
        if mode_rules:
            @callback
            def on_mode(event):
                current = home_mode(self.hass.config_entries.async_get_entry(self._entry_id))
                if (event.data.get('entry_id') != self._entry_id or event.data.get('mode') != current
                        or event.data.get('old_mode') == current
                        or time.monotonic() < self._accept_inputs_after):
                    return
                for item in mode_rules:
                    if item['trigger']['mode'] == current and self._fire_rule(item, reason='home_mode'):
                        break
            await self._listen_rule_trigger(('event', MODE_EVENT),
                lambda cb: self.hass.bus.async_listen(MODE_EVENT, cb), on_mode)

        self._unsubscribe.append(async_track_state_change_event(
            self.hass, [*self._lights, *self._relay_outputs], self._target_changed))
        self._unsubscribe.append(self.hass.bus.async_listen(EVENT_CALL_SERVICE, self._sleep_service_called))
        motion = self._settings.get('motion_entity')
        if motion:
            if len(self._motion_ids) > 1:
                self._motion_snapshot = self._presence_readings()
            if previous is not None:
                self._restore_occupancy_limit(previous.attributes)
            self._unsubscribe.append(async_track_state_change_event(
                self.hass, self._motion_ids, self._motion_changed))
            lux = self._settings.get('lux_entity')
            if lux and self._settings.get('lux_fallback') == 'recent':
                self._read_lux(self.hass.states.get(lux))
                self._unsubscribe.append(async_track_state_change_event(
                    self.hass, [lux], self._lux_changed))
            sensor = self.hass.states.get(motion)
            self._record('motion_input_attached', source=motion,
                         state=sensor.state if sensor is not None else 'missing')
        self._unsubscribe.append(async_track_time_interval(
            self.hass, self._periodic, timedelta(minutes=1)))
        if self.management_enabled:
            self._behaviors.start()
        notify_runtime(self)
        self.async_write_ha_state()
        # Entity registration may finish after the platform setup returns.
        # Reconcile once the virtual replacement is actually registered.
        if self._settings.get('hide_managed_lights') or self._settings.get('hide_managed_relays'):
            from .visibility import async_sync_visibility
            try:
                await async_sync_visibility(self.hass)
            except Exception:
                _LOGGER.warning('Could not apply managed output visibility', exc_info=True)

    def _stop_runtime(self) -> None:
        self._cancel_occupancy_limit()
        self._cancel_presence_checks()
        for _, cancel in self._automation_pauses.values():
            if cancel:
                cancel()
        self._automation_pauses.clear()
        self._wake_test.interrupt()
        self._color_effect.stop('unload')
        self._stop_hold_dim('unload', clear=True)
        self._step_hold_sessions.clear()
        self._behaviors.close()
        notify_runtime(self)
        for task in self._rule_service_tasks:
            task.cancel()
        self.cancel_sleep_fade('unload')
        self._is_added = False
        self._generation += 1
        self._cancel_pending_verification()
        if self._state_reconcile_cancel:
            self._state_reconcile_cancel()
            self._state_reconcile_cancel = None
        self._cancel_pending_presses('unload')
        for unsub in self._unsubscribe:
            unsub()
        self._unsubscribe.clear()
        self._output_intents.clear()
        for task in (self._active_task, self._motion_task, self._output_repair_task):
            if task is not None and not task.done():
                task.cancel()

    async def async_will_remove_from_hass(self) -> None:
        self._stop_runtime()
        if self._color_effect.task:
            await asyncio.gather(self._color_effect.task,return_exceptions=True)
        await super().async_will_remove_from_hass()

    def _sun_above(self) -> bool | None:
        state = self.hass.states.get('sun.sun')
        if state is None or state.state not in ('above_horizon', 'below_horizon'):
            return None
        return state.state == 'above_horizon'

    def _schedule_values(self):
        from .schedule import resolve_schedule, ha_solar, illuminance_period
        now = dt_util.now()
        above = self._sun_above()
        self._lux_period = illuminance_period(self._settings, self.hass, self._lux_period)
        key = (now.replace(second=0,microsecond=0).timestamp(), above, self._lux_period)
        if self._schedule_cache is None or self._schedule_cache[0] != key:
            self._schedule_cache = (key,resolve_schedule(self._settings,now,sun_above=above,lux_period=self._lux_period,
                                    solar=lambda anchor,date: ha_solar(self.hass,anchor,date)))
        return self._schedule_cache[1]

    def _current_profile(self) -> str:
        return self._schedule_values().category

    def _held_scheme_attributes(self):
        now = time.monotonic()
        return {key for key, until in self._scheme_hold.items() if until > now}

    def _scheme_status(self):
        attrs = self._held_scheme_attributes()
        active = self._schedule_values()
        remaining = max((until-time.monotonic() for key,until in self._scheme_hold.items()
                         if key in attrs and until != float('inf')), default=0)
        return {'scheme_override_attributes': sorted(attrs), 'scheme_override_active': bool(attrs),
                'scheme_override_reason': self._scheme_hold_reason if attrs else None,
                'scheme_resume_policy': self._settings['scheme_resume'],
                'scheme_override_remaining_seconds': max(0, round(remaining)),
                'scheme_period': active.name, 'scheme_brightness': active.brightness,
                'scheme_kelvin': active.kelvin, 'scheme_schedule_note': active.note}

    def _external_hold(self, attrs, reason):
        self._hold_scheme({a for a in attrs if policy(self._settings,
            'temperature' if a == 'color' else a) == 'adopt'}, reason)

    def _hold_scheme(self, attrs, reason):
        if not self._lights or not attrs:
            return
        self._cancel_occupancy_limit()
        until = (time.monotonic() + self._settings['scheme_hold_minutes'] * 60
                 if self._settings['scheme_resume'] == 'timed' else float('inf'))
        for attr in attrs:
            self._scheme_hold[attr] = until
        self._scheme_hold_reason = reason
        self._record('scheme_override_started', attributes=sorted(attrs), reason=reason)

    def _clear_scheme_hold(self, reason):
        if self._scheme_hold:
            self._scheme_hold.clear()
            self._scheme_hold_reason = None
            self._record('scheme_override_resumed', reason=reason)

    def _refresh_scheme(self, *, force=False):
        if 'scheme' in self._automation_pauses or self._scene_owner:
            return False
        if self._color_effect.task:
            return False
        if not self.management_enabled or self._wake_test.running:
            return False
        # Never turn on a dark output, restore a cut supply, or interrupt an effect.
        if (not self._lights or not self._desired_on or self._observed_state() != STATE_ON
                or self._hold_dim or self._sleep_active or self._behaviors.active or self._behaviors.restoring
                or self._pending_presses
                or (self._active_task and not self._active_task.done())):
            return False
        if not any(self._powered(e) for e in self._lights):
            return False
        targets = [e for e in self._lights if self.hass.states.is_state(e, STATE_ON)]
        held = self._held_scheme_attributes()
        profile = self._schedule_values()
        brightness = profile.brightness if 'brightness' not in held else None
        control = self._settings.get('lux_control')
        if control and self._settings.get('profile_apply_mode') == 'continuous' and brightness is not None and targets:
            from .schedule import lux_adjustment
            brightness, self._lux_sample = lux_adjustment(
                control, self.hass.states.get(control['sensor']), dt_util.now().timestamp(),
                self._lux_sample, self._brightness_pct)
        values = (brightness,
                  profile.kelvin if 'color' not in held and self._settings.get('set_color_temperature') else None,
                  profile.rgb if 'color' not in held else None)
        if control and brightness is None and self._scheme_last_values and values[1:] == self._scheme_last_values[1:]:
            return False
        if not targets or not any(values) or (not force and values == self._scheme_last_values):
            return False
        self._scheme_last_values = values
        self._generation += 1
        gen = self._generation
        self._cancel_pending_verification()
        self._profile_refresh_generation = gen
        self._active_reason = "schedule"
        self._active_task = self.hass.async_create_task(self._apply_scheme_values(targets, values, gen))
        self._active_task.add_done_callback(self._publish_sequence_done)
        return True

    def _scheme_payload(self, eid, state, values):
        """Use the same per-bulb tuning for profile updates and effect completion."""
        b,k = scaled_profile(values[0] or self._brightness_pct, values[1] or self._kelvin,
                             self._settings.get('per_light',{}).get(eid,{}))
        dim, color, native = self._capabilities(eid)
        attrs = {}
        if dim and values[0] is not None: attrs['brightness_pct'] = b
        if len(values) > 2 and values[2] and reported_modes(state) & COLOR_MODES_RGB:
            attrs['rgb_color'] = list(values[2])
        elif color and values[1] is not None:
            attrs['color_temp_kelvin'] = int(clamp(k, *kelvin_bounds(state)))
        if attrs and native: attrs['transition'] = min(10,float(self._settings['fade_in']))
        return attrs

    async def _apply_scheme_values(self, targets, values, generation):
        budget = 1000 if self._settings.get('adaptive_profile_spacing') else 0
        previous = None
        for eid in targets:
            if generation != self._generation: return
            if previous and budget:
                delay = min(budget, self._feedback.spacing_ms(previous))
                previous = None
                if delay:
                    budget -= delay
                    await asyncio.sleep(delay / 1000)
                    if generation != self._generation: return
                    if self._hold_dim or self._sleep_active or self._wake_test.running or self._behaviors.active or self._behaviors.restoring:
                        return
            if not self.hass.states.is_state(eid, STATE_ON): continue
            if not self._powered(eid): continue
            state = self.hass.states.get(eid)
            attrs = self._scheme_payload(eid, state, values)
            if not attrs: continue
            try:
                previous = eid
                self._begin_feedback(eid, True, attrs, generation, attrs.get('transition', 0))
                await self._service(eid,'turn_on',**attrs)
                if await self._verify_output('light',eid,True,attrs,generation,grace=attrs.get('transition',0)):
                    self._report_success(eid)
            except asyncio.CancelledError: raise
            except Exception as exc:
                self._finish_feedback(eid, generation, 'failed')
                self._report_failure(eid,str(exc))
        if generation == self._generation:
            self._record('scheme_refresh_finished', brightness=values[0], kelvin=values[1])

    async def async_pause_automation(self, scope='both', duration=0):
        end = time.monotonic() + duration if duration else float('inf')
        for key in ('occupancy', 'scheme') if scope == 'both' else (scope,):
            self._pause_scope(key, end)
        self._publish_runtime_status()

    def _pause_scope(self, key, end):
        previous, cancel = self._automation_pauses.get(key, (0, None))
        if previous >= end:
            return
        if cancel:
            cancel()
        if key == 'occupancy':
            self._cancel_presence_checks()
            self._cancel_occupancy_limit()
            self._motion_vacant_since = self._motion_recent_off = None
            if self._motion_task and not self._motion_task.done():
                self._motion_task.cancel()

        @callback
        def expire(_):
            if self._automation_pauses.get(key) is pause:
                self._resume_scope(key)
                self._publish_runtime_status()

        timer = None if end == float('inf') else async_call_later(
            self.hass, max(0, end - time.monotonic()), expire
        )
        pause = (end, timer)
        self._automation_pauses[key] = pause
        self._record('automation_paused', scope=key)

    async def async_resume_automation(self, scope='both'):
        for key in ('occupancy', 'scheme') if scope == 'both' else (scope,):
            self._resume_scope(key)
        self._publish_runtime_status()

    def _resume_scope(self, key):
        pause = self._automation_pauses.pop(key, None)
        if pause is None:
            return
        if pause[1]:
            pause[1]()
        if key == 'occupancy':
            self._cancel_presence_checks()
            self._arm_presence_resume()
        elif self._scheme_resume_pending or self._settings.get('profile_apply_mode') == 'continuous':
            if self._refresh_scheme(force=True):
                self._scheme_resume_pending = False
        self._record('automation_resumed', scope=key)

    async def async_resume_scheme(self):
        self.resume_scheme()

    async def async_cancel_timed_off(self):
        self.cancel_sleep_fade('user_cancel')

    def resume_scheme(self):
        if self._behaviors.holding:
            self._behaviors.interrupt('user_resume')
        self._clear_scheme_hold('user_resume')
        self._scheme_last_values = None
        self._scheme_resume_pending = self._observed_state()==STATE_ON
        started = self._refresh_scheme(force=True)
        if started: self._scheme_resume_pending = False
        self._publish_runtime_status()
        return started

    @callback
    def _periodic(self, _now) -> None:
        self._check_output_intents()
        self._reconcile_idle()
        if not self.management_enabled:
            return
        self._behaviors.tick()
        notify_runtime(self, 'minute')
        profile = self._current_profile()
        changed = profile != self._profile
        if changed:
            self._record('profile_changed', profile=profile)
            self._profile = profile
        expired = bool(set(self._scheme_hold) - self._held_scheme_attributes())
        if expired:
            self._scheme_hold = {k:v for k,v in self._scheme_hold.items() if k in self._held_scheme_attributes()}
            self._record('scheme_override_expired')
        if expired: self._scheme_resume_pending = self._observed_state()==STATE_ON
        if self._observed_state()!=STATE_ON: self._scheme_resume_pending=False
        if self._scheme_resume_pending or self._settings.get('profile_apply_mode') == 'continuous':
            if self._refresh_scheme(force=self._scheme_resume_pending or changed): self._scheme_resume_pending=False
        # Time rules are only evaluated in the current wall-clock minute, once
        # per date. This is intentionally not a catch-up scheduler after a reboot.
        now = dt_util.now()
        for rule in self._rules:
            if not rule.get('enabled', True) or rule['trigger']['type'] != 'time':
                continue
            if not time_matches(rule['trigger'], now):
                continue
            if time.monotonic() < self._accept_inputs_after:
                continue
            today = now.date().isoformat()
            if self._rule_daily.get(rule['id']) != today:
                self._rule_daily[rule['id']] = today
                snapshot = self._rule_dispatch.time_snapshot(now) if self._rule_dispatch is not None else None
                self._fire_rule(rule, reason='time', snapshot=snapshot)
        if self._needs_adopt and self._sync_from_targets():
            self._needs_adopt = False
            self._record('adopted_after_startup')

    @property
    def _sleep_active(self) -> bool:
        return self._sleep_deadline is not None and self._slow_off_generation == self._generation

    def _sleep_snapshot(self) -> dict:
        return {'sleep_fade_active': self._sleep_active,
                'sleep_fade_mode': 'delayed_off' if self._hold_off else 'slow_off',
                'sleep_fade_status': self._sleep_status,
                'sleep_fade_ends_at': self._sleep_end_at,
                'sleep_fade_cancel_reason': self._sleep_cancel_reason,
                'sleep_fade_remaining_seconds': max(0, round(self._sleep_deadline - time.monotonic()))
                if self._sleep_active else 0}

    def _sleep_sync_brightness(self) -> None:
        values = [state.attributes.get('brightness') for eid in self._lights
                  if (state := self.hass.states.get(eid)) is not None and state.state == STATE_ON]
        values = [v for v in values if isinstance(v, (int, float))]
        if values:
            self._brightness_pct = round(clamp(max(values) * 100 / 255, 1, 100))
        temperatures = [s.attributes.get('color_temp_kelvin') for eid in self._lights
                        if (s := self.hass.states.get(eid)) is not None and s.state==STATE_ON]
        temperatures = [v for v in temperatures if isinstance(v,(int,float))]
        if temperatures: self._kelvin = int(clamp(temperatures[0],1800,10000))

    def _clear_sleep(self, status: str, reason: str | None = None) -> None:
        self._sleep_deadline = None
        self._sleep_end_at = None
        self._slow_off_generation = -1
        self._sleep_status = status
        self._sleep_cancel_reason = reason
        self._sleep_contexts.clear()
        self._sleep_expected.clear()

    @callback
    def cancel_sleep_fade(self, reason: str = 'user_cancel', *, target: str | None = None) -> bool:
        """Invalidate the generation before cancelling; never issue a new output command."""
        pending = self._pending_timed_off is not None
        self._pending_timed_off = None
        if not self._sleep_active:
            return pending
        self._generation += 1
        self._cancel_pending_verification()
        self._clear_sleep('cancelled', reason)
        self._cancel_pending_presses('sleep_cancelled:' + reason)
        if self._active_task and not self._active_task.done():
            self._active_task.cancel()
        self._active_task = None
        self._suppress_target_until = 0
        self._sync_from_targets()
        self._sleep_sync_brightness()
        self._record('slow_off_cancelled', reason=reason, target=target)
        return True

    def _sleep_own_context(self, context) -> bool:
        return any(getattr(context, key, None) in self._sleep_contexts
                   for key in ('id', 'parent_id'))

    def _sleep_service_targets(self, data: dict, domain: str, targets=None) -> set[str]:
        """Resolve explicit entities, groups, scenes and common registry selectors."""
        def items(value):
            return [value] if isinstance(value, str) else (value or [])
        targets = set(self._lights + self._relay_outputs) if targets is None else set(targets)
        selected = set(items(data.get('entity_id')))
        if 'all' in selected:
            return {eid for eid in targets if domain == 'homeassistant' or eid.startswith(domain + '.')}
        # Group and scene membership is exposed by HA as entity_id attributes.
        queue = list(selected)
        while queue:
            state = self.hass.states.get(queue.pop())
            members = set(items(state.attributes.get('entity_id'))) if state else set()
            queue.extend(members - selected)
            selected.update(members)
        areas = set(items(data.get('area_id')))
        devices = set(items(data.get('device_id')))
        labels = set(items(data.get('label_id')))
        floors = set(items(data.get('floor_id')))
        if areas or devices or labels or floors:
            from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
            for eid in targets:
                ent = er.async_get(self.hass).async_get(eid)
                if not ent:
                    continue
                dev = dr.async_get(self.hass).async_get(ent.device_id) if ent.device_id else None
                area_id = ent.area_id or getattr(dev, 'area_id', None)
                area = ar.async_get(self.hass).async_get_area(area_id) if area_id else None
                if (ent.device_id in devices or area_id in areas or getattr(area, 'floor_id', None) in floors
                        or labels.intersection(set(getattr(ent, 'labels', ()) or ()) | set(getattr(dev, 'labels', ()) or ()) | set(getattr(area, 'labels', ()) or ()))):
                    if domain == 'homeassistant' or eid.startswith(domain + '.'):
                        selected.add(eid)
        return targets.intersection(selected)

    @callback
    def _sleep_service_called(self, event) -> None:
        context = getattr(event, 'context', None)
        if getattr(context,'id',None) in self._own_output_contexts or getattr(context,'parent_id',None) in self._own_output_contexts:
            return
        domain, service = event.data.get('domain'), event.data.get('service')
        if domain in ('light','switch','homeassistant','scene') and service in ('turn_on','turn_off','toggle','apply'):
            data = event.data.get('service_data') or {}
            affected = self._sleep_service_targets(data,domain)
            if domain=='scene' and service=='apply': affected.update(set(data.get('entities',{})) & set(self._lights+self._relay_outputs))
            if affected and not (self._behaviors.own(context) or self._sleep_own_context(context)):
                if self._scene_owner:
                    self._scene_owner.interrupt(self,'external_service')
                self._wake_test.interrupt()
                if self._color_effect.target in affected:
                    self._color_effect.stop('off' if service=='turn_off' else 'manual')
                for eid in affected:
                    self._external.service(eid, context, service + (
                        ' · brightness' if any(k.startswith('brightness') for k in data) else '') + (
                        ' · color' if any('color' in k or k == 'kelvin' for k in data) else ''))
                    intent = self._output_intents.get(eid)
                    if intent and not intent['confirmed'] and self._settings.get('external_policy') == 'adopt':
                        self._discard_intent(eid)
                self._pending_timed_off = None
                if not self._sleep_active and not self._behaviors.active and self._active_task and not self._active_task.done():
                    self._generation += 1
                    self._active_task.cancel()
                    self._suppress_target_until = time.monotonic()
                    self._cancel_pending_verification()
                    self._record('output_interrupted_external_service', service=service)
                brightness = any(k in data for k in ('brightness','brightness_pct','brightness_step','brightness_step_pct'))
                color = any(k in data for k in ('color_temp','color_temp_kelvin','kelvin','hs_color','rgb_color','xy_color','rgbw_color','rgbww_color','color_name','effect'))
                attrs = ({'brightness'} if brightness else set()) | ({'color'} if color else set())
                if domain=='scene' or (service in ('turn_on','toggle') and not attrs): attrs = {'brightness','color'}
                if service != 'turn_off':
                    self._external_hold(attrs, 'external_service')
        if (self._behaviors.active or self._behaviors.detached_targets) and not self._behaviors.own(getattr(event,'context',None)):
            domain, service = event.data.get('domain'), event.data.get('service')
            if domain in ('light','switch','homeassistant','scene') and service in ('turn_on','turn_off','toggle','apply'):
                data=event.data.get('service_data') or {}
                def matched_targets(targets):
                    targets=set(targets)
                    matched=self._sleep_service_targets(data,domain,targets)
                    if domain=='scene' and service=='apply': matched.update(set(data.get('entities',{})) & targets)
                    return matched
                if self._behaviors.detached_targets and matched_targets(self._behaviors.detached_targets): self._behaviors.cancel_detached_restore()
                if self._behaviors.active and matched_targets(self._behaviors.targets(self._behaviors.active)): self._behaviors.manual('external_service_'+service)
        if not self._sleep_active or getattr(getattr(event, 'context', None), 'id', None) in self._sleep_contexts:
            return
        domain, service = event.data.get('domain'), event.data.get('service')
        if domain not in ('light', 'switch', 'homeassistant', 'scene') or service not in ('turn_on', 'turn_off', 'toggle', 'apply'):
            return
        data = event.data.get('service_data') or {}
        targets = self._sleep_service_targets(data, domain)
        if domain == 'scene' and service == 'apply':
            targets.update(set(data.get('entities', {})).intersection(self._lights + self._relay_outputs))
        if targets:
            self.cancel_sleep_fade('external_service_' + service, target=','.join(sorted(targets)))

    def _sleep_state_changed(self, before, after, entity_id: str) -> None:
        # Unknown/unavailable is never a normal dimming acknowledgement.
        if after is None or after.state not in (STATE_ON, STATE_OFF):
            self.cancel_sleep_fade('target_unavailable', target=entity_id)
            return
        if before is None:
            self.cancel_sleep_fade('target_reappeared', target=entity_id)
            return
        changed = [key for key in _SLEEP_ATTRIBUTES if before.attributes.get(key) != after.attributes.get(key)]
        if before.state == after.state and not changed:
            return
        expected = self._sleep_expected.get(entity_id, {})
        own = self._sleep_own_context(getattr(after, 'context', None))
        if before.state != after.state:
            if after.state != STATE_OFF or expected.get('operation') != 'turn_off':
                self.cancel_sleep_fade('external_target_state', target=entity_id)
                return
        elif changed:
            # Some Zigbee devices publish contextless transition progress. Only
            # accept brightness moving down within the last commanded interval.
            if not own:
                old, new = before.attributes.get('brightness'), after.attributes.get('brightness')
                low, high = expected.get('low'), expected.get('high')
                if (changed != ['brightness'] or expected.get('operation') != 'turn_on'
                        or not all(isinstance(v, (int, float)) for v in (old, new, low, high))
                        or not (low - 3 <= new <= high + 3 and new <= old + 1)):
                    self.cancel_sleep_fade('external_target_attributes', target=entity_id)
                    return
        self._sleep_sync_brightness()
        if self._is_added:
            self.async_write_ha_state()

    @callback
    def _target_changed(self, event) -> None:
        # Always publish raw target changes, even during a fade or an effect.
        # Keep command intent separate so acknowledgements cannot cancel a sequence.
        before, after = event.data.get('old_state'), event.data.get('new_state')
        changed = before is None or after is None or before.state != after.state
        eid = event.data.get('entity_id') or getattr(after or before,'entity_id','')
        context = getattr(after,'context',None)
        own = getattr(context,'id',None) in self._own_output_contexts or getattr(context,'parent_id',None) in self._own_output_contexts
        if changed and after and own:
            for ctx, trace in reversed(self._press_contexts):
                if ctx in (getattr(context,'id',None), getattr(context,'parent_id',None)):
                    token = self._press_trace.set(trace)
                    try:
                        self._record('output_state_reported', publish=False, light=eid, state=after.state)
                    finally:
                        self._press_trace.reset(token)
                    break
        if self._color_effect.target==eid:
            if not own:
                self._color_effect.changed(eid,before,after)
            if not self._color_effect.reason:
                if changed:
                    self._sync_from_targets()
                self._publish_runtime_status()
                return
        if self._behaviors.holding and not own and not self._behaviors.own(context):
            self._behaviors.check_hold_change(eid, before, after)
        if self._wake_test.running and not self._wake_test.owns(eid, after):
            self._wake_test.interrupt()
        # A physical adjustment can arrive without a service call, including
        # while an effect is running and a second rule is waiting on HA.
        if (self._pending_timed_off is not None and not own and not self._behaviors.own(context)
                and not self._sleep_own_context(context)
                and (changed or any(before.attributes.get(k) != after.attributes.get(k) for k in _SLEEP_ATTRIBUTES))):
            self._pending_timed_off = None
        if self._wake_test.running:
            # Owned diagnostic feedback must not discard confirmed production targets.
            self._publish_runtime_status()
            return
        if self._behaviors.active:
            self._discard_intents()
            self._publish_runtime_status()
            return
        if self._sleep_active:
            self._sleep_state_changed(before, after, eid)
            self._publish_runtime_status()
            return
        if self._needs_adopt and self._sync_from_targets():
            self._needs_adopt = False
            self._record('adopted_after_startup')
        pending = self._active_task and not self._active_task.done()
        expected_off = getattr(self,'_scene_outputs',{}).get(eid,{}).get('brightness')==0
        if pending and self._branches:
            expected_off |= any(eid in row['lights'] and self._branch_plan.get(row['id']) is False
                                for row in self._branches)
        if (pending and not own and not expected_off and eid in self._lights and after is not None
                and after.state == STATE_OFF and before is not None and before.state == STATE_ON and self._desired_on):
            if self._scene_owner:
                self._scene_owner.interrupt(self,'external')
            # A real ON -> OFF during an ON command means a newer external decision.
            self._generation += 1
            self._active_task.cancel()
            self._suppress_target_until = time.monotonic()
            self._cancel_pending_verification()
            self._sync_from_targets()
            self._record('output_interrupted_external_state', light=eid)
        intent = self._output_intents.get(eid)
        settled = intent and intent['generation'] == self._generation and intent['confirmed']
        if settled and (after is None or after.state not in (STATE_ON, STATE_OFF)):
            # An interrupted correction must not be replayed on reconnection.
            self._external.disconnect(eid)
            self._output_intents.pop(eid, None)
        if (not own and not pending and time.monotonic() >= self._suppress_target_until
                and eid in self._lights and before is not None and after is not None
                and before.state in (STATE_ON, STATE_OFF) and after.state in (STATE_ON, STATE_OFF)
                and not self._behaviors.own(context) and not self._sleep_own_context(context)):
            attrs = set()
            if after.state == STATE_ON:
                if before.state == STATE_OFF or before.attributes.get('brightness') != after.attributes.get('brightness'):
                    attrs.add('brightness')
                if before.state == STATE_OFF or any(before.attributes.get(k) != after.attributes.get(k)
                        for k in ('color_temp_kelvin','hs_color','rgb_color','xy_color','effect')):
                    attrs.add('color')
            if settled and (changed or attrs):
                self._external.observe(eid, intent, after)
            if not intent or (settled and differences(self._settings, intent, after)):
                if self._scene_owner and (changed or attrs):
                    self._scene_owner.interrupt(self,'external')
                self._external_hold(attrs, 'external_report')
        self._check_output_intents()
        self._reconcile_idle(force=changed)
        self._publish_runtime_status()

    def _input_rules(self, signature: str) -> list[dict]:
        return [r for r in self._rules if r.get('enabled', True)
                and r['trigger']['type'] == 'input' and r['trigger'].get('source') == signature]

    def _explicit_double_rules(self, signature: str, source=None) -> list[dict]:
        """Match explicit local double modes by verified physical endpoint."""
        if signature in self._rule_only_sources:
            return []
        sources = {source_identity(s): s for s in self._settings.get('sources', [])}
        source = source or sources.get(signature)
        family = gesture_source_key(source) if source else signature
        return [r for r in self._rules if r.get('enabled', True)
                and r['trigger']['type'] == 'input'
                and r['trigger'].get('gesture') in _DOUBLE_GESTURES
                and r['trigger'].get('source') not in self._rule_only_sources
                and (r['trigger'].get('source') == signature or
                     (r['trigger'].get('source') in sources and
                      gesture_source_key(sources[r['trigger']['source']]) == family))]

    @callback
    def _receive_source(self, source: dict, action: str) -> None:
        token = self._press_trace.set((uuid4().hex, time.monotonic()))
        self._record('input_callback_received', publish=False, source=source_identity(source), action=action)
        try:
            self._receive_source_impl(source, action)
        except Exception as exc:
            _LOGGER.exception('Input processing failed for %s / %s', self._attr_name, source_identity(source))
            self._record('input_processing_failed', source=source_identity(source), action=action, error=str(exc), traceback=traceback.format_exc(limit=12))

        finally:
            self._press_trace.reset(token)

    def _measure_press(self, source, signature, action, now):
        edge = source['press_edge']
        threshold = source['long_press_ms']
        if action == edge:
            if signature in self._measuring:
                return
            trace = self._press_trace.get()
            @callback
            def held(_):
                row = self._measuring.get(signature)
                if not row or row[0] != now or row[1] is None:
                    return
                self._measuring[signature] = (now, None, trace)
                if self.management_enabled and not input_test_active(self.hass, source):
                    self._record('input_received', source=signature, intent='long', threshold_ms=threshold)
                    self._dispatch_input(signature, 'long', source=source)
            self._measuring[signature] = (now, async_call_later(self.hass, threshold/1000, held), trace)
            self._record('hold_timer_started', source=signature, threshold_ms=threshold)
            return
        row = self._measuring.pop(signature, None)
        if not row:
            return
        started, cancel, trace = row
        token = self._press_trace.set(trace)
        try:
            if not cancel:
                self._single_history.pop(gesture_source_key(source), None)
            elapsed = round((now-started)*1000, 3)
            self._record('button_released', source=signature, duration_ms=elapsed)
            if cancel:
                cancel()
                if elapsed < threshold:
                    self._receive_source_impl(source, edge, measured=True)
                else:
                    self._dispatch_input(signature, 'long', source=source)
        finally:
            self._press_trace.reset(token)

    def _receive_source_impl(self, source: dict, action: str, *, measured=False) -> None:
        if not self.management_enabled:
            return
        signature = source_identity(source)
        if input_test_active(self.hass, source):
            pending = self._measuring.pop(signature, None)
            if pending and pending[1]:
                pending[1]()
            self._record('input_test_suppressed', source=signature, action=action)
            return
        now = time.monotonic()
        if now < self._accept_inputs_after:
            self._suppressed += 1
            self._record('startup_event_suppressed', source=signature)
            return
        # Release bypasses ordinary debounce and never affects another control.
        if self._step_hold_sessions and action_intent(action) == 'release':
            for key, session in list(self._step_hold_sessions.items()):
                if signature in session['releases']:
                    self._step_hold_sessions.pop(key, None)
        if self._held_control:
            start, release = self._held_control
            if signature == release and action_intent(action) == 'release':
                self._stop_hold_dim('release', clear=True)
                publish_gesture(self, source, 'release')
                return
            if signature == start and action_intent(action) == 'long':
                if source.get('kind')=='tasmota_action' and self._hold_dim is not None:
                    self._hold_dim['heartbeat']=now
                return  # Repeated hold reports cannot restart a completed/expired hold.
            if signature == start:
                self._stop_hold_dim('new_press', clear=True)
        if source.get('remote_role'):
            from .matter_remote import decode_remote
            decoded = decode_remote(source['remote_role'], action)
            if decoded:
                self._last_input_at = dt_util.utcnow().isoformat()
                self._record('input_received', source=signature, intent=decoded[0], action=action, count=decoded[1])
                self._dispatch_input(signature, decoded[0], source=source, count=decoded[1])
            return
        # Momentary inputs report both press and release. Ignore release before
        # debounce, gesture counting, alerts and output interruption.
        if source.get('kind') == 'entity' and self._settings.get('entity_behavior') != 'follow':
            edge = source.get('press_edge', 'both')
            if not measured and edge in ('on','off') and source.get('long_press_ms'):
                self._measure_press(source, signature, action, now)
                return
            if edge in ('on', 'off') and action != edge:
                self._record('input_release_ignored', source=signature, action=action, press_edge=edge)
                return
        intent = action_intent(action) if source.get('kind') != 'entity' else (
            action if self._settings.get('entity_behavior') == 'follow' else 'toggle')
        rules = self._input_rules(signature)
        explicit = self._explicit_double_rules(signature, source)
        family = gesture_source_key(source)
        endpoint = self._gesture_endpoints.get(family)
        modes = {r['trigger']['gesture'] for r in explicit}
        # Opted-in controls use one resolution path for events and actions.
        enabled = (endpoint.software if endpoint else
                   source.get('kind') != 'tasmota_action' and bool(modes & _SOFTWARE_DOUBLE_GESTURES))
        key = family if endpoint or explicit or not rules else signature
        ordinary = intent in ('toggle', 'on', 'off')
        interval = int(self._settings.get('double_press_debounce_ms', 50) if (enabled and ordinary) or ((explicit or endpoint) and intent == 'double')
                       else self._settings.get('debounce_ms', 250))
        # Debounce per actual event source; complementary ON/OFF reports are
        # distinct events. Also check the physical-input interval below.
        debounce_key = f'{signature}|{intent}' if endpoint and source['kind'] == 'event' else signature
        if not debounce_accept(self._last_event.get(debounce_key, float('-inf')), now, interval):
            self._suppressed += 1
            self._record('duplicate_suppressed', source=signature, action=action, debounce_ms=interval)
            return
        self._last_event[debounce_key] = now
        self._last_input_at = dt_util.utcnow().isoformat()
        self._record('input_received', source=signature, intent=intent, action=action,
                     software_double=enabled, source_key=key,
                     double_rules=','.join(r.get('name', r.get('id', '?')) for r in explicit))
        was_effect = bool(self._behaviors.active)
        helper_double = any(r.get('action', {}).get('type') in LINKED_ACTIONS for r in explicit)
        if self._sleep_active and ordinary and not (endpoint or helper_double) and not any(r['trigger'].get('gesture') not in ('double', 'double_auto', 'double_software', 'double_native') for r in rules):
            # Keep the existing immediate re-light behavior for toggle; an
            # explicit OFF/ON keeps its own meaning, without waiting.
            self._dispatch_input(signature, intent)
            return
        if intent == 'double' and (explicit or endpoint):
            window = float(self._settings.get('double_press_window_ms', 650)) / 1000
            if now - self._last_synthetic_double.get(key, float('-inf')) <= window:
                self._record('native_double_suppressed_after_software', source=signature)
                return
            # Software-only rules deliberately ignore native events. Keep pending single.
            if modes == {'double_software'} or (endpoint and endpoint.mode == 'software' and endpoint.software):
                self._record('native_double_ignored_software_only', source=signature)
                return
        if intent in ('double', 'long') or (endpoint and intent == 'triple'):
            pending = self._pending_presses.pop(key, None)
            if pending is not None:
                pending[0]()
        if enabled and ordinary and (not was_effect or endpoint or helper_double):
            window = float(self._settings.get('double_press_window_ms', 650)) / 1000
            pending = self._pending_presses.get(key)
            if pending is not None:
                elapsed = now - pending[3]
                if elapsed * 1000 < interval:
                    self._suppressed += 1
                    self._record('duplicate_suppressed', source=signature, action=action, debounce_ms=interval)
                    return
                if elapsed <= window:
                    self._pending_presses.pop(key)[0]()
                    self._record('double_press_detected', source=signature, first_source=pending[1],
                                 interval_ms=round(elapsed * 1000), action=action)
                    self._last_synthetic_double[key] = now
                    self._dispatch_input(signature, 'double', synthetic=True, source=source)
                    return
                # If the loop was busy, do not turn an expired single into a double.
                self._finish_single_press(key)
            # Register through HA's callback scheduler rather than a bare asyncio
            # callback. The timestamp guards against a late, cancelled callback
            # accidentally consuming a newer gesture from the same input.
            @callback
            def confirm_single(_now):
                current = self._pending_presses.get(key)
                self._record('gesture_timer_callback', publish=False, source=signature,
                             family=key, pending=current is not None,
                             elapsed_ms=round((time.monotonic() - now) * 1000),
                             matches=current is not None and current[3] == now)
                if current is not None and current[3] == now:
                    self._finish_single_press(key, timer_fired=True)
            try:
                cancel = async_call_later(self.hass, window, confirm_single)
            except Exception as exc:
                # A timer failure must not make an ordinary light switch unusable.
                _LOGGER.exception('Unable to schedule double tap for %s', self._attr_name)
                self._record('gesture_timer_failed', source=signature, error=str(exc), fallback='single', traceback=traceback.format_exc(limit=12))
                self._dispatch_input(signature, intent, source=source)
                return
            self._pending_presses[key] = (cancel, signature, intent, now)
            self._record('double_press_waiting', source=signature, window_ms=round(window * 1000))
            return
        self._dispatch_input(signature, intent, source=source)

    def _dispatch_input(self, signature: str, intent: str, *, synthetic: bool = False, source=None, count: int = 1) -> None:
        if not self.management_enabled:
            return
        try:
            source = source or next((s for s in self._settings.get('sources', []) if source_identity(s)==signature), None)
            if source and input_test_active(self.hass, source):
                self._record('input_test_suppressed', source=signature, action=intent)
                return
            publish_gesture(self, source, intent, synthetic=synthetic, count=count)
            if self._is_added and self._follow_power():
                self._reconcile_idle(force=not bool(source and source.get('remote_role') and intent == 'rotate'))
            if source and intent in ('toggle','double','long','release') and self._single_only(source):
                family = gesture_source_key(source)
                now = time.monotonic()
                previous, when = self._single_history.get(family, ('', float('-inf')))
                window = self._settings.get('double_press_window_ms', 650)/1000
                if intent == 'release':
                    self._single_history.pop(family, None)
                    return
                if ((intent == 'long' and previous == 'long' and now-when < 2)
                        or (previous == 'toggle' and now-when <= window and not self._behaviors.active
                            and (intent != 'toggle' or self._settings.get('debounce_ms',250) or now-when >= .05)
                            and (source.get('kind') != 'entity' or source.get('press_edge','both') != 'both'))):
                    self._single_history[family] = (intent if intent == 'long' else 'paired', now)
                    self._record('duplicate_suppressed', source=signature, action=intent, reason='single_only')
                    return
                self._single_history[family] = (intent, now)
                if intent in ('long','double'):
                    self._record('single_press_fallback', source=signature, gesture=intent)
                    intent = 'toggle'
            self._dispatch_input_impl(signature, intent, synthetic=synthetic, source=source, count=count)
        except Exception as exc:
            _LOGGER.exception('Gesture dispatch failed for %s / %s / %s', self._attr_name, signature, intent)
            self._record('gesture_dispatch_failed', source=signature, gesture=intent, error=str(exc), traceback=traceback.format_exc(limit=12))

    def _single_only(self, source):
        family = gesture_source_key(source)
        members = {source_identity(s) for s in self._settings.get('sources', [])
                   if gesture_source_key(s) == family}
        if not members or members.intersection(self._rule_only_sources):
            return False
        gestures = {r['trigger'].get('gesture', 'any') for r in self._rules
                    if r.get('enabled', True) and r['trigger']['type'] == 'input'
                    and r['trigger'].get('source') in members}
        if gestures:
            return gestures == {'toggle'}
        return (not source.get('remote_role') and not self._settings.get('standalone')
                and self._settings.get('default_when_enabled', True)
                and any(source_identity(s) in members and action_intent(
                    s.get('subtype') or s.get('event_type') or 'toggle') == 'toggle'
                        for s in self._settings.get('sources', [])))

    def _dispatch_input_impl(self, signature: str, intent: str, *, synthetic: bool = False, source=None, count: int = 1) -> None:
        sources = {source_identity(s): s for s in self._settings.get('sources', [])}
        source = source or sources.get(signature)
        if source and source.get('remote_role'):
            gestures = {intent}
            if intent == 'double':
                gestures.update(('double_native', 'double_auto'))
            matches = [r for r in self._rules if r.get('enabled', True)
                       and r['trigger']['type'] == 'input' and r['trigger'].get('source') == signature
                       and r['trigger'].get('gesture', 'any') in gestures | {'any'}]
            matches.sort(key=lambda r: r['trigger'].get('gesture') == 'any')
            for rule in matches:
                if self._fire_rule(rule, reason='physical', count=count):
                    break
            return
        family = gesture_source_key(source) if source else signature
        def matches(rule):
            if input_matches(rule, signature, intent):
                return True
            # A local Toggle gesture means one ordinary physical activation.
            # Some switches report alternating ON/OFF rather than 'toggle'.
            # Only use a known sibling of the same endpoint, never another channel.
            t = rule['trigger']
            rule_source = t.get('source')
            return (intent in ('toggle', 'on', 'off') and rule.get('enabled', True)
                    and t['type'] == 'input' and t.get('gesture') == 'toggle'
                    and signature not in self._rule_only_sources
                    and rule_source not in self._rule_only_sources
                    and (rule_source == signature or (rule_source in sources
                         and gesture_source_key(sources[rule_source]) == family)))
        matching = [r for r in self._rules if matches(r)]
        if intent == 'double':
            modes = _SOFTWARE_DOUBLE_GESTURES if synthetic else _NATIVE_DOUBLE_GESTURES
            local_double = self._explicit_double_rules(signature, source)
            explicit = [r for r in local_double if r['trigger']['gesture'] in modes]
            # A legacy Double can match both paths; execute it only once.
            matching = explicit + [r for r in matching if r not in local_double]
        # A specific Double rule takes precedence over a generic Any rule for
        # a recognized double; preserve displayed order within each group.
        if synthetic:
            matching.sort(key=lambda r: r['trigger'].get('gesture') not in ('double', 'double_auto', 'double_software'))
        if matching:
            self._record('gesture_routed', source=signature, gesture=intent, synthetic=synthetic,
                         candidates=', '.join(r.get('name', r.get('id', '?')) for r in matching))
            for rule in matching:
                accepted = self._fire_rule(rule, reason='physical')
                if intent == 'double' and rule['trigger'].get('gesture') in _DOUBLE_GESTURES:
                    decision = {'at': dt_util.utcnow().isoformat(), 'method': 'software' if synthetic else 'native',
                                'accepted': accepted, 'source': signature}
                    self._last_gesture_decisions[rule['id']] = decision
                    self._record('gesture_method_selected', rule_id=rule['id'], rule=rule.get('name', rule['id']), **{k:v for k,v in decision.items() if k != 'at'})
                if accepted:
                    return
            self._record('gesture_no_eligible_rule', source=signature, gesture=intent)
            return
        if any(r['trigger'].get('gesture') not in _DOUBLE_GESTURES for r in self._input_rules(signature)):
            self._record('input_rule_unmatched', source=signature, gesture=intent)
            return
        if signature in self._rule_only_sources:
            self._record('shared_source_unmatched', source=signature, intent=intent)
            return
        if not self._settings.get('default_when_enabled', True):
            self._record('default_when_disabled', source=signature)
            return
        # Explicit actions handle interruption in _fire_rule after the IF
        # guard. Unmatched event-only gestures must never dismiss an effect.
        if intent in ('double', 'long', 'release', 'triple'):
            return
        if self._behaviors.active and self._behaviors.manual('physical'):
            self._cancel_pending_presses('behavior_acknowledged')
            return
        if intent == 'toggle' and self._sleep_active:
            self._set_desired(True, reason='physical')
            return
        if intent == 'toggle' and self._branches:
            self._toggle_branches(reason='physical')
            return
        target = light_command(intent, self._desired_on)
        if target is not None:
            self._record('default_when_dispatched', source=signature, gesture=intent, requested_state='on' if target else 'off')
            self._set_desired(target, reason='physical')

    @callback
    def _finish_single_press(self, key: str, *, timer_fired: bool = False) -> None:
        pending = self._pending_presses.pop(key, None)
        if pending is not None:
            if not timer_fired:
                pending[0]()
            self._record('single_press_confirmed', source=pending[1], intent=pending[2])
            self._dispatch_input(pending[1], pending[2])

    def cancel_test_input_presses(self, scope) -> None:
        """Discard in-flight gestures for the selected device, not other inputs."""
        sources = [s for s in self._settings.get('sources', []) if matches_test_scope(scope, s)]
        signatures = {source_identity(s) for s in sources}
        for key, session in list(self._step_hold_sessions.items()):
            if session['start'] in signatures or session['releases'] & signatures:
                self._step_hold_sessions.pop(key, None)
        if self._held_control and any(sig in signatures for sig in self._held_control):
            self._stop_hold_dim('input_test', clear=True)
        families = {gesture_source_key(s) for s in sources}
        for key, pending in list(self._pending_presses.items()):
            if pending[1] in signatures or key in families:
                self._pending_presses.pop(key, None)
                pending[0]()
                self._record('pending_press_cancelled', source=pending[1], intent=pending[2], reason='input_test')
        for family in families:
            if family in self._tasmota_decoders:
                self._tasmota_decoders[family].reset()
        for signature in signatures:
            self._last_event.pop(signature, None)
            for intent in ('toggle', 'on', 'off', 'double', 'triple', 'long', 'release'):
                self._last_event.pop(f'{signature}|{intent}', None)
        for family in families | signatures:
            self._last_synthetic_double.pop(family, None)

    def _cancel_pending_presses(self, reason: str = 'cleanup') -> None:
        if reason in ('management_disabled','unload','cleanup'):
            for _, cancel, _ in self._measuring.values():
                if cancel:
                    cancel()
            self._measuring.clear()
            self._single_history.clear()
        for decoder in self._tasmota_decoders.values():
            decoder.reset()
        pending_presses = list(self._pending_presses.values())
        self._pending_presses.clear()
        for pending in pending_presses:
            pending[0]()
            self._record('pending_press_cancelled', source=pending[1], intent=pending[2], reason=reason)

    def _fire_rule(self, rule: dict, *, reason: str, count: int = 1, snapshot=None) -> bool:
        if not self.management_enabled or not rule.get('enabled', True):
            return False
        if recursive_action(self, rule):
            self._record('rule_action_skipped', rule_id=rule['id'], rule=rule['name'],
                         action=rule['action']['type'], reason='recursive')
            return True
        when = rule['when']
        now = time.monotonic()
        if when.get('conditions') and snapshot is None:
            snapshot = (self._rule_dispatch.snapshot() if self._rule_dispatch is not None else
                        snapshot_conditions(self.hass.states.get, condition_entity_ids([rule]), dt_util.now()))
        failure = condition_failure(when, mode=home_mode(self.hass.config_entries.async_get_entry(self._entry_id)),
                                    profile=self._current_profile(), desired=self._desired_on,
                                    elapsed=now-self._rule_last_fired.get(rule['id'], float('-inf')), snapshot=snapshot)
        if failure:
            self._record('rule_cooldown_skipped' if failure == 'cooldown' else 'rule_condition_skipped',
                         rule=rule['name'], rule_id=rule['id'], condition=failure)
            return False
        if rule['action']['type'] == 'smart_hold':
            if reason != 'physical' or not self._lights or self.supported_color_modes == {ColorMode.ONOFF}:
                return False
            if self._held_control and self._held_control[0] == rule['trigger']['source']:
                return True
        if rule['action']['type'] in ('brightness_step', 'color_temp_step'):
            kind = rule['action']['type']
            if not self._desired_on or not self._lights:
                return False
            if kind == 'brightness_step' and self.supported_color_modes == {ColorMode.ONOFF}:
                return False
            if kind == 'color_temp_step' and ColorMode.COLOR_TEMP not in self.supported_color_modes:
                return False
        action = rule['action']
        kind = action['type']
        if self._behaviors.active and kind not in LINKED_ACTIONS:
            if reason == 'physical':
                if self._behaviors.manual(reason):
                    return True
            elif self._behaviors.active['type'] == 'while':
                return False
            else:
                self._behaviors.interrupt(reason)
        self._rule_last_fired[rule['id']] = now
        self._record('rule_triggered', rule=rule['name'], rule_id=rule['id'], reason=reason,
                     action=rule['action']['type'])
        extras = rule.get('extra_actions', [])
        if kind == 'scene':
            self._stop_hold_dim('scene')
            self.cancel_sleep_fade('rule_scene')
        direct_relay = (kind in ('relay_on', 'relay_off')
                        and (bool(self._lights) or self._relay_outputs != [action['relay_entity']]))
        if direct_relay:
            self._stop_hold_dim('relay')
            self.cancel_sleep_fade('rule_relay')
        if kind in LINKED_ACTIONS or kind == 'scene' or direct_relay:
            self._run_rule_service(rule, [action, *extras], reason)
            return True

        # Preserve immediate local response and the original first-match contract.
        prior = self._active_task
        self._request_rule = rule
        try:
            accepted = self._start_rule_light(rule, reason, count)
        finally:
            self._request_rule = None
        if accepted and extras:
            pending = self._active_task if self._active_task is not prior else None
            if kind in ('slow_off', 'delayed_off', 'smart_hold'):
                pending = None
            if kind in TIMED_ACTIONS and not self._can_start_timed_off(reason):
                self._record('rule_action_skipped', rule=rule['name'], rule_id=rule['id'],
                             action=kind, position=1, reason='already_off')
            else:
                self._record('rule_action_started', rule=rule['name'], rule_id=rule['id'],
                             action=kind, position=1)
            self._run_rule_service(rule, extras, reason, pending)
        return accepted

    def _start_rule_light(self, rule, reason, count):
        action = rule['action']
        kind = action['type']
        if kind == 'smart_hold':
            return self._start_hold_dim(rule)
        if kind == 'brightness_step':
            step = action['step_pct']
            direction = action.get('direction')
            if direction == 'alternate':
                step = abs(step) * self._alternating_step_direction(rule, reason)
            elif direction in ('increase', 'decrease'):
                step = abs(step) * (1 if direction == 'increase' else -1)
            self._set_desired(True, brightness_pct=round(clamp(self._brightness_pct + step * count, 1, 100)),
                              transition=0, reason=reason, relative_step=True)
            return True
        if kind == 'color_temp_step':
            bounds = [kelvin_bounds(st)
                      for eid in self._lights if (st := self.hass.states.get(eid))
                      and self._capabilities(eid)[1]]
            low = max([1800, *(int(lo) for lo, _ in bounds)])
            high = min([10000, *(int(hi) for _, hi in bounds)])
            if low > high:
                low, high = 1800, 10000  # Mixed non-overlapping capabilities: outputs clamp individually.
            self._set_desired(True, kelvin=round(clamp(self._kelvin + action['step_kelvin'] * count, low, high)),
                              transition=0, reason=reason, relative_step=True)
            return True
        if kind in TIMED_ACTIONS:
            if self._start_timed_off(action, reason) == 'already_off':
                self._record('timed_off_skipped_already_off', rule=rule['name'], rule_id=rule['id'])
            return True
        if kind in ('relay_on', 'relay_off'):
            self._stop_hold_dim('relay')
            # Relay-only zones can preserve their virtual ON/OFF semantics.
            self._set_desired(kind == 'relay_on', reason=reason)
            return True
        if kind == 'toggle':
            if self._branches and not self._sleep_active:
                self._toggle_branches(reason=reason, brightness_pct=action.get('brightness_pct') or None,
                                      kelvin=action.get('kelvin') or None,
                                      transition=action.get('transition') if action.get('transition',-1)>=0 else None)
                return True
            self._set_desired(True if self._sleep_active and reason == 'physical' else not self._desired_on, brightness_pct=action.get('brightness_pct') or None, kelvin=action.get('kelvin') or None, transition=action.get('transition') if action.get('transition',-1)>=0 else None, reason=reason)
        elif kind == 'off':
            self._set_desired(False, transition=action.get('transition') if action.get('transition',-1)>=0 else None, reason=reason)
        elif kind in ('on', 'profile'):
            brightness = action.get('brightness_pct') or None
            kelvin = action.get('kelvin') or None
            transition = action.get('transition', -1)
            if kind == 'profile':
                profile = action.get('profile', 'night')
                from .schedule import category_values
                b,k = category_values(self._settings,profile)
                brightness = brightness or b
                kelvin = kelvin or k
            self._set_desired(True, brightness_pct=brightness, kelvin=kelvin,
                              transition=transition if transition >= 0 else None,
                              reason=reason)
        return True

    def _can_start_timed_off(self, reason):
        # A live test only borrows OFF bulbs. Do not extend its temporary ON
        # state with a background timer. Physical controls can still take over.
        return self._desired_on and (reason == 'physical' or not self._wake_test.running)

    def _start_timed_off(self, action, reason):
        """Start the shared switch-off engine without waiting for the timer."""
        if not self._can_start_timed_off(reason):
            return 'already_off'
        self._set_desired(False, reason=reason, slow_off=True,
                          transition=float(action.get('duration_seconds', 300)),
                          hold_off=action['type'] == 'delayed_off')
        return None

    def _cancel_occupancy_limit(self):
        if self._occupancy_cancel:
            self._occupancy_cancel()
        self._occupancy_cancel = self._occupancy_started = None

    def _arm_occupancy_limit(self, started):
        minutes = self._settings.get('motion_on_limit', 0)
        if not minutes or self._occupancy_started is not None:
            return
        self._occupancy_started = started

        @callback
        def expire(_now):
            if self._occupancy_started != started:
                return
            self._occupancy_cancel = self._occupancy_started = None
            if (not self.management_enabled or not self._desired_on or self._behaviors.active
                    or self._sleep_active or self._held_control or self._held_scheme_attributes()
                    or time.monotonic() < max(self._manual_until, self._occupancy_suspended_until)):
                return
            sensor = self._presence_state()
            self._occupancy_locked = sensor != STATE_OFF
            if self._motion_task and not self._motion_task.done():
                self._motion_task.cancel()
            self._set_desired(False, reason='occupancy_limit')
            self._record('occupancy_limit_reached', minutes=minutes)

        remaining = max(0, min(minutes * 60, started + minutes * 60 - time.time()))
        self._occupancy_cancel = async_call_later(self.hass, remaining, expire)

    def _restore_occupancy_limit(self, attrs):
        if (not self.management_enabled or not self._settings.get('motion_on_limit')
                or attrs.get('occupancy_limit_sensor') != self._motion_identity):
            return
        sensor = self._presence_state()
        self._occupancy_locked = (attrs.get('occupancy_limit_locked') is True
                                  and (sensor != STATE_OFF))
        started = attrs.get('occupancy_started')
        if self._desired_on and not self._occupancy_locked and type(started) in (float, int) and started > 0:
            self._arm_occupancy_limit(started)

    @callback
    def _presence_readings(self):
        return {eid: getattr(self.hass.states.get(eid), 'state', None) for eid in self._motion_ids}

    def _presence_state(self, readings=None):
        # A missing vote can prevent a decision but never counts as a vacancy.
        values = (self._presence_readings() if readings is None else readings).values()
        if sum(v == STATE_ON for v in values) >= self._motion_required:
            return STATE_ON
        if sum(v != STATE_OFF for v in values) < self._motion_required:
            return STATE_OFF
        return None

    def _presence_summary(self):
        if len(self._motion_ids) < 2:
            return {}
        readings = self._presence_readings()
        return {'occupancy_active_sensors': [e for e,v in readings.items() if v == STATE_ON],
                'occupancy_missing_sensors': [e for e,v in readings.items() if v not in (STATE_ON, STATE_OFF)],
                'occupancy_required': self._motion_required,
                'occupancy_result': self._presence_state(readings) or 'unknown'}

    def _occupancy_status(self):
        return {**({'occupancy_started': self._occupancy_started,
                    'occupancy_limit_locked': self._occupancy_locked,
                    'occupancy_limit_sensor': self._motion_identity}
                   if self._settings.get('motion_on_limit') else {}),
                'manual_hold_seconds': (-1 if self._manual_until == float('inf') else
                                        max(0, round(self._manual_until - time.monotonic()))),
                'occupancy_suspended_seconds': (-1 if max(self._manual_until,self._occupancy_suspended_until)==float('inf')
                    else max(0,round(max(self._manual_until,self._occupancy_suspended_until)-time.monotonic()))),
                'occupancy_adaptive': bool(self._settings.get('motion_adaptive')),
                'occupancy_current_timeout': round(self._motion_current_timeout)}

    def _cancel_presence_checks(self):
        self._occupancy_epoch += 1
        for key in ('_resume_cancel', '_recovery_cancel'):
            cancel = getattr(self, key)
            if cancel:
                cancel()
                setattr(self, key, None)

    def _presence_available(self):
        return (self.management_enabled and self._settings.get('motion_entity')
                and not (self._scene_owner or self._behaviors.active or self._behaviors.restoring
                         or self._sleep_active or self._pending_timed_off or self._held_control or self._hold_dim
                         or self._wake_test.running or self._occupancy_locked)
                and time.monotonic() >= max(self._manual_until, self._occupancy_suspended_until)
                and not self._presence_testing())

    def _arm_presence_resume(self):
        if 'occupancy' in self._automation_pauses:
            return
        mode = self._settings.get('motion_resume', 'recheck')
        until = max(self._manual_until, self._occupancy_suspended_until)
        if not self._settings.get('motion_entity') or mode == 'next' or until == float('inf'):
            return
        epoch = self._occupancy_epoch

        @callback
        def resume(_):
            if epoch != self._occupancy_epoch:
                return
            self._resume_cancel = None
            if time.monotonic() < until:
                self._arm_presence_resume()
                return
            if self._is_added:
                self.async_write_ha_state()
            if not self._presence_available() or self._recovery_cancel:
                return
            sensor = self._presence_state()
            if sensor == STATE_OFF and self._desired_on:
                self._record('occupancy_vacancy_rechecked', mode=mode)
                self._apply_presence(STATE_OFF, immediate=mode == 'off')
        self._resume_cancel = async_call_later(self.hass, max(0, until-time.monotonic()), resume)

    def _recover_presence(self, value):
        epoch = self._occupancy_epoch

        @callback
        def settled(_):
            if epoch != self._occupancy_epoch or self._recovery_cancel is not cancel:
                return
            self._recovery_cancel = None
            sensor = self._presence_state()
            if sensor == value and self._presence_available():
                self._record('occupancy_sensor_recovered', state=value)
                self._apply_presence(value)
        cancel = async_call_later(self.hass, 2, settled)
        self._recovery_cancel = cancel

    def suspend_occupancy(self, minutes):
        self._cancel_presence_checks()
        self._cancel_occupancy_limit()
        self._occupancy_suspended_until = (float('inf') if minutes == -1 else
                                           time.monotonic()+minutes*60 if minutes else 0)
        if not minutes:
            self._manual_until = 0
        self._arm_presence_resume()
        self._motion_vacant_since = None
        self._motion_recent_off = None
        if self._motion_task and not self._motion_task.done(): self._motion_task.cancel()
        self._record('occupancy_suspended' if minutes else 'occupancy_resumed',minutes=minutes)

    @callback
    def _motion_changed(self, event) -> None:
        # HA must run this synchronous listener on its event loop: the motion
        # handler creates/cancels asyncio tasks and publishes entity states.
        try:
            self._process_motion_event(event)
        except Exception as exc:
            self._error = str(exc)
            self._record('motion_dispatch_failed', error=str(exc),
                         traceback=traceback.format_exc())
            raise

    def _presence_testing(self):
        return any(input_test_active(self.hass, {'kind':'entity','entity_id':eid}) for eid in self._motion_ids)

    def _process_motion_event(self, event) -> None:
        if not self.management_enabled:
            return
        old, new = event.data.get('old_state'), event.data.get('new_state')
        eid = event.data.get('entity_id', self._settings.get('motion_entity'))
        if eid not in self._motion_ids:
            return
        # HA may already show the next sensor change while callbacks are queued.
        readings = self._motion_snapshot or self._presence_readings()
        readings[eid] = getattr(old, 'state', None)
        before = self._presence_state(readings)
        readings[eid] = getattr(new, 'state', None)
        value = self._presence_state(readings)
        if self._presence_testing():
            self._record('input_test_suppressed', action='motion')
            return
        if self._occupancy_locked:
            if value == STATE_OFF:
                self._occupancy_locked = False
                self._record('occupancy_limit_rearmed')
            elif len(self._motion_ids) > 1:
                self._publish_runtime_status()
            return
        if len(self._motion_ids) > 1:
            self._publish_runtime_status()
        if before == value:
            return
        if self._recovery_cancel:
            self._recovery_cancel()
            self._recovery_cancel = None
        if value not in (STATE_ON, STATE_OFF):
            if self._motion_task and not self._motion_task.done():
                self._motion_task.cancel()
            return
        if 'occupancy' in self._automation_pauses:
            self._record('motion_ignored_suspended')
            return
        if before not in (STATE_ON, STATE_OFF):
            # A reading received during a hold must not become a delayed ON.
            if time.monotonic() < max(self._manual_until,self._occupancy_suspended_until):
                return
            self._recover_presence(value)
            return
        self._record('motion_state_changed', publish=False,
                     previous=before, state=value)
        if time.monotonic() < self._occupancy_suspended_until:
            self._record('motion_ignored_suspended')
            return
        if time.monotonic() < self._manual_until:
            self._record('motion_ignored_manual_override')
            return
        self._apply_presence(value)

    @callback
    def _lux_changed(self, event):
        self._read_lux(event.data.get('new_state'))

    def _read_lux(self, sensor):
        try:
            reading = float(sensor.state) if sensor else None
        except (ValueError, TypeError):
            return None
        if reading is None or not 0 <= reading < float('inf'):
            return None
        # A new motion event does not make an old sensor sample fresh.
        updated = getattr(sensor, 'last_updated', None)
        age = max(0, (dt_util.utcnow() - updated).total_seconds()) if updated else 0
        self._last_lux = (time.monotonic() - age, reading)
        return reading

    def _apply_presence(self, value, *, immediate=False):
        if 'occupancy' in self._automation_pauses:
            return
        if self._motion_task and not self._motion_task.done():
            self._motion_task.cancel()
        if value == STATE_ON:
            if self._settings.get('motion_adaptive') and self._motion_recent_off is not None:
                gap = time.monotonic()-self._motion_recent_off
                if gap <= 60:
                    self._motion_current_timeout = min(float(self._settings['motion_max_timeout']),max(self._motion_current_timeout+15,self._motion_current_timeout*1.5))
                else:
                    self._motion_current_timeout = max(float(self._settings['motion_timeout']), self._motion_current_timeout*.9)
                self._record('occupancy_timeout_adjusted',seconds=round(self._motion_current_timeout))
            self._motion_recent_off = None
            lux_entity = self._settings.get('lux_entity')
            if lux_entity:
                lux = self.hass.states.get(lux_entity)
                raw_limit = self._settings.get('lux_threshold', 40)
                limit = threshold_value(raw_limit, self.hass.states)
                if limit is None or (isinstance(raw_limit, str) and not 0 <= limit <= 100000):
                    self._record('lux_threshold_unavailable')
                    return
                reading = self._read_lux(lux)
                if reading is None:
                    fallback = self._settings.get('lux_fallback', 'ignore')
                    self._record('lux_unavailable', fallback=fallback)
                    if fallback == 'block':
                        self._record('motion_ignored_missing_lux')
                        return
                    if fallback == 'recent':
                        if not self._last_lux or time.monotonic()-self._last_lux[0] > self._settings['lux_max_age']*60:
                            self._record('motion_ignored_missing_lux')
                            return
                        reading = self._last_lux[1]
                    if fallback == 'schedule' and self._current_profile() == 'day':
                        self._record('motion_ignored_missing_lux')
                        return
                if reading is not None and reading > limit:
                    self._record('motion_ignored_bright_room')
                    return
            if self._settings.get('motion_mode') == 'presence':
                # Presence means ON even if already on; it immediately interrupts
                # an unfinished 15-second fade-out from the previous absence.
                configured = int(self._settings.get('motion_on_brightness', 0))
                configured_fade = float(self._settings.get('motion_on_transition', -1))
                self._set_desired(True, brightness_pct=configured or None,
                                  transition=configured_fade if configured_fade >= 0 else None,
                                  reason='motion')
            elif not self._desired_on:
                self._set_desired(True, reason='motion')
        elif immediate:
            self._set_desired(False, reason='motion')
        else:
            self._vacancy_deadline = (dt_util.utcnow() + timedelta(seconds=self._motion_current_timeout)).isoformat()
            self._motion_task = self.hass.async_create_task(self._motion_timeout())
            self._publish_runtime_status()

    async def _motion_timeout(self) -> None:
        try:
            await asyncio.sleep(max(0, self._motion_current_timeout))
            # Never finish an old absence event after presence returned, or
            # while the occupancy source is unknown/unavailable.
            sensor = self._presence_state()
            if sensor != STATE_OFF:
                self._record('occupancy_off_cancelled_sensor_changed')
                return
            if self._presence_available() and self._desired_on:
                self._motion_recent_off = time.monotonic()
                self._set_desired(False, reason='motion')
        finally:
            if self._motion_task is asyncio.current_task():
                self._vacancy_deadline = None
                self._publish_runtime_status()

    def _stop_hold_dim(self, reason, *, clear=False):
        state = self._hold_dim
        self._hold_dim = None
        if clear:
            self._held_control = None
        if state is not None:
            if state.get('cancel'):
                state['cancel']()
            self._record('smart_hold_stopped', reason=reason)

    def _alternating_step_direction(self, rule, reason):
        # A long press can emit several identical events while held. If a
        # matching release is linked, use one direction throughout that press.
        # With one-shot inputs (no release mapping) retain per-event alternation.
        trigger = rule['trigger']
        if reason == 'physical' and trigger['type'] == 'input' and trigger.get('gesture') == 'long':
            from .control_capabilities import control_matches, source_supports_gesture
            sources = self._settings.get('sources', [])
            start = next((s for s in sources if source_identity(s) == trigger['source']), None)
            releases = set()
            if start:
                for source in sources:
                    if not control_matches(start, source) or not source_supports_gesture(source, 'release'):
                        continue
                    if source['kind'] == 'event' and not source.get('event_type'):
                        # Wildcard event sources need evidence of a release type.
                        st = self.hass.states.get(source.get('entity_id'))
                        events = st.attributes.get('event_types', []) if st else []
                        if not isinstance(events, (list, tuple)) or not any(
                                isinstance(e, str) and action_intent(e) == 'release' for e in events):
                            continue
                    releases.add(source_identity(source))
            if releases:
                now = time.monotonic()
                session = self._step_hold_sessions.get(rule['id'])
                # A missing release must not lock one direction forever. An
                # idle gap is a recovery fallback, not an output timer.
                if (session and session['start'] == trigger['source']
                        and now - session['last'] <= 3):
                    session['last'] = now
                    return session['direction']
                direction = self._alternating_direction(rule, minimum=1)
                self._step_hold_sessions[rule['id']] = {
                    'start':trigger['source'], 'releases':releases,
                    'direction':direction, 'last':now}
                return direction
        return self._alternating_direction(rule, minimum=1)

    def _alternating_direction(self, rule, *, minimum, off_at_minimum=False):
        # Runtime-only, independent per light and rule. Do not spend a press
        # on an already reached boundary; an OFF-capable hold can still dim
        # to OFF at its minimum. No direction changes on skipped rules.
        key = (rule['id'], rule['action']['type'])
        direction = self._next_dim_direction.get(key, -1)
        if not self._desired_on:
            direction = 1
        elif direction < 0 and self._brightness_pct <= minimum and not off_at_minimum:
            direction = 1
        elif direction > 0 and self._brightness_pct >= 100:
            direction = -1
        self._next_dim_direction[key] = -direction
        return direction

    def _start_hold_dim(self, rule):
        action = rule['action']
        self._stop_hold_dim('new_hold', clear=True)
        self._held_control = (rule['trigger']['source'], action['release_source'])
        full_range = action.get('direction') == 'state_full_range'
        floor = 1 if full_range else int(action['minimum_pct'])
        direction = (-1 if self._desired_on else 1)
        if action.get('direction') == 'alternate':
            direction = self._alternating_direction(rule, minimum=floor,
                                                     off_at_minimum=action['off_at_minimum'])
        state = {'direction':direction, 'floor':floor, 'delta':max(1, round(100*.4/action['duration_seconds'])),
                 'deadline':time.monotonic()+20, 'off':full_range or action['off_at_minimum'], 'cancel':None}
        if rule['trigger']['source'].startswith('tasmota_action|'):
            state['heartbeat']=time.monotonic()
        self._hold_dim = state
        if not self._desired_on:
            self._set_desired(True, brightness_pct=floor, transition=0, reason='physical', relative_step=True, hold_step=True)
        self._record('smart_hold_started', direction=direction)
        @callback
        def step(_now):
            if self._hold_dim is not state:
                return
            state['cancel'] = None
            if not self.management_enabled or time.monotonic() >= state['deadline']:
                self._stop_hold_dim('timeout')
                return
            if 'heartbeat' in state and time.monotonic()-state['heartbeat']>1.2:
                self._stop_hold_dim('tasmota_heartbeat_timeout')
                return
            # Do not cancel an in-flight power recovery or output update.
            if not (self._active_task and not self._active_task.done()):
                target = int(clamp(self._brightness_pct + state['direction']*state['delta'], min(state['floor'],self._brightness_pct) if state['direction']<0 else state['floor'], 100))
                if (state['direction'] < 0 and target <= state['floor'] and state['off']
                        and (not full_range or self._brightness_pct <= state['floor'])):
                    self._set_desired(False, transition=0, reason='physical', hold_step=True)
                    self._stop_hold_dim('minimum')
                    return
                if target != self._brightness_pct:
                    self._set_desired(True, brightness_pct=target, transition=0, reason='physical', relative_step=True, hold_step=True)
                # Full-range mode gives a real minimum-brightness step before
                # OFF, so releasing at 1% leaves the light on at 1%.
                if target == 100 or (target <= state['floor'] and not (full_range and state['direction'] < 0)):
                    self._stop_hold_dim('limit')
                    return
            state['cancel'] = async_call_later(self.hass,.4,step)
        state['cancel'] = async_call_later(self.hass,.4,step)
        return True

    def _set_desired(self, desired_on: bool, *, brightness_pct: int | None = None,
                     kelvin: int | None = None, transition: float | None = None,
                     apply_color_temperature: bool | None = None, scene_outputs=None, scheme_rgb=None,
                     reason: str = 'virtual_light', avoid_startup: bool = False,
                     branch_plan=None, slow_off: bool = False, hold_off: bool = False, relative_step: bool = False, hold_step: bool = False) -> None:
        if not self.management_enabled and reason != 'virtual_light':
            return
        if reason == 'motion' and not self._behaviors.allow_motion():
            return
        self._wake_test.interrupt()
        if not hold_step:
            self._stop_hold_dim('new_command')
        # A background profile refresh must not swallow a physical press that
        # is still waiting for its second tap. Manual commands can supersede it.
        if reason != 'schedule':
            self._cancel_pending_presses('output:' + reason)
        if self._behaviors.active:
            if reason in ('physical','virtual_light'): self._behaviors.manual(reason)
            elif self._behaviors.active['type']=='while': return
            else: self._behaviors.interrupt(reason)
        if avoid_startup and self._needs_adopt:
            return
        if self._scene_owner and reason!='scene' and self._scene_owner.interrupt(self,reason):
            self._record('scene_request_blocked', reason=reason)
            return
        self._color_effect.stop('new_command' if desired_on else 'off')
        self.cancel_sleep_fade(reason)
        active = self._schedule_values()
        profile_b, profile_k = active.brightness, active.kelvin
        self._profile = active.category
        if desired_on and not self._desired_on and self._settings['scheme_resume']=='next_on':
            self._clear_scheme_hold('next_on')
        if desired_on and reason in ('physical','virtual_light'):
            self._hold_scheme(({ 'brightness' } if brightness_pct is not None else set()) | ({ 'color' } if kelvin is not None else set()), reason)
        held = self._held_scheme_attributes()
        if desired_on and (self._desired_on or self._settings['scheme_resume']!='next_on'):
            if self._desired_on and reason in ('physical','virtual_light') and (brightness_pct is not None or kelvin is not None):
                if not relative_step:
                    self._sleep_sync_brightness()
                if brightness_pct is None: profile_b = self._brightness_pct
                if kelvin is None: profile_k = self._kelvin
            if brightness_pct is None and 'brightness' in held: profile_b = self._brightness_pct
            if kelvin is None and 'color' in held: profile_k = self._kelvin
        # A one-shot scheme carries its own RGB/white choice, independent of
        # the assigned scheme and of the white-temperature checkbox.
        self._scheme_rgb = scheme_rgb
        if apply_color_temperature is None and not scene_outputs and desired_on and kelvin is None and 'color' not in held:
            self._scheme_rgb = active.rgb
        self._lux_sample = (dt_util.now().timestamp(), 0) if self._settings.get('lux_control') else None
        self._scheme_last_values = (profile_b if 'brightness' not in held else None, profile_k if 'color' not in held and self._settings.get('set_color_temperature') else None, self._scheme_rgb)
        self._brightness_pct = int(clamp(brightness_pct if brightness_pct is not None else profile_b, 1, 100))
        if apply_color_temperature is not False:
            self._kelvin = int(clamp(kelvin if kelvin is not None else profile_k, 1800, 10000))
        if reason == 'motion' and desired_on:
            if not self._desired_on:
                self._arm_occupancy_limit(time.time())
        elif not desired_on or reason != 'schedule':
            self._cancel_occupancy_limit()
        self._branch_plan = branch_plan if branch_plan is not None else {
            row['id']: desired_on for row in self._branches
            if not scene_outputs or any(e in scene_outputs for e in row['lights'] or [row['relay']])}
        if scene_outputs and self._branches:
            for row in self._branches:
                ids = row['lights'] or [row['relay']]
                if row['id'] in self._branch_plan:
                    self._branch_plan[row['id']] = any(
                        scene_outputs[e]['brightness'] if e in scene_outputs
                        else self.hass.states.is_state(e, STATE_ON) for e in ids)
            desired_on = any(self._branch_plan.values())
        self._desired_on = bool(desired_on or slow_off)
        if self._branches and len(self._branch_plan)<len(self._branches):
            self._desired_on |= any(observed(self.hass, b)==STATE_ON for b in self._branches
                                    if b['id'] not in self._branch_plan)
        if slow_off:
            self._sleep_sync_brightness()
        if reason != 'schedule':
            self._cancel_presence_checks()
            if self._motion_task and not self._motion_task.done() and self._motion_task is not asyncio.current_task():
                self._motion_task.cancel()
        if desired_on and self._occupancy_suspended_until == float('inf') and reason in ('physical','virtual_light'):
            self._occupancy_suspended_until = 0
        if reason in ('physical', 'virtual_light'):
            hold = float(self._settings.get('manual_hold_minutes', 15)) * 60
            if self._settings.get('motion_entity') and self._settings.get('motion_resume') == 'manual':
                self._manual_until = 0 if self._manual_until == float('inf') else float('inf')
            else:
                self._manual_until = time.monotonic() + hold
            if hold or self._occupancy_suspended_until > time.monotonic():
                self._arm_presence_resume()
        self._needs_adopt = False
        if self._state_reconcile_cancel:
            self._state_reconcile_cancel()
            self._state_reconcile_cancel = None
        self._generation += 1
        self._output_intents.clear()
        if self._output_repair_task and not self._output_repair_task.done():
            self._output_repair_task.cancel()
        self._scene_outputs = scene_outputs or {}
        self._scheme_color_override = ((self._generation, apply_color_temperature)
                                       if apply_color_temperature is not None else None)
        self._cancel_pending_verification()
        self._slow_off_generation = self._generation if slow_off else -1
        self._hold_off = hold_off and slow_off
        if self._active_task and not self._active_task.done():
            self._active_task.cancel()
            self._record('sequence_interrupted', reason=reason)
        fade = float(transition if transition is not None else self._settings['fade_in' if desired_on else 'fade_out'])
        total = (max(0, len(self._lights) - 1) * float(self._settings.get('delay_ms', 0)) / 1000)
        total += max(0, len(self._relay_outputs) - 1) * float(self._settings.get('relay_delay_ms', 0)) / 1000
        if self._lights and self._relay_outputs:
            total += float(self._settings.get('relay_on_settle_ms', 500)) / 1000
        longest = fade if slow_off else max((fade_duration(self._settings, eid, desired_on, fade) for eid in self._lights), default=fade)
        if scene_outputs:
            longest = max(longest,fade)
        extra = max((float(self._settings.get("per_light", {}).get(eid, {}).get("extra_delay_ms", 0))/1000 for eid in self._lights), default=0)
        if slow_off:
            # Estimate includes staggered targets and relay sequencing; actual completion
            # is governed by the output task, not by the displayed countdown.
            duration = fade + total + extra
            self._sleep_deadline = time.monotonic() + duration
            self._sleep_end_at = (dt_util.utcnow() + timedelta(seconds=duration)).isoformat()
            self._sleep_status = 'running'
            self._sleep_cancel_reason = None
            self._record('slow_off_started', seconds=fade, mode='delayed_off' if self._hold_off else 'slow_off')
        self._suppress_target_until = time.monotonic() + longest + total + extra + 2.0
        self._record('desired_state', value='on' if self._desired_on else 'off', reason=reason, pending_off=slow_off)
        self._active_reason = reason
        self._active_task = self.hass.async_create_task(self._apply_outputs(desired_on, fade, self._generation))
        self._active_task.add_done_callback(partial(self._publish_sequence_done, hold_step=hold_step))
        self._publish_runtime_status()

    @callback
    def _publish_sequence_done(self, task, *, hold_step=False) -> None:
        # The task may have been replaced by a newer command or unloaded.
        if self._active_task is task:
            if self._failures and self._hold_dim:
                self._stop_hold_dim('output_failed')
            # A release can arrive between a successful dimming step and this
            # callback. The bulb may still report ON at its previous brightness.
            # Wait for the normal settling interval before adopting that report.
            if self._failures or (not hold_step and self._observed_state() == (STATE_ON if self._desired_on else STATE_OFF)):
                self._reconcile_idle(force=True)
            self._schedule_state_reconcile()
            self._publish_runtime_status()

    def _publish_runtime_status(self) -> None:
        notify_runtime(self)
        if self._is_added:
            try:
                self.async_write_ha_state()
            except Exception:
                _LOGGER.exception('Unable to publish output sequence status for %s', self._attr_name)

    async def async_turn_on(self, **kwargs: Any) -> None:
        pct = kwargs.get(ATTR_BRIGHTNESS)
        if pct is not None:
            pct = round(clamp(pct / 255 * 100, 1, 100))
        self._set_desired(True, brightness_pct=pct,
                          kelvin=kwargs.get(ATTR_COLOR_TEMP_KELVIN),
                          transition=kwargs.get(ATTR_TRANSITION))

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._set_desired(False, transition=kwargs.get(ATTR_TRANSITION))

    async def _apply_outputs(self, desired: bool, fade: float, generation: int) -> None:
        """Coordinate relay outputs and bulbs, respecting cancellation.

        ON: relays first, allow power-up, then apply bulb profiles.
        OFF: finish bulb fades first, then switch the relays off.
        For a relay-only zone, output switches receive the command immediately.
        No output service is called just because the integration starts.
        """
        try:
            if self._color_effect.task:
                await asyncio.gather(self._color_effect.task,return_exceptions=True)
                if self._generation != generation:
                    return
            if self._branches:
                plan = dict(self._branch_plan)
                rows = [r for r in self._branches if r['id'] in plan]
                if not desired and self._settings.get('reverse_off', True):
                    rows.reverse()
                async def run(index, row):
                    try:
                        if index and self._settings.get('relay_delay_ms'):
                            await asyncio.sleep(index * self._settings['relay_delay_ms'] / 1000)
                        if generation != self._generation:
                            return
                        on = plan[row['id']]
                        duration = fade if on == desired else self._settings['fade_in' if on else 'fade_out']
                        await self._drive_outputs(on, duration, generation, row['lights'],
                                                  [row['relay']] if row['relay'] else [], row['keep'])
                    except Exception as exc:
                        self._report_failure(row['relay'] or row['lights'][0], str(exc))
                await asyncio.gather(*(run(i, row) for i, row in enumerate(rows)))
            else:
                await self._drive_outputs(desired, fade, generation, self._lights,
                                          self._relay_outputs, self._keep_relay_power())
            if generation == self._generation:
                if self._sleep_active:
                    self._clear_sleep('failed' if self._failures else 'completed')
                    if self._failures:
                        self._sync_from_targets()
                    else:
                        self._desired_on = False
                    self._record('slow_off_failed' if self._failures else 'slow_off_completed')
                self._record('sequence_commands_finished', requested_state='on' if desired else 'off', failures=len(self._failures))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if generation == self._generation and self._sleep_active:
                self._clear_sleep('failed')
                self._sync_from_targets()
                self._record('slow_off_failed', reason=str(exc))
            self._error = str(exc)
            self._record('output_sequence_error', error=str(exc))
            _LOGGER.exception('Output sequence failed for %s', self._attr_name)

    async def _drive_outputs(self, desired, fade, generation, lights, relays, keep):
        if desired:
            if not await self._ensure_power(generation, lights, relays=relays):
                self._record('bulb_command_skipped', reason='relay_unavailable')
                return
            if generation == self._generation and lights:
                await self._apply_lights(True, fade, generation, lights)
        else:
            if lights and not (relays and all(self.hass.states.is_state(eid, STATE_OFF) for eid in relays)):
                # A native HA transition is initiated by the service call,
                # but its completion is not awaited. Keep power available
                # until the estimated end of the longest bulb fade.
                started = time.monotonic()
                await self._apply_lights(False, fade, generation, lights)
                spacing = float(self._settings.get('delay_ms', 0)) / 1000
                duration = max((i * spacing + float(
                    self._settings.get('per_light', {}).get(light, {}).get('extra_delay_ms', 0)) / 1000
                    + (fade if generation == self._slow_off_generation else getattr(self,"_scene_outputs",{}).get(light,{}).get("fade",fade_duration(self._settings, light, False, fade)))
                    for i, light in enumerate(reversed(lights) if self._settings.get('reverse_off', True)
                                               else lights)), default=0)
                remaining = duration - (time.monotonic() - started)
                if relays and remaining > 0:
                    await asyncio.sleep(remaining)
            elif generation == self._slow_off_generation:
                await asyncio.sleep(fade)
            if generation == self._generation:
                if not keep:
                    if self._settings['verify_outputs'] and lights and any(e in self._failures for e in lights):
                        self._record('supply_off_skipped',reason='bulb OFF not confirmed')
                    else:
                        await self._apply_relays(False, generation, relays)

    async def _wait_for_states(self, entities, states, generation, timeout, *, require_all=True) -> bool:
        deadline = time.monotonic() + timeout
        while generation == self._generation:
            ready = [self.hass.states.get(eid) is not None and self.hass.states.get(eid).state in states
                     for eid in entities]
            if (all(ready) if require_all else any(ready)):
                return True
            if time.monotonic() >= deadline:
                return False
            await asyncio.sleep(min(.2, max(0, deadline - time.monotonic())))
        return False

    async def _ensure_power(self, generation: int, targets=None, *, relays=None) -> bool:
        """Restore configured supply on demand, wait for real HA state, never guess wiring."""
        targets = self._lights if targets is None else list(targets)
        if relays is None and self._branches:
            results = await asyncio.gather(*(self._ensure_power(generation, subset, relays=[row['relay']])
                for row in self._branches if row['relay'] and
                (subset := [e for e in row['lights'] if e in targets])))
            return all(results)
        relays = self._relay_outputs if relays is None else relays
        mixed = bool(targets and relays)
        if not mixed:
            return await self._apply_relays(True, generation, relays)
        timeout = float(self._settings.get('power_ready_timeout', 20))
        was_off = any(not self.hass.states.is_state(eid, STATE_ON) for eid in relays)
        if was_off:
            self._record('power_recovery_started', relays=relays)
        # An updating relay may itself be temporarily unavailable.
        if not await self._wait_for_states(relays, (STATE_ON, STATE_OFF), generation, timeout):
            if generation == self._generation:
                for eid in relays:
                    if self._is_missing(eid): self._report_failure(eid, 'supply relay unavailable')
                self._record('power_recovery_failed', reason='relay_unavailable')
            return False
        # A temporarily unavailable relay may come back already powered.
        # Only a command actually sent by this sequence needs a settling delay.
        switched_on = []
        if not await self._apply_relays(True, generation, relays, switched_on=switched_on):
            return False
        if not await self._wait_for_states(relays, (STATE_ON,), generation, timeout):
            if generation == self._generation:
                for eid in relays:
                    if not self.hass.states.is_state(eid, STATE_ON): self._report_failure(eid, 'supply ON not confirmed')
                self._record('power_recovery_failed', reason='relay_on_not_confirmed')
            return False
        if switched_on:
            settle = self._settings.get('relay_on_settle_ms', 500)
            if self._press_trace.get():
                self._record('relay_settling', publish=False, duration_ms=settle)
            if settle:
                await asyncio.sleep(float(settle) / 1000)
        waited = bool(targets and any(self._is_missing(eid) for eid in targets))
        if waited:
            self._record('power_waiting_for_lights', targets=targets)
            await self._wait_for_states(targets, (STATE_ON, STATE_OFF), generation, timeout)
        if generation != self._generation:
            return False
        if not all(self.hass.states.is_state(eid, STATE_ON) for eid in relays):
            self._record('power_recovery_failed', reason='relay_lost_power')
            return False
        missing = [eid for eid in targets if self._is_missing(eid)]
        if targets and len(missing) == len(targets):
            for eid in missing: self._report_failure(eid, 'bulb not available after supply ON')
            self._record('power_recovery_failed', reason='lights_not_ready', targets=missing)
            return False
        if was_off or waited:
            self._record('power_recovery_partial' if missing else 'power_recovery_finished', unavailable=missing)
        return True

    async def _apply_relays(self, desired: bool, generation: int, outputs=None, *, switched_on=None) -> bool:
        """Apply explicit ON/OFF, never switch.toggle, to avoid state races.

        The relay must remain in detached mode *at the device*. Never set
        decoupling or power-on behavior through this method.
        """
        relays = list(self._relay_outputs if outputs is None else outputs)
        if not desired and self._settings.get('reverse_off', True):
            relays.reverse()
        gap = float(self._settings.get('relay_delay_ms', 0)) / 1000
        for index, relay in enumerate(relays):
            if index:
                await asyncio.sleep(gap)
            # A slow supply must not delay an unrelated relay.
            async with self._branch_locks.get(relay, self._relay_lock):
                if generation != self._generation:
                    return False
                state = self.hass.states.get(relay)
                if state is None or state.state not in (STATE_ON, STATE_OFF):
                    self._report_failure(relay, 'relay unavailable')
                    return False
                if state.state == (STATE_ON if desired else STATE_OFF):
                    if not await self._verify_output('switch',relay,desired,{},generation): return False
                    self._report_success(relay)
                    continue
                if not relay.startswith('switch.'):
                    self._report_failure(relay, 'not a switch entity')
                    return False
                try:
                    await self._output_service('switch', relay, 'turn_on' if desired else 'turn_off')
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    self._report_failure(relay, str(exc))
                    return False
                if not await self._verify_output('switch',relay,desired,{},generation):
                    return False
                self._report_success(relay)
                if desired and switched_on is not None:
                    switched_on.append(relay)
                self._record('relay_command_sent', relay=relay,
                             requested_state='on' if desired else 'off')
        return generation == self._generation

    def _fade_plan(self, entity_id, state, tuning, desired, fade, slow_off):
        dimmable, color_temp, transition = self._capabilities(entity_id)
        strategy = tuning.get('fade_strategy', 'auto')
        origin = 'individual light'
        if strategy == 'auto':
            strategy = self._settings.get('fade_strategy', 'auto')
            origin = 'lighting scheme' if self._settings.get('active_lighting_scheme') else 'light default'
        if strategy == 'auto':
            strategy = 'native' if desired else 'hybrid'
            origin += ' / automatic'
        configured_fade = fade
        if not slow_off:
            if strategy == 'instant':
                fade = 0
            if not transition and strategy != 'software':
                fade = 0
        # Describe the branch actually taken, not the configured label.
        if not desired and state.state == STATE_OFF:
            method, explanation = 'already_off', 'Output already OFF'
        elif slow_off:
            stepped = not self._hold_off and dimmable and isinstance(state.attributes.get('brightness'), (int, float))
            method = 'timed_steps' if stepped else 'delayed_off'
            explanation = 'Timed OFF overrides normal fade method' if stepped or self._hold_off else 'No usable brightness for timed fade; wait then OFF'
        elif strategy == 'software' and dimmable and fade > 0:
            method, explanation = 'software', 'Software brightness steps'
        elif fade <= 0 or not transition:
            method = 'instant'
            explanation = 'No native transition support' if not transition and configured_fade > 0 and strategy != 'instant' else 'Zero duration or instant setting' if fade <= 0 else 'Software steps require dimming'
        elif desired and strategy == 'two_step' and dimmable and state.state == STATE_OFF:
            method, explanation = 'two_step', 'Start at minimum brightness, then native fade'
        elif not desired and strategy in ('hybrid', 'two_step') and dimmable:
            method, explanation = 'hybrid', 'Dim to minimum, then OFF'
        else:
            method, explanation = 'native', 'Native transition command'
        decision = {'at': dt_util.utcnow().isoformat(), 'direction': 'on' if desired else 'off',
                    'method': method, 'strategy': strategy, 'origin': origin, 'reason': explanation,
                    'seconds': 0 if method in ('instant', 'already_off') else fade}
        return dimmable, color_temp, transition, strategy, fade, decision

    def _on_payload(self, state, tuning, dimmable, color_temp, generation, entity_id=None):
        value = getattr(self,'_scene_outputs',{}).get(entity_id,{})
        target_b, target_k = scaled_profile(value.get('brightness',self._brightness_pct),
                                            value.get('kelvin',self._kelvin), tuning)
        attrs = {'brightness_pct': target_b} if dimmable else {}
        override = self._scheme_color_override
        apply_color = (override[1] if override and override[0] == generation
                       else self._settings.get('set_color_temperature', True))
        if value.get('raw'):
            target_b, target_k = value['brightness'],value['kelvin']
            if dimmable:
                attrs['brightness_pct'] = target_b
        if value.get('rgb_color'):
            attrs['rgb_color'] = value['rgb_color']
        elif value.get('effect'):
            attrs['effect'] = value['effect']
        elif not value and self._scheme_rgb and reported_modes(state) & COLOR_MODES_RGB:
            attrs['rgb_color'] = list(self._scheme_rgb)
        elif color_temp and apply_color and not value.get('no_white'):
            attrs['color_temp_kelvin'] = int(clamp(target_k, *kelvin_bounds(state)))
        return target_b, attrs

    def _group_plan(self, targets, desired, fade, generation):
        if (len(targets) < 2 or generation != self._generation
                or self._sleep_active or generation == self._slow_off_generation
                or self._hold_off or not self._is_added
                or (desired and any(not self._powered(e) for e in targets))):
            return None
        group = find_group(self.hass, targets, self._bridge_inventory)
        if not group:
            return None
        grouped = self.hass.states.get(group)
        modes = reported_modes(grouped)
        caps = runtime_capabilities(grouped)
        if not modes or grouped.attributes.get('supported_features') is None:
            return None
        payload = None
        decisions = {}
        for eid in targets:
            state = self.hass.states.get(eid)
            tuning = self._settings.get('per_light', {}).get(eid, {})
            if (not state or state.state not in (STATE_ON, STATE_OFF)
                    or tuning.get('extra_delay_ms') or reported_modes(state) != modes
                    or state.attributes.get('supported_features') is None
                    or runtime_capabilities(state) != caps or self._capabilities(eid) != caps
                    or (caps[1] and kelvin_bounds(state) != kelvin_bounds(grouped))):
                return None
            duration = fade_duration(self._settings, eid, desired, fade)
            dim, temp, _, _, duration, decision = self._fade_plan(
                eid, state, tuning, desired, duration, False)
            if decision['method'] not in ('instant', 'native'):
                return None
            attrs = self._on_payload(state, tuning, dim, temp, generation)[1] if desired else {}
            if duration > 0:
                attrs['transition'] = duration
            if payload is not None and attrs != payload:
                return None
            payload = attrs
            decisions[eid] = decision
        return group, payload, decisions

    async def _apply_group(self, plan, desired, generation):
        group, payload, decisions = plan
        grace = payload.get('transition', 0)
        attrs = {key: value for key, value in payload.items() if key != 'transition'}
        self._last_fade_decisions.update(decisions)
        for eid in decisions:
            self._begin_feedback(eid, desired, attrs, generation, grace)
            self._remember_output_intent(eid, desired, attrs, generation, grace)
        try:
            await self._service(group, 'turn_on' if desired else 'turn_off', **payload)
            self._record('group_command_sent', light=group, count=len(decisions))
        except Exception as exc:
            # Delivery may be partial. Only retry unconfirmed members.
            self._record('group_command_error', light=group, error=str(exc))

        async def verify(eid):
            if generation == self._generation and await self._verify_output(
                    'light', eid, desired, attrs, generation, grace=grace):
                self._report_success(eid)

        async with asyncio.TaskGroup() as tasks:
            for eid in decisions:
                tasks.create_task(verify(eid))

    async def _apply_lights(self, desired: bool, fade: float, generation: int, targets=None) -> None:
        targets = list(self._lights if targets is None else targets)
        if not desired and self._settings.get('reverse_off', True):
            targets.reverse()
        spacing = float(self._settings.get('delay_ms', 0)) / 1000
        try:
            if not spacing and not getattr(self,'_scene_outputs',None) and self._settings.get('native_group_commands'):
                try:
                    plan = self._group_plan(targets, desired, fade, generation)
                except Exception:
                    _LOGGER.debug('Cannot verify native group', exc_info=True)
                    plan = None
                if plan:
                    await self._apply_group(plan, desired, generation)
                    return
            async with asyncio.TaskGroup() as group:
                for index, target in enumerate(targets):
                    scene = getattr(self,'_scene_outputs',{}).get(target)
                    if getattr(self,'_scene_outputs',None) and not scene:
                        continue
                    on = desired and (not scene or bool(scene['brightness']))
                    group.create_task(self._apply_one(target, on, fade,
                                                       index * spacing, generation))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self._error = str(exc)
            self._record('sequence_error', error=str(exc))
            _LOGGER.exception('Smart zone %s failed', self._attr_name)

    def _capabilities(self, entity_id: str) -> tuple[bool, bool, bool]:
        return runtime_capabilities(self.hass.states.get(entity_id),
                                    self._settings.get('per_light', {}).get(entity_id))

    async def _service(self, entity_id: str, operation: str, **attrs: Any) -> None:
        await self._output_service('light', entity_id, operation, **attrs)

    async def _output_service(self, domain: str, entity_id: str, operation: str, **attrs: Any) -> None:
        kwargs = {'context': Context()}
        if self._behaviors.active or self._behaviors.restoring:
            context = Context()
            self._behaviors.contexts.append(context.id)
            kwargs['context'] = context
        if self._sleep_active:
            context = Context()
            self._sleep_contexts.add(context.id)
            kwargs['context'] = context
            state = self.hass.states.get(entity_id)
            old = state.attributes.get('brightness') if state else None
            pct = attrs.get('brightness_pct')
            self._sleep_expected[entity_id] = {'operation': operation,
                'low': round(pct * 255 / 100) if isinstance(pct, (int, float)) else None,
                'high': old}
        if trace := self._press_trace.get():
            self._press_contexts.append((kwargs['context'].id, trace))
            self._record('output_dispatched', publish=False, light=entity_id, operation=operation,
                         transition_ms=round(attrs.get('transition', 0)*1000))
        self._own_output_contexts.append(kwargs['context'].id)
        await self.hass.services.async_call(domain, operation,
                                            {'entity_id': entity_id, **attrs}, blocking=True, **kwargs)

    def _cancel_pending_verification(self) -> None:
        """Retire in-flight status when a newer generation owns the outputs."""
        self._feedback.cancel_all()
        self._external.reset()
        self._verification = {
            eid: {**value, 'status': 'cancelled'} if value.get('status') == 'pending' else value
            for eid, value in self._verification.items()
        }

    def _begin_feedback(self, eid, desired, attrs, generation, fade=0):
        if self._is_added and generation == self._generation:
            matched, _ = self._intent_matches(eid, {
                'state': STATE_ON if desired else STATE_OFF, 'attrs': attrs})
            self._feedback.begin(eid, generation, dt_util.utcnow(), matched, fade)

    def _finish_feedback(self, eid, generation, status):
        if status != 'pending':
            self._feedback.finish(eid, generation, status, self.hass.states.get(eid), dt_util.utcnow())

    def _intent_status(self, eid, intent, status, **detail):
        self._finish_feedback(eid, intent['generation'], status)
        self._verification[eid] = {'status': status, 'requested_state': intent['state'],
                                   'attempts': intent['attempts'] + 1, 'expected': intent['attrs'],
                                   'at': dt_util.utcnow().isoformat(), **detail}

    def _intent_matches(self, eid, intent):
        from .verification import matches_report
        return matches_report(self.hass.states.get(eid), intent['state'], intent['attrs'],
                              self._settings['verify_brightness_tolerance'],
                              self._settings['verify_kelvin_tolerance'])

    def _end_pending_check(self, eid, intent, status='cancelled'):
        """Stop displaying activity without inventing a bulb acknowledgement."""
        if self._verification.get(eid, {}).get('status') == 'pending':
            self._intent_status(eid, intent, status)
            self._publish_runtime_status()

    def _discard_intent(self, eid):
        intent = self._output_intents.pop(eid, None)
        if intent is not None:
            self._end_pending_check(eid, intent)
        self._feedback.cancel(eid)

    def _discard_intents(self):
        for eid in list(self._output_intents):
            self._discard_intent(eid)

    def _check_output_intents(self):
        """Watch terminal bulb commands, not intermediate fades or supply relays."""
        if not self._is_added:
            return
        if self._behaviors.active or self._behaviors.restoring or self._wake_test.running:
            self._feedback.cancel_all()
            self._discard_intents()
            return
        if (self._hold_dim or self._sleep_active
                or (self._active_task and not self._active_task.done())
                or (self._output_repair_task and not self._output_repair_task.done())
                or time.monotonic() < self._suppress_target_until):
            return
        now = time.monotonic()
        for eid, intent in list(self._output_intents.items()):
            if intent['generation'] != self._generation:
                self._output_intents.pop(eid, None)
                continue
            if now < intent['ready']:
                continue
            if not self._powered(eid):
                # An intentional cut ends OFF verification. An unknown supply
                # only suspends it, allowing recovery without switching power.
                supplies = ([b['relay'] for b in self._branches if eid in b['lights'] and b['relay']]
                            if self._branches else self._relay_outputs)
                if (intent['state'] == STATE_OFF and not intent['confirmed'] and not intent['failed']
                        and any(self.hass.states.is_state(r, STATE_OFF) for r in supplies)):
                    self._discard_intent(eid)
                else:
                    self._end_pending_check(eid, intent, 'unavailable')
                continue
            if self._is_missing(eid):
                self._end_pending_check(eid, intent, 'unavailable')
                continue
            if intent['confirmed']:
                if self.management_enabled and intent.get('settling'):
                    repair = self._external.evaluate(eid, intent, self.hass.states.get(eid))
                    if repair:
                        self._output_repair_task = self.hass.async_create_task(
                            self._correct_external(eid, intent, repair))
                        return
                continue
            ok, reason = self._intent_matches(eid, intent)
            if ok:
                if not intent['confirmed']:
                    self._intent_status(eid, intent, 'confirmed')
                    self._report_success(eid)
                    self._record('output_reconciled', light=eid)
                intent.update(confirmed=True, attempts=0, failed=False)
                continue
            intent['confirmed'] = False
            if intent['attempts'] >= self._settings['verify_attempts']:
                if not intent['failed']:
                    intent['failed'] = True
                    self._intent_status(eid, intent, 'failed', reason=reason)
                    self._report_failure(eid, 'output mismatch: ' + reason)
                continue
            # One corrective command at a time; the next check waits for feedback.
            intent['attempts'] += 1
            intent['ready'] = now + self._settings['verify_timeout'] + min(8, 2 ** intent['attempts'])
            self._output_repair_task = self.hass.async_create_task(self._repair_output_intent(eid, intent))
            return

    async def _correct_external(self, eid, intent, repair):
        try:
            if (not self._is_added or not self.management_enabled
                    or self._output_intents.get(eid) is not intent or intent['generation'] != self._generation
                    or self._is_missing(eid) or intent.get('settling') or eid in self._external.paused
                    or not self._powered(eid)
                    or self._hold_dim or self._sleep_active or self._wake_test.running
                    or self._behaviors.active or self._behaviors.restoring):
                return
            current = differences(self._settings, intent, self.hass.states.get(eid))
            fields = repair.keys() & current.keys()
            if not fields:
                return
            if 'off' in fields and intent['generation'] == self._profile_refresh_generation:
                self._external.rows[eid, 'off']['outcome'] = 'suspended'
                return
            payload = {ATTRS[k]: repair[k] for k in fields if k in ATTRS}
            if 'off' in fields:
                payload = dict(intent['attrs'])
            for field in fields:
                row = self._external.rows[eid, field]
                row['attempts'] += 1
                row['outcome'] = 'correcting'
            attempt = max(self._external.rows[eid, k]['attempts'] for k in fields)
            intent.update(settling=True, ready=time.monotonic() + self._settings['verify_timeout'] + 2 ** attempt)
            self._record('external_correction', light=eid, attributes=sorted(fields), attempt=attempt)
            await self._service(eid, 'turn_off' if 'on' in fields else 'turn_on', **payload)
        except Exception as exc:
            self._report_failure(eid, str(exc))
        finally:
            self._schedule_state_reconcile()
            self._publish_runtime_status()

    async def _repair_output_intent(self, eid, intent):
        try:
            if (self._output_intents.get(eid) is not intent or intent['generation'] != self._generation
                    or self._is_missing(eid)
                    or not self._powered(eid)
                    or self._hold_dim or self._sleep_active or self._behaviors.active
                    or self._behaviors.restoring or self._wake_test.running
                    or self._intent_matches(eid, intent)[0]):
                return
            # A profile refresh is not permission to turn an externally OFF bulb ON.
            if (intent['generation'] == self._profile_refresh_generation
                    and not self.hass.states.is_state(eid, STATE_ON)):
                self._discard_intent(eid)
                return
            self._intent_status(eid, intent, 'pending')
            self._feedback.retry(eid, intent['generation'])
            self._record('output_reconcile_retry', light=eid, attempt=intent['attempts'])
            await self._service(eid, 'turn_on' if intent['state'] == STATE_ON else 'turn_off', **intent['attrs'])
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self._report_failure(eid, str(exc))
        finally:
            self._schedule_state_reconcile()
            self._publish_runtime_status()

    def _remember_output_intent(self, eid, desired, attrs, generation, grace):
        if not self._is_added or generation != self._generation:
            return
        expected = {k:v for k,v in attrs.items() if desired and k in ('brightness_pct', 'color_temp_kelvin')}
        intent = {'generation': generation, 'state': STATE_ON if desired else STATE_OFF,
                  'attrs': expected, 'ready': time.monotonic() + grace + self._settings['verify_timeout'],
                  'confirmed': False, 'attempts': 0, 'failed': False}
        self._output_intents[eid] = intent
        self._intent_status(eid, intent, 'pending')

    async def _verify_output(self, domain, eid, desired, attrs, generation, *, grace=0):
        if domain == 'light' and generation == self._generation and self._is_added:
            self._remember_output_intent(eid, desired, attrs, generation, grace)
            # The existing optional synchronous verification owns its retry budget.
            if self._settings['verify_outputs']:
                self._output_intents[eid]['attempts'] = self._settings['verify_attempts']
        if not self._settings['verify_outputs']:
            return generation == self._generation
        from .verification import matches_report
        wanted = STATE_ON if desired else STATE_OFF
        expected = {k:v for k,v in attrs.items() if k in ('brightness_pct','color_temp_kelvin')}
        if not desired: expected = {}
        attempts = 0
        def status(value, **kw):
            if generation != self._generation: return
            if domain == 'light':
                if value == 'confirmed' and eid in self._output_intents:
                    self._output_intents[eid].update(confirmed=True, attempts=0, failed=False)
                self._finish_feedback(eid, generation, value)
            self._verification[eid] = {'status':value,'requested_state':wanted,'attempts':attempts+1,
                'expected':expected,'at':dt_util.utcnow().isoformat(),**kw}
            self._publish_runtime_status()
        status('pending')
        try:
            if grace: await asyncio.sleep(grace)
            while generation == self._generation:
                deadline = time.monotonic() + self._settings['verify_timeout']
                while generation == self._generation:
                    ok, mismatch = matches_report(self.hass.states.get(eid),wanted,expected,
                        self._settings['verify_brightness_tolerance'],self._settings['verify_kelvin_tolerance'])
                    if ok:
                        status('confirmed')
                        self._record('output_confirmed',light=eid,attempts=attempts+1)
                        return True
                    if time.monotonic() >= deadline: break
                    await asyncio.sleep(min(.2,max(0,deadline-time.monotonic())))
                if generation != self._generation: return False
                if attempts >= self._settings['verify_attempts'] or self._is_missing(eid):
                    status('failed',reason=mismatch)
                    self._report_failure(eid,'reported state not confirmed: '+mismatch)
                    self._record('output_verification_failed',light=eid,reason=mismatch)
                    return False
                await asyncio.sleep(min(2, .5 * 2**attempts))
                if generation != self._generation: return False
                # Re-check after backoff; a late acknowledgement avoids extra traffic.
                ok,_ = matches_report(self.hass.states.get(eid),wanted,expected,self._settings['verify_brightness_tolerance'],self._settings['verify_kelvin_tolerance'])
                if ok:
                    status('confirmed');self._record('output_confirmed',light=eid,attempts=attempts+1);return True
                if self._is_missing(eid) or (domain=='light' and desired and not self._powered(eid)) or (generation==self._profile_refresh_generation and not self.hass.states.is_state(eid,STATE_ON)):
                    status('failed',reason='output or supply no longer ready')
                    self._report_failure(eid,'output or supply no longer ready');return False
                attempts += 1
                status('pending')
                if domain == 'light':
                    self._feedback.retry(eid, generation)
                self._record('output_retry',light=eid,attempt=attempts+1)
                # Explicit terminal command only; never toggle or cycle a supply.
                await self._output_service(domain,eid,'turn_on' if desired else 'turn_off',**expected)
            return False
        except asyncio.CancelledError:
            status('cancelled')
            raise
        except Exception as exc:
            status('failed',reason=str(exc));self._report_failure(eid,str(exc));return False

    def _repair_id(self, entity_id: str) -> str:
        return f'{self._attr_unique_id}_{entity_id.replace(".", "_")}'

    def _report_failure(self, entity_id: str, message: str) -> None:
        self._failures[entity_id] = self._failures.get(entity_id, 0) + 1
        self._error = f'{entity_id}: {message}'
        self._record('target_error', light=entity_id, reason=message)
        if self._failures[entity_id] >= 3:
            ir.async_create_issue(self.hass, DOMAIN, self._repair_id(entity_id),
                                  is_fixable=False, is_persistent=True,
                                  severity=ir.IssueSeverity.WARNING,
                                  translation_key='target_unavailable',
                                  translation_placeholders={'light': entity_id})

    def _report_success(self, entity_id: str) -> None:
        if self._failures.get(entity_id):
            ir.async_delete_issue(self.hass, DOMAIN, self._repair_id(entity_id))
        self._failures.pop(entity_id, None)
        if not self._failures:
            self._error = None

    async def _apply_one(self, entity_id: str, desired: bool, fade: float,
                         sequence_delay: float, generation: int) -> None:
        try:
            tuning = self._settings.get('per_light', {}).get(entity_id, {})
            slow_off = not desired and generation == self._slow_off_generation
            if not slow_off:
                fade = getattr(self,'_scene_outputs',{}).get(entity_id,{}).get(
                    'fade',fade_duration(self._settings, entity_id, desired, fade))
            wait = max(0, sequence_delay + float(tuning.get('extra_delay_ms', 0)) / 1000)
            if wait and self._press_trace.get():
                self._record('output_spacing', publish=False, light=entity_id, duration_ms=round(wait*1000))
            await asyncio.sleep(wait)
            if generation != self._generation:
                return
            if desired and not self._powered(entity_id):
                self._report_failure(entity_id, 'supply relay not ON')
                return
            state = self.hass.states.get(entity_id)
            if state is None or state.state not in (STATE_ON, STATE_OFF):
                if slow_off and self._sleep_active:
                    self.cancel_sleep_fade('target_unavailable', target=entity_id)
                    return
                if not desired and self._is_added:
                    self._output_intents[entity_id] = {
                        'generation': generation, 'state': STATE_OFF, 'attrs': {},
                        'ready': time.monotonic() + self._settings['verify_timeout'],
                        'confirmed': False, 'attempts': 0, 'failed': False}
                self._report_failure(entity_id, 'unavailable')
                return
            dimmable, color_temp, transition, strategy, fade, decision = self._fade_plan(
                entity_id, state, tuning, desired, fade, slow_off)
            self._last_fade_decisions[entity_id] = decision
            self._record('fade_method_selected', light=entity_id, **{k:v for k,v in decision.items() if k != 'at'})
            verify_attrs = {}
            grace = 0
            if desired:
                target_b, attrs = self._on_payload(state, tuning, dimmable, color_temp, generation, entity_id)
                verify_attrs = dict(attrs)
                self._begin_feedback(entity_id, True, verify_attrs, generation, fade)
                self._remember_output_intent(entity_id, True, verify_attrs, generation, fade)
                if strategy == 'software' and dimmable and fade > 0:
                    await self._software_fade(entity_id, target_b, fade, generation, turn_off=False, attrs=attrs)
                else:
                    if strategy == 'two_step' and dimmable and fade > 0 and state.state == STATE_OFF:
                        await self._service(entity_id, 'turn_on', **{**attrs, 'brightness_pct': int(self._settings.get('min_brightness', 1))})
                        await asyncio.sleep(float(self._settings.get('fade_start_delay_ms', 120)) / 1000)
                    if fade > 0 and transition:
                        attrs['transition'] = fade
                    if generation != self._generation:
                        return
                    await self._service(entity_id, 'turn_on', **attrs)
                    grace = attrs.get('transition',0)
            else:
                self._begin_feedback(entity_id, False, {}, generation, fade)
                self._remember_output_intent(entity_id, False, {}, generation, fade)
                if state.state == STATE_OFF:
                    if await self._verify_output('light',entity_id,False,{},generation): self._report_success(entity_id)
                    return
                if slow_off:
                    await self._slow_fade_off(entity_id, fade, generation, dimmable, transition)
                elif strategy == 'software' and dimmable and fade > 0:
                    await self._software_fade(entity_id, int(self._settings.get('min_brightness', 1)),
                                              fade, generation, turn_off=True)
                elif strategy in ('hybrid', 'two_step') and dimmable and transition and fade > 0:
                    await self._service(entity_id, 'turn_on',
                                        brightness_pct=int(self._settings.get('min_brightness', 1)), transition=fade)
                    await asyncio.sleep(fade + .07)
                    if generation == self._generation:
                        await self._service(entity_id, 'turn_off', transition=0)
                else:
                    await self._service(entity_id, 'turn_off', **({'transition': fade} if fade > 0 and transition else {}))
                    grace = fade if fade > 0 and transition else 0
            if generation == self._generation and await self._verify_output('light',entity_id,desired,verify_attrs,generation,grace=grace):
                self._report_success(entity_id)
                self._record('target_command_ok', light=entity_id)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self._finish_feedback(entity_id, generation, 'failed')
            _LOGGER.exception('Failed to control %s in zone %s', entity_id, self._attr_name)
            self._report_failure(entity_id, str(exc))

    async def _slow_fade_off(self, entity_id: str, duration: float, generation: int,
                             dimmable: bool, transition: bool) -> None:
        # Never rely on one multi-minute device-native transition. Keep the
        # lamp powered until the deadline and use at most one update per 5s.
        state = self.hass.states.get(entity_id)
        raw = state.attributes.get('brightness') if state else None
        start = max(1, min(100, round(raw * 100 / 255))) if isinstance(raw, (int, float)) else None
        if not self._hold_off and dimmable and start is not None:
            target = min(start, int(self._settings.get('min_brightness', 1)))
            steps = max(1, min(120, int(duration / 5)))
            interval = duration / steps
            began = time.monotonic()
            last = start
            for n in range(1, steps + 1):
                if generation != self._generation:
                    return
                current = self.hass.states.get(entity_id)
                if current is None or current.state != STATE_ON:
                    if self._sleep_active:
                        self.cancel_sleep_fade('target_unavailable' if current is None or current.state != STATE_OFF else 'external_target_state', target=entity_id)
                    return  # Do not relight an externally switched-off lamp.
                value = round(start + (target - start) * n / steps)
                if value != last:
                    kwargs = {'brightness_pct': value}
                    if transition:
                        kwargs['transition'] = min(5, interval)
                    await self._service(entity_id, 'turn_on', **kwargs)
                    last = value
                await asyncio.sleep(max(0, began + n * interval - time.monotonic()))
        else:
            await asyncio.sleep(duration)
        if generation == self._generation:
            current = self.hass.states.get(entity_id)
            if current is None or current.state not in (STATE_ON, STATE_OFF):
                self.cancel_sleep_fade('target_unavailable', target=entity_id)
                return
            if current.state == STATE_ON:
                await self._service(entity_id, 'turn_off', **({'transition': 0} if transition else {}))

    async def _software_fade(self, entity_id: str, target: int, duration: float,
                             generation: int, *, turn_off: bool, attrs: dict | None = None) -> None:
        state = self.hass.states.get(entity_id)
        brightness = state.attributes.get('brightness') if state else None
        start = (int(self._settings.get('min_brightness', 1))
                 if not turn_off and state is not None and state.state == STATE_OFF
                 else max(1, round(brightness * 100 / 255)) if brightness else (100 if turn_off else 1))
        steps = min(12, max(2, int(duration / .18)))
        interval = duration / steps
        for n in range(1, steps + 1):
            if generation != self._generation:
                return
            value = max(1, round(start + (target - start) * n / steps))
            kwargs = {'brightness_pct': value}
            if attrs and n == 1:
                for key in ('color_temp_kelvin', 'rgb_color'):
                    if key in attrs:
                        kwargs[key] = attrs[key]
            await self._service(entity_id, 'turn_on', **kwargs)
            await asyncio.sleep(interval)
        if turn_off and generation == self._generation:
            await self._service(entity_id, 'turn_off')


class BranchLight(LightEntity):
    """Optional HA view. Physical listeners, ownership and profiles stay on the parent."""
    _attr_should_poll = False
    _attr_has_entity_name = False
    _attr_min_color_temp_kelvin = 1800
    _attr_max_color_temp_kelvin = 10000

    def __init__(self, parent, row, prefix):
        self.parent = parent
        self.row = row
        self._attr_unique_id = prefix + parent._settings['key'] + ':' + row['id']
        self._attr_name = parent._attr_name + ' ' + row['name']

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        targets = self.row['lights'] + ([self.row['relay']] if self.row['relay'] else [])

        @callback
        def changed(event):
            self.async_write_ha_state()

        self.async_on_remove(async_track_state_change_event(self.hass, targets, changed))

    @property
    def available(self):
        return observed(self.parent.hass, self.row) != 'unknown' or bool(
            self.row['relay'] and not self.parent._is_missing(self.row['relay']))

    @property
    def is_on(self):
        return observed(self.parent.hass, self.row) == STATE_ON

    @property
    def supported_color_modes(self):
        caps = [self.parent._capabilities(e) for e in self.row['lights']]
        if any(c[1] for c in caps):
            return {ColorMode.COLOR_TEMP}
        return {ColorMode.BRIGHTNESS if any(c[0] for c in caps) else ColorMode.ONOFF}

    @property
    def color_mode(self):
        return next(iter(self.supported_color_modes)) if self.is_on else None

    @property
    def supported_features(self):
        return (LightEntityFeature.TRANSITION if self.supported_color_modes != {ColorMode.ONOFF}
                else LightEntityFeature(0))

    def _value(self, attr):
        for eid in self.row['lights']:
            state = self.parent.hass.states.get(eid)
            if state and state.state == STATE_ON and attr in state.attributes:
                return state.attributes[attr]
        return None

    @property
    def brightness(self):
        return self._value(ATTR_BRIGHTNESS) if self.is_on else None

    @property
    def color_temp_kelvin(self):
        return self._value(ATTR_COLOR_TEMP_KELVIN) if self.is_on else None

    async def _command(self, on, attrs):
        parent = self.parent
        async with parent._branch_lock:
            # A second branch command must not cancel an in-flight sibling fade.
            task = parent._active_task
            if task and not task.done() and not parent._sleep_active:
                generation = parent._generation
                await asyncio.shield(asyncio.gather(task, return_exceptions=True))
                if generation != parent._generation:
                    return
            if not parent._is_added:
                return
            brightness = attrs.get(ATTR_BRIGHTNESS)
            parent._set_desired(on, branch_plan={self.row['id']: on},
                                brightness_pct=round(clamp(brightness / 255 * 100, 1, 100))
                                if brightness is not None else None,
                                kelvin=attrs.get(ATTR_COLOR_TEMP_KELVIN),
                                transition=attrs.get(ATTR_TRANSITION))

    async def async_turn_on(self, **kwargs):
        await self._command(True, kwargs)

    async def async_turn_off(self, **kwargs):
        await self._command(False, kwargs)
