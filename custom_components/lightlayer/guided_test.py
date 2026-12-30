"""One reviewed OFF-to-ON-to-OFF probe. Reuse the wake test ownership gate."""
from __future__ import annotations

import asyncio
import time
from uuid import uuid4

from .const import DOMAIN
from . import light_diagnostics
from .light_capabilities import describe_light, kelvin_bounds
from .verification import matches_report
from .wake_test import WakeTest, PLAN_LIFETIME

LEVELS = (1, 3, 5, 10, 20)
LEASE = 3
HOLD = 5
DARK_PAUSE = 1
LOCK = '_guided_output'


def snapshot(state):
    """Only take over an already lit bulb when its white state is reproducible."""
    if state.state == 'off':
        return {}
    a = state.attributes
    raw = a.get('brightness')
    mode = a.get('color_mode')
    if (state.state != 'on' or mode not in ('brightness', 'color_temp')
            or type(raw) is not int or not 1 <= raw <= 255
            or a.get('effect') not in (None, '', 'off', 'None')):
        raise ValueError('Switch the bulb off before testing')
    restore = {'brightness': raw}
    if mode == 'color_temp':
        k = a.get('color_temp_kelvin')
        if type(k) is not int or not 1000 <= k <= 20000:
            raise ValueError('Missing white temperature')
        restore['color_temp_kelvin'] = k
    return restore


def probes(zone, eid):
    state = zone.hass.states.get(eid)
    if state is None or state.attributes.get('entity_id'):
        return {}  # Never dispatch a single-bulb probe through a group.
    info = describe_light(state)
    dim, white, transition = zone._capabilities(eid)
    if not dim or info['brightness'] is False:
        return {}
    result = {f'min_{v}': {'brightness_pct': v} for v in LEVELS}
    result['start'] = {'brightness_pct': 25}
    if white and info['color_temperature']:
        low, high = kelvin_bounds(state)
        for key, value in (('warm', low), ('cool', high)):
            if (1800 <= value <= 10000 and value == info[
                    'min_color_temp_kelvin' if key == 'warm' else 'max_color_temp_kelvin']):
                result[key] = {'brightness_pct': 25, 'color_temp_kelvin': value}
    if transition and info['native_transition']:
        result['fade'] = {'brightness_pct': 35, 'transition': 2}
    return result


