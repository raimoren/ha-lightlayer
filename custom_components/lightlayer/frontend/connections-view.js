/* A path is a display projection. Never expand one rule into an execution per action. */
export function connectionsView(esc,fold){return {
  _conflictPaths(data){
    const paths=(data.paths||[]).filter(p=>p.reason!=='action'||p.path.length>1||!p.path[0].startsWith('automation.'));
    const trace=data.trace_entities||[];
    if(!paths.length&&!trace.length&&!data.truncated)return '';
    const reasons={
      action:this._t("Action target"),scene:this._t("Scene member"),
      outside:this._t("Scene also affects a different room"),
      dynamic:this._t("Uncertain dynamic target"),
      unresolved:this._t("Target could not be resolved"),
      cycle:this._t("Circular call"),depth:this._t("Call depth limit"),
      adaptive:this._t("Adaptive Lighting active")
    };
    const link=id=>`<button class="quick-link" data-more-info="${esc(id)}" title="${this._html("Open HA entity details")}">${esc(id)} ↗</button>`;
    return `<details class="card"><summary>${this._html("Related actions and possible conflicts")} (${paths.length})</summary>
      ${data.truncated?`<p class="hint">${this._html("Scan limit reached. Some paths are missing.")}</p>`:''}
      ${paths.map(p=>`<article class="rule-card"><b>${esc(reasons[p.reason]||p.reason)}</b>
        <div>${[...p.path,p.target].filter(Boolean).map(link).join(' → ')}</div></article>`).join('')}
      ${trace.length?`<h3>TraceLayer</h3>${trace.map(link).join(' ')}`:''}</details>`;
  },
  _connectionPaths(){
    const paths=[],areas=this._entry?.entity_areas||{};
    const outputs=z=>[...(z.lights||[]),...(z.relay_outputs||[])];
    const controls=this._entry?.standalone_controls||[];
    const sources=new Map(this._ruleSources.map(s=>[s.id,s.source]));
    const add=(z,name,source,action,ids,type,{input,gesture,enabled=true,index=-1,kinds=['light'],standalone=false}={})=>{
      const area=standalone?this._entityMeta[source.id]?.area_id:areas[z.key];
      const device=input&&this._controlDeviceId(input);
      const control=device||input&&this._inputGroupKey(input);
      const controlName=device?this._graphDeviceName(input):source.name;
      const event=input?.expose_gestures;
      const key=['double_native','double_software','double_auto'].includes(gesture)?'double':gesture;
      const gestureLabel=key==='double'?this._t("Double press"):this._gestureTitle(key);
      const categories={
        area:[[area||'-',this._areaName(area)||this._t("Unassigned")]],
        light:standalone?[['-',this._t("Standalone controls")]]:[[z.key,z.name]],
        control:[[control||'-',control?controlName:this._t("No physical input")]],
        type:[[type,type]],gesture:[[key||'-',gestureLabel||this._t("No gesture")]],
        target:[...new Set([...kinds,...(event?['event']:[])])].map(k=>[k,this._targetLabel(k)])
      };
      paths.push({z,name,source,action:[gestureLabel,action,event?this._targetLabel('event'):''].filter(Boolean).join(' · '),
        ids:[...new Set(ids.filter(Boolean))],categories,index,standalone,enabled:enabled&&z.management_enabled!==false});
    };
    const rule=(z,r,index=-1,standalone=false)=>{
      const t=r.trigger||{},input=(z.sources||[]).find(s=>this._sourceId(s)===t.source)||sources.get(t.source);
      const id=t.entity_id||input?.entity_id||input?.device_id||input?.topic||t.event_type||t.at||t.mode||t.source||t.type;
      const source={id,name:input?this._sourceTitle(input):t.entity_id?this._entityName(id):id};
      const kinds=[],ids=[];
      for(const a of [r.action,...r.extra_actions||[]].filter(Boolean)){
        const key=a.type?.startsWith('relay_')?'relay':a.type;
        if(['automation','script','scene','relay'].includes(key)){
          kinds.push(key);ids.push(a[key+'_entity']);
        }else if(['set_home_mode','activate_behavior','cancel_behavior'].includes(key))kinds.push(key);
        else if(!standalone){kinds.push('light');ids.push(...outputs(z));}
      }
      if(t.type==='media')source.name=[t.entity_id?source.name:this._t("Media playback"),t.playback,t.media_source].filter(Boolean).join(' · ');
      add(z,r.name,source,this._assignedAction(r),ids,index>=0?this._t("Shared behavior"):this._t("Local behavior"),
        {input,gesture:t.gesture,enabled:r.enabled!==false,index,kinds,standalone});
    };
    for(const z of [...this._zones,...controls]){
      const standalone=controls.includes(z);
      for(const x of this._inputAssignments(z)){
        const s=x.source,fallback=!standalone&&x.fallback;
        if(!fallback&&(!s.expose_gestures||x.local.length||x.routed.length))continue;
        add(z,this._t("Physical input"),{id:s.entity_id||s.device_id||s.topic,name:this._sourceTitle(s)},
          fallback?this._defaultAction(s,x.gesture):'',fallback?outputs(z):[],this._t("Physical input"),
          {input:s,gesture:x.gesture,standalone,kinds:fallback?['light']:[]});
      }
      for(const r of z.rules||[])rule(z,r,-1,standalone);
      if(standalone)continue;
      for(const r of z.behaviors||[]){
        const motion=r.type==='motion',id=motion?r.motion_entity:['sunrise','sunset'].includes(r.trigger)?'sun.sun':r.entity_id;
        const type=motion?this._t("Occupancy + fades"):r.type==='wake_up'?this._t("Wake up"):r.type;
        add(z,r.name,{id,name:id?this._entityName(id):r.trigger||this._t("Choose sensor")},motion||r.type==='wake_up'?type:r.effect,r.target?[r.target]:outputs(z),type,{enabled:r.enabled!==false});
      }
      if(z.wakeup_alarm_entity)add(z,this._t("Wake up"),{id:z.wakeup_alarm_entity,name:this._entityName(z.wakeup_alarm_entity)},this._t("Sunrise"),outputs(z),this._t("Wake up"));
      if(z.alert_sensor_entity&&z.alert_light_entity)add(z,this._t("Alert"),{id:z.alert_sensor_entity,name:this._entityName(z.alert_sensor_entity)},this._t("Warning effect"),[z.alert_light_entity],this._t("Alert"));
      add(z,this._t("Virtual light"),{id:'virtual:'+z.key,name:z.name+this._t(" · virtual light")},this._t("Dashboard / HA service"),outputs(z),this._t("Virtual light"));
    }
    this._sharedRules.forEach((r,index)=>{
      for(const key of this._ruleKeys(r)){
        const z=this._zones.find(z=>z.key===key);
        if(z)rule(z,r,index);
      }
    });
    return paths;
  },
  _targetLabel(key){
    return ({light:this._t("Light"),relay:this._t("Relay"),event:this._t("Gesture event"),scene:this._t("Run scene"),...this._linkedActionNames()})[key]||key;
  },
  _bindConnections(){
    const root=this.shadowRoot,group=root.getElementById('map-group');
    if(!group)return;
    group.onchange=()=>{
      this._groupPaths=group.value;
      try{localStorage.setItem('lightlayer.map.'+this._entryId,group.value);}catch{}
      this._render();root.getElementById('map-group')?.focus();
    };
    const filters=root.querySelector('#map-filters');
    const refresh=()=>{
      const active=root.activeElement?.id;
      const searches=[...filters.querySelectorAll('input[type=search]')].map(e=>e.value);
      this._render();
      const panel=root.querySelector('#map-filters');
      panel.open=true;
      panel.querySelectorAll('input[type=search]').forEach((el,i)=>{el.value=searches[i]||'';el.oninput();});
      root.getElementById(active)?.focus({preventScroll:true});
    };
    for(const field of filters.querySelectorAll('fieldset')){
      const key=field.dataset.pathKey,boxes=[...field.querySelectorAll('[type=checkbox]')];
      const search=field.querySelector('input[type=search]');
      if(search)search.oninput=()=>{for(const box of boxes)box.parentElement.hidden=!fold(box.parentElement.textContent).includes(fold(search.value));};
      field.onchange=e=>{
        if(e.target.type!=='checkbox')return;
        this._pathFilters[key]=boxes.filter(x=>x.checked).map(x=>x.value);refresh();
      };
      for(const btn of field.querySelectorAll('button'))btn.onclick=()=>{
        this._pathFilters[key]=btn.dataset.all?boxes.map(x=>x.value):[];refresh();
      };
    }
  },
  _mapView(){
    const routes=this._connectionPaths();
    const labels={area:this._t("Room"),light:this._t("Light"),control:this._t("Physical input"),type:this._t("Behavior type"),gesture:this._t("Gesture"),target:this._t("Action")};
    const keys=Object.keys(labels);
    if(this._mapController!==this._entryId){
      this._mapController=this._entryId;this._pathFilters={};this._groupPaths='';this._mapFocus='';this._mapQuery='';
      try{this._groupPaths=localStorage.getItem('lightlayer.map.'+this._entryId)||'';}catch{}
    }
    const group=keys.includes(this._groupPaths)?this._groupPaths:'',filters=this._pathFilters;
    const available={};
    for(const key of keys){
      available[key]=new Map(routes.flatMap(r=>r.categories[key]));
      filters[key]=(filters[key]||[]).filter(v=>available[key].has(v));
    }
    const active=keys.filter(k=>filters[k].length);
    const matchesFocus=r=>[r.source.id,r.z.key,...r.ids].includes(this._mapFocus);
    if(!routes.some(matchesFocus))this._mapFocus='';
    const focus=this._mapFocus,query=this._mapQuery||'';
    const words=fold(query).split(/\s+/).filter(Boolean);
    const hits=routes.filter(r=>(!focus||matchesFocus(r))&&active.every(k=>r.categories[k].some(([v])=>filters[k].includes(v)))&&
      words.every(w=>fold([r.name,r.source.name,r.source.id,r.action,r.z.name,...r.ids,...r.ids.map(e=>this._entityName(e))].join(' ')).includes(w)));
    const fields=keys.map(k=>`<fieldset data-path-key="${k}" style="min-width:0"><legend>${esc(labels[k])} (${filters[k].length})</legend>
      <button class="quick-link" id="all-${k}" data-all="1">${this._html("Select all")}</button>
      <button class="quick-link" id="clear-${k}">${this._html("Clear")}</button>
      ${available[k].size>6?`<input type="search" aria-label="${esc(labels[k])}" style="width:100%">`:''}
      <div style="max-height:12rem;overflow:auto;overflow-wrap:anywhere">${[...available[k]].map(([v,n],i)=>`<label><input id="path-${k}-${i}" type="checkbox" value="${esc(v)}" ${filters[k].includes(v)?'checked':''}> ${esc(n)}<br></label>`).join('')}</div></fieldset>`).join('');
    const toolbar=`<label>${this._html("Group by")} <select id="map-group"><option value="">${this._html("None")}</option>${keys.map(k=>`<option value="${k}" ${group===k?'selected':''}>${esc(labels[k])}</option>`).join('')}</select></label>`;
    const filterPanel=`<details id="map-filters"><summary>${this._html("Filters")} ${active.map(k=>`<span class="tag">${esc(labels[k])} (${filters[k].length})</span>`).join(' ')}</summary><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,210px),1fr));gap:8px">${fields}</div></details>`;

    const node=(id,name,sub)=>`<button class="map-node ${focus===id?'focused':''}" data-map-focus="${esc(id||'')}" title="${this._html("Show all connections for this item")}"><b>${esc(name)}</b><small>${esc(sub||id||'')}</small></button>`;
    const renderPath=r=>`<div class="map-route ${r.enabled?'':'map-disabled'}">${node(r.source.id,r.source.name,r.source.id)}<div class="map-arrow">→</div><div class="map-step"><b>${esc(r.name)}</b><small>${esc(r.action)}${r.enabled?'':this._t(" · Disabled")}</small>${r.index>=0?`<button class="quick-link" data-map-rule="${r.index}">${this._html("Edit rule")}</button>`:''}</div><div class="map-arrow">→</div><div>${node(r.z.key,r.z.name,r.categories.area[0][1]||this._t("Unassigned"))}${r.standalone?`<button class="quick-link" data-action="edit-standalone" data-key="${esc(r.z.key)}">${this._html("Edit")}</button>`:`<button class="quick-link" data-zone="${esc(r.z.key)}">${this._html("Configure light")}</button>`}</div><div class="map-arrow">→</div><div>${r.ids.filter(Boolean).map(e=>node(e,this._entityName(e),e)).join('')||`<span class="small">${this._html("No targets")}</span>`}</div></div>`;

    const grouped=new Map();
    if(group)for(const path of hits)for(const [id,title] of path.categories[group]){
      if(!grouped.has(id))grouped.set(id,{title,paths:[]});
      grouped.get(id).paths.push(path);
    }
    const rows=group?[...grouped.values()].map(({title,paths})=>`<details class="path-group" open><summary><strong>${esc(title)} (${paths.length})</strong></summary>${paths.map(renderPath).join('')}</details>`).join(''):hits.map(renderPath).join('');
    return `<div class="page-title"><div><span class="eyebrow">${this._html("DEPENDENCY EXPLORER")}</span><h1>${this._html("Connections")}</h1><p>${this._html("Trace every configured path from input to output. Click a device or light to isolate its connections.")}</p></div><button class="btn" data-action="refresh-view">${this._html("Refresh states")}</button></div><div class="card"><div class="filterbar"><input id="map-search" type="search" value="${esc(query)}" placeholder="${this._html("Search devices, lights, behaviors…")}">${toolbar}<button class="btn" data-action="map-clear">${this._html("Clear filters")}</button></div>${filterPanel}${group==='target'&&hits.some(r=>r.categories.target.length>1)?`<p class="hint">${this._html("A path with several actions appears in each matching group. It still runs once.")}</p>`:''}${focus?`<p class="hint">${this._html("Focused on")} <b>${esc(this._entityName(focus))}</b> · <button class="quick-link" data-action="map-unfocus">${this._html("Show all")}</button></p>`:''}<div class="map-head"><span>${this._html("Input / trigger")}</span><span>${this._html("Action / rule")}</span><span>${this._html("Light")}</span><span>${this._html("Outputs")}</span></div><div id="map-rows">${rows||`<div class="empty">${routes.length?this._html("No matching connections."):this._html("No connections configured yet.")}</div>`}</div><p class="small">${this._html("{4} of {5} configured paths · Disabled rules are shown dimmed. Scenes may control additional targets outside this graph.",{4:(hits.length),5:(routes.length)})}</p></div>`;
  }
};}
