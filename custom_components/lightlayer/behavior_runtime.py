"""One exclusive effect owner per zone; timers are independent per rule."""
import asyncio
from collections import deque
from datetime import datetime, timedelta, timezone
import time
from homeassistant.core import Context, callback
from homeassistant.helpers.event import async_track_state_change_event, async_track_point_in_time
from .behaviors import condition_matches, combine_conditions
from .wakeup import parse_alarm, sunrise_progress, sunrise_values
from zoneinfo import ZoneInfo
import re
from .logic import scaled_profile, clamp


class BehaviorEngine:
    def __init__(self, zone, rules):
        self.z=zone; self.h=zone.hass; self.rules=[r for r in rules if r['enabled'] and r['type'] in ('wake_up','while')]
        self.timers={}; self.keys={}; self.attempted={}; self.low={}; self.condition_low={}; self.dismissed=set()
        self.unsubs=[]; self.task=None; self.active=None; self.snapshots={}; self.restoring=False; self.contexts=deque(maxlen=256)
        self.initialized=False; self.initializer=None; self.closed=False
        self.detached_restore=None; self.detached_targets=set()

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
                        new=event.data.get('new_state'); old=event.data.get('old_state')
                        if new and (not old or old.state!=new.state) and new.attributes.get('event_type') in ('skip_next','alert_dismiss','snooze_clicked'):
                            key=self.keys.get(item['id']); self.attempted[item['id']]=key
                            self.cancel_timer(item['id'])
                            if self.active==item: self.interrupt('alarm_cancelled')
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

    def alarm(self,r):
        source=self.h.states.get('sun.sun' if r['trigger'] in ('sunrise','sunset') else r['entity_id'])
        if not source: return None
        value=source.attributes.get('next_rising' if r['trigger']=='sunrise' else 'next_setting') if r['trigger'] in ('sunrise','sunset') else source.state
        tz=getattr(getattr(self.h,'config',None),'time_zone','UTC')
        if isinstance(value,str) and re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?',value):
            local=datetime.now(ZoneInfo(tz)); parts=list(map(int,value.split(':')))
            target=local.replace(hour=parts[0],minute=parts[1],second=parts[2] if len(parts)>2 else 0,microsecond=0)
            if target<=local: target+=timedelta(days=1)
            return target.astimezone(timezone.utc)
        return parse_alarm(value,timezone_name=tz)

    def schedule(self,r,*,source_changed=True):
        if r['trigger'] not in ('timestamp','sunrise','sunset'): return
        rid=r['id']; alarm=self.alarm(r); key=alarm.isoformat() if alarm else None
        if self.keys.get(rid)==key: return
        self.cancel_timer(rid)
        if self.active==r and r['trigger']=='timestamp' and source_changed: self.interrupt('alarm_changed')
        self.keys[rid]=key
        if not alarm or self.attempted.get(rid)==key: return
        start=alarm-timedelta(minutes=r['duration_minutes'])
        if start<=datetime.now(timezone.utc): return
        @callback
        def fire(_now):
            self.timers.pop(rid,None)
            if not self.closed and self.keys.get(rid)==key and self.attempted.get(rid)!=key:
                self.attempted[rid]=key; self.wake(r,alarm)
        self.timers[rid]=async_track_point_in_time(self.h,fire,start)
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
        candidate=next((r for r in self.rules if r['type']=='while' and self.low.get(r['id']) and r['id'] not in self.dismissed),None)
        if self.active and self.active['type']=='while':
            if self.active==candidate: return
            old=self.active; snapshots=self.snapshots.copy()
            self.interrupt('condition_ended' if not self.low.get(old['id']) else 'higher_priority')
            if old['restore'] and snapshots:
                # Restore first, then evaluate the next eligible rule. Manual control cancels restoration too.
                self.active=old; self.restoring=True; self.task=self.h.async_create_task(self.restore_then_evaluate(old,snapshots)); return
        if candidate:
            self.begin(candidate)
            self.snapshots={eid:(s.state,dict(s.attributes)) for eid in self.targets(candidate) if (s:=self.h.states.get(eid)) and s.state in ('on','off')}
            self.task=self.h.async_create_task(self.run_while(candidate))

    def begin(self,r):
        if self.detached_targets.intersection(self.targets(r)): self.cancel_detached_restore()
        self.interrupt('superseded')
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
        self.active=None; self.snapshots={}; self.restoring=False
        task=self.task; self.task=None
        if task and not task.done() and task is not asyncio.current_task(): task.cancel()
        self.z._record('behavior_stopped',rule=r['name'],reason=reason)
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

    def statuses(self):
        return [{'id':r['id'],'name':r['name'],'type':r['type'],'active':self.active==r,'next_alarm':self.keys.get(r['id']),'condition_met':self.low.get(r['id']),'dismissed':r['id'] in self.dismissed} for r in self.rules]

    def publish(self):
        if self.z._is_added: self.z.async_write_ha_state()

    def own(self,context):
        return any(getattr(context,k,None) in self.contexts for k in ('id','parent_id'))

    async def send(self,eid,on,brightness=None,kelvin=None,transition=0,attrs=None,rgb=None):
        s=self.h.states.get(eid)
        if not s or s.state not in ('on','off'):
            if on and eid in self.z._lights and self.z._relay_outputs:
                self.z._report_failure(eid, 'unavailable after power recovery')
                raise RuntimeError(f'{eid} unavailable after power recovery')
            return
        domain=eid.split('.')[0]; data={}
        if domain=='light':
            dim,temp,fade=self.z._capabilities(eid)
            if on and dim and brightness is not None: data['brightness_pct']=brightness
            if on and temp and kelvin is not None: data['color_temp_kelvin']=int(clamp(kelvin,s.attributes.get('min_color_temp_kelvin') or 1800,s.attributes.get('max_color_temp_kelvin') or 10000))
            if on and rgb and set(s.attributes.get('supported_color_modes',[])) & {'rgb','rgbw','rgbww','hs','xy'}:
                data['rgb_color']=[int(rgb[i:i+2],16) for i in (1,3,5)]
                data.pop('color_temp_kelvin',None)
            if fade: data['transition']=transition
            if attrs: data.update(attrs)
        context=Context(); self.contexts.append(context.id)
        await self.h.services.async_call(domain,'turn_on' if on else 'turn_off',{'entity_id':eid,**data},blocking=True,context=context)

    async def apply(self,r,on,b=None,k=None,transition=0,*,only=None,keep_power=False):
        targets=self.targets(r)
        if only is not None: targets=[eid for eid in targets if eid in only]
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
        reason=('another_behavior_active' if self.active else 'startup_state_unknown' if self.z._needs_adopt else 'manual_override' if time.monotonic()<self.z._manual_until else 'lights_already_on_or_unavailable' if r['only_if_off'] and not supply_off and any(not (s:=self.h.states.get(eid)) or s.state!='off' for eid in self.z._lights) else 'no_dimmable_light' if not supply_off and not any(self.z._capabilities(eid)[0] for eid in self.z._lights) else None)
        if reason:
            self.z._record('behavior_wakeup_skipped',rule=r['name'],reason=reason); return
        self.begin(r); self.task=self.h.async_create_task(self.run_wake(r,alarm))

    async def run_wake(self,r,alarm):
        start=alarm-timedelta(minutes=r['duration_minutes'])
        try:
            if self.z._relay_outputs and not await self.z._ensure_power(self.z._generation):
                raise RuntimeError('Supply relay not ready for wake-up')
            if not any(self.z._capabilities(eid)[0] for eid in self.z._lights):
                raise RuntimeError('No available dimmable light')
            while self.active==r:
                now=datetime.now(timezone.utc); remaining=(alarm-now).total_seconds()
                b,k=sunrise_values(sunrise_progress(now,start,alarm,r['curve']),r['start_brightness'],r['end_brightness'],r['start_kelvin'],r['end_kelvin'])
                for eid in self.z._lights:
                    if not self.z._capabilities(eid)[0]: continue
                    lb,lk=scaled_profile(b,k,self.z._settings.get('per_light',{}).get(eid,{}))
                    await self.send(eid,True,lb,lk if r['change_color_temp'] else None,min(5,max(0,remaining)))
                self.z._desired_on=True; self.z._brightness_pct=b; self.z._kelvin=k; self.publish()
                if remaining<=0: self.z._record('behavior_wakeup_completed',rule=r['name']); break
                await asyncio.sleep(min(r['step_seconds'],remaining))
        except asyncio.CancelledError: raise
        except Exception as exc: self.z._record('behavior_failed',rule=r['name'],error=str(exc))
        finally:
            if self.active==r and self.task is asyncio.current_task(): self.active=None; self.task=None; self.publish()
