"""Independent, validated wake-up and conditional behaviors for a zone."""
from copy import deepcopy
import re
from uuid import uuid4
from .alert import water_is_low
from .const import DEFAULTS


MOTION_FIELDS = ('motion_entity', 'motion_mode', 'motion_timeout', 'motion_on_brightness',
                 'motion_on_transition', 'lux_entity', 'lux_threshold', 'manual_hold_minutes',
                 'motion_resume', 'lux_fallback', 'lux_max_age', 'motion_adaptive', 'motion_on_limit', 'motion_max_timeout')


def migrate_behaviors(zone):
    z = deepcopy(zone)
    if 'behaviors' not in z:
        out = []
        if z.get('wakeup_alarm_entity'):
            out.append({'id':'legacy_wakeup','name':'Wake-up sunrise','type':'wake_up','enabled':True,
                        'trigger':'timestamp','entity_id':z['wakeup_alarm_entity'],
                        'cancel_event':z.get('wakeup_alarm_event',''),'state':'on','event_type':'',
                        **{k.removeprefix('wakeup_'):z.get(k,v) for k,v in DEFAULTS.items() if k.startswith('wakeup_') and k not in ('wakeup_alarm_entity','wakeup_alarm_event')}})
        if z.get('alert_sensor_entity') and z.get('alert_light_entity'):
            out.append({'id':'legacy_alert','name':'Sensor alert','type':'while','enabled':True,
                        'entity_id':z['alert_sensor_entity'],'target':z['alert_light_entity'],'change_color_temp':True,'color_mode':'temperature','rgb_color':'#ffb060','fade_seconds':5,'condition_mode':'all','conditions':[],
                        **{k.removeprefix('alert_'):z.get(k,v) for k,v in DEFAULTS.items() if k.startswith('alert_') and k not in ('alert_sensor_entity','alert_light_entity')}})
        z['behaviors'] = out
    if isinstance(z['behaviors'], list):
        if z.get('motion_entity') and not any(isinstance(r, dict) and r.get('type') == 'motion' for r in z['behaviors']):
            z['behaviors'].append({'id':'legacy_motion','type':'motion','name':'Motion & Presence','enabled':True,
                                   **{k:z.get(k,DEFAULTS[k]) for k in MOTION_FIELDS}})
        # Clear legacy triggers even when an existing canonical motion rule is disabled.
        z['motion_entity'] = z['lux_entity'] = ''
    for k in ('wakeup_alarm_entity','wakeup_alarm_event','alert_sensor_entity','alert_light_entity'):
        z[k] = ''
    return z


