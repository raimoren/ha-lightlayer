"""One exclusive effect owner per zone; timers are independent per rule."""
import asyncio
from collections import deque
from datetime import datetime, timedelta, timezone
import time
from homeassistant.core import Context, callback
from homeassistant.helpers.event import async_track_state_change_event, async_track_point_in_time
from .const import DOMAIN
from .behaviors import condition_matches, combine_conditions
from .wakeup import alarm_start, parse_alarm, sunrise_progress, sunrise_values
from homeassistant.util import dt as dt_util
import re
from .light_capabilities import kelvin_bounds
from .logic import scaled_profile, clamp


DEFAULT_PRIORITY = {'motion': 20, 'wake_up': 50, 'while': 80}
TIMED_OFF_PRIORITY = 40


def read_alarm(hass, r) -> tuple[datetime | None, str | None]:
    source=hass.states.get('sun.sun' if r['trigger'] in ('sunrise','sunset') else r['entity_id'])
    if not source or source.state in ('unknown', 'unavailable'):
        return None, 'source_unavailable'
    value=source.attributes.get('next_rising' if r['trigger']=='sunrise' else 'next_setting') if r['trigger'] in ('sunrise','sunset') else source.state
    tz = dt_util.get_default_time_zone()
    if isinstance(value,str) and re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?',value):
        local=dt_util.now(); parts=list(map(int,value.split(':')))
        target=local.replace(hour=parts[0],minute=parts[1],second=parts[2] if len(parts)>2 else 0,microsecond=0)
        if target<=local: target+=timedelta(days=1)
        return target.astimezone(timezone.utc), None
    alarm = parse_alarm(value, local_zone=tz)
    return alarm, None if alarm else 'invalid_alarm'


def profile_at(hass, settings, alarm):
    """Use the end instant in the HA time zone, including future solar boundaries."""
    from .schedule import ha_solar, resolve_schedule
    local = dt_util.as_local(alarm)
    solar = lambda anchor, date: ha_solar(hass, anchor, date)
    above = None
    if not settings.get('schedule_periods') and settings.get('schedule_mode') in ('sun', 'sun_binary'):
        dawn, dusk = (solar(anchor, local.date()) for anchor in ('sunrise', 'sunset'))
        if dawn and dusk:
            above = dawn <= alarm < dusk if dawn < dusk else alarm >= dawn or alarm < dusk
        elif (sun := hass.states.get('sun.sun')) and sun.state in ('above_horizon', 'below_horizon'):
            above = sun.state == 'above_horizon'
    return resolve_schedule(settings, local, hass=hass, sun_above=above, solar=solar)


def wake_target(hass, settings, rule, alarm=None):
    """Return a copy for a profile target. Saved alarm and fixed values stay intact."""
    if rule.get('wake_target') != 'profile':
        return rule
    if alarm is None:
        if rule['trigger'] in ('event', 'state'):
            alarm = datetime.now(timezone.utc) + timedelta(minutes=rule['duration_minutes'])
        else:
            alarm, error = read_alarm(hass, rule)
            if error:
                raise ValueError('Wake-up time unavailable')
    target = profile_at(hass, settings, alarm)
    return {**rule, 'end_brightness': target.brightness, 'end_kelvin': target.kelvin,
            'change_color_temp': rule['change_color_temp'] and settings.get('set_color_temperature', True)}


