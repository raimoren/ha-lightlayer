/* A path is a display projection. Never expand one rule into an execution per action. */
export function connectionsView(esc,fold){return {
  _responseSamples(events){
    // Journal order is chronological. A truncated head is not a complete press.
    const traces=new Map(),groups=new Map();
    for(const e of events.slice(-500)){
      if(!e.press_id||!Number.isFinite(e.offset_ms)||e.offset_ms<0)continue;
      const key=JSON.stringify([e.zone,e.press_id]);
      if(e.event==='input_callback_received')traces.set(key,[]);
      traces.get(key)?.push(e);
    }
    for(const trace of traces.values()){
      const gesture=trace.find(e=>e.event==='input_received');
      if(!gesture)continue;
      const seen=new Set();
      for(const sent of trace){
        if(sent.event!=='output_dispatched'||typeof sent.light!=='string'||!sent.light.startsWith('light.')||
           !['turn_on','turn_off'].includes(sent.operation)||seen.has(sent.light))continue;
        seen.add(sent.light);
        const state=sent.operation.slice(5);
        const feedback=trace.find(e=>e.event==='output_state_reported'&&e.light===sent.light&&
          e.state===state&&e.offset_ms>=sent.offset_ms);
        if(!feedback||gesture.offset_ms>sent.offset_ms)continue;
        const before=trace.filter(e=>e.offset_ms<=sent.offset_ms);
        const start=before.find(e=>['power_recovery_started','power_waiting_for_lights'].includes(e.event));
        const ready=before.find(e=>['power_recovery_partial','power_recovery_finished'].includes(e.event));
        const supply=start&&ready?Math.max(0,ready.offset_ms-start.offset_ms):0;
        const pacing=before.reduce((n,e)=>n+(e.event==='output_spacing'?Number(e.duration_ms)||0:0),0);
        const fade=sent.transition_ms||0;
        const key=JSON.stringify([sent.zone,sent.light,state,fade,!!start,gesture.intent||gesture.action]);
        if(!groups.has(key))groups.set(key,{zone:sent.zone,light:sent.light,state,fade,cold:!!start,
          gesture:gesture.intent||gesture.action,values:[]});
        groups.get(key).values.push({
          recognition:gesture.offset_ms,supply,pacing,
          dispatch:Math.max(0,sent.offset_ms-gesture.offset_ms-supply-pacing),
          feedback:feedback.offset_ms-sent.offset_ms,total:feedback.offset_ms,
          retries:trace.filter(e=>e.light===sent.light&&['output_retry','output_reconcile_retry'].includes(e.event)).length
        });
      }
    }
    return [...groups.values()];
  },
  _responseTrends(events,zone){
    const median=list=>{
      const sorted=[...list].sort((a,b)=>a-b),mid=Math.floor(sorted.length/2);
      return sorted.length%2?sorted[mid]:(sorted[mid-1]+sorted[mid])/2;
    };
    const ms=n=>Math.round(n)+' ms';
    const stages={recognition:this._t("Gesture recognition"),supply:this._t("Supply readiness"),
      pacing:this._t("Output spacing"),dispatch:this._t("Other time before dispatch"),feedback:this._t("HA feedback")};
    const cards=this._responseSamples(events).sort((a,b)=>Number(b.zone===zone)-Number(a.zone===zone))
      .map(({zone:key,light,state,fade,cold,gesture,values})=>{
        const times=values.map(v=>v.total),n=times.length,typical=median(times);
        const worst=values[times.indexOf(Math.max(...times))];
        const baseline=n>=6?median(times.slice(0,-3)):null;
        const slow=baseline!==null&&times.slice(-3).filter(t=>t>Math.max(2*baseline,baseline+250)).length>=2;
        const name=this._zones.find(z=>z.key===key)?.name||key;
        return `<details class="minor-details" data-trend>
          <summary>${esc(name)} · ${esc(light)} · ${gesture?esc(gesture)+' · ':''}${state.toUpperCase()} · ${ms(fade)}
          ${cold?' · '+this._html("Supply recovery"):''} · ${this._html("Median")} ${ms(typical)} (n=${n})
          ${slow?' · '+this._html("Repeated slowdown"):''}</summary>
          <p>${this._html("Last five, oldest first")} · ${times.slice(-5).map(ms).join(' → ')}</p>
          <p>${this._html("Slowest")} ${ms(Math.max(...times))} · ${this._html("Retries")} ${values.reduce((sum,v)=>sum+v.retries,0)}</p>
          ${Object.entries(stages).map(([field,label])=>`<div class="row"><span class="grow">${esc(label)}</span><code>${ms(median(values.map(v=>v[field])))} / ${ms(worst[field])}</code></div>`).join('')}
          <p>${this._html("Requested transition")} · ${ms(fade)}</p></details>`;
      });
    return `<details class="card" data-response-trends><summary>${this._html("Compare light response")}</summary>
      <p class="hint">${this._html("Input to matching HA state, selected light first. Each step shows the median / time during the slowest press. A requested fade can continue after HA reports ON. Use a guided lux test to check physical light.")}</p>
      <p class="hint">${this._html("A slowdown means at least two of the last three responses exceeded twice the earlier median and were over 250 ms above it. At least six samples are required.")}</p>
      ${cards.join('')||this._html("No complete press and response pairs in recent activity.")}</details>`;
  },
  _diagnose(key){
    if(!this._hass?.user?.is_admin||this._busy||this._learning||!this._zones.length||this.shadowRoot.querySelector('[data-diagnostics][open]'))return;
    const entry_id=this._entryId,dialog=document.createElement('dialog');
    this._diagnosticSelection??=new Map();
    const preferred=key||(this._mode==='zone'?this._zoneKey:'')||this._diagnosticSelection.get(entry_id);
    dialog.className='import-dialog';dialog.dataset.diagnostics='';
    dialog.setAttribute('aria-labelledby','diagnostic-title');
    dialog.innerHTML=`<header class="import-header"><h2 id="diagnostic-title">${this._html("Diagnostics")}</h2>
      <label class="field">${this._html("Light")}<select style="max-width:100%">${this._zones.map(z=>`<option value="${esc(z.key)}" ${preferred===z.key?'selected':''}>${esc(z.name)}</option>`).join('')}</select></label></header>
      <div class="import-body" style="overflow-wrap:anywhere"></div>
      <footer class="import-footer"><button class="btn" data-refresh>${this._html("Refresh")}</button><button class="btn" data-close>${this._html("Close")}</button></footer>`;
    this.shadowRoot.append(dialog);
    const select=dialog.querySelector('select'),body=dialog.querySelector('.import-body');
    let revision=0;
    const current=()=>this._entryId===entry_id&&this._hass?.user?.is_admin&&this._zones.find(z=>z.key===select.value);
    const blocked=()=>this._dirty||this._sharedDirty||this._visibilityDirty||this._learning||this._busy||this._sceneEdit||this._wizardStep!=null;
    const refresh=async()=>{
      const zone=current(),seq=++revision;
      if(!zone)return dialog.close();
      this._diagnosticSelection.set(entry_id,zone.key);
      const live=this._liveData(zone);
      const tool=(id,title)=>`<button type="button" class="btn" data-tool="${id}" ${blocked()?'disabled':''}>${esc(title)}</button>`;
      body.innerHTML=`<h3>${this._html("Read-only checks")}</h3>
        ${this._explainLight(zone,live)}
        ${live.outputs.map(o=>`<div class="live-detail">${this._haLink(o.id)} · ${esc(this._t(o.state))}</div>`).join('')}
        <div data-results aria-live="polite">${this._html("Loading…")}</div>
        <button type="button" class="btn" data-scan>${this._html("Configuration validation")}</button><div data-findings aria-live="polite"></div>
        <h3>${this._html("Tests and input learning")}</h3>
        <p class="hint">${this._html("Live tests can change physical lights. Review the plan before starting.")}</p>
        ${blocked()?`<p class="hint">${this._html("Uses saved settings only. Save any changes first.")}</p>`:''}
        <div class="inline" style="flex-wrap:wrap">${zone.lights?.length?tool('timing',this._t("Light diagnostics"))+tool('probe',this._t("Test one bulb")):''}
        ${tool('inputs',this._t("Open switch setup"))}</div>`;
      body.querySelectorAll('[data-live-action]').forEach(b=>b.replaceWith(b.textContent));
      const scan=body.querySelector('[data-scan]'),findings=body.querySelector('[data-findings]');
      scan.onclick=async()=>{
        scan.disabled=true;
        try{
          const data=await this._ws('conflicts',{entry_id});
          if(seq!==revision||!dialog.open||!current())return;
          findings.innerHTML=this._diagnosticFindings(data,new Set(live.outputs.map(o=>o.id)));
        }catch{findings.textContent=this._t("Configuration scan failed");}
        finally{scan.disabled=false;}
      };
      const results=body.querySelector('[data-results]');
      try{
        const data=await this._ws('activity',{entry_id});
        if(seq!==revision||!dialog.open||!current())return;
        const events=(data.events||[]).filter(e=>e.zone===zone.key).reverse();
        const zones=(data.zones||[]).filter(z=>z.key===zone.key);
        results.innerHTML=this._responseTrends(data.events||[],zone.key)+this._pressTiming(events)+this._outputFeedback(zones,true)+
          `<details class="card"><summary>${this._html("Activity history")} (${events.length})</summary>
          ${events.slice(0,30).map(e=>`<div class="live-detail">${esc(new Date(e.at).toLocaleTimeString(this._locale.language))} · ${esc(this._eventTitle(e))} ${esc(e.rule||'')}</div>`).join('')}</details>`;
      }catch{results.textContent=this._t("Could not load activity.");}
    };
    body.onclick=event=>{
      const button=event.target.closest('button'),zone=current();
      if(!zone||!button)return;
      if(button.dataset.moreInfo){
        const id=button.dataset.moreInfo;
        dialog.close();
        this.dispatchEvent(new CustomEvent('hass-more-info',{detail:{entityId:id},bubbles:true,composed:true}));
        return;
      }
      const tool=button.dataset.tool;
      if(!tool||blocked())return;
      if(tool==='inputs'){
        dialog.close();
        this._chooseZone(zone.key);
        const inputs=this.shadowRoot.getElementById('lightlayer-inputs');
        if(inputs){inputs.open=true;inputs.scrollIntoView({block:'start'});}
      }else if(zone.lights?.length){
        if(tool==='probe')this._probeDialog(zone);
        else if(tool==='timing')this._timingDialog(zone);
      }
    };
    select.onchange=refresh;
    dialog.querySelector('[data-refresh]').onclick=refresh;
    dialog.querySelector('[data-close]').onclick=()=>{dialog.close();dialog.remove();};
    dialog.onclose=()=>dialog.remove();
    dialog.showModal();
    return refresh();
  },
  _diagnosticFindings(data,outputs){
    const paths=(data.paths||[]).filter(p=>outputs.has(p.target));
    const links=(data.automations||[]).filter(a=>a.targets.some(t=>outputs.has(t.entity))).map(a=>this._haLink(a.automation));
    const count=(label,n)=>`<div class="live-detail">${esc(label)} · ${n}</div>`;
    return (data.status==='available'?'':`<p>${this._html("HA automation inspection was incomplete. Other checks remain available.")}</p>`)+
      count(this._t("Automation candidates"),links.length)+links.join(' ')+
      count(this._t("Overlapping outputs"),(data.collisions||[]).filter(row=>outputs.has(row.entity)).length)+
      count(this._t("Unavailable"),(data.unavailable||[]).filter(id=>outputs.has(id)).length)+
      this._conflictPaths({paths,truncated:data.truncated})+
      `<p class="hint">${this._html("References can be triggers or conditions. Script and scene paths show possible actions. Dynamic targets and groups may be incomplete.")}</p>`;
  },
  // Topology describes wiring, not a second command to a supply on each gesture.
  _wiringTargets(z,render=id=>this._entityPill(id)){
    const lights=z.lights||[],relays=z.relay_outputs||[];
    let branches=z.branches||[];
    if(!branches.length){
      if(lights.length&&relays.length>1){
        return this._graphItem(this._t("Supply connections unknown"))+[...relays,...lights].map(render).join('');
      }
      branches=relays.length?relays.map(relay=>({relay,lights,keep:z.keep_relay_power})):lights.length?[{lights}]:[];
    }
    return branches.map(({name,relay,lights:bulbs=[],keep},i)=>{
      const supply=relay&&bulbs.length;
      const role=supply?(keep?this._t("Supply relay · kept on"):this._t("Supply relay")):
        relay?this._t("Switches the light"):this._t("Direct smart light");
      const label=name===this._entityName(relay||bulbs[0])?'':name;
      const title=[branches.length>1?String(i+1):'',label,role].filter(Boolean).join(' · ');
      const children=bulbs.map(id=>`<span class="wire-load">${render(id)}</span>`).join('');
      return `<span class="wire-branch"><span class="wire-title">${esc(title)}</span>
        ${supply?`<span class="wire-pair">${render(relay)}<span class="wire-fed">${children}</span></span>`:relay?render(relay):children}</span>`;
    }).join('')||`<small>${this._html("No outputs")}</small>`;
  },
  _linkedDestination(action,z){
    if(action.type==='set_home_mode')return action.home_mode||this._targetLabel(action.type);
    if(action.type==='room_scene')return this._entry?.room_scenes?.find(s=>s.id===action.room_scene_id)?.name||action.room_scene_id||this._t("Scenes");
    return z?.behaviors?.find(b=>b.id===action.behavior_id)?.name||action.behavior_id||this._targetLabel(action.type);
  },
  _sharedWiring(rule){
    const groups=this._ruleKeys(rule).map(key=>{
      const z=this._zones.find(z=>z.key===key);
      return z?this._graphItem(z.name,[this._areaName(this._entry?.entity_areas?.[key])])+this._wiringTargets(z):'';
    }).join('');
    return this._actionTargets(rule,(rule.all_lights?this._graphItem(this._t("All lights (including future lights)")):'')+groups||this._graphItem(this._t("No target light")));
  },
  _conflictPaths(data){
    const paths=(data.paths||[]).filter(p=>p.reason!=='action'||p.path.length>1||!p.path[0].startsWith('automation.'));
    const trace=data.trace_entities||[];
    if(!paths.length&&!trace.length&&!data.truncated)return '';
    const reasons={
      reference:this._t("Possible reference · action unconfirmed"),
      action:this._t("Action target"),scene:this._t("Scene member"),
      outside:this._t("Scene also affects a different room"),
      dynamic:this._t("Action or target could not be determined"),
      unresolved:this._t("Target could not be resolved"),
      cycle:this._t("Circular call"),depth:this._t("Call depth limit"),
      adaptive:this._t("Adaptive Lighting active")
    };
    const link=id=>`<button class="quick-link" data-more-info="${esc(id)}" title="${this._html("Open HA entity details")}">${esc(id)} ↗</button>`;
    return `<details class="card"><summary>${this._html("Related actions and possible conflicts")} (${paths.length})</summary>
      ${data.truncated?`<p class="hint">${this._html("Scan limit reached. Some paths are missing.")}</p>`:''}
      ${paths.map(p=>`<article class="rule-card"><b>${esc(reasons[p.reason]||p.reason)}</b>
        ${p.reason==='dynamic'?`<p class="hint">${this._html("Some actions or targets depend on values available only at runtime. Check the linked action if you suspect a conflict. This finding alone does not confirm one.")}</p>`:''}
        <div>${[...p.path,p.target].filter(Boolean).map(link).join(' → ')}</div></article>`).join('')}
      ${trace.length?`<h3>TraceLayer</h3>${trace.map(link).join(' ')}`:''}</details>`;
  },
  _connectionPaths(){
    const paths=[],areas=this._entry?.entity_areas||{};
    const outputs=z=>[...(z.lights||[]),...(z.relay_outputs||[])];
    const controls=this._entry?.standalone_controls||[];
    const sources=new Map(this._ruleSources.map(s=>[s.id,s.source]));
    const add=(z,name,source,action,ids,type,{input,gesture,enabled=true,index=-1,whole=false,linked=[],kinds=['light'],standalone=false}={})=>{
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
      paths.push({z,name,source,whole,linked,action:[gestureLabel,action,event?this._targetLabel('event'):''].filter(Boolean).join(' · '),
        ids:[...new Set(ids.filter(Boolean))],categories,index,standalone,enabled:enabled&&z.management_enabled!==false});
    };
    const rule=(z,r,index=-1,standalone=false)=>{
      const t=r.trigger||{},input=(z.sources||[]).find(s=>this._sourceId(s)===t.source)||sources.get(t.source);
      const id=t.entity_id||input?.entity_id||input?.device_id||input?.topic||t.event_type||t.at||t.mode||t.source||t.type;
      const source={id,name:input?this._sourceTitle(input):t.entity_id?this._entityName(id):id};
      const kinds=[],ids=[],linked=[];
      for(const a of [r.action,...r.extra_actions||[]].filter(Boolean)){
        const key=a.type?.startsWith('relay_')?'relay':a.type;
        if(['automation','script','scene','relay'].includes(key)){
          kinds.push(key);ids.push(a[key+'_entity']);
        }else if(['room_scene','set_home_mode','activate_behavior','cancel_behavior'].includes(key)){
          kinds.push(key);linked.push(this._linkedDestination(a,z));
        }
        else if(!standalone){kinds.push('light');ids.push(...outputs(z));}
      }
      if(t.type==='media')source.name=[t.entity_id?source.name:this._t("Media playback"),t.playback,t.media_source].filter(Boolean).join(' · ');
      add(z,r.name,source,this._assignedAction(r),ids,index>=0?this._t("Shared behavior"):this._t("Local behavior"),
        {input,gesture:t.gesture,enabled:r.enabled!==false,index,kinds,standalone,linked,whole:kinds.includes('light')});
    };
    for(const z of [...this._zones,...controls]){
      const standalone=controls.includes(z);
      for(const x of this._inputAssignments(z)){
        const s=x.source,fallback=!standalone&&x.fallback;
        if(!fallback&&(!s.expose_gestures||x.local.length||x.routed.length))continue;
        add(z,this._t("Physical input"),{id:s.entity_id||s.device_id||s.topic,name:this._sourceTitle(s)},
          fallback?this._defaultAction(s,x.gesture):'',fallback?outputs(z):[],this._t("Physical input"),
          {input:s,gesture:x.gesture,standalone,whole:fallback,kinds:fallback?['light']:[]});
      }
      for(const r of z.rules||[])rule(z,r,-1,standalone);
      if(standalone)continue;
      for(const r of z.behaviors||[]){
        const motion=r.type==='motion',id=motion?r.motion_entity:['sunrise','sunset'].includes(r.trigger)?'sun.sun':r.entity_id;
        const type=motion?this._t("Occupancy + fades"):r.type==='wake_up'?this._t("Wake up"):r.type;
        for(const sensor of [id,...(motion?r.motion_additional||[]:[])])
          add(z,r.name,{id:sensor,name:sensor?this._entityName(sensor):r.trigger||this._t("Choose sensor")},motion||r.type==='wake_up'?type:r.effect,r.target?[r.target]:outputs(z),type,{whole:!r.target,enabled:r.enabled!==false});
      }
      if(z.wakeup_alarm_entity)add(z,this._t("Wake up"),{id:z.wakeup_alarm_entity,name:this._entityName(z.wakeup_alarm_entity)},this._t("Sunrise"),outputs(z),this._t("Wake up"),{whole:true});
      if(z.alert_sensor_entity&&z.alert_light_entity)add(z,this._t("Alert"),{id:z.alert_sensor_entity,name:this._entityName(z.alert_sensor_entity)},this._t("Warning effect"),[z.alert_light_entity],this._t("Alert"));
      add(z,this._t("Virtual light"),{id:'virtual:'+z.key,name:z.name+this._t(" · virtual light")},this._t("Dashboard / HA service"),outputs(z),this._t("Virtual light"),{whole:true});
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
      words.every(w=>fold([r.name,r.source.name,r.source.id,r.action,r.z.name,...r.linked,...(r.whole?r.z.branches||[]:[]).map(b=>b.name),...r.ids,...r.ids.map(e=>this._entityName(e))].join(' ')).includes(w)));
    const fields=keys.map(k=>this._multi('map-'+k,labels[k],[...available[k]],filters[k],values=>{
      this._pathFilters[k]=values;this._render();
    })).join('');
    const toolbar=`<label>${this._html("Group by")} <select id="map-group"><option value="">${this._html("None")}</option>${keys.map(k=>`<option value="${k}" ${group===k?'selected':''}>${esc(labels[k])}</option>`).join('')}</select></label>`;
    const filterPanel=`<details id="map-filters"><summary>${this._html("Filters")} ${active.map(k=>`<span class="tag">${esc(labels[k])} (${filters[k].length})</span>`).join(' ')}</summary><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,210px),1fr));gap:8px">${fields}</div></details>`;

    const node=(id,name,sub)=>`<button class="map-node ${focus===id?'focused':''}" data-map-focus="${esc(id||'')}" title="${this._html("Show all connections for this item")}"><b>${esc(name)}</b><small>${esc(sub||id||'')}</small></button>`;
    const destinations=r=>{
      const output=id=>node(id,this._entityName(id),id);
      const wired=new Set(r.whole?[...(r.z.lights||[]),...(r.z.relay_outputs||[])]:[]);
      return (r.whole?this._wiringTargets(r.z,output):'')+r.ids.filter(id=>!wired.has(id)).map(output).join('')+[...new Set(r.linked)].map(name=>this._graphItem(name)).join('');
    };
    const renderPath=r=>`<div class="map-route ${r.enabled?'':'map-disabled'}">${node(r.source.id,r.source.name,r.source.id)}<div class="map-arrow">→</div><div class="map-step"><b>${esc(r.name)}</b><small>${esc(r.action)}${r.enabled?'':this._t(" · Disabled")}</small>${r.index>=0?`<button class="quick-link" data-map-rule="${r.index}">${this._html("Edit rule")}</button>`:''}</div><div class="map-arrow">→</div><div>${node(r.z.key,r.z.name,r.categories.area[0][1]||this._t("Unassigned"))}${r.standalone?`<button class="quick-link" data-action="edit-standalone" data-key="${esc(r.z.key)}">${this._html("Edit")}</button>`:`<button class="quick-link" data-zone="${esc(r.z.key)}">${this._html("Configure light")}</button>`}</div><div class="map-arrow">→</div><div>${destinations(r)||`<span class="small">${this._html("No targets")}</span>`}</div></div>`;

    const grouped=new Map();
    if(group)for(const path of hits)for(const [id,title] of path.categories[group]){
      if(!grouped.has(id))grouped.set(id,{title,paths:[]});
      grouped.get(id).paths.push(path);
    }
    const rows=group?[...grouped.values()].map(({title,paths})=>`<details class="path-group" open><summary><strong>${esc(title)} (${paths.length})</strong></summary>${paths.map(renderPath).join('')}</details>`).join(''):hits.map(renderPath).join('');
    return `<div class="page-title"><div><span class="eyebrow">${this._html("DEPENDENCY EXPLORER")}</span><h1>${this._html("Connections")}</h1><p>${this._html("Trace every configured path from input to output. Click a device or light to isolate its connections.")}</p></div><button class="btn" data-action="refresh-view">${this._html("Refresh states")}</button></div><div class="card"><div class="filterbar"><input id="map-search" type="search" value="${esc(query)}" placeholder="${this._html("Search devices, lights, behaviors…")}">${toolbar}<button class="btn" data-action="map-clear">${this._html("Clear filters")}</button></div>${filterPanel}${group==='target'&&hits.some(r=>r.categories.target.length>1)?`<p class="hint">${this._html("A path with several actions appears in each matching group. It still runs once.")}</p>`:''}${focus?`<p class="hint">${this._html("Focused on")} <b>${esc(this._entityName(focus))}</b> · <button class="quick-link" data-action="map-unfocus">${this._html("Show all")}</button></p>`:''}<div class="map-head"><span>${this._html("Input / trigger")}</span><span>${this._html("Action / rule")}</span><span>${this._html("Light")}</span><span>${this._html("Outputs")}</span></div><div id="map-rows">${rows||`<div class="empty">${routes.length?this._html("No matching connections."):this._html("No connections configured yet.")}</div>`}</div><p class="small">${this._html("{4} of {5} configured paths · Disabled rules are shown dimmed. Scenes may control additional targets outside this graph.",{4:(hits.length),5:(routes.length)})}</p></div>`;
  }
};}
