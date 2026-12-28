"""Arbitrate scene requests independently for each managed light. Never replay actions at startup."""
import asyncio
from dataclasses import dataclass
import logging
from time import monotonic

from homeassistant.core import callback
from homeassistant.helpers.event import async_call_later, async_track_state_change_event

from .const import DOMAIN
from .runtime import journal
from .scene_plan import plan, send, snapshot

_LOGGER = logging.getLogger(__name__)


def runtime(hass, entry_id):
    return hass.data.get(DOMAIN, {}).get('scene_runtime', {}).get(entry_id)


@dataclass
class Session:
    scene: dict
    targets: dict
    order: int
    automatic: bool
    override: bool
    timer: object = None

    @property
    def rank(self):
        return (self.override, self.scene.get('priority',50) if not self.override else 0, self.order)


class SceneRuntime:
    def __init__(self, hass, entry):
        self.hass, self.entry = hass, entry
        self.unsubscribe = None
        self.runs = {}
        self.winners = {}
        self.owned = {}
        self.listeners = set()
        self.source_states = {}
        self.recent = []
        self.scenes = {}
        self.run_id = 0
        self.initialized = False
        self.pending_restore = set()
        self.restoring = False

    def configure(self):
        if self.unsubscribe:
            self.unsubscribe()
            self.unsubscribe = None
        previous_scenes = self.scenes
        rows = self.entry.options.get('room_scenes', self.entry.data.get('room_scenes', []))
        self.scenes = {s['id']: s for s in rows if 'targets' in s}
        self.pending_restore.intersection_update(self.scenes)
        changed = False
        for sid, run in self.runs.items():
            priority = self.scenes.get(sid, {}).get('priority', 50)
            if sid in self.scenes and priority != run.scene.get('priority', 50):
                run.scene = dict(run.scene, priority=priority)
                changed = True
        if changed:
            self.reconcile(self.runs.copy(), 'reordered')
        sources = {s['source'] for s in self.scenes.values() if s.get('source')}
        snapshot = {eid: getattr(self.hass.states.get(eid), 'state', None) for eid in sources}
        self.source_states = {
            eid: self.source_states.get(eid) if state in (None, 'unknown', 'unavailable') else state
            for eid, state in snapshot.items()
        }
        if sources:
            self.unsubscribe = async_track_state_change_event(self.hass, list(sources), self.changed)
        history = journal(self.hass, self.entry.entry_id)
        for sid, scene in self.scenes.items():
            source = scene.get('source')
            if not source or sid in self.runs:
                continue
            signature = [source, scene['match']]
            if not self.initialized:
                if (scene.get('source_mode') == 'restore' and scene['duration_mode'] == 'hold'
                        and history and history.resume_scenes.get(sid) == signature):
                    self.pending_restore.add(sid)
            elif scene.get('source_mode') in ('follow','restore'):
                prior = previous_scenes.get(sid, {})
                if any(prior.get(k) != scene.get(k) for k in ('source','match','source_mode')):
                    self.pending_restore.add(sid)
        self.initialized = True
        self._restore_ready()

    def _restore_ready(self):
        # Higher-priority requests first so a lower-priority scene cannot flash.
        for sid in sorted(self.pending_restore, key=lambda k: (-self.scenes.get(k, {}).get('priority', 50), k)):
            scene = self.scenes.get(sid)
            if not scene or not scene.get('source') or scene.get('source_mode') == 'edge':
                self.pending_restore.remove(sid)
                continue
            current = getattr(self.hass.states.get(scene['source']), 'state', None)
            if current in (None, 'unknown', 'unavailable'):
                continue
            self.pending_restore.remove(sid)
            if current == scene['match'] and sid not in self.runs:
                self.restoring = True
                try:
                    self.start(sid,'source')
                except ValueError as exc:
                    _LOGGER.warning('Scene restore skipped: %s', exc)
                finally:
                    self.restoring = False
        self._remember()
        self.notify()

    def _remember(self):
        history = journal(self.hass, self.entry.entry_id)
        if history:
            history.remember_scenes({
                sid: [s['source'], s['match']] for sid,s in self.scenes.items()
                if s.get('source_mode') == 'restore' and s['duration_mode']=='hold'
                and (sid in self.pending_restore or sid in self.runs and self.runs[sid].automatic)
            })

    def notify(self):
        for listener in tuple(self.listeners):
            listener()

    @callback
    def changed(self, event):
        eid = event.data['entity_id']
        value = getattr(event.data.get('new_state'), 'state', None)
        if eid not in self.source_states:
            return
        if value in (None,'unknown','unavailable'):
            # Retain the last confirmed state. An outage is not an OFF edge.
            return
        previous = self.source_states.get(eid)
        self.source_states[eid] = value
        if previous == value:
            if self.pending_restore:
                self._restore_ready()
            # A waiting request may have lost its blocker during the outage.
            if any(run.automatic and run.scene.get('source') == eid
                   and sid not in self.winners.values() for sid, run in self.runs.items()):
                self.reconcile(self.runs.copy(), 'source_recovered')
            return
        if previous in (None, 'unknown', 'unavailable'):
            self._restore_ready()
            # Establish a baseline after startup without replaying hooks.
            return
        self.pending_restore.difference_update([
            sid for sid in self.pending_restore if self.scenes[sid].get('source') == eid
        ])
        for sid,run in list(self.runs.items()):
            if run.scene.get('source')==eid and run.scene['match']!=value:
                self.stop('source',sid)
        for s in self.scenes.values():
            if s.get('source')==eid and s['match']==value:
                try:
                    self.start(s['id'],'source')
                except ValueError as exc:
                    _LOGGER.warning('Scene trigger skipped: %s', exc)
                break

    def zones(self):
        return {z._settings['key']:z for z in self.hass.data[DOMAIN].get(self.entry.entry_id,[])}

    @property
    def active_ids(self):
        return sorted(set(self.winners.values()),key=lambda sid:self.runs[sid].rank,reverse=True)

    @property
    def active(self):
        return self.scenes[self.active_ids[0]] if self.winners else None

    def targets(self,scene):
        scope = scene.get('scope','custom')
        if scope=='custom':
            return scene['targets']
        from .panel_api import _zone_entity_area
        selected = set(scope) if isinstance(scope, list) else {scope}
        return {key: scene['targets'].get(key, scene['default']) for key in self.zones()
                if scope == 'all' or 'light:' + key in selected
                or 'area:' + (_zone_entity_area(self.hass, self.entry.entry_id, key) or '') in selected}

    def prepare(self, scene):
        zones, plans, rows, skipped = self.zones(), {}, [], []
        for key, target in self.targets(scene).items():
            z = zones.get(key)
            if (not z or not z.management_enabled or z._behaviors.active or z._wake_test.running
                    or scene.get('source') in [*z._lights,*z._relay_outputs]):
                skipped.append(key)
                continue
            outputs, info = plan(z,target)
            if outputs:
                plans[z] = target
                rows.extend(info)
            else:
                skipped.append(key)
        return plans, dict(rows=rows, skipped=skipped, missing=[])

    def conflicts(self,scene,plans):
        rank = (False,scene.get('priority',50),self.run_id+1)
        result = {}
        for z in plans:
            sid = self.winners.get(z)
            if sid and sid!=scene['id'] and self.runs[sid].rank>rank:
                run = self.runs[sid]
                result[f"{run.order}:{z._settings['key']}"] = dict(
                    light=z._settings['name'],scene=run.scene['name'],
                    priority=run.scene.get('priority',50),override=run.override)
        return result

    def status(self, sid):
        if sid in self.winners.values():
            return 'active'
        if sid in self.runs or sid in self.pending_restore:
            return 'waiting'
        return 'idle'

    def command(self, sid, action):
        # The target is always a single native scene on this controller.
        if sid not in self.scenes or runtime(self.hass, self.entry.entry_id) is not self:
            raise ValueError('Scene no longer exists')
        requested = self.status(sid) != 'idle'
        if action == 'deactivate' or (action == 'toggle' and requested):
            self.stop('ha_scene', sid)
        elif action in ('activate', 'toggle'):
            if not requested:
                self.start(sid, 'ha_scene')
        else:
            raise ValueError('Unknown scene action')

    def start(self,sid,reason,*,override=False,available_only=False):
        scene = self.scenes.get(sid)
        if not scene:
            raise ValueError('Scene no longer exists')
        plans,result = self.prepare(scene)
        if not plans:
            raise ValueError('No eligible scene targets')
        blocked = self.conflicts(scene,plans)
        if not override and len(blocked)==len(plans) and reason!='source':
            raise ValueError('Higher priority scene: '+', '.join(sorted({b['scene'] for b in blocked.values()})))
        if available_only:
            plans = {z:target for z,target in plans.items() if not self.conflicts(scene,[z])}
            result['rows'] = [row for row in result['rows'] if any(
                row['entity'] in z._lights or row['entity'] in z._relay_outputs for z in plans)]
            result['skipped'].extend(b['light'] for b in blocked.values())
        if override and scene['duration_mode']=='once':
            scene = dict(scene,duration_mode='hold')
        if sid in self.active_ids and not override and not available_only and scene['duration_mode']!='once':
            return result
        now = monotonic()
        self.recent = [t for t in self.recent if now-t<5]
        if len(self.recent)>=8:
            raise ValueError('Repeated scene changes blocked')
        self.recent.append(now)
        previous = self.runs.copy()
        self.run_id += 1
        self.runs[sid] = Session(scene,plans,self.run_id,reason=='source',override)
        self.reconcile(previous,reason)
        return result

    def _arm(self,sid,run):
        mode = run.scene['duration_mode']
        if mode=='timer' and not run.timer:
            @callback
            def expire(_):
                if self.runs.get(sid) is run:
                    self.stop('timer',sid)
            run.timer = async_call_later(self.hass,run.scene['seconds'],expire)
        elif mode=='once':
            tasks = [z._active_task for z,owner in self.winners.items() if owner==sid and z._active_task]
            self.hass.async_create_task(self.complete(sid,run,tasks))

    async def complete(self,sid,run,tasks):
        await asyncio.gather(*tasks,return_exceptions=True)
        if self.runs.get(sid) is run:
            self.stop('applied',sid)

    def interrupt(self,zone,reason):
        sid = self.winners.get(zone)
        if not sid:
            return False
        if reason in ('schedule','motion','motion_timeout') and self.runs[sid].scene['duration_mode'] in ('hold','timer'):
            return True
        self.stop(reason,sid,exclude={zone})
        return False

    def stop(self,reason,sid=None,*,exclude=()):
        if sid is None:
            self.pending_restore.clear()
        else:
            self.pending_restore.discard(sid)
        previous = self.runs.copy()
        if sid is None:
            self.runs.clear()
        elif not self.runs.pop(sid,None):
            self._remember()
            self.notify()
            return
        self.reconcile(previous,reason,exclude)

    def reconcile(self,previous,reason,exclude=()):
        """Resolve the whole change before sending commands. Never flash the snapshot between scenes."""
        old = self.winners
        winners = {}
        for sid,run in sorted(self.runs.items(),key=lambda item:item[1].rank):
            for z in exclude:
                run.targets.pop(z,None)
            if not run.targets:
                self.runs.pop(sid)
                continue
            if run.automatic and sid in previous and sid not in old.values():
                state = getattr(self.hass.states.get(run.scene['source']),'state',None)
                if state in (None,'unknown','unavailable'):
                    continue
                if state!=run.scene['match']:
                    self.runs.pop(sid)
                    continue
            for z in run.targets:
                if z.management_enabled and not z._behaviors.active and not z._wake_test.running:
                    winners[z] = sid
        self.winners = winners
        active,prior = set(winners.values()),set(old.values())
        for sid,run in previous.items():
            if sid not in active and run.scene['duration_mode']=='once' and self.runs.get(sid) is run:
                self.runs.pop(sid,None)
            if self.runs.get(sid) is not run and run.timer:
                run.timer()
        for z in old.keys() | winners.keys():
            before,after = old.get(z),winners.get(z)
            if before==after and self.runs[after] is previous[before]:
                continue
            gen,saved = self.owned.pop(z,(z._generation,{}))
            z._scene_owner = None
            if z in exclude or not z.management_enabled or z._behaviors.active or z._wake_test.running:
                continue
            if after:
                outputs,_ = plan(z,self.runs[after].targets[z])
                for eid in outputs:
                    if eid not in saved:
                        saved[eid] = snapshot(z,eid)
                send(z,outputs)
                self.owned[z] = (z._generation,saved)
                z._scene_owner = self
            elif gen==z._generation:
                self.finish(z,previous[before],saved)
            z._publish_runtime_status()
        for sid in prior-active:
            self.publish(previous[sid].scene,'ended','overridden' if sid in self.runs else reason)
        for sid in active:
            if sid not in prior or self.runs[sid] is not previous.get(sid):
                self._arm(sid,self.runs[sid])
            if sid not in prior:
                self.publish(self.runs[sid].scene,'started','resumed' if sid in previous else reason)
        self._remember()
        self.notify()

    def finish(self,z,run,saved):
        finish = run.scene['finish']
        if finish=='release' or run.scene['duration_mode']=='once':
            return
        if finish=='restore':
            outputs = {eid:v for eid,v in saved.items() if v}
        else:
            target = dict(run.targets[z],mode=finish,outputs={})
            outputs = {eid:v for eid,v in plan(z,target)[0].items() if eid in saved}
        send(z,outputs)

    def publish(self, scene, phase, reason):
        if self.restoring:
            return
        self.hass.bus.async_fire('lightlayer_scene_changed',
            dict(entry_id=self.entry.entry_id,scene_id=scene['id'],name=scene['name'],phase=phase,reason=reason))
        hook = scene.get('on_start' if phase=='started' else 'on_end')
        if hook and self.hass.states.is_state(hook,'on'):
            self.hass.async_create_task(self.hass.services.async_call('automation','trigger',
                {'entity_id':hook,'skip_condition':False},blocking=False))

    def close(self):
        if self.unsubscribe:
            self.unsubscribe()
        for run in self.runs.values():
            if run.timer:
                run.timer()
        for z in self.owned:
            z._scene_owner = None
        self.owned.clear()
        self.winners.clear()
        self.runs.clear()
        self.listeners.clear()
        self.hass.data[DOMAIN]['scene_runtime'].pop(self.entry.entry_id,None)