def normalize_behaviors(items, zone):
    if not isinstance(items,list) or len(items)>41: raise ValueError('At most 40 Wake up / While rules plus one occupancy behavior')
    result=[]; ids=set()
    for r in items:
        if not isinstance(r,dict): raise ValueError('Invalid behavior')
        rid=r.get('id') or 'b_'+uuid4().hex[:12]
        if not isinstance(rid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,60}',rid) or rid in ids: raise ValueError('Invalid or duplicate behavior ID')
        ids.add(rid)
        kind=r.get('type'); name=r.get('name','')
        if kind not in ('wake_up','while','motion') or not isinstance(name,str) or not name.strip() or len(name)>90: raise ValueError('Invalid behavior type or name')
        enabled=r.get('enabled',True)
        if type(enabled) is not bool: raise ValueError('Invalid enabled flag')
        b={'id':rid,'type':kind,'name':name.strip(),'enabled':enabled}
        if type(r.get('expose_switch', False)) is not bool:
            raise ValueError('Invalid behavior switch flag')
        if r.get('expose_switch'):
            b['expose_switch'] = True
        if 'priority' in r:
            if type(r['priority']) is not int or not 1 <= r['priority'] <= 100:
                raise ValueError('Behavior priority must be an integer between 1 and 100')
            b['priority'] = r['priority']
        def choice(k, default, choices):
            v=r.get(k,default)
            if v not in choices: raise ValueError(f'{name}: invalid {k}')
            b[k]=v
        def number(k,default,lo,hi):
            v=r.get(k,default)
            if isinstance(v,bool) or not isinstance(v,(int,float)) or not lo<=v<=hi: raise ValueError(f'{name}: {k} must be {lo}–{hi}')
            b[k]=v
        def flag(k,default):
            v=r.get(k,default)
            if type(v) is not bool: raise ValueError(f'{name}: invalid {k}')
            b[k]=v
        def entity(k,required=False,domains=None):
            v=r.get(k,'')
            if not isinstance(v,str) or (v and (not re.fullmatch(r'[a-z_]+\.[a-z0-9_]+',v) or domains and v.split('.')[0] not in domains)) or (required and enabled and not v): raise ValueError(f'{name}: select {k}')
            b[k]=v
        if kind=='motion':
            if any(x['type']=='motion' for x in result): raise ValueError('Only one Motion & Presence behavior per zone')
            entity('motion_entity',True,('binary_sensor',)); entity('lux_entity',False,('sensor',))
            extra = r.get('motion_additional', [])
            if (not isinstance(extra, list) or len(extra) > 31
                    or any(not isinstance(e, str) or not re.fullmatch(r'binary_sensor\.[a-z0-9_]+', e) for e in extra)
                    or len(set(extra)) != len(extra) or b['motion_entity'] in extra
                    or (extra and not b['motion_entity'])):
                raise ValueError(f'{name}: select up to 32 distinct presence sensors')
            if extra:
                b['motion_additional'] = list(extra)
                choice('motion_match', 'any', ('any', 'all', 'minimum'))
                if b['motion_match'] == 'minimum':
                    number('motion_minimum', 1, 1, len(extra)+1)
                    if type(b['motion_minimum']) is not int:
                        raise ValueError(f'{name}: use a whole number of sensors')
            choice('motion_mode','standard',('standard','presence'))
            number('motion_timeout',120,0,7200); number('motion_on_brightness',0,0,100)
            number('motion_on_transition',-1,-1,60)
            from .rule_conditions import threshold_entity
            if threshold_entity(r.get('lux_threshold')):
                b['lux_threshold'] = r['lux_threshold']
            else:
                number('lux_threshold',40,0,100000)
            number('manual_hold_minutes',15,0,1440)
            choice('motion_resume','recheck',('recheck','next','off','manual'))
            choice('lux_fallback','ignore',('ignore','block','recent','schedule'))
            number('lux_max_age',10,1,1440)
            flag('motion_adaptive',False)
            number('motion_max_timeout',600,0,7200)
            number('motion_on_limit',0,0,1440)
            if b['motion_adaptive'] and b['motion_max_timeout'] < b['motion_timeout']:
                raise ValueError('Adaptive maximum vacancy delay must be at least the base delay')
        elif kind=='wake_up':
            choice('trigger','timestamp',('timestamp','sunrise','sunset','state','event'))
            entity('entity_id',b['trigger'] not in ('sunrise','sunset'),('event',) if b['trigger']=='event' else None)
            entity('cancel_event',False,('event',))
            choice('state','on',('on','off'))
            event_type=r.get('event_type','')
            if not isinstance(event_type,str) or len(event_type)>120: raise ValueError('Invalid event type')
            b['event_type']=event_type
            number('duration_minutes',30,1,180); number('step_seconds',10,5,180)
            choice('wake_target','fixed',('fixed','profile'))
            # Missing fields keep the previous immediate handoff to normal control.
            choice('hold_mode','resume',('resume','timed','until_action'))
            number('hold_minutes',20,1,1440)
            choice('after_hold','profile',('off','profile'))
            number('start_brightness',1,1,100); number('end_brightness',100,1,100)
            number('start_kelvin',1800,1800,10000); number('end_kelvin',4000,1800,10000)
            choice('curve','ease_in',('ease_in','linear')); flag('only_if_off',True); flag('change_color_temp',True)
            # Always use software steps: long native transitions cannot reliably be interrupted.
            b['strategy']='stepped'
            if enabled and not zone.get('lights'): raise ValueError(f'{name}: Wake up needs a light output')
        else:
            entity('entity_id',True); entity('target',False,('light','switch'))
            choice('condition','on',('on','off','equals','below','above'))
            v=r.get('empty_value','empty')
            if not isinstance(v,str) or len(v)>120: raise ValueError('Invalid matching state')
            b['empty_value']=v
            number('threshold',10,-99999,99999);number('hysteresis',2,0,99999)
            choice('effect','blink',('on','off','blink','breathe','fade_in','fade_out'))
            choice('switch_behavior','dismiss_and_control',('dismiss_and_control','dismiss_only'))
            number('on_seconds',.6,.1,60);number('off_seconds',1.4,.1,60)
            number('brightness',35,1,100);number('kelvin',2200,1800,10000)
            number('fade_seconds',5,0,3600);flag('restore',True);flag('change_color_temp',True)
            choice('color_mode','temperature' if b['change_color_temp'] else 'none',('none','temperature','rgb'))
            rgb=r.get('rgb_color','#ffb060')
            if not isinstance(rgb,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',rgb): raise ValueError('Invalid RGB color')
            b['rgb_color']=rgb
            if enabled and b['effect'] in ('blink','breathe') and (b['target'].startswith('switch.') or not b['target'] and not zone.get('lights')): raise ValueError(f'{name}: repeating effects require a light, not a relay')
            choice('condition_mode','all',('all','any'))
            extras=r.get('conditions',[])
            if not isinstance(extras,list) or len(extras)>10: raise ValueError('At most 10 additional conditions')
            b['conditions']=[]
            for c in extras:
                if not isinstance(c,dict): raise ValueError('Invalid additional condition')
                eid=c.get('entity_id',''); mode=c.get('condition','on'); val=c.get('empty_value',''); threshold=c.get('threshold',10); hysteresis=c.get('hysteresis',2)
                if not isinstance(eid,str) or not re.fullmatch(r'[a-z_]+\.[a-z0-9_]+',eid) or mode not in ('on','off','equals','below','above') or not isinstance(val,str) or len(val)>120: raise ValueError('Invalid additional condition entity or state')
                if isinstance(threshold,bool) or not isinstance(threshold,(int,float)) or not -99999<=threshold<=99999 or isinstance(hysteresis,bool) or not isinstance(hysteresis,(int,float)) or not 0<=hysteresis<=99999: raise ValueError('Invalid condition threshold')
                b['conditions'].append({'entity_id':eid,'condition':mode,'empty_value':val,'threshold':threshold,'hysteresis':hysteresis})
        if enabled:
            targets={b['target']} if b.get('target') else set(zone.get('lights',[])+zone.get('relay_outputs',[]))
            watched={b.get('motion_entity'),*b.get('motion_additional', []),b.get('lux_entity'),b.get('entity_id'),*[c['entity_id'] for c in b.get('conditions',[])]}
            if targets & watched: raise ValueError(f'{name}: a trigger cannot be its own output')
        result.append(b)
    if sum(r['type']!='motion' for r in result)>40: raise ValueError('At most 40 Wake up / While rules')
    return result


def extra_outputs(zone):
    return {r['target'] for r in zone.get('behaviors', []) if r.get('type')=='while' and r.get('target')}


def condition_matches(rule,state,was_true=False):
    mode=rule['condition']
    if mode=='above':
        try: return water_is_low(-float(state),mode='below',threshold=-rule['threshold'],hysteresis=rule['hysteresis'],was_low=was_true)
        except (ValueError,TypeError): return None
    return water_is_low(state,mode=mode,empty_value=rule['empty_value'],threshold=rule['threshold'],hysteresis=rule['hysteresis'],was_low=was_true)


def combine_conditions(values, mode='all'):
    if mode=='all':
        return False if False in values else None if None in values else True
    return True if True in values else None if None in values else False


def motion_runtime_settings(zone):
    """Materialize the optional occupancy behavior for the established motion engine.

    This is a runtime-only copy; canonical saved motion triggers stay cleared.
    Legacy direct callers retain their existing settings.
    """
    z = {**{k: DEFAULTS[k] for k in MOTION_FIELDS}, **zone}
    rule = next((r for r in z.get('behaviors', []) if r.get('type') == 'motion'), None)
    if rule:
        z.update({k:rule.get(k,DEFAULTS[k]) for k in MOTION_FIELDS})
        for key in ('motion_additional', 'motion_match', 'motion_minimum'):
            if key in rule:
                z[key] = rule[key]
        if not rule.get('enabled',True):
            z['motion_entity'] = z['lux_entity'] = ''
    return z
