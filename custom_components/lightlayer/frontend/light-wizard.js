/** Guided creation uses the same unsaved draft, pickers, switch tests and save API as the full editor. */
export function wizardIssue(p,step,allowPendingRelay=false){
  const d=p._draft, lights=d.lights||[], relays=d.relay_outputs||[], kind=d.lighting_type;
  if(step===0&&p._creation&&!p._creation.applied)return p._t("Apply the selected settings first.");
  if(step===0&&!String(d.name||'').trim())return p._t("Enter a light name.");
  if(step===1){
    if(!lights.length&&!relays.length)return p._t("Add at least one smart light or relay output.");
    if(kind==='SMART_RELAY_NORMAL_LIGHT'&&(lights.length||!relays.length))return p._t("Choose relay outputs only for conventional bulbs, or change the lighting type.");
    if(kind==='SMART_RELAY_SMART_LIGHT'&&(!lights.length||(!relays.length&&!allowPendingRelay)))return p._t("Select both the smart bulbs and the relay that supplies them.");
    if(['DIRECT_CONNECT_SMART_LIGHT','SMART_LIGHT_WITH_NORMAL_SWITCH'].includes(kind)&&(!lights.length||relays.length))return p._t("Select smart bulbs only, or change the lighting type.");
  }
  if(step===2){
    const outputs=new Set([...lights,...relays,...p._zones.flatMap(z=>[...(z.lights||[]),...(z.relay_outputs||[])])]);
    const inputs=new Set([...d.sources,...p._zones.flatMap(z=>z.sources||[])].filter(s=>s.kind==='entity').map(s=>s.entity_id));
    if([...outputs].some(id=>inputs.has(id)))return p._t("A relay or light output cannot also be used as a state-based switch input. Use a separate button event or remove the conflicting input.");
  }
  // Input mappings are reviewed without deleting rules by the Save dialog.
  return '';
}

