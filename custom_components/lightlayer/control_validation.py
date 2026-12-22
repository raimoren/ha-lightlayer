"""Cross-reference checks shared by administrator edits and setup."""
from .const import DOMAIN
from .behaviors import extra_outputs
from .gesture_events import exposed_gestures
from .rules import validate_action_references, validate_action_cycles
from .discovery import gesture_source_key, source_identity


def validate_control_routes(data, channels, registry):
    schemes = {p['id'] for p in data.get('lighting_schemes', [])}
    outputs = {eid for z in channels for eid in (*z.get('lights', []), *z.get('relay_outputs', []), *extra_outputs(z))}
    modes = {}
    validate_action_cycles(channels)

    def reject_feedback(entity):
        if entity and entity.startswith(('event.', 'sensor.')):
            row = registry.async_get(entity)
            if getattr(row, 'platform', None) == DOMAIN:
                raise ValueError('LightLayer events and status cannot trigger their own integration')

    for zone in channels:
        validate_action_references(zone, schemes)
        for family, endpoint in exposed_gestures(zone).items():
            configured = {s.get('gesture_mode', 'auto') for s in zone['sources']
                          if s.get('expose_gestures') and gesture_source_key(s) == family}
            if len(configured) > 1:
                raise ValueError('Choose a single recognition mode for this physical control')
            for rule in zone.get('rules', []):
                trigger = rule.get('trigger', {})
                if not rule.get('enabled', True) or trigger.get('source') not in endpoint.signatures:
                    continue
                if (endpoint.mode, trigger.get('gesture')) in (('native', 'double_software'), ('software', 'double_native')):
                    raise ValueError('The double press rule conflicts with the control recognition mode')
            if modes.setdefault(family, endpoint.software) != endpoint.software:
                raise ValueError('Use the same double-press recognition for this control on all linked lights')
        for source in zone.get('sources', []):
            reject_feedback(source.get('entity_id'))
            if zone.get('standalone') and source.get('kind') == 'entity' and source.get('entity_id') in outputs:
                raise ValueError('A standalone control cannot watch a managed output')
        for behavior in zone.get('behaviors', []):
            reject_feedback(behavior.get('entity_id'))
            reject_feedback(behavior.get('cancel_event'))
            for condition in behavior.get('conditions', []):
                reject_feedback(condition.get('entity_id'))
        for rule in zone.get('rules', []):
            trigger = rule.get('trigger', {})
            entity = trigger.get('entity_id')
            reject_feedback(entity)
            if trigger.get('type') == 'input':
                entity = next((s.get('entity_id') for s in zone.get('sources', [])
                               if source_identity(s) == trigger.get('source')), None)
            if (entity and entity.startswith('select.') and any(a.get('type') == 'set_home_mode'
                    for a in (rule['action'], *rule.get('extra_actions', [])))
                    and getattr(registry.async_get(entity), 'platform', None) == DOMAIN):
                raise ValueError('Home mode cannot be triggered by its own selector')
    for rule in data.get('shared_behaviors', []):
        reject_feedback(rule.get('trigger', {}).get('entity_id'))
