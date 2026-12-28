"""Bounded action lists for local When rules, alongside the normal light engine."""
from __future__ import annotations

import asyncio
from contextvars import ContextVar

from homeassistant.util import dt as dt_util

from .const import DEFAULTS
from .rules import TIMED_ACTIONS, normalize_linked_action
from .runtime import set_home_mode
from .schedule import ha_solar, resolve_schedule

# A service can fire an HA event that immediately comes back to the same rule.
# Keep ancestry local to this invocation rather than suppressing unrelated taps.
_ACTION_PATH = ContextVar('lightlayer_action_path', default=())


def _identity(zone, rule):
    return (zone._attr_unique_id, rule['id'])


def recursive_action(zone, rule):
    return _identity(zone, rule) in _ACTION_PATH.get()


def _lighting_action_guard(zone, reason):
    """Recheck active effects at dispatch, after any previous HA call."""
    if zone._behaviors.active:
        if reason == 'physical':
            if zone._behaviors.manual(reason):
                return 'dismiss_only'
        elif zone._behaviors.active['type'] == 'while':
            return 'active_while'
    return None


def _apply_scheme(zone, entry, scheme_id, reason):
    schemes = entry.options.get('lighting_schemes', entry.data.get('lighting_schemes', []))
    scheme = next((p for p in schemes if p['id'] == scheme_id), None)
    if not scheme:
        return 'missing_scheme'
    # Select this scheme's current values once. Do not reassign the light or
    # change the configuration used on its next turn-on.
    settings = {**DEFAULTS, **scheme['settings']}
    period = resolve_schedule(settings, dt_util.now(), hass=zone.hass, sun_above=zone._sun_above(),
                              solar=lambda anchor, date: ha_solar(zone.hass, anchor, date))
    if skipped := _lighting_action_guard(zone, reason):
        return skipped
    apply_color = scheme['settings'].get('set_color_temperature', zone._settings['set_color_temperature'])
    zone._set_desired(True, reason=reason, brightness_pct=period.brightness,
                      kelvin=period.kelvin if apply_color else None, apply_color_temperature=apply_color,
                      transition=settings['fade_in'], scheme_rgb=period.rgb)
    return None


async def _execute(zone, raw, reason, generation, ordered, timer_request):
    """Return a short skip reason, or None once the operation has been started."""
    if raw.get('type') in ('relay_on', 'relay_off'):
        if raw.get('relay_entity') not in zone._relay_outputs:
            return 'unassigned'
        operation = 'turn_on' if raw['type'] == 'relay_on' else 'turn_off'
        await zone.hass.services.async_call('switch', operation, {'entity_id': raw['relay_entity']}, blocking=True)
        return None
    action = normalize_linked_action(raw)
    kind = action['type']
    if kind in ('automation', 'script', 'scene'):
        entity_id = action[f'{kind}_entity']
        state = zone.hass.states.get(entity_id)
        if state is None or state.state == 'unavailable' or (kind != 'scene' and state.state == 'unknown'):
            return 'unavailable'
        if kind == 'automation' and state.state != 'on':
            return 'disabled'
        data = {'entity_id': entity_id}
        if kind == 'automation':
            data['skip_condition'] = action['skip_condition']
        operation = 'trigger' if kind == 'automation' else 'turn_on'
        await zone.hass.services.async_call(kind, operation, data, blocking=True)
        return None

    if kind in TIMED_ACTIONS:
        if generation != zone._generation or timer_request is None or timer_request is not zone._pending_timed_off:
            return 'superseded'
        zone._pending_timed_off = None
        if skipped := _lighting_action_guard(zone, reason):
            return skipped
        return zone._start_timed_off(action, reason)
    if kind in ('activate_behavior', 'cancel_behavior', 'apply_scheme', 'room_scene', 'color_effect') and generation != zone._generation:
        return 'superseded'
    if kind == 'color_effect':
        return zone._color_effect.start(action)
    if kind == 'activate_behavior':
        return None if zone._behaviors.activate_behavior(action['behavior_id']) else 'ineligible'
    if kind == 'cancel_behavior':
        return None if zone._behaviors.cancel_behavior(action['behavior_id']) else 'not_active'
    entry = zone.hass.config_entries.async_get_entry(zone._entry_id)
    if entry is None:
        return 'missing_controller'
    if kind == 'set_home_mode':
        return None if set_home_mode(zone.hass, entry, action['home_mode']) else 'unchanged'
    if kind in ('apply_scheme','room_scene'):
        if kind == 'room_scene':
            from .room_scenes import activate
            scenes = entry.options.get('room_scenes',entry.data.get('room_scenes',[]))
            scene = next((s for s in scenes if s['id']==action['room_scene_id']),None)
            if scene and 'targets' in scene:
                from .scene_runtime import runtime
                manager = runtime(zone.hass,zone._entry_id)
                if not manager:
                    return 'scene_unavailable'
                try:
                    manager.start(scene['id'],'gesture')
                except ValueError:
                    return 'scene_unavailable'
                if ordered:
                    await asyncio.gather(*(asyncio.shield(z._active_task) for z,owner in manager.winners.items() if owner==scene['id'] and z._active_task),return_exceptions=True)
                return None
            skipped = activate(zone,scene,reason)
        else:
            skipped = _apply_scheme(zone, entry, action['scheme_id'], reason)
        if not skipped and ordered and zone._active_task:
            await asyncio.shield(zone._active_task)
        return skipped
    raise ValueError('Unsupported linked action')


async def run_rule_actions(zone, rule, actions, reason, *, pending_output, generation, timer_request=None):
    """Dispatch independently, or in order. Never wait for a long-running effect.

    A failure is isolated to the individual action. A cancelled sequence never
    starts a later action. script.turn_on waits for acceptance, not script exit.
    """
    ordered = rule.get('execution_mode') == 'sequential'
    token = _ACTION_PATH.set((*_ACTION_PATH.get(), _identity(zone, rule)))

    async def dispatch(action, position):
        nonlocal generation
        if not zone.management_enabled:
            return
        detail = dict(rule_id=rule['id'], rule=rule['name'], action=action['type'], position=position)
        try:
            skipped = await _execute(zone, action, reason, generation, ordered, timer_request)
        except Exception as exc:
            # HA exceptions can contain private payloads. Keep just the class.
            zone._record('rule_action_failed', **detail, reason=type(exc).__name__)
        else:
            if skipped:
                zone._record('rule_action_skipped', **detail, reason=skipped)
            else:
                # The command itself may have advanced the generation, e.g.
                # cancelling a timer before starting a wake-up. A newer manual
                # command during an HA service call must still take precedence.
                if action['type'] in TIMED_ACTIONS or action['type'] in ('cancel_behavior', 'activate_behavior', 'apply_scheme', 'room_scene'):
                    generation = zone._generation
                zone._record('rule_action_started', **detail)

    try:
        start = 1 if actions[0] is rule['action'] else 2
        if ordered:
            if pending_output is not None:
                await asyncio.shield(pending_output)
            for position, action in enumerate(actions, start):
                await dispatch(action, position)
        elif len(actions) == 1:
            await dispatch(actions[0], start)
        else:
            await asyncio.gather(*(dispatch(action, i) for i, action in enumerate(actions, start)))
    finally:
        if timer_request is not None and zone._pending_timed_off is timer_request:
            zone._pending_timed_off = None
        _ACTION_PATH.reset(token)
