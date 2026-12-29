/* Guided diagnostics stay outside the normal editor. */
export function guidedView(esc){
  // Lovelace may reorder object keys. Array order and value types are significant.
  function sameJson(a,b){
    if(a===b)return true;
    if(!a||!b||typeof a!=='object'||typeof b!=='object'||Array.isArray(a)!==Array.isArray(b))return false;
    const keys=Object.keys(a);
    return keys.length===Object.keys(b).length&&keys.every(k=>Object.hasOwn(b,k)&&sameJson(a[k],b[k]));
  }
  return {
  _builderView(){
    const b=this._builder;
    if(!b||b.id!==this._entryId)return `<button class="btn" data-action="builder-open">${this._html("Dashboard builder")}</button>`;
    const o=b.options,ready=!!customElements.get('lightlayer-household-card');
    const btn=(id,label,disabled=false)=>`<button class="btn" data-action="builder-${id}" ${disabled||b.pending?'disabled':''}>${label}</button>`;
    return `<div class="page-title"><h1>${this._html("Dashboard builder")}</h1></div>
      <div class="card"><div class="grid cols2"><label class="field">${this._html("View title")}<input data-builder="title" maxlength="80" value="${esc(o.title)}"></label>
      <label class="field">${this._html("FloorLayer path (optional)")}<input data-builder="floor" placeholder="/floor-layer/home" value="${esc(o.floor)}"></label></div>
      <p><label><input type="checkbox" data-builder="compact" ${o.compact?'checked':''}> ${this._html("Compact controls")}</label></p>
      <p><label><input type="checkbox" data-builder="dynamic" ${o.dynamic?'checked':''}> ${this._html("All lights including future additions")}</label></p>
      ${o.dynamic?'':this._multi('dashboard',this._t("Lights"),this._zones.map(z=>[z.key,z.name,'',!this._entry.light_entity_ids?.[z.key]]),o.keys,keys=>{
        o.keys=keys;b.view=null;this._render();
      })}
      <p>${btn('preview',this._html("Preview view"))}</p>
      ${ready?'':`<p class="hint">${this._html("Load the Household card as a dashboard resource and refresh. YAML export is still available.")} <code>/lightlayer_frontend/household-card.js?v=1.2.0b1</code></p>`}
      ${b.view?`<section id="view-review">
        <div style="max-width:390px;margin:auto" inert><div id="view-demo"></div>${o.floor?`<p>FloorLayer → ${esc(o.floor)}</p>`:''}</div>
        <details><summary>YAML</summary><pre style="white-space:pre-wrap;overflow-wrap:anywhere">${esc(this._viewYaml(b.view))}</pre></details>
        ${btn('export',this._html("Download YAML"))}
        ${b.dashboards.length?`<label class="field">${this._html("Storage dashboard")}<select id="view-board">${b.dashboards.map(path=>`<option value="${esc(path)}">${esc(path)}</option>`).join('')}</select></label>
        ${btn('create',this._html("Add view"),!ready||!this._hass.user?.is_admin)}`:`<p>${this._html("No editable dashboard available.")}</p>`}</section>`:''}
      ${b.receipt?`<p><a href="/${esc(b.receipt.dashboard)}/${esc(b.receipt.view.path)}">${esc(b.receipt.view.title)} ↗</a> ${btn('undo',this._html("Undo last view"))}</p>`:''}</div>`;
  },
  _viewYaml(view){
    const lines=['title: '+JSON.stringify(view.title),'cards:'];
    for(const card of view.cards){
      lines.push('  - type: '+JSON.stringify(card.type));
      for(const [key,value] of Object.entries(card))if(key!=='type')lines.push('    '+key+': '+JSON.stringify(value));
    }
    return lines.join('\n')+'\n';
  },
  _bindBuilder(){
    if(this._mode!=='builder')return;
    const b=this._builder,root=this.shadowRoot;
    if(!b||b.id!==this._entryId)return;
    for(const el of root.querySelectorAll('[data-builder]'))el.oninput=()=>{
      const key=el.dataset.builder;
      if(key)b.options[key]=el.type==='checkbox'?el.checked:el.value;
      b.view=null;root.getElementById('view-review')?.remove();
      if(key==='dynamic')this._render();
    };
    const host=root.getElementById('view-demo');
    if(!host||!b.view)return;
    if(customElements.get('lightlayer-household-card')){
      const card=document.createElement('lightlayer-household-card');
      card.setConfig(b.view.cards[0]);card.hass=this._hass;host.append(card);
    }else{
      const names=this._zones.filter(z=>b.options.dynamic||b.options.keys.includes(z.key)).map(z=>z.name);
      host.innerHTML=`<h2>${esc(b.view.title)}</h2>${names.map(name=>`<div class="row">${esc(name)} ${b.options.compact?'':' · ◯ ━━━'}</div>`).join('')}`;
    }
  },
  async _llBoards(){
    const rows=await this._hass.callWS({type:'lovelace/dashboards/list'});
    if(!Array.isArray(rows))throw Error(this._t("No editable dashboard available."));
    return rows.filter(x=>x.mode==='storage'&&/^[a-zA-Z0-9_-]+$/.test(x.url_path||''));
  },
  async _boardConfig(url_path){
    const config=await this._hass.callWS({type:'lovelace/config',url_path});
    if(!Array.isArray(config?.views))throw Error(this._t("No editable dashboard available."));
    return config;
  },
  async _boardReferences(report,old){
    const audit=old===undefined;
    const warn=source=>{
      const reason=this._t("Dashboard scan incomplete");
      if(audit)report.warnings.push(source+' · '+reason);
      else report.manual.push({source,location:'',reason});
    };
    try{
      const boards=await this._llBoards();
      const registry=audit?new Map((await this._hass.callWS({type:'config/entity_registry/list'})).map(r=>[r.entity_id,r])):null;
      let budget=60000,remaining=500;
      for(const {url_path} of boards){
        const source='Dashboard: '+url_path;
        const walk=(value,path,key,depth)=>{
          if(--budget<0||remaining<=0||depth>64)throw Error();
          if(value&&typeof value==='object'){
            for(const [k,v] of Object.entries(value)){
              const location=path+'/'+k;
              if(!audit&&k===old)walk(k,location,k,depth+1);
              walk(v,location,Array.isArray(value)?key:k,depth+1);
            }
          }else if(typeof value==='string'){
            if(!audit){
              if(value.split(/[^a-zA-Z0-9_.]+/).some(token=>{
                const id=token.replace(/^states[.]/,'');
                return id===old||id.startsWith(old+'.');
              })){
                report.manual.push({source,location:path,reason:old});remaining--;
              }
            }else if(['entity','entity_id','entities','source_entity','scene_entity','script_entity','automation_entity'].includes(key)){
              for(const entity_id of value.split(',').map(s=>s.trim())){
                if(!/^[a-z_]+\.[a-z0-9_]+$/.test(entity_id))continue;
                const item=registry.get(entity_id);
                if(item?.disabled_by||(!item&&!this._hass.states[entity_id])){
                  if(remaining--<=0)throw Error();
                  if(report.items.length<500)report.items.push({source,location:path,entity_id,status:item?'Disabled':'Not found'});
                  report.total++;
                }
              }
            }
          }
        };
        try{walk(await this._boardConfig(url_path),'','',0);}
        catch{warn(source);}
        if(budget<0||remaining<=0)break;
      }
    }catch{warn('Lovelace');}
    return report;
  },
  async _changeBoard(b,dashboard,options,undo){
    const stale=()=>{throw Error(this._t("Dashboard or preview changed. Review again."));};
    if(!this._hass.user?.is_admin||!(await this._llBoards()).some(x=>x.url_path===dashboard))stale();
    const config=await this._boardConfig(dashboard);
    const views=config.views.slice();
    let preview;
    if(undo){
      const {receipt}=await this._ws('dashboard_view',{operation:'list',entry_id:b.id});
      if(!receipt||receipt.dashboard!==dashboard||!sameJson(receipt,b.receipt))stale();
      preview=receipt.view;
      const matches=views.filter(v=>v.path===preview.path);
      if(!/^lightlayer-[a-f0-9]{32}$/.test(preview.path)||matches.length!==1||!sameJson(matches[0],preview))stale();
      views.splice(views.indexOf(matches[0]),1);
    }else{
      const {view}=await this._ws('dashboard_view',{operation:'preview',entry_id:b.id,options});
      if(!view||!sameJson(view,b.view))stale();
      const id=Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('');
      preview={...view,path:'lightlayer-'+id};
      views.push(preview);
    }
    const latest=await this._boardConfig(dashboard);
    if(b!==this._builder||this._entryId!==b.id||!sameJson(config,latest))stale();
    await this._hass.callWS({type:'lovelace/config/save',url_path:dashboard,config:{...latest,views}});
    b.view=null;
    try{
      return await this._ws('dashboard_view',{entry_id:b.id,operation:undo?'forget':'remember',options,dashboard,preview,confirmed:true});
    }catch{
      b.receipt=null;
      throw Error(this._t("Dashboard saved. Undo unavailable. Check the dashboard before retrying."));
    }
  },
  async _builderAction(op){
    if(!this._entryId||this._builder?.pending)return;
    if(op==='open'){
      this._global('builder');
      if(this._mode!=='builder')return;
      this._builder={id:this._entryId,options:{title:this._t("Home lighting"),floor:'',dynamic:true,compact:false,keys:[]},dashboards:[]};
      op='list';
    }
    const b=this._builder;
    if(!b||b.id!==this._entryId)return;
    if(op==='export'){
      const a=document.createElement('a');
      a.href=URL.createObjectURL(new Blob([this._viewYaml(b.view)],{type:'application/yaml'}));
      a.download='lightlayer-view.yaml';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);return;
    }
    const write=op==='create'||op==='undo',undo=op==='undo';
    const dashboard=undo?b.receipt.dashboard:this.shadowRoot.getElementById('view-board')?.value;
    if(write&&!window.confirm((undo?this._t("Remove this unchanged view?"):this._t("Add a new view to this dashboard?"))+' '+dashboard+' / '+(undo?b.receipt.view.title:b.view.title)))return;
    const options=this._clone(b.options);
    b.pending=true;this._error='';
    try{
      const result=write?await this._changeBoard(b,dashboard,options,undo):
        await this._ws('dashboard_view',{entry_id:b.id,operation:op,options});
      if(op==='list'){
        try{result.dashboards=(await this._llBoards()).map(x=>x.url_path);}
        catch{result.dashboards=[];}
        try{
          const resources=await this._hass.callWS({type:'lovelace/resources'});
          result.registered=resources.some(x=>x.type==='module'&&x.url?.split('?')[0]==='/lightlayer_frontend/household-card.js');
        }catch{result.registered=false;}
      }
      if(result.registered&&!customElements.get('lightlayer-household-card')){
        try{await import('./household-card.js?v=1.2.0b1');}catch{/* Export remains usable. */}
      }
      if(op!=='preview'||JSON.stringify(b.options)===JSON.stringify(options))Object.assign(b,result);
      if(write)b.view=null;
    }catch(err){this._error=err.message||String(err);}
    finally{b.pending=false;this._render();}
  },
  _offerSetup(){
    const e=this._entry,s=e?.initial_setup;
    return s?.version===1&&(s.state==='active'||(s.state==='new'&&!this._zones.length&&
      !e.standalone_controls?.length&&!e.shared_behaviors?.length&&!e.lighting_schemes?.length));
  },
  _starter(reset=false){
    if(reset||this._starterData?.entry!==this._entryId){
      this._starterData={entry:this._entryId,name:'',preset:'',policy:'review',scheme_id:'',
        schedule_mode:'fixed',schedule_periods:[],schedule_interpolation:'step',
        schedule_sensor:'',schedule_low:20,schedule_high:200,schedule_margin:5,
        set_color_temperature:true,profile_apply_mode:'on_turn_on',
        fade_strategy:'auto',delay_ms:0,reverse_off:true,fade_in:2,fade_out:.6,
        day_start:'07:00',evening_start:'18:00',night_start:'22:00',
        day_brightness:this._defaults.day_brightness??85,evening_brightness:this._defaults.evening_brightness??45,night_brightness:this._defaults.night_brightness??15,day_kelvin:4000,evening_kelvin:3000,night_kelvin:2200};
      const saved=this._entry?.initial_setup?.starter;
      if(!reset&&saved){
        Object.assign(this._starterData,this._clone(saved));
        if(saved.scheme_id&&!this._sharedProfiles.some(p=>p.id===saved.scheme_id))this._starterData.scheme_id='';
      }
    }
    return this._starterData;
  },
  _starterOptions(){
    const a=this._starter(),v=this._visibilityDraft||(this._visibilityDraft=this._clone(this._visibilityPolicy()));
    const select=(id,options,value)=>`<select id="${id}">${options.map(([k,label])=>`<option value="${k}" ${value===k?'selected':''}>${label}</option>`).join('')}</select>`;
    const hint={zone:this._html("Each managed light decides which outputs to hide."),visible:this._html("Keep the original entities available in the HA interface."),hide:this._html("Hide original entities in HA. LightLayer still controls them. Individual exceptions are kept.")};
    return `<label class="field">${this._html("Device visibility")}${select('vis-default',[['visible',this._html("Keep all used entities visible")],['hide',this._html("Hide all used entities")],['zone',this._html("Use individual light settings (legacy)")]],v.default)}</label>
      <p class="hint">${hint[v.default]}</p>
      <label class="field">${this._html("Switch recipe updates")}${select('starter-policy',[['review',this._html("Review updates first")],['custom',this._html("Keep my mapping")]],a.policy)}</label>
      <p class="hint">${this._html("Recipes map switch events to buttons. Review changes before applying them or keep a fixed copy. Existing mappings stay unchanged.")}</p>`;
  },
  _starterScheme(){
    const a=this._starter();
    const source=this._sharedProfiles.length?`<label class="field">${this._html("Lighting scheme source")}
      <select data-start-key="scheme_id"><option value="">${this._html("New scheme")}</option>
      ${this._sharedProfiles.map(p=>`<option value="${esc(p.id)}" ${p.id===a.scheme_id?'selected':''}>${esc(p.name)}</option>`).join('')}</select></label>`:'';
    const shared=this._sharedProfiles.find(p=>p.id===a.scheme_id);
    if(shared)return source+this._schedulePreview(shared.settings);
    const choices=[['',this._html("Standard")],...this._examples().map((r,i)=>[String(i),r[0]]),['custom',this._html("Custom")]];
    const start=`${source}<div class="grid cols2"><label class="field">${this._html("Room preset")}
      <select id="starter-preset">${choices.map(([id,n])=>`<option value="${id}" ${a.preset===id?'selected':''}>${n}</option>`).join('')}</select></label>
      <label class="field">${this._html("New shared scheme (leave blank for custom)")}<input maxlength="90" data-start-key="name" value="${esc(a.name)}"></label></div>`;
    const hint=`<p class="hint">${this._html("Save and resume later keeps your scheme and switch preferences. Setup is complete when you save a light or choose Finish and configure later.")}</p>`;
    if(a.preset!=='custom')return start+`<p>${this._html("Use this preset as shown or choose Custom to adjust it.")}</p>`+this._schedulePreview(a)+hint;
    return start+this._schemeControls(a,'starter')+
      `<details id="starter-preview"><summary>${this._html("Preview")}</summary><div data-starter-preview>${this._schedulePreview(a)}</div></details>`+hint;
  },
  _checkSchemeFields(editor){
    for(const field of editor.querySelectorAll('input,select')){
      if(field.matches('[data-lux-field],[data-period-field],input[data-feedback]'))field.required=true;
      if(!field.checkValidity()){
        for(let parent=field.closest('details');parent;parent=parent.parentElement?.closest('details'))parent.open=true;
        field.reportValidity();return false;
      }
    }
    return true;
  },
  _schemeError(a){
    const lux=a.lux_control;
    if(lux?.sensor&&((lux.minimum??5)>(lux.maximum??100)||(lux.band??20)>=(lux.target??300)))
      return this._t("Check the brightness range and lux deadband");
    if(a.schedule_periods?.length){
      const names=new Set(),slots=new Set(),days=new Set();
      const error=this._t("Use unique period names and starts, select weekdays for each period and cover all seven days.");
      for(const p of a.schedule_periods){
        const name=p.name.trim().toLowerCase();
        if(!name||names.has(name)||!p.weekdays.length)return error;
        names.add(name);
        for(const d of p.weekdays){
          const slot=[d,p.anchor,p.anchor==='clock'?p.time:p.offset].join('/');
          if(slots.has(slot))return error;
          slots.add(slot);days.add(d);
        }
      }
      return days.size===7?'':error;
    }
    if(new Set([a.day_start,a.evening_start,a.night_start].map(t=>String(t).slice(0,5))).size!==3)return this._t("Another period already starts at that time.");
    if(a.schedule_mode==='illuminance'){
      const {schedule_low:l,schedule_high:h,schedule_margin:m}=a;
      if(m>=1e9||[l,h].some(v=>typeof v==='number'&&v<=m)||(typeof l==='number'&&typeof h==='number'&&l+2*m>=h))
        return this._t("Use positive, increasing lux thresholds and a smaller hysteresis");
    }
    return '';
  },
  _bindStarter(){
    const root=this.shadowRoot;
    if(!root.querySelector('#setup-guide'))return;
    const a=this._starter(),preset=root.getElementById('starter-preset'),policy=root.getElementById('starter-policy');
    if(preset)preset.onchange=()=>{
      if(preset.value==='custom'){a.preset='custom';this._render();return;}
      if(a.preset==='custom'&&!window.confirm(this._t("Replace your custom settings with this preset?"))){preset.value=a.preset;return;}
      const {name,policy}=a;
      Object.assign(this._starter(true),{name,policy,preset:preset.value});
      if(!preset.value){this._render();return;}
      const ex=this._examples()[Number(preset.value)];
      ['day','evening','night'].forEach((k,i)=>this._starter()[k+'_brightness']=ex[i+1]);
      this._render();
    };
    if(policy)policy.onchange=()=>{a.policy=policy.value;};
    root.querySelectorAll('[data-start-key]').forEach(x=>x.oninput=()=>{
      a[x.dataset.startKey]=x.type==='checkbox'?x.checked:x.type==='number'?Number(x.value):x.value;
      if(['schedule_mode','scheme_id','profile_apply_mode','set_color_temperature'].includes(x.dataset.startKey))this._render();
      else if(x.value&&/_(brightness|kelvin)$/.test(x.dataset.startKey)){
        const preview=root.querySelector('[data-starter-preview]');
        if(preview)preview.innerHTML=this._schedulePreview(a);
      }
    });
  },
  _setupSteps(){
    return [
      {id:'welcome',title:this._html("Welcome to LightLayer"),body:()=>`
        <p>${this._html("One managed light brings bulbs, a power relay and wall buttons together. Use the managed light on your dashboard and in automations.")}</p>
        <p>${this._html("A button chooses what happens. A lighting scheme sets the brightness and warmth. Shared behaviors can control several lights at once.")}</p>
        <p class="hint">${this._html("Start with one room or preview a LightLayer JSON backup before importing.")}</p>
        <button class="btn" data-action="choose-backup" data-entry-id="${esc(this._entryId)}">${this._html("Import existing LightLayer settings")}</button>
        <input hidden type="file" accept="application/json,.json" data-import-controller="${esc(this._entryId)}">`},
      {id:'visibility',title:this._html("Controller defaults"),body:()=>this._starterOptions()},
      {id:'summary',title:this._html("Your first lighting scheme"),body:()=>this._starterScheme()}
    ];
  },
  _setupView(){
    const steps=this._setupSteps(),s=this._entry?.initial_setup;
    const i=Math.max(0,steps.findIndex(x=>x.id===s?.step)),step=steps[i];
    const btn=(id,label,primary=false)=>`<button class="btn ${primary?'primary':''}" data-action="setup-${id}" ${this._busy?'disabled':''}>${label}</button>`;
    return `<section class="card" id="setup-guide"><p>${this._html("Step {0} of {1}",{0:i+1,1:steps.length})}</p>
      <h1 tabindex="-1">${step.title}</h1>${step.body()}
      <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:16px">
      ${i?btn('back',this._html("Back")):''}
      ${step.id==='summary'?btn('guided',this._html("Add a light with guidance"),true)+btn('normal',this._html("Add light normally"))+btn('later',this._html("Save and resume later"))+btn('finish',this._html("Finish and configure later")):
        btn('next',step.id==='welcome'?this._html("Start setup"):this._visibilityDirty?this._html("Apply visibility and continue"):this._html("Next"),true)+btn('skip',this._html("Skip for now"))}
      </div></section>`;
  },
  async _saveCursor(step,state='active',imported=this._entry.initial_setup?.imported===true){
    const entry=this._entry,progress={version:1,step,state,imported};
    if(state!=='completed'){
      const {entry:owner,...starter}=this._starter();
      progress.starter=this._clone(starter);
    }
    await this._ws('initial_setup',{entry_id:entry.id,previous:entry.initial_setup||{},progress});
    entry.initial_setup=progress;
  },
  async _setupAction(action,button){
    if(this._busy)return;
    const id=action.slice(6);
    if(id==='tour'){
      this._tour=!this._tour;this._render();
      this.shadowRoot.querySelector('#wizard-step-content h2')?.focus();return;
    }
    if(id==='example')return this._applyExample(button);
    if(id==='open'){
      this._global('setup');
      if(this._mode!=='setup')return;
    }
    const s=this._entry.initial_setup,steps=this._setupSteps();
    const i=Math.max(0,steps.findIndex(x=>x.id===s?.step));
    if(this._visibilityDirty){
      if(id==='next'){
        await this._act('vis-save');
        if(this._visibilityDirty||this._error)return;
      }else if(!this._guardEdits())return;
      this._visibilityDraft=null;this._visibilityDirty=false;
    }
    const leave=['guided','normal','finish','later','skip'].includes(id);
    if(['guided','normal','later'].includes(id)){
      if(!this._checkSchemeFields(this.shadowRoot.querySelector('#setup-guide')))return;
      const starter=this._starter();
      this._error=starter.scheme_id?'':this._schemeError(starter);
      if(this._error){this._render();return;}
    }
    const target=id==='open'&&(s?.state==='completed'||(s?.state==='skipped'&&s.step!=='summary'))?0:i+(id==='next'?1:id==='back'?-1:0);
    this._busy=true;
    try{
      await this._saveCursor(steps[target].id,id==='finish'?'completed':['skip','later'].includes(id)?'skipped':'active',target>0&&!!s?.imported);
    }finally{this._busy=false;}
    if(id==='finish'||id==='later')this._starterData=null;
    if(leave)this._global('dashboard');
    if(id==='guided'||id==='normal'){
      const {entry,preset,policy,name,...values}=this._starter();
      for(const k of ['day_start','evening_start','night_start'])if(values[k].length===5)values[k]+=':00';
      this._newZone(id==='guided');
      if(values.schedule_periods.length&&values.schedule_mode==='illuminance')values.schedule_mode='fixed';
      Object.assign(this._draft,values.scheme_id?{scheme_id:values.scheme_id}:values);
      this._starterDraft=this._draft;this._starterPolicy=policy;this._newScheme=values.scheme_id?'':name.trim();
      this._starterData=null;this._render();
    }
    else{this._render();this.shadowRoot.querySelector('#setup-guide h1')?.focus();}
  },
  _tourPanel(step){
    const d=this._draft;
    const tips=[
      this._html("Name the dashboard light and choose its room. This does not rename your bulbs."),
      this._html("Choose the actual outputs. A supply relay powers bulbs. A switch input sends commands. Check detected capabilities and adjust exceptions in the full editor."),
      this._html("Link a wall button or remote. You can skip learning and use only Home Assistant."),
      d.lights.length?this._html("Pick a shared scheme or customize the schedule below. Expand the guide for examples."):this._html("A relay can switch power but cannot dim an ordinary bulb."),
      this._html("Review each gesture and any motion conditions. Leave triggers unassigned if you only use the dashboard."),
      this._html("Check the outputs and actions. Go back to correct a choice before saving.")
    ];
    return `<button class="quick-link" data-action="setup-tour">${this._tour?this._html("Hide guidance"):this._html("Show guidance")}</button>
      ${this._tour?`<p id="tour-tip">${tips[step]}</p>`:''}
      ${step===5&&!d.scheme_id&&this._newScheme?.trim()?`<p>${this._html("New shared scheme")} · ${esc(this._newScheme)}</p>`:''}`;
  },
  _bindGuide(){
    const root=this.shadowRoot,input=root.querySelector('[data-new-scheme]');
    if(input)input.oninput=()=>{this._newScheme=input.value;this._dirty=true;};
    if(!root.querySelector('#tour-tip'))return;
    const stage=root.querySelector('#wizard-step-content');
    const el=stage.querySelector(['[data-field=name]','[data-field=lighting_type]','#lightlayer-inputs','[data-field=scheme_id]','.card','.wizard-review'][this._wizardStep])||stage;
    el.style.outline='2px solid var(--primary-color, #168fa8)';
    el.style.outlineOffset='3px';
    el.setAttribute('aria-describedby','tour-tip');
    stage.querySelector('h2').setAttribute('aria-describedby','tour-tip');
  },
  _examples(){
    return [
      [this._html("Bedroom"),80,35,5,this._html("Try double press for reading. Limit motion to night hours.")],
      [this._html("Office"),100,65,15,this._html("Try a desk lamp for work and presence to keep it on.")],
      [this._html("Bathroom"),95,60,8,this._html("Try motion for entry and a long press for full brightness.")],
      [this._html("Hallway"),75,40,10,this._html("Try short motion lighting and a dim night light.")]
    ];
  },
  _applyExample(button){
    const shared=this._mode==='profiles',v=shared?this._sharedProfiles[this._editPreset]?.settings:this._draft;
    if(!v||(!shared&&this._scheme(v))||!window.confirm(this._t("Replace the draft schedule with this example? Review it before saving.")))return;
    const example=this._examples()[Number(button.dataset.example)];
    Object.assign(v,{schedule_mode:'fixed',schedule_periods:[],schedule_interpolation:'step'});
    ['day','evening','night'].forEach((key,i)=>{
      v[key+'_start']=['07:00:00','18:00:00','22:00:00'][i];
      v[key+'_brightness']=example[i+1];
    });
    if(shared)this._markSharedDirty();else this._dirty=true;
    this._render();
  },
  _profileGuide(shared){
    const custom=!shared&&!this._scheme(this._draft);
    const examples=shared||custom&&this._hasBulbs();
    return `<details class="card" id="scheme-help"><summary>${this._html("Lighting scheme guide")}</summary>
      <p>${shared?this._html("Saving updates all assigned lights."):this._html("Custom settings affect this light. Edit shared values in Lighting schemes.")}</p>
      <p data-help-key="profile_apply_mode">${this._html("At 07:00 continuous control adjusts a light already on. On turn-on waits for the next switch-on. A manual dimming hold can delay the morning change until you resume the scheme or the hold expires.")}</p>
      ${examples?`<p>${this._html("Editable examples at 07:00, 18:00 and 22:00. Only timing and brightness change. Add gestures and sensors separately.")}</p>
      ${this._examples().map(([name,a,b,c,hint],i)=>`<p><button class="btn" data-action="setup-example" data-example="${i}">${name} · ${a}% / ${b}% / ${c}%</button> ${hint}</p>`).join('')}`:''}
      <details><summary>${this._html("Advanced settings")}</summary>
      <p data-help-key="schedule_periods">${this._html("Choose weekdays and fixed times or follow sunrise and sunset. Interpolation blends values between points. Step changes wait for the boundary.")}</p>
      <p data-help-key="fade_strategy">${this._html("Fades soften switching on and off. Native transitions run in the bulb. Software fades send intermediate levels and need dimming support.")}</p>
      <p data-help-key="kelvin_offset">${this._html("50% is half the brightness range. 2700 K is warmer than 4000 K. For one output, scaling by 80% turns 50% into 40%. A +200 K offset makes 2700 K cooler. Check device limits. A relay alone cannot apply either adjustment.")}</p></details>
      ${custom&&!this._zoneKey&&this._wizardStep===3?`<label class="field">${this._html("New shared scheme (leave blank for custom)")}<input data-new-scheme maxlength="90" value="${esc(this._newScheme||'')}"></label>`:''}</details>`;
  },

  async _effectiveDay(button){
    const target=button.closest('.named-schedule').querySelector('[data-effective-preview]');
    button.disabled=true;
    try{
      const schedule=JSON.parse(button.dataset.plan),calendar=this._previewCalendar;
      const day=Number(button.dataset.day),weekday=calendar?.weekday??day;
      // Use the chosen solar date while keeping the edited weekday and its neighbours.
      if(calendar)for(const p of schedule.schedule_periods)p.weekdays=p.weekdays.map(d=>(d+weekday-day+7)%7);
      const data=await this._ws('effective_day',{...(calendar?{date:calendar.days[2].date}:{}),entry_id:this._entryId,weekday,schedule});
      if(!target.isConnected)return;
      const bulbs=button.dataset.bulbs==='1',x=t=>30+t/data.seconds*600;
      const label=r=>[r.name,bulbs?r.brightness+'%':'',bulbs?r.kelvin+' K':'',r.fallback?this._t("Fallback time"):''].filter(Boolean).join(' · ');
      const timestamp=s=>s.slice(0,16).replace('T',' ')+' UTC'+s.slice(-6);
      const chart=bulbs?`<svg viewBox="0 0 660 145" style="width:100%;max-height:220px" role="img" aria-label="${this._html("Brightness schedule preview")}">
        ${[0,25,50,75,100].map(level=>`<path d="M30 ${115-level}H630" stroke="currentColor" opacity=".14"/><text x="26" text-anchor="end" y="${119-level}" fill="currentColor" font-size="11">${level}%</text>`).join('')}
        <polyline fill="none" stroke="#d5a248" stroke-width="3" points="${data.points.map(([t,v])=>x(t)+','+(115-v)).join(' ')}"/>
        ${data.ticks.map(t=>`<text x="${x(t.elapsed)}" y="136" fill="currentColor" text-anchor="middle" font-size="12">${esc(t.label)}</text>`).join('')}</svg>`:'';
      target.innerHTML=`<p><b>${data.today?this._html("Now"):this._html("Start of day")}</b> · ${esc(timestamp(data.reference))} · ${esc(label(data.active))}</p>
        ${data.upcoming?`<p class="hint">${this._html("Next change")} · ${esc(timestamp(data.upcoming.at))} · ${esc(data.upcoming.name)} ${data.upcoming.fallback?this._html("Fallback time"):''}</p>`:''}
        ${chart}<div class="scheme-preview">${data.rows.map(r=>`<div class="scheme-period">
          <b>${esc(r.at.slice(11,19))} UTC${esc(r.at.slice(-6))}</b>
          <span>${esc(label(r))}</span>${r.shadowed?`<small>${this._html("Skipped because another period starts at the same time.")}</small>`:''}</div>`).join('')}</div>
        ${data.omitted?.length?`<details class="minor-details"><summary>${this._html("Periods outside this day")} (${data.omitted.length})</summary>
          ${data.omitted.map(r=>`<p>${esc(r.name)} · ${r.reason==='weekday'?this._html("Not scheduled for this weekday."):this._html("Solar offset moves the start to another day.")}</p>`).join('')}</details>`:''}`;
    }catch{
      target.textContent=this._t("Cannot resolve this day. Check the schedule and retry.");
    }finally{button.disabled=false;}
  },
  async _lightLibrary(){
    if(!this._hass?.user?.is_admin||this.shadowRoot.querySelector('[data-light-library]'))return;
    const draft=this._draft,ids=[...draft.lights],dialog=document.createElement('dialog');
    dialog.className='import-dialog';dialog.dataset.lightLibrary='';
    dialog.setAttribute('aria-labelledby','light-library-title');
    dialog.innerHTML=`<header class="import-header"><h2 id="light-library-title">${this._html("Light Library")}</h2>
      <p class="hint">${this._html("Home Assistant controls the light. Converter profiles are references only and never change commands or overrides.")}</p></header>
      <div class="import-body" style="overflow-wrap:anywhere">${this._html("Reading light capabilities…")}</div>
      <footer class="import-footer"><button type="button" class="btn" autofocus>${this._html("Close")}</button></footer>`;
    this.shadowRoot.append(dialog);dialog.showModal();
    const body=dialog.querySelector('.import-body');
    dialog.onclose=()=>dialog.remove();dialog.querySelector('button').onclick=()=>dialog.close();
    let data;
    try{data=await this._ws('light_library',{entity_ids:ids});}
    catch{body.textContent=this._t("Could not read capabilities.");return;}
    if(!dialog.isConnected||draft!==this._draft)return;
    const {models,groups,digests,installed,version}=data;
    const labels={brightness:this._t("Dimming"),color_temperature:this._t("White temperature"),rgb_color:this._t("Color"),
      kelvin:this._t("Temperature range"),identity:this._t("Device identity differs"),firmware:this._t("Firmware differs"),
      endpoint:this._t("Endpoint uncertain"),ambiguous:this._t("Multiple model variants"),catalog:this._t("Bridge and catalog differ")};
    const title=r=>[r.vendor,r.model,r.endpoint].filter(Boolean).join(' · ');
    const featureList=rows=>rows.map(f=>{
      const rights=[f.config?this._t("Configuration"):'',f.access&1?this._t("Reported"):'',
        f.access&4?this._t("Readable"):'',f.access&2?this._t("Writable"):''].filter(Boolean).join(' · ');
      const limits=[f.kelvin?f.kelvin.join('–')+' K':'',f.low!=null?f.low+'–'+f.high+' '+f.unit:'',f.values?.join(', ')].filter(Boolean).join(' · ');
      return `<p><b>${esc(f.property)}${f.name!==f.property?' ('+esc(f.name)+')':''}</b> ${esc(limits)}<br><small>${esc(rights)}</small></p>`;
    }).join('');
    body.innerHTML=`<label class="field">${this._html("Output")}<select data-lib-output>${ids.map(id=>`<option value="${esc(id)}">${esc(this._entityName(id))} · ${esc(id)}</option>`).join('')}</select></label>
      <section data-installed></section><h3>Zigbee2MQTT · ${esc(version||this._t("Unavailable"))}</h3>
      <label class="field">${this._html("Search by manufacturer or model")}<input type="search" data-lib-search></label>
      <label class="field"><span data-lib-count></span><select data-lib-model></select></label>
      <section data-lib-detail></section>`;
    const q=s=>body.querySelector(s),output=q('[data-lib-output]'),query=q('[data-lib-search]'),select=q('[data-lib-model]');
    output.parentElement.hidden=!ids.length;
    const pin=()=>draft?.per_light?.[output.value]?.library_reference;
    const change=ref=>{
      if(draft!==this._draft||!draft.lights.includes(output.value))return;
      if(pin()&&!window.confirm(this._t("Change the saved reference for this bulb? Manual settings stay unchanged.")))return;
      const tuning=draft.per_light[output.value]??={};
      if(ref)tuning.library_reference=ref;else delete tuning.library_reference;
      if(!Object.keys(tuning).length)delete draft.per_light[output.value];
      this._dirty=true;dialog.close();this._render();
    };
    const detail=()=>{
      const box=q('[data-lib-detail]'),row=models[select.value];
      if(!row){box.textContent=select.options.length?'':this._t("No matching profiles");return;}
      const [vendor,model,endpoint,g]=row;
      box.innerHTML=featureList(groups[g]);
      if(output.value){
        const button=document.createElement('button');button.className='btn';button.type='button';
        button.textContent=this._t("Use as draft reference");
        button.onclick=()=>change({vendor,model,endpoint,version,features:groups[g],digest:digests[g]});
        box.append(button);
      }
    };
    const search=(preferred=null)=>{
      const words=query.value.trim().toLowerCase().split(/\s+/);
      const hits=models.map(([vendor,model,ep],i)=>({i,label:[vendor,model,ep].filter(Boolean).join(' · ')}))
        .filter(row=>words.every(w=>row.label.toLowerCase().includes(w)));
      q('[data-lib-count]').textContent=this._t("Profiles ({0})",{0:hits.length});
      select.replaceChildren(...hits.map(h=>new Option(h.label,h.i)));
      if(preferred!=null&&hits.some(h=>h.i===preferred))select.value=String(preferred);
      else if(hits.length>1){
        select.prepend(new Option(this._t("Select a model"),''));
        select.value='';
      }
      select.disabled=!hits.length;detail();
    };
    const show=()=>{
      const r=installed[output.value],box=q('[data-installed]'),saved=pin();
      box.replaceChildren();query.value='';
      if(r){
        const source=r.source==='bridge'?this._t("Local bridge"):r.source==='suggestion'?this._t("Possible catalog match"):this._t("No reliable converter match");
        const ha=r.ha,range=ha.min_color_temp_kelvin&&ha.max_color_temp_kelvin?ha.min_color_temp_kelvin+'–'+ha.max_color_temp_kelvin+' K':'';
        const changes=saved&&models.filter(([v,m,e])=>v===saved.vendor&&m===saved.model&&e===saved.endpoint);
        box.innerHTML=`<h3>${esc(title(r)||output.value)}</h3>
          <p>Home Assistant · ${esc(ha.color_modes.join(', ')||this._t("Unknown"))} ${esc(range)}</p>
          <p>${esc(source)} ${r.firmware?' · '+esc(r.firmware):''}</p>
          ${r.conflicts.length?`<p class="hint">${this._html("Review differences")} · ${esc(r.conflicts.map(k=>labels[k]).join(', '))}</p>`:''}
          ${r.features.length?`<details class="minor-details"><summary>${this._html("Converter capabilities")}</summary>${featureList(r.features)}</details>`:''}
          ${saved?`<details class="minor-details"><summary>${this._html("Saved reference")} · ${esc(title(saved))} · ${esc(saved.version)}</summary>${featureList(saved.features)}
              <button type="button" class="btn" data-clear-reference>${this._html("Remove reference")}</button></details>
              ${changes.length!==1||digests[changes[0][3]]!==saved.digest||version!==saved.version?`<p class="hint">${this._html("Catalog changed. Your saved reference is unchanged.")}</p>`:''}`:''}`;
        if(saved)q('[data-clear-reference]').onclick=()=>change(null);
        if(r.index!=null)query.value=r.model;
      }
      search(r?.index);
    };
    output.onchange=show;query.oninput=()=>search();select.onchange=detail;show();
  },
  async _suiteDialog(preferred='',zone=null){
    if(!this._hass?.user?.is_admin||this._dirty||!(zone?.key||this._zoneKey)||this.shadowRoot.querySelector('[data-suite]'))return;
    const entry_id=this._entryId,light_key=zone?.key||this._zoneKey;
    const dialog=document.createElement('dialog');
    dialog.className='import-dialog';dialog.dataset.suite='';
    dialog.setAttribute('aria-labelledby','suite-title');
    dialog.innerHTML=`<header class="import-header"><h2 id="suite-title">${this._html("Test scenarios")} · 1.1.0</h2>
      <label class="field">${this._html("Output")}<select id="suite-output">${(zone||this._draft).lights.map(e=>`<option value="${esc(e)}">${esc(this._entityName(e))} · ${esc(e)}</option>`).join('')}</select></label>
      <label class="field"><span id="suite-count"></span><select id="suite-case"></select></label></header>
      <div class="import-body" style="overflow-wrap:anywhere"></div>
      <footer class="import-footer" style="flex-wrap:wrap"><button class="btn" id="suite-export">${this._html("Export results")}</button>
      <button class="btn" id="suite-close" autofocus>${this._html("Close")}</button></footer>`;
    this.shadowRoot.append(dialog);dialog.showModal();
    const el=s=>dialog.querySelector(s),output=el('#suite-output'),picker=el('#suite-case'),body=el('.import-body');
    const t=s=>this._t(s),labels={live:t("Live bulb test"),simulation:t("Simulation"),manual:t("Manual check")};
    const verdicts={pass:t("As expected"),fail:t("Unexpected"),skip:t("Skip")};
    const fmt=a=>[a?.brightness_pct!=null?a.brightness_pct+'%':a?.brightness!=null?Math.round(a.brightness/2.55)+'%':'',a?.color_temp_kelvin?a.color_temp_kelvin+' K':''].filter(Boolean).join(' · ')||'—';
    let sensor='';
    const timingNames={direct:t("Direct HA command"),brightness:t("Brightness only"),white:t("Brightness and temperature"),instant:t("Instant scheme"),native:t("Scheme with native fade")};
    const ms=v=>Number.isFinite(v)?v+' ms':'—';
    const initial=p=>p.initial==='off'?'OFF':fmt(p.original);
    let suite,results,key,active,timer,closed=false;
    const call=(action,args={})=>this._ws('probe',{entry_id,light_key,output:output.value,action,...args});
    const lock=v=>{picker.disabled=output.disabled=el('#suite-export').disabled=v;};
    const store=()=>{try{sessionStorage.setItem(key,JSON.stringify(results));}catch{/* In-memory fallback. */}};
    const line=(s,tag='p',parent=body)=>{const n=document.createElement(tag);n.textContent=s;parent.append(n);return n;};
    const btn=(name,fn,parent=body)=>{
      const b=line(name,'button',parent);b.type='button';b.className='btn';
      b.onclick=async()=>{b.disabled=true;try{await fn();}catch{fail();}finally{b.disabled=false;}};return b;
    };
    const close=()=>{closed=true;clearTimeout(timer);if(active)call('stop',{test_id:active}).catch(()=>{});dialog.remove();};
    dialog.onclose=close;el('#suite-close').onclick=()=>dialog.close();
    const fail=()=>{
      if(closed)return;
      clearTimeout(timer);
      if(active)call('stop',{test_id:active}).catch(()=>{});
      active=null;lock(true);body.replaceChildren();
      line(t("Cannot continue. Check availability, saved settings and control of the bulb before retrying."));
      line(t("Restoration not confirmed. Check the bulb."));
      btn(t("Back"),load);
    };
    const counts=()=>{
      const count=suite.cases.filter(c=>results[c.id]?.verdict).length;
      el('#suite-count').textContent=t("Test scenarios")+' · '+count+' / '+suite.cases.length;
      for(const [i,c] of suite.cases.entries()){
        const v=results[c.id]?.verdict;
        picker.options[i].text=(i+1)+'. '+t(c.title)+(v?' · '+verdicts[v]:'');
      }
    };
    const feedback=(c,allowPass=true)=>{
      const record=results[c.id]??={};
      const notes=line('','textarea');notes.rows=2;notes.maxLength=800;notes.style.cssText='width:100%;box-sizing:border-box';
      notes.placeholder=t("Notes for export (avoid personal details)");notes.setAttribute('aria-label',notes.placeholder);
      notes.value=record.notes||'';notes.oninput=()=>{record.notes=notes.value;store();};
      const row=line('','div');row.className='inline';
      for(const [v,title] of Object.entries(verdicts)){
        const button=btn(title,()=>{
          record.verdict=v;store();counts();
          if(picker.selectedIndex+1<suite.cases.length)picker.selectedIndex++;
          show();
        },row);
        if(v==='pass'&&!allowPass)button.disabled=true;
      }
    };
    const report=(c,r)=>{
      active=null;lock(false);body.replaceChildren();
      const restored=r.restore==='restored';
      line(t(c.title),'h3');
      const status={completed:t("Test completed"),cancelled:t("Cancelled"),interrupted:t("Interrupted"),
        disconnected:t("Disconnected"),timeout:t("Timed out"),failed:t("Failed")};
      const restore={restored:t("Original state restored"),skipped:t("Restoration skipped"),
        unverified:t("Unverified"),failed:t("Restoration failed")};
      line((status[r.state]||r.state)+' · '+(restore[r.restore]||r.restore)+' · '+initial(r));
      if(!restored)line(t("Restoration not confirmed. Check the bulb."));
      line(t(c.expected));
      const rows=(r.observations||[]).map(({desired,sent,reported,matched,ms,label,acknowledged,lux_ms})=>({desired,sent,reported,matched,ms,label,acknowledged,lux_ms}));
      if(c.id==='timing'){
        const press=r.press;
        if(press){
          line(t("Last switch press")+' · '+new Date(press.at).toLocaleString(),'h4');
          line([t("Gesture recognized")+' '+ms(press.gesture),t("Request sent to HA")+' '+ms(press.dispatch),'HA ON '+ms(press.on),t("Transition")+' '+ms(press.transition)].join(' · '));
          if(Number.isFinite(press.on))line(press.dispatch>press.on-press.dispatch?t("Most time elapsed before dispatch. Check gesture detection, relay power and spacing."):t("Most time elapsed after dispatch. Compare HA and lux readings below."));
        }else line(t("No recent physical turn-on recorded for this output."));
        line(t("Times start at each command. A dash means no reading. Lux is sampled approximately every 100 ms after HA acknowledges the command."));
        for(const row of rows){
          line(timingNames[row.label],'h4');
          line(['HA ON ≤ '+ms(row.acknowledged),t("Target confirmed")+' '+ms(row.ms),...(r.sensor?['Lux ↑ '+ms(row.lux_ms)]:[])].join(' · '));
          if(row.lux_ms>row.acknowledged+500)line(t("Lux rose later than HA reported ON. Check bulb startup and the sensor reporting interval."));
        }
      }
      if(rows.some(v=>!v.matched))line(t("HA did not confirm every step. Check the observations."));
      const detail=line('','details');
      line(t("Target / sent / HA feedback"),'summary',detail);
      rows.forEach((v,i)=>line((i+1)+'. '+[fmt(v.desired),fmt(v.sent),fmt(v.reported)].join(' → ')+' · '+(v.matched?'✓':'?'), 'p',detail));
      const ok=restored&&(c.id==='stop_early'?r.state==='cancelled':r.state==='completed')&&rows.length>0;
      results[c.id]={state:r.state,restore:r.restore,observations:rows,press:r.press,notes:results[c.id]?.notes||''};
      store();counts();feedback(c,ok);btn(t("Back"),show);
    };
    const poll=async c=>{
      if(!active||closed||!dialog.isConnected)return;
      try{
        const r=await call('status',{test_id:active});
        if(closed||!active)return;
        if(!['running','stopping'].includes(r.state)){report(c,r);return;}
        el('#suite-progress').textContent=t("Testing…")+' '+(r.step||0)+' / '+r.steps.length+' · '+fmt(r.sent)+' → HA '+fmt(r.reported);
        timer=setTimeout(()=>poll(c),500);
      }catch{fail();}
    };
    const review=async c=>{
      lock(true);body.replaceChildren();line(t("Checking lights…"));
      let p;
      const options=c.id==='timing'?{sensor}:{};
      try{p=await call('preview',{kind:c.id,...options});}
      catch{
        body.replaceChildren();lock(false);
        line(t("Save changes, check power and try an idle, dimmable bulb switched off."));
        feedback(c,false);btn(t("Back"),show);return;
      }
      body.replaceChildren();line(output.value+' · '+p.seconds+' s','h3');
      line(t(c.action));line(t(c.expected));
      if(c.id==='timing'){
        line(p.steps.map(s=>timingNames[s.label]+' '+fmt(s.desired)).join(' → OFF → '));
        line(t("Unsupported commands are omitted. Use a normal switch press to measure software fades or multi-step switching."));
      }else line([initial(p),...p.steps.map(s=>fmt(s.desired)+' ('+s.seconds+' s)'),initial(p)].join(' → '));
      line(t("Use a non-critical bulb only. This can trigger HA automations. A newer command cancels restoration. No supply relay is switched."));
      const agree=line('','label'),box=document.createElement('input');box.type='checkbox';agree.append(box,' '+t("I can see the bulb and want to run this test."));
      const row=line('','div');row.className='inline';
      const start=btn(t("Start live test"),async()=>{
        if(!box.checked)return;
        body.replaceChildren();line(t("Testing…")).id='suite-progress';line(t(c.action));
        const r=await call('start',{kind:c.id,confirm:true,plan_id:p.plan_id,...options});
        if(closed||!dialog.isConnected){await call('stop',{test_id:r.test_id});return;}
        active=r.test_id;
        btn(t("Stop"),async()=>{if(active)await call('stop',{test_id:active});});
        poll(c);
      },row);
      start.disabled=true;box.onchange=()=>{start.disabled=!box.checked;};
      btn(t("Back"),show,row);
    };
    const show=()=>{
      lock(false);body.replaceChildren();body.scrollTop=0;
      const c=suite.cases[picker.selectedIndex];
      if(results[c.id]?.state)line(t("Previous run saved in this tab. Export before repeating."));
      line(labels[c.mode]+' · #'+c.issue,'h3');line(t(c.action));line(t(c.expected)).className='hint';
      if(c.mode==='live'){
        line(t("Temporary steps use one bulb. Settings, clocks and alarms stay unchanged."));
        if(c.id==='timing'){
          const label=line(t("Optional illuminance sensor"),'label');label.className='field';
          const select=document.createElement('select');label.append(select);select.add(new Option('—',''));
          for(const [id,s] of Object.entries(this._hass.states||{}))if(id.startsWith('sensor.')&&s.attributes?.device_class==='illuminance')select.add(new Option(id,id));
          select.value=sensor;select.onchange=()=>{sensor=select.value;};
        }
        btn(t("Preview"),()=>review(c));
      }else if(c.mode==='simulation'){
        const s=suite.examples[c.id];
        const names={adopt:t("Accept OFF"),ignore:t("Keep requested ON and warn"),enforce:t("Restore ON after settling"),disabled:t("No retries allowed")};
        if(s.decision)line(names[s.decision]||s.decision);
        for(const v of s.commands)line((v.elapsed??v.start)+' s · '+v.action.toUpperCase()+' · '+fmt({brightness_pct:v.brightness,color_temp_kelvin:v.kelvin}));
      }else line(t("Manual changes must be undone by you. Reopen this wizard in the same tab to record results."));
      feedback(c,c.mode!=='live');
    };
    const load=async()=>{
      lock(true);body.replaceChildren();line(t("Checking lights…"));
      try{
        suite=await call('suite');
        key=JSON.stringify(['ll-suite',suite.version,this._hass.user.id,entry_id,light_key,output.value]);
        try{results=JSON.parse(sessionStorage.getItem(key))||{};}catch{results={};}
        picker.replaceChildren(...suite.cases.map(c=>new Option(c.title,c.id)));
        picker.selectedIndex=Math.max(0,suite.cases.findIndex(c=>!results[c.id]?.verdict));
        if(preferred&&suite.cases.some(c=>c.id===preferred))picker.value=preferred;
        counts();show();
      }catch{fail();}
    };
    el('#suite-export').onclick=()=>{
      const data={version:suite.version,results:suite.cases.map(({id,issue,mode})=>({id,issue,mode,...results[id]}))};
      const a=document.createElement('a');a.download='LightLayer-'+suite.version+'-results.json';
      a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
    };
    output.onchange=load;picker.onchange=show;await load();
  },
  async _probeDialog(zone=null){
    if(!this._hass?.user?.is_admin||this._dirty||!(zone?.key||this._zoneKey)||this.shadowRoot.querySelector('[data-probe-dialog]'))return;
    const dialog=document.createElement('dialog'),entry_id=this._entryId,light_key=zone?.key||this._zoneKey;
    dialog.className='import-dialog';dialog.dataset.probeDialog='';
    dialog.setAttribute('aria-labelledby','probe-title');
    dialog.innerHTML=`<header class="import-header"><h2 id="probe-title">${this._html("Test one bulb")}</h2>
      <label class="field">${this._html("Output")}<select>${(zone||this._draft).lights.map(id=>`<option value="${esc(id)}">${esc(this._entityName(id))} · ${esc(id)}</option>`).join('')}</select></label></header>
      <div class="import-body" aria-live="polite"></div><footer class="import-footer"><button class="btn" autofocus>${this._html("Close")}</button></footer>`;
    this.shadowRoot.append(dialog);dialog.showModal();
    const select=dialog.querySelector('select'),body=dialog.querySelector('.import-body');
    const names={warm:this._t("Warmest white"),cool:this._t("Coolest white"),fade:this._t("Native fade"),start:this._t("Turn on from OFF")};
    const verdicts={yes:this._t("As expected"),no:this._t("Unexpected"),unknown:this._t("Unsure")};
    const label=k=>names[k]||k.slice(4)+'%';
    const values=p=>[p?.brightness_pct!=null?p.brightness_pct+'%':'',p?.brightness!=null?Math.round(p.brightness*100/255)+'%':'',p?.color_temp_kelvin?p.color_temp_kelvin+' K':'',p?.transition?p.transition+' s':''].filter(Boolean).join(' · ')||'—';
    let run=null,timer,closed=false;
    const call=(action,args={})=>this._ws('probe',{entry_id,light_key,output:select.value,action,...args});
    const fail=()=>{select.disabled=false;body.textContent=this._t("Cannot continue. Check availability, saved settings and control of the bulb before retrying.");};
    const button=(title,fn,parent=body)=>{
      const el=document.createElement('button');el.className='btn';el.type='button';el.textContent=title;
      el.onclick=async()=>{el.disabled=true;try{await fn();}catch{fail();}finally{el.disabled=false;}};
      parent.append(el);return el;
    };
    const close=()=>{closed=true;clearTimeout(timer);if(run)call('stop',{test_id:run}).catch(()=>{});dialog.remove();};
    dialog.onclose=close;dialog.querySelector('button').onclick=()=>dialog.close();
    const records=rows=>Object.entries(rows).map(([k,v])=>`<p>${esc(label(k))} · ${esc(verdicts[v.visual||v])}${v.ms!=null?' · HA '+esc(v.ms)+' ms':''}</p>`).join('');
    const showResult=r=>{
      run=null;
      const ok=r.state==='completed'&&r.restore==='restored';
      body.innerHTML=`<h3>${ok?this._html("Test completed"):this._html("Test stopped")}</h3>
        <p>${this._html("Sent")} · ${esc(values(r.sent))}</p>
        <p>HA · ${esc(values(r.reported))} · ${r.matched?this._html("Confirmed"):this._html("Unverified")} ${r.ms==null?'':esc(r.ms)+' ms'}</p>
        <p>${r.restore==='restored'?this._html("Restored to OFF"):this._html("Restoration not confirmed. Check the bulb.")}</p>`;
      if(ok){
        body.insertAdjacentHTML('beforeend',`<p>${r.kind==='fade'?this._html("Did it fade smoothly?"):r.kind==='start'?this._html("Did it start at the requested level without a flash?"):this._html("Was the requested light visible and stable?")}</p>`);
        for(const [visual,title] of Object.entries(verdicts))button(title,async()=>{await call('save',{test_id:r.test_id,visual});await load();});
      }
      button(this._t("Back"),load);
    };
    const poll=async()=>{
      if(closed||!dialog.isConnected||!run)return;
      try{
        const r=await call('status',{test_id:run});
        if(closed)return;
        if(['running','stopping'].includes(r.state))timer=setTimeout(poll,500);
        else showResult(r);
      }catch{fail();}
    };
    const preview=async kind=>{
      select.disabled=true;
      const plan=await call('preview',{kind});
      body.innerHTML=`<h3>${esc(select.value)}</h3><p>OFF → ${esc(values(plan.desired))} → OFF · ${esc(plan.seconds)} s</p>
        <p>${this._html("Use a non-critical bulb only. This can trigger HA automations. A newer command cancels restoration. No supply relay is switched.")}</p>
        <label><input type="checkbox"> ${this._html("I can see the bulb and want to run this test.")}</label><p></p>`;
      const start=button(this._t("Start live test"),async()=>{
        if(!body.querySelector('input').checked)return;
        body.replaceChildren();
        const r=await call('start',{kind,confirm:true,plan_id:plan.plan_id});
        run=r.test_id;
        if(closed){await call('stop',{test_id:run});return;}
        body.textContent=this._t("Testing…");
        button(this._t("Stop"),async()=>{if(run)await call('stop',{test_id:run});});
        poll();
      });
      start.disabled=true;body.querySelector('input').onchange=e=>{start.disabled=!e.target.checked;};
      button(this._t("Back"),load);
    };
    const load=async()=>{
      select.disabled=true;body.textContent=this._t("Checking lights…");
      const data=await call('read');
      if(closed)return;
      select.disabled=false;
      const caps=data.advertised;
      body.innerHTML=`<p>${this._html("Choose a test to preview it. Start with the bulb off. HA feedback does not measure physical light.")}</p>
        <p class="hint">HA · ${esc(caps.state)} · ${esc(caps.min_color_temp_kelvin||'—')} – ${esc(caps.max_color_temp_kelvin||'—')} K</p>`;
      if(Object.keys(data.options).length&&caps.state==='off'){
        const pick=document.createElement('select');pick.setAttribute('aria-label',this._t("Test"));
        for(const k of Object.keys(data.options))pick.add(new Option(label(k),k));
        body.append(pick);
        button(this._t("Preview"),()=>preview(pick.value));
      }else body.insertAdjacentHTML('beforeend',`<p>${this._html("An available dimmable bulb in the OFF state is required.")}</p>`);
      const s=data.suggest;
      body.insertAdjacentHTML('beforeend',`<h3>${this._html("Local observations")}</h3>${records(data.records)}
        <p>${this._html("Lowest visible level")} · ${s.lowest_visible==null?'—':esc(s.lowest_visible)+'%'}</p>
        <p>${this._html("Suggested fade")} · ${s.fade==='native'?this._html("Native bulb fade"):s.fade==='software'?this._html("Software fade"):'—'}</p>
        <p>${this._html("Suggested feedback timeout")} · ${s.timeout?esc(s.timeout)+' s':'—'}</p>
        ${s.brightness_tolerance?`<p>${this._html("Brightness tolerance (percentage points)")} · ${esc(s.brightness_tolerance)}</p>`:''}
        ${s.kelvin_tolerance?`<p>${this._html("Temperature tolerance (K)")} · ${esc(Math.max(50,Math.ceil(s.kelvin_tolerance/50)*50))}</p>`:''}
        <details class="minor-details" ><summary>${this._html("Model profile")}</summary><p>${this._html("Review before copying or importing. Reference only. No settings are applied.")}</p>
        ${records(data.reference)}<textarea rows="4" style="width:100%" aria-label="${this._html("Model profile")}"></textarea></details>`);
      const section=body.querySelector('details'),input=section.querySelector('textarea');
      if(data.profile)input.value=JSON.stringify(data.profile,null,2);
      button(this._t("Review import"),async()=>{
        if(input.value.length>4096)throw Error();
        const profile=JSON.parse(input.value),r=await call('review',{profile});
        body.innerHTML=`<h3>${this._html("Review import")}</h3>${records(r.review)}`;
        select.disabled=true;
        button(this._t("Save reference"),async()=>{await call('import',{profile,confirm:true});await load();});
        button(this._t("Back"),load);
      },section);
      button(this._t("Reset observations"),async()=>{if(window.confirm(this._t("Clear local observations and the reference for this bulb?"))){await call('reset');await load();}},section);
    };
    select.onchange=()=>load().catch(fail);
    await load().catch(fail);
  },
};}