export function wizardView(p,esc){
  const d=p._draft,step=p._wizardStep,h=(key,args)=>p._html(key,args);
  const steps=[p._t("Name & room"),p._t("Light outputs"),p._t("Physical switch"),p._t("Lighting scheme"),p._t("Behaviors"),p._t("Review & save")];
  const titles=[p._t("What light are you setting up?"),p._t("Which devices turn the light on and off?"),p._t("How will you control the light?"),p._t("How should the light look?"),p._t("What else should the light do?"),p._t("Review your new light")];
  const hints=[
    p._t("Choose a familiar name and the room where the light belongs. LightLayer creates one virtual Home Assistant light for everything you configure here."),
    p._t("Select the actual bulbs or relay outputs that should respond together. Do not select an existing LightLayer virtual light."),
    p._t("A physical switch is optional and can be different from the relay supplying power. Choose the switch or button you actually press. Use a matching library preset, or learn it if no suitable mapping is available."),
    p._t("Choose a reusable lighting scheme, or keep independent settings. Smart bulbs can have different brightness and color during the day; normal relay-controlled bulbs can only turn on and off."),
    p._t("Single presses normally toggle the light. Add optional actions for other gestures, such as a double press, or configure a motion sensor or a schedule. You can do this later."),
    p._t("Check the selected devices and behavior before creating your light. You can edit any step without starting over.")
  ];
  const locked=p._busy||p._learning, disabled=locked?'disabled':'';
  const edit=i=>`<button class="btn" data-action="wizard-step" data-step="${i}" ${disabled}>${h("Edit")}</button>`;
  const summary=(name,body,i)=>`<div class="wizard-summary-row"><div class="grow"><b>${esc(name)}</b><div class="wizard-summary-value">${body}</div></div>${edit(i)}</div>`;
  const nameList=ids=>ids.map(id=>`<div>${esc(p._entityName(id))}<small> · ${esc(id)}</small></div>`).join('');
  const choices=[
    ['auto',p._t("Not sure — detect automatically")],
    ['DIRECT_CONNECT_SMART_LIGHT',p._t("Smart bulbs with constant power")],
    ['SMART_RELAY_NORMAL_LIGHT',p._t("Ordinary bulbs controlled by a smart relay")],
    ['SMART_RELAY_SMART_LIGHT',p._t("Smart bulbs powered through a smart relay")],
    ['SMART_LIGHT_WITH_NORMAL_SWITCH',p._t("Smart bulbs with a conventional wall switch")]
  ];

  const output=(kind,items,title,hint)=>`<div class="card output-card"><div class="output-heading"><h3>${esc(title)}</h3><p class="hint">${esc(hint)}</p></div>${p._devicePicker?.(kind)||""}<div class="list-add">${p._entitySelector('add-'+kind,kind==='light'?'light':'switch')}<button class="btn primary" data-action="add-${kind}">${h("+ Add")}</button></div><div class="output-items">${kind==='light'?'<div class="hint" role="status" data-output-capabilities style="white-space:pre-line;overflow-wrap:anywhere"></div>':''}${items.length?items.map((id,i)=>`<div class="row"><div class="grow"><b>${esc(p._entityName(id))}</b><div class="meta">${p._haLink(id)}</div></div><button class="btn danger" data-action="remove-${kind}" data-index="${i}">${h("Remove")}</button></div>`).join(''):`<div class="empty">${h("No outputs selected yet")}</div>`}</div></div>`;
  const switchStep=()=>`<p class="hint">${h("Learning may save a local switch recipe. Explicitly confirmed device settings are applied to that device immediately and are not undone if you cancel this light.")}</p><div class="wizard-switches" id="lightlayer-inputs">${p._inputs()}${p._inputLearningCurrent()?'':p._capabilityProgressMarkup()+p._doubleTestMarkup()+p._calibrationMarkup()}</div><p class="hint">${h("Additional gestures can be assigned in the Behaviors step. If you have no physical switch, just continue.")}</p>`;
  const schemeStep=()=>{
    const v=p._effectiveFadeSettings(d).settings,bulbs=!!d.lights.length;
    return `<div class="card">${p._field('scheme_id',p._t("Lighting scheme source"),'select',{choices:[['',p._t("Custom · this light only")],...p._sharedProfiles.map(s=>[s.id,s.name])]})}<div class="hint" role="status" data-profile-support style="white-space:pre-line;overflow-wrap:anywhere"></div><div data-scheme-preview>${p._schedulePreview(v,bulbs)}</div></div>${!p._scheme(d)&&bulbs?`<details class="card" id="wizard-brightness"><summary>${h("Customize brightness and fades (optional)")}</summary><div class="grid cols3">${['day','evening','night'].map(k=>p._field(k+'_brightness',p._t(k.charAt(0).toUpperCase()+k.slice(1))+' · '+p._t("Brightness (%)"),'number',{min:1,max:100})).join('')}</div><div class="grid cols2">${p._field('fade_in',p._t("Fade IN (seconds)"),'number',{min:0,max:60,step:.1})}${p._field('fade_out',p._t("Fade OUT (seconds)"),'number',{min:0,max:60,step:.1})}</div><p class="hint">${h("You can customize schedules, color temperature and individual bulbs in the full editor later.")}</p></details>`:''}`;
  };
  const behaviorStep=()=>`<div>${d.sources.length?`<div class="card"><h3>${h("Switch gestures")}</h3>${p._inputGroups(d.sources).map(g=>`<div class="wizard-gesture-group"><b>${esc(p._inputGroupTitle(g))}</b>${g.items.map(x=>p._inputGestureMarkup(x.source,x.index)).join('')}</div>`).join('')}</div>`:`<p class="hint">${h("No physical switch linked. You can still add a time, presence or other Home Assistant trigger.")}</p>`}${p._behaviorEditor(p._defaultWhenMarkup(d))}</div>`;
  const review=()=>{
    const area=d.area_id?p._areaName(d.area_id):p._t("Not assigned");
    const assignments=p._inputAssignments(d),unassigned=assignments.filter(x=>!x.fallback&&!x.routed.length&&!x.local.some(({rule})=>rule.enabled!==false));
    const actions=assignments.map(x=>`<div>${esc(p._sourceTitle(x.source))} · ${esc(p._gestureTitle(x.gesture))} → ${esc(x.fallback?p._defaultAction(x.source,x.gesture):[...x.local.filter(a=>a.rule.enabled!==false).map(a=>p._assignedAction(a.rule)),...x.routed.map(r=>p._assignedAction(r))].join(', ')||p._t("No behavior assigned"))}</div>`).join('');
    return `<div class="card wizard-review">${summary(steps[0],`<strong>${esc(d.name)}</strong> · ${esc(area)}`,0)}${summary(steps[1],esc(p._typeLabel(d))+(d.lights.length?'<div><b>'+h("Smart bulbs")+'</b></div>'+nameList(d.lights):'')+ (d.relay_outputs.length?'<div><b>'+esc(p._relayRole().title)+'</b></div>'+nameList(d.relay_outputs):'')+(d.lights.length&&d.relay_outputs.length?'<div>'+h(d.keep_relay_power?"Keep bulbs powered when switching lights OFF":"Cut supply power after switching bulbs OFF")+'</div>':''),1)}${summary(steps[2],d.sources.length?p._inputGroups(d.sources).map(g=>`<div>${esc(p._inputGroupTitle(g))}</div>`).join(''):h("No physical switch linked"),2)}${summary(steps[3],esc(p._scheme(d)?.name||p._t("Custom · this light only"))+p._schedulePreview(p._effectiveFadeSettings(d).settings,!!d.lights.length),3)}${summary(steps[4],actions+(d.rules||[]).concat(d.behaviors||[]).map(r=>`<div>${esc(r.name)} · ${r.enabled===false?h("Disabled"):h("Enabled")}</div>`).join('')||h("No additional behaviors"),4)}</div>${unassigned.length?`<p class="hint">${h("Some linked gestures have no active action. This is fine; they will not run a light behavior until configured.")}</p>`:''}<div class="callout">${h("Save creates a managed Home Assistant light. It does not send relay power commands. After saving, test the virtual light and any linked physical switches.")}</div>`;
  };
  let body;
  if(step===0)body=(!p._creation&&!d.lights.length&&!d.relay_outputs.length&&!d.sources?.length&&!d.behaviors?.length?
    `<button type="button" class="btn" data-action="discover-lights" ${disabled}>${h("Discover lights")}</button>`:'')+(p._creationChoices?.()||'')+`<div class="card"><div class="grid cols2">${p._field('name',p._t("Light name"))}${p._areaField()}</div><p class="hint">${h("For example: Kitchen ceiling, Bedroom lamps or Dining table.")}</p></div>`;
  if(step===1){
    const {lights:showLights,relays:showRelays}=p._wiringVisibility(),role=p._relayRole();
    body=`<div class="card">${p._field('lighting_type',p._t("What kind of lighting do you have?"),'select',{choices:choices.map(([v,n])=>[v,n])})}${p._wiringPreview()}</div><div class="output-layout">${showLights?output('light',d.lights,p._t("Smart bulbs"),p._t("Pick the light entities that you want to control together.")):''}${showRelays?output('relay',d.relay_outputs,role.title,role.hint):''}</div>${p._wiringExtras()}${showLights&&showRelays&&d.lights.length&&d.relay_outputs.length?`<div class="card">${p._powerPolicy()}</div>`:''}${d.lights.length||d.relay_outputs.length?`<div class="card">${p._outputVisibility()}</div>`:''}<div class="card">${p._areaField()}</div>`;
  }
  if(step===1&&p._branchCard)body=p._relayWarnings([d])+(d.branches?.length?p._branchCard():body+p._branchCard());
  if(step===1&&d.lighting_type==='SMART_RELAY_SMART_LIGHT'&&d.lights.length&&!d.relay_outputs.length)
    body+=`<p class="hint">${h("You can also link the switch in the next step to look for its relay.")}</p>`;
  if(step===1)body+=p._roomReview?.()||'';
  if(step===2)body=switchStep();
  if(step===3)body=p._tour&&d.lights.length?p._profiles():schemeStep();
  if(step===4)body=behaviorStep();
  if(step===5)body=review()+`<div class="hint" data-profile-support hidden></div>`;
  if((step===1||step===2)&&p._creation?.applied)body+=`<button class="btn" data-action="wizard-step" data-step="5" ${disabled}>${h("Skip to review")}</button>`;
  return `<div id="light-wizard" class="light-wizard"><div class="page-title"><div><h1>${h("Add light")}</h1><p>${h("Step {0} of {1}",{0:step+1,1:steps.length})}</p></div><button class="btn" data-action="wizard-full-editor" ${disabled}>${h("Open full editor")}</button></div><div class="wizard-progress" aria-label="${h("Setup progress")}">${steps.map((title,i)=>`<button type="button" class="wizard-progress-step ${i===step?'current':i<step?'complete':''}" data-action="wizard-step" data-step="${i}" ${i===step?'aria-current="step"':''} ${locked||i>=step?'disabled':''}><span>${i<step?'✓':i+1}</span><small>${esc(title)}</small></button>`).join('')}</div><section class="stage wizard-stage" id="wizard-step-content"><h2 tabindex="-1">${esc(titles[step])}</h2><p class="hint wizard-intro">${esc(hints[step])}</p>${p._tourPanel(step)}${body}</section>${p._learning?`<p class="hint">${h("Finish or cancel the active input test before leaving this light.")}</p>`:''}<div class="bar wizard-bar"><button class="btn" data-action="wizard-cancel" ${disabled}>${h("Cancel")}</button><span class="grow"></span>${step>0?`<button class="btn" data-action="wizard-step" data-step="${step-1}" ${disabled}>${h("Back")}</button>`:''}${step<5?`<button class="btn primary" data-action="wizard-step" data-step="${step+1}" ${disabled}>${step===2&&!d.sources.length?h("Continue without a switch"):h("Next")}</button>`:`<button class="btn primary" data-action="save-zone" ${disabled}>${h("Save light")}</button>`}</div></div>`;
}

