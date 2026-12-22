"""Conservative administrator-only entity refactoring, with reviewed plans.

Never modify core .storage files or arbitrary strings/templates. YAML edits use
scalar source positions, preserving comments and HA custom tags.
"""
from __future__ import annotations

import asyncio
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import stat
import tempfile
import time
from uuid import uuid4

import yaml
from yaml.nodes import MappingNode, SequenceNode, ScalarNode
from yaml.tokens import AliasToken, AnchorToken
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from .const import DOMAIN
from .registry_sync import choose_zone_entity_id, rewrite_references, active_registry_sync, owned_zone

_LOGGER = logging.getLogger(__name__)
ID = re.compile(r'^[a-z0-9_]+\.[a-z0-9_]+$')
REF = {'entity_id', 'entity', 'entities', 'source_entity', 'scene_entity', 'script_entity', 'automation_entity', 'snapshot_entities'}
BLOCK = {'variables', 'data_template', 'value_template', 'message', 'title', 'name', 'alias', 'description', 'blueprint', 'use_blueprint'}
STANDARD = {'automations.yaml':'automation', 'scripts.yaml':'script', 'scenes.yaml':'scene', 'ui-lovelace.yaml':'dashboard'}
MAX_FILE = 2_000_000
MAX_FILES = 400
MAX_TOTAL = 20_000_000
# Never read or edit private storage, credentials, or non-configuration trees.
_EXCLUDED_DIRS = frozenset({'custom_components', 'blueprints', 'www', 'deps', 'tts', 'media', 'backups', 'node_modules', 'themes', 'ssl', 'secrets', 'credentials', 'private'})

def _allowed_yaml_path(relative):
    path = Path(relative)
    return (not path.is_absolute() and path.suffix.lower() in ('.yaml', '.yml')
            and not any(part == '..' or part.startswith('.') or part.lower() in _EXCLUDED_DIRS for part in path.parts)
            and path.stem.lower() not in ('secrets', 'secret', 'credentials', 'passwords', 'tokens', 'auth'))

def _owned_entity(entry):
    return entry is not None and getattr(entry, 'platform', None) == DOMAIN


def _contains(value, eid):
    return re.search(r'(?<![A-Za-z0-9_])'+re.escape(eid)+r'(?![A-Za-z0-9_])',value) is not None


def _reference(value, old, new, field):
    if field in REF:
        if value == old:
            return new
        # HA accepts comma-separated entity_id lists.
        if field == 'entity_id' and ',' in value and all(ID.fullmatch(x.strip()) for x in value.split(',')):
            return ','.join(re.sub(r'^\s*'+re.escape(old)+r'\s*$', lambda m:m.group(0).replace(old,new), x) for x in value.split(','))
    if field in ('action','service','perform_action') and old.startswith('script.') and value == old:
        return new
    return value