class BehaviorEngine:
    def __init__(self, zone, rules):
        self.z=zone; self.h=zone.hass; self.rules=[r for r in rules if r['enabled'] and r['type'] in ('wake_up','while')]
        self.order = {r['id']: index for index, r in enumerate(rules)}
        self.motion = next((r for r in rules if r['type'] == 'motion' and r['enabled']), None)
        self.timers={}; self.keys={}; self.attempted={}; self.low={}; self.condition_low={}; self.dismissed=set()
        # A settings reload is not a new edge on an already active condition.
        pending = getattr(self.h, 'data', {}).get(DOMAIN, {}).get('behavior_switch_reloads', ())
        if getattr(zone, '_entry_id', None) in pending:
            self.dismissed.update(r['id'] for r in self.rules if r['type'] == 'while')
        self.unsubs=[]; self.task=None; self.active=None; self.snapshots={}; self.restoring=False; self.contexts=deque(maxlen=256)
        self.initialized=False; self.initializer=None; self.closed=False
        self.detached_restore=None; self.detached_targets=set()
        # A new alarm can already be scheduled while the previous fade finishes.
        self._running_alarm = None
        self._blocked_while = None
        self._alarm_errors = {}
        self._wake_results = {}
        self.hold_expected = {}
        self.holding = False

    def _rank(self, rule):
        return (rule.get('priority', DEFAULT_PRIORITY[rule['type']]), -self.order.get(rule['id'], 0))

    def _blocked(self, rule):
        if self.holding:
            return False
        if self.active:
            return self.restoring or self._rank(self.active) >= self._rank(rule)
        return self.z._sleep_active and self._rank(rule)[0] <= TIMED_OFF_PRIORITY

    def allow_motion(self):
        motion = self.motion or {'type': 'motion', 'id': ''}
        if self._blocked(motion):
            self.z._record('motion_ignored_priority', reason='another_behavior_active')
            return False
        if self.active:
            self.interrupt('higher_priority', dismiss=True)
        return True

    def activate_behavior(self, behavior_id):
        """Start an eligible effect now without consuming a scheduled alarm."""
        rule = next((r for r in self.rules if r['id'] == behavior_id), None)
        if self.closed or not self.z.management_enabled or not rule or self.active == rule:
            return False
        if rule['type'] == 'wake_up':
            self.wake(rule, datetime.now(timezone.utc) + timedelta(minutes=rule['duration_minutes']))
            return self.active == rule
        # While cannot bypass its safety conditions or dismiss other effects.
        if self._blocked(rule):
            return False
        self.dismissed.discard(behavior_id)
        self.evaluate()
        return self.active == rule

    def cancel_behavior(self, behavior_id):
        if self.closed:
            return False
        if behavior_id == '__timed_off__':
            return self.z.cancel_sleep_fade('rule_cancel')
        if not self.active or self.active['id'] != behavior_id:
            return False
        if self.active['type'] == 'while':
            self.dismissed.add(behavior_id)
        return self.interrupt('rule_cancel')

    def targets(self, r):
        return [r['target']] if r.get('target') else self.z._lights+self.z._relay_outputs

    def start(self):
        for r in self.rules:
            if r['type']=='while':
                self.unsubs.append(async_track_state_change_event(self.h,list(dict.fromkeys([r['entity_id'],*[c['entity_id'] for c in r.get('conditions',[])]])),self.changed))
            else:
                eid='sun.sun' if r['trigger'] in ('sunrise','sunset') else r['entity_id']
                @callback
                def changed(event, item=r):
                    if self.closed: return
                    if item['trigger'] in ('timestamp','sunrise','sunset'):
                        self.schedule(item); return
                    old,new=event.data.get('old_state'),event.data.get('new_state')
                    if not self.initialized or old is None or new is None or old.state==new.state or old.state in ('unknown','unavailable') or new.state in ('unknown','unavailable'): return
                    if item['trigger']=='state' and new.state!=item['state']: return
                    if item['trigger']=='event' and item['event_type'] and new.attributes.get('event_type')!=item['event_type']: return
                    self.wake(item,datetime.now(timezone.utc)+timedelta(minutes=item['duration_minutes']))
                self.unsubs.append(async_track_state_change_event(self.h,[eid],changed))
                if r.get('cancel_event'):
                    @callback
                    def cancel(event,item=r):
                        if self.closed: return
                        new=event.data.get('new_state'); old=event.data.get('old_state')
                        if new and (not old or old.state!=new.state) and new.attributes.get('event_type') in ('skip_next','alert_dismiss','snooze_clicked'):
                            rid = item['id']
                            if self.active == item and not self.holding:
                                self.interrupt('alarm_cancelled')
                            elif rid in self.timers:
                                self.attempted[rid] = self.keys[rid]
                                self.cancel_timer(rid)
                                self._wake_result(item, 'cancelled', 'alarm_cancelled')
                                self.z._record('behavior_wakeup_cancelled', rule=item['name'], reason='alarm_cancelled')
                    self.unsubs.append(async_track_state_change_event(self.h,[r['cancel_event']],cancel))
                self.schedule(r)
        if self.rules: self.initializer=self.h.async_create_task(self.initialize())

    async def initialize(self):
        await asyncio.sleep(float(self.z._settings.get('startup_ignore_seconds',2)))
        if not self.closed:
            self.initialized=True; self.evaluate()

    def cancel_timer(self,rid):
        unsub=self.timers.pop(rid,None)
        if unsub: unsub()

    def close(self):
        if self.closed: return
        self.closed=True
        if self.initializer: self.initializer.cancel()
        for unsub in self.unsubs: unsub()
        for rid in list(self.timers): self.cancel_timer(rid)
        self.interrupt('unload')
        self.cancel_detached_restore()

    def _read_alarm(self, r):
        return read_alarm(self.h, r)

    def alarm(self, r) -> datetime | None:
        return self._read_alarm(r)[0]

    def schedule(self,r,*,source_changed=True):
        if self.closed or r['trigger'] not in ('timestamp','sunrise','sunset'): return
        rid = r['id']
        alarm, error = self._read_alarm(r)
        key = alarm.isoformat() if alarm else None
        if rid in self.keys and self.keys[rid] == key and self._alarm_errors.get(rid) == error:
            return
        self.z._wake_test.stop()
        self.cancel_timer(rid)
        # Many alarm sensors advance to tomorrow as the alarm rings. Let the
        # final output settle even when that report beats the last fade step.
        if (self.active == r and not self.holding and r['trigger'] == 'timestamp'
                and source_changed and self._running_alarm
                and datetime.now(timezone.utc) < datetime.fromisoformat(self._running_alarm)):
            self.interrupt('alarm_changed')
        self.keys[rid]=key
        if alarm is None:
            self._alarm_errors[rid] = error
            self.z._record('behavior_wakeup_unavailable', rule=r['name'], reason=error)
            return
        self._alarm_errors.pop(rid, None)
        if self.attempted.get(rid) == key:
            self.publish()
            return
        start = alarm_start(alarm, r['duration_minutes'])
        now = datetime.now(timezone.utc)
        if start <= now:
            reason = 'alarm_elapsed' if alarm <= now else 'start_missed'
            self._wake_result(r, 'skipped', reason)
            self.z._record('behavior_wakeup_skipped', rule=r['name'], reason=reason, start=start.isoformat())
            return
        @callback
        def fire(_now):
            # A queued callback must never consume a newer timer, even after A → B → A.
            if self.closed or self.timers.get(rid) is not unsubscribe:
                return
            self.timers.pop(rid,None)
            if self.keys.get(rid)==key and self.attempted.get(rid)!=key:
                self.attempted[rid]=key; self.wake(r,alarm)
        unsubscribe = async_track_point_in_time(self.h, fire, start)
        self.timers[rid] = unsubscribe
        self.z._record('behavior_wakeup_scheduled',rule=r['name'],start=start.isoformat())

    def tick(self):
        for r in self.rules:
            if r['type']=='wake_up': self.schedule(r,source_changed=False)

    @callback
    def changed(self,event):
        if self.initialized and not self.closed: self.evaluate()

    def evaluate(self):
        for r in self.rules:
            if r['type']!='while': continue
            rid=r['id']; values=[]
            for i,c in enumerate([r,*r.get('conditions',[])]):
                state=self.h.states.get(c['entity_id']); key=(rid,i)
                value=condition_matches(c,state.state if state else None,self.condition_low.get(key,False))
                self.condition_low[key]=value is True; values.append(value)
            match=combine_conditions(values,r.get('condition_mode','all'))
            self.low[rid]=match is True
            if match is False: self.dismissed.discard(rid)
        if self.restoring: return
        candidate = max((r for r in self.rules if r['type'] == 'while' and self.low.get(r['id'])
                         and r['id'] not in self.dismissed), key=self._rank, default=None)
        if candidate and not (self.active and self.active['type'] == 'while') and self._blocked(candidate):
            if getattr(self, '_blocked_while', None) != candidate['id']:
                self.z._record('behavior_skipped', rule=candidate['name'], reason='another_behavior_active')
            self._blocked_while = candidate['id']
            return
        self._blocked_while = None
        if self.active and self.active['type']=='while':
            if self.active==candidate: return
            old=self.active; snapshots=self.snapshots.copy()
            self.interrupt('condition_ended' if not self.low.get(old['id']) else 'higher_priority')
            if old['restore'] and snapshots:
                # Restore first, then evaluate the next eligible rule. Manual control cancels restoration too.
                self.active=old; self.restoring=True; self.task=self.h.async_create_task(self.restore_then_evaluate(old,snapshots)); return
        if candidate:
            # A live test only borrowed previously OFF bulbs. A preempting
            # alert must never restore the temporary test brightness.
            tested = {eid for eid in self.z._lights if self.z._wake_test.owns(eid, self.h.states.get(eid))}
            self.begin(candidate)
            self.snapshots={eid:(s.state,dict(s.attributes)) for eid in self.targets(candidate) if (s:=self.h.states.get(eid)) and s.state in ('on','off')}
            for eid in tested.intersection(self.snapshots):
                self.snapshots[eid] = ('off', {})
            self.task=self.h.async_create_task(self.run_while(candidate))

    def begin(self,r):
        if hasattr(self.z, "_color_effect"):
            self.z._color_effect.stop("behavior")
        self.z._wake_test.interrupt()
        if self.detached_targets.intersection(self.targets(r)): self.cancel_detached_restore()
        self.interrupt('higher_priority')
        self.z.cancel_sleep_fade('behavior_'+r['type'])
        self.z._generation+=1
        for task in (self.z._active_task, self.z._motion_task):
            if task and not task.done(): task.cancel()
        self.z._needs_adopt=False; self.active=r
        self.normal_desired=self.z._desired_on
        self.z._record('behavior_started',rule=r['name'],type=r['type'])
        self.publish()

    def interrupt(self,reason,*,dismiss=False):
        if dismiss:
            self.dismissed.update(k for k,v in self.low.items() if v)
        r=self.active
        if not r: return False
        if r['type'] == 'wake_up':
            if reason.startswith('external_service_'):
                code = 'external_service'
            elif reason in ('physical', 'virtual_light', 'alarm_cancelled', 'alarm_changed', 'superseded', 'unload'):
                code = reason
            else:
                code = 'interrupted'
            if not self.holding:
                self._wake_result(r, 'cancelled', code)
            self.holding = False
            self._running_alarm = None
        self.active=None; self.snapshots={}; self.restoring=False
        task=self.task; self.task=None
        if task and not task.done() and task is not asyncio.current_task(): task.cancel()
        self.z._record('behavior_stopped',rule=r['name'],reason=reason,behavior_type=r['type'],behavior_id=r['id'])
        self.publish(); return True

    def manual(self,reason):
        r=self.active
        dismiss_only=bool(r and r['type']=='while' and r['switch_behavior']=='dismiss_only' and reason=='physical')
        snapshots=self.snapshots.copy()
        if r and r['type']=='while' and reason=='physical': self.z._desired_on=self.normal_desired
        self.interrupt(reason,dismiss=True)
        if dismiss_only and r['restore'] and snapshots:
            self.active=r; self.restoring=True; self.task=self.h.async_create_task(self.restore_then_evaluate(r,snapshots))
        elif r and r['type']=='while' and r['restore'] and reason in ('physical','virtual_light'):
            # Restore only disjoint warning outputs; the new zone command owns its normal outputs.
            extra={eid:st for eid,st in snapshots.items() if eid not in self.z._lights+self.z._relay_outputs}
            if extra:
                self.cancel_detached_restore(); self.detached_targets=set(extra)
                self.detached_restore=self.h.async_create_task(self.restore_detached(r,extra))
        return dismiss_only

    def cancel_detached_restore(self):
        if self.detached_restore and not self.detached_restore.done(): self.detached_restore.cancel()
        self.detached_restore=None; self.detached_targets=set()

    async def restore_detached(self,r,snapshots):
        try: await self.restore_outputs(snapshots)
        except asyncio.CancelledError: raise
        except Exception as exc: self.z._record('behavior_restore_failed',rule=r['name'],error=str(exc))
        finally:
            if self.detached_restore is asyncio.current_task(): self.detached_restore=None; self.detached_targets=set()

    def _wake_result(self, rule, outcome, reason=None):
        """Store only the most recent outcome, without private HA error text."""
        self._wake_results[rule['id']] = (outcome, reason, datetime.now(timezone.utc).isoformat())

    def _wake_status(self, rule):
        rid = rule['id']
        outcome, last_reason, at = self._wake_results.get(rid, (None, None, None))
        alarm = self.keys.get(rid)
        reason = None
        if self.closed or not self.z.management_enabled:
            status, alarm = 'disabled', None
        elif self.active == rule and self.holding:
            status = 'holding'
            alarm = alarm if rid in self.timers else None
        elif self.active == rule:
            status, alarm = 'running', self._running_alarm
        elif rid in self.timers:
            status = 'scheduled'
        elif rid in self._alarm_errors:
            status, reason = 'unavailable', self._alarm_errors[rid]
        elif not alarm:
            status = 'waiting'
        elif last_reason in ('start_missed', 'alarm_elapsed'):
            status, reason = 'missed', last_reason
        else:
            status, reason = outcome or 'waiting', last_reason
        start = alarm_start(datetime.fromisoformat(alarm), rule['duration_minutes']) if alarm else None
        return {'status': status, 'reason': reason, 'alarm': alarm,
                'start': start.isoformat() if start else None,
                'last_outcome': outcome, 'last_reason': last_reason, 'last_at': at}

    def statuses(self):
        rows = []
        for r in self.rules:
            rid = r['id']
            row = {'id': rid, 'name': r['name'], 'type': r['type'], 'active': self.active == r,
                   'next_alarm': self.keys.get(rid), 'condition_met': self.low.get(rid),
                   'dismissed': rid in self.dismissed}
            if r['type'] == 'wake_up':
                row.update(self._wake_status(r))
            rows.append(row)
        return rows

    def publish(self):
        if self.z._is_added: self.z._publish_runtime_status()

    def own(self,context):
        return any(getattr(context,k,None) in self.contexts for k in ('id','parent_id'))

    async def send(self,eid,on,brightness=None,kelvin=None,transition=0,attrs=None,rgb=None) -> bool:
        s=self.h.states.get(eid)
        if not s or s.state not in ('on','off'):
            if on and eid in self.z._lights and self.z._relay_outputs:
                self.z._report_failure(eid, 'unavailable after power recovery')
                raise RuntimeError(f'{eid} unavailable after power recovery')
            return False
        domain=eid.split('.')[0]; data={}
        if domain=='light':
            dim,temp,fade=self.z._capabilities(eid)
            if on and dim and brightness is not None: data['brightness_pct']=brightness
            if on and temp and kelvin is not None: data['color_temp_kelvin']=int(clamp(kelvin, *kelvin_bounds(s)))
            if on and rgb and set(s.attributes.get('supported_color_modes',[])) & {'rgb','rgbw','rgbww','hs','xy'}:
                data['rgb_color']=[int(rgb[i:i+2],16) for i in (1,3,5)]
                data.pop('color_temp_kelvin',None)
            if fade: data['transition']=transition
            if attrs: data.update(attrs)
        if self.active and self.active['type'] == 'wake_up':
            self.hold_expected[eid] = {k: v for k, v in data.items()
                                       if k in ('brightness_pct', 'color_temp_kelvin')}
        context=Context(); self.contexts.append(context.id)
        await self.h.services.async_call(domain,'turn_on' if on else 'turn_off',{'entity_id':eid,**data},blocking=True,context=context)
        return True

    async def apply(self,r,on,b=None,k=None,transition=0,*,only=None,keep_power=False):
        targets=self.targets(r)
        if only is not None: targets=[eid for eid in targets if eid in only]
        if getattr(self.z, '_branches', None) and not r.get('target'):
            async def apply_branch(row):
                bulbs=[e for e in row['lights'] if e in targets]
                relay=row['relay']
                if not row['lights']:
                    if relay in targets:
                        await self.send(relay,on)
                    return
                if not bulbs:
                    return
                if on and relay and not await self.z._ensure_power(self.z._generation,bulbs):
                    raise RuntimeError('Supply relay not ready')
                for eid in bulbs:
                    tuning=self.z._settings.get('per_light',{}).get(eid,{})
                    local_b,local_k=scaled_profile(b,k or 4000,tuning) if b is not None else (None,k)
                    await self.send(eid,on,local_b,local_k if k is not None else None,transition,
                                    rgb=r.get('rgb_color') if r.get('color_mode')=='rgb' else None)
                if not on and relay in targets and not (keep_power or row['keep']):
                    if transition:
                        await asyncio.sleep(transition)
                    await self.send(relay,False)
            results=await asyncio.gather(*(apply_branch(row) for row in self.z._branches),
                                         return_exceptions=True)
            for result in results:
                if isinstance(result,BaseException):
                    raise result
            self.z._desired_on=on
            if b is not None: self.z._brightness_pct=b
            if k is not None: self.z._kelvin=k
            self.publish()
            return
        if (keep_power or self.z._keep_relay_power()) and not on and self.z._lights and not r.get('target'): targets=[eid for eid in targets if eid.startswith('light.')]
        rgb=r.get('rgb_color') if r.get('color_mode')=='rgb' else None
        if on and self.z._relay_outputs:
            local_lights = [eid for eid in targets if eid in self.z._lights]
            if local_lights:
                if not await self.z._ensure_power(self.z._generation, local_lights):
                    raise RuntimeError('Supply relay not ready')
            elif not r.get('target') and only is None:
                for eid in self.z._relay_outputs: await self.send(eid, True)
        for eid in targets:
            if eid.startswith('switch.') and on and not r.get('target'): continue
            tuning=self.z._settings.get('per_light',{}).get(eid,{})
            local_b,local_k=scaled_profile(b,k or 4000,tuning) if b is not None else (None,k)
            await self.send(eid,on,local_b,local_k if k is not None else None,transition,rgb=rgb)
        if set(targets)&set(self.z._lights+self.z._relay_outputs):
            self.z._desired_on=on
            if b is not None: self.z._brightness_pct=b
            if k is not None: self.z._kelvin=k
            self.publish()

    async def restore_outputs(self,snapshots):
        # Restore power first and remove it last, as normal zone sequencing does.
        keys=sorted(snapshots,key=lambda eid: 0 if eid.startswith('switch.') and snapshots[eid][0]=='on' else 2 if eid.startswith('switch.') else 1)
        needs_settle=False
        for eid in keys:
            state,a=snapshots[eid]
            if eid.startswith('light.') and needs_settle:
                await asyncio.sleep(self.z._settings.get('relay_on_settle_ms',500)/1000); needs_settle=False
            if eid.startswith('switch.') and state=='on' and (not (current:=self.h.states.get(eid)) or current.state!='on'): needs_settle=True
            attrs={k:a[k] for k in ('brightness','color_temp_kelvin','rgb_color','rgbw_color','rgbww_color','hs_color','xy_color') if k in a and a[k] is not None}
            color_key={'color_temp':'color_temp_kelvin','hs':'hs_color','xy':'xy_color','rgb':'rgb_color','rgbw':'rgbw_color','rgbww':'rgbww_color'}.get(str(a.get('color_mode','')))
            attrs={k:v for k,v in attrs.items() if k=='brightness' or k==color_key}
            if state=='on' and eid in self.z._lights and self.z._relay_outputs:
                if not await self.z._ensure_power(self.z._generation, [eid]):
                    raise RuntimeError('Supply relay not ready for restore')
            await self.send(eid,state=='on',attrs=attrs if state=='on' else None)

    async def restore_then_evaluate(self,r,snapshots):
        try:
            await self.restore_outputs(snapshots)
            self.z._sync_from_targets(); self.z._sleep_sync_brightness()
        except asyncio.CancelledError: raise
        except Exception as exc: self.z._record('behavior_restore_failed',rule=r['name'],error=str(exc))
        finally:
            if self.active==r and self.task is asyncio.current_task():
                self.active=None; self.task=None; self.restoring=False; self.publish(); self.evaluate()

    async def run_while(self,r):
        effect=r['effect']; b=r['brightness']; k=r['kelvin'] if r.get('color_mode','temperature' if r['change_color_temp'] else 'none')=='temperature' else None
        try:
            if effect in ('on','off'):
                await self.apply(r,effect=='on',b,k)
            elif effect in ('fade_in','fade_out'):
                duration=r['fade_seconds']; start=time.monotonic()
                initially_on={eid for eid in self.targets(r) if (s:=self.h.states.get(eid)) and s.state=='on'}
                values=[s.attributes.get('brightness',255)/255*100 for eid in initially_on if eid.startswith('light.') and (s:=self.h.states.get(eid)) and isinstance(s.attributes.get('brightness',255),(int,float))]
                initial=max(values,default=1); end=b if effect=='fade_in' else 1
                if effect=='fade_in' or initially_on:
                    while True:
                        frac=min(1,(time.monotonic()-start)/duration) if duration else 1
                        await self.apply(r,True,max(1,round(initial+(end-initial)*frac)),k,only=initially_on if effect=='fade_out' else None)
                        if frac>=1: break
                        await asyncio.sleep(min(5,max(.1,duration-(time.monotonic()-start))))
                if effect=='fade_out': await self.apply(r,False)
            else:
                while self.active==r:
                    await self.apply(r,True,b,k,min(.7,r['on_seconds']) if effect=='breathe' else 0)
                    await asyncio.sleep(r['on_seconds'])
                    await self.apply(r,effect=='breathe',1,k,min(.7,r['off_seconds']) if effect=='breathe' else 0,keep_power=True)
                    await asyncio.sleep(r['off_seconds'])
            # Static actions hold ownership, without flooding HA with redundant commands.
        except asyncio.CancelledError: raise
        except Exception as exc:
            self.z._record('behavior_failed',rule=r['name'],error=str(exc)); self.dismissed.add(r['id']); self.interrupt('error')

    def wake(self,r,alarm):
        if self.closed: return
        supply_off = bool(self.z._relay_outputs and self.z._observed_state() == 'off' and any(self.h.states.is_state(eid, 'off') for eid in self.z._relay_outputs))
        # A previous switch press can pause occupancy without cancelling a scheduled
        # alarm. Keep the existing hold for immediate state/event triggers.
        reason = None
        if self._blocked(r):
            reason = 'another_behavior_active'
        elif self.z._needs_adopt:
            reason = 'startup_state_unknown'
        elif r['trigger'] in ('state', 'event') and time.monotonic() < self.z._manual_until:
            reason = 'manual_override'
        elif r['only_if_off'] and not supply_off and any(
            not (s := self.h.states.get(eid)) or (s.state != 'off' and not self.z._wake_test.owns(eid, s))
            for eid in self.z._lights
        ):
            reason = 'lights_already_on_or_unavailable'
        elif not supply_off and not any(self.z._capabilities(eid)[0] for eid in self.z._lights):
            reason = 'no_dimmable_light'
        if reason:
            self._wake_result(r, 'skipped', reason)
            self.z._record('behavior_wakeup_skipped',rule=r['name'],reason=reason); return
        self.begin(r)
        self.hold_expected.clear()
        self._running_alarm = alarm.isoformat()
        self.task=self.h.async_create_task(self.run_wake(r,alarm))

    def check_hold_change(self, eid, before, after):
        # Devices without context may echo the final values after a service returns.
        if not self.holding or eid not in self.targets(self.active):
            return
        if after is None or after.state != 'on':
            self.manual('external_service_state')
            return
        if before is None or before.state != 'on':
            return
        for key, command, factor in (('brightness', 'brightness_pct', 2.55),
                                     ('color_temp_kelvin', 'color_temp_kelvin', 1)):
            value = after.attributes.get(key)
            if value is None or value == before.attributes.get(key):
                continue
            expected = self.hold_expected.get(eid, {}).get(command)
            if (not isinstance(value, (int, float)) or expected is None
                    or abs(value - expected * factor) > (3 if key == 'brightness' else 100)):
                self.manual('external_service_state')
                return

    async def _hold_target(self, rule, generation):
        """Keep the original task as owner so interruption cancels the entire handoff."""
        self.holding = True
        self.z._scheme_resume_pending = False
        self._running_alarm = None
        self.publish()
        if rule['hold_mode'] == 'until_action':
            await asyncio.Future()  # cancelled by manual control, preemption or unload
            return
        await asyncio.sleep(rule['hold_minutes'] * 60)
        z = self.z

        def owns():
            return (self.active is rule and self.task is asyncio.current_task()
                    and not self.closed and z.management_enabled and z._generation == generation)

        if not owns():
            return
        if rule['after_hold'] == 'off':
            self.interrupt('wake_hold_expired')
            z._set_desired(False, reason='wake_hold_expired')
            return
        # Short software steps are interruptible even on bulbs without native fades.
        target = profile_at(self.h, z._settings, datetime.now(timezone.utc))
        start_b, start_k = z._brightness_pct, z._kelvin
        color = z._settings.get('set_color_temperature', True)
        for step in range(1, 9):
            await asyncio.sleep(.25)
            if not owns():
                return
            b, k = sunrise_values(step / 8, start_b, target.brightness, start_k, target.kelvin)
            for eid in z._lights:
                if not owns():
                    return
                if not self.h.states.is_state(eid, 'on') or not z._capabilities(eid)[0]:
                    continue
                lb, lk = scaled_profile(b, k, z._settings.get('per_light', {}).get(eid, {}))
                previous = self.hold_expected.get(eid, {})
                if (previous.get('brightness_pct') == lb
                        and (not color or not z._capabilities(eid)[1]
                             or previous.get('color_temp_kelvin') == int(clamp(
                                 lk, *kelvin_bounds(self.h.states.get(eid)))))):
                    continue
                await self.send(eid, True, lb, lk if color else None)
            if not owns():
                return
            z._brightness_pct = b
            if color:
                z._kelvin = k
        z._clear_scheme_hold('wake_hold_expired')
        z._scheme_last_values = (target.brightness, target.kelvin if color else None)
        z._profile = target.category

    async def run_wake(self,r,alarm):
        start = alarm_start(alarm, r['duration_minutes'])
        failure = 'output_failed'
        generation = self.z._generation
        try:
            target = wake_target(self.h, self.z._settings, r, alarm)
            if self.z._relay_outputs and not await self.z._ensure_power(self.z._generation):
                failure = 'power_not_ready'
                raise RuntimeError('Supply relay not ready for wake-up')
            if not any(self.z._capabilities(eid)[0] for eid in self.z._lights):
                failure = 'no_dimmable_light'
                raise RuntimeError('No available dimmable light')
            while self.active==r:
                now=datetime.now(timezone.utc); remaining=(alarm-now).total_seconds()
                b,k=sunrise_values(sunrise_progress(now,start,alarm,r['curve']),r['start_brightness'],target['end_brightness'],r['start_kelvin'],target['end_kelvin'])
                sent = False
                for eid in self.z._lights:
                    if not self.z._capabilities(eid)[0]: continue
                    lb,lk=scaled_profile(b,k,self.z._settings.get('per_light',{}).get(eid,{}))
                    if await self.send(eid, True, lb, lk if target['change_color_temp'] else None,
                                       min(5, max(0, remaining))):
                        sent = True
                if not sent:
                    failure = 'output_unavailable'
                    raise RuntimeError('No available wake-up output')
                if self.active is not r or generation != self.z._generation:
                    return
                self.z._desired_on = True
                self.z._brightness_pct = b
                if target['change_color_temp']:
                    self.z._kelvin = k
                self.publish()
                if remaining<=0:
                    self._wake_result(r, 'completed')
                    self.z._record('behavior_wakeup_completed',rule=r['name'])
                    if r.get('wake_target') == 'profile':
                        self.z._scheme_resume_pending = False
                        self.z._clear_scheme_hold('wake_profile')
                        self.z._scheme_last_values = (b, k if target['change_color_temp'] else None)
                        self.z._profile = self.z._current_profile()
                    elif r.get('hold_mode') in ('timed', 'until_action'):
                        await self._hold_target(r, generation)
                    break
                await asyncio.sleep(min(r['step_seconds'],remaining))
        except asyncio.CancelledError: raise
        except Exception as exc:
            self._wake_result(r, 'failed', failure)
            self.z._record('behavior_failed', rule=r['name'], reason=failure, error=str(exc))
        finally:
            if self.active==r and self.task is asyncio.current_task():
                self._running_alarm = None
                self.holding = False
                self.active = None
                self.task = None
                self.publish()
                if self.initialized and not self.closed and self._blocked_while:
                    self.evaluate()
