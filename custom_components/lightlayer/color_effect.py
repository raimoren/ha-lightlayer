"""One bounded color animation per managed light, targeting one assigned bulb."""
import asyncio
import time

from .light_capabilities import COLOR_MODES_RGB, reported_modes, describe_light


def native_pair(state):
    """Only use a loop that advertises a matching stop option."""
    effects = state.attributes.get('effect_list')
    if not describe_light(state)['effects'] or not isinstance(effects,(list,tuple)):
        return None
    names = {v.casefold().replace(' ','').replace('_',''):v for v in effects if isinstance(v,str)}
    stop = names.get('none') or names.get('off')
    if stop and 'colorloop' in names:
        return names['colorloop'],stop
    return None


class ColorEffect:
    def __init__(self, zone):
        self.zone = zone
        self.task = None
        self.target = None
        self.native = None
        self.last_start = float('-inf')
        self.reason = None

    def stop(self, reason):
        if self.task and not self.task.done() and not self.reason:
            self.reason = reason
            self.task.cancel()

    def changed(self, eid, before, after):
        if eid != self.target or self.reason:
            return
        if not after or after.state != 'on':
            self.stop('off')
            return
        if not before:
            return
        # Some integrations publish the native loop acknowledgement without
        # propagating HA context. A real user service call is handled separately.
        if (self.native and after.attributes.get('effect') == self.native[0]
                and before.attributes.get('effect') != self.native[0]):
            return
        fields = ['brightness','effect']
        if not self.native:
            fields += ['hs_color','rgb_color','xy_color','color_temp_kelvin']
        if any(before.attributes.get(k)!=after.attributes.get(k) for k in fields):
            self.stop('manual')

    def start(self, action):
        z = self.zone
        eid = action['effect_target']
        if eid not in z._lights or not z.management_enabled:
            return 'unassigned'
        state = z.hass.states.get(eid)
        if not state or state.state != 'on':
            return 'not_on'
        if not reported_modes(state).intersection(COLOR_MODES_RGB) or not z._capabilities(eid)[0]:
            return 'unsupported_color'
        if (self.task or z._sleep_active or z._wake_test.running or z._behaviors.active
                or z._behaviors.restoring or z._hold_dim or (z._active_task and not z._active_task.done())
                or (z._output_repair_task and not z._output_repair_task.done())):
            return 'busy'
        if time.monotonic()-self.last_start < 2:
            return 'rate_limited'
        if str(state.attributes.get('effect') or 'none').casefold() not in ('off','none'):
            return 'existing_effect'
        self.last_start = time.monotonic()
        self.target = eid
        self.native = native_pair(state) if action['palette']=='rainbow' else None
        self.reason = None
        z._output_intents.pop(eid,None)
        self.task = z.hass.async_create_task(self.run(action,z._generation,state))
        self.task.add_done_callback(self.finished)
        return None

    def finished(self, task):
        if self.task is task:
            self.task = self.target = self.native = None
        if not task.cancelled() and task.exception():
            self.zone._record('color_effect_failed',reason=type(task.exception()).__name__)

    async def run(self, action, generation, initial):
        z, eid = self.zone, self.target
        deadline = time.monotonic()+action['duration_seconds']
        step = 0

        def owns():
            return (not self.reason and z._generation==generation and z.management_enabled
                    and not z._behaviors.active and not z._wake_test.running and not z._sleep_active
                    and z.hass.states.is_state(eid,'on'))

        async def send(**attrs):
            async with asyncio.timeout(5):
                await z._service(eid,'turn_on',**attrs)

        try:
            while owns() and time.monotonic()<deadline:
                attrs = {'brightness_pct':action['brightness_pct']}
                if self.native:
                    attrs['effect'] = self.native[0]
                else:
                    hue = (step*30)%360 if action['palette']=='rainbow' else (160,185,210,240,265,240,210,185)[step%8]
                    attrs['hs_color'] = [hue,80]
                    if z._capabilities(eid)[2]:
                        attrs['transition'] = 1.8
                async with asyncio.timeout(max(0,deadline-time.monotonic())):
                    await send(**attrs)
                step += 1
                remaining = deadline-time.monotonic()
                await asyncio.sleep(max(0,remaining if self.native else min(2,remaining)))
        finally:
            # Never turn an externally switched-off bulb back on. A replacement
            # command owns its own brightness and color, including during unload.
            current = z.hass.states.get(eid)
            restore = {}
            if self.native and current and current.state=='on' and self.reason!='off':
                if current.attributes.get('effect') in (None,self.native[0],self.native[1]):
                    restore['effect'] = self.native[1]
            if owns() and time.monotonic()>=deadline:
                old = initial.attributes
                if old.get('brightness'):
                    restore['brightness'] = old['brightness']
                for key in ('color_temp_kelvin','hs_color','rgb_color','xy_color'):
                    if old.get(key) is not None:
                        restore[key] = old[key]
                        break
                if not any(k in restore for k in ('color_temp_kelvin','hs_color','rgb_color','xy_color')) and z._capabilities(eid)[1]:
                    restore.update(z._on_payload(current,z._settings.get('per_light',{}).get(eid,{}),
                                                False,True,generation,eid)[1])
            if restore:
                await send(**restore)