def yaml_plan(text, old, new, *, category, scene_uid=None, name=None):
    """Return changed text and locations, never execute a YAML constructor."""
    edits, manual = [], []
    if old not in text and scene_uid is None:
        return text, edits, manual
    try:
        if any(isinstance(t,(AliasToken,AnchorToken)) for t in yaml.scan(text, Loader=yaml.SafeLoader)):
            return text, [], [{'location':'file','reason':'YAML anchors/aliases require manual review'}] if old in text or scene_uid else []
        root = yaml.compose(text, Loader=yaml.SafeLoader)
    except (yaml.YAMLError, RecursionError):
        return text, [], [{'location':'file','reason':'YAML cannot be safely parsed'}] if old in text or scene_uid else []
    patches = []
    def loc(node): return f'line {node.start_mark.line+1}'
    def change(node,value,kind='reference'):
        if node.tag != 'tag:yaml.org,2002:str' or node.style in ('|','>'):
            manual.append({'location':loc(node),'reason':'Tagged or multiline scalar'});return
        if value == node.value:return
        # Quoted string is valid YAML even for Unicode and punctuation; leave comments intact.
        raw = json.dumps(value,ensure_ascii=False) if node.style or kind=='scene name' else value
        patches.append((node.start_mark.index,node.end_mark.index,raw))
        edits.append({'location':loc(node),'kind':kind})
    def walk(node,field='',blocked=False,depth=0,scene_action=False):
        if depth>80:raise ValueError('YAML nesting too deep')
        if isinstance(node,MappingNode):
            keys = [k.value for k,v in node.value if isinstance(k,ScalarNode)]
            if len(keys)!=len(set(keys)):raise ValueError('Duplicate YAML keys')
            scene_action=scene_action or any(isinstance(k,ScalarNode) and k.value in ('action','service') and isinstance(v,ScalarNode) and v.value in ('scene.apply','scene.create') for k,v in node.value)
            custom=category=='dashboard' and any(isinstance(k,ScalarNode) and k.value=='type' and isinstance(v,ScalarNode) and v.value.startswith('custom:') for k,v in node.value)
            for k,v in node.value:
                key=k.value if isinstance(k,ScalarNode) else ''
                b=blocked or custom or key in BLOCK
                if key==old and old!=new:
                    if not b and new not in keys and ((category=='scene' and field in ('entities','metadata')) or (scene_action and field=='entities')):change(k,new)
                    else:manual.append({'location':loc(k),'reason':'Entity ID as mapping key requires review'})
                walk(v,key,b,depth+1,scene_action)
        elif isinstance(node,SequenceNode):
            for child in node.value:walk(child,field,blocked,depth+1,scene_action)
        elif isinstance(node,ScalarNode) and old!=new and _contains(node.value,old):
            val=_reference(node.value,old,new,field)
            if not blocked and val!=node.value:change(node,val)
            else:manual.append({'location':loc(node),'reason':'Template, custom card or untyped value'})
    try:
        if root:walk(root)
        if scene_uid and isinstance(root,(SequenceNode,MappingNode)):
            matches=[]
            for node in (root.value if isinstance(root,SequenceNode) else [root]):
                if isinstance(node,MappingNode):
                    fields={k.value:v for k,v in node.value if isinstance(k,ScalarNode)}
                    if isinstance(fields.get('id'),ScalarNode) and fields['id'].value==scene_uid:matches.append(fields)
            if len(matches)==1 and isinstance(matches[0].get('name'),ScalarNode):change(matches[0]['name'],name,'scene name')
            elif matches:manual.append({'location':'file','reason':'Scene source identity is ambiguous or has no name'})
        updated=text
        for start,end,value in sorted(patches,reverse=True):updated=updated[:start]+value+updated[end:]
        if patches:yaml.compose(updated,Loader=yaml.SafeLoader)
        return updated,edits,manual
    except (ValueError,yaml.YAMLError,RecursionError):
        return text,[],[{'location':'file','reason':'Ambiguous YAML structure; no automatic changes'}]


def dashboard_plan(data,old,new):
    changes,manual=[],[]
    def walk(obj,field='',path='',blocked=False):
        if isinstance(obj,dict):
            blocked=blocked or str(obj.get('type','')).startswith('custom:')
            return {k:walk(v,k,path+'/'+str(k),blocked or k in BLOCK) for k,v in obj.items()}
        if isinstance(obj,list):return [walk(x,field,path+'/'+str(i),blocked) for i,x in enumerate(obj)]
        if isinstance(obj,str) and old!=new and _contains(obj,old):
            val=_reference(obj,old,new,field)
            if not blocked and val!=obj:changes.append({'location':path,'kind':'reference'});return val
            manual.append({'location':path,'reason':'Template, custom card or untyped value'})
        return obj
    return walk(data),changes,manual


def _extract_ids(obj, category):
    """Find only typed literal references; unavailable entities are not missing."""
    found=[]
    def scalar(value,field,loc):
        if not isinstance(value,str):return
        vals=value.split(',') if field=='entity_id' else [value]
        if field in REF or field in ('service','action','perform_action') and value.startswith('script.'):
            if all(ID.fullmatch(v.strip()) for v in vals):found.extend((v.strip(),loc) for v in vals)
    def walk(v,field='',path='',depth=0):
        if depth>80:return
        if isinstance(v,MappingNode):
            if category=='dashboard' and any(isinstance(k,ScalarNode) and k.value=='type' and isinstance(x,ScalarNode) and x.value.startswith('custom:') for k,x in v.value):return
            for k,x in v.value:
                if not isinstance(k,ScalarNode) or k.value in BLOCK:continue
                if category=='scene' and field=='entities' and ID.fullmatch(k.value):found.append((k.value,f'line {k.start_mark.line+1}'))
                walk(x,k.value,path,depth+1)
        elif isinstance(v,SequenceNode):
            for x in v.value:walk(x,field,path,depth+1)
        elif isinstance(v,ScalarNode):
            if v.tag=='tag:yaml.org,2002:str':scalar(v.value,field,f'line {v.start_mark.line+1}')
        elif isinstance(v,dict):
            if str(v.get('type','')).startswith('custom:'):return
            for k,x in v.items():
                if k not in BLOCK:walk(x,k,path+'/'+str(k),depth+1)
        elif isinstance(v,list):
            for i,x in enumerate(v):walk(x,field,path+'/'+str(i),depth+1)
        else:scalar(v,field,path)
    walk(obj);return found


