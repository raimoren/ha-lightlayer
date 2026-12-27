"""Short, explicitly confirmed output tests independent of the alarm scheduler."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import time
from uuid import uuid4

from homeassistant.core import Context

from .const import DOMAIN
from .light_capabilities import kelvin_bounds
from .logic import clamp, scaled_profile
from .wakeup import alarm_start, sunrise_values

DURATION = 10
STEPS = 5
SERVICE_TIMEOUT = 3
PLAN_LIFETIME = 60


class WakeTest:
    """One bounded run per loaded light. No draft can supply service targets."""

    def __init__(self, zone):
        self.zone = zone
        self._plan = None
        self._task = None
        self._id = None
        self._state = 'idle'
        self._restored = False
        self._contexts = {}

    @property
    def running(self):
        return self._state in ('running', 'stopping')

    def owns(self, eid, state):
        """Require a test command's context, never infer ownership from brightness."""
        context = getattr(state, 'context', None)
        if not self.running or not state:
            return False
        expected = self._contexts.get(eid, {}).get(getattr(context, 'id', None))
        if expected is None:
            return False
        if state.state == 'off':
            return not expected
        if state.state != 'on' or not expected:
            return False
        # Some devices reuse command context on a later manual adjustment.
        brightness = state.attributes.get('brightness')
        kelvin = state.attributes.get('color_temp_kelvin')
        wanted = expected['brightness'] if 'brightness' in expected else expected['brightness_pct'] * 2.55
        return ((brightness is None or abs(brightness - wanted) <= 3)
                and ('color_temp_kelvin' not in expected or kelvin is None
                     or abs(kelvin - expected['color_temp_kelvin']) <= 100))

    def stop(self):
        """Request safe restoration after an in-flight call finishes."""
        if self.running:
            self._state = 'stopping'
            self._stop.set()

    def interrupt(self):
        """Yield immediately to a new owner. Never restore over its command."""
        self._plan = None
        if self.running:
            self._state = 'interrupted'
            if self._task:
                self._task.cancel()

    def _alarm_due(self, duration=DURATION):
        engine = self.zone._behaviors
        now = datetime.now(timezone.utc)
        for rule in engine.rules:
            rid = rule['id']
            if rid in engine.timers:
                start = alarm_start(datetime.fromisoformat(engine.keys[rid]), rule['duration_minutes'])
                if (start - now).total_seconds() <= duration + 2 * SERVICE_TIMEOUT:
                    return True
        return False

    def _has_trigger_conflict(self):
        """Do not generate real input or rule triggers for another LightLayer zone."""
        outputs = set(self.zone._lights)
        if entity_id := getattr(self.zone, 'entity_id', None):
            outputs.add(entity_id)
        hass = self.zone.hass
        runtime = hass.data[DOMAIN]
        for entry in hass.config_entries.async_entries(DOMAIN):
            zones = runtime.get(entry.entry_id, []) + runtime.get('_standalone', {}).get(entry.entry_id, [])
            for other in zones:
                if not other.management_enabled:
                    continue
                if any(source.get('entity_id') in outputs for source in other._settings.get('sources', [])):
                    return True
                if any(rule.get('enabled', True) and rule['trigger'].get('entity_id') in outputs
                       for rule in other._rules):
                    return True
                for behavior in other._behaviors.rules:
                    if any(item.get('entity_id') in outputs for item in (behavior, *behavior.get('conditions', []))):
                        return True
        return False

    def _values(self, rule, eid, progress):
        brightness, kelvin = sunrise_values(
            progress, rule['start_brightness'], rule['end_brightness'],
            rule['start_kelvin'], rule['end_kelvin'])
        brightness, kelvin = scaled_profile(
            brightness, kelvin, self.zone._settings.get('per_light', {}).get(eid, {}))
        state = self.zone.hass.states.get(eid)
        if rule['change_color_temp'] and self.zone._capabilities(eid)[1]:
            kelvin = int(clamp(kelvin, *kelvin_bounds(state)))
        else:
            kelvin = None
        return brightness, kelvin

    def _preview(self, rule, *, selected=None, allow_on=False):
        zone = self.zone
        engine = zone._behaviors
        targets = []
        reason = None
        if not rule:
            reason = 'not_saved'
        elif not zone._lights or self._has_trigger_conflict():
            reason = 'unsupported'
        elif (self.running or not zone.management_enabled or not zone._is_added or zone._needs_adopt
              or engine.closed or engine.active or engine.restoring or engine.detached_targets
              or getattr(getattr(zone, "_color_effect", None), "task", None) or zone._sleep_active or zone._hold_dim or zone._pending_presses or zone._rule_service_tasks
              or any(task and not task.done() for task in (self._task, zone._active_task, zone._motion_task))
              or time.monotonic() < max(zone._accept_inputs_after, zone._suppress_target_until)
              or self._alarm_due()):
            reason = 'busy'
        elif not all(zone.hass.states.is_state(eid, 'on') for eid in zone._relay_outputs):
            reason = 'power_off'
        if rule:
            for eid in ([selected] if selected else zone._lights):
                state = zone.hass.states.get(eid)
                target = {'entity_id': eid, 'reason': None}
                if not state or state.state not in ('on', 'off'):
                    target['reason'] = 'unavailable'
                elif state.state != 'off' and not allow_on:
                    target['reason'] = 'already_on'
                elif not zone._capabilities(eid)[0]:
                    target['reason'] = 'not_dimmable'
                else:
                    target['start_brightness'], target['start_kelvin'] = self._values(rule, eid, 0)
                    target['end_brightness'], target['end_kelvin'] = self._values(rule, eid, 1)
                reason = reason or target['reason']
                targets.append(target)
        return {'ready': not reason, 'duration': DURATION, 'reason': reason, 'targets': targets}

    def request(self, user_id, msg):
        action = msg['action']
        owner = (user_id, msg['behavior_id'])
        if action in ('status', 'stop'):
            if not self._id or self._owner != owner or msg.get('test_id') != self._id:
                raise ValueError('Unknown wake-up test')
            if action == 'stop':
                self.stop()
        elif action in ('preview', 'start'):
            zone = self.zone
            rule = next((r for r in zone._behaviors.rules if r['type'] == 'wake_up'
                         and r['id'] == msg['behavior_id']), None)
            if rule and rule.get('wake_target') == 'profile':
                from .behavior_runtime import wake_target
                rule = wake_target(zone.hass, zone._settings, rule)
            plan = self._preview(rule)
            if action == 'preview':
                plan_id = uuid4().hex if plan['ready'] else None
                self._plan = (plan_id, owner, plan, time.monotonic())
                return {**plan, 'plan_id': plan_id}
            if (not self._plan or msg.get('confirm') is not True or not plan['ready']
                    or self._plan[:3] != (msg.get('plan_id'), owner, plan)
                    or time.monotonic() - self._plan[3] > PLAN_LIFETIME):
                raise ValueError('Review the saved wake-up again before starting')
            self._plan = None
            self._state = 'running'
            self._owner = owner
            self._id = uuid4().hex
            self._restored = False
            self._stop = asyncio.Event()
            self._contexts = {}
            zone._generation += 1
            self._task = zone.hass.async_create_task(self._run(rule, zone._generation))
        else:
            raise ValueError('Unknown wake-up test action')
        return {'state': self._state, 'test_id': self._id, 'restored': self._restored}

    async def _command(self, eid, operation, *, direct=False, **attrs):
        context = Context()
        self._contexts.setdefault(eid, {})[context.id] = {'direct': True} if direct else dict(attrs)
        self.zone._own_output_contexts.append(context.id)
        if not direct and self.zone._capabilities(eid)[2]:
            attrs.setdefault('transition', 0)
        async with asyncio.timeout(SERVICE_TIMEOUT):
            await self.zone.hass.services.async_call(
                'light', operation, {'entity_id': eid, **attrs}, blocking=True, context=context)
            # Some integrations acknowledge the service before reporting state.
            target = 'on' if operation == 'turn_on' else 'off'
            while not self.zone.hass.states.is_state(eid, target):
                await asyncio.sleep(.05)

    async def _restore(self, eid, generation):
        """Check ownership in the task that actually dispatches the OFF command."""
        state = self.zone.hass.states.get(eid)
        if (not self.running or generation != self.zone._generation
                or not state or state.state != 'on' or not self.owns(eid, state)):
            return False
        await self._command(eid, 'turn_off')
        return True

    async def _run(self, rule, generation):
        zone = self.zone
        states = zone.hass.states
        result = 'completed'
        try:
            # Use elapsed time, not one full sleep per bulb. A disconnected
            # browser cannot prolong the test or leave a repeating callback.
            start = time.monotonic()
            async with asyncio.timeout(DURATION + SERVICE_TIMEOUT):
                for step in range(STEPS + 1):
                    delay = start + step * DURATION / STEPS - time.monotonic()
                    if delay > 0:
                        try:
                            async with asyncio.timeout(delay):
                                await self._stop.wait()
                        except TimeoutError:
                            pass
                    if self._stop.is_set() or step == STEPS:
                        break
                    # Keep the final level visible for one interval before OFF.
                    progress = step / (STEPS - 1)
                    if rule['curve'] == 'ease_in':
                        progress **= 1.5
                    for eid in zone._lights:
                        if self._stop.is_set():
                            break
                        state = states.get(eid)
                        if (not self.running or zone._generation != generation
                                or not all(states.is_state(e, 'on') for e in zone._relay_outputs)
                                or not state or not zone._capabilities(eid)[0]
                                or (step == 0 and state.state != 'off')
                                or (step and (state.state != 'on' or not self.owns(eid, state)))):
                            raise RuntimeError('Test no longer controls the output')
                        brightness, kelvin = self._values(rule, eid, progress)
                        attrs = {'brightness_pct': brightness}
                        if kelvin is not None:
                            attrs['color_temp_kelvin'] = kelvin
                        await self._command(eid, 'turn_on', **attrs)
        except Exception:
            result = 'failed'

        # A newer command, unload or an external adjustment always wins.
        # The test never switches supply relays and only starts on OFF bulbs.
        if not self.running or zone._generation != generation:
            self._state = 'interrupted'
            return
        # _command bounds each service call. One slow or broken bulb must
        # never consume another bulb's chance to return to its original state.
        outcomes = await asyncio.gather(
            *(self._restore(eid, generation) for eid in self._contexts), return_exceptions=True)
        if not self.running or zone._generation != generation:
            self._state = 'interrupted'
            return
        self._restored = all(outcome is True for outcome in outcomes) and all(
            states.is_state(eid, 'off') and (eid not in self._contexts or self.owns(eid, states.get(eid)))
            for eid in zone._lights)
        if result == 'completed' and self._stop.is_set():
            result = 'cancelled'
        self._state = result if self._restored else 'failed'
