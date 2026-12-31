/* Read-only model catalog presentation. Matching and writes stay in panel.js. */
export function catalogView(esc,fold){return {
  _deviceKinds(){
    return {light:this._t("Lights"),switch:this._t("Switches"),relay:this._t("Relays")};
  },
  _deviceLibraryView(){
    const kinds=this._deviceKinds(),kind=this._libraryKind||'light';
    return `<div class="page-title"><h1>${this._html("Device Library")}</h1>
      <button class="btn" data-action="devices-refresh">${this._html("Refresh")}</button></div>
      <nav class="section-nav" aria-label="${this._html("Device Library")}">${Object.entries(kinds).map(([id,title])=>`<button class="tab ${kind===id?'active':''}" aria-pressed="${kind===id}" data-action="devices-tab" data-kind="${id}">${esc(title)}</button>`).join('')}</nav>
      ${kind==='switch'?`<div class="row"><button class="btn" data-global="switch-library">${this._html("Manage switch recipes")}</button></div>`:''}
      <section data-device-browser class="card">${this._html("Loading devices…")}</section>`;
  },
  _devicePicker(kind){
    if(!this._hass?.user?.is_admin)return '';
    return `<button type="button" class="quick-link" data-action="devices-pick" data-kind="${kind}" ${this._busy||this._learning?'disabled':''}>${this._html("Choose from Home Assistant")} · ${esc(this._deviceKinds()[kind])}</button>`;
  },
  _deviceDialog(title){
    const dialog=document.createElement('dialog');
    dialog.className='import-dialog';dialog.setAttribute('aria-label',title);
    dialog.innerHTML=`<header class="import-header"><h2>${esc(title)}</h2></header><div class="import-body"></div><footer class="import-footer"><button type="button" class="btn">${this._html("Close")}</button></footer>`;
    this.shadowRoot.append(dialog);
    dialog.onclose=()=>dialog.remove();
    dialog.querySelector('button').onclick=()=>dialog.close();
    dialog.showModal();
    return dialog;
  },
  _pickDevice(kind){
    const select=this.shadowRoot.getElementById(kind==='switch'?'learn-device':'add-'+kind);
    if(!select||this._busy||this._learning)return;
    const draft=this._draft,dialog=this._deviceDialog(this._deviceKinds()[kind]);
    const choices=new Set([...select.options].filter(o=>o.value&&(!o.disabled||(kind==='relay'&&o.dataset.relaySetting))).map(o=>o.value));
    this._mountDevices(dialog.querySelector('.import-body'),kind,{choices,choose:id=>{
      if(!select.isConnected||draft!==this._draft||this._learning||this._busy||!choices.has(id))return;
      select.value=id;
      if(select.value!==id)return;
      dialog.close();
      if(kind==='switch')select.dispatchEvent(new Event('change'));
      else this._act('add-'+kind,select);
    }});
  },
  _installedPickerRows(kind,picker){
    const states=this._hass.states||{},meta=this._entityMeta||{},rows=[];
    const zones=this._entries.flatMap(e=>e.managed_lights||[]);
    const virtual=new Set(this._entries.flatMap(e=>Object.values(e.light_entity_ids||{})));
    const devices=new Map(this._devices.map(d=>[d.id,d]));
    const owners=new Map(),addOwner=(id,z)=>{if(!id)return;if(!owners.has(id))owners.set(id,new Set());owners.get(id).add(z.name);};
    for(const z of zones){
      for(const id of [...(z.lights||[]),...(z.relay_outputs||[])])addOwner(id,z);
      for(const s of z.sources||[]){
        addOwner(s.device_id,z);addOwner(meta[s.entity_id]?.device_id,z);
        if(s.topic)addOwner(this._devices.find(d=>d.mqtt_topic===s.topic)?.id,z);
      }
    }
    const add=(id,name,vendor,model,providers,caps,detail='')=>{
      if(!id||!picker.choices.has(id))return;
      const used=[...(owners.get(id)||[])],features=[...new Set(caps.filter(Boolean))];
      rows.push({id,name,vendor,model,providers:[...new Set(providers.filter(Boolean))],features,used,detail,
        search:fold([id,name,vendor,model,...providers,...features,...used].join(' '))});
    };
    const entities=new Set([...Object.keys(states),...Object.keys(meta)]);
    const detached=new Set();
    if(kind==='relay')for(const info of this._installedDevices()){
      if(info.relay_settings?.some(r=>/detach|decoupl/.test(r.property||'')||r.expected?.some?.(v=>/^(detached|decoupled)$/i.test(v))))detached.add(info.id);
    }
    if(kind==='relay')for(const [key,m] of Object.entries(meta)){
      if(key.startsWith('select.')&&states[key]?.attributes?.options?.some?.(v=>/^(detached|decoupled)$/i.test(v)))detached.add(m.device_id);
    }
    if(kind==='switch'){
      const installed=new Map(this._installedDevices().map(d=>[d.id,d]));
      const byDevice=new Map();
      for(const id of entities){
        const owner=meta[id]?.device_id;
        if(!owner||meta[id].disabled_by)continue;
        if(!byDevice.has(owner))byDevice.set(owner,[]);
        byDevice.get(owner).push(id);
      }
      for(const [id,d] of installed)if(!devices.has(id))devices.set(id,d);
      for(const d of devices.values()){
        const info=installed.get(d.id)||d,ids=byDevice.get(d.id)||[];
        const caps=ids.flatMap(id=>states[id]?.attributes?.event_types||[]).map(a=>this._catalogGesture(a));
        for(const a of info.converter_device?.actions||[])caps.push(this._catalogGesture(a));
        for(const s of info.sources||[])if(s.subtype||s.event_type)caps.push(this._catalogGesture(s.subtype||s.event_type));
        if(d.preset_count||d.switch_profile||info.presets?.length)caps.push(this._t("Saved recipe"));
        if(!installed.has(d.id)&&!owners.has(d.id)&&!caps.length&&!d.mqtt_topic&&!d.community_switch_profile&&
           !ids.some(id=>/^(event|input_boolean)\./.test(id)||id.startsWith('switch.')&&!meta[id].category||
             id.startsWith('binary_sensor.')&&['button','switch'].includes(states[id]?.attributes?.device_class)))continue;
        const identity=this._catalogDeviceIdentity(info);
        add(d.id,d.name||d.model||d.id,identity.vendor,identity.model,[...ids.map(id=>meta[id]?.platform),...(info.fingerprint?.integrations||[])],caps,ids.join('\n'));
      }
    }else{
      for(const id of entities){
        const e=meta[id]||{},d=devices.get(e.device_id)||{},a=states[id]?.attributes||{};
        if(!id.startsWith(kind==='light'?'light.':'switch.')||e.disabled_by||virtual.has(id)||e.platform==='lightlayer')continue;
        const colors=Array.isArray(a.supported_color_modes)?a.supported_color_modes:[];
        const caps=kind==='light'?[colors.length&&this._t("On/off"),colors.some(c=>!['onoff','unknown'].includes(c))&&this._t("Dimming"),
          colors.includes('color_temp')&&this._t("White temperature"),colors.some(c=>['xy','hs','rgb','rgbw','rgbww'].includes(c))&&this._t("Color"),
          (a.supported_features&32)&&this._t("Native transition"),...(Array.isArray(a.effect_list)?a.effect_list:[])]:[this._t("On/off")];
        if(kind==='relay'&&e.device_id&&detached.has(e.device_id))caps.push(this._t("Detached relay"));
        add(id,this._entityName(id),e.manufacturer||d.manufacturer,e.model||d.model,[e.platform],caps);
      }
    }
    return rows;
  },
  _mappingRows(kind,lib){
    const rows=new Map();
    const add=(vendor,model,providers,caps,detail,sources)=>{
      const key=JSON.stringify([fold(this._catalogVendor(vendor)),fold(model)]),prev=rows.get(key);
      const name=prev?.name||vendor+' · '+model;
      providers=[...new Set([...(prev?.providers||[]),...providers])];
      sources=[...new Set([...(prev?.sources||[]),...sources])];
      const features=[...new Set([...(prev?.features||[]),...caps.filter(Boolean)])];
      detail=[prev?.detail,detail].filter(Boolean).join('\n\n');
      rows.set(key,{name,vendor,model,providers,features,detail,sources,
        search:fold([name,...providers,...features,detail].join(' '))});
    };
    if(kind==='light'){
      for(const [vendor,model,ep,g] of lib?.models||[]){
        const fs=lib.groups[g]||[],names=fs.map(f=>f.name||f.property);
        if(!fs.length)continue;
        add(vendor,model,['Zigbee2MQTT'],[
          names.includes('state')&&this._t("On/off"),names.includes('brightness')&&this._t("Dimming"),names.includes('color_temp')&&this._t("White temperature"),
          names.some(k=>['color','color_xy','color_hs','color_rgb'].includes(k))&&this._t("Color")],
          [ep,...fs.map(f=>[f.property,f.low,f.high,f.kelvin?.join("–"),f.unit,...(f.values||[])].filter(x=>x!=null).join(' '))].filter(Boolean).join('\n'),['catalog']);
      }
      const names={warm:this._t("Warmest white"),cool:this._t("Coolest white"),fade:this._t("Native fade"),start:this._t("Turn on from OFF")};
      const verdicts={yes:this._t("As expected"),no:this._t("Unexpected"),unknown:this._t("Unsure")};
      for(const row of lib.observed_models||[]){
        const {vendor,model,firmware,endpoint,platform}=row;
        const summary=Object.entries(row.observations).map(([k,v])=>[names[k]||k.slice(4)+'%',verdicts[v]].join(' · '));
        const title=[this._t("Local observations"),this._t("Firmware")+' '+firmware,endpoint?this._t("Endpoint")+' '+endpoint:''].filter(Boolean).join(' · ');
        add(vendor,model,this._catalogProviders({integrations:[platform]}),[this._t("Local observations")],[title,...summary].join('\n'),['local']);
      }
      return [...rows.values()].sort((a,b)=>a.name.localeCompare(b.name));
    }
    const modeNames={detach:this._t("Detached relay"),partial:this._t("Partial decoupling"),smart_bulb:this._t("Smart bulb mode"),scene:this._t("Scene mode — verify relay behavior")};
    const relay=kind==='relay';
    for(const m of this._catalogModels()){
      const modes=m.converter.flatMap(c=>c.relay_modes||[]);
      const actions=[...m.converter.flatMap(c=>c.actions||[]),...m.matter.flatMap(v=>v.events||[])];
      const recipes=m.recipes.filter(p=>!relay||p.modes?.detach_relay?.length||
        p.modes?.operation_mode?.some(v=>['coupled','decoupled','control_relay'].includes(v)));
      const bundled=relay?modes.length:actions.length;
      if(!bundled&&!recipes.length)continue;
      const sources=new Set(bundled?['catalog']:[]),providers=new Set();
      if(relay?modes.length:m.converter.some(c=>c.actions?.length))providers.add('Zigbee2MQTT');
      if(!relay&&m.matter.some(v=>v.events?.length))providers.add('Matter');
      const caps=relay?modes.map(r=>modeNames[r.kind]||this._t("Relay separation setting")):actions.map(a=>this._catalogGesture(a));
      const details=relay?modes.map(r=>[r.property,...(r.detached_values||[])].join(' · ')):[...new Set(actions)];
      for(const p of recipes){
        if(p.origin!=='community')sources.add('local');
        if(this._libraryRecipe(p))sources.add('catalog');
        for(const provider of this._catalogPresetProviders(p))providers.add(provider);
        if(relay)caps.push(this._t("Relay separation setting"));
        else caps.push(this._t("Saved recipe"),...(p.actions||[]).map(a=>this._catalogGesture(a)),this._presetGesture(p));
        const settings=Object.entries(p.modes||{}).filter(([k])=>k!=='tasmota_config').map(([k,v])=>this._catalogModeLabel(k)+' · '+this._catalogModeValue(v));
        details.push([this._presetOrigin(p),p.device?.firmware,this._presetTitle(p),...settings].filter(Boolean).join(' · '));
      }
      add(m.vendor,m.model,[...providers],caps,details.join('\n'),[...sources]);
    }
    return [...rows.values()];
  },
  async _mountDevices(box,kind,picker=null){
    if(!box||!this._hass?.user?.is_admin)return;
    const h=k=>this._html(k),key=kind==='light'?'light_library':'switch_presets';
    let lib;
    if(!picker){
      this._catalogRequests??=new Map();
      if(!this._catalogRequests.has(key))this._catalogRequests.set(key,this._ws(key,kind==='light'?{entity_ids:[],catalog_only:true}:{catalog_only:true}));
      try{
        lib=await this._catalogRequests.get(key);
        if(!box.isConnected)return;
        if(kind!=='light')this._library=lib;
      }catch{
        this._catalogRequests.delete(key);
        box.innerHTML=`<p role="status">${h("Catalog unavailable. Refresh to try again.")}</p>`;
        return;
      }
    }
    const rows=picker?this._installedPickerRows(kind,picker):this._mappingRows(kind,lib);
    const labels={catalog:this._t("Built-in mappings"),local:this._t("My mappings")};
    const filter=(field,title,values)=>`<label class="field">${h(title)}<select data-filter="${field}"><option value="">${h("All")}</option>${[...new Set(values.filter(Boolean))].sort((a,b)=>a.localeCompare(b)).map(v=>`<option>${esc(v)}</option>`).join('')}</select></label>`;
    box.innerHTML=`
      <div class="grid cols2"><label class="field">${h("Search by name, manufacturer or model")}<input type="search" data-device-search></label>
      ${picker?'':`<label class="field">${h("Show")}<select data-scope><option value="all">${h("All mappings")}</option>${Object.entries(labels).map(([id,label])=>`<option value="${id}">${esc(label)}</option>`).join('')}</select></label>`}</div>
      <details class="minor-details"><summary>${h("Filters")}</summary><div class="grid cols3">
      ${filter('vendor',"Manufacturer",rows.map(r=>r.vendor))}${filter('providers',"Integration",rows.flatMap(r=>r.providers))}${filter('features',"Capability",rows.flatMap(r=>r.features))}</div></details>
      ${picker&&kind==='relay'?`${this._relayFilterLabel()}<p class="hint">${h("Switch entities are possible relay outputs. Check wiring and detached mode on the device.")}</p>`:''}
      <p class="hint" role="status"></p><div data-device-list></div><button class="btn" data-more>${h("Show more")}</button>`;
    const q=s=>box.querySelector(s),scope=q('[data-scope]'),input=q('input'),more=q('[data-more]'),list=q('[data-device-list]');
    const allSwitches=q('[data-all-switches]'),candidate=allSwitches&&this._relayCandidates();
    let limit=40;
    const paint=()=>{
      const words=fold(input.value).split(/\s+/),filters=[...box.querySelectorAll('[data-filter]')].filter(e=>e.value);
      const hits=rows.filter(r=>(!allSwitches||allSwitches.checked||candidate(r.id))&&(!scope||scope.value==='all'||r.sources.includes(scope.value))&&words.every(w=>r.search.includes(w))&&filters.every(e=>{
        const prop=r[e.dataset.filter];return Array.isArray(prop)?prop.includes(e.value):prop===e.value;
      }));
      q('p[role=status].hint').textContent=hits.length?this._t("Devices ({0})",{0:hits.length}):this._t("No matching devices");
      more.hidden=hits.length<=limit;
      list.replaceChildren();
      for(const row of hits.slice(0,limit)){
        const line=document.createElement('div');line.className='row device-result';
        line.innerHTML=`<div class="grow"><button class="quick-link" type="button" data-details>${esc(row.name)}</button>
          <div class="meta">${esc([row.id,...(row.id?[row.vendor,row.model]:[]),...row.providers,...(row.sources||[]).map(s=>labels[s])].filter(Boolean).join(' · '))}</div>
          ${row.features.slice(0,4).map(v=>`<span class="tag">${esc(v)}</span>`).join(' ')}</div>
          ${picker?`<button class="btn" type="button" data-choose>${h(kind==='switch'?"Inspect":"+ Add")}</button>`:''}`;
        line.querySelector('[data-details]').onclick=()=>{
          const d=this._deviceDialog(row.name);
          d.querySelector('.import-body').innerHTML=`<p>${esc([row.id,row.vendor,row.model,...row.providers,...(row.sources||[]).map(s=>labels[s])].filter(Boolean).join(' · '))}</p>
            <h3>${h("Device capabilities")}</h3><p>${esc(row.features.join(' · ')||this._t("Not reported"))}</p>
            <div style="white-space:pre-line">${esc(row.detail)}</div>
            ${row.id?`<h3>${h("Used by")}</h3><p>${esc(row.used.join(', ')||'—')}</p>`:`<p class="hint">${h("Model reference. Actual capabilities depend on the device and firmware.")}</p>`}`;
        };
        if(picker)line.querySelector('[data-choose]').onclick=()=>picker.choose(row.id);
        list.append(line);
      }
    };
    for(const x of box.querySelectorAll('select,input'))x.oninput=()=>{limit=40;paint();};
    more.onclick=()=>{limit+=40;paint();};
    paint();
  },
  _catalogPresetProviders(p){
    const providers=this._catalogProviders(p.device||{},p.kind);
    const review=this._converterReviewFor(p.id);
    // An adopted converter mapping is known to use Zigbee2MQTT; generic MQTT recipes need not.
    return p.kind==='mqtt_device'&&review?.decision==='adopted'&&review.status==='covered'&&!review.stale?providers.map(v=>v==='MQTT'?'Zigbee2MQTT':v):providers;
  },
  _catalogGesture(value){
    const raw=String(value??''),channel=raw.match(/_l([1-9])$/i);
    const action=channel?raw.slice(0,-channel[0].length):raw;
    const names={toggle:"Toggle / single press",single:"Single press",single_press:"Single press",multi_press_1:"Single press",double:"Native double press",double_click:"Native double press",double_press:"Native double press",multi_press_2:"Native double press",triple:"Triple press",triple_click:"Triple press",multi_press_3:"Triple press",long_press:"Long press",hold:"Long press",release:"Release",long_release:"Release",switch_on:"Switch on",switch_off:"Switch off",on:"Switch on",off:"Switch off",initial_press:"Initial press"};
    const name=names[action.toLowerCase()]?this._t(names[action.toLowerCase()]):action.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase());
    return name+(channel?' · L'+channel[1]:'');
  },
  _catalogEvidenceStatus(variants,has){
    if(!variants.length)return this._t("Not reported");
    const states=variants.map(v=>has(v));
    if(states.every(v=>v===true))return this._t("Advertised");
    if(states.every(v=>v===false))return this._t("Not listed");
    if(states.every(v=>v===null))return this._t("Not reported");
    return this._t("Varies by configuration");
  },
  _catalogCapabilityTable(title,bundled,installed,label1,label2,fields){
    const actions=[...new Set([...bundled,...installed].flatMap(v=>v.actions||[]))].sort((a,b)=>this._catalogGesture(a).localeCompare(this._catalogGesture(b)));
    const columns=[label1,label2],status=(variants,action)=>this._catalogEvidenceStatus(variants,v=>v.known===false?null:(v.actions||[]).includes(action));
    const titles=actions.map(a=>this._catalogGesture(a));
    const data=actions.map((a,i)=>[titles.filter(t=>t===titles[i]).length>1?titles[i]+' ('+a+')':titles[i],status(bundled,a),status(installed,a)]);
    if(fields)data.push(...fields);
    return `<section class="catalog-evidence"><h4>${esc(title)}</h4><div class="catalog-capability-table" role="table" aria-label="${esc(title)}"><div class="catalog-capability-line catalog-capability-heading" role="row"><div role="columnheader">${this._html("Input capability")}</div>${columns.map(c=>`<div role="columnheader">${esc(c)}</div>`).join('')}</div>
    ${data.map(([name,...values])=>`<div class="catalog-capability-line" role="row"><div role="rowheader">${esc(name)}</div>${values.map(v=>`<div role="cell" class="${v===this._t("Advertised")?'':'meta'}">${esc(v)}</div>`).join('')}</div>`).join('')||`<p class="hint">${this._html("No input actions declared.")}</p>`}</div></section>`;
  },
  _catalogProviderEvidence(m){
    const zigbee=m.converter.length||m.liveConverter.length, matter=m.matter.length||m.liveMatter.length;
    if(!zigbee&&!matter)return '';
    const kinds=[...new Set([...m.converter,...m.liveConverter].flatMap(c=>(c.relay_modes||[]).map(r=>r.kind)))];
    const labels={detach:"Detached relay",partial:"Partial decoupling",smart_bulb:"Smart bulb mode",scene:"Scene mode — verify relay behavior",procedure:"Decoupling requires additional physical steps"};
    const relayStatus=(rows,kind)=>this._catalogEvidenceStatus(rows,c=>(c.relay_modes||[]).some(r=>r.kind===kind));
    const relay=kinds.map(k=>[this._t(labels[k]||"Relay separation setting"),relayStatus(m.converter,k),relayStatus(m.liveConverter,k)]);
    return `<div class="catalog-variant catalog-capabilities"><h3>${this._html("Device capabilities")}</h3><p class="hint">${this._html("Advertised capabilities are not physical tests. Availability can vary by firmware, switch mode or physical control.")}</p>
    ${zigbee?this._catalogCapabilityTable('Zigbee2MQTT',m.converter.map(c=>({...c,known:!!c.actions?.length})),m.liveConverter.map(c=>({...c,known:c.action_enum})),this._t("Bundled reference"),this._t("Installed converter"),relay):''}
    ${matter?this._catalogCapabilityTable('Matter',m.matter.map(d=>({...d,actions:d.events||[]})),m.liveMatter.flatMap(d=>d.endpoints.map(e=>({actions:e.events,known:!!e.events?.length}))),this._t("Documented reference"),this._t("Home Assistant")):''}</div>`;
  },
  _catalogFirmwareCompatibility(m){
    const rules=(this._library?.converter_catalog?.firmware_rules||[]).filter(r=>m.converter.some(c=>r.vendor===c.vendor&&r.model===c.model));
    if(!rules.length&&!m.matter.some(v=>v.firmware?.length))return '';
    const readable=actions=>actions.map(a=>this._catalogGesture(a)).join(', ');
    return `<details class="catalog-disclosure catalog-variant" id="firmware-${esc(m.key)}"><summary>${this._html("Firmware compatibility")}</summary><p class="hint">${this._html("Reported firmware ranges are model references, not verified recipe versions.")}</p>
    ${rules.map(r=>this._catalogValueRows([[this._t("Firmware before {0}",{0:r.minimum}),readable(r.actions_before)],[this._t("Firmware {0} and later",{0:r.minimum}),readable(r.actions_from)]])).join('')}
    ${m.matter.filter(v=>v.firmware?.length).map(v=>this._catalogValueRows([['Matter · '+this._t("Firmware"),v.firmware.join(', ')]] )).join('')}</details>`;
  },
  _catalogTechnicalSources(m){
    if(!m.converter.length&&!m.liveConverter.length&&!m.matter.length&&!m.liveMatter.length&&!m.observations.length)return '';
    const relayRows=c=>(c.relay_modes||[]).map(r=>[r.property,(r.detached_values||[]).join(' / ')+(r.conditional?' · '+this._t("Conditional"):'')]);
    return `<details class="catalog-disclosure catalog-variant" id="sources-${esc(m.key)}"><summary>${this._html("Technical details and converter sources")}</summary>
    ${m.converter.map(c=>`<section><h4>Zigbee2MQTT · ${this._html("Bundled model capabilities")}</h4>${this._catalogValueRows([[this._t("Converter version"),this._library?.converter_catalog?.converter_version||this._t("Unknown")],[this._t("Firmware"),this._t("Model-level reference — depends on firmware and mode")],[this._t("Converter definitions"),String(c.variants??1)],[this._t("Evidence"),this._t("Not physically verified")],...relayRows(c)])}${this._converterActions(c.actions)}</section>`).join('')}
    ${m.liveConverter.map(c=>`<section><h4>Zigbee2MQTT · ${this._html("Advertised by installed converter")}</h4>${this._catalogValueRows([[this._t("Firmware"),c.firmware||this._t("Unknown")],[this._t("Evidence"),this._t("Not physically verified")],...relayRows(c)])}${c.action_enum?this._converterActions(c.actions):this._html("The installed converter does not declare an action enum.")}</section>`).join('')}
    ${m.matter.map(v=>`<section><h4>Matter · ${this._html("Documented model reference")}</h4>${this._catalogValueRows([[this._t("Firmware"),v.firmware?.join(', ')||this._t("Firmware not specified")],[this._t("Physical controls"),String(v.controls??'—')],[this._t("Layout"),this._t(v.layout==='wheel'?"Scroll wheel":"Buttons")],[this._t("Evidence"),v.evidence]])}${this._converterActions(v.events)}${this._html("Not physically verified")} · <a href="${esc(v.source)}" target="_blank" rel="noopener noreferrer">${this._html("Documentation")}</a></section>`).join('')}
    ${m.liveMatter.map(v=>`<section><h4>Matter · ${this._html("Advertised by Home Assistant")}</h4>${this._catalogValueRows([[this._t("Firmware"),v.firmware||this._t("Unknown")]])}${v.endpoints.map(e=>`<div class="row"><div class="grow"><b>${e.endpoint!==null?this._html("Endpoint {0}",{0:esc(e.endpoint)}):this._html("Physical control")}</b>${e.role?' · '+esc(this._remoteRoleTitle(e.role)):''}</div>${this._converterActions(e.events)}</div>`).join('')}</section>`).join('')}
    ${m.observations.map(p=>`<section><h4>${this._html("Community observations")}</h4><div class="meta">${esc(this._libraryLabel(p))}</div>${this._html("{0} reviewed reports",{0:p.reports?.length||0})}</section>`).join('')}</details>`;
  },
  _catalogMappingLink(info,row){
    const ref=this._catalogMappingRef(info,row),actions=ref.actions.join(' / ');
    return `<div class="meta">${esc([ref.status,actions,ref.recipe?.variant?.name|| (ref.recipe?this._presetOrigin(ref.recipe):''),ref.recipe?.device?.firmware].filter(Boolean).join(' · '))}</div>`;
  },
  _catalogValueRows(entries){
    return entries.length?`<dl class="catalog-values">${entries.map(([key,value])=>`<dt>${esc(key)}</dt><dd>${esc(value)}</dd>`).join('')}</dl>`:'';
  },
  _catalogModeLabel(key){return this._t(({operation_mode:"Operation mode",operation_mode_l1:"Operation mode L1",operation_mode_l2:"Operation mode L2",detach_relay:"Detached relay",detach_relay_mode:"Detached relay",external_trigger_mode:"External switch mode",switch_type:"Physical switch",mode:"Relay mode",tasmota_config:"Configuration fingerprint"})[key]||key);},
  _catalogModeValue(value){return (Array.isArray(value)?value:[value]).map(v=>({true:this._t("Yes"),false:this._t("No"),momentary:this._t("Momentary push-button (springs back)"),toggle:this._t("Toggle switch"),pulse:this._t("Pulse"),decoupled:this._t("Decoupled")})[String(v)]||String(v??this._t("Unknown"))).join(' / ');},
  _catalogTasmotaRows(c){
    if(!c)return [];
    const modeNames={0:"Toggle",1:"Follow",2:"Inverted follow",3:"Push-button",4:"Inverted push-button",5:"Push-button with hold",6:"Inverted push-button with hold",11:"Push-button dimming and double press",12:"Inverted push-button dimming and double press"};
    const rows=Object.entries(c).filter(([k,v])=>/^SwitchMode[1-8]$/.test(k)&&Number.isInteger(v)).map(([k,v])=>[k,v+' · '+this._t(modeNames[v]||"Other mode")]);
    for(const [key,name] of [['SetOption114',"External switch detached"],['SetOption73',"Onboard button detached"],['SwitchDebounce',"Switch debounce"],['ButtonDebounce',"Button debounce"],['SetOption32',"Hold threshold"]]){
      if(c[key]!==undefined)rows.push([this._t(name),typeof c[key]==='boolean'?this._catalogModeValue(c[key]):String(key==='SetOption32'?c[key]*100:c[key])+' ms']);
    }
    return rows;
  },
  _catalogHardwareRows(info){
    const rows=new Map();
    for(const [k,v] of Object.entries(info.settings||{})){
      const mode=['operation_mode_l1','operation_mode_l2','operation_mode','detach_relay','external_trigger_mode','switch_type'].find(s=>k===s||k.endsWith('_'+s));
      if(mode)rows.set(this._catalogModeLabel(mode),this._catalogModeValue(v));
    }
    for(const r of info.relay_settings||[])rows.set(this._catalogModeLabel(r.property),this._catalogModeValue(r.actual));
    for(const [k,v] of Object.entries(info.aqara_t2?.settings||info.aqara_reported_settings||{}))rows.set(this._catalogModeLabel(k),this._catalogModeValue(v));
    for(const [k,v] of this._catalogTasmotaRows(info.tasmota_configuration||info.tasmota_profile?.settings))rows.set(k,v);
    return [...rows];
  },
  _catalogInstalledDetail(info,row){
    const ref=this._catalogMappingRef(info,row),fp=info.fingerprint||{},z=row.zone,fw=info.converter_device?.firmware||fp.firmware||this._t("Unknown"),inputs=row.existing||[];
    const values=[[this._t("Provider"),this._catalogProviders(fp,'',info).join(' / ')],[this._t("Current mapping"),inputs.map(s=>this._inventoryInputDescription(s)).join(' / ')||this._t("No linked input")],[this._t("Library configuration"),ref.status]];
    if(inputs.some(s=>s.preferred_double==='software'||s.kind!=='tasmota_action'&&(z.rules||[]).some(r=>r.enabled!==false&&r.trigger?.source===this._sourceId(s)&&['double','double_auto','double_software'].includes(r.trigger.gesture))))values.push([this._t("Double tap window / minimum gap"),(z.double_press_window_ms??650)+' / '+(z.double_press_debounce_ms??50)+' ms']);
    else if(inputs.some(s=>s.preferred_double==='native'))values.push([this._t("Native event debounce"),(z.double_press_debounce_ms??50)+' ms']);
    if(ref.recipe)values.push([this._t("Recipe"),this._presetOrigin(ref.recipe)+' · '+(ref.recipe.actions||[]).join(' / ')]);
    const choices=this._matchingRecipeOptions(info,row).length;
    return `<details class="catalog-use" id="use-${esc(info.id+'|'+z.key+'|'+row.group)}"><summary><span class="grow"><b>${esc(info.name||info.id)}</b> · ${esc(z.name)}</span><small>${esc(fw)}</small>${this._inventoryStatus(row.declined?'kept':row.status)}${choices?'<small>'+this._html("Profile available to link")+'</small>':''}</summary>${this._catalogValueRows(values.concat(this._catalogHardwareRows(info)))}${this._isTasmotaDevice(info)?'<div class="meta">'+this._html(info.tasmota_live?"Live configuration verified":"Saved settings snapshot — not live verified")+'</div>':''}${this._matchingRecipeButtons(info,row,true)}
      <button class="btn" data-action="inspect-installed-switch" data-device-id="${esc(info.id)}" ${this._busy||this._learning?'disabled':''}>${this._html(row.declined||row.status==='same'?"Inspect or test":"Review switch setup")}</button></details>`;
  },
  _catalogPresetDetail(p,model){
    const d=p.device||{},versions=[...new Set([d.firmware,...(this._library?.verified_firmware_versions?.[p.id]||[])].filter(Boolean))];
    const learned=p.origin==='learned'&&!p.variant,verified=learned?versions:[];
    const rows=[...(p.variant?[[this._t("Profile name"),p.variant.name],[this._t("Based on"),this._presetTitle((this._library?.presets||[]).find(x=>x.id===p.variant.base_id)||{kind:this._t("Original profile unavailable")})]]:[]),[this._t("Provider"),this._catalogPresetProviders(p).join(' / ')||this._t("Unknown")],[this._t("Firmware"),versions.join(', ')||this._t("Firmware not specified")],
      ...(d.hardware?[[this._t("Hardware revision"),d.hardware]]:[]),[this._t("Input mapping"),this._presetTitle(p)],[this._t("Gesture detection"),this._presetGesture(p)],
      ...(p.gesture==='software'?[[this._t("Double tap window / minimum gap"),p.window_ms+' / '+p.gap_ms+' ms']]:p.gesture==='native'?[[this._t("Native event debounce"),p.gap_ms+' ms']]:[])];
    for(const [k,v] of Object.entries(p.modes||{})){
      if(k==='tasmota_config'){
        const config=model.installed.find(i=>v.includes(i.settings?.tasmota_config)&&i.tasmota_configuration);
        rows.push([this._catalogModeLabel(k),v.map(s=>s.slice(0,12)).join(' / ')]);
        rows.push(...(config?this._catalogTasmotaRows(config.tasmota_configuration):[[this._t("Device settings"),this._t("Only the configuration fingerprint was retained for this recipe.")]]));
      }else rows.push([this._catalogModeLabel(k),this._catalogModeValue(v)]);
    }
    const summaryModes=Object.entries(p.modes||{}).filter(([k])=>k!=='tasmota_config').map(([k,v])=>[this._catalogModeLabel(k),this._catalogModeValue(v)]);
    const tasmotaMode=rows.find(([k])=>k==='SwitchMode1')?.[1]?.replace(/^\d+ · /,'');
    const profileName=p.variant?.name||tasmotaMode||((p.modes?.external_trigger_mode?.length===1&&p.modes.external_trigger_mode[0]==='pulse')||p.modes?.switch_type?.length===1&&p.modes.switch_type[0]==='momentary'?this._t("Momentary push-button (springs back)"):this._presetGesture(p));
    const inputNames=(p.actions||[]).map(a=>this._catalogGesture(a));
    const linked=new Set(model.installed.flatMap(info=>this._inventoryMappings(info).filter(row=>row.zone.recipe_links?.some(l=>l.group===row.group&&l.preset_id===p.id)).map(row=>row.zone.key))).size;
    const action=(key,label)=>`<button class="btn" data-action="${key}" data-preset-id="${esc(p.id)}" ${this._busy||this._learning?'disabled':''}>${this._html(label)}</button>`;
    return `<div class="catalog-variant"><div class="row catalog-profile-header"><div class="grow"><h4>${esc(profileName)}</h4><div class="meta">${esc(this._catalogPresetProviders(p).join(' · '))} · ${esc(this._presetOrigin(p))}</div></div><div class="meta">${verified.length?this._html("Verified on firmware: {0}",{0:esc(verified.join(', '))}):esc(versions.join(', ')||this._t("Firmware not specified"))}<div>${this._html("Linked to {0} light(s)",{0:linked})}</div></div></div>
    ${this._catalogValueRows([[this._t("Profile inputs"),inputNames.join(' / ')||this._presetGesture(p)],...(p.gesture==='software'?[[this._t("Gesture detection"),this._presetGesture(p)]]:[]),...summaryModes])}
    ${this._converterRecipeHint(p)}
    <div class="inline">${action('extend-profile',"Extend profile")}${['learned','community'].includes(p.origin)&&d.firmware&&model.installed.some(i=>this._inventoryMappings(i,p.id).some(r=>!r.declined&&r.candidate&&(r.status!=='same'&&r.status!=='output'||this._matchingRecipeOptions(i,r).some(x=>x.id===p.id))))?action('recipe-updates-review',this._libraryRecipe(p)?"Use library settings":"Review & apply to compatible lights"):''}${!this._libraryRecipe(p)?action('delete-switch-preset',"Remove"):''}</div><details class="catalog-disclosure" id="profile-tech-${esc(p.id)}"><summary>${this._html("Technical profile details")}</summary>${this._catalogValueRows(rows)}</details>${this._converterReviewMarkup([this._converterReviewFor(p.id)].filter(Boolean))}</div>`;
  },
  _catalogPendingReview(model){
    const pending=model.installed.filter(info=>this._inventoryHardware(info)==='update'||this._inventoryMappings(info).some(r=>!r.declined&&['new','update','review'].includes(r.status)));
    if(!pending.length)return '';
    return `<div class="catalog-variant"><h3>${this._html("Switches to review")}</h3>${pending.map(info=>`<div class="row"><b class="grow">${esc(info.name||info.id)}</b><button class="btn primary" data-action="inspect-installed-switch" data-device-id="${esc(info.id)}" ${this._busy||this._learning?'disabled':''}>${this._html("Review switch setup")}</button></div>`).join('')}</div>`;
  },
  _catalogMarkup(){
    const local=this._switchLibraryTab==='local';
    const models=this._catalogModels().map(m=>({...m,recipes:m.recipes.filter(p=>local!==this._libraryRecipe(p))})).filter(m=>local?m.recipes.length:m.converter.length||m.matter.length||m.liveConverter.length||m.liveMatter.length||m.recipes.length||m.observations.length||m.installed.length),selected=models.find(m=>m.key===this._catalogModel),query=fold(this._libraryQuery||''),filter=this._catalogProvider||'all';
    if(selected){
      const ctx=this._catalogContext||{},used=selected.installed.flatMap(info=>this._inventoryMappings(info).filter(r=>r.status!=='output').map(row=>({info,row})));
      used.sort((a,b)=>Number(b.info.id===ctx.device&&b.row.zone.key===ctx.zone&&b.row.group===ctx.group)-Number(a.info.id===ctx.device&&a.row.zone.key===ctx.zone&&a.row.group===ctx.group));
      const recipes=[...selected.recipes].sort((a,b)=>Number(b.id===ctx.recipe)-Number(a.id===ctx.recipe)||String(b.device?.firmware||'').localeCompare(String(a.device?.firmware||''),undefined,{numeric:true}));
      return `<div class="card catalog-model-detail"><div class="row"><div class="grow"><h2>${esc(selected.vendor+' · '+selected.model)}</h2><div class="meta">${esc([...selected.providers].sort().join(' · '))}</div></div><button class="btn" data-action="back-catalog-model">${this._html(ctx.origin==='installed'?"Back to installed switches":ctx.origin==='learn'?"Back to switch setup":ctx.origin==='local'?"Back to my recipes":"Back to catalog")}</button></div>
        ${recipes.length?`<h3>${this._html("Configuration profiles")}</h3>${recipes.map(p=>this._catalogPresetDetail(p,selected)).join('')}`:`<div class="row"><p class="hint grow">${this._html("No reusable profile is saved for this model.")}</p></div>`}
        ${this._catalogPendingReview(selected)}
        ${this._catalogProviderEvidence(selected)}
        ${this._catalogFirmwareCompatibility(selected)}
        ${this._catalogTechnicalSources(selected)}
        ${this._recipeUpdatesMarkup()}
        ${used.length?`<h3>${this._html("Configurations in use")}</h3>${used.map(({info,row})=>this._catalogInstalledDetail(info,row)).join('')}`:''}
        </div>`;
    }
    const providers=[...new Set(models.flatMap(m=>[...m.providers]))].sort();
    const filtered=models.filter(m=>(filter==='all'||m.providers.has(filter))&&fold([m.vendor,m.model,...m.providers,...m.recipes.flatMap(p=>[p.variant?.name,p.device?.model,p.device?.model_id,p.device?.firmware,...(p.actions||[])]),...m.converter.flatMap(c=>[this._converterAlias(c),...(c.actions||[])]),...m.matter.flatMap(r=>[r.model,...(r.aliases||[])])].join(' ')).includes(query));
    const pageSize=25,pages=Math.max(1,Math.ceil(filtered.length/pageSize)),page=Math.min(this._catalogPage||0,pages-1);
    return `${this._manualPresetMarkup()}<div class="card"><div class="row"><div class="grow"><h2>${this._html(local?"My recipes":"Device catalog")} (${models.length})</h2><p class="hint">${this._html(local?"Your learned and manually defined device recipes, grouped by model.":"One list of supported models, configuration variants and provider references. Converter declarations are not physical tests.")}</p></div>${local?`<button class="btn" data-action="new-manual-preset">${this._html("Add manual entry")}</button><button class="btn" data-action="export-switch-presets">${this._html("Download learned recipes")}</button>`:''}</div>
      <div class="inline"><div class="field grow"><label for="switch-library-search">${this._html("Search")}</label><input id="switch-library-search" type="search" value="${esc(this._libraryQuery||'')}" placeholder="${this._html("Search switch models…")}"></div><div class="field"><label for="catalog-provider">${this._html("Provider")}</label><select id="catalog-provider"><option value="all">${this._html("All providers")}</option>${providers.map(p=>`<option value="${esc(p)}" ${filter===p?'selected':''}>${esc(p)}</option>`).join('')}</select></div></div>
      <div class="catalog-grid catalog-heading"><b>${this._html("Model")}</b><b>${this._html("Provider")}</b><b>${this._html("Library configurations")}</b><span></span></div>
      ${filtered.slice(page*pageSize,(page+1)*pageSize).map(m=>`<div class="catalog-grid catalog-row"><div><b>${esc(m.vendor+' · '+m.model)}</b><div class="meta">${esc(m.converter.map(c=>this._converterAlias(c)).filter(Boolean).join(' · ')||m.matter[0]?.model||'')}</div></div><div class="catalog-providers">${[...m.providers].sort().map(p=>`<span class="tag">${esc(p)}</span>`).join(' ')}</div><div>${m.recipes.length?this._html("{0} reusable recipe(s)",{0:m.recipes.length}):this._html(m.installed.length?"Saved configuration":"Reference only")}<div class="meta">${[m.converter.length||m.liveConverter.length?this._t("Converter reference"):'',m.matter.length||m.liveMatter.length?this._t("Matter reference"):'',m.installed.length?this._t("{0} used device(s)",{0:m.installed.length}):''].filter(Boolean).map(esc).join(' · ')}</div></div><button class="btn" data-action="open-catalog-model" data-model-key="${esc(m.key)}">${this._html("View details")}</button></div>`).join('')||'<p class="hint">'+this._html("No matching models.")+'</p>'}
      ${pages>1?`<div class="inline"><button class="btn" data-action="catalog-page" data-step="-1" ${page===0?'disabled':''}>${this._html("Previous")}</button><span class="meta grow">${this._html("Page {0} of {1}",{0:page+1,1:pages})}</span><button class="btn" data-action="catalog-page" data-step="1" ${page+1>=pages?'disabled':''}>${this._html("Next")}</button></div>`:''}</div>`;
  }
};}