def audit_yaml(root,paths):
    results=[];warnings=[]
    for rel,category in paths.items():
        try:
            if not (Path(root)/rel).exists():continue
            text=_read(root,rel)
            if any(isinstance(t,(AliasToken,AnchorToken)) for t in yaml.scan(text,Loader=yaml.SafeLoader)):raise ValueError('anchors')
            node=yaml.compose(text,Loader=yaml.SafeLoader)
            results.extend((eid,rel,loc) for eid,loc in _extract_ids(node,category))
        except (OSError,ValueError,yaml.YAMLError,UnicodeError,RecursionError):warnings.append(f'{rel}: skipped')
    return results,warnings


def _safe_path(root,relative):
    root=Path(root).resolve();p=root/relative
    if not _allowed_yaml_path(relative):raise ValueError('Unsafe or sensitive configuration path')
    if any(x.is_symlink() for x in [p,*p.parents] if x!=root and root in x.parents):raise ValueError('Symbolic links are not writable')
    if not p.is_file() or not p.resolve().is_relative_to(root):raise ValueError('Configuration file missing or outside root')
    if p.stat().st_nlink != 1:raise ValueError('Hard-linked configuration files are excluded')
    return p


def _read(root,relative):
    p=_safe_path(root,relative)
    # Bound the actual read, including a file which grows after stat.
    fd = os.open(p, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:raise ValueError('Not a regular unlinked configuration file')
        if info.st_size > MAX_FILE:raise ValueError('File exceeds scan size limit')
        data = stream.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:raise ValueError('File exceeds scan size limit')
    return data.decode('utf-8')


def _write(root,relative,before,after):
    if Path(relative).name.lower() == 'configuration.yaml':raise ValueError('Main HA configuration is read-only')
    p=_safe_path(root,relative)
    if _read(root,relative)!=before:raise ValueError(f'{relative} changed; refresh the plan')
    fd,tmp=tempfile.mkstemp(prefix='.lightlayer-rename-',dir=p.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            os.fchmod(f.fileno(),stat.S_IMODE(p.stat().st_mode));f.write(after.encode('utf-8'));f.flush();os.fsync(f.fileno())
        if _read(root,relative)!=before:raise ValueError(f'{relative} changed during update')
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def discover_yaml_paths(root,dashboard_paths):
    """Follow direct domain includes and include-dir variants from configuration.yaml.

    Never follow symlinks, absolute paths or tags outside these domain sections.
    Ambiguous cross-domain includes are not writable.
    """
    root=Path(root).resolve();paths=dict(STANDARD);paths.update({x:'dashboard' for x in dashboard_paths if _allowed_yaml_path(x) and Path(x).name.lower() != 'configuration.yaml'});warnings=[];conflicts=set()
    try:
        text=_read(root,'configuration.yaml');doc=yaml.compose(text,Loader=yaml.SafeLoader)
    except (OSError,ValueError,yaml.YAMLError,UnicodeError,RecursionError):return paths,warnings
    if not isinstance(doc,MappingNode):return paths,warnings
    def add(rel,category):
        if not _allowed_yaml_path(rel) or Path(rel).name.lower() == 'configuration.yaml':
            warnings.append(f'{category}: sensitive or main configuration include skipped');return
        if rel in paths and paths[rel]!=category:conflicts.add(rel)
        else:paths[rel]=category
    for k,node in doc.value:
        if not isinstance(k,ScalarNode) or not isinstance(node,ScalarNode):continue
        domain=k.value.split(' ',1)[0]
        if domain not in ('automation','script','scene'):continue
        if node.tag not in ('!include','!include_dir_list','!include_dir_named','!include_dir_merge_list','!include_dir_merge_named'):continue
        rel=Path(node.value)
        if rel.is_absolute() or '..' in rel.parts or any(x.startswith('.') or x.lower() in _EXCLUDED_DIRS for x in rel.parts):
            warnings.append(f'{domain}: unsafe include path');continue
        if node.tag=='!include':
            try:_safe_path(root,str(rel));add(str(rel),domain)
            except (OSError,ValueError):warnings.append(f'{domain}: include missing or linked')
        else:
            folder=root/rel
            if not folder.is_dir() or any(x.is_symlink() for x in [folder,*folder.parents] if x!=root and root in x.parents):
                warnings.append(f'{domain}: include directory missing or linked');continue
            for child in folder.rglob('*.yaml'):
                if len(paths)>=MAX_FILES: warnings.append('Include discovery limit reached');break
                child_rel=str(child.relative_to(root))
                try:_safe_path(root,child_rel);add(child_rel,domain)
                except (OSError,ValueError):pass
    for rel in conflicts:paths.pop(rel,None);warnings.append(f'{rel}: ambiguous shared include')
    return paths,warnings


def scan_yaml(root,old,new,scene_uid,name,dashboard_paths):
    root=Path(root).resolve();files=[];manual=[];count=total=0
    paths, warnings=discover_yaml_paths(root,dashboard_paths)
    manual.extend({'source':'configuration.yaml','location':'include','reason':w} for w in warnings)
    skip=_EXCLUDED_DIRS
    for folder,dirs,names in os.walk(root,followlinks=False):
        dirs[:]=sorted(d for d in dirs if not d.startswith('.') and d.lower() not in skip and not (Path(folder)/d).is_symlink())
        for filename in sorted(names):
            rel=str((Path(folder)/filename).relative_to(root))
            if not _allowed_yaml_path(rel):continue
            count+=1
            if count>MAX_FILES or total>MAX_TOTAL:
                manual.append({'source':'YAML','location':'scan','reason':'Scan limit reached; additional files not reviewed'});return files,manual
            try:text=_read(root,rel);total+=len(text.encode('utf-8'))
            except (OSError,ValueError,UnicodeError):manual.append({'source':rel,'location':'file','reason':'File skipped: unreadable, linked or too large'});continue
            category=paths.get(rel) if Path(rel).name.lower() != 'configuration.yaml' else None
            uid=scene_uid if category=='scene' else None
            if not category:
                if old!=new and _contains(text,old):manual.append({'source':rel,'location':'file','reason':'Nonstandard YAML/include: review manually'})
                continue
            after,edits,warnings=yaml_plan(text,old,new,category=category,scene_uid=uid,name=name)
            manual.extend({'source':rel,**w} for w in warnings)
            if after!=text:files.append({'kind':'yaml','source':rel,'category':category,'before':text,'after':after,'changes':edits})
    if sum(c['kind']=='scene name' for f in files for c in f['changes'])>1:
        manual.append({'source':'Scene definition','location':'source','reason':'Multiple source definitions match this scene ID; source names not changed'})
        revised=[]
        for f in files:
            if any(c['kind']=='scene name' for c in f['changes']):
                after,changes,_=yaml_plan(f['before'],old,new,category=f['category'])
                if changes:revised.append({**f,'after':after,'changes':changes})
            else:revised.append(f)
        files=revised
    return files,manual


def _dashboards(hass):
    try:
        from homeassistant.components.lovelace.const import LOVELACE_DATA
        data=hass.data.get(LOVELACE_DATA)
        if data is not None:return data.dashboards
    except (ImportError,AttributeError):pass
    data=hass.data.get('lovelace')
    return getattr(data,'dashboards',{})


def _digest(data):return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()


class EntityManager:
    def __init__(self,hass):
        self.hass=hass;self.lock=asyncio.Lock();self.plans={};self._commits=set();self.store=Store(hass,1,f'{DOMAIN}.rename_history',private=True,atomic_writes=True,serialize_in_event_loop=False)

    async def history(self):return deepcopy(await self.store.async_load() or [])

    async def _build(self,req):
        from homeassistant.util import slugify
        h=self.hass;reg=er.async_get(h);current=req['entity_id'];old=current;name=req['name'].strip()
        entry=reg.async_get(current)
        if getattr(getattr(h,'state',None),'value',None) in ('STOPPING','stopping','STOPPED','stopped') or getattr(h.config,'recovery_mode',False):raise ValueError('Entity Manager is unavailable during shutdown or recovery mode')
        if not _owned_entity(entry):raise ValueError('Entity Manager only renames entities created by LightLayer')
        if not ID.fullmatch(old) or entry.id!=req['registry_id']:raise ValueError('Entity missing or changed; refresh')
        repair=bool(req.get('repair_from'))
        if repair:
            old=req['repair_from'].strip();new=current;name=entry.name
            if not ID.fullmatch(old) or old==new or old.split('.')[0]!=new.split('.')[0] or reg.async_get(old) is not None or h.states.get(old) is not None:raise ValueError('Repair requires an absent previous ID in the same domain')
        elif not name or len(name)>255:raise ValueError('Enter a name between 1 and 255 characters')
        if repair:pass
        elif req['rename_id'] and req.get('target_id','').strip():
            new=req['target_id'].strip()
            if not ID.fullmatch(new) or new.split('.')[0]!=old.split('.')[0]:raise ValueError('Explicit entity ID must be valid and in the same domain')
            if new!=old and (reg.async_get(new) is not None or h.states.get(new) is not None):raise ValueError('Explicit entity ID is occupied')
        elif req['rename_id']:
            slug=slugify(name).strip('_')
            if not slug:raise ValueError('Name cannot generate an entity ID')
            new=choose_zone_entity_id(reg,h.states,old,slug)
        else:new=old
        owner = owned_zone(h, entry) if not repair else None
        if owner and len(name) > 90:raise ValueError('Lighting zone names are limited to 90 characters')
        root=h.config.config_dir;dashboards=_dashboards(h);dash_paths=set()
        for obj in dashboards.values():
            if getattr(obj,'mode',None)=='yaml' and getattr(obj,'path',None):
                try:dash_paths.add(str(Path(obj.path).relative_to(Path(root))))
                except ValueError:pass
        files,manual=[],[]
        if old != new:
            files,manual=await h.async_add_executor_job(scan_yaml,root,old,new,None,name,dash_paths)
        for key,obj in dashboards.items():
            if old==new or getattr(obj,'mode',None)!='storage':continue
            try:
                data=deepcopy(await obj.async_load(False));after,changes,warnings=dashboard_plan(data,old,new)
                manual.extend({'source':f'Dashboard: {key}',**w} for w in warnings)
                if changes:files.append({'kind':'dashboard','source':key,'category':'dashboard','before':data,'after':after,'changes':changes})
            except Exception:manual.append({'source':f'Dashboard: {key}','location':'dashboard','reason':'Unavailable, autogenerated or unreadable'})
        if old!=new and not dashboards:manual.append({'source':'Lovelace','location':'dashboard','reason':'Dashboard API unavailable; storage dashboards not reviewed'})
        from .visibility import configured_references
        lightlayer=[];preexisting=False
        for e in h.config_entries.async_entries(DOMAIN):
            d={**e.data,**e.options}
            if old!=new and rewrite_references(d,old,new)!=d:
                ref=configured_references(e).get(old,{})
                zone_names={z.get('key'):z.get('name',z.get('key')) for z in d.get('managed_lights',[])}
                locations=', '.join(str(zone_names.get(k,k)) for k in sorted(ref.get('zones',[])))
                roles=', '.join(sorted(ref.get('roles',[])))
                lightlayer.append({'source':getattr(e,'title',e.entry_id),'location':' · '.join(x for x in (locations,roles) if x) or 'LightLayer configuration','kind':'reference'})
            if old!=new and rewrite_references(d,new,old)!=d:preexisting=True
        if repair and lightlayer:
            manual.append({'source':'LightLayer','location':'references','reason':'Old ID remains in LightLayer; review its rules separately. Repair changes native HA configurations only.'});lightlayer=[]
        if preexisting and not repair:raise ValueError('New ID already has LightLayer references; choose another name to preserve rollback safety')
        if owner and owner['name'] != name:lightlayer.insert(0,{'source':owner['name'],'location':'Lighting zone name → '+name,'kind':'zone rename'})
        return {'owner':owner,'old':old,'new':new,'repair':repair,'old_name':entry.name,'name':name,'registry_id':entry.id,'files':files,'manual':manual,'lightlayer':lightlayer,'lightlayer_revision':self._lightlayer_digest()}

    async def audit(self):
        from .visibility import configured_references
        h=self.hass;reg=er.async_get(h);root=h.config.config_dir;paths=dict(STANDARD);dashboards=_dashboards(h)
        for key,obj in dashboards.items():
            if getattr(obj,'mode',None)=='yaml' and getattr(obj,'path',None):
                try:paths[str(Path(obj.path).relative_to(Path(root)))]='dashboard'
                except ValueError:pass
        paths,include_warnings=await h.async_add_executor_job(discover_yaml_paths,root,[p for p,c in paths.items() if c=='dashboard'])
        refs,warnings=await h.async_add_executor_job(audit_yaml,root,paths);warnings.extend(include_warnings)
        for key,obj in dashboards.items():
            if getattr(obj,'mode',None)=='storage':
                try:refs.extend((eid,f'Dashboard: {key}',loc) for eid,loc in _extract_ids(await obj.async_load(False),'dashboard'))
                except Exception:warnings.append(f'Dashboard: {key}: unavailable or autogenerated')
        for e in h.config_entries.async_entries(DOMAIN):
            for eid,info in configured_references(e).items():
                if ID.fullmatch(eid):refs.append((eid,'LightLayer: '+getattr(e,'title',e.entry_id),', '.join(sorted(info['roles']))))
        missing=[]
        for eid,source,loc in sorted(set(refs)):
            registered=reg.async_get(eid)
            if registered is None and h.states.get(eid) is None:missing.append({'entity_id':eid,'source':source,'location':loc,'status':'Not found'})
            elif registered is not None and registered.disabled_by is not None:missing.append({'entity_id':eid,'source':source,'location':loc,'status':'Disabled'})
        return {'total':len(missing),'items':missing[:500],'warnings':warnings,'scope':'LightLayer, standard YAML/direct domain includes and configured dashboards; literal references only'}

    async def preview(self,req,user):
        async with self.lock:
            p=await self._build(req);token=uuid4().hex;now=time.monotonic()
            self.plans={k:v for k,v in self.plans.items() if now-v[0]<300}
            if len(self.plans)>=8:self.plans.pop(next(iter(self.plans)))
            self.plans[token]=(now,user,deepcopy(req),_digest(p))
            return {'token':token,**{k:v for k,v in p.items() if k!='files'},'files':[{'index':i,**{k:v for k,v in f.items() if k not in ('before','after')}} for i,f in enumerate(p['files'])]}

    async def _check(self):
        from homeassistant.config import async_check_ha_config_file
        if await async_check_ha_config_file(self.hass):raise ValueError('HA configuration check failed. Check HA logs.')

    async def _write_item(self,f,reverse=False):
        before,after=(f['after'],f['before']) if reverse else (f['before'],f['after'])
        if f['kind']=='yaml':await self.hass.async_add_executor_job(_write,self.hass.config.config_dir,f['source'],before,after)
        else:
            obj=_dashboards(self.hass).get(f['source'])
            if not obj or getattr(obj,'mode',None)!='storage' or await obj.async_load(False)!=before:raise ValueError('Dashboard changed; refresh the plan')
            await obj.async_save(deepcopy(after))

    async def _preflight(self,files,reverse=False):
        for f in files:
            expected=f['after'] if reverse else f['before']
            if f['kind']=='yaml':actual=await self.hass.async_add_executor_job(_read,self.hass.config.config_dir,f['source'])
            else:
                obj=_dashboards(self.hass).get(f['source']);actual=await obj.async_load(False) if obj and getattr(obj,'mode',None)=='storage' else None
            if actual!=expected:raise ValueError(f"{f['source']} changed; no overwrite performed")

    async def _reload(self,files):
        warnings=[]
        for domain in sorted({f['category'] for f in files}&{'automation','script','scene'}):
            try:await self.hass.services.async_call(domain,'reload',{},blocking=True)
            except Exception:warnings.append(f'{domain}.reload failed; reload manually')
        return warnings

    async def _finish_commit(self, coroutine):
        """Keep reviewed writes running if a browser disconnects mid-operation.

        HA shutdown or process failure can still interrupt work. The durable
        pending history record is the recovery boundary in that case.
        """
        task = self.hass.async_create_task(coroutine)
        self._commits.add(task)
        def finished(done):
            self._commits.discard(done)
            if not done.cancelled():
                done.exception()  # retrieve even if the request has disconnected
        task.add_done_callback(finished)
        return await asyncio.shield(task)

    async def apply(self,token,indices,reload,user):
        return await self._finish_commit(self._apply(token,indices,reload,user))

    async def _apply(self,token,indices,reload,user):
        async with self.lock:
            saved=self.plans.get(token)
            if not saved or saved[1]!=user or time.monotonic()-saved[0]>=300:raise ValueError('Preview expired; create a new preview')
            self.plans.pop(token,None)
            p=await self._build(saved[2])
            if _digest(p)!=saved[3]:raise ValueError('Configuration changed since preview; review again')
            if any(type(i)!=int or i<0 or i>=len(p['files']) for i in indices):raise ValueError('Invalid file selection')
            files=[f for i,f in enumerate(p['files']) if i in indices]
            await self._preflight(files)
            if any(f['kind']=='yaml' for f in files):await self._check()
            reg=er.async_get(self.hass);entry=reg.async_get(p['new'] if p['repair'] else p['old'])
            if not _owned_entity(entry) or entry.id!=p['registry_id'] or entry.name!=p['old_name']:raise ValueError('Registry changed; preview again')
            record={**p,'files':files,'id':uuid4().hex,'at':datetime.now(timezone.utc).isoformat(),'status':'pending','reload':reload,'warnings':[], 'lightlayer_before':self._lightlayer_digest(),'lightlayer_original':self._lightlayer_snapshot()}
            history=await self.history()
            if any(r['status'] in ('pending','rolling_back','partial') and {r['old'],r['new']} & {p['old'],p['new']} for r in history):raise ValueError('An unfinished operation affects this entity; review its backup before continuing')
            history.append(record)
            if len(json.dumps(record,ensure_ascii=False,default=str).encode())>8_000_000:raise ValueError('Backup exceeds safe size limit; select fewer files')
            while len(history)>10 or len(json.dumps(history,ensure_ascii=False,default=str).encode())>24_000_000:
                evict=next((i for i,r in enumerate(history[:-1]) if r['status'] not in ('pending','rolling_back','partial')),None)
                if evict is None:
                    raise ValueError('Unfinished rename backups reach the storage limit. Download and review recovery backups before continuing.')
                history.pop(evict)
            await self.store.async_save(deepcopy(history)) # durable before any changes
            done=[];renamed=False
            try:
                for f in files:
                    # If a storage save fails after updating its in-memory data, recovery inspects it.
                    done.append(f);await self._write_item(f)
                if any(f['kind']=='yaml' for f in files):await self._check()
                current=reg.async_get(p['new'] if p['repair'] else p['old'])
                if not _owned_entity(current) or current.id!=p['registry_id'] or current.name!=p['old_name']:raise ValueError('Registry changed during write')
                if not p['repair'] and p['old']!=p['new'] and (reg.async_get(p['new']) is not None or self.hass.states.get(p['new']) is not None):raise ValueError('Target ID became occupied')
                kw={'name':p['name']}
                if p['old']!=p['new']:kw['new_entity_id']=p['new']
                if not p['repair']:
                    reg.async_update_entity(p['old'],**kw);renamed=True
                elif reg.async_get(p['old']) is not None or self.hass.states.get(p['old']) is not None:raise ValueError('Previous ID is no longer absent')
            except Exception as exc:
                failures=[]
                for f in reversed(done):
                    try:
                        await self._preflight([f],True);await self._write_item(f,True)
                    except Exception:
                        try:await self._preflight([f])
                        except Exception:failures.append(str(f['source']))
                record['status']='partial' if failures or renamed else 'failed';record['warnings']=failures
                await self.store.async_save(history)
                raise ValueError(f'Rename failed: {exc}. '+('Recovery requires review: '+', '.join(failures) if failures else 'Completed file edits restored.')) from exc
            record['status']='applied'
            if not p['repair'] and (p['old']!=p['new'] or p.get('owner')):
                try:record['warnings'].extend(await active_registry_sync(self.hass).apply([(p['old'],p['new'],False)] if p['old']!=p['new'] else [], zone_rename={**p['owner'],'name':p['name']} if p.get('owner') else None))
                except Exception:record['warnings'].append('LightLayer reference migration failed; review rules')
            record['lightlayer_after']=self._lightlayer_digest()
            if reload:record['warnings'].extend(await self._reload(files))
            if any(f['category'] in ('automation','script','scene') for f in files) and not reload:record['warnings'].append('YAML saved; reload affected HA domains to activate changes')
            if p['manual']:record['warnings'].append(f"{len(p['manual'])} manual review item(s) remain")
            record['warnings'].extend(f"Not selected: {f['source']}" for i,f in enumerate(p['files']) if i not in indices)
            await self.store.async_save(history)
            return self.public_record(record)

    def _lightlayer_snapshot(self):
        return deepcopy({e.entry_id:{k:v for k,v in {**e.data,**e.options}.items() if k in ('managed_lights','shared_behaviors','lighting_schemes','visibility_policy')} for e in self.hass.config_entries.async_entries(DOMAIN)})

    def _lightlayer_digest(self):
        return _digest(self._lightlayer_snapshot())

    @staticmethod
    def public_record(r):return {k:r.get(k) for k in ('id','at','old','new','name','status','warnings','repair','registry_id')}

    async def rollback(self,ident,user):
        return await self._finish_commit(self._rollback(ident,user))

    async def _rollback(self,ident,user):
        async with self.lock:
            history=await self.history();r=next((x for x in history if x['id']==ident),None)
            if not r or r['status']!='applied':raise ValueError('Only completed operations can be rolled back')
            reg=er.async_get(self.hass);entry=reg.async_get(r['new'])
            if not _owned_entity(entry) or entry.id!=r['registry_id'] or entry.name!=r['name']:raise ValueError('Registry changed after rename; rollback refused')
            if r['old']!=r['new'] and (reg.async_get(r['old']) is not None or self.hass.states.get(r['old']) is not None):raise ValueError('Original ID is now occupied')
            if not r.get('repair') and r.get('lightlayer_after')!=self._lightlayer_digest():raise ValueError('LightLayer configuration changed since rename; rollback refused')
            await self._preflight(r['files'],True)
            if any(f['kind']=='yaml' for f in r['files']):await self._check()
            r['status']='rolling_back';await self.store.async_save(deepcopy(history));done=[]
            try:
                for f in reversed(r['files']):done.append(f);await self._write_item(f,True)
                if any(f['kind']=='yaml' for f in r['files']):await self._check()
                kw={'name':r['old_name']}
                if r['old']!=r['new']:kw['new_entity_id']=r['old']
                current=reg.async_get(r['new'])
                if not _owned_entity(current) or current.id!=r['registry_id'] or current.name!=r['name']:raise ValueError('Registry changed during rollback')
                if r['old']!=r['new'] and (reg.async_get(r['old']) is not None or self.hass.states.get(r['old']) is not None):raise ValueError('Original ID became occupied')
                if not r.get('repair'):reg.async_update_entity(r['new'],**kw)
            except Exception as exc:
                failures=[]
                for f in reversed(done):
                    try:await self._preflight([f]);await self._write_item(f)
                    except Exception:
                        try:await self._preflight([f],True)
                        except Exception:failures.append(str(f['source']))
                r['status']='partial' if failures else 'applied';await self.store.async_save(history);raise ValueError(f'Rollback failed: {exc}; review history') from exc
            r['status']='rolled_back';r['warnings']=[]
            if not r.get('repair') and (r['old']!=r['new'] or r.get('owner')):
                try:r['warnings'].extend(await active_registry_sync(self.hass).apply([(r['new'],r['old'],False)] if r['old']!=r['new'] else [], zone_rename=r.get('owner')))
                except Exception:r['warnings'].append('LightLayer reverse migration failed; review rules')
            if r['reload']:r['warnings'].extend(await self._reload(r['files']))
            await self.store.async_save(history);return self.public_record(r)


def manager(hass):
    data=hass.data.setdefault(DOMAIN,{})
    if '__entity_manager' not in data:data['__entity_manager']=EntityManager(hass)
    return data['__entity_manager']
