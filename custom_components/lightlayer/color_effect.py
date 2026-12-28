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
        if self.starting_off and before.state=='off' and after.state=='on':
            brightness = after.attributes.get('brightness')
            if brightness is None or (isinstance(brightness,(float,int)) and abs(brightness-self.start_brightness)<=2):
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
        if not state or state.state not in ('on','off'):
            return 'unavailable'
        if state.state == 'off' and action.get('start_mode','turn_on') == 'only_on':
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
        # A native loop may not report its last color or may reset it on stop.
        use_native = action['palette']=='rainbow' and action.get('finish_mode')!='keep'
        self.native = native_pair(state) if use_native else None
        self.starting_off = state.state == 'off'
        self.start_brightness = round(action['brightness_pct']*255/100)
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

    def _restore_values(self, initial, current, generation):
        z, eid = self.zone, self.target
        old = initial.attributes
        attrs = {}
        if old.get('brightness'):
            attrs['brightness'] = old['brightness']
        # HA also exposes derived color representations. Prefer the actual mode.
        preferred = {'color_temp':'color_temp_kelvin','hs':'hs_color','xy':'xy_color',
                     'rgb':'rgb_color','rgbw':'rgbw_color','rgbww':'rgbww_color'}.get(old.get('color_mode'))
        for key in (preferred,'color_temp_kelvin','hs_color','rgb_color','xy_color'):
            if key and old.get(key) is not None:
                attrs[key] = old[key]
                break
        else:
            if z._capabilities(eid)[1]:
                tuning = z._settings.get('per_light',{}).get(eid,{})
                attrs.update(z._on_payload(current,tuning,False,True,generation,eid)[1])
        return attrs

    async def run(self, action, generation, initial):
        z, eid = self.zone, self.target
        finish = action.get('finish_mode','restore')
        deadline = time.monotonic()+action['duration_seconds']
        step = 0
        started = False
        completed = False

        def owns():
            return (not self.reason and z._generation==generation and z.management_enabled
                    and not z._behaviors.active and not z._behaviors.restoring
                    and not z._wake_test.running and not z._sleep_active)

        async def send(operation, **attrs):
            async with asyncio.timeout(5):
                await z._service(eid,operation,**attrs)

        try:
            while owns() and time.monotonic()<deadline:
                # Only the first frame may power up the selected bulb. Never
                # wake a whole zone or retry ON after an external OFF.
                expected = initial.state if not step else 'on'
                if not z.hass.states.is_state(eid,expected):
                    return
                attrs = {'brightness_pct':action['brightness_pct']}
                if self.native:
                    attrs['effect'] = self.native[0]
                else:
                    hue = (step*30)%360 if action['palette']=='rainbow' else (160,185,210,240,265,240,210,185)[step%8]
                    attrs['hs_color'] = [hue,80]
                    if z._capabilities(eid)[2] and expected=='on':
                        attrs['transition'] = 1.8
                started = True
                async with asyncio.timeout(max(0,deadline-time.monotonic())):
                    await send('turn_on',**attrs)
                step += 1
                if step==1 and initial.state=='off':
                    # A slow state report must not cause another ON or abandon
                    # the pending restore. OFF and manual commands cancel this wait.
                    while owns() and z.hass.states.is_state(eid,'off') and time.monotonic()<deadline:
                        await asyncio.sleep(min(0.2,max(0,deadline-time.monotonic())))
                remaining = deadline-time.monotonic()
                await asyncio.sleep(max(0,remaining if self.native else min(2,remaining)))
            completed = step>0 and owns() and time.monotonic()>=deadline
        finally:
            current = z.hass.states.get(eid)
            if started and current and current.state=='on' and self.reason!='off':
                # Cancellation may stop our native loop, never restore old values.
                stop = {}
                if self.native and current.attributes.get('effect') in (None,*self.native):
                    stop['effect'] = self.native[1]
                if completed and owns():
                    if finish=='off' or (finish=='restore' and initial.state=='off'):
                        await send('turn_off')
                    elif finish=='profile':
                        profile = z._schedule_values()
                        values = (profile.brightness, profile.kelvin if z._settings.get('set_color_temperature') else None, profile.rgb)
                        await send('turn_on',**stop,**z._scheme_payload(eid,current,values))
                    elif finish=='restore':
                        await send('turn_on',**stop,**self._restore_values(initial,current,generation))
                    if owns():
                        z._sync_from_targets()
                        z._publish_runtime_status()
                elif stop:
                    await send('turn_on',**stop)