class GuidedTest(WakeTest):
    _probe = None
    _review = None
    _report = None

    def request(self, user_id, msg):
        if msg['action'] == 'start' and self.zone.hass.data[DOMAIN].get(LOCK):
            raise ValueError('Another test is running')
        if self._probe and msg['action'] in ('status', 'stop'):
            raise ValueError('Unknown wake-up test')
        return super().request(user_id, msg)

    def interrupt(self):
        self._review = None
        super().interrupt()
        if self._probe:
            self._release()

    def _release(self):
        runtime = self.zone.hass.data[DOMAIN]
        if runtime.get(LOCK) is self:
            runtime.pop(LOCK)
        self._probe = None

    def owns(self, eid, state):
        if self._probe and self._probe['kind'] == 'timing' and getattr(state, 'state', None) == 'on':
            ctx = getattr(getattr(state, 'context', None), 'id', None)
            expected = self._contexts.get(eid, {}).get(ctx, {})
            if expected.get('direct') or expected.get('transition'):
                return True
        if self._probe and self._probe['kind'] == 'fade' and getattr(state, 'state', None) == 'on':
            ctx = getattr(getattr(state, 'context', None), 'id', None)
            expected = self._contexts.get(eid, {}).get(ctx)
            level = state.attributes.get('brightness')
            if expected and type(level) in (float, int) and 0 <= level <= 93:
                return True
        return super().owns(eid, state)

    def preview_probe(self, eid, kind, sensor='', *, planner=None):
        z = self.zone
        if eid not in z._lights:
            raise ValueError('Unknown output')
        live = kind == 'timing' or planner is not None
        payload = probes(z, eid).get('start' if live else kind)
        if not payload:
            raise ValueError('Unsupported probe')
        runtime = z.hass.data[DOMAIN]
        busy = runtime.get(LOCK) or any(
            other._wake_test.running or (other is not z and eid in other._lights)
            for entry in z.hass.config_entries.async_entries(DOMAIN)
            for other in runtime.get(entry.entry_id, []))
        if (busy or any(r['active'] for r in z._external.snapshot())
                or (z._output_repair_task and not z._output_repair_task.done())
                or any(not item['confirmed'] or item.get('settling') for item in z._output_intents.values())):
            raise ValueError('Busy')
        rule = dict(start_brightness=1, end_brightness=1, start_kelvin=3000,
                    end_kelvin=3000, change_color_temp=False)
        plan = self._preview(rule, selected=eid, allow_on=live)
        if not plan['ready']:
            raise ValueError(plan['reason'])
        if live:
            script = (light_diagnostics.plan(z, eid, sensor) if kind == 'timing'
                      else planner(self, eid, kind))
            calls = len(script['steps']) * (2 if kind == 'timing' else 1)
            if self._alarm_due(script['seconds'] + calls * 3):
                raise ValueError('Alarm due')
            return dict(version=2, output=eid, kind=kind, generation=z._generation, **script)
        return dict(version=1, output=eid, kind=kind, desired=payload, initial='off',
                    seconds=HOLD, generation=z._generation)

    def probe_request(self, owner, msg, *, planner=None):
        z = self.zone
        action = msg['action']
        if action in ('status', 'stop'):
            if not self._report or msg['output'] != self._report['output'] or self._operator != owner or msg.get('test_id') != self._report['test_id']:
                raise ValueError('Expired test')
            if self._probe:
                self._heartbeat = time.monotonic()
                if action == 'stop':
                    self.stop()
            return dict(self._report)
        plan = self.preview_probe(msg['output'], msg.get('kind'), msg.get('sensor', ''), planner=planner)
        if action == 'preview':
            token = uuid4().hex
            self._review = (owner, token, plan, time.monotonic())
            return dict(plan, plan_id=token)
        if (action != 'start' or msg.get('confirm') is not True or not self._review
                or self._review[:3] != (owner, msg.get('plan_id'), plan)
                or time.monotonic() - self._review[3] > PLAN_LIFETIME):
            raise ValueError('Review required')
        self._plan = self._review = None
        self._operator = owner
        self._probe = plan
        self._contexts = {}
        self._stop = asyncio.Event()
        self._state = 'running'
        self._heartbeat = time.monotonic()
        self._report = dict(plan, test_id=uuid4().hex, state='running', restore='pending',
                            sent=None, reported=None, matched=None, ms=None)
        if plan['kind'] == 'timing':
            self._report['press'] = light_diagnostics.last_press(z, msg['output'])
        z.hass.data[DOMAIN][LOCK] = self
        self._task = z.hass.async_create_task(self._run_probe(self._report))
        self._task.add_done_callback(self._probe_done)
        return dict(self._report)

    def _probe_done(self, task):
        if self._task is task:
            if task.cancelled() or task.exception() or self._state == 'interrupted':
                self._report.update(state='interrupted', restore='skipped')
                self._state = 'interrupted'
            self._release()

    async def _run_probe(self, report):
        z = self.zone
        eid = report['output']
        generation = report['generation']
        steps = report.get('steps') or [dict(seconds=HOLD, desired=report['desired'])]
        states = z.hass.states
        result = 'completed'
        def safe():
            return (self.running and z._is_added and z.management_enabled and generation == z._generation
                    and not z._behaviors.active and not z._behaviors.restoring and not z._sleep_active
                    and all(states.is_state(e, 'on') for e in z._relay_outputs))
        try:
            if (self._stop.is_set() or not safe() or not states.is_state(eid, report['initial'])
                    or ('original' in report and snapshot(states.get(eid)) != report['original'])):
                report.update(state='cancelled', restore='skipped')
                self._state = 'cancelled'
                return
            report['observations'] = []
            for index, step in enumerate(steps):
                if not safe() or (index and not self.owns(eid, states.get(eid))):
                    result = 'interrupted'
                    break
                if self._stop.is_set() or ('steps' in report and time.monotonic()-self._heartbeat > LEASE):
                    result = 'cancelled' if self._stop.is_set() else 'disconnected'
                    break
                timing = report['kind'] == 'timing'
                if timing and index:
                    if not await self._restore(eid, generation):
                        result = 'interrupted'
                        break
                    await asyncio.sleep(DARK_PAUSE)
                    if not safe() or not self.owns(eid, states.get(eid)) or not states.is_state(eid, 'off'):
                        result = 'interrupted'
                        break
                    if self._stop.is_set() or time.monotonic()-self._heartbeat > LEASE:
                        result = 'cancelled' if self._stop.is_set() else 'disconnected'
                        break
                sensor = report.get('sensor')
                baseline = light_diagnostics.lux(states, sensor)
                lux_ms = None
                direct = step.get('label') == 'direct'
                payload = step['desired']
                started = time.monotonic()
                sent = dict(payload)
                if not direct and z._capabilities(eid)[2]:
                    sent.setdefault('transition', 0)
                report.update(step=index+1, sent=sent, matched=False, ms=None, reported=None)
                if direct:
                    await self._command(eid, 'turn_on', direct=True)
                else:
                    await self._command(eid, 'turn_on', **payload)
                acknowledged = round((time.monotonic()-started)*1000)
                while True:
                    state = states.get(eid)
                    now = time.monotonic()
                    if not safe() or not self.owns(eid, state):
                        result = 'interrupted'
                        break
                    if baseline is not None and lux_ms is None:
                        reading = light_diagnostics.lux(states, sensor)
                        if reading is not None and reading >= baseline + max(1, baseline * .05):
                            lux_ms = round((now-started)*1000)
                    report['reported'] = {k:v for k in ('brightness','color_temp_kelvin')
                                          if type(v := state.attributes.get(k)) is int and 0 <= v <= 10000}
                    report['matched'] = matches_report(state, 'on', payload,
                        z._settings['verify_brightness_tolerance'], z._settings['verify_kelvin_tolerance'])[0]
                    if report['matched'] and report['ms'] is None:
                        report['ms'] = round((now-started)*1000)
                    if self._stop.is_set() or now-self._heartbeat > LEASE:
                        result = 'cancelled' if self._stop.is_set() else 'disconnected'
                        break
                    if now-started >= step['seconds']:
                        break
                    await asyncio.sleep(.1)
                report['observations'].append(dict(desired=payload, sent=sent,
                    reported=report['reported'], matched=report['matched'], ms=report['ms'],
                    **(dict(label=step['label'], acknowledged=acknowledged, lux_ms=lux_ms) if timing else {})))
                if result != 'completed':
                    break
        except TimeoutError:
            result = 'timeout'
        except Exception:
            result = 'failed'
        restore = 'skipped'
        if report['kind'] == 'timing' and safe() and states.is_state(eid, 'off') and self.owns(eid, states.get(eid)):
            restore = 'restored'
        elif safe() and self.owns(eid, states.get(eid)):
            try:
                if report.get('original'):
                    await self._command(eid, 'turn_on', **report['original'])
                    restored = False
                    for _ in range(25):
                        current = states.get(eid)
                        if not safe() or not self.owns(eid, current):
                            break
                        if (current.state == 'on' and
                                all(current.attributes.get(k) == v for k,v in report['original'].items())):
                            restored = True
                            break
                        await asyncio.sleep(.1)
                else:
                    restored = await self._restore(eid, generation)
                restore = 'restored' if restored and self.owns(eid, states.get(eid)) else 'unverified'
            except Exception:
                restore = 'failed'
        if result == 'completed' and restore != 'restored':
            result = 'failed'
        report.update(state=result, restore=restore)
        self._state = result