// Match explicit endpoints only. Gesture counts (multi_press_2) are not channels.
function endpoint(...labels){
  const found=new Set();
  for(const label of labels){
    for(const m of String(label||'').matchAll(/(?:^|[ ._-])(?:l|ch|channel|relay|input|button|switch|output|power)[ _-]?([1-8])(?=$|[ ._-])/gi))found.add(m[1]);
  }
  return found.size>1?null:[...found][0]||'';
}

export function outputRoles(esc){return {
  _discoveryCandidates(){
    const meta=this._entityMeta,states=this._hass.states,owned=this._ownedOutputs();
    const used=new Set();
    for(const entry of this._entries){
      for(const id of Object.values(entry.light_entity_ids||{}))owned.add(id);
      for(const z of entry.managed_lights||[]){
        for(const id of z.lights||[]){
          const members=states[id]?.attributes?.entity_id;
          if(Array.isArray(members))for(const member of members)owned.add(member);
        }
      }
      for(const z of [...(entry.managed_lights||[]),...(entry.standalone_controls||[])]){
        for(const s of z.sources||[])if(s.entity_id)used.add(s.entity_id);
      }
    }
    const ids=Object.keys(states).filter(id=>!meta[id]?.disabled_by&&!meta[id]?.category&&
      meta[id]?.platform!=='lightlayer'&&states[id].state!=='unavailable'&&!owned.has(id));
    const bulbs=ids.filter(id=>id.startsWith('light.')&&!used.has(id)&&meta[id]?.platform!=='group'&&
      ['on','off'].includes(states[id].state)&&!Array.isArray(states[id].attributes?.entity_id))
      .sort((a,b)=>this._entityName(a).localeCompare(this._entityName(b)));
    return {bulbs,ids,used};
  },
  _discoveryMatches(id,room){
    const {bulbs,ids,used}=this._discoveryCandidates();
    const sameRoom=x=>room&&this._entityArea(x)===room;
    const inputs=[],sensors=[];
    for(const x of ids.filter(sameRoom)){
      const attrs=this._hass.states[x].attributes||{};
      if(x.startsWith('binary_sensor.')&&['occupancy','motion','presence'].includes(attrs.device_class))sensors.push(x);
      if(x.startsWith('event.')&&(attrs.device_class==='button'||attrs.event_types?.some?.(t=>/press|click/i.test(t))))inputs.push(x);
    }
    const local=new Set(this._zones.filter(z=>room&&this._entry.entity_areas?.[z.key]===room)
      .map(z=>this._scheme(z)?.id).filter(Boolean));
    return {bulbs,used,inputs,sensors,others:bulbs.filter(x=>x!==id&&sameRoom(x)),local};
  },
  _discoverLights(){
    const draft=this._draft,controller=this._entryId;
    if(this._zoneKey||!draft||this._creation||draft.lights.length||draft.relay_outputs.length||this._busy)return;
    const dialog=document.createElement('dialog');
    dialog.className='import-dialog';
    dialog.dataset.discover='';
    dialog.setAttribute('aria-label',this._t("Discover lights"));
    const {bulbs}=this._discoveryCandidates();
    const option=(v,label)=>`<option value="${esc(v)}">${esc(label)}</option>`;
    dialog.innerHTML=`<header class="import-header"><h2>${this._html("Discover lights")}</h2></header>
      <div class="import-body" style="overflow-wrap:anywhere">
      <p class="hint">${this._html("Only available, unassigned bulbs are listed. Suggestions change the draft only. Confirm any power relay separately in the wiring step.")}</p>
      ${bulbs.length?`<label class="field">${this._html("Light output")}<select class="input" data-output>${bulbs.map(id=>option(id,this._entityName(id)+' · '+id)).join('')}</select></label>
      <p class="hint" data-caps></p>
      <div class="grid cols2"><label class="field">${this._html("Light name")}<input class="input" data-name maxlength="100"></label>
      <label class="field">${this._html("Room")}<select class="input" data-room>${option('',this._t("Not assigned"))}${this._areas.map(a=>option(a.id,a.name)).join('')}</select></label></div>
      <p class="hint">${this._html("High confidence · Name and room come from HA. Change either here. Changing the room resets room suggestions.")}</p>
      <div data-matches></div>`:this._html("No available unassigned bulbs found.")}</div>
      <footer class="import-footer"><button class="btn" data-cancel>${this._html("Cancel")}</button>
      ${bulbs.length?`<button class="btn primary" data-accept>${this._html("Use selected suggestions")}</button>`:''}</footer>`;
    this.shadowRoot.append(dialog);
    dialog.onclose=()=>dialog.remove();
    const find=key=>dialog.querySelector('[data-'+key+']');
    find('cancel').onclick=()=>dialog.close();
    dialog.showModal();
    if(!bulbs.length)return;
    const output=find('output'),room=find('room'),name=find('name'),matches=find('matches');
    const review=()=>{
      const {others,inputs,sensors,local,used}=this._discoveryMatches(output.value,room.value);
      const group=(title,kind,items)=>items.length?`<fieldset class="card" style="min-width:0"><legend>${esc(title)}</legend>
        <p class="hint">${items.length>1?this._html("Multiple matches · choose each intended device."):this._html("Possible match · same HA room. Check before linking.")}</p>
        ${items.map(id=>`<label class="check" style="display:block"><input type="checkbox" data-pick="${kind}" value="${esc(id)}" ${used.has(id)?'disabled':''}>
          ${esc(this._entityName(id))} · ${esc(id)} ${used.has(id)?this._html("Already linked to another control"):''}</label>`).join('')}</fieldset>`:'';
      matches.innerHTML=group(this._t("Additional bulbs"),'bulb',others)+group(this._t("Physical switch"),'input',inputs)+
        group(this._t("Presence sensors"),'sensor',sensors)+
        `<label class="field">${this._html("Lighting scheme")}<select class="input" data-scheme>
          ${option('',this._t("Custom · this light only"))}${this._sharedProfiles.map(p=>option(p.id,p.name+(local.has(p.id)?' · '+this._t("Used in this room"):''))).join('')}</select></label>
          <p class="hint">${local.size>1?this._html("Several schemes are used here. Choose one or keep custom settings."):local.size?this._html("Suggested because other lights in this room use this scheme."):this._html("No room match. Keep custom settings or choose a scheme.")}</p>`;
      const defaults=this._roomSettings(room.value);
      find('scheme').value=draft.scheme_id||defaults.settings.scheme_id||(local.size===1?[...local][0]:'');
      if(defaults.settings.scheme_id)matches.querySelector('.hint:last-child').textContent=this._t("Room defaults");
    };
    room.onchange=review;
    output.onchange=async()=>{
      const id=output.value;
      name.value=(draft.name||this._entityName(id)).slice(0,100);
      room.value=this._areaEdited?draft.area_id:this._entityArea(id);
      review();
      const caps=find('caps');
      caps.textContent=this._t("Reading light capabilities…");
      try{
        const data=await this._ws('light_capabilities',{entity_ids:[id]});
        if(output.value===id)caps.textContent=this._t("Capabilities reported by Home Assistant")+' · '+this._capabilityLine(data.lights[id]);
      }catch{if(output.value===id)caps.textContent=this._t("Some capabilities are unknown");}
    };
    find('accept').onclick=()=>{
      if(draft.sources.length||draft.behaviors.length||controller!==this._entryId||this._draft!==draft||this._busy||this._creation)return dialog.close();
      const selected=kind=>[...matches.querySelectorAll('[data-pick="'+kind+'"]:checked')].map(x=>x.value);
      const lights=[output.value,...selected('bulb')],inputs=selected('input'),sensors=selected('sensor');
      const current=this._discoveryMatches(output.value,room.value);
      if(!name.value.trim()){name.focus();return;}
      if((room.value&&!this._areaName(room.value))||!current.bulbs.includes(output.value)||lights.slice(1).some(x=>!current.others.includes(x))||
         inputs.some(x=>current.used.has(x)||!current.inputs.includes(x))||sensors.length>32||
         sensors.some(x=>!current.sensors.includes(x))||draft.lights.length||draft.relay_outputs.length){
        find('caps').textContent=this._t("Review device availability and select up to 32 presence sensors.");
        return;
      }
      draft.name=name.value.trim();
      draft.lights=lights;
      this._setAreaSelection(room.value||'__unassigned__');
      draft.scheme_id=find('scheme').value;
      for(const entity_id of inputs)draft.sources.push({kind:'event',entity_id});
      if(sensors.length){
        this._newBehavior('motion');
        Object.assign(draft.behaviors.find(b=>b.type==='motion'),{enabled:true,motion_entity:sensors[0],
          motion_additional:sensors.slice(1),motion_match:'any'});
      }
      this._dirty=true;
      dialog.close();
      this._render();
    };
    output.onchange();
  },
  _supplyCandidate(){
    const d=this._draft;
    if(d?.branches?.length||!d?.lights?.length||!d.sources?.length||d.standalone||d.relay_outputs?.length||
       !['auto','SMART_RELAY_SMART_LIGHT'].includes(d.lighting_type))return;
    const meta=this._entityMeta,devices=new Set(),channels=new Set();
    for(const src of d.sources){
      const id=this._controlDeviceId(src);
      if(!id)return;
      devices.add(id);
      if(meta[src.entity_id]?.device_id)devices.add(meta[src.entity_id].device_id);
      if(src.topic)for(const dev of [...this._devices,this._deviceInfo]){
        if(dev?.mqtt_topic===src.topic)devices.add(dev.id);
      }
    }
    if(devices.size!==1)return;
    const [device]=devices,info=this._deviceInfo?.id===device?this._deviceInfo:null;
    const channel=(id,...values)=>endpoint(info?.entity_markers?.[id],meta[id]?.name,id?.split('.')[1],...values);
    for(const src of d.sources)channels.add(channel(src.entity_id,src.subtype,src.event_type,src.button));
    if(channels.size!==1||channels.has(null))return;
    const [input]=channels;
    const settings=new Set((info?.relay_settings||[]).map(r=>r.entity_id));
    const outputs=Object.keys(meta).filter(id=>{
      const e=meta[id];
      if(!id.startsWith('switch.')||e.device_id!==device||e.category||e.platform==='lightlayer'||settings.has(id))return false;
      return !/(?:^|[ _.-])(?:detach\w*|decoupl\w*|interlock|child[ _-]?lock|led|indicator|backlight|power[ _-]?on|inching|pulse|auto[ _-]?off|mode|config)(?:$|[ _.-])/i.test(id+' '+e.name);
    });
    // Count channels before availability and ownership checks. An offline
    // sibling must never make an ambiguous device appear single-channel.
    const model=info?.model||meta[outputs[0]]?.model||'';
    const multi=outputs.length>1||/LLKZMK12LM|MINI-ZB2GS|ZBM5-3C/i.test(model)||
      (info?.channel_count>1&&!/ZBMINIR2/i.test(model));
    if(multi&&!input)return;
    const matches=outputs.filter(id=>{
      const out=channel(id);
      return out!==null&&(multi?out===input:input&&out?input===out:!input||input==='1');
    });
    if(matches.length!==1)return;
    const [id]=matches;
    if(meta[id].disabled_by||!['on','off'].includes(this._hass?.states?.[id]?.state)||this._ownedOutputs().has(id)||
       d.lights.includes(id)||d.behaviors?.some(b=>b.target===id)||
       [d,...this._entries.flatMap(e=>e.managed_lights||[])].some(z=>z.sources?.some(s=>s.entity_id===id)))return;
    const key=JSON.stringify([device,input,id,d.lights,d.lighting_type]);
    if(this._supplyDecision?.draft===d&&(this._supplyDecision.key===key||this._supplyDecision.id===id))return;
    return {id,key};
  },
  _supplyMarkup(){
    const d=this._draft,choice=this._supplyCandidate();
    if(!choice){
      if(this._supplyDecision?.draft!==d||!d.relay_outputs.includes(this._supplyDecision.id))return '';
      return `<p class="hint">${this._html("Supply relay in this draft")} · ${esc(this._supplyDecision.id)}
        ${this._wizardStep===2?`<button class="btn" data-action="wizard-step" data-step="1">${this._html("Review wiring")}</button>`:''}</p>`;
    }
    const key=esc(choice.key);
    return `<section class="card" data-supply-review style="overflow-wrap:anywhere">
      <h3>${this._html("Does this relay supply the selected bulbs?")}</h3>
      <strong>${esc(this._entityName(choice.id))}</strong> · ${esc(choice.id)}
      <p class="hint">${this._html("This relay belongs to the linked switch. Confirm only if it supplies all selected bulbs.")}</p>
      <label><input type="checkbox" data-supply-keep ${d.keep_relay_power?'checked':''}> ${this._html("Keep bulbs powered when switching lights OFF")}</label>
      <p class="hint">${this._html("Recommended for detached inputs. This only changes the draft.")}</p>
      <div class="inline"><button class="btn primary" data-action="confirm-supply" data-key="${key}">${this._html("Use this relay")}</button>
      <button class="btn" data-action="dismiss-supply" data-key="${key}">${this._html("Dismiss")}</button></div></section>`;
  },
  _reviewSupply(button,confirm){
    if(this._busy||this._learning)return;
    const choice=this._supplyCandidate(),draft=this._draft;
    if(!choice||choice.key!==button.dataset.key){this._render();return;}
    this._supplyDecision={draft,key:choice.key,id:confirm?choice.id:null};
    if(confirm){
      draft.relay_outputs.push(choice.id);
      draft.lighting_type='SMART_RELAY_SMART_LIGHT';
      draft.keep_relay_power=button.closest('[data-supply-review]').querySelector('[data-supply-keep]').checked;
      this._dirty=true;
      this._error='';
    }
    this._render();
  },
  _wiringPreview(){
    const d=this._draft,auto=!d.lighting_type||d.lighting_type==='auto';
    if(auto&&!d.lights.length&&!d.relay_outputs.length)
      return `<p class="hint" role="status">${this._html("Select the devices below and LightLayer will infer the lighting type.")}</p>`;
    const type=this._lightingType(),normal=type==='SMART_RELAY_NORMAL_LIGHT',
      wall=type==='SMART_LIGHT_WITH_NORMAL_SWITCH',both=type==='SMART_RELAY_SMART_LIGHT';
    const art={
      power:'<circle cx="24" cy="24" r="19"/><path fill="currentColor" d="M27 10 15 26h8l-2 12 12-17h-9z"/>',
      relay:'<rect x="5" y="6" width="38" height="36" rx="8"/><path d="M6 32h36M15 20h4l10-6M29 20h4"/><circle cx="12" cy="20" r="3"/><circle cx="36" cy="20" r="3"/><path d="M15 37h2m6 0h2m6 0h2"/>',
      switch:'<rect x="6" y="4" width="36" height="40" rx="7"/><path d="M14 12h20v24H14zM14 32h20m-12-5h4"/>',
      bulb:'<path fill="currentColor" fill-opacity=".2" d="M17 33c0-6-7-8-7-17a14 14 0 0 1 28 0c0 9-7 11-7 17z"/><path d="M18 37h12m-11 4h10m-7 4h4"/>',
      ha:'<path d="m3 22 21-18 21 18M8 19v23h32V19M24 42V20m0 14-8-8m8 4 8-8"/><circle cx="24" cy="18" r="2"/><circle cx="15" cy="25" r="2"/><circle cx="33" cy="21" r="2"/>'
    };
    const node=(icon,title,detail='')=>`<span class="wire-node">${both&&['relay','bulb'].includes(icon)?`<span class="wire-number" aria-hidden="true">${icon==='relay'?1:2}</span>`:''}<svg aria-hidden="true" viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">${art[icon]}${detail}</svg>${title}</span>`;
    const route=(...nodes)=>nodes.filter(Boolean).join('<span class="wire-arrow" aria-hidden="true"></span>');
    const relay=this._html("Smart relay"),bulb=normal?this._html("Ordinary bulb"):this._html("Smart bulb");
    const middle=wall?node('switch',this._html("Wall switch")):normal||both?node('relay',relay):'';
    const steps=both?[
      [relay,this._html("Check the relay and switch it on if needed.")],
      [bulb,this._html("Once power is confirmed and the bulb is available, send the lighting profile to the bulb.")]
    ]:normal?[[relay,this._html("Switch the relay on to power the bulb.")]]:
      [[bulb,wall?this._html("Send the turn-on command if the wall switch is on."):
        this._html("Send the turn-on command directly to the bulb.")]];
    const caption=normal?this._html("The relay switches power to the bulb. Only on and off are available."):
      wall?this._html("When the wall switch cuts power, turn it back on at the wall before using Home Assistant."):
      both?(d.keep_relay_power?this._html("When the bulb turns off, the relay stays on so the bulb remains reachable."):
        this._html("The relay cuts power after the bulb turns off. Next time, LightLayer waits for it to reconnect.")):
      this._html("The bulb stays powered even when the light is off. Home Assistant can turn it back on.");
    return `<figure class="wiring-preview" data-wiring="${esc(type)}" aria-live="polite">
      ${auto?`<strong>${this._html("Suggested setup")} · ${esc(this._typeLabel())}</strong>`:''}
      <div class="wire-route">${route(node('power',this._html("Power")),middle,node('bulb',bulb,normal?'<path d="m19 16 5 6 5-6m-5 6v10"/>':'<path d="M16 17q8-7 16 0M20 21q4-4 8 0m-4 4h.1"/>'))}</div>
      <div class="wire-sequence">
        <div class="wire-heading">${node('ha','')}${this._html("How LightLayer turns the light on")}</div>
        <ol>${steps.map(([name,action],i)=>`<li><span aria-hidden="true">${i+1}</span><div><b>${name}</b>${action}</div></li>`).join('')}</ol>
      </div>
      <figcaption>${caption}${both?' '+this._html("In detached mode the switch sends a command without cutting power itself."):''}
      ${auto?`<small>${this._html("Check the actual power path. Device selection alone cannot confirm the wiring.")}</small>`:''}</figcaption>
    </figure>`;
  },

  _roleEditor(){
    const d=this._draft,roles=d.output_roles||{};
    if(!d.lights.length)return '';
    const names=new Map([['main',this._t("Main")],['accent',this._t("Accent")],['ambient',this._t("Ambient")],['orientation',this._t("Orientation")]]);
    for(const id of Object.keys(roles))if(!names.has(id))names.set(id,id);
    const used=new Set(d.lights.map(id=>d.per_light[id]?.role).filter(Boolean));
    return `<details class="minor-details" id="output-roles"><summary>${this._html("Output roles")} (${used.size})</summary>
      <p class="hint">${this._html("A role adjusts the active profile. An individual scale or offset replaces the corresponding role value. Clear the individual field to inherit it.")}</p>
      ${d.lights.map((id,i)=>`<label class="field">${esc(this._entityName(id))}<select data-output-role="${esc(id)}" id="role-select-${i}">
        <option value="">${this._html("Unassigned")}</option>${[...names].map(([key,title])=>`<option value="${esc(key)}" ${d.per_light[id]?.role===key?'selected':''}>${esc(title)}</option>`).join('')}
        <option value=":custom:">${this._html("Custom role…")}</option></select></label>`).join('')}
      ${[...used].map(role=>`<h3>${esc(names.get(role))}</h3><div class="grid cols2">
        ${[['brightness_scale',this._t("Brightness scale (%)"),100,1,200],['kelvin_offset',this._t("Color temperature offset (K)"),0,-8000,8000]].map(([key,label,base,min,max])=>`<label class="field">${esc(label)}<input type="number" min="${min}" max="${max}" data-role-name="${esc(role)}" data-role-key="${key}" value="${esc(roles[role]?.[key]??base)}"></label>`).join('')}</div>`).join('')}
      <div data-role-preview aria-live="polite"></div></details>`;
  },
  _previewRoles(lights){
    const box=this.shadowRoot.querySelector('[data-role-preview]');
    if(!box)return;
    const d=this._draft,v=this._effectiveFadeSettings(d).settings;
    const round=n=>n%1===0.5?2*Math.round((n-0.5)/2):Math.round(n);
    const periods=v.schedule_periods?.length?v.schedule_periods:['day','evening','night'].map(k=>({name:({day:this._t("Day"),evening:this._t("Evening"),night:this._t("Night")})[k],brightness:v[k+'_brightness'],kelvin:v[k+'_kelvin']}));
    box.innerHTML=periods.map(p=>`<b>${esc(p.name)}</b>${d.lights.map(id=>{
      const t=d.per_light[id]||{},r=d.output_roles?.[t.role]||{},c=lights[id]||{};
      const b=Math.max(1,Math.min(100,round(p.brightness*(t.brightness_scale??r.brightness_scale??100)/100)));
      const k=Math.max(1800,Math.min(10000,Number(p.kelvin)+Math.trunc(t.kelvin_offset??r.kelvin_offset??0)));
      const values=[];
      if((t.cap_brightness??c.brightness)&&Number.isFinite(b))values.push(b+'%');
      if(v.set_color_temperature!==false&&(t.cap_temperature??c.color_temperature)&&Number.isFinite(k))values.push(Math.max(c.min_color_temp_kelvin||1800,Math.min(c.max_color_temp_kelvin||10000,k))+' K');
      return `<div class="meta">${esc(this._entityName(id))} · ${esc(values.join(' · ')||(c.available?this._t("ON"):this._t("Unknown")))}</div>`;
    }).join('')}`).join('');
  },
  _bindRoles(){
    const root=this.shadowRoot,d=this._draft;
    if(!root.querySelector('#output-roles'))return;
    const refresh=()=>{
      this._dirty=true;this._updateSave();
      const request=this._outputDiscovery;
      request?.response.then(({lights})=>{if(request===this._outputDiscovery)this._previewRoles(lights);}).catch(()=>{});
    };
    for(const x of root.querySelectorAll('[data-output-role]'))x.onchange=()=>{
      const id=x.dataset.outputRole,roles=d.output_roles??={};
      let role=x.value;
      if(role===':custom:'){
        role=window.prompt(this._t("Role name (1–48 characters)"))?.trim();
        if(!role||role.length>48||['__proto__','prototype','constructor',':custom:'].includes(role)){x.value=d.per_light[id]?.role||'';return;}
      }
      if(role){
        if(!Object.hasOwn(roles,role))roles[role]={};
        (d.per_light[id]??={}).role=role;
      }else if(d.per_light[id])delete d.per_light[id].role;
      this._dirty=true;this._render();
      root.querySelector('#output-roles').open=true;root.getElementById(x.id)?.focus();
    };
    for(const x of root.querySelectorAll('[data-role-name]'))x.oninput=()=>{
      const role=d.output_roles[x.dataset.roleName],key=x.dataset.roleKey;
      if(x.value==='')delete role[key];else role[key]=Number(x.value);
      refresh();
    };
    for(const x of root.querySelectorAll('[data-tuning]'))x.addEventListener('change',refresh);
  }
};}
