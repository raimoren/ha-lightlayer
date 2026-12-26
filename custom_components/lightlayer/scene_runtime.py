"""One foreground scene per controller. Never replay actions at startup."""
import asyncio
import logging
from time import monotonic

from homeassistant.core import callback
from homeassistant.helpers.event import async_call_later, async_track_state_change_event

from .const import DOMAIN
from .scene_plan import plan, send, snapshot

_LOGGER = logging.getLogger(__name__)


def runtime(hass, entry_id):
    return hass.data.get(DOMAIN, {}).get('scene_runtime', {}).get(entry_id)


class SceneRuntime:
    def __init__(self, hass, entry):
        self.hass, self.entry = hass, entry
        self.active = self.cancel = self.unsubscribe = None
        self.owned = {}
        self.listeners = set()
        self.source_states = {}
        self.recent = []
        self.scenes = {}
        self.run_id = 0

    def configure(self):
        if self.unsubscribe:
            self.unsubscribe()
            self.unsubscribe = None
        rows = self.entry.options.get('room_scenes', self.entry.data.get('room_scenes', []))
        self.scenes = {s['id']: s for s in rows if s.get('targets')}
        sources = {s['source'] for s in self.scenes.values() if s.get('source')}
        self.source_states = {eid: getattr(self.hass.states.get(eid),'state',None) for eid in sources}
        if sources:
            self.unsubscribe = async_track_state_change_event(self.hass, list(sources), self.changed)
        self.notify()

    def notify(self):
        for listener in tuple(self.listeners):
            listener()

    @callback
    def changed(self, event):
        eid = event.data['entity_id']
        value = getattr(event.data.get('new_state'), 'state', None)
        if eid not in self.source_states or value in (None,'unknown','unavailable') or self.source_states.get(eid)==value:
            return
        self.source_states[eid] = value
        if self.active and self.active.get('source')==eid and self.active['match']!=value:
            self.stop('source')
        for s in self.scenes.values():
            if s.get('source')==eid and s['match']==value:
                try:
                    self.start(s['id'],'source')
                except ValueError as exc:
                    _LOGGER.warning('Scene trigger skipped: %s', exc)
                break

    def zones(self):
        return {z._settings['key']:z for z in self.hass.data[DOMAIN].get(self.entry.entry_id,[])}

    def prepare(self, scene):
        zones, plans, rows, skipped = self.zones(), {}, [], []
        for key, target in scene['targets'].items():
            z = zones.get(key)
            if not z or not z.management_enabled or z._behaviors.active or z._wake_test.running:
                skipped.append(key)
                continue
            outputs, info = plan(z,target)
            if outputs:
                plans[z] = outputs
                rows.extend(info)
            else:
                skipped.append(key)
        return plans, dict(rows=rows, skipped=skipped, missing=[])

    def start(self, sid, reason):
        scene = self.scenes.get(sid)
        if not scene:
            raise ValueError('Scene no longer exists')
        plans, result = self.prepare(scene)
        if not plans:
            raise ValueError('No eligible scene targets')
        if self.active and self.active['id']==sid and scene['duration_mode']!='once':
            return result
        now = monotonic()
        self.recent = [t for t in self.recent if now-t < 5]
        if len(self.recent)>=8:
            raise ValueError('Repeated scene changes blocked')
        self.recent.append(now)
        previous = self.owned.copy()
        if self.active:
            self.stop('replaced',exclude=plans)
        self.active = scene
        self.run_id += 1
        tasks = []
        for z, outputs in plans.items():
            prior = previous.get(z)
            saved = prior[1] if prior and prior[0]==z._generation else {}
            before = {eid:saved[eid] if eid in saved else snapshot(z,eid) for eid in outputs}
            send(z,outputs)
            self.owned[z] = (z._generation,before)
            z._scene_owner = self
            if z._active_task:
                tasks.append(z._active_task)
        self.publish(scene,'started',reason)
        if scene['duration_mode']=='timer':
            run_id = self.run_id
            @callback
            def expire(_):
                if self.run_id==run_id:
                    self.stop('timer')
            self.cancel = async_call_later(self.hass,scene['seconds'],expire)
        elif scene['duration_mode']=='once':
            self.hass.async_create_task(self.complete(self.run_id,tasks))
        return result

    async def complete(self, run_id, tasks):
        await asyncio.gather(*tasks,return_exceptions=True)
        if self.active and self.run_id==run_id:
            self.stop('applied', release=True)

    def interrupt(self, zone, reason):
        if zone not in self.owned:
            return False
        if reason in ('schedule','motion','motion_timeout') and self.active['duration_mode'] in ('hold','timer'):
            return True
        self.stop(reason, exclude={zone})
        return False

    def stop(self, reason, *, exclude=(), release=False):
        scene = self.active
        if not scene:
            return
        self.active = None
        if self.cancel:
            self.cancel()
            self.cancel = None
        owned, self.owned = self.owned, {}
        for z,(gen,before) in owned.items():
            z._scene_owner = None
            if z in exclude or gen!=z._generation or not z.management_enabled or z._behaviors.active or z._wake_test.running:
                continue
            finish = 'release' if release or scene['duration_mode']=='once' else scene['finish']
            if finish=='release':
                continue
            if finish=='restore':
                outputs = {eid:v for eid,v in before.items() if v}
            else:
                target = dict(scene['targets'][z._settings['key']],mode=finish,outputs={})
                outputs = {eid:v for eid,v in plan(z,target)[0].items() if eid in before}
            send(z,outputs)
        self.publish(scene,'ended',reason)

    def publish(self, scene, phase, reason):
        self.notify()
        self.hass.bus.async_fire('lightlayer_scene_changed',
            dict(entry_id=self.entry.entry_id,scene_id=scene['id'],name=scene['name'],phase=phase,reason=reason))
        hook = scene.get('on_start' if phase=='started' else 'on_end')
        if hook and self.hass.states.is_state(hook,'on'):
            self.hass.async_create_task(self.hass.services.async_call('automation','trigger',
                {'entity_id':hook,'skip_condition':False},blocking=False))

    def close(self):
        if self.unsubscribe:
            self.unsubscribe()
        if self.cancel:
            self.cancel()
        for z in self.owned:
            z._scene_owner = None
        self.owned.clear()
        self.active = None
        self.listeners.clear()
        self.hass.data[DOMAIN]['scene_runtime'].pop(self.entry.entry_id,None)