def scenarios(settings, states):
    """Version 1. Isolated planner inputs, no zone, HA clock, event bus or services."""
    from .behaviors import motion_runtime_settings
    from .external import policy
    from .insights import sequence_plan
    from .schedule import category_values
    from .wakeup import sunrise_values

    rules = settings.get('behaviors', [])
    motion = motion_runtime_settings(settings)
    day_b, day_k = category_values(settings, 'day')
    snapshots = {eid: dict(row, state='off') for eid, row in states.items()}
    enabled = next((r for r in rules if r['type'] == 'wake_up' and r.get('enabled', True)), None)
    steps = []
    if enabled:
        r = enabled
        if r.get('wake_target') == 'profile':
            # This isolated scenario simulates an alarm at the day boundary.
            r = {**r, 'end_brightness': day_b, 'end_kelvin': day_k,
                 'change_color_temp': r['change_color_temp'] and settings.get('set_color_temperature', True)}
        commands = []
        for fraction in (0, .5, 1):
            progress = fraction ** 1.5 if r['curve'] == 'ease_in' else fraction
            b,k = sunrise_values(progress, r['start_brightness'],r['end_brightness'],
                                 r['start_kelvin'],r['end_kelvin'])
            plans = sequence_plan(dict(settings, set_color_temperature=r['change_color_temp']),
                                  True, brightness=b, kelvin=k, states=snapshots)
            commands.extend(dict(c, elapsed=round(fraction*r['duration_minutes']*60))
                            for c in plans if c['kind'] == 'light' and snapshots[c['entity']]['dimmable'])
        if commands:
            steps.append(dict(period='wake', commands=commands))
    if motion.get('motion_entity'):
        level = motion.get('motion_on_brightness') if motion.get('motion_mode') == 'presence' else None
        commands = sequence_plan(settings, True, brightness=level or day_b, kelvin=day_k, states=snapshots)
        commands += [dict(c, elapsed=motion['motion_timeout']) for c in
                     sequence_plan(settings, False, states={k:dict(v,state='on') for k,v in snapshots.items()})]
        steps.append(dict(period='presence', commands=commands))
    mode = policy(settings, 'off')
    correction = mode == 'enforce' and settings['verify_attempts'] > 0
    steps.append(dict(period='external', decision=mode if not correction and mode != 'enforce'
                      else ('enforce' if correction else 'disabled'), commands=[]))
    steps.append(dict(period='recovery', commands=[]))
    return steps
