"""Reviewed Tasmota switch mapping rollout, separate from hardware writes."""
from copy import deepcopy
from .discovery import source_identity, gesture_source_key
from .recipe_links import mapping_snapshot, normalize_links
from .switch_presets import recipe_content_key
from .tasmota_configure import eligibility


def compare_device_settings(preset, profile, live):
    """Distinguish a saved snapshot from recently verified live configuration."""
    if not profile or not profile.get('matches') or not profile.get('complete'):
        return 'unknown'
    same=profile.get('signature') in preset.get('modes',{}).get('tasmota_config',[])
    return ('match' if live else 'cached_match') if same else ('different' if live else 'cached_different')


def output_input_proposal(zone, preset, preset_id, sources, profile):
    """Offer a new learned input for a light using this device as a managed output.
    
    The caller verifies output ownership. Never change relay power or other input
    behavior; the new association is optional and not preselected.
    """
    if (zone.get('sources') or not profile or not profile.get('portable') or not eligibility(profile.get('settings',{}))['eligible']
            or not sources or len({gesture_source_key(s) for s in sources})!=1
            or preset.get('origin')!='learned'
            or (preset.get('kind')=='entity' and zone.get('entity_behavior')=='follow')):
        return None
    channel=eligibility(profile['settings'])['channel']
    if any(s['kind']=='tasmota_action' and s['subtype'] not in (f'toggle_l{channel}',f'double_l{channel}') for s in sources):
        return None
    if {source_identity(s) for s in sources} & {source_identity(s) for s in zone.get('sources',[])}:
        return None
    new=deepcopy(zone)
    learned=[{**deepcopy(s),'preferred_double':preset['gesture']} for s in sources]
    new.setdefault('sources',[]).extend(learned)
    group=gesture_source_key(sources[0])
    new['recipe_links']=normalize_links([*new.get('recipe_links',[]),
        {'group':group,'preset_id':preset_id,'revision':recipe_content_key(preset),'policy':'review',
         'baseline':mapping_snapshot(new['sources'],group)}],new['sources'])
    return new,{'added':[s.get('subtype') or s.get('entity_id') or s.get('event_type') for s in learned],
                'new_inputs':True,'input_updates':0,'rules':[],'recipe_links':1}


def migrate_state_input(zone, preset, preset_id, sources, legacy_entities, shared_sources, profile):
    """Replace one proven single-switch native state input after explicit review.

    Do not guess old relay outputs, multiple controls, follow-position behavior,
    custom recipe links, or shared/unsupported rule triggers. Do not copy actions
    or timing from another light. Never add a new default or double-click rule.
    """
    if (preset.get('kind')!='tasmota_action' or preset.get('origin')!='learned'
            or not profile or not profile.get('portable') or zone.get('entity_behavior')=='follow'
            or len(legacy_entities)!=1 or not sources):
        return None
    eligible=eligibility(profile.get('settings',{}))
    channel=eligible.get('channel')
    if not eligible.get('eligible'):
        return None
    owner=sources[0].get('device_id')
    if not owner or any(s.get('device_id')!=owner or s.get('kind')!='tasmota_action'
                        or s.get('subtype') not in (f'toggle_l{channel}',f'double_l{channel}') for s in sources):
        return None
    ordinary=next((s for s in sources if s['subtype']==f'toggle_l{channel}'),None)
    if ordinary is None:
        return None
    old=[s for s in zone.get('sources',[]) if s.get('kind')=='entity' and s.get('entity_id') in legacy_entities]
    if len(old)!=1 or any(s.get('device_id')==owner and s is not old[0] for s in zone.get('sources',[])):
        return None
    old_id=source_identity(old[0])
    old_group=gesture_source_key(old[0])
    if old_id in shared_sources or any(link.get('group')==old_group and link.get('policy')=='custom' for link in zone.get('recipe_links',[])):
        return None
    new=deepcopy(zone)
    replacement=source_identity(ordinary)
    changes=[]
    for rule in new.get('rules',[]):
        trigger=rule.get('trigger',{})
        if trigger.get('type')!='input' or trigger.get('source')!=old_id:
            continue
        gesture=trigger.get('gesture','any')
        if gesture in ('double','double_auto','double_native','double_software'):
            if preset.get('gesture')!='native':
                return None
            trigger['gesture']='double_native'
        elif gesture not in ('any','toggle'):
            return None
        trigger['gesture']=trigger.get('gesture',gesture)
        trigger['source']=replacement
        changes.append({'name':rule.get('name',''),'from':gesture,'to':trigger['gesture'],'enabled':rule.get('enabled',True)})
    learned=[{**deepcopy(s),'preferred_double':preset['gesture']} for s in sources]
    idx=next(i for i,s in enumerate(new['sources']) if source_identity(s)==old_id)
    new['sources'][idx:idx+1]=learned
    group=gesture_source_key(ordinary)
    links=[x for x in new.get('recipe_links',[]) if x['group'] not in (old_group,group)]
    links.append({'group':group,'preset_id':preset_id,'revision':recipe_content_key(preset),'policy':'review',
                  'baseline':mapping_snapshot(new['sources'],group)})
    new['recipe_links']=normalize_links(links,new['sources'])
    return new,{'added':[s['subtype'] for s in learned],'replaced':[old[0]['entity_id']],
                'input_updates':1,'rules':changes,'recipe_links':1}
