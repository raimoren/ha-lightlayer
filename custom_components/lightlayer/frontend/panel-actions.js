// Keep reported gestures separate from timing estimates. Each channel has
// its own clock sequence, even if a device mirrors events over two transports.
function probeObservations(trace,threshold){
  const observations=[],pulses=[],channels=new Map();
  for(const event of trace.events){
    if(!channels.has(event.channel))channels.set(event.channel,[]);
    channels.get(event.channel).push(event);
  }
  for(const [channel,events] of channels){
    let down=null,series=[];
    const flush=()=>{
      if(series.length){
        const {ms,duration_ms}=series[0];
        observations.push({channel,ms,gesture:['','single','double','triple'][series.length],
          source:'estimate',duration_ms:series.length===1?duration_ms:series.at(-1).ms-ms});
        series=[];
      }
    };
    const tap=(ms,duration_ms)=>{
      if(series.length){
        const gap=ms-series.at(-1).ms;
        if(gap<trace.gap_ms)return;
        if(gap>trace.window_ms)flush();
      }
      series.push({ms,duration_ms});
      if(series.length===3)flush();
    };
    for(const e of events){
      if(e.kind==='entity'){
        if(trace.behavior!=='toggle'||!['on','off'].includes(e.action))continue;
        // Assume the first edge starts a pulse. Never count the idle gap
        // between a release and the next press as another hold.
        if(!down){down=e;continue;}
        if(down.action===e.action)continue;
        const ms=e.ms-down.ms,hold=ms>=threshold;
        pulses.push({channel,edge:down.action,ms,hold});
        if(hold){
          flush();
          observations.push({channel,ms:down.ms,gesture:'hold',duration_ms:ms,source:'estimate'});
        }else tap(down.ms,ms);
        down=null;
      }else{
        if(e.gesture==='single'){
          if(series.length&&e.ms-series.at(-1).ms<trace.gap_ms)continue;
          tap(e.ms);
        }else if(e.gesture!=='release')flush();
        if(e.gesture!=='unknown')observations.push({channel,ms:e.ms,gesture:e.gesture,source:'native'});
      }
    }
    flush();
  }
  // An isolated native single needs no duplicate software label.
  return {pulses,observations:observations.filter(o=>o.source==='native'||o.gesture!=='single'||o.duration_ms!==undefined)
    .sort((a,b)=>a.ms-b.ms)};
}

/* Event binding and dispatch, kept separate to preserve the panel entry module size budget. */
export function panelActions(esc,label,fold,num,LIGHTING_TYPES,SELECTS){return {
  // Options are [value, label, detail, disabled, group]. Values never become DOM IDs.
  _multi(key,title,options,values,change,{bulk=true}={}){
    (this._multiHandlers??=new Map()).set(key,change);
    const selected=new Set(values.map(String)),names=new Map(options.map(([v,n])=>[String(v),n]));
    const id='multi-'+key;
    const chips=[...selected].map(v=>`<button type="button" class="ms-chip" data-remove="${esc(v)}" aria-label="${this._html("Remove {0}",{0:esc(names.get(v)??v)})}">${esc(names.get(v)??v)} <span aria-hidden="true">×</span></button>`).join('');
    return `<div class="ms" data-multi="${esc(key)}"><label for="${id}">${esc(title)}</label>
      <div class="ms-field">${chips?`<div class="ms-values">${chips}</div>`:''}<input type="text" role="combobox" id="${id}" aria-controls="${id}-options" aria-expanded="false" aria-autocomplete="list" autocomplete="off" placeholder="${this._html("Choose or search…")}"><span aria-hidden="true">▾</span></div>
      <div class="ms-menu" popover="manual" hidden>
      <div class="ms-tools">${bulk?`<button type="button" class="quick-link" data-ms-all>${this._html("Select all")}</button>`:''}<button type="button" class="quick-link" data-ms-clear>${this._html("Clear")}</button><button type="button" class="quick-link" data-ms-done>${this._html("Done")}</button></div>
      <div role="listbox" aria-label="${esc(title)}" aria-multiselectable="true" id="${id}-options">${options.map(([value,name,note,disabled,group],i)=>`
        <div role="option" id="${id}-opt-${i}" data-value="${esc(value)}" aria-selected="${selected.has(String(value))}" aria-disabled="${!!disabled}">
          <span>${esc(name)}${group||note?`<small>${esc(group||note)}</small>`:''}</span>
        </div>`).join('')}</div>
      <div class="hint" role="status" hidden>${this._html("No matches")}</div></div></div>`;
  },
  _relayWarnings(zones,{ids,rooms,savedAreas}={}){
    const rows=[];
    let candidate;
    for(const z of zones){
      const area=savedAreas?.[z.key]??z.area_id,room=rooms?.get(area)??area;
      const outputs=new Set([...(z.relay_outputs||[]),...(z.branches||[]).map(b=>b.relay)].filter(Boolean));
      for(const source of outputs){
        candidate??=this._relayCandidates();
        const id=ids?.get(source)||source,other=this._entityArea(id);
        const reason=!candidate(id)?this._html("This may be a device setting. Switching the light could change that setting. Check the relay output."):
          room&&other&&room!==other?this._html("The relay is in {0} and the light is in {1}. Check that they belong together.",{0:esc(this._areaName(other)||other),1:esc(this._areaName(room)||room)}):'';
        if(reason)rows.push(`<div data-relay-warning style="overflow-wrap:anywhere"><strong>${esc(z.name||z.key)} · ${esc(id)}</strong><br>${reason}</div>`);
      }
    }
    return rows.length?`<div class="callout" role="status">${rows.join('')}</div>`:'';
  },
  _restoreRelayWarnings(dialog,backup){
    const target=dialog.querySelector('[data-restore-relays]');
    if(!target)return;
    const update=()=>{
      target.innerHTML=this._relayWarnings(backup.managed_lights,this._restoreSelections(dialog));
    };
    for(const field of dialog.querySelectorAll('[data-restore-entity],[data-restore-area]'))field.onchange=update;
    update();
  },
  _relayCandidates(){
    const settings=new Set((this._installedDevices?.()||[]).flatMap(d=>(d.relay_settings||[]).map(r=>r.entity_id)));
    return id=>{
      const meta=this._entityMeta?.[id]||{},attrs=this._hass?.states?.[id]?.attributes||{};
      if(!id.startsWith('switch.')||meta.category||settings.has(id)||meta.platform==='lightlayer')return false;
      const label=fold([id.slice(7),meta.name,attrs.friendly_name].join(' ')).replace(/[_./-]+/g,' ');
      return !/(?:^| )(?:detach\w*|decoupl\w*|interlock|child ?lock|key ?lock|button ?lock|led (?:indicator|status|control|mode)|indicator|backlight|power (?:on (?:state|behavior|behaviour)|outage memory)|inching|pulse mode|auto (?:off|on)|invert\w*|reverse mode|do not disturb|dnd|configuration|reboot|firmware|update|adaptive lighting|detsky zamek|podsviceni|kontrolka|rezim|nastaveni)(?: |$)/.test(label)
        &&!/(?:^| )(?:status led|led|mode|config|restore state|lock)$/.test(fold(id.slice(7)).replace(/[_./-]+/g,' '));
    };
  },
  _relayFilterLabel(){
    return `<label class="inline"><input type="checkbox" data-all-switches>${this._html("Show all switches, including settings")}</label>`;
  },
  _bindRelayFilter(wrapper,select,input){
    if(!['add-relay','branch-relay'].includes(select.id)||wrapper.querySelector('[data-all-switches]'))return;
    const candidate=this._relayCandidates();
    for(const option of select.options)if(option.value&&!candidate(option.value))option.dataset.relaySetting='1';
    if(!wrapper.querySelector('[data-relay-setting]'))return;
    wrapper.insertAdjacentHTML('beforeend',this._relayFilterLabel());
    const all=wrapper.querySelector('[data-all-switches]');
    all.onchange=()=>{this._filterPicker(wrapper);};
  },
  _presenceNames(r){
    return [r.motion_entity,...(r.motion_additional||[])].map(id=>this._entityName(id)).join(', ');
  },
  _presencePicker(r,i,f){
    const selected=[r.motion_entity,...(r.motion_additional||[])].filter(Boolean);
    const ids=[...new Set([...Object.keys(this._hass.states),...Object.keys(this._entityMeta),...selected])]
      .filter(id=>id.startsWith('binary_sensor.')&&(!this._entityMeta[id]?.disabled_by||selected.includes(id)))
      .sort((a,b)=>this._entityName(a).localeCompare(this._entityName(b)));
    const picker=this._multi('presence-'+i,this._t("Presence sensors"),ids.map(id=>[id,this._entityName(id),id,
      selected.length>=32&&!selected.includes(id)]),selected,values=>{
        r.motion_entity=values[0]||'';
        r.motion_additional=values.slice(1);
        r.motion_minimum=Math.min(values.length||1,r.motion_minimum||1);
        if(values.length<2)r.motion_match='any';
        this._dirty=true;this._render();
      },{bulk:false});
    const mode=r.motion_match||'any';
    return `<div>${picker}${selected.length>1?`
      ${f('motion_match',this._t("Room is occupied when"),mode,[['any',this._t("Any sensor is active")],['all',this._t("All sensors are active")],['minimum',this._t("At least a specified number are active")]])}
      ${mode==='minimum'?f('motion_minimum',this._t("Minimum active sensors"),r.motion_minimum||1,null,'number',{min:1,max:selected.length}):''}
      <p class="hint">${this._html("If missing readings could change the result, the off timer waits for a definite vacancy.")}</p>`:''}</div>`;
  },
  _diagnosticsTools(lights){return `${this._zoneKey&&lights.length&&this._hass?.user?.is_admin?`<details class="minor-details"><summary>${this._html("Diagnostics")}</summary><button type="button" class="btn" data-action="timing-open" ${this._dirty?'disabled':''}>${this._html("Light diagnostics")}</button><button type="button" class="btn" data-action="guided-profiles" ${this._dirty?'disabled':''}>${this._html("Guided profile check")}</button><button type="button" class="btn" data-action="probe-bulb" ${this._dirty?'disabled':''}>${this._html("Test one bulb")}</button><p class="hint">${this._html("Uses saved settings only. Save any changes first.")}</p></details>`:''}`;},
  _openWiring(zone,standalone=false){
    const d=this._draft=this._makeDraft(zone);
    this._branchMigration=null;
    this._originalDraft=null;
    if(!zone?.key||standalone||d.standalone||d.branches?.length)return;
    this._branchMigration={draft:d,type:d.lighting_type,keep:d.keep_relay_power,toggle:d.branch_toggle};
    const rows=this._branchRows();
    if(rows?.length)this._assignBranches(rows);
  },
  _branchEditor(){
    return this._draft.branches?.length||this._branchMigration?.draft===this._draft||
      (this._zoneKey&&this._draft!==this._originalDraft&&this._draft.key===this._zoneKey);
  },
  _previewReady(){
    return !!(this._draft?.branches?.length&&this._branchMigration?.draft===this._draft);
  },
  _lightSaveText(){
    if(this._dirty)return this._t("● Unsaved light changes");
    return this._previewReady()?this._t("Save to use these branches."):this._t("All light settings saved");
  },
  _originalWiringLink(){
    return this._branchMigration?.draft===this._draft?
      `<button type="button" class="quick-link" data-original-wiring>${this._html("Keep original wiring")}</button>`:'';
  },
  _needsSupplyChoice(){
    const d=this._draft;
    return !!(this._branchMigration?.draft===d&&!d.branches?.length&&d.lights.length&&d.relay_outputs.length>1);
  },
  _showSupplyChoice(){
    this._error=this._t("Select the supply for each smart light before saving.");
    this._render();
    this.shadowRoot.querySelector('[data-supply-choice]')?.focus();
  },
  _branchHelp(){
    return `<p class="hint">${this._html("One light can control several branches together. Each branch groups the devices that share a power supply.")}</p>
      <details class="minor-details"><summary>${this._html("Which devices belong together?")}</summary>
      <p>${this._html("Bathroom example: one relay switches the ceiling light. Put it in its own branch. A second relay powers the smart mirror bulb. Put that relay and bulb together in another branch.")}</p>
      <p>${this._html("For a smart bulb with permanent power, choose Direct smart light. Only assign a relay if it actually supplies the bulb.")}</p>
      <p>${this._html("Home Assistant gets one shared light by default. Enable Separate entity in HA to control a branch on its own as well.")}</p></details>`;
  },
  _supplyChoice(){
    const d=this._draft;
    if(this._supplyDraft!==d){this._supplyDraft=d;this._supplyChoices=new Map();}
    const choices=this._supplyChoices;
    return `<div class="card"><h2>${this._html("Lighting branches")}</h2>${this._branchHelp()}
      <p>${this._html("Select the supply for each smart light before saving.")}</p>
      <p class="hint">${this._html("Relays without assigned bulbs will switch conventional lights.")}</p>
      ${d.lights.map((id,i)=>`<label class="field">${esc(this._entityName(id))} · ${esc(id)}
        <select data-supply-choice="${i}"><option value="">${this._html("Choose a supply")}</option>
        ${['direct',...d.relay_outputs].map(r=>`<option value="${esc(r)}" ${choices.get(id)===r?'selected':''}>${r==='direct'?this._html("Direct smart light"):esc(this._entityName(r)+' · '+r)}</option>`).join('')}</select></label>`).join('')}
      <button class="btn primary" data-assign-supplies>${this._html("Configure branches")}</button></div>`;
  },
  _branchOutputs(lights,lightItem,tools){
    if(this._needsSupplyChoice())return this._supplyChoice()+this._originalWiringLink()+tools;
    return this._branchCard()+this._originalWiringLink()+tools+`
      ${lights.length?`<details class="card branch-tuning"><summary>${this._html("Individual light settings")}</summary>${this._roleEditor()}${lights.map(lightItem).join('')}</details>`:''}
      <div class="card"><h3>${this._html("Device visibility")}</h3>${this._outputVisibility()}<button class="btn" data-action="zone-visibility">${this._html("Manage visibility")}</button></div>`;
  },
  _branchRows(choices){
    const d=this._draft;
    if(d.branches?.length)return this._clone(d.branches);
    if(!d.lights.length&&!d.relay_outputs.length)return [];
    const make=(relay,lights)=>({id:this._branchId(),name:this._entityName(relay||lights[0]).slice(0,64),lights:[...lights],relay,keep:!!(relay&&lights.length&&d.keep_relay_power),expose:false});
    if(!d.relay_outputs.length)return [make('',d.lights)];
    if(d.lights.length&&d.relay_outputs.length>1&&!choices)return null;
    const rows=d.relay_outputs.map(r=>make(r,choices?d.lights.filter(id=>choices.get(id)===r):d.lights));
    const direct=d.lights.filter(id=>choices?.get(id)==='direct');
    if(direct.length)rows.push(make('',direct));
    if(new Set(rows.map(r=>r.name.toLowerCase())).size!==rows.length)
      rows.forEach((r,i)=>r.name=r.name.slice(0,59)+' '+(i+1));
    return rows;
  },
  _branchId(){return Array.from(crypto.getRandomValues(new Uint8Array(8)),v=>v.toString(16).padStart(2,'0')).join('');},
  _branchConnection(row){
    const tag=(id,role,icon)=>`<div style="min-width:0;overflow-wrap:anywhere"><strong>${icon} ${esc(this._entityName(id))}</strong><div class="hint">${esc(role)} · ${esc(id)}</div></div>`;
    return `<div class="inline" style="flex-wrap:wrap">${row.relay?tag(row.relay,row.lights.length?this._t("Power supply only"):this._t("Switches the light"),row.lights.length?'ϟ':'◩')+' <span>→</span>':''}
      ${row.lights.length?`<div>${row.lights.map(id=>tag(id,this._t("Smart light"),'☼')).join('')}</div>`:this._html("Conventional light")}</div>`;
  },
  _branchCard(){
    const d=this._draft,rows=d.branches||[];
    const add=`<button class="btn" type="button" data-branch-add>＋ ${this._html("Add branch")}</button>`;
    if(!rows.length)return `<div class="card"><div class="inline"><h3 class="grow">${this._html("Lighting branches")}</h3>
      ${d.lights.length||d.relay_outputs.length?`<button class="btn" data-branch-enable>${this._html("Configure branches")}</button>`:add}</div>
      ${this._branchHelp()}</div>`;
    const parent=this._entry?.light_entity_ids?.[d.key]||d.name;
    return `<div class="card"><div class="inline"><h2 class="grow">${this._html("Lighting branches")}</h2>${add}</div>${this._branchHelp()}
      ${rows.map((row,i)=>`<div class="target-item" data-branch-row="${i}" style="margin-top:12px;overflow-wrap:anywhere">
        <div class="inline"><button class="btn" draggable="true" data-grip title="${this._html("Drag to reorder")}">⠿</button>
        <strong class="grow">${esc(row.name)}</strong>
        <button class="btn" data-shift="-1" ${i?'':'disabled'} aria-label="${this._html("Move earlier")}">↑</button>
        <button class="btn" data-shift="1" ${i===rows.length-1?'disabled':''} aria-label="${this._html("Move later")}">↓</button>
        <button class="btn" data-edit-branch>${this._html("Edit")}</button></div>
        ${this._branchConnection(row)}
        <label class="inline"><input type="checkbox" data-expose-branch ${row.expose?'checked':''}>${this._html("Separate entity in HA")}</label>
      </div>`).join('')}
      ${rows.length>1?`<label class="field">${this._html("Group toggle")}<select data-branch-toggle>${[['any','If any branch is on, turn all off'],['all','If any branch is off, turn all on'],['first','Follow the first branch'],['individual','Toggle each branch separately']].map(([key,title])=>`<option value="${key}" ${key===d.branch_toggle?'selected':''}>${this._html(title)}</option>`).join('')}</select></label>`:''}
      <h3>${this._html("LightLayer entities")}</h3><div class="hint" style="overflow-wrap:anywhere">${[parent,...rows.filter(r=>r.expose).map(r=>d.name+' '+r.name)].map(esc).join(' · ')}</div>
      ${rows.some(r=>r.relay&&r.lights.length)?this._field('power_ready_timeout',this._t("Power ready timeout (s)"),'number'):''}
      ${rows.length>1?this._field('relay_delay_ms',this._t("Between branches (ms)"),'number'):''}
      </div>`;
  },
  _assignBranches(rows){
    const d=this._draft;
    d.branches=rows;d.branch_toggle||='any';d.lighting_type='auto';
    d.lights=rows.flatMap(r=>r.lights);d.relay_outputs=rows.map(r=>r.relay).filter(Boolean);
    d.keep_relay_power=false;
    this._supplyDecision=null;
    for(const id of Object.keys(d.per_light||{}))if(!d.lights.includes(id))delete d.per_light[id];
  },
  _setBranches(rows){
    this._branchMigration=null;
    this._assignBranches(rows);
    this._dirty=true;this._render();
  },
  _bindBranches(){
    const root=this.shadowRoot,d=this._draft;
    const original=root.querySelector('[data-original-wiring]');
    if(original)original.onclick=()=>{
      const preview=this._branchMigration;
      if(preview?.draft!==d)return;
      delete d.branches;
      d.lighting_type=preview.type;d.keep_relay_power=preview.keep;d.branch_toggle=preview.toggle;
      this._originalDraft=d;this._branchMigration=null;this._error='';this._render();
    };
    const assign=root.querySelector('[data-assign-supplies]');
    if(assign){
      const picks=[...root.querySelectorAll('[data-supply-choice]')];
      const update=()=>{
        picks.forEach((select,i)=>this._supplyChoices.set(d.lights[i],select.value));
        assign.disabled=picks.some(select=>!select.value);
      };
      picks.forEach(select=>select.onchange=()=>{update();this._dirty=true;});
      update();
      assign.onclick=()=>{
        if(assign.disabled||this._draft!==d)return;
        this._error='';this._setBranches(this._branchRows(this._supplyChoices));
      };
      return;
    }
    if(!root.querySelector('[data-branch-add],[data-branch-enable]'))return;
    const rows=d.branches||[],enable=root.querySelector('[data-branch-enable]'),add=root.querySelector('[data-branch-add]');
    if(enable)enable.onclick=()=>{
      const initial=this._branchRows();
      if(!initial){this._error=this._t("Multiple relays and bulbs have ambiguous wiring. Keep one supply in the draft and add the other relays as separate branches.");this._render();return;}
      this._setBranches(initial);
    };
    if(add)add.onclick=()=>this._editBranch(-1);
    const mode=root.querySelector('[data-branch-toggle]');
    if(mode)mode.onchange=()=>{d.branch_toggle=mode.value;this._setBranches(rows);};
    let from=null;
    const move=(i,j)=>{
      if(i==null||j<0||j>=rows.length||i===j)return;
      const next=[...rows];next.splice(j,0,next.splice(i,1)[0]);this._setBranches(next);
    };
    for(const item of root.querySelectorAll('[data-branch-row]')){
      const i=Number(item.dataset.branchRow);
      item.querySelector('[data-edit-branch]').onclick=()=>this._editBranch(i);
      item.querySelector('[data-expose-branch]').onchange=e=>{rows[i].expose=e.target.checked;this._setBranches(rows);};
      for(const b of item.querySelectorAll('[data-shift]'))b.onclick=()=>move(i,i+Number(b.dataset.shift));
      const grip=item.querySelector('[data-grip]');
      grip.ondragstart=e=>{from=i;e.dataTransfer.setData('text/plain',String(i));};
      grip.ondragend=()=>from=null;
      item.ondragover=e=>{if(from!=null)e.preventDefault();};
      item.ondrop=e=>{e.preventDefault();move(from,i);from=null;};
    }
  },
  _editBranch(index){
    const d=this._draft,rows=this._clone(d.branches||[]);
    const row=rows[index]||{id:this._branchId(),name:'',relay:'',lights:[],keep:true,expose:false};
    const taken=this._ownedOutputs();
    for(const entry of this._entries)for(const id of Object.values(entry.light_entity_ids||{}))taken.add(id);
    for(const id of [...row.lights,row.relay])taken.delete(id);
    rows.forEach((v,i)=>{if(i!==index)[...v.lights,v.relay].forEach(id=>taken.add(id));});
    const options=[...new Set([...Object.keys(this._hass.states),...Object.keys(this._entityMeta),...row.lights,row.relay])]
      .filter(id=>id&&!taken.has(id)&&!this._entityMeta[id]?.disabled_by&&this._entityMeta[id]?.platform!=='lightlayer');
    const dialog=document.createElement('dialog');
    dialog.className='import-dialog binding-review-dialog';
    dialog.setAttribute('aria-labelledby','branch-title');
    dialog.innerHTML=`<header class="import-header"><h2 id="branch-title">${this._html(index<0?"Add branch":"Edit branch")}</h2></header>
      <div class="import-body"><label class="field">${this._html("Branch name")}<input id="branch-name" maxlength="64" value="${esc(row.name)}"></label>
      <label class="field">${this._html("Wiring type")}<select id="branch-type">${['Smart relay + conventional light','Smart relay + smart light','Direct smart light'].map((v,i)=>`<option value="${i}">${this._html(v)}</option>`).join('')}</select></label>
      <div class="card" id="branch-preview"></div><div id="branch-supply"><strong id="branch-role"></strong>${this._entityPicker('branch-relay','switch',row.relay,'',options)}</div>
      <div data-branch-advice></div>
      <button type="button" class="quick-link" data-use-relay-name hidden></button>
      <div id="branch-bulbs"></div>
      <label class="inline"><input id="branch-keep" type="checkbox" ${row.keep?'checked':''}>${this._html("Keep supply on after switching off the bulbs")}</label>
      <label class="inline"><input id="branch-expose" type="checkbox" ${row.expose?'checked':''}>${this._html("Separate entity in HA")}</label>
      <p class="hint" id="branch-ha"></p><p role="alert"></p></div>
      <footer class="import-footer">${index>=0?`<button class="btn danger" id="branch-remove">${this._html("Remove branch")}</button>`:''}
      <button class="btn" id="branch-cancel">${this._html("Cancel")}</button><button class="btn primary" id="branch-apply">${this._html("Apply")}</button></footer>`;
    this.shadowRoot.append(dialog);
    const q=s=>dialog.querySelector(s),kind=q('#branch-type'),relay=q('#branch-relay'),bulbs=q('#branch-bulbs'),name=q('#branch-name'),keep=q('#branch-keep'),expose=q('#branch-expose');
    kind.value=row.relay?(row.lights.length?'1':'0'):'2';
    const rename=q('[data-use-relay-name]');
    const relayName=()=>this._entityName(relay.value).trim().slice(0,64);
    rename.onclick=()=>{name.value=relayName();update();};
    const value=()=>({...row,name:name.value.trim(),relay:kind.value==='2'?'':relay.value,lights:kind.value==='0'?[]:row.lights,keep:kind.value==='1'&&keep.checked,expose:expose.checked});
    const update=()=>{
      const v=value();
      q('[data-branch-advice]').innerHTML=v.relay?this._relayWarnings([{name:d.name,area_id:d.area_id,relay_outputs:[v.relay]}]):'';
      rename.hidden=!v.relay||v.relay===row.relay||v.name===relayName();
      if(!rename.hidden)rename.textContent=this._t("Use relay name: {0}",{0:relayName()});
      q('#branch-supply').hidden=kind.value==='2';bulbs.hidden=kind.value==='0';keep.parentElement.hidden=kind.value!=='1';
      q('#branch-role').textContent=this._t(kind.value==='1'?"Power supply only":"Switches the light");
      const ready=kind.value==='0'?v.relay:kind.value==='1'?v.relay&&v.lights.length:v.lights.length;
      q('#branch-preview').innerHTML=ready?this._branchConnection(v):esc(kind.selectedOptions[0].textContent);
      q('#branch-ha').textContent=expose.checked?d.name+' '+name.value:this._t("Only the shared light is exposed for this branch.");
    };
    const pick=()=>{
      bulbs.innerHTML=this._multi('branch-bulbs',this._t("Smart bulbs"),options.filter(id=>id.startsWith('light.')).sort().map(id=>[id,this._entityName(id),id]),row.lights,ids=>{row.lights=ids;pick();update();},{bulk:false});
      this._bindMultis(bulbs);
    };
    this._bindPicker(q('.picker'));pick();
    kind.onchange=relay.onchange=expose.onchange=name.oninput=update;
    const close=()=>{dialog.close();dialog.remove();};
    dialog.oncancel=e=>{e.preventDefault();close();};q('#branch-cancel').onclick=close;
    if(index>=0)q('#branch-remove').onclick=()=>{
      if(d!==this._draft||!window.confirm(this._t("Remove this branch from the draft?")))return;
      rows.splice(index,1);close();this._setBranches(rows);
    };
    q('#branch-apply').onclick=()=>{
      const v=value();
      if(!v.name||rows.some((a,i)=>i!==index&&a.name.toLowerCase()===v.name.toLowerCase())||(kind.value!=='2'&&!v.relay)||(kind.value!=='0'&&!v.lights.length)){
        q('[role=alert]').textContent=this._t("Enter a unique name and select all required outputs.");return;
      }
      if(d!==this._draft)return;
      rows[index<0?rows.length:index]=v;close();this._setBranches(rows);
    };
    update();dialog.showModal();
  },
  _bindMultis(scope=this.shadowRoot){
    const root=this.shadowRoot;
    for(const field of scope.querySelectorAll('[data-multi]')){
      const key=field.dataset.multi,change=this._multiHandlers.get(key);
      const input=field.querySelector('input'),anchor=field.querySelector('.ms-field'),menu=field.querySelector('.ms-menu');
      const list=menu.querySelector('[role=listbox]'),options=[...list.children],selected=[...field.querySelectorAll('[data-remove]')].map(x=>x.dataset.remove);
      let active,events;
      const visible=()=>options.filter(x=>!x.hidden&&x.getAttribute('aria-disabled')!=='true');
      const highlight=(item,scroll=false)=>{
        active?.classList.remove('ms-focus');active=item;
        if(!active){input.removeAttribute('aria-activedescendant');return;}
        active.classList.add('ms-focus');input.setAttribute('aria-activedescendant',active.id);
        if(scroll)active.scrollIntoView({block:'nearest'});
      };
      const filter=()=>{
        const words=fold(input.value).trim().split(/\s+/);
        for(const x of options){
          const haystack=fold([x.textContent,x.dataset.value].join(' '));
          x.hidden=!words.every(w=>haystack.includes(w));
        }
        menu.querySelector('[role=status]').hidden=options.some(x=>!x.hidden);
        highlight(visible()[0]);list.scrollTop=0;
      };
      const close=()=>{
        events?.abort();events=null;
        if(menu.hidePopover&&menu.matches(':popover-open'))menu.hidePopover();
        menu.hidden=true;input.value='';input.setAttribute('aria-expanded','false');highlight(null);
        if(this._closeMulti===close)this._closeMulti=null;
      };
      const place=()=>{
        const r=anchor.getBoundingClientRect(),viewport=window.visualViewport;
        const top=viewport?.offsetTop||0,bottom=top+(viewport?.height||innerHeight);
        if(r.bottom<top||r.top>bottom){close();return;}
        const up=bottom-r.bottom<235&&r.top-top>bottom-r.bottom;
        const width=Math.min(Math.max(260,r.width),innerWidth-16);
        const height=Math.min(340,Math.max(90,(up?r.top-top:bottom-r.bottom)-14));
        Object.assign(menu.style,{width:width+'px',maxHeight:height+'px',left:Math.max(8,Math.min(r.left,innerWidth-width-8))+'px',
          top:up?'auto':r.bottom+5+'px',bottom:up?innerHeight-r.top+5+'px':'auto'});
      };
      const open=(query='',value,scroll=0)=>{
        if(events)return;
        this._closeMulti?.();this._closeMulti=close;events=new AbortController();
        const signal=events.signal;
        input.value=query;input.setAttribute('aria-expanded','true');
        menu.hidden=false;menu.showPopover?.();filter();place();
        input.focus({preventScroll:true});
        const item=visible().find(x=>x.dataset.value===value);
        if(item)highlight(item);
        list.scrollTop=scroll;
        const chips=anchor.querySelector('.ms-values');
        if(chips)chips.scrollTop=chips.scrollHeight;
        const outside=e=>{if(!e.composedPath().includes(field))close();};
        document.addEventListener('pointerdown',outside,{capture:true,signal});
        document.addEventListener('focusin',outside,{capture:true,signal});
        root.addEventListener('scroll',place,{capture:true,signal});
        window.addEventListener('resize',place,{signal});
        window.visualViewport?.addEventListener('resize',place,{signal});
      };
      field.openMulti=open;
      const apply=(values,value)=>{
        const keep=!!events,query=input.value,scroll=list.scrollTop;
        close();change(values,value);
        const updated=root.getElementById(input.id);
        if(keep)updated?.closest('[data-multi]').openMulti(query,value,scroll);
        else updated?.focus({preventScroll:true});
      };
      field.addEventListener('focusout',e=>{if(events&&!field.contains(e.relatedTarget))close();});
      const toggle=id=>apply(selected.includes(id)?selected.filter(v=>v!==id):[...selected,id],id);
      anchor.onclick=e=>{
        const chip=e.target.closest('[data-remove]');
        if(chip)toggle(chip.dataset.remove);
        else if(events&&e.target!==input)close();
        else open();
      };
      input.oninput=e=>{e.stopPropagation();if(!events)open(input.value);else filter();};
      input.onchange=e=>e.stopPropagation();
      field.onkeydown=e=>{
        if(e.isComposing)return;
        if(e.key==='Escape'&&events){e.stopPropagation();e.preventDefault();close();input.focus();return;}
        if(e.target!==input)return;
        if(e.key==='Tab'&&e.shiftKey){close();return;}
        if(e.key==='Backspace'&&!input.value&&selected.length){e.preventDefault();toggle(selected.at(-1));return;}
        if(!['ArrowDown','ArrowUp','Enter'].includes(e.key))return;
        e.preventDefault();e.stopPropagation();
        if(!events){open();if(e.key==='ArrowUp')highlight(visible().at(-1),true);return;}
        if(e.key==='Enter'){if(active)toggle(active.dataset.value);return;}
        const items=visible(),i=items.indexOf(active);
        highlight(items[(i+(e.key==='ArrowDown'?1:-1)+items.length)%items.length],true);
      };
      menu.onmousedown=e=>{if(e.target!==list)e.preventDefault();};
      menu.onclick=e=>{
        const option=e.target.closest('[role=option]');
        if(option&&option.getAttribute('aria-disabled')!=='true')toggle(option.dataset.value);
        if(e.target.hasAttribute('data-ms-all'))apply([...new Set([...selected,...visible().map(x=>x.dataset.value)])]);
        if(e.target.hasAttribute('data-ms-clear'))apply([]);
        if(e.target.hasAttribute('data-ms-done')){close();input.focus();}
      };
    }
  },
  _roomSettings(id){
    const row=this._entry?.room_defaults?.find(r=>r.area_id===id);
    const preset=this._entry?.light_presets?.find(p=>p.id===row?.preset_id);
    const settings=this._clone(preset?.settings||{});
    // Wiring, power decisions and sensor references always belong to this light.
    for(const k of ['lighting_type','entity_behavior','keep_relay_power','schedule_sensor','lux_control','hide_managed_lights','hide_managed_relays'])delete settings[k];
    for(const k of ['schedule_low','schedule_high'])if(typeof settings[k]==='string')delete settings[k];
    if(preset?.settings?.schedule_sensor)delete settings.schedule_mode;
    if(preset)settings.light_preset_id=preset.id;
    if(row?.scheme_id||preset?.scheme_id)settings.scheme_id=row?.scheme_id||preset.scheme_id;
    return {settings,motion:{...preset?.motion,...row?.motion},preset,row};
  },
  _prefillRoom(force=false){
    const d=this._draft;
    if(!d||d.standalone||(!force&&(this._zoneKey||this._creation)))return;
    const {settings,motion}=this._roomSettings(d.area_id);
    const ledger=this._roomLedger?.draft===d?this._roomLedger:{draft:d,applied:new Map(),edited:new Set()};
    this._roomLedger=ledger;
    const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
    for(const [k,{obj,before,value}] of ledger.applied){
      if(!same(obj[k],value))ledger.edited.add(k);
      else if(before===undefined)delete obj[k];
      else obj[k]=before;
    }
    ledger.applied.clear();
    const apply=(obj,fields)=>{
      if(!obj)return;
      for(const [k,v] of Object.entries(fields)){
        const defaults=this._motionBase?.obj===obj?this._motionBase.values:this._defaults;
        if(!force&&(ledger.edited.has(k)||obj[k]!=null&&obj[k]!==''&&!same(obj[k],defaults[k])))continue;
        if(['schedule_low','schedule_high'].includes(k)&&typeof obj[k]==='string')continue;
        ledger.applied.set(k,{obj,before:obj[k],value:this._clone(v)});
        obj[k]=this._clone(v);
      }
    };
    apply(d,settings);
    apply(d.behaviors?.find(b=>b.type==='motion'),motion);
  },
  _refreshOutputRooms(rooms){
    let changed=false;
    for(const [id,area_id] of Object.entries(rooms||{})){
      if(this._entityMeta[id]?.area_id===area_id)continue;
      this._entityMeta[id]={...this._entityMeta[id],area_id};
      changed=true;
    }
    return changed;
  },
  _roomReview(){
    const d=this._draft;
    if(!d||d.standalone)return '';
    const area=d.area_id,prior=this._entry?.entity_areas?.[d.key]||'';
    const {settings,motion,preset,row}=this._roomSettings(area);
    const outputs=[...d.lights,...d.relay_outputs];
    const moved=d.key?outputs.filter(id=>this._entityArea(id)&&this._entityArea(id)!==area):[];
    const changed=d.key&&(area!==prior||this._previousRoom?.draft===d||moved.length);
    if(!changed&&!row)return '';
    const from=this._previousRoom?.draft===d?this._previousRoom.area:prior;
    const labels={motion_timeout:this._t("Off delay (s)"),motion_on_brightness:this._t("Brightness (%)"),manual_hold_minutes:this._t("Manual hold (min)")};
    const names=[preset?.name,this._sharedProfiles.find(p=>p.id===settings.scheme_id)?.name,
      ...Object.entries(motion).map(([k,v])=>(labels[k]||k.replaceAll('_',' '))+' '+v)].filter(Boolean);
    const ruleNames=[...(d.rules||[]),...this._sharedRules.filter(r=>this._ruleKeys(r).includes(d.key)),
      ...(this._entry.room_scenes||[]).filter(s=>[s.scope].flat().some(t=>[from,area].some(id=>id&&t==='area:'+id)))].map(r=>r.name);
    const refs=[...outputs,...d.sources.map(s=>s.entity_id||s.device_id||s.topic),
      ...d.behaviors.flatMap(b=>[b.motion_entity,...(b.motion_additional||[]),b.lux_entity,b.entity_id])].filter(Boolean);
    const rooms=[...new Set(moved.map(id=>this._entityArea(id)))];
    return `<details class="minor-details" ${changed?'open':''}><summary>${this._html("Room defaults")} · ${esc(this._areaName(area)||'—')} · ${esc(names.join(' · ')||'—')}</summary>
      ${changed?`<p>${esc(this._areaName(from)||'—')} → ${esc(this._areaName(area)||'—')}</p>
      <p>${this._html("Rules and scenes to check")} · ${esc(ruleNames.join(', ')||'—')}</p>
      <p>${this._html("Device links stay unchanged")} · ${esc(refs.join(', ')||'—')}</p>
      ${rooms.map(id=>`<button class="btn" data-action="follow-room" data-room="${esc(id)}">${this._html("Review output room")} · ${esc(this._areaName(id))}</button>`).join('')}` :''}
      <p class="hint">${this._html("Keep your settings or explicitly apply the room values to this draft. Sensors are never linked automatically.")}</p>
      ${row?`<button class="btn" data-action="apply-room">${this._html("Apply room values")}</button>`:''}</details>`;
  },
  _roomEditor(){
    const entry=this._entry,previous=this._clone(entry.room_defaults||[]);
    const dialog=document.createElement('dialog');
    dialog.className='import-dialog';
    dialog.dataset.roomEditor='';
    const option=(id,name)=>`<option value="${esc(id)}">${esc(name)}</option>`;
    const fields=[['motion_timeout',this._t("Off delay (s)"),7200],['motion_on_brightness',this._t("Brightness (%)"),100],['manual_hold_minutes',this._t("Manual hold (min)"),1440]];
    const select=(key,title,rows)=>`<label class="field">${esc(title)}<select class="input" data-choice="${key}">${rows.map(r=>option(r.id,r.name)).join('')}</select></label>`;
    const blank={id:'',name:'—'};
    const rooms=[...this._areas,...previous.filter(r=>!this._areaName(r.area_id)).map(r=>({id:r.area_id,name:r.area_id}))];
    dialog.innerHTML=`<header class="import-header"><h2>${this._html("Room defaults")}</h2></header>
      <form class="import-body"><p class="hint">${this._html("New lights use these values. Leave a field blank to keep the usual setting. Existing lights stay unchanged.")}</p>
      ${select('area',this._t("Room"),rooms)}
      ${select('preset',this._t("Light Presets"),[blank,...(entry.light_presets||[])])}
      ${select('scheme',this._t("Lighting scheme"),[blank,...(entry.lighting_schemes||[])])}
      <h3>${this._html("Motion & Presence")}</h3>
      ${fields.map(([k,title,max])=>`<label class="field">${esc(title)}<input class="input" type="number" min="0" max="${max}" data-choice="${k}"></label>`).join('')}
      <p role="alert"></p></form><footer class="import-footer"><button class="btn" data-dismiss>${this._html("Cancel")}</button>
      <button class="btn primary" data-store>${this._html("Save")}</button></footer>`;
    const field=k=>dialog.querySelector('[data-choice="'+k+'"]'),area=field('area'),save=dialog.querySelector('[data-store]');
    this.shadowRoot.append(dialog);
    dialog.onclose=()=>dialog.remove();
    dialog.querySelector('[data-dismiss]').onclick=()=>dialog.close();
    area.onchange=()=>{
      const row=previous.find(r=>r.area_id===area.value);
      field('scheme').value=row?.scheme_id||'';
      field('preset').value=row?.preset_id||'';
      for(const [k] of fields)field(k).value=row?.motion[k]??'';
    };
    area.onchange();
    save.disabled=!rooms.length;
    save.onclick=async()=>{
      if(!dialog.querySelector('form').reportValidity()||entry!==this._entry)return;
      const scheme_id=field('scheme').value,preset_id=field('preset').value,motion={};
      for(const [k] of fields)if(field(k).value!=='')motion[k]=field(k).valueAsNumber;
      const settings=scheme_id||preset_id||Object.keys(motion).length?{scheme_id,preset_id,motion}:{};
      save.disabled=true;
      try{
        const result=await this._ws('room_defaults',{entry_id:entry.id,area_id:area.value,previous,settings});
        entry.room_defaults=result.room_defaults;
        dialog.close();this._render();
      }catch(e){dialog.querySelector('[role=alert]').textContent=e.message;save.disabled=false;}
    };
    dialog.showModal();
  },
  _presetFields(){
    return [
      [this._t("Brightness and temperature"),[
        ['day_brightness',this._t("Day brightness (%)")],['day_kelvin',this._t("Day temperature (K)")],
        ['evening_brightness',this._t("Evening brightness (%)")],['evening_kelvin',this._t("Evening temperature (K)")],
        ['night_brightness',this._t("Night brightness (%)")],['night_kelvin',this._t("Night temperature (K)")],
        ['day_start',this._t("Day starts")],['evening_start',this._t("Evening starts")],['night_start',this._t("Night starts")],
        ['set_color_temperature',this._t("Set color temperature")],['min_brightness',this._t("Minimum brightness (%)")]]],
      [this._t("Transitions"),[['fade_in',this._t("Fade in (s)")],['fade_out',this._t("Fade out (s)")],
        ['fade_strategy',this._t("Default fade method")],['profile_apply_mode',this._t("Apply profile")],
        ['delay_ms',this._t("Between lights (ms)")],['reverse_off',this._t("Reverse OFF order")],
        ['fade_start_delay_ms',this._t("Fade start delay (ms)")],['scheme_resume',this._t("Resume scheme")],
        ['scheme_hold_minutes',this._t("Manual hold (min)")]]],
      [this._t("Motion & Presence"),[['motion_timeout',this._t("Off delay (s)")],
        ['motion_on_brightness',this._t("Brightness (%)")],['motion_on_transition',this._t("Fade in (s)")],
        ['manual_hold_minutes',this._t("Manual hold (min)")],['motion_mode',this._t("Sensor behavior")],
        ['motion_adaptive',this._t("Adaptive timeout")],['motion_max_timeout',this._t("Maximum timeout (s)")],
        ['motion_on_limit',this._t("Maximum occupancy (min)")]]],
      [this._t("Switch timing"),[['debounce_ms',this._t("Debounce (ms)")],
        ['double_press_window_ms',this._t("Double press window (ms)")],['double_press_debounce_ms',this._t("Double press debounce (ms)")],
        ['startup_ignore_seconds',this._t("Startup delay (s)")],['startup_policy',this._t("Startup behavior")]]],
      [this._t("Output verification"),[['verify_outputs',this._t("Verify outputs")],
        ['verify_attempts',this._t("Retries")],['verify_timeout',this._t("Timeout (s)")],
        ['verify_brightness_tolerance',this._t("Brightness tolerance (%)")],['verify_kelvin_tolerance',this._t("Temperature tolerance (K)")],
        ['external_policy',this._t("External changes")],['external_notify',this._t("Notify about external changes")],
        ['external_limit',this._t("Change limit")],['external_window',this._t("Time window (min)")]]]
    ];
  },
  _presetValue(k,v){
    if(k==='scheme_id')return this._sharedProfiles.find(p=>p.id===v)?.name||this._t("Custom · this light only");
    if(typeof v==='boolean')return v?this._t("Enabled"):this._t("Disabled");
    const option=SELECTS[k]?.find(([id])=>id===v);
    return option?this._t(option[1]):String(v??'—');
  },
  _presetSources(p){
    const d=this._draft,scheme=this._scheme(d),motion=d.behaviors.find(b=>b.type==='motion');
    const fields=this._presetFields().flatMap(([,items])=>items);
    const rows=[['scheme_id',this._t("Lighting scheme")],...fields].map(([key,title])=>{
      const isMotion=key.startsWith('motion_')||key==='manual_hold_minutes';
      const target=isMotion?motion:d,base=key==='scheme_id'?p:p?.[isMotion?'motion':'settings'];
      if(!target||target[key]===undefined)return '';
      const inherited=base&&Object.hasOwn(base,key),custom=inherited&&target[key]!==base[key];
      const byScheme=Object.hasOwn(scheme?.settings||{},key);
      const source=byScheme?this._t("Lighting scheme")+' · '+scheme.name:
        inherited&&!custom?this._t("Light Presets")+' · '+p.name:this._t("Individual setting");
      const value=byScheme?scheme.settings[key]:target[key];
      return `<div class="row"><div class="grow">${esc(title)} · ${esc(this._presetValue(key,value))}
        <div class="meta">${esc(source)}</div></div>
        ${custom?`<button class="btn" data-action="reset-one" data-reset-field="${key}">${this._html("Restore preset value")} · ${esc(this._presetValue(key,base[key]))}</button>`:''}</div>`;
    });
    return `<details class="minor-details"><summary>${this._html("Where values come from")}</summary>${rows.join('')}</details>`;
  },
  _resetPresetField(key){
    const d=this._draft,p=this._entry.light_presets.find(x=>x.id===d.light_preset_id);
    if(!p||!(key==='scheme_id'||this._presetFields().some(([,items])=>items.some(([k])=>k===key))))return;
    const motion=key.startsWith('motion_')||key==='manual_hold_minutes';
    const target=motion?d.behaviors.find(b=>b.type==='motion'):d;
    const base=key==='scheme_id'?p:motion?p.motion:p.settings;
    if(!target||!Object.hasOwn(base,key))return;
    target[key]=this._clone(base[key]);
    this._dirty=true;this._render();
  },
  _presetEditor(){
    const entry=this._entry,rows=entry.light_presets||[],fields=this._presetFields();
    const names=new Map([['scheme_id',this._t("Lighting scheme")],...fields.flatMap(([,items])=>items)]);
    const dialog=document.createElement('dialog');
    dialog.className='import-dialog';dialog.dataset.presetEditor='';
    const option=(id,title)=>`<option value="${esc(id)}">${esc(title)}</option>`;
    dialog.innerHTML=`<header class="import-header"><h2>${this._html("Light Presets")}</h2></header>
      <div class="import-body"><label class="field">${this._html("Light Presets")}<select class="input" data-preset-id>
      ${option('',this._t("New preset"))}${rows.map(r=>option(r.id,r.name)).join('')}</select></label>
      <form></form><div data-review aria-live="polite"></div><p role="alert"></p></div>
      <footer class="import-footer"><button class="btn" data-close>${this._html("Cancel")}</button>
      <button class="btn primary" data-next>${this._html("Review changes")}</button></footer>`;
    const q=s=>dialog.querySelector(s),form=q('form'),choose=q('[data-preset-id]'),next=q('[data-next]'),review=q('[data-review]');
    let pending,version=0;
    const invalidate=()=>{
      version++;pending=null;review.innerHTML='';q('[role=alert]').textContent='';
      next.textContent=this._t("Review changes");
    };
    choose.onchange=()=>{
      invalidate();
      const p=rows.find(x=>x.id===choose.value);
      const defaults={...this._defaults,motion_mode:'standard',motion_timeout:120,motion_on_brightness:0,
        motion_on_transition:-1,manual_hold_minutes:15,motion_adaptive:false,motion_max_timeout:600,motion_on_limit:0};
      const current={...defaults,...p?.settings,...p?.motion};
      const field=([k,title])=>{
        const v=current[k],opts=SELECTS[k],check=typeof v==='boolean';
        if(opts)return `<label class="field">${esc(title)}<select class="input" data-prop="${k}">${opts.map(([id,n])=>option(id,this._t(n))).join('')}</select></label>`;
        return `<label class="${check?'check':'field'}">${esc(title)}<input data-prop="${k}" type="${check?'checkbox':k.endsWith('_start')?'time':'number'}" step="${k.endsWith('_start')?'1':'any'}" ${check&&v?'checked':''} value="${esc(v)}"></label>`;
      };
      form.innerHTML=`<label class="field">${this._html("Preset name")}<input class="input" maxlength="60" required data-title value="${esc(p?.name||'')}"></label>
        <label class="field">${this._html("Lighting scheme")}<select class="input" data-profile>
        ${option('',this._t("Custom · this light only"))}${this._sharedProfiles.map(s=>option(s.id,s.name)).join('')}</select></label>
        <p class="hint">${this._html("A linked scheme controls its own values. Motion settings only affect lights with a presence sensor. Hardware links stay local.")}</p>
        ${fields.map(([title,items],i)=>`<details class="minor-details" ${i===0?'open':''}><summary>${esc(title)}</summary>
        <div class="grid cols2">${items.map(field).join('')}</div></details>`).join('')}`;
      q('[data-profile]').value=p?.scheme_id||'';
      for(const x of form.querySelectorAll('[data-prop]')){
        if(x.tagName==='SELECT')x.value=current[x.dataset.prop];
        if((x.type==='number'||x.type==='time')&&x.value!=='')x.required=true;
        x._initial=x.type==='checkbox'?x.checked:x.type==='number'?x.valueAsNumber:x.value;
      }
    };
    form.oninput=invalidate;
    form.onsubmit=e=>e.preventDefault();
    choose.onchange();
    q('[data-close]').onclick=()=>dialog.close();
    dialog.onclose=()=>dialog.remove();
    next.onclick=async()=>{
      if(!form.reportValidity()||entry!==this._entry||this._busy)return;
      const seq=version;
      next.disabled=true;
      try{
        if(pending){
          form.inert=true;choose.disabled=true;
          await this._ws('light_preset',pending);
          dialog.close();await this._load();return;
        }
        const edit={name:q('[data-title]').value.trim(),scheme_id:q('[data-profile]').value,settings:{},motion:{}};
        for(const x of form.querySelectorAll('[data-prop]')){
          const k=x.dataset.prop;
          const v=x.type==='checkbox'?x.checked:x.type==='number'?x.valueAsNumber:x.value;
          const group=k.startsWith('motion_')||k==='manual_hold_minutes'?'motion':'settings';
          if(!Number.isNaN(v)&&v!==x._initial)edit[group][k]=v;
        }
        const payload={entry_id:entry.id,revision:entry.revision,preset_revision:entry.preset_revision,
          preset_id:choose.value,light_key:'',name:edit.name,edit};
        const result=await this._ws('light_preset',payload);
        if(seq!==version||!dialog.open||entry!==this._entry)return;
        pending={...payload,review:result.review};
        review.innerHTML=`<h3>${this._html("Linked lights")} · ${result.changes.length}</h3>`+
          result.changes.map(z=>`<div class="card"><b>${esc(z.name)}</b>${z.details.map(item=>`<div>${esc(names.get(item.field)||item.field)} ·
            ${esc(this._presetValue(item.field,item.before))} ${item.override?this._html("Individual setting kept"):'→ '+esc(this._presetValue(item.field,item.after))}</div>`).join('')||this._html("No changes")}</div>`).join('');
        next.textContent=this._t("Save");review.scrollIntoView({block:'nearest'});
      }catch(e){q('[role=alert]').textContent=e.message;}
      finally{next.disabled=false;form.inert=false;choose.disabled=false;}
    };
    this.shadowRoot.append(dialog);dialog.showModal();
  },
  _defaultsActions(){
    return this._entry?`<div class="inline"><button class="btn" data-action="room-defaults">${this._html("Room defaults")}</button><button class="btn" data-action="manage-presets">${this._html("Light Presets")}</button></div>`:'';
  },
  _creationChoices(){
    if(!this._zones.length&&!this._entry?.light_presets?.length)return '';
    const c=this._creation;
    const group=(title,rows,kind)=>rows?.length?`<optgroup label="${esc(title)}">${rows.map(z=>`<option value="${kind}:${esc(z.key||z.id)}" ${c?.id===kind+':'+(z.key||z.id)?'selected':''}>${esc(z.name)}</option>`).join('')}</optgroup>`:'';
    const used=new Set(this._entries.flatMap(e=>[...Object.values(e.light_entity_ids||{}),...(e.managed_lights||[]).flatMap(z=>[...(z.lights||[]),...(z.relay_outputs||[])])]));
    const options=id=>Object.keys(this._hass?.states||{}).filter(x=>x.startsWith(id.split('.')[0]+'.')&&!used.has(x)).sort().map(x=>`<option value="${esc(x)}" ${c.map.get(id)===x?'selected':''}>${esc(this._entityName(x))} · ${esc(x)}</option>`).join('');
    return `<div class="card"><label>${this._html("Start from")}<select class="input" data-create-from><option value="">${this._html("New light")}</option>${group(this._t("Copy existing light"),this._zones,'copy')}${group(this._t("Light Presets"),this._entry.light_presets,'preset')}</select></label>
      ${c?`<p class="hint">${esc(c.copy?this._t("Independent copy. Choose new outputs and link switches again. Shared schemes stay linked."):this._t("Linked settings follow the preset. Choose devices for this room."))}</p>
      ${c.applied?'':`<div class="grid cols2">${[...c.map.keys()].map(id=>`<label>${esc(id==='binary_sensor.motion_placeholder'?this._t("Motion sensor"):id)}<select class="input" data-map-id="${esc(id)}"><option value="">${this._html("Select entity")}</option>${options(id)}</select></label>`).join('')}</div>
      <button class="btn" data-action="light-preset-use">${this._html("Use settings")}</button>`}`:''}</div>`;
  },
  _chooseCreation(id){
    const d=this._draft;
    if((this._creation?.applied||d.lights.length||d.relay_outputs.length||d.sources.length||d.rules.length||d.behaviors.length)&&!window.confirm(this._t("Replace the current draft settings and device selections?"))){this._render();return;}
    this._creation=null;
    this._draft={...this._makeDraft(),name:d.name,area_id:d.area_id};
    if(id){
      const copy=id.startsWith('copy:'),key=id.slice(id.indexOf(':')+1);
      const source=copy?this._zones.find(z=>z.key===key):this._entry.light_presets.find(p=>p.id===key);
      const data=copy?this._clone(source):{...source.settings,scheme_id:source.scheme_id,light_preset_id:key};
      if(copy){
        delete data.verification;
        Object.assign(data,{key:'',sources:[],recipe_links:[],light_preset_id:'',management_enabled:true,scheme_id:this._scheme(source)?.id||''});
        for(const settings of Object.values(data.per_light||{}))for(const field of Object.keys(settings))
          if(field.startsWith('cap_')||['verification','library_reference'].includes(field))delete settings[field];
      }else if(Object.keys(source.motion||{}).length){
        data.behaviors=[{...source.motion,name:this._t("Motion"),type:'motion',enabled:true,motion_entity:'binary_sensor.motion_placeholder'}];
      }
      const map=new Map();
      this._mappedSettings(data,{get:x=>{if(/^[a-z_]+\.[a-z0-9_]+$/.test(x))map.set(x,'');}});
      this._creation={id,copy,data,map};
    }
    this._error='';this._render();
  },
  _lightPresetControls(){
    const d=this._draft;
    if(!d?.key||d.standalone)return '';
    const p=this._entry?.light_presets?.find(x=>x.id===d.light_preset_id);
    const button=(act,title)=>`<button class="btn" data-action="light-preset-${act}">${esc(title)}</button>`;
    const motion=d.behaviors?.find(b=>b.type==='motion');
    const custom=(o,s)=>Object.keys(s).filter(k=>JSON.stringify(o[k]??this._defaults[k])!==JSON.stringify(s[k]));
    const changed=p?[...custom(d,p.settings),...(motion?custom(motion,p.motion):[]),...(p.scheme_id!==d.scheme_id?['scheme_id']:[])]:[];
    return `<details class="minor-details"><summary>${this._html("Light Presets")}${p?' · '+esc(p.name):''}</summary>
      <p class="hint">${this._html("Save edits first. Outputs, switches, sensor bindings and actions stay local.")}</p>
      ${this._presetSources(p)}
      ${p?`<p>${this._html("Local overrides")} · ${esc(changed.map(k=>k.replaceAll('_',' ')).join(', ')||'—')}</p><div class="row">${button('update',this._t("Update preset from saved light"))}${button('reset',this._t("Reset to preset"))}${button('unlink',this._t("Unlink"))}</div>`:
      `<div class="row"><label>${this._html("Preset name")}<input class="input" maxlength="60" data-preset-name></label>${button('create',this._t("Save as preset"))}</div>`}</details>`;
  },
  async _presetAction(action){
    if(this._busy)return;
    const d=this._draft;
    if(action==='use'){
      const c=this._creation;
      if(!c||c.applied)return;
      if([...c.map.values()].includes('')){this._error=this._t("Select every replacement entity.");this._render();return;}
      const data=this._mappedSettings(c.data,c.map),outputs=[...(data.lights||[]),...(data.relay_outputs||[])];
      if(new Set(outputs).size!==outputs.length)throw Error(this._t("Duplicate entity mapping"));
      Object.assign(d,data,{name:d.name,area_id:d.area_id,key:''});
      c.applied=true;
    }else if(action==='unlink')d.light_preset_id='';
    else if(action==='reset'){
      const p=this._entry.light_presets.find(x=>x.id===d.light_preset_id);
      const settings=this._clone(p.settings);
      delete settings.schedule_sensor;
      delete settings.lux_control;
      if(settings.schedule_mode==='illuminance')delete settings.schedule_mode;
      for(const field of ['schedule_low','schedule_high'])if(typeof settings[field]==='string'||typeof d[field]==='string')delete settings[field];
      Object.assign(d,settings,{scheme_id:p.scheme_id});
      const motion=d.behaviors.find(b=>b.type==='motion');
      if(motion)Object.assign(motion,p.motion);
    }else{
      if(this._dirty||this._sharedDirty||this._visibilityDirty)throw Error(this._t("Save edits first."));
      const payload={entry_id:this._entryId,light_key:d.key,revision:this._entry.revision,preset_id:d.light_preset_id||'',name:this.shadowRoot.querySelector('[data-preset-name]')?.value.trim()||''};
      this._busy=true;
      try{
        const {review,changes}=await this._ws('light_preset',payload);
        const summary=changes.map(r=>r.name+' · '+r.fields.map(f=>f.replaceAll('_',' ')).join(', ')).join('\n');
        if(this._draft!==d||this._dirty||!window.confirm(this._t("Apply preset changes?")+'\n'+summary))return;
        await this._ws('light_preset',{...payload,review});
      }finally{this._busy=false;}
      return this._load();
    }
    this._dirty=true;this._error='';this._render();
  },
  _explainLight(z,l){
    const c=this._controlState(z),a=l.a;
    if(!c.owned||!['on','off'].includes(this._hass?.states?.[l.id]?.state)||
       a.lightlayer_controller&&a.lightlayer_controller!==this._entryId)return this._html("Not available");
    const state=v=>v==='on'?this._html("ON"):v==='off'?this._html("OFF"):'—';
    const rows=[],row=(title,value)=>rows.push(`<div class="live-detail"><b>${esc(title)}</b> · ${value}</div>`);
    const link=(kind,id,label)=>`<button type="button" class="quick-link" data-live-action="why-${kind}" data-key="${esc(z.key)}" data-ref="${esc(id)}">${esc(label)}</button>`;
    const stamp=at=>Number.isFinite(Date.parse(at))?' · '+esc(new Date(at).toLocaleTimeString(this._locale.language)):'';
    const rule=name=>{
      if(!name)return '';
      const local=(z.rules||[]).filter(r=>r.name===name),shared=this._sharedRules.filter(r=>r.name===name&&(r.all_lights||r.targets?.includes(z.key)));
      return ' · '+(local.length+shared.length===1?link(local.length?'local':'shared',(local[0]||shared[0]).id,name):esc(name));
    };
    row(this._t("Requested"),state(a.desired_state));
    row(this._t("Reported by outputs"),state(a.observed_state));
    if(a.occupancy_required){
      const links=ids=>ids.map(id=>link('sensor',id,this._entityName(id))).join(', ');
      row(this._t("Active sensors"),esc((a.occupancy_active_sensors||[]).length+' / '+a.occupancy_required)+' · '+state(a.occupancy_result)+' '+links(a.occupancy_active_sensors||[]));
      if(a.occupancy_missing_sensors?.length)row(this._t("Missing readings"),links(a.occupancy_missing_sensors));
    }
    const req=a.last_light_request,block=a.last_blocked_request;
    const reasons={physical:this._t("Physical switch"),virtual_light:this._t("HA control"),motion:this._t("Motion / presence"),
      schedule:this._t("Lighting schedule"),scene:this._t("Scene"),external:this._t("External control"),
      occupancy_limit:this._t("Occupancy time limit"),wake_hold_expired:this._t("Wake-up hold ended")};
    const source=req?.event==='external_light_state_adopted'?reasons.external:req?.event==='behavior_wakeup_completed'?this._t("Wake-up"):reasons[req?.reason];
    row(this._t("Last request"),esc(source||this._t("Unknown source"))+rule(req?.rule)+stamp(req?.at));
    if(a.external_change_at)row(this._t("External change accepted"),esc(new Date(a.external_change_at).toLocaleTimeString(this._locale.language)));
    const scene=this._entry.room_scenes?.find(s=>s.id===a.winning_scene);
    if(scene)row(this._t("Controlling scene"),link('scene',scene.id,scene.name));
    if(a.active_behavior)row(this._t("Active behavior"),esc(a.active_behavior));
    if(a.scheme_period)row(this._t("Scheduled profile"),esc([this._scheme(z)?.name,this._t(a.scheme_period)].filter(Boolean).join(' · ')));
    const motion=z.behaviors?.find(b=>b.type==='motion'&&b.enabled!==false);
    if(block){
      const labels={motion_ignored_bright_room:this._t("Room too bright"),motion_ignored_missing_lux:this._t("No usable lux reading"),
        lux_threshold_unavailable:this._t("Lux threshold unavailable"),motion_ignored_manual_override:this._t("Manual override"),
        motion_ignored_suspended:this._t("Occupancy paused"),motion_ignored_priority:this._t("Higher priority behavior"),
        scene_request_blocked:this._t("Held scene"),rule_cooldown_skipped:this._t("Cooldown"),rule_condition_skipped:this._t("Condition failed"),
        behavior_wakeup_skipped:this._t("Wake-up skipped"),behavior_skipped:this._t("Higher priority behavior")};
      const conditions={manual_override:this._t("Manual override"),another_behavior_active:this._t("Higher priority behavior"),
        home_mode:this._t("Home mode"),light_state:this._t("Light state"),profile:this._t("Scheduled profile"),none_matched:this._t("No matching condition"),
        start_missed:this._t("Start time missed"),alarm_elapsed:this._t("Alarm elapsed"),startup_state_unknown:this._t("Unknown startup state"),
        lights_already_on_or_unavailable:this._t("Already on or unavailable"),no_dimmable_light:this._t("No dimmable light")};
      const condition=block.index?this._t("Condition {0}",{0:block.index}):conditions[block.condition]||conditions[block.reason];
      const sensor=/lux|bright_room/.test(block.event)?motion?.lux_entity:block.event?.startsWith('motion_')?motion?.motion_entity:null;
      row(this._t("Last blocked request"),esc([labels[block.event],condition].filter(Boolean).join(' · '))+rule(block.rule)+stamp(block.at)+(sensor?' · '+link('sensor',sensor,this._entityName(sensor)):''));
    }
    const now=Date.now(),age=Math.max(0,(now-Date.parse(this._hass.states[l.id].last_updated))/1000)||0;
    const countdown=(label,seconds)=>{
      if(seconds>0)row(label,esc(this._t("{0} s remaining",{0:Math.ceil(seconds)})));
    };
    for(const [scope,seconds] of Object.entries(a.automation_pauses||{})){
      const label=scope==='scheme'?this._t("Scheme paused by HA"):this._t("Occupancy paused by HA");
      if(seconds===-1)row(label,this._html("Until resumed or reloaded"));
      else countdown(label,seconds-age);
    }
    if(a.manual_hold_seconds===-1)row(this._t("Manual override"),this._html("Until next manual action"));
    else countdown(this._t("Manual override"),a.manual_hold_seconds-age);
    if(motion&&a.occupancy_suspended_seconds!==a.manual_hold_seconds)countdown(this._t("Occupancy paused"),a.occupancy_suspended_seconds-age);
    if(a.occupancy_suspended_seconds===-1&&a.manual_hold_seconds!==-1)row(this._t("Occupancy paused"),this._html("Until the next switch-on"));
    if(a.scheme_override_active&&a.scheme_resume_policy==='next_on')row(this._t("Scheme paused"),this._html("Until the next switch-on"));
    if(a.scheme_override_active)countdown(this._t("Scheme paused"),a.scheme_override_remaining_seconds-age);
    if(a.sleep_fade_active)countdown(this._t("Delayed OFF"),(Date.parse(a.sleep_fade_ends_at)-now)/1000);
    if(a.desired_state==='on')countdown(this._t("Vacancy switch-off"),(Date.parse(a.vacancy_off_at)-now)/1000);
    return `<div data-why-state>${rows.join('')}</div>`;
  },
  _overviewPreference(){
    return 'lightlayer.overview.'+JSON.stringify([this._hass?.user?.id||'',this._entryId]);
  },
  _overviewGrouping(){
    if(this._mode!=='dashboard')return 'none';
    const key=this._overviewPreference();
    this._groupPreferences??=new Map();
    if(!this._groupPreferences.has(key)){
      let value;
      try{value=localStorage.getItem(key);}catch{}
      this._groupPreferences.set(key,['none','scheme','type'].includes(value)?value:'room');
    }
    return this._groupPreferences.get(key);
  },
  _overviewSelector(){
    const mode=this._overviewGrouping();
    const options=[['room',this._t("Room")],['none',this._t("None")],['scheme',this._t("Lighting scheme")],['type',this._t("Wiring type")]];
    return `<label class="overview-grouping">${this._html("Group by")} <select data-overview-grouping>${options.map(([id,title])=>`<option value="${id}" ${mode===id?'selected':''}>${esc(title)}</option>`).join('')}</select></label>`;
  },
  _collapsedGroups(mode){
    const key=this._overviewPreference()+'.collapsed.'+mode;
    this._collapsedByView??=new Map();
    if(!this._collapsedByView.has(key)){
      let ids;
      try{ids=JSON.parse(localStorage.getItem(key));}catch{}
      this._collapsedByView.set(key,new Set(Array.isArray(ids)?ids.filter(id=>typeof id==='string'):[]));
    }
    return {key,ids:this._collapsedByView.get(key)};
  },
  _orderSuffix(mode,section){
    return section!==null?'.lights.'+JSON.stringify([mode,section]):'.order.'+mode;
  },
  _orderOverview(groups,mode,section=null){
    const suffix=this._orderSuffix(mode,section);
    const key=this._overviewPreference()+suffix;
    this._sectionOrders??=new Map();
    if(!this._sectionOrders.has(key)){
      let saved;
      try{saved=JSON.parse(localStorage.getItem(key));}catch{}
      this._sectionOrders.set(key,Array.isArray(saved)?saved.filter(id=>typeof id==='string'):[]);
    }
    const rank=new Map(this._sectionOrders.get(key).map((id,i)=>[id,i]));
    const items=[...groups].sort((a,b)=>(rank.get(a.id)??rank.size)-(rank.get(b.id)??rank.size));
    return items;
  },
  _bindOverviewOrder(parent,mode,section=null){
    const lights=section!==null;
    const items=[...parent.querySelectorAll(lights?':scope > [data-live-key]':':scope > [data-overview-group]')];
    if(items.length<2)return;
    const key=this._overviewPreference()+this._orderSuffix(mode,section);
    const id=item=>lights?item.dataset.liveKey:item.querySelector('[data-overview-toggle]').dataset.overviewToggle;
    const save=(from,to)=>{
      if(from===to||!to||this._busy)return;
      const after=items.indexOf(from)<items.indexOf(to);
      parent.insertBefore(from,after?to.nextSibling:to);
      items.splice(items.indexOf(from),1);
      items.splice(items.indexOf(to)+Number(after),0,from);
      const ids=items.map(id);
      this._sectionOrders.set(key,ids);
      try{localStorage.setItem(key,JSON.stringify(ids));}catch{}
    };
    const reset=()=>{
      this._sectionOrders.delete(key);
      try{localStorage.removeItem(key);}catch{}
      this._render();
    };
    for(const item of items){
      const header=item.querySelector(lights?'.zone-top':'h3');
      const grip=document.createElement('button');
      grip.type='button';
      grip.className='overview-grip';
      grip.dataset.move=lights?'light':'section';
      grip.setAttribute('aria-haspopup','dialog');
      grip.setAttribute('aria-keyshortcuts','ArrowUp ArrowDown ArrowLeft ArrowRight');
      grip.title=(lights?this._t("Move light"):this._t("Move section"))+' · '+header.querySelector(lights?'h2':'button').textContent;
      grip.setAttribute('aria-label',grip.title);
      header.prepend(grip);
      const step=delta=>{
        const visible=items.filter(x=>!x.hidden);
        save(item,visible[visible.indexOf(item)+delta]);
        grip.focus();
      };
      grip.onkeydown=e=>{
        if(['ArrowUp','ArrowLeft','ArrowDown','ArrowRight'].includes(e.key)){
          e.preventDefault();step(['ArrowUp','ArrowLeft'].includes(e.key)?-1:1);
        }
      };
      let dragged=false;
      grip.onclick=e=>{
        if(dragged&&e.detail)return;
        const dialog=document.createElement('dialog');
        dialog.className='import-dialog move-options';
        dialog.setAttribute('aria-label',grip.title);
        dialog.innerHTML=`<div class="import-body"><h3>${esc(grip.title)}</h3>
          <div class="inline"><button class="btn" data-step="-1">↑ ${this._html("Move up")}</button><button class="btn" data-step="1">↓ ${this._html("Move down")}</button></div>
          <button class="quick-link" data-order-reset>${this._html("Restore default order")}</button></div>
          <div class="import-footer"><button class="btn">${this._html("Close")}</button></div>`;
        this.shadowRoot.append(dialog);
        dialog.onclose=()=>dialog.remove();
        dialog.onclick=ev=>{
          const b=ev.target.closest('button');
          if(!b)return;
          dialog.close();
          if(b.hasAttribute('data-order-reset'))reset();
          else if(b.dataset.step)step(Number(b.dataset.step));
        };
        dialog.showModal();
      };
      grip.onpointerdown=e=>{
        if(!e.isPrimary||e.button!==0||this._busy)return;
        dragged=false;
        grip.setPointerCapture(e.pointerId);
        const editor=parent.closest('.editor');
        let x=e.clientX,y=e.clientY,target,frame;
        const clear=()=>{
          cancelAnimationFrame(frame);
          target?.removeAttribute('data-drop-target');
          item.removeAttribute('data-moving');
          grip.onpointermove=grip.onpointerup=grip.onlostpointercapture=null;
        };
        const locate=()=>{
          cancelAnimationFrame(frame);
          if(!item.isConnected)return clear();
          const scroller=editor&&editor.scrollHeight>editor.clientHeight&&getComputedStyle(editor).overflowY!=='visible'?editor:document.scrollingElement;
          const bounds=scroller===editor?editor.getBoundingClientRect():{top:0,bottom:innerHeight};
          const before=scroller.scrollTop;
          scroller.scrollTop+=y<Math.max(0,bounds.top)+48?-12:y>Math.min(innerHeight,bounds.bottom)-48?12:0;
          target?.removeAttribute('data-drop-target');
          target=items.find(el=>{
            if(el.hidden)return false;
            const r=el.getBoundingClientRect();
            return x>=r.left&&x<=r.right&&y>=r.top&&y<=r.bottom;
          });
          if(target&&target!==item)target.dataset.dropTarget='';
          if(before!==scroller.scrollTop)frame=requestAnimationFrame(locate);
        };
        grip.onlostpointercapture=clear;
        grip.onpointermove=ev=>{
          x=ev.clientX;y=ev.clientY;
          if(!dragged&&Math.hypot(x-e.clientX,y-e.clientY)<5)return;
          dragged=true;item.dataset.moving='';locate();
        };
        grip.onpointerup=()=>{clear();if(dragged)save(item,target);};
      };
    }
  },
  _bindOverviewGroups(mode){
    const first=this.shadowRoot.querySelector('[data-overview-group]');
    if(first)this._bindOverviewOrder(first.parentElement,mode);
    for(const grid of this.shadowRoot.querySelectorAll('.zone-cards')){
      const toggle=grid.closest('[data-overview-group]')?.querySelector('[data-overview-toggle]');
      this._bindOverviewOrder(grid,mode,toggle?.dataset.overviewToggle??'');
    }
    if(mode==='none')return;
    const {key,ids}=this._collapsedGroups(mode);
    for(const button of this.shadowRoot.querySelectorAll('[data-overview-toggle]')){
      button.onclick=()=>{
        const id=button.dataset.overviewToggle;
        const grid=button.closest('[data-overview-group]').querySelector('.zone-cards');
        grid.hidden=!grid.hidden;
        button.setAttribute('aria-expanded',String(!grid.hidden));
        if(grid.hidden)ids.add(id);
        else ids.delete(id);
        try{localStorage.setItem(key,JSON.stringify([...ids]));}catch{}
      };
    }
  },
  _overviewCards(){
    const mode=this._overviewGrouping();
    const cards=(zones,hidden=false)=>`<div class="zone-cards" ${hidden?'hidden':''}>${zones.map(z=>this._overviewCard(z,mode)).join('')}</div>`;
    const orderedCards=(zones,id,hidden=false)=>{
      const items=this._orderOverview(zones.map(z=>({id:z.key,title:z.name,zone:z})),mode,id);
      return cards(items.map(x=>x.zone),hidden);
    };
    if(mode==='none')return this._mode==='dashboard'?orderedCards(this._zones,''):cards(this._zones);
    const {ids}=this._collapsedGroups(mode);
    const groups=new Map();
    for(const z of this._zones){
      const area=this._entry?.entity_areas?.[z.key],scheme=this._scheme(z);
      const [id,title]=mode==='type'?[this._lightingType(z),this._typeLabel(z)]:
        mode==='scheme'?[scheme?.id||'',scheme?.name||this._t("Custom")]:
        [area||'',this._areaName(area)||area||this._t("Unassigned")];
      if(!groups.has(id))groups.set(id,{id,title,zones:[]});
      groups.get(id).zones.push(z);
    }
    const sorted=[...groups.values()].sort((a,b)=>Number(!a.id)-Number(!b.id)||a.title.localeCompare(b.title));
    const items=this._orderOverview(sorted,mode);
    return items.map(g=>{
        const hidden=ids.has(g.id);
        return `<section data-overview-group><h3><button type="button" data-overview-toggle="${esc(g.id)}" aria-expanded="${!hidden}">${esc(g.title)}</button></h3>${orderedCards(g.zones,g.id,hidden)}</section>`;
      }).join('');
  },
  _threshold(title,value,attrs,fallback,min,max){
    const dynamic=typeof value==='string';
    const control=()=>{
      if(!dynamic)return `<input aria-label="${esc(title)}" ${attrs} type="number" step="any" min="${min}" max="${max}" value="${esc(value??fallback)}">`;
      const ids=Object.keys(this._hass?.states||{}).filter(id=>/^(input_number|number|sensor)\./.test(id)).sort();
      if(value&&!ids.includes(value))ids.unshift(value);
      return `<select aria-label="${esc(title)}" ${attrs}><option value="">—</option>${ids.map(id=>`<option value="${esc(id)}" ${id===value?'selected':''}>${esc(id)}</option>`).join('')}</select>`;
    };
    return `<div class="field"><label>${esc(title)}<select data-threshold-mode="${fallback}"><option value="fixed">${this._html("Fixed number")}</option><option value="entity" ${dynamic?'selected':''}>${this._html("Value of an entity")}</option></select></label>${control()}</div>`;
  },
  _switchThreshold(mode){
    const field=mode.closest('.field').lastElementChild,d=field.dataset;
    const value=mode.value==='entity'?'':Number(mode.dataset.thresholdMode);
    if(d.luxField){
      this._periodSettings(d.scheduleScope)[d.luxField]=value;
      this._periodChanged(d.scheduleScope);return;
    }
    if(d.ifKey){
      this._conditionRule(field).when.conditions[Number(d.ifIndex)].threshold=value;
      this._conditionChanged(field,true);return;
    }
    if(d.ruleField){
      this._sharedRules[this._editRule].trigger.threshold=value;
      this._markSharedDirty();
    }else{
      const item=this._draft[d.behaviorScope][Number(d.behaviorIndex)];
      if(d.behaviorPath==='lux_threshold')item.lux_threshold=value;
      else item.trigger.threshold=value;
      this._dirty=true;
    }
    this._render();
  },
  _luxControl(v){
    if(v.profile_apply_mode!=='continuous')return '';
    const c=v.lux_control||{},ids=Object.keys(this._hass?.states||{}).filter(id=>id.startsWith('sensor.')&&this._hass.states[id].attributes?.device_class==='illuminance').sort();
    if(c.sensor&&!ids.includes(c.sensor))ids.unshift(c.sensor);
    return `<details id="lux-feedback" ${c.sensor?'open':''}><summary>${this._html("Target illuminance")}</summary>
      <p class="hint">${this._html("Adjusts only lights already on, once per minute with fresh readings. Leave the sensor empty to disable. Set the contribution to zero if unknown.")}</p>
      <div class="grid"><label class="field">${this._html("Illuminance sensor")}<select data-feedback="sensor"><option value="">—</option>
      ${ids.map(id=>`<option value="${esc(id)}" ${id===c.sensor?'selected':''}>${esc(id)}</option>`).join('')}</select></label>
      ${c.sensor?[
        ['target',this._t("Target (lx)"),300,1,100000],['band',this._t("Deadband (±lx)"),20,0,99999],
        ['minimum',this._t("Minimum brightness (%)"),5,1,100],['maximum',this._t("Maximum brightness (%)"),100,1,100],
        ['step',this._t("Maximum step (%)"),5,1,25],['fresh',this._t("Maximum reading age (s)"),180,10,3600],
        ['contribution',this._t("Light contribution at 100% (lx)"),0,0,100000]
      ].map(([k,label,value,min,max])=>`<label class="field">${esc(label)}<input type="number" min="${min}" max="${max}" data-feedback="${k}" value="${esc(c[k]??value)}"></label>`).join(''):''}</div></details>`;
  },
  _luxFields(v,scope){
    if(v?.schedule_mode!=='illuminance'||v.schedule_periods?.length)return '';
    const sensors=Object.keys(this._hass?.states||{}).filter(id=>id.startsWith('sensor.')&&this._hass.states[id].attributes?.device_class==='illuminance').sort();
    if(v.schedule_sensor&&!sensors.includes(v.schedule_sensor))sensors.unshift(v.schedule_sensor);
    const attr=key=>`data-lux-field="${key}" data-schedule-scope="${scope}"`;
    const field=(key,title,fallback)=>key!=='schedule_margin'?this._threshold(title,v[key],attr(key),fallback,0,1e9):`<label class="field">${esc(title)}<input type="number" step="any" min="0" ${attr(key)} value="${esc(v[key]??fallback)}"></label>`;
    return `<div class="grid"><label class="field">${this._html("Illuminance sensor")}<select ${attr('schedule_sensor')}><option value="">—</option>${sensors.map(id=>`<option value="${esc(id)}" ${id===v.schedule_sensor?'selected':''}>${esc(id)}</option>`).join('')}</select></label>
      ${field('schedule_low',this._t("Night below (lx)"),20)}
      ${field('schedule_high',this._t("Day above (lx)"),200)}
      ${field('schedule_margin',this._t("Hysteresis (lx)"),5)}</div>
      <p class="hint">${this._html("Between the thresholds the evening settings apply. Hysteresis adds a margin on either side to prevent flicker. Clock times take over if the sensor is unavailable.")}</p>`;
  },
  _pressTiming(list){
    const traces=new Map();
    for(const e of list){
      if(!e.press_id||!Number.isFinite(e.offset_ms))continue;
      if(!traces.has(e.press_id))traces.set(e.press_id,[]);
      traces.get(e.press_id).push(e);
    }
    const names={
      input_callback_received:this._t("Input received"),input_received:this._t("Gesture recognized"),
      single_press_fallback:this._t("Using single press"),output_dispatched:this._t("Request sent to HA"),
      output_state_reported:this._t("State reported by HA"),output_confirmed:this._t("Target confirmed"),
      hold_timer_started:this._t("Measuring press"),button_released:this._t("Button released")
    };
    return `<details class="card" data-press-timing><summary>${this._html("Press timing")}</summary>
      <p class="hint">${this._html("Times start when LightLayer receives the input. HA can report ON before a fade ends. Physical light output is not measured.")}</p>
      ${[...traces.values()].slice(0,20).map(items=>{
        const events=items.reverse(),first=events[0],sent=events.find(e=>e.event==='output_dispatched'),on=events.find(e=>e.event==='output_state_reported'&&e.state==='on');
        return `<details class="minor-details"><summary>${esc(new Date(first.at).toLocaleTimeString())} · ${esc(first.zone_name)} · ${esc(first.action||first.source||'')}
          ${sent?' · '+this._html("Request sent to HA")+' +'+sent.offset_ms+' ms':''}${on?' · HA ON +'+on.offset_ms+' ms':''}</summary>
          <p>${esc(first.source)}</p>${events.map(e=>{
            const info=['intent','gesture','operation','state','light','relay','reason','rule','candidates','method','strategy','error','status'].map(k=>e[k]).filter(Boolean);
            for(const k of ['window_ms','debounce_ms','threshold_ms','duration_ms','transition_ms','fade','seconds'])if(e[k]!=null)info.push(k.replace('_ms','')+' '+e[k]+(k.endsWith('_ms')?' ms':' s'));
            return `<div class="row"><code>+${e.offset_ms} ms</code><div class="grow">${esc(names[e.event]||this._eventTitle(e)||e.event)}<div class="meta">${esc(info.join(' · '))}</div></div></div>`;
          }).join('')}</details>`;
      }).join('')||this._html("Press a switch and refresh history.")}</details>`;
  },
  _holdInput(s,i){
    if(this._draft.entity_behavior==='follow'||!['on','off'].includes(s.press_edge))return '';
    return `<label class="field">${this._html("Long press threshold (ms)")}<input type="number" step="1" min="0" max="5000" data-long-ms="${i}" value="${esc(s.long_press_ms||0)}"></label><p class="hint">${this._html("Use 100–5000 ms. Release sooner for a single press. Zero keeps immediate response.")}</p>`;
  },
  _sceneEditor(d,button){
    const select=(key,label,values,current)=>`<label class="field">${esc(label)}<select data-plan-field="${key}">${values.map(([id,text])=>`<option value="${esc(id)}" ${id===current?'selected':''}>${esc(text)}</option>`).join('')}</select></label>`;
    const field=(k,l,values)=>select(k,l,values,d[k]);
    const entity=(key,label,domain)=>{
      const ids=Object.keys(this._hass.states).filter(id=>domain?id.startsWith(domain+'.'):!/^(scene|automation|light|event|script|button)\./.test(id));
      return `<label class="field">${esc(label)}<input list="scene-${key}" data-plan-field="${key}" value="${esc(d[key])}" placeholder="entity_id"><datalist id="scene-${key}">${ids.map(id=>`<option value="${esc(id)}">${esc(this._entityName(id))}</option>`).join('')}</datalist></label>`;
    };
    const settings=(v,ids)=>{
      const attrs=ids.map(id=>this._hass.states[id]?.attributes||{});
      const modes=attrs.flatMap(a=>a.supported_color_modes||[]);
      const effects=[...new Set(attrs.flatMap(a=>a.effect_list||[]))];
      const dim=modes.some(m=>!['onoff','unknown'].includes(m));
      const choices=[['on',this._t("On")],['off',this._t("Off")],['keep',this._t("Leave unchanged")],['profile',this._t("Current lighting profile")]];
      if(modes.includes('color_temp'))choices.push(['white',this._t("Temperature (K)")]);
      if(modes.some(m=>['rgb','rgbw','rgbww','xy','hs'].includes(m)))choices.push(['rgb','RGB']);
      if(effects.length)choices.push(['effect',this._t("Effect")]);
      if(!choices.some(([key])=>key===v.mode))choices.push([v.mode,v.mode+' · '+this._t("Unavailable")]);
      const number=(key,label,min,max,step=1)=>`<label class="field">${esc(label)}<input type="number" min="${min}" max="${max}" step="${step}" value="${esc(v[key])}" data-plan-field="${key}"></label>`;
      return `<div class="grid">${select('mode',this._t("Action"),choices,v.mode)}
        ${dim&&!['off','keep','profile'].includes(v.mode)?number('brightness',this._t("Brightness (%)"),1,100):''}
        ${v.mode==='white'?number('kelvin',this._t("Temperature (K)"),1800,10000):''}
        ${v.mode==='rgb'?`<label class="field">RGB<input type="color" data-plan-field="rgb" value="${esc(v.rgb||'#7852cc')}"></label>`:''}
        ${v.mode==='effect'?select('effect',this._t("Effect"),[['','—'],...effects.map(e=>[e,e])],v.effect):''}
        ${ids.length&&v.mode!=='keep'?number('fade',this._t("Transition (s)"),0,300,0.1):''}</div>`;
    };
    d.scope??='custom';
    d.default??={mode:'white',brightness:60,kelvin:3000,fade:1};
    const scoped=this._zones.filter(z=>this._inSceneScope(z,d.scope));
    const zones=scoped.map(z=>{
      const v=d.targets[z.key],ids=z.lights||[],area=this._areaName(this._entry.entity_areas?.[z.key]);
      return `<div class="card" data-plan-zone="${esc(z.key)}">
        <label class="zone-check"><input type="checkbox" data-plan-target ${v?'checked':''}>${d.scope==='custom'?'':this._html("Customize")+' · '}${esc(z.name)} ${area?' · '+esc(area):''}</label>
        ${v?button('capture-one',this._t("Capture this light"),z.key):''}
        ${v?settings(v,ids):''}
        ${v&&ids.length?`<details id="scene-bulbs-${esc(z.key)}"><summary>${this._html("Individual bulbs")}</summary>
        ${ids.map(id=>`<div data-plan-bulb="${esc(id)}"><label class="zone-check"><input type="checkbox" data-plan-override ${v.outputs[id]?'checked':''}>${esc(this._entityName(id))}</label>${v.outputs[id]?settings(v.outputs[id],[id]):''}</div>`).join('')}</details>`:''}</div>`;
    }).join('');
    return `<label class="field">${this._html("Name")}<input data-scene-name maxlength="60" value="${esc(d.name)}"></label>
      <div class="grid">
        ${this._sceneScopePicker(d,scoped)}
      </div>
      ${d.scope==='custom'?`<p class="hint">${this._html("Select lights from any room. Capture reads only selected lights and replaces their draft values.")}</p>`:
        `<div class="card" data-plan-default><b>${this._html("Default for all lights in scope")}</b>${settings(d.default,scoped.flatMap(z=>z.lights||[]))}</div>`}

      <div class="inline">${button('capture',this._t("Capture current state"))}
      ${select('preset',this._t("Starting preset"),[['','—'],...Object.entries(this._gallery()).map(([k,[name,b,kTemp]])=>[k,name+' · '+b+'% · '+kTemp+' K'])],d.preset||'')}</div>
      ${this._gallerySummary(d,scoped)}
      ${zones}
      <div class="grid">${field('duration_mode',this._t("Scene duration"),[['once',this._t("Apply once")],['next',this._t("Until next action")],['timer',this._t("Temporary")],['hold',this._t("Keep active")]])}
      ${d.duration_mode==='timer'?`<label class="field">${this._html("Duration (s)")}<input type="number" min="1" max="86400" data-plan-field="seconds" value="${esc(d.seconds)}"></label>`:''}
      ${d.duration_mode!=='once'?field('finish',this._t("When the scene ends"),[['restore',this._t("Restore previous state")],['profile',this._t("Current lighting profile")],['off',this._t("Turn off")],['release',this._t("Leave unchanged")]]):''}</div>
      <details id="scene-automation" ${d.source||d.on_start||d.on_end?'open':''}><summary>${this._html("Scene automation")}</summary>
      ${d.duration_mode!=='once'?`<label class="inline"><input type="checkbox" data-plan-field="expose_switch" ${d.expose_switch?'checked':''}>${this._html("Expose a scene switch in Home Assistant")}</label>`:''}
      <p class="hint">${this._html("Start when the entity enters this state. Stop when it leaves. Unknown and unavailable states are ignored.")}</p>
      <div class="grid">${entity('source',this._t("Follow entity"))}
      ${field('source_mode',this._t("Activation"),[['edge',this._t("On entering the state")],['follow',this._t("Also match when linked")],['restore',this._t("Also restore active held scenes after restart")]])}<label class="field">${this._html("Active state")}<input data-plan-field="match" value="${esc(d.match)}"></label>
      ${entity('on_start',this._t("Automation on start"),'automation')}${entity('on_end',this._t("Automation on end"),'automation')}</div>
      <p class="hint">lightlayer_scene_changed · started / ended</p></details>`;
  },
  _sceneScopePicker(d,scoped){
    const choices=[['all',this._t("Entire controller")],...this._areas.map(a=>['area:'+a.id,a.name]),...this._zones.map(z=>['light:'+z.key,z.name])];
    const selected=this._sceneSelections(d);
    const targets=scoped.filter(z=>d.scope!=='custom'||d.targets[z.key]);
    const touches=(scene,z)=>{
      const row=scene.targets[z.key]||(scene.scope&&scene.scope!=='custom'?scene.default:null);
      return row&&z.management_enabled!==false&&(z.lights?.length?z.lights.some(id=>(row.outputs?.[id]||row).mode!=='keep'):row.mode!=='keep');
    };
    const overlaps=this._rankedScenes().filter(s=>s.id!==d.id&&targets.some(z=>touches(d,z)&&this._inSceneScope(z,s.scope||'custom')&&touches(s,z)));
    const options=choices.map(([id,name])=>[id,name,'',false,id==='all'?'':id.startsWith('area:')?this._t("Rooms"):this._t("Individual lights")]);
    const scope=this._multi('scene',this._t("Scene scope"),options,selected,(next,id)=>{
      if(id==='all'&&next.includes(id))next=['all'];
      else next=next.filter(v=>v!=='all');
      if(!next.length){d.scope='custom';d.targets={};}
      else d.scope=next.includes('all')?'all':next;
      if(d.preset&&d.scope!=='custom'){
        for(const zone of this._zones)if(this._inSceneScope(zone,d.scope))d.targets[zone.key]??=this._sceneDefaults(zone);
      }
      this._sceneResult=null;this._render();
    },{bulk:false});
    return `<div class="field">${scope}
      <small>${this._html("Rooms")} · ${selected.filter(id=>id.startsWith('area:')).length} · ${this._html("Lights")} · ${targets.length}</small>
      ${overlaps.length?`<small>${this._html("Overlapping scenes")} (${overlaps.length}) · ${esc(overlaps.map(s=>s.name).join(', '))}</small>`:''}</div>`;
  },
  _sceneSelections(d){
    if(!d.scope||d.scope==='custom')return Object.keys(d.targets).map(k=>'light:'+k);
    return Array.isArray(d.scope)?d.scope:[d.scope];
  },
  _inSceneScope(z,scope){
    if(Array.isArray(scope))return scope.includes('light:'+z.key)||scope.includes('area:'+this._entry.entity_areas?.[z.key]);
    return scope==='custom'||scope==='all'||scope==='area:'+this._entry.entity_areas?.[z.key];
  },
  _gallery(){
    // Label, brightness, white fallback and optional accent color.
    return {
      cinema:[this._t("Cinema"),15,2200,'#6846a8'],reading:[this._t("Reading"),90,4000],
      relax:[this._t("Relax"),35,2700],dinner:[this._t("Dinner"),55,2700],
      night:[this._t("Night"),5,2000],cleaning:[this._t("Cleaning"),100,5000],
      work:[this._t("Work"),95,4500],gaming:[this._t("Gaming"),45,3500,'#367aff'],
      evening:[this._t("Evening"),40,2400],romantic:[this._t("Romantic"),20,2100,'#ff496a'],
      sunrise:[this._t("Sunrise"),65,2900,'#ff9147'],party:[this._t("Party"),80,4000,'#da42ff']
    };
  },
  _sceneDefaults(zone){
    const preset=Object.hasOwn(this._gallery(),this._sceneEdit.preset)?this._sceneEdit.preset:'';
    const [,brightness,kelvin,rgb]=this._gallery()[preset]||['',60,3000];
    const lights=zone.lights||[],outputs={};
    const attrs=id=>this._hass.states[id]?.attributes||{};
    const modes=id=>attrs(id).supported_color_modes||[];
    const white=lights.some(id=>modes(id).includes('color_temp'));
    const base={mode:white?'white':'on',brightness,kelvin,fade:1,outputs};
    if(!preset)return base;
    for(const id of lights){
      const role=zone.per_light?.[id]?.role||'';
      const accent=/accent|ambient|indirect|dekor|ambientní/i.test(role);
      const color=rgb&&modes(id).some(m=>['rgb','rgbw','rgbww','xy','hs'].includes(m));
      const dim=modes(id).some(m=>!['onoff','unknown'].includes(m));
      const temp=modes(id).includes('color_temp');
      const mode=color&&(!role||accent||!temp)?'rgb':temp?'white':'on';
      const k=Math.max(attrs(id).min_color_temp_kelvin||1800,Math.min(attrs(id).max_color_temp_kelvin||10000,kelvin));
      const level=accent&&['reading','work','cleaning'].includes(preset)?Math.round(brightness/2):brightness;
      if(mode!==base.mode||level!==brightness||k!==kelvin||!dim){
        outputs[id]={mode,brightness:dim?level:100,kelvin:k,fade:1,...(mode==='rgb'?{rgb}:{})};
      }
    }
    return base;
  },
  _gallerySummary(d,scoped){
    if(!Object.hasOwn(this._gallery(),d.preset))return '';
    const rows=[];
    for(const z of scoped){
      const v=d.targets[z.key]||(d.scope!=='custom'?d.default:null);
      if(!v)continue;
      for(const id of z.lights?.length?z.lights:z.relay_outputs||[]){
        const row=v.outputs?.[id]||v,role=z.per_light?.[id]?.role;
        const modes=this._hass.states[id]?.attributes?.supported_color_modes||[];
        const level=modes.some(m=>!['onoff','unknown'].includes(m))?row.brightness+'%':this._t("On/off only");
        const value=row.mode==='rgb'?row.rgb:row.mode==='white'?row.kelvin+' K':row.mode==='on'?this._t('On'):row.mode;
        rows.push(`<li>${esc([this._entityName(id),role,level,value].filter(Boolean).join(' · '))}</li>`);
      }
    }
    return `<p class="hint">${this._html("Draft only. Color falls back to white or on/off. Check individual bulbs before saving.")}</p><ul>${rows.join('')}</ul>`;
  },
  _externalScenes(){
    return Object.entries(this._hass.states).filter(([id,s])=>id.startsWith('scene.')&&
      this._entityMeta?.[id]?.platform!=='lightlayer'&&!(s.attributes?.controller_id&&s.attributes?.scene_id));
  },
  _sceneStars(){
    const key='ll.sceneStars.'+this._entryId+'.'+(this._hass.user?.id||'');
    try{
      const data=JSON.parse(localStorage.getItem(key)||'[]');
      return {key,ids:new Set(Array.isArray(data)?data:[])};
    }catch{return {key,ids:new Set(this._sessionStars?.get(key)||[])};}
  },
  _sceneBrowser(button){
    const scenes=this._externalScenes();
    if(!scenes.length)return '';
    const {ids}=this._sceneStars();
    scenes.sort(([a],[b])=>Number(ids.has(b))-Number(ids.has(a))||this._entityName(a).localeCompare(this._entityName(b)));
    return `<details id="external-scenes" ${this._browseScenes?'open':''}><summary>${this._html("Scenes in Home Assistant")} · ${scenes.length}</summary>
      <p class="hint">${this._html("Direct activation uses the entire HA scene outside LightLayer priority rules. A copy includes only known managed outputs and follows LightLayer priorities. Favorites stay in this browser.")}</p>
      ${scenes.map(([id,state])=>`<div class="row"><div class="grow">${esc(this._entityName(id))}<div class="meta">${esc(id)}</div></div>
        <div class="inline">${button('star',ids.has(id)?this._t("★ Favorite"):this._t("☆ Favorite"),id)}
        ${button('copy-ha',this._t("Editable copy"),id)}
        ${state.state==='unavailable'?this._html("Unavailable"):button('activate-ha',this._t("Activate in HA"),id)}</div></div>`).join('')}</details>`;
  },
  async _externalSceneAction(op,id){
    const entry=this._entryId,state=this._externalScenes().find(([key])=>key===id)?.[1];
    if(!state)return;
    this._browseScenes=true;
    if(op==='star'){
      const {key,ids}=this._sceneStars();
      if(ids.has(id))ids.delete(id);else ids.add(id);
      try{localStorage.setItem(key,JSON.stringify([...ids]));}
      catch{(this._sessionStars??=new Map()).set(key,[...ids]);}
      return;
    }
    if(op==='activate-ha'){
      if(state.state!=='unavailable'&&window.confirm(this._t("Activate the entire HA scene outside LightLayer priorities?")+' '+this._entityName(id)))
        await this._hass.callService('scene','turn_on',{entity_id:id});
      return;
    }
    const a=state.attributes||{};
    let values=a.entities;
    if(!values&&/^[a-zA-Z0-9_-]+$/.test(String(a.id||''))&&this._hass.callApi){
      try{values=(await this._hass.callApi('GET','config/scene/config/'+a.id)).entities;}catch{/* External integrations may only expose activation. */}
    }
    if(entry!==this._entryId)return;
    const draft={name:this._entityName(id).slice(0,60),scope:'custom',targets:{},duration_mode:'hold',
      finish:'restore',seconds:900,source:'',match:'on',on_start:'',on_end:''};
    const states={};
    for(const [key,value] of Object.entries(values||{})){
      const mode=typeof value==='string'?value:value?.state;
      if(!['on','off'].includes(mode))continue;
      const attrs=typeof value==='object'?{...value,...value.attributes}:{};
      if(attrs.color_temp_kelvin)attrs.color_mode='color_temp';
      if(!attrs.brightness&&attrs.brightness_pct)attrs.brightness=Math.round(attrs.brightness_pct*2.55);
      states[key]={state:mode,attributes:attrs};
    }
    for(const zone of this._zones){
      const ids=zone.lights?.length?zone.lights:zone.relay_outputs||[];
      if(!ids.some(key=>states[key]))continue;
      if(!zone.lights?.length&&ids.some(key=>states[key]?.state!==states[ids[0]]?.state))continue;
      draft.targets[zone.key]={mode:'keep',brightness:100,kelvin:3000,fade:1,outputs:{}};
    }
    if(!Object.keys(draft.targets).length)throw new Error(this._t("No readable values for managed outputs. Activate the scene in HA, then capture the selected lights in a new scene."));
    this._sceneCapture(draft,states);
    this._sceneEdit=draft;
    this._message=this._t("Review the copy. Only exposed on/off, brightness, white temperature, RGB and effects can be copied. Missing outputs are left unchanged.");
  },
  _sceneCapture(d,states=this._hass.states,selected=null){
    d.preset='';
    for(const z of this._zones){
      if((selected&&z.key!==selected)||!this._inSceneScope(z,d.scope))continue;
      if(d.scope!=='custom')d.targets[z.key]??={...d.default,outputs:{}};
      const v=d.targets[z.key];
      if(!v)continue;
      for(const id of z.lights?.length?z.lights:z.relay_outputs||[]){
        const s=states[id],a=s?.attributes||{};
        const value={captured:true,mode:s?.state==='off'?'off':s?.state==='on'?'on':'keep',fade:1,
          brightness:Math.max(1,Math.min(100,Math.round((Number(a.brightness)||255)*100/255))),kelvin:Math.max(1800,Math.min(10000,Math.round(Number(a.color_temp_kelvin)||3000)))};
        if(value.mode==='on'){
          if(a.effect&&(a.effect_list||this._hass.states[id]?.attributes?.effect_list)?.includes(a.effect))Object.assign(value,{mode:'effect',effect:a.effect});
          else if(a.color_mode==='color_temp'&&a.color_temp_kelvin)value.mode='white';
          else if(Array.isArray(a.rgb_color)&&a.rgb_color.length===3&&a.rgb_color.every(c=>Number.isInteger(c)&&c>=0&&c<=255))Object.assign(value,{mode:'rgb',rgb:'#'+a.rgb_color.map(c=>c.toString(16).padStart(2,'0')).join('')});
        }
        if(z.lights?.length)v.outputs[id]=value;
        else Object.assign(v,value);
      }
    }
  },
  _pauseDuration(){
    const dialog=document.createElement('dialog');
    dialog.className='ll-point-editor';
    dialog.innerHTML=`<form method="dialog"><h2>${this._html("Pause occupancy")}</h2>
      <select class="field" aria-label="${this._html("Pause occupancy")}">
      ${[5,15,30,60].map(m=>`<option value="${m}" ${m===30?'selected':''}>${m} min</option>`).join('')}
      <option value="custom">${this._html("Custom minutes")}</option>
      <option value="-1">${this._html("Until the next switch-on")}</option></select>
      <label hidden>${this._html("Custom minutes")}<input type="number" disabled required min="1" max="1440" value="30"></label>
      <div class="inline"><button type="button" class="btn">${this._html("Cancel")}</button>
      <button type="submit" class="btn primary" value="ok">${this._html("Pause")}</button></div></form>`;
    const select=dialog.querySelector('select'),input=dialog.querySelector('input');
    select.onchange=()=>{input.disabled=input.parentElement.hidden=select.value!=='custom';};
    dialog.querySelector('button').onclick=()=>dialog.close();
    this.shadowRoot.append(dialog);
    return new Promise(resolve=>{
      dialog.onclose=()=>{
        resolve(dialog.returnValue==='ok'?Number(input.disabled?select.value:input.value):null);
        dialog.remove();
      };
      dialog.showModal();
    });
  },
  _editSceneField(x,d){
    const key=x.dataset.planField,z=x.closest('[data-plan-zone]')?.dataset.planZone,id=x.closest('[data-plan-bulb]')?.dataset.planBulb;
    const zone=this._zones.find(a=>a.key===z),v=d.targets[z];
    if(x.hasAttribute('data-plan-target')){
      if(x.checked)d.targets[z]=d.scope==='custom'||d.preset?this._sceneDefaults(zone):{...d.default,outputs:{}};
      else delete d.targets[z];
    }else if(x.hasAttribute('data-plan-override')){
      if(x.checked){const {outputs,...base}=v;v.outputs[id]={...base};}
      else delete v.outputs[id];
    }else if(key){
      const row=x.closest('[data-plan-default]')?d.default:id?v.outputs[id]:v||d;
      if(row!==d)delete row.captured;
      row[key]=x.type==='checkbox'?x.checked:x.type==='number'?x.valueAsNumber:x.value.trim();
      if(key==='mode'&&row.mode==='rgb')row.rgb??='#7852cc';
      if(key==='preset'&&d.preset){
        if(d.scope!=='custom')d.default=this._sceneDefaults({lights:this._zones.filter(a=>this._inSceneScope(a,d.scope)).flatMap(a=>a.lights||[])});
        for(const a of this._zones)if((d.targets[a.key]||d.scope!=='custom')&&this._inSceneScope(a,d.scope))d.targets[a.key]=this._sceneDefaults(a);
      }
      if(key==='source'&&d.source&&d.duration_mode==='once')d.duration_mode='hold';
      if(key==='duration_mode'&&d.duration_mode==='once'){d.source='';d.expose_switch=false;}
    }else return;
    this._sceneResult=null;
    this.shadowRoot.querySelector('[data-scene-result]')?.remove();
    if(!key||['scope','mode','duration_mode','preset','source'].includes(key))this._render();
  },
  _patchPreview(node,html){
    // Compare the source, since the browser normalizes markup when reading innerHTML.
    if(node._llPreview===html)return;
    node.innerHTML=html;
    node._llPreview=html;
  },
  _syncSaveBar(){
    const root=this.shadowRoot,save=root.querySelector('[data-action="save-zone"]');
    if(!save)return;
    save.disabled=(!this._dirty&&!this._previewReady())||this._busy;
    const discard=root.querySelector('.bar [data-action="discard"]');
    if(discard)discard.disabled=!this._dirty||this._busy;
    const status=root.querySelector('.bar .small');
    if(status)status.textContent=this._lightSaveText();
    const check=root.querySelector('[data-action="guided-profiles"]');
    if(check)check.disabled=!!this._dirty;
  },
  _deviceEditButton(key,title){
    return `<button type="button" class="btn" data-edit-device="${key}" aria-haspopup="dialog" aria-label="${this._html("Edit")} ${esc(title)}">${this._html("Edit")}</button>`;
  },
  _deviceDialogStart(key,title){
    return `<dialog class="import-dialog device-editor" data-device-dialog="${key}" aria-label="${esc(title)}">
      <div class="import-header"><h2>${esc(title)}</h2><p class="hint">${this._html("Changes stay in the draft until you save the light.")}</p></div>
      <div class="import-body">`;
  },
  _deviceDialogEnd(){
    return `</div><div class="import-footer">
      <button type="button" class="btn" data-cancel-device>${this._html("Cancel")}</button>
      <button type="button" class="btn primary" data-apply-device>${this._html("Apply to draft")}</button>
    </div></dialog>`;
  },
  _sourceSelector(source,index){
    if(!['mqtt_device','z2m_action'].includes(source.kind))return '';
    return `<label class="small">${this._html("Input source")}<select data-input-source="${index}" disabled>
      <option value="auto">${this._html("Automatic")}</option>
      <option value="z2m_action">Zigbee2MQTT Action</option>
      <option value="mqtt_device">Home Assistant MQTT Device</option>
    </select></label><div class="meta" data-source-detail></div>`;
  },
  _directActions(info,items){
    const profile=info?.converter_device,topic=info?.mqtt_topic;
    return topic?.startsWith('zigbee2mqtt/')&&!/[+#]/.test(topic)&&!topic.includes('/bridge/')&&!topic.endsWith('/set')&&
      profile?.action_enum&&items.every(s=>/^[A-Za-z0-9_-]{1,48}$/.test(s.subtype)&&profile.actions?.includes(s.subtype));
  },
  _automaticLearned(sources){
    const info=this._deviceInfo;
    if(!info?.mqtt_topic||info.id!==this._deviceId||!sources.every(s=>s.kind==='mqtt_device'&&s.device_id===info.id))return sources;
    if([this._draft,...this._zones].some(z=>z?.sources?.some(s=>this._inventoryOwns(info,s))))return sources;
    return this._automaticPreset(info,sources);
  },
  _automaticPreset(info,primary){
    if(!info.mqtt_topic||info.aqara_t2||this._devices.some(d=>d.id!==info.id&&d.mqtt_topic===info.mqtt_topic))return primary;
    const complete=[...primary,...this._knownControlBindings(primary,info,[])];
    const direct=this._directActions(info,complete);
    return primary.map(({device_id,...s})=>direct?
      {...s,kind:'z2m_action',topic:info.mqtt_topic,auto_source:true}:
      {...s,device_id,auto_source:true});
  },
  async _bindInputSource(dialog,state){
    const select=dialog.querySelector('[data-input-source]');
    if(!select)return;
    const draft=this._draft,first=draft.sources[Number(select.dataset.inputSource)],key=this._inputGroupKey(first);
    const items=draft.sources.filter(s=>this._inputGroupKey(s)===key),id=this._controlDeviceId(first);
    const detail=dialog.querySelector('[data-source-detail]');
    select.value=first.auto_source?'auto':first.kind;
    const label=()=>select.querySelector('option[value="'+first.kind+'"]').textContent;
    detail.textContent=label();
    try{
      if(!id)throw Error();
      const info=await (state.deviceInfo??=this._ws('device_info',{device_id:id}));
      if(this._deviceEdit!==state||draft!==this._draft||!dialog.open)return;
      if(info?.id!==id||!info.mqtt_topic||!this._inventoryOwns(info,first))throw Error();
      // Initial panel data only resolves topics already saved in a light.
      // Keep the verified association available when reopening an unsaved draft.
      const device=this._devices.find(d=>d.id===id);
      if(device&&!device.mqtt_topic)device.mqtt_topic=info.mqtt_topic;
      const other=first.kind==='mqtt_device'?'z2m_action':'mqtt_device';
      const next=items.map(s=>{
        const {device_id,topic,...rest}=s;
        return other==='mqtt_device'?{...rest,kind:other,device_id:id}:{...rest,kind:other,topic:info.mqtt_topic};
      });
      const target=this._inputGroupKey(next[0]);
      const supported=other==='z2m_action'?this._directActions(info,items):
        items.every(s=>info.sources?.some(x=>x.kind===other&&x.device_id===id&&x.subtype===s.subtype));
      const complete=supported&&!draft.sources.some(s=>this._inputGroupKey(s)===target)&&
        !this._devices.some(d=>d.id!==id&&d.mqtt_topic===info.mqtt_topic);
      select.querySelector('option[value="'+other+'"]').disabled=!complete;
      select.disabled=!!(this._busy||this._learning);
      detail.textContent=label()+' · '+(complete?this._t("Automatic prefers Zigbee2MQTT Action."):this._t("No separate alternative covers all linked gestures."));
      select.onchange=()=>{
        const auto=select.value==='auto';
        const change=auto?complete&&other==='z2m_action':select.value===other;
        if(change&&!complete)return;
        if(change){
          const ids=new Map(items.map((s,i)=>[this._sourceId(s),this._sourceId(next[i])]));
          draft.sources=draft.sources.map(s=>ids.has(this._sourceId(s))?next[items.indexOf(s)]:s);
          for(const {trigger,action} of draft.rules||[]){
            if(trigger?.type==='input'&&ids.has(trigger.source))trigger.source=ids.get(trigger.source);
            if(ids.has(action?.release_source))action.release_source=ids.get(action.release_source);
          }
          for(const link of draft.recipe_links||[])if(link.group===key){
            link.group=target;
            for(const row of link.baseline)row[0]=ids.get(row[0])||row[0];
            link.baseline.sort((a,b)=>a[0]<b[0]?-1:a[0]>b[0]?1:0);
          }
        }
        for(const s of change?next:items)s.auto_source=auto;
        this._dirty=true;
        this._render();
      };
    }catch{
      detail.textContent=label()+' · '+this._t("No verified Zigbee2MQTT device mapping.");
    }
  },
  _bindDeviceEditors(){
    const root=this.shadowRoot;
    const saved=this._deviceEdit;
    this._deviceEdit=null;
    for(const button of root.querySelectorAll('[data-edit-device]')){
      const key=button.dataset.editDevice;
      const dialog=button.closest('[data-device-row]').querySelector('dialog');
      const body=dialog.querySelector('.import-body');
      const show=state=>{
        this._deviceEdit=state;
        dialog.showModal();
        this._bindInputSource(dialog,state);
        body.scrollTop=state.scroll;
        body.onscroll=()=>state.scroll=body.scrollTop;
      };
      button.onclick=()=>show({key,draft:this._draft,before:this._clone(this._draft),dirty:this._dirty,scroll:0});
      const finish=cancel=>{
        const state=this._deviceEdit;
        this._deviceEdit=null;
        dialog.close();
        if(cancel){
          this._draft=state.before;
          this._dirty=state.dirty;
          this._render();
        }
        root.querySelector('[data-edit-device="'+key+'"]')?.focus({preventScroll:true});
      };
      dialog.oncancel=e=>{e.preventDefault();finish(true);};
      dialog.querySelector('[data-cancel-device]').onclick=()=>finish(true);
      dialog.querySelector('[data-apply-device]').onclick=()=>finish(false);
      // Commands that navigate to a different editor keep the current draft.
      dialog.addEventListener('click',e=>{
        const command=e.target.closest('[data-action],[data-scroll]');
        if(command&&!['reset-capabilities','reset-light-tuning'].includes(command.dataset.action))finish(false);
      },true);
      if(saved?.draft===this._draft&&saved?.key===key)show(saved);
    }
  },
  _bindPanelNavigation(restoreFocus){
    this._bindDeviceEditors();
    const nav=this.shadowRoot.getElementById('settings-nav');
    if(!nav)return;
    const side=nav.closest('.sidebar');
    if(restoreFocus)side.querySelector('[aria-current=page]')?.focus({preventScroll:true});
    nav.ontoggle=()=>{
      if(side.scrollWidth<=side.clientWidth||!nav.isConnected)return;
      const link=nav.open?nav.querySelector('.active')||nav.querySelector('button'):nav.querySelector('summary');
      link?.scrollIntoView({block:'nearest',inline:'nearest'});
    };
  },
  _rankedScenes(){
    return (this._entry.room_scenes||[]).filter(s=>s.targets).sort((a,b)=>(b.priority??50)-(a.priority??50));
  },
  _sceneOrderView(){
    const {items}=this._sceneOrder, owners=new Map(), saved=this._rankedScenes();
    const tied=saved.some((s,i)=>i&&(s.priority??50)===(saved[i-1].priority??50));
    const rows=items.map((s,i)=>{
      const lights=[];
      for(const z of this._zones){
        if(z.management_enabled===false||!this._inSceneScope(z,s.scope||'custom'))continue;
        const row=s.targets[z.key]||(s.scope&&s.scope!=='custom'?s.default:null);
        if(!row||!(z.lights?.length?z.lights.some(id=>(row.outputs?.[id]||row).mode!=='keep'):z.relay_outputs?.length&&row.mode!=='keep'))continue;
        const owner=owners.get(z.key);
        if(!owner)owners.set(z.key,s.name);
        lights.push(`<span class="${owner?'yielded':'owned'}">${owner?'':'✓ '}${esc(z.name)}${owner?' → '+esc(owner):''}</span>`);
      }
      return `<li data-rank="${i}">
        <button class="btn" data-grip aria-label="${this._html("Move scene")} ${esc(s.name)}" aria-keyshortcuts="ArrowUp ArrowDown">⠿</button>
        <strong>${esc(s.name)}</strong>
        <button class="btn" data-step="-1" aria-label="${this._html("Move up")} ${esc(s.name)}" ${i?'':'disabled'}>↑</button>
        <button class="btn" data-step="1" aria-label="${this._html("Move down")} ${esc(s.name)}" ${i===items.length-1?'disabled':''}>↓</button>
        <div>${lights.join('')||this._html("No matching lights")}</div></li>`;
    });
    return `<section class="card" data-room-scenes data-order>
      <h1>${this._html("Scene order")}</h1>
      <p>${this._html("Drag scenes or use the arrows. The first matching scene controls each light.")}</p>
      <p class="hint">${this._html("Preview with all scenes active and no overrides. ✓ marks controlled lights. Arrows point to the scene that takes over.")}</p>
      ${tied?`<p>${this._html("Some scenes share a priority. Save this order to resolve ties.")}</p>`:''}
      <ol aria-live="polite">${rows.join('')}</ol>
      <p class="hint">${this._html("Saving can change active lights and trigger linked automations.")}</p>
      <div class="inline"><button class="btn primary" data-save-order ${!tied&&items.every((s,i)=>s.id===saved[i]?.id)?'disabled':''}>${this._html("Save order")}</button>
      <button class="btn" data-cancel-order>${this._html("Cancel")}</button></div></section>`;
  },
  _bindRankMoves(rows,move){
    rows.forEach((row,i)=>{
      for(const b of row.querySelectorAll('[data-step]'))b.onclick=()=>move(i,i+Number(b.dataset.step));
      const grip=row.querySelector('[data-grip]');
      grip.onkeydown=e=>{
        if(['ArrowUp','ArrowDown'].includes(e.key)){
          e.preventDefault();move(i,i+(e.key==='ArrowUp'?-1:1));
        }
      };
      grip.onpointerdown=e=>{
        if(!e.isPrimary||e.button!==0||this._busy)return;
        grip.setPointerCapture(e.pointerId);
        const list=row.parentElement;
        let to=i,frame,y;
        const clear=()=>{
          cancelAnimationFrame(frame);
          delete rows[to].dataset.drop;
          row.classList.remove('dragging');
          grip.onpointermove=grip.onpointerup=grip.onlostpointercapture=null;
        };
        grip.onlostpointercapture=clear;
        row.classList.add('dragging');
        const locate=()=>{
          if(!row.isConnected)return clear();
          delete rows[to].dataset.drop;
          const box=list.getBoundingClientRect();
          const speed=y<box.top+24?-8:y>box.bottom-24?8:0;
          const before=list.scrollTop;
          if(speed)list.scrollTop+=speed;
          to=rows.findIndex(r=>y<r.getBoundingClientRect().bottom);
          if(to<0)to=rows.length-1;
          if(to!==i)rows[to].dataset.drop=to<i?'before':'after';
          if(before!==list.scrollTop)frame=requestAnimationFrame(locate);
        };
        grip.onpointermove=ev=>{
          if(ev.pointerId!==e.pointerId)return;
          y=ev.clientY;
          cancelAnimationFrame(frame);
          locate();
        };
        grip.onpointerup=ev=>{if(ev.pointerId===e.pointerId){clear();move(i,to);}};
      };
    });
  },
  _bindSceneOrder(root){
    const order=this._sceneOrder,entry=this._entry,rows=[...root.querySelectorAll('[data-rank]')];
    const move=(from,to)=>{
      if(this._busy||from===to||!rows[to])return;
      order.items.splice(to,0,order.items.splice(from,1)[0]);
      this._render();
      this.shadowRoot.querySelector(`[data-rank="${to}"] [data-grip]`)?.focus();
    };
    this._bindRankMoves(rows,move);
    root.querySelector('[data-cancel-order]').onclick=()=>{if(!this._busy){this._sceneOrder=null;this._render();}};
    root.querySelector('[data-save-order]').onclick=async()=>{
      if(this._busy)return;
      this._busy=true;this._error='';
      try{
        const result=await this._ws('room_scene',{entry_id:entry.id,version:order.version,operation:'reorder',order:order.items.map(s=>s.id)});
        Object.assign(entry,result);
        if(this._sceneOrder===order)this._sceneOrder=null;
      }catch(e){this._error=String(e.message||e);}
      finally{this._busy=false;this._render();}
    };
  },
  _roomScenes(){
    if(!this._entry||!this._zones.length)return `<div class="card"><h1>${this._html("Scenes")}</h1><p>${this._html("Add a light before creating a scene.")}</p><button class="btn" data-global="lights">${this._html("Lights")}</button></div>`;
    const rooms=new Map(),roles=new Set(),all=this._entry.room_scenes||[],scenes=all.filter(s=>!s.targets);
    for(const z of this._zones){
      const id=this._entry.entity_areas?.[z.key];
      rooms.set(id?'area:'+id:'zone:'+z.key,id?this._areas.find(a=>a.id===id)?.name||id:z.name);
      Object.keys(z.output_roles||{}).forEach(r=>roles.add(r));
    }
    if(this._sceneController!==this._entryId){
      this._sceneController=this._entryId;this._sceneEdit=null;this._sceneResult=null;
      this._sceneOrder=null;
    }
    if(this._sceneOrder)return this._sceneOrderView();
    if(!rooms.has(this._sceneRoom))this._sceneRoom=rooms.keys().next().value;
    const room=this._sceneRoom,d=this._sceneEdit,res=this._sceneResult;
    Object.keys(d?.roles||{}).forEach(r=>roles.add(r));
    const numbers=(v,r='')=>['brightness','kelvin'].map(k=>`<label class="field">${k==='brightness'?this._html("Brightness (%)"):this._html("Temperature (K)")}<input type="number" data-scene-value="${k}" data-scene-role="${esc(r)}" min="${k==='brightness'?0:1800}" max="${k==='brightness'?100:10000}" value="${esc(v[k])}"></label>`).join('');
    const button=(op,label,id='')=>`<button class="btn${op==='targeted'||op==='save'?' primary':''}" data-scene-op="${op}" data-id="${esc(id)}" ${this._busy?'disabled':''}>${esc(label)}</button>`;
    return `<div class="page-title"><h1>${this._html("Scenes")}</h1></div><section class="card" data-room-scenes>
      ${!d?`<div class="inline">${button('targeted',this._t("New scene"))} ${all.filter(s=>s.targets).length>1?button('order',this._t("Scene order")):''}</div>
      <p class="hint">${this._html("New scenes start at the bottom of the list.")}</p>
      ${this._sceneBrowser(button)}
      ${this._rankedScenes().map(s=>`<div class="row scene-row" role="group" aria-label="${esc(s.name)}"><div class="grow"><b>${esc(s.name)}</b><div class="meta">${esc(this._sceneSelections(s).map(id=>id==='all'?this._t("Entire controller"):id.startsWith('area:')?this._areaName(id.slice(5))||id:this._zones.find(z=>z.key===id.slice(6))?.name||id).join(', '))}</div></div>
        <div class="inline">${button('preview',this._t("Preview"),s.id)}${button('apply',this._t("Apply"),s.id)}
        <span data-scene-running="${esc(s.id)}" hidden><b></b> ${button('stop',this._t("Stop"),s.id)}</span>
        ${button('edit',this._t("Edit"),s.id)}</div></div>`).join('')}`:''}
      ${!d?.targets?`<h2>${this._html("Room presets")}</h2>
      <p class="hint">${this._html("Choose a room to preview or apply a scene. A star runs a favorite in this room.")}</p>
      <label class="field">${this._html("Room")}<select data-scene-room>${[...rooms].map(([id,name])=>`<option value="${esc(id)}" ${room===id?'selected':''}>${esc(name)}</option>`).join('')}</select></label>
`:''}
      ${d?`${d.targets?this._sceneEditor(d,button):`<label class="field">${this._html("Name")}<input data-scene-name maxlength="60" value="${esc(d.name)}"></label>
      <p class="hint">${this._html("Default for all bulbs. Set brightness to 0 for OFF. Role values override these defaults.")}</p>
      <div class="grid">${numbers(d)}</div>
      ${roles.size?this._multi('roles',this._t("Output roles"),[...roles].map(r=>[r,r]),Object.keys(d.roles),values=>{
        d.roles=Object.fromEntries(values.map(r=>[r,d.roles[r]||{brightness:d.brightness,kelvin:d.kelvin}]));
        this._sceneResult=null;this._render();
      }):''}
      ${[...roles].filter(r=>d.roles[r]).map(r=>`<strong>${esc(r)}</strong><div class="grid">${numbers(d.roles[r],r)}</div>`).join('')}
      <label class="zone-check"><input type="checkbox" data-scene-favorite ${d.favorites.includes(room)?'checked':''}>${this._html("Favorite in this room")}</label>
`}
      <div class="inline">${button('preview',this._t("Preview"))}${button('save',this._t("Save"))}${button('cancel',this._t("Cancel"))}${d.id?button('delete',this._t("Delete")):''}</div>`:
      `<div class="inline">${scenes.filter(s=>s.favorites.includes(room)).map(s=>button('apply','★ '+s.name,s.id)).join('')}${button('new',this._t("New room preset"))}</div>
      ${scenes.map(s=>`<div class="inline"><b>${esc(s.name)}</b>${button('preview',this._t("Preview"),s.id)}${button('apply',this._t("Apply"),s.id)}${button('edit',this._t("Edit"),s.id)}${button('convert',this._t("New scene"),s.id)}</div>`).join('')}` }
      ${res?.conflicts?`<dialog aria-labelledby="scene-warning-title" data-scene-warning style="max-width:min(440px,84vw);color:var(--primary-text-color);background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:14px">
        <b id="scene-warning-title">${esc(all.find(s=>s.id===res.scene_id)?.name)} · ${this._html("Blocked by a higher priority scene")}</b>
        ${Object.values(res.conflicts).map(c=>`<p>${esc(c.light)} → ${esc(c.scene)} ${c.override?this._html("Temporary override"):''}</p>`).join('')}
        <p>${this._html("Override only for this run. Saved priorities will not change.")}</p>
        <div class="inline">${button('dismiss',this._t("Cancel"))}
        ${res.available?button('available',this._t("Apply to available lights"),res.scene_id):''}
        ${button('override',this._t("Override temporarily"),res.scene_id)}</div></dialog>`:''}
      ${res&&!res.conflicts?`<div data-scene-result>
      ${Object.values(res.blocked_by||{}).map(c=>`<p>${esc(c.light)} → ${esc(c.scene)}</p>`).join('')}<p>${this._html("Output plan · unsupported values appear as —")}</p>
      ${res.rows.map(x=>`<p>${esc(x.entity)} · ${esc(x.role||'')} · ${!x.available?this._html("Unavailable"):x.brightness===0?'OFF':(x.brightness??'—')+' % / '+(x.kelvin??'—')+' K'} ${esc(x.rgb?.join(', ')||x.effect||'')} ${x.fade!=null?esc(x.fade)+' s':''}</p>`).join('')}
      <p>${this._html("Missing roles")} · ${esc(res.missing.join(', ')||'—')}</p><p>${this._html("Skipped")} · ${esc(res.skipped.join(', ')||'—')}</p></div>`:''}</section>`;
  },
  _sceneStatus(){
    if(this._mode!=='scenes')return;
    const info=Object.values(this._hass.states).find(s=>s.attributes?.controller_id===this._entryId&&Object.hasOwn(s.attributes,'active_scene_id'))?.attributes;
    for(const item of this.shadowRoot.querySelectorAll('[data-scene-running]')){
      const id=item.dataset.sceneRunning,waiting=info?.waiting_scene_ids?.includes(id);
      item.hidden=!waiting&&!info?.active_scene_ids?.includes(id)&&info?.active_scene_id!==id;
      const title=waiting?this._t("Waiting for priority"):info?.override_scene_ids?.includes(id)?this._t("Temporary override"):this._t("Active");
      if(item.querySelector('b').textContent!==title)item.querySelector('b').textContent=title;
    }
  },
  _bindRoomScenes(){
    const root=this.shadowRoot.querySelector('[data-room-scenes]');if(!root)return;
    if(root.hasAttribute('data-order'))return this._bindSceneOrder(root);
    this._sceneStatus();
    const warning=root.querySelector('[data-scene-warning]');
    if(warning){
      warning.oncancel=()=>{this._sceneResult=null;};
      warning.showModal();
    }
    const d=this._sceneEdit;
    root.oninput=e=>{
      const x=e.target,k=x.dataset.sceneValue,r=x.dataset.sceneRole;
      if(d?.targets&&x.hasAttribute('data-plan-field')&&x.tagName==='INPUT'&&x.dataset.planField!=='source')this._editSceneField(x,d);
      if(k)(r?d.roles[r]:d)[k]=x.value===''?null:Number(x.value);
      if(x.hasAttribute('data-scene-name'))d.name=x.value;
      if(k||x.hasAttribute('data-scene-name')){this._sceneResult=null;root.querySelector('[data-scene-result]')?.remove();}
    };
    root.onchange=e=>{
      const x=e.target;
      if(d?.targets&&!x.hasAttribute('data-scene-name'))return this._editSceneField(x,d);
      if(x.hasAttribute('data-scene-room'))this._sceneRoom=x.value;
      else if(x.hasAttribute('data-scene-favorite'))d.favorites=x.checked?[...d.favorites,this._sceneRoom]:d.favorites.filter(a=>a!==this._sceneRoom);
      else return;
      this._sceneResult=null;this._render();
    };
    for(const b of root.querySelectorAll('[data-scene-op]'))b.onclick=async()=>{
      if(this._busy)return;
      const op=b.dataset.sceneOp,id=b.dataset.id,entry=this._entry,scene=entry.room_scenes?.find(s=>s.id===id);
      const conflict=['available','override'].includes(op)?{operation:'apply',conflict_choice:op,blockers:Object.keys(this._sceneResult?.conflicts||{})}:{};
      this._sceneResult=null;this._message='';this._error='';
      if(['star','activate-ha','copy-ha'].includes(op)){
        this._busy=true;
        try{await this._externalSceneAction(op,id);}
        catch(error){this._error=String(error.message||error);}
        finally{this._busy=false;this._render();}
        return;
      }
      if(op==='capture-one'){this._sceneCapture(d,this._hass.states,id);this._render();return;}
      if(op==='dismiss'){this._render();return;}
      if(op==='order'){
        this._sceneOrder={version:entry.scene_version||'',items:this._rankedScenes()};
        this._render();return;
      }
      if(op==='targeted'||op==='convert'){
        this._sceneEdit={name:'',targets:{},duration_mode:'hold',finish:'restore',seconds:900,source:'',match:'on',on_start:'',on_end:''};
        if(op==='convert'){
          const row=v=>({mode:v.brightness?'white':'off',brightness:v.brightness||100,kelvin:v.kelvin,fade:1});
          for(const z of this._zones){
            const area=entry.entity_areas?.[z.key];
            if((area?'area:'+area:'zone:'+z.key)!==this._sceneRoom)continue;
            const outputs={};
            for(const id of z.lights||[]){
              const role=z.per_light?.[id]?.role;
              if(role&&scene.roles[role])outputs[id]=row(scene.roles[role]);
            }
            this._sceneEdit.targets[z.key]={...row(scene),outputs};
          }
        }
      }
      else if(op==='capture')this._sceneCapture(d);
      else if(op==='new')this._sceneEdit={name:'',brightness:60,kelvin:3000,roles:{},favorites:[]};
      else if(op==='edit')this._sceneEdit=this._clone(scene);
      else if(op==='cancel')this._sceneEdit=null;
      else{
        if(op==='delete'&&!window.confirm(this._t("Delete this LightLayer scene?")))return;
        this._busy=true;
        try{
          const result=await this._ws('room_scene',{entry_id:entry.id,version:entry.scene_version||'',operation:op,scene_id:id||d?.id||'',room:this._sceneRoom,scene:d||scene||{},...conflict});
          if(result.room_scenes){Object.assign(entry,result);this._sceneEdit=null;}
          else if(op!=='stop')this._sceneResult=result;
        }catch(e){this._error=String(e.message||e);}
        finally{this._busy=false;}
      }
      this._render();
    };
  },
  _externalModes(){
    const d=this._draft;
    return ['on','off','brightness','temperature'].map(k=>{
      const override=d['external_'+k];
      return !override||override==='inherit'?d.external_policy||'adopt':override;
    });
  },
  _externalOptions(){
    const d=this._draft,modes=this._externalModes();
    const available=SELECTS.external_policy.filter(([v])=>d.lights.length||v!=='enforce');
    const choices=available.map(([v,n])=>[v,this._t(n)]);
    const fields=[['on',this._t("External ON")],['off',this._t("External OFF")],['brightness',this._t("Brightness")],['temperature',this._t("White temperature")]];
    const overrides=fields.some(([k])=>d['external_'+k]&&d['external_'+k]!=='inherit');
    const status=overrides?this._t("Custom rules"):choices.find(([v])=>v===d.external_policy)?.[1];
    return `<details class="minor-details" id="external-policies"><summary>${this._html("External state changes")} · ${esc(status||choices[0][1])}</summary>
      ${this._field('external_policy',this._t("External state changes"),'select',{choices})}
      ${d.lights.length?`<p class="hint">${this._html("Follow accepts changes. Independent keeps the requested value and warns. Restore corrects a confirmed target after a delay and can turn bulbs back on.")}</p>
      <details class="minor-details" id="external-overrides" ${overrides?'open':''}><summary>${this._html("Rules for external changes")}</summary>
        <div class="grid">${fields.map(([k,n])=>this._field('external_'+k,n,'select',{choices:[['inherit',this._t("Use light default")],...choices]})).join('')}</div>
      </details>
      ${modes.includes('enforce')?`<div class="grid">
        ${this._field('external_limit',this._t("Suspend after conflicts"),'number',{min:2,max:50})}
        ${this._field('external_window',this._t("Conflict window (minutes)"),'number',{min:1,max:60})}</div>
        <p class="hint">${this._html("Corrections use the verification retry limit. RGB restoration is unavailable.")}</p>`:''}
      ${modes.some(m=>m!=='adopt')?this._field('external_notify',this._t("Notify in HA about persistent or repeated differences"),'check'):''}`:''}
    </details>`;
  },
  _outputFeedback(zones,readOnly=false){
    const rows=(zones||[]).flatMap(zone=>Object.entries(zone.output_feedback||{}).map(([id,f])=>{
      const duration=Number.isFinite(f.median_ms)?esc(f.median_ms)+' ms':'—';
      return `<div class="live-detail"><strong>${esc(zone.name)} · ${esc(id)}</strong>
        <div>${this._html("Median time to HA confirmation")} · ${duration} · ${this._html("Timed results")} ${esc(f.samples)}/${esc(f.sequences)}</div>
        <div class="hint">${this._html("Retries")} ${esc(f.retries)} · ${this._html("Failed")} ${esc(f.failed)} · ${this._html("Unavailable")} ${esc(f.unavailable)} · ${this._html("Cancelled")} ${esc(f.cancelled)} · ${this._html("Already matched")} ${esc(f.already_matched)} · ${this._html("Without timestamp")} ${esc(f.untimed)}</div></div>`;
    }));
    const outcomes={unavailable:this._t("Unavailable"),paused:this._t("Paused"),independent:this._t("Keep independent"),suspended:this._t("Corrections suspended"),resolved:this._t("Resolved"),correcting:this._t("Correcting"),unresolved:this._t("Unresolved"),superseded:this._t("Replaced by a newer command")};
    const labels={on:this._t("External ON"),off:this._t("External OFF"),brightness:this._t("Brightness"),temperature:this._t("White temperature")};
    for(const z of zones||[])for(const r of z.external_changes||[]){
      const unit=r.field==='brightness'?'%':r.field==='temperature'?' K':'';
      rows.push(`<div class="live-detail"><strong>${esc(z.name)} · ${esc(r.output)} · ${esc(labels[r.field])}</strong>
        <div>${this._html("Requested: {0} · reported: {1}",{0:esc(r.expected)+unit,1:esc(r.observed)+unit})} · ${esc(outcomes[r.outcome])}</div>
        <div class="hint">${esc(new Date(r.at).toLocaleString())} · ${r.source==='unknown'?this._html("Unknown source"):'HA '+esc(r.source)} · ${this._html("Corrections")} ${esc(r.attempts)} · ${this._html("Conflicts")} ${esc(r.count)} / ${esc(r.window)} min · ${r.available?'':this._html('Unavailable')} ${r.repeated?this._html("Repeated output conflicts"):''}</div>
        ${!readOnly&&r.active&&r.available&&this._hass?.user?.is_admin?['adopt',r.paused?'resume':'pause'].map(op=>`<button class="btn" type="button" data-action="external-control" data-operation="${op}" data-generation="${esc(r.generation)}" data-key="${esc(z.key)}" data-output="${esc(r.output)}">${op==='adopt'?this._html("Accept reported state"):op==='resume'?this._html("Resume corrections"):this._html("Pause until next command")}</button>`).join(''):''}</div>`);
    }
    return rows.length?`<details class="card" data-output-feedback><summary>${this._html("Output feedback")}</summary>
      <p class="hint">${this._html("Last 20 results per bulb since startup. Times include fades and retries. HA state reports cannot confirm physical brightness.")}</p>${rows.join('')}</details>`:'';
  },
  _haLink(id){
    if(!id)return '';
    return `<button type="button" class="quick-link" data-more-info="${esc(id)}" title="${this._html("Open HA entity details")}" style="overflow-wrap:anywhere;white-space:normal;text-align:left">${esc(id)} ↗</button>`;
  },
  _outputVisibility(){
    const d=this._draft,policy=this._visibilityPolicy(),rows=this._entry?.visibility_entities||[];
    const fallback=id=>policy.default==='zone'?(id.startsWith('light.')?d.hide_managed_lights:d.hide_managed_relays):policy.default==='hide';
    const label=hide=>hide?this._t("Hide in HA"):this._t("Leave visible in HA");
    const groups=[['light.',d.lights,this._t("Smart bulbs")],['switch.',d.relay_outputs,this._t("Relays")]].filter(([,ids])=>ids?.length);
    const defaults=groups.map(([prefix,,name])=>name+' · '+label(fallback(prefix))).join(' / ');
    return `<div data-visibility-summary><p><strong>${this._html("Default visibility")}</strong> · ${esc(defaults)}</p>
      ${groups.flatMap(([,ids])=>ids.map(id=>{
        const row=rows.find(x=>x.entity_id===id),meta=this._entityMeta?.[id];
        const override=policy.overrides?.[row?.registry_id||meta?.registry_id]||row?.override||'inherit';
        const hide=override==='inherit'?fallback(id):override==='hide';
        const status=hide&&row?.eligible===false?this._t("Cannot hide yet"):
          hide&&!row?this._t("Hide once the virtual light is available"):label(hide);
        return `<div class="meta">${this._haLink(id)} · ${esc(status)}${override!=='inherit'?' · '+this._html("Exception"):''}${!hide&&(row?.hidden_by||meta?.hidden_by)?' · '+this._html("Currently hidden in HA"):''}</div>`;
      })).join('')}</div>`;
  },
  _powerPolicy(){
    return `<div data-power-policy><b>${this._html("When turning on")}</b>
      <p class="hint">${this._html("If the supply relay is off, LightLayer turns it on and waits for the bulbs to reconnect. Restarting HA alone does not turn it on.")}</p>
      <b>${this._html("When turning off")}</b>
      ${this._field('keep_relay_power',this._t("Keep bulbs powered when switching lights OFF"),'check')}
      <p class="hint">${this._html("If unchecked, the relay switches off after the bulbs.")}</p></div>`;
  },
  _outputCapabilities(ids,profiles){
    const labels=this._bulbFeatures();
    const rows=ids.map(id=>profiles[id]||{});
    const result=[];
    if(ids.length>1){
      result.push(this._t("Supported outputs")+' · '+labels.map(([key,label])=>{
        const count=rows.filter(p=>p[key]===true).length;
        const unknown=rows.filter(p=>p[key]==null).length;
        return label+' '+count+'/'+ids.length+(unknown?' ('+this._t("Unknown")+' '+unknown+')':'');
      }).join(' · '));
    }
    ids.forEach((id,index)=>{
      const p=rows[index],parts=[];
      if(!p.available)parts.push(this._t("Unavailable"));
      const supported=labels.filter(([k])=>p[k]===true).map(([k,label])=>
        k==='brightness'&&p.brightness_source==='reported_value'?this._t("Dimming (observed brightness)"):label);
      const unknown=labels.filter(([k])=>p[k]==null).map(([,label])=>label);
      if(supported.length)parts.push(supported.join(', '));
      if(p.color_modes?.length)parts.push(p.color_modes.join(', ').toUpperCase());
      if(p.color_temperature&&(p.min_color_temp_kelvin||p.max_color_temp_kelvin))
        parts.push((p.min_color_temp_kelvin??'?')+'–'+(p.max_color_temp_kelvin??'?')+' K');
      if(unknown.length)parts.push(this._t("Unknown")+' · '+unknown.join(', '));
      result.push(id+' — '+parts.join(' · '));
    });
    return result.join('\n');
  },
  _actionTargets(rule,outputs,z){
    const targets=new Set();
    for(const action of [rule.action,...rule.extra_actions||[]]){
      if(!action)continue;
      if(['automation','script','scene'].includes(action.type)){
        const id=action[action.type+'_entity'];
        targets.add(id?this._entityPill(id):this._graphItem(this._t("No outputs")));
      }else if(action.type?.startsWith('relay_')){
        targets.add(action.relay_entity?this._entityPill(action.relay_entity):this._graphItem(this._t("No outputs")));
      }else if(['room_scene','set_home_mode','activate_behavior','cancel_behavior'].includes(action.type)){
        targets.add(this._graphItem(this._linkedDestination(action,z)));
      }else targets.add(outputs);
    }
    return [...targets].join('');
  },
  _switchSupport(source){
    const labels={single:this._t("Single press"),double:this._t("Native double press"),triple:this._t("Triple press"),hold:this._t("Long press"),release:this._t("Release"),rotate:this._t("Wheel rotation")};
    const profile=this._controlProfile(source);
    const known=Object.keys(labels).filter(k=>['advertised','detected'].includes(this._capabilityStatus(source,k,profile)));
    return this._html("Switch capabilities")+' · '+esc(known.map(k=>labels[k]).join(', ')||this._t(profile?"Not detected":"Not tested"));
  },
  _bulbFeatures(){
    return [
      ['on_off',this._t("On/off")],['brightness',this._t("Dimming")],
      ['color_temperature',this._t("White temperature")],['rgb_color',this._t("Color")],
      ['white_channel',this._t("White channel")],['effects',this._t("Effects")],
      ['native_transition',this._t("Native transitions")]
    ];
  },
  _capabilityLine(c){
    const options=this._bulbFeatures();
    const names=options.filter(([key])=>c[key]===true).map(([,label])=>label);
    if(!c.available)names.unshift(this._t("Unavailable"));
    if(c.color_temperature===false)names.push(this._t("No adjustable white temperature"));
    if(c.color_temperature==null||c.brightness==null)names.push(this._t("Some capabilities are unknown"));
    return names.join(' · ');
  },
  _schemeLine(z,id,c,settings){
    const t=z.per_light?.[id]||{};
    const dim=t.cap_brightness??c?.brightness,temp=t.cap_temperature??c?.color_temperature;
    const result=(label,value)=>label+' — '+(!c?.available?this._t("Unavailable"):value==null?this._t("Unknown"):value?this._t("Applied"):this._t("Unsupported"));
    const white=settings.set_color_temperature??z.set_color_temperature??true;
    const info=[this._entityName(id)+' ('+id+')',result(this._t("Dimming"),dim),
      white?result(this._t("White temperature"),temp):this._t("White temperature")+' — '+this._t("Disabled")];
    const duration=t.fade_in>=0?t.fade_in:(settings.fade_in??z.fade_in);
    const strategy=t.fade_strategy&&t.fade_strategy!=='auto'?t.fade_strategy:settings.fade_strategy??z.fade_strategy;
    const support=strategy==='software'?dim:t.cap_transition??c?.native_transition;
    const fade=duration>0&&strategy!=='instant';
    if(fade)info.push(result(this._t("Fade IN")+' '+duration+' s',support));
    return {text:info.join(' · '),limited:!c?.available||!dim||(white&&!temp)||(fade&&!support)};
  },
  _showSchemeSupport(box,lines){
    if(!box)return;
    const text=lines.map(row=>row.text).join('\n');
    box.hidden=!text;
    const summary=box.querySelector('summary');
    summary.title=text;
    summary.textContent=(lines.some(row=>row.limited)?'⚠ ':'')+this._t("Profile by bulb")+' ('+lines.length+')';
    box.querySelector('div').textContent=text;
  },
  _schemeIndicator(){
    return `<details data-scheme-support hidden class="minor-details"><summary>${this._html("Profile by bulb")}</summary><div class="hint" style="white-space:pre-line;overflow-wrap:anywhere"></div></details>`;
  },
  async _sharedSupport(){
    const box=this.shadowRoot.querySelector('[data-shared-support] [data-scheme-support]');
    const preset=this._sharedProfiles?.[this._editPreset];
    if(!box||!preset||!this._hass?.user?.is_admin)return;
    const rows=this._zones.filter(z=>preset.targets.includes(z.key)).flatMap(z=>(z.lights||[]).map(id=>({z,id})));
    const ids=[...new Set(rows.map(r=>r.id))],caps={};
    const token=this._schemeRequest={};
    box.hidden=true;
    try{
      for(let i=0;i<ids.length;i+=100){
        const result=await this._ws('light_capabilities',{entity_ids:ids.slice(i,i+100)});
        if(token!==this._schemeRequest||!box.isConnected)return;
        Object.assign(caps,result.lights);
      }
      this._showSchemeSupport(box,rows.map(({z,id})=>{
        const row=this._schemeLine(z,id,caps[id],preset.settings||{});
        return {...row,text:z.name+' · '+row.text};
      }));
    }catch{
      if(token===this._schemeRequest)this._showSchemeSupport(box,[{text:this._t("Could not read capabilities."),limited:true}]);
    }
  },
  _profileSupport(lights){
    const root=this.shadowRoot,d=this._draft;
    if(!lights||!d?.lights?.length)return;
    const v=this._effectiveFadeSettings(d).settings,notes=[];
    const rows=d.lights.map(id=>{
      const c=lights[id]||{},t=d.per_light?.[id]||{};
      const dim=t.cap_brightness??(c.available?c.brightness:null);
      const temp=t.cap_temperature??(c.available?c.color_temperature:null);
      const native=t.cap_transition??(c.available?c.native_transition:null);
      const role=d.output_roles?.[t.role]||{},missing=[];
      if(v.schedule_colors?.enabled&&c.available&&c.rgb_color===false)missing.push(this._t("Point colors will not be applied"));
      if(dim===false)missing.push(this._t("Brightness will not be applied"));
      if(v.set_color_temperature!==false){
        if(temp===false)missing.push(this._t("White temperature will not be applied"));
        else if(temp){
          const offset=Number(t.kelvin_offset??role.kelvin_offset??0);
          const periods=v.schedule_periods?.length?v.schedule_periods.map(p=>p.kelvin):['day','evening','night'].map(k=>v[k+'_kelvin']);
          const low=c.min_color_temp_kelvin??1800,high=c.max_color_temp_kelvin??10000;
          if(periods.some(k=>Number(k)+offset<low||Number(k)+offset>high))
            missing.push(this._t("Temperature limited to {0}–{1} K",{0:low,1:high}));
        }
      }
      const method=t.fade_strategy&&t.fade_strategy!=='auto'?t.fade_strategy:v.fade_strategy||'auto';
      const hasFade=['fade_in','fade_out'].some(k=>Number(t[k]!=null&&t[k]>=0?t[k]:v[k])>0);
      if(hasFade&&method!=='instant'){
        if(method==='software'?dim===false:native===false)missing.push(dim===true?
          this._t("Fades will be instant. Choose Software steps to fade this bulb."):this._t("Fades will be instant"));
        else if(dim===false&&['two_step','hybrid'].includes(method))missing.push(this._t("Dimming step skipped"));
      }
      if(!c.available)missing.push(this._t("Unavailable"));
      else if(dim==null||temp==null||native==null)missing.push(this._t("Some capabilities are unknown"));
      if(missing.length)notes.push(this._entityName(id)+' · '+missing.join(' · '));
      return {id,dim,temp,native,role:t.role,method};
    });
    this._showSchemeSupport(root.querySelector('[data-scheme-support]'),d.lights.map(id=>this._schemeLine(d,id,lights[id],v)));
    const box=root.querySelector('[data-profile-support]');
    if(box){
      box.hidden=!notes.length;
      box.textContent=notes.length?[this._t("Profile limitations by bulb"),...notes].join('\n'):'';
    }
    const possible=(row,method)=>method==='software'?row.dim!==false:
      ['two_step','hybrid'].includes(method)?row.dim!==false&&row.native!==false:
      method==='native'?row.native!==false:true;
    for(const input of root.querySelectorAll('[data-tune-key],[data-role-key],[data-field],[data-schedule-scope="local"][data-period-field]')){
      const x=input.dataset,key=x.tuneKey||x.roleKey||x.periodField||x.field;
      const scope=x.tuning?rows.filter(r=>r.id===x.tuning):x.roleKey?rows.filter(r=>r.role===x.roleName):rows;
      if(!scope.length)continue;
      const noDim=scope.every(r=>r.dim===false),noTemp=scope.every(r=>r.temp===false);
      const noFade=scope.every(r=>r.native===false&&r.dim===false);
      if(['brightness','brightness_scale','day_brightness','evening_brightness','night_brightness'].includes(key))input.disabled=noDim;
      else if(['kelvin','kelvin_offset','set_color_temperature','day_kelvin','evening_kelvin','night_kelvin'].includes(key))input.disabled=noTemp;
      else if(['fade_in','fade_out'].includes(key))input.disabled=scope.every(r=>
        r.method==='instant'||(r.method==='software'?r.dim===false:r.native===false));
      else if(['min_brightness','fade_start_delay_ms'].includes(key))input.disabled=noDim;
      else if(key==='fade_strategy'){
        input.disabled=noFade;
        for(const option of input.options)option.disabled=!scope.some(r=>possible(r,option.value));
      }
    }
  },
  _refreshOutputCapabilities(){
    const root=this.shadowRoot,box=root?.querySelector?.('[data-output-capabilities]')||root?.querySelector?.('[data-profile-support]');
    const ids=this._draft?.lights||[];
    if(!box||!ids.length){this._outputDiscovery=null;return;}
    // Ignore ordinary brightness updates and unrelated Home Assistant events.
    const signature=JSON.stringify(ids.map(id=>{
      const s=this._hass?.states?.[id],a=s?.attributes||{};
      return [id,['on','off'].includes(s?.state),a.supported_color_modes,a.supported_features,
        a.min_color_temp_kelvin,a.max_color_temp_kelvin,Number.isFinite(a.brightness)&&a.brightness>0&&a.brightness<=255];
    }));
    const previous=this._outputDiscovery;
    if(previous?.box===box&&previous.signature===signature)return;
    const response=previous?.signature===signature?previous.response:
      this._ws('light_capabilities',{entity_ids:[...ids]});
    const request={box,signature,response};
    this._outputDiscovery=request;
    this._profileSupport(Object.fromEntries(ids.map(id=>[id,{available:true}])));
    box.hidden=false;
    box.textContent=this._t("Reading light capabilities…");
    response.then(({lights})=>{
      if(this._outputDiscovery!==request)return;
      if(!lights||!ids.every(id=>lights[id]))throw Error('Missing output metadata');
      if(box.hasAttribute("data-output-capabilities"))box.textContent=this._t("Capabilities reported by Home Assistant")+'\n'+this._outputCapabilities(ids,lights);
      for(const row of root.querySelectorAll('[data-bulb-info]'))row.textContent=this._capabilityLine(lights[row.dataset.bulbInfo]||{});
      this._previewRoles(lights);
      for(const select of root.querySelectorAll('[data-cap-id]')){
        const value=lights[select.dataset.capId]?.[select.dataset.feature];
        select.options[0].textContent=this._t("Automatic")+' · '+(value==null?this._t("Unknown"):value?this._t("Supported"):this._t("Unsupported"));
      }
      request.lights=lights;
      this._profileSupport(lights);
      this.shadowRoot.querySelector('[data-chart="local"]')?.refresh?.();
      this.shadowRoot.querySelectorAll('[data-fade-chart="local"] [data-fade-key]').forEach(plot=>plot.refresh?.());
    }).catch(()=>{
      if(this._outputDiscovery!==request)return;
      const summary=root.querySelector('[data-profile-support]');
      if(summary && summary!==box)summary.hidden=true;
      box.textContent=this._t("Could not read capabilities.");
      const retry=document.createElement('button');
      retry.type='button';retry.className='btn';retry.textContent=this._t("Retry");
      retry.onclick=()=>{this._outputDiscovery=null;this._refreshOutputCapabilities();};
      box.append(' ',retry);
    });
  },
  _capabilityEditor(id,t){
    const fields=[['cap_brightness','brightness',this._t("Dimming")],
      ['cap_temperature','color_temperature',this._t("White temperature")],
      ['cap_transition','native_transition',this._t("Native transitions")]];
    const changed=fields.some(([key])=>Object.hasOwn(t,key));
    return `<details class="minor-details" id="caps-${esc(id)}"><summary>${this._html("Light capabilities")}${changed?' · '+this._html("Manual override"):''}</summary>
      <p class="hint">${this._html("Automatic follows Home Assistant. Only enable a missing feature if the bulb supports it.")}</p>
      <div class="grid">${fields.map(([key,feature,label])=>`<label class="field">${esc(label)}
        <select data-cap-id="${esc(id)}" data-cap-key="${key}" data-feature="${feature}">
          <option value="auto">${this._html("Automatic")}</option>
          <option value="yes" ${t[key]===true?'selected':''}>${this._html("Supported")}</option>
          <option value="no" ${t[key]===false?'selected':''}>${this._html("Unsupported")}</option>
        </select></label>`).join('')}</div>
      ${changed?`<button type="button" class="btn" data-action="reset-capabilities" data-entity="${esc(id)}">${this._html("Reset capabilities to automatic")}</button>`:''}</details>`;
  },
  async _guidedProfiles(){
    if(!this._hass?.user?.is_admin||this._dirty||!this._zoneKey||this.shadowRoot.querySelector('[data-guided-dialog]'))return;
    const dialog=document.createElement('dialog');
    dialog.className='import-dialog';
    dialog.dataset.guidedDialog='';
    dialog.setAttribute('aria-labelledby','guided-title');
    dialog.innerHTML=`<header class="import-header"><h2 id="guided-title">${this._html("Guided profile check")} · ${esc(this._draft.name)}</h2>
      <p class="hint">${this._html("Simulation only. Each step uses the saved profile and a snapshot of the outputs. No commands are sent.")}</p></header>
      <div class="import-body" role="status">${this._html("Checking lights…")}</div>
      <footer class="import-footer"><button type="button" class="btn" autofocus>${this._html("Close")}</button><div class="inline"></div></footer>`;
    dialog.querySelector('button').onclick=()=>dialog.close();
    dialog.onclose=()=>dialog.remove();
    this.shadowRoot.append(dialog);
    dialog.showModal();
    const body=dialog.querySelector('.import-body'),actions=dialog.querySelector('.inline');
    const names={day:this._t("Day"),evening:this._t("Evening"),night:this._t("Night"),off:this._t("Turn off")};
    const verdicts=[this._t("As expected"),this._t("Unexpected"),this._t("Skip")];
    const results=[];
    try{
      const data=await this._ws('guided_profiles',{entry_id:this._entryId,light_key:this._zoneKey});
      if(!dialog.open)return;
      if(!data?.dry_run||data.steps?.length!==4)throw Error();
      if(data.version===1)data.steps.push(...data.scenarios);
      Object.assign(names,{wake:this._t("Wake-up in three steps"),presence:this._t("Presence and absence"),external:this._t("External OFF"),recovery:this._t("Reconnection")});
      const decisions={adopt:this._t("Accept OFF"),ignore:this._t("Keep requested ON and warn"),enforce:this._t("Restore ON after settling"),disabled:this._t("No retries allowed")};
      const show=()=>{
        const i=results.length,step=data.steps[i];
        actions.replaceChildren();
        if(!step){
          body.innerHTML=`<h3>${this._html("Results")}</h3><textarea readonly rows="6" style="width:100%" aria-label="${this._html("Results")}"></textarea>`;
          const report=body.querySelector('textarea');
          report.value=['LightLayer · v1',...results].join('\n');
          report.focus();report.select();return;
        }
        const comparisons={unknown:this._t("Missing feedback"),matches:this._t("Matches snapshot"),different:this._t("Would change"),unavailable:this._t("Unavailable")};
        const lines=step.commands.map(c=>[c.elapsed!=null?'+'+c.elapsed+' s':'',c.entity,c.action.toUpperCase(),c.brightness!=null?c.brightness+'%':'',
          c.kelvin!=null?c.kelvin+' K':'',comparisons[c.comparison]||(c.available?'':this._t("Unavailable"))].filter(Boolean).join(' · '));
        const prompt={external:this._t("A confirmed ON bulb turns off externally.")+' '+decisions[step.decision],
          recovery:this._t("The bulb disconnects during correction and returns off. Discard the old correction and wait for a new command."),
          wake:this._t("First enabled alarm, simulated from start to finish."),
          presence:this._t("Day profile in a dark room, then absence for the configured timeout. No manual hold.")};
        body.innerHTML=`<h3>${i+1}/${data.steps.length} · ${esc(names[step.period])}</h3><p>${esc(prompt[step.period]||this._t("Do these planned commands match your profile and bulb capabilities?"))}</p>
          ${lines.map(line=>`<p style="overflow-wrap:anywhere">${esc(line)}</p>`).join('')}`;
        for(const verdict of verdicts){
          const button=document.createElement('button');
          button.type='button';button.className='btn';button.textContent=verdict;
          button.onclick=()=>{const counts=Object.entries(comparisons).map(([k,label])=>[label,step.commands.filter(c=>c.comparison===k).length]).filter(([,n])=>n).map(([label,n])=>label+' '+n);
            results.push([names[step.period]+' — '+verdict,...counts].join(' · '));show();};
          actions.append(button);
        }
        actions.firstChild.focus();
      };
      show();
    }catch{body.textContent=this._t("Could not load the saved light. Check that it is enabled.");}
  },
  _mappedOverview(view,rooms){
    const result={},modes=['room','none','scheme','type'];
    if(!view||typeof view!=='object'||Array.isArray(view))throw Error(this._t("Invalid Overview layout"));
    for(let [key,value] of Object.entries(view)){
      if(typeof value!=='string'||value.length>65536)throw Error(this._t("Invalid Overview layout"));
      if(key===''){
        if(!modes.includes(value))throw Error(this._t("Invalid Overview layout"));
      }else{
        const ids=JSON.parse(value);
        if(!Array.isArray(ids)||ids.some(id=>typeof id!=='string'))throw Error(this._t("Invalid Overview layout"));
        if(key.startsWith('.lights.')){
          const pair=JSON.parse(key.slice(8));
          if(!Array.isArray(pair)||pair.length!==2||!modes.includes(pair[0])||typeof pair[1]!=='string')throw Error(this._t("Invalid Overview layout"));
          if(pair[0]==='room')pair[1]=rooms.get(pair[1])??pair[1];
          key='.lights.'+JSON.stringify(pair);
        }else if(!/^\.(order|collapsed)\.(room|none|scheme|type)$/.test(key))throw Error(this._t("Invalid Overview layout"));
        else if(key.endsWith('.room'))value=JSON.stringify([...new Set(ids.map(id=>rooms.get(id)??id))]);
      }
      if(Object.hasOwn(result,key))throw Error(this._t("Duplicate room layout mapping"));
      result[key]=value;
    }
    return result;
  },
  _backupView(entryId,restore){
    const base='lightlayer.overview.'+JSON.stringify([this._hass?.user?.id||'',entryId]);
    const allowed=s=>s===''||/^\.(order|collapsed)\.(room|none|scheme|type)$/.test(s)||s.startsWith('.lights.[');
    const saved={};
    try{
      for(const key of Object.keys(localStorage)){
        if(key.startsWith(base)&&allowed(key.slice(base.length)))saved[key.slice(base.length)]=localStorage.getItem(key);
      }
      if(restore!==undefined){
        const next=this._mappedOverview(restore,new Map());
        try{
          for(const suffix of Object.keys(saved))localStorage.removeItem(base+suffix);
          for(const [suffix,v] of Object.entries(next))localStorage.setItem(base+suffix,v);
          for(const [suffix,v] of Object.entries(next))if(localStorage.getItem(base+suffix)!==v)throw Error();
        }catch{
          for(const suffix of Object.keys(next))localStorage.removeItem(base+suffix);
          for(const [suffix,v] of Object.entries(saved))localStorage.setItem(base+suffix,v);
          return false;
        }
        this._groupPreferences?.clear();this._collapsedByView?.clear();this._sectionOrders?.clear();
      }
    }catch{return restore===undefined?undefined:false;}
    return saved;
  },
  _backupRooms(backup){
    const scenes=new Map();
    for(const scene of backup.room_scenes||[]){
      const scope=Array.isArray(scene.scope)?scene.scope:[scene.scope];
      const ids=scope.filter(s=>typeof s==='string'&&s.startsWith('area:')).map(s=>s.slice(5));
      for(const id of [...ids,...(scene.favorites||[])]){
        if(!scenes.has(id))scenes.set(id,new Set());
        scenes.get(id).add(scene.name);
      }
    }
    for(const row of backup.room_defaults||[]){
      if(!scenes.has(row.area_id))scenes.set(row.area_id,new Set());
      scenes.get(row.area_id).add(this._t("Room defaults"));
    }
    const ids=new Set([...backup.managed_lights.map(z=>z.area_id).filter(Boolean),...scenes.keys()]);
    return {ids,scenes};
  },
  _restoreOptions(p){
    if(p.backup.controller_backup!==1||!p.preview.full_revision)return '';
    const removed=p.preview.existing_keys.filter(k=>!p.backup.managed_lights.some(z=>z.key===k));
    const warnings=[...p.preview.lights.flatMap(z=>z.warnings||[]),...(p.preview.shared_warnings||[]).flat()];
    const missing=[...new Set(warnings.filter(w=>w.kind==='missing_entity').map(w=>w.id))];
    const {ids,scenes}=this._backupRooms(p.backup);
    const roomIds=[...ids].filter(id=>!this._areas.some(a=>a.id===id));
    const entities=Object.keys(this._hass?.states||{}).sort();
    return `<details class="import-options"><summary>${this._html("Full restore")}</summary>
      <p>${this._html("Replace the entire controller regardless of the selection below. Restore scenes, setup progress, home mode and this browser’s Overview. Add missing switch presets.")}</p>
      <p>${this._html("Lights removed")}: ${esc(removed.join(', ')||'—')}</p>
      ${roomIds.map(id=>`<label class="field">${this._html("Missing room")} · ${esc(id)}${scenes.has(id)?' · '+esc([...scenes.get(id)].join(', ')):''}<select data-restore-area="${esc(id)}"><option value="">${scenes.has(id)?this._html("Select a replacement room"):'—'}</option>${this._areas.map(a=>`<option value="${esc(a.id)}">${esc(a.name)}</option>`).join('')}</select></label>`).join('')}
      ${missing.map(id=>`<label class="field">${esc(id)}<select data-restore-entity="${esc(id)}"><option value="">${this._html("Keep existing ID")}</option>${entities.filter(e=>e.split('.')[0]===id.split('.')[0]).map(e=>`<option>${esc(e)}</option>`).join('')}</select></label>`).join('')}
      <p class="hint">${this._html("Library decisions are shared across controllers. Overview layout applies only to your account in this browser. Live timers and Home Assistant devices are not restored.")}</p>
      ${p.preview.library_error?`<p role="alert">${this._html("Full restore blocked. You can still import selected lights.")} ${esc(p.preview.library_error)}</p>`:''}
      <div data-restore-relays></div>
      <button type="button" class="btn danger" data-full-restore ${p.preview.library_error?'disabled':''}>${this._html("Restore entire controller")}</button></details>`;
  },
  _restoreSelections(root){
    const ids=new Map([...root.querySelectorAll('[data-restore-entity]')].filter(x=>x.value).map(x=>[x.dataset.restoreEntity,x.value]));
    const rooms=new Map([...root.querySelectorAll('[data-restore-area]')].map(x=>[x.dataset.restoreArea,x.value]));
    return {ids,rooms};
  },
  _remapBackup(backup){
    const {ids,rooms}=this._restoreSelections(this.shadowRoot);
    return this._restoreMapped(backup,ids,rooms);
  },
  _mappedSettings(value,ids,rooms=new Map()){
    const remap=(v,field='')=>{
      if(Array.isArray(v))return v.map(x=>remap(x,field));
      if(typeof v==='string'){
        if(field==='area_id'||field==='favorites')return rooms.get(v)??v;
        if(field==='scope'&&v.startsWith('area:')&&rooms.get(v.slice(5)))return 'area:'+rooms.get(v.slice(5));
        if(field==='source'&&v.includes('|'))return v.split('|').map(part=>ids.get(part)??part).join('|');
        if(field.endsWith('_entity')||['entity_id','lights','relay_outputs','relay','source','target','on_start','on_end','cancel_event','threshold','lux_threshold','sensor','schedule_sensor','schedule_low','schedule_high'].includes(field))return ids.get(v)??v;
      }
      if(!v||typeof v!=='object')return v;
      const rows=Object.entries(v).map(([k,x])=>[ids.get(k)??k,remap(x,k)]);
      if(new Set(rows.map(([k])=>k)).size!==rows.length)throw Error(this._t("Duplicate entity mapping"));
      return Object.fromEntries(rows);
    };
    return remap(value);
  },
  _restoreMapped(backup,ids,rooms){
    const {ids:original,scenes}=this._backupRooms(backup);
    const mapped=new Map();
    for(const old of original){
      const target=rooms.get(old)??old;
      if(scenes.has(old)&&(!target||!this._areas.some(a=>a.id===target)))
        throw Error(this._t("Choose a room for scene references to {0}.",{0:old}));
      if(!target)continue;
      if(mapped.has(target)&&(scenes.has(old)||scenes.has(mapped.get(target))))
        throw Error(this._t("Choose distinct rooms to preserve scene scope."));
      mapped.set(target,old);
    }
    const remap=v=>this._mappedSettings(v,ids,rooms);
    const result={...backup};
    if(backup.overview!==undefined)result.overview=this._mappedOverview(backup.overview,rooms);
    for(const k of ['managed_lights','standalone_controls','lighting_schemes','shared_behaviors','room_scenes','light_presets','room_defaults','initial_setup'])if(Object.hasOwn(backup,k))result[k]=remap(backup[k]);
    if(backup.visibility_entities&&backup.visibility_policy){
      const overrides={};
      for(const [oldId,setting] of Object.entries(backup.visibility_policy.overrides||{})){
        const before=backup.visibility_entities[oldId],entity=ids.get(before)??before;
        const registryId=this._entityMeta?.[entity]?.registry_id||oldId;
        if(Object.hasOwn(overrides,registryId))throw Error(this._t("Duplicate entity mapping"));
        overrides[registryId]=setting;
      }
      result.visibility_policy={...backup.visibility_policy,overrides};
    }
    return result;
  },
  _importWarning(warnings){
    if(!warnings?.length)return '';
    const description=warnings.map(w=>w.kind==='missing_entity'?this._t("Missing HA entity: {0}",{0:w.id}):w.kind==='missing_device'?this._t("Missing HA device: {0}",{0:w.id}):this._t("HA entity has no usable state: {0}",{0:w.id})).join('\n');
    return `<span class="import-warning" role="img" tabindex="0" title="${esc(description)}" aria-label="${esc(description)}">⚠</span>`;
  },
  _importDialogMarkup(){
    const p=this._importPreview;if(!p)return '';
    const b=p.backup,previous=new Map(p.preview.lights.map(z=>[z.key,z]));
    const items=(key)=>Array.isArray(b[key])?b[key].map((x,i)=>`<div class="import-item" data-import-item="${key}" data-index="${i}">${esc(x?.name||x?.id||this._t("Unnamed item"))}${key==='shared_behaviors'?this._importWarning(p.preview.shared_warnings?.[i]):''}</div>`).join(''):'';
    const section=(key,title,description)=>Array.isArray(b[key])?`<div class="import-option"><label><input type="checkbox" data-import-option="${key}"><span>${title} <span data-import-section-count="${key}"></span></span></label><span class="small">${description}</span>${items(key)}</div>`:'';
    return `<dialog class="import-dialog" id="import-dialog" aria-labelledby="import-title" aria-describedby="import-description">
      <header class="import-header"><h2 id="import-title">${this._html("Review configuration import")}</h2><p id="import-description" class="hint">${esc(p.filename)} · ${esc(p.controller)}</p></header>
      <div class="import-body">${this._restoreOptions(p)}<p class="hint">${this._html("Matching light IDs are compared with saved light settings. No change refers to the light itself; shared sections are imported separately. Unselected lights are kept. Missing entities are warnings, not import errors.")}</p>
      <div data-import-relays></div>
      <label class="import-select-all"><input type="checkbox" data-import-all> ${this._html("Select all lights")}</label>
      <div class="import-list">${b.managed_lights.map(z=>{const row=previous.get(z.key),merge=row.existing_name!==null,status=row.status==='unchanged'?'unchanged':row.status==='new'?'create':'merge';return `<div class="import-row"><label><input type="checkbox" data-import-light="${esc(z.key)}"><span class="grow"><strong>${esc(z.name||z.key)}</strong>${merge&&row.existing_name!==z.name?`<span class="small">${this._html("Existing light: {0}",{0:esc(row.existing_name)})}</span>`:''}</span></label>${this._importWarning(row.warnings)}<span class="import-mode ${status}">${status==='unchanged'?this._html("No change"):status==='create'?this._html("New"):this._html("Update")}</span></div>`;}).join('')}</div>
      ${Array.isArray(b.standalone_controls)||Array.isArray(b.lighting_schemes)||Array.isArray(b.shared_behaviors)||b.visibility_policy?`<div class="import-options"><h3>${this._html("Also import")}</h3>
      ${section('lighting_schemes',this._html("Lighting schemes"),this._html("Restore scheme assignments for the selected lights; existing assignments may be replaced."))}
      ${section('standalone_controls',this._html("Standalone controls"),this._html("Replace all standalone controls, including their actions. This applies independently of the lights you select."))}
      ${section('shared_behaviors',this._html("Shared behaviors"),this._html("Restore shared behavior assignments for the selected lights; existing assignments may be replaced."))}
      ${b.visibility_policy?`<div class="import-option"><label><input type="checkbox" data-import-option="visibility_policy"><span>${this._html("Device visibility policy")}</span></label><span class="small" data-import-visibility-note></span></div>`:''}</div>`:''}
      <p class="hint" style="margin:14px 0 0">${this._html("Back up your current configuration first. Import reloads LightLayer but does not intentionally switch lights or relays.")}</p>
      <div class="alert error" data-import-error role="alert" hidden></div></div>
      <footer class="import-footer"><span class="small" data-import-summary aria-live="polite"></span><div class="inline"><button class="btn" data-import-cancel>${this._html("Cancel")}</button><button class="btn primary" data-import-submit>${this._html("Import selected")}</button></div></footer>
      </dialog>`;
  },
  _importScope(key){
    const p=this._importPreview,items=p.backup[key];if(!Array.isArray(items))return [];
    const all=p.selected.size===p.backup.managed_lights.length;
    return items.flatMap((item,index)=>{
      if(item?.all_lights&&!this._importVisibilityAllowed())return [];
      if(all||!Array.isArray(item?.targets))return [{index,item}];
      const targets=item.targets.filter(k=>p.selected.has(k));
      return targets.length?[{index,item:{...item,targets}}]:[];
    });
  },
  _importVisibilityAllowed(){const p=this._importPreview;return p.selected.size===p.backup.managed_lights.length&&p.preview.existing_keys.every(k=>p.selected.has(k));},
  _updateImportPreview(){
    const p=this._importPreview,d=this.shadowRoot.getElementById('import-dialog');if(!p||!d)return;
    d.querySelector('[data-import-relays]').innerHTML=this._relayWarnings(p.backup.managed_lights.filter(z=>p.selected.has(z.key)));
    const all=d.querySelector('[data-import-all]');all.checked=p.selected.size===p.backup.managed_lights.length;all.indeterminate=p.selected.size>0&&!all.checked;all.disabled=p.applying;
    for(const input of d.querySelectorAll('[data-import-light]')){input.checked=p.selected.has(input.dataset.importLight);input.disabled=p.applying;}
    for(const input of d.querySelectorAll('[data-import-option]')){
      const key=input.dataset.importOption,visibility=key==='visibility_policy';
      const allowed=key==='standalone_controls'||p.selected.size>0&&(!visibility||this._importVisibilityAllowed());
      if(!allowed)p.options[key]=false;
      input.checked=!!p.options[key];input.disabled=!allowed||p.applying;
      if(visibility){d.querySelector('[data-import-visibility-note]').textContent=allowed?this._t("Restore the controller-wide visibility policy."):this._t("Select all backup lights, including every existing controller light, to restore visibility.");continue;}
      const scope=this._importScope(key),indexes=new Set(scope.map(x=>x.index));
      d.querySelector(`[data-import-section-count="${key}"]`).textContent=`(${scope.length})`;
      for(const row of d.querySelectorAll(`[data-import-item="${key}"]`))row.hidden=!indexes.has(Number(row.dataset.index));
    }
    const selected=p.preview.lights.filter(z=>p.selected.has(z.key)),created=selected.filter(z=>z.status==='new').length,unchanged=selected.filter(z=>z.status==='unchanged').length;
    d.querySelector('[data-import-summary]').textContent=this._t("{0} selected · {1} new · {2} update · {3} no change",{0:selected.length,1:created,2:selected.length-created-unchanged,3:unchanged});
    d.querySelector('[data-import-cancel]').disabled=p.applying;
    const submit=d.querySelector('[data-import-submit]');submit.disabled=(!selected.length&&!p.options.standalone_controls)||p.applying;submit.textContent=p.applying?this._t("Importing…"):this._t("Import selected");
    const error=d.querySelector('[data-import-error]');error.hidden=!p.error;error.textContent=p.error||'';
  },
  _bindImportPreview(){
    const p=this._importPreview,d=this.shadowRoot.getElementById('import-dialog');if(!p||!d)return;
    const cancel=()=>{if(p.applying)return;d.close();this._importPreview=null;this._render();this.shadowRoot.querySelector(`[data-action="choose-backup"][data-entry-id="${CSS.escape(p.entryId)}"]`)?.focus();};
    d.addEventListener('cancel',e=>{e.preventDefault();cancel();});d.querySelector('[data-import-cancel]').addEventListener('click',cancel);
    d.querySelector('[data-import-all]').addEventListener('change',e=>{p.selected=new Set(e.target.checked?p.backup.managed_lights.map(z=>z.key):[]);this._updateImportPreview();});
    for(const input of d.querySelectorAll('[data-import-light]'))input.addEventListener('change',()=>{if(input.checked)p.selected.add(input.dataset.importLight);else p.selected.delete(input.dataset.importLight);this._updateImportPreview();});
    for(const input of d.querySelectorAll('[data-import-option]'))input.addEventListener('change',()=>{p.options[input.dataset.importOption]=input.checked;this._updateImportPreview();});
    d.querySelector('[data-full-restore]')?.addEventListener('click',()=>{
      if(!p.applying&&window.confirm(this._t("Replace all controller settings and remove lights absent from the backup?")))this._applyImportPreview(true);
    });
    d.querySelector('[data-import-submit]').addEventListener('click',()=>this._applyImportPreview());
    this._restoreRelayWarnings(d,p.backup);
    this._updateImportPreview();d.showModal();
  },
  async _importBackup(fileInput){
    const file=fileInput.files?.[0],entryId=fileInput.dataset.importController;if(!file||this._busy||this._importPreview)return;
    fileInput.value='';
    if(this._dirty||this._sharedDirty||this._visibilityDirty){this._error=this._t("Save or discard unsaved changes before importing.");this._render();return;}
    this._busy=true;this._error='';this._message='';this._render();
    try{
      if(file.size>4000000)throw new Error(this._t("Controller backup exceeds 4 MB"));
      const backup=JSON.parse(await file.text());
      if(backup?.schema_version!==4||!Array.isArray(backup.managed_lights)||!backup.managed_lights.length&&!backup.standalone_controls?.length&&backup.controller_backup!==1)throw new Error(this._t("Use a v4 backup containing lights or standalone controls."));
      const preview=await this._ws('import_preview',{entry_id:entryId,backup});
      this._importPreview={backup,preview,entryId,filename:file.name,controller:this._entries.find(e=>e.id===entryId)?.title||entryId,selected:new Set(backup.managed_lights.map(z=>z.key)),options:{},applying:false,error:''};
    }catch(e){this._error=this._t("Import failed: {0}",{0:String(e.message||e)});}
    finally{this._busy=false;this._render();}
  },
  async _applyImportPreview(full=false){
    const p=this._importPreview;if(!p||p.applying||(!full&&!p.selected.size&&!p.options.standalone_controls))return;
    const backup={schema_version:p.backup.schema_version,name:p.backup.name,light_presets:p.backup.light_presets,managed_lights:p.backup.managed_lights.filter(z=>p.selected.has(z.key))};
    const import_profiles=!!p.options.lighting_schemes,import_rules=!!p.options.shared_behaviors,import_visibility=!!p.options.visibility_policy&&this._importVisibilityAllowed();
    const restore_standalone=!!p.options.standalone_controls&&Array.isArray(p.backup.standalone_controls);
    if(restore_standalone)backup.standalone_controls=p.backup.standalone_controls;
    if(import_profiles)backup.lighting_schemes=this._importScope('lighting_schemes').map(x=>x.item);
    if(import_rules)backup.shared_behaviors=this._importScope('shared_behaviors').map(x=>x.item);
    if(import_visibility)backup.visibility_policy=p.backup.visibility_policy;
    p.applying=true;p.error='';this._busy=true;this._updateImportPreview();
    try{
      const payload=full?{full_revision:p.preview.full_revision,backup:this._remapBackup(p.backup)}:{backup,import_profiles,import_rules,import_visibility,restore_standalone};
      const result=await this._ws('import_backup',{entry_id:p.entryId,...payload,revision:p.preview.revision});
      if(full){
        if(payload.backup.overview!==undefined&&!this._backupView(p.entryId,payload.backup.overview))result.visibility_warnings=[...(result.visibility_warnings||[]),this._t("Overview preferences could not be restored")];
        this._entryId=p.entryId;this._mode='dashboard';
      }
      this.shadowRoot.getElementById('import-dialog')?.close();this._importPreview=null;this._busy=false;
      const setup=this._mode==='setup';
      this._starterData=null;
      await this._load();
      this._mode=full||setup?(this._offerSetup()?'setup':'dashboard'):'controllers';
      this._message=this._t("Imported {0} new · Updated {1} · Unchanged {8}. {2} lights total.{3}{4}{5}{6}{7}",{0:(result.created),1:(result.updated),2:(result.total),8:(result.unchanged??0),3:(result.profiles_imported?this._t(" Lighting schemes imported."):''),4:(result.rules_imported?this._t(" Shared behaviors imported."):''),5:(result.visibility_imported?this._t(" Visibility policy imported."):''),6:(result.visibility_warnings?.length?' '+result.visibility_warnings.join('; '):''),7:(result.rename_warnings?.length?' '+this._t(" HA display name update failed for: ")+result.rename_warnings.join(', '):'')});if(restore_standalone)this._message+=' '+this._t("Standalone controls restored.");if(result.area_warnings?.length)this._message+=' '+this._t("Area assignment could not be applied for: {0}",{0:result.area_warnings.join(', ')});this._render();
    }catch(e){p.error=this._t("Import failed: {0}",{0:String(e.message||e)});p.applying=false;this._busy=false;this._updateImportPreview();this.shadowRoot.querySelector('[data-import-error]')?.scrollIntoView({block:'nearest'});}
    finally{this._busy=false;}
  },
  _standalonePage(){
    const controls=this._entry?.standalone_controls||[];
    return `<div class="page-title"><div><h1>${this._html("Standalone controls")}</h1>
      <p>${this._html("Use a switch or remote in Home Assistant without creating a light.")}</p></div>
      <button class="btn primary" data-action="edit-standalone" ${!this._entryId?'disabled':''}>${this._html("+ Add control")}</button></div>
      ${controls.map(c=>`<div class="card row"><div class="grow"><h2>${esc(c.name)}</h2>
        <div class="meta">${c.management_enabled===false?this._html("Disabled"):this._html("Enabled")} · ${this._html("Linked controls ({0})",{0:this._inputGroups(c.sources).length})}</div>
        ${(c.rules||[]).filter(r=>r.enabled!==false).map(r=>`<div class="small">${esc(r.name)} → ${esc(this._assignedAction(r))}</div>`).join('')}</div>
        <button class="btn" data-action="edit-standalone" data-key="${esc(c.key)}">${this._html("Edit")}</button></div>`).join('')}`;
  },
  _standaloneEditor(){
    const d=this._draft;
    return `<button class="quick-link" data-global="standalone">‹ ${this._html("Standalone controls")}</button>
      <div class="page-title"><h1>${esc(d.name||this._t("New control"))}</h1>
      ${this._zoneKey?`<button class="btn danger" data-action="delete-zone">${this._html("Delete control")}</button>`:''}</div>
      <div class="card"><div class="grid">${this._field('name',this._t("Name"))}${this._field('management_enabled',this._t("Enabled"),'check')}</div>
      <p class="hint">${this._html("Link your button, then publish its gestures to Home Assistant or add a When behavior.")}</p></div>
      <section class="stage" id="lightlayer-inputs">${this._inputs()}
      ${this._inputLearningCurrent()?'':this._capabilityProgressMarkup()+this._doubleTestMarkup()+this._calibrationMarkup()}</section>
      ${this._behaviorEditor()}
      <details class="stage"><summary>${this._html("Gesture detection")}</summary><div class="grid">
      ${this._field('debounce_ms',this._t("Input debounce (ms)"),'number',{min:0,max:5000,step:50})}
      ${this._field('startup_ignore_seconds',this._t("Ignore inputs after HA restart (s)"),'number',{min:0,max:30})}
      ${this._gestureTiming()}</div></details>
      <div class="bar"><span class="small grow">${this._dirty?this._t("● Unsaved changes"):this._t("All settings saved")}</span>
      <button class="btn" data-global="standalone">${this._html("Cancel")}</button>
      <button class="btn primary" data-action="save-zone" ${!this._dirty||this._busy||this._learning?'disabled':''}>${this._html("Save control")}</button></div>`;
  },
  _gestureTiming(){
    return this._field('double_press_window_ms',this._t("Double tap window (ms)"),'number',{min:300,max:1500,step:50})
      +this._field('double_press_debounce_ms',this._t("Double tap minimum gap (ms)"),'number',{min:0,max:200,step:10});
  },
  async _saveStandalone(){
    const d=this._draft;
    if(!d.name.trim()||!d.sources.length){this._error=this._t("Enter a name and link at least one control.");this._render();return;}
    this._busy=true;this._error='';this._message='';this._render();
    try{
      const result=await this._ws('save_zone',{entry_id:this._entryId,light_key:this._zoneKey,standalone:true,zone:d,revision:this._entry?.revision||''});
      this._zoneKey=result.light_key;this._dirty=false;this._busy=false;await this._load();
      if(!this._error)this._message=this._t("Control saved.");
    }catch(e){this._error=this._t("Save failed: {0}",{0:e.message||e});}
    finally{this._busy=false;this._render();}
  },
  _inheritGestureSettings(source,existing){
    const previous=existing.find(x=>x.expose_gestures)||existing.find(x=>x.gesture_mode);
    if(previous){
      source.expose_gestures=!!previous.expose_gestures;
      source.gesture_mode=previous.gesture_mode||'auto';
    }
    return source;
  },
  _gestureExposure(group){
    const source=group.items.find(x=>x.source.expose_gestures)?.source||group.items[0].source;
    const native=source.kind==='tasmota_action'||!!source.remote_role;
    const mode=native?'native':source.gesture_mode||'auto';
    const options=[['auto',this._t("Double tap (auto)")],['native',this._t("Double tap (device)")],['software',this._t("Double tap (software)")]];
    return `<div class="field"><label class="check"><input type="checkbox" data-expose-gestures="${esc(group.key)}" ${source.expose_gestures?'checked':''}>${this._html("Publish gestures to Home Assistant")}</label>
      ${source.expose_gestures?`<select data-gesture-mode="${esc(group.key)}" aria-label="${this._html("Gesture detection")}" ${native?'disabled':''}>
        ${options.map(([value,name])=>`<option value="${value}" ${mode===value?'selected':''}>${esc(name)}</option>`).join('')}</select>
        <p class="hint">${this._html("In HA, choose the gesture entity and the Event received trigger. Select an event type such as double_press. Local actions still run.")}</p>`:''}</div>`;
  },
  _setGestureExposure(key,enabled,mode){
    const group=this._inputGroups(this._draft.sources).find(g=>g.key===key);
    if(!group)return;
    for(const {source} of group.items){
      source.expose_gestures=enabled;
      source.gesture_mode=source.kind==='tasmota_action'||source.remote_role?'native':mode||source.gesture_mode||'auto';
    }
    this._dirty=true;this._render();
  },
  _newLocalAction(type){
    const fixed={
      automation:{automation_entity:'',skip_condition:false}, script:{script_entity:''}, scene:{scene_entity:''},
      slow_off:{duration_seconds:300}, delayed_off:{duration_seconds:300},
      set_home_mode:{home_mode:'home'}, activate_behavior:{behavior_id:''}, cancel_behavior:{behavior_id:''}, color_effect:{effect_target:'',palette:'rainbow',brightness_pct:40,duration_seconds:30,start_mode:'turn_on',finish_mode:'restore'}, room_scene:{room_scene_id:''}, apply_scheme:{scheme_id:''}
    };
    return {type,...(fixed[type]||{brightness_pct:0,kelvin:0,transition:-1,profile:'night',scene_entity:'',relay_entity:'',step_pct:5,step_kelvin:200})};
  },
  _linkedActionNames(){
    return {
      automation:this._t("Trigger automation"), script:this._t("Run script"), set_home_mode:this._t("Set home mode"),
      activate_behavior:this._t("Start behavior"), cancel_behavior:this._t("Stop behavior"), color_effect:this._t("Color effect"), room_scene:this._t("LightLayer scene"), apply_scheme:this._t("Apply scheme once")
    };
  },
  _timedOffAction(rule){
    return [rule.action,...rule.extra_actions||[]].find(a=>['slow_off','delayed_off'].includes(a?.type));
  },
  _localActionChoices(rule,current,base){
    const standalone=this._draft.standalone;
    const others=[rule.action,...rule.extra_actions||[]].filter(a=>a&&a!==current);
    const lighting=k=>!['automation','script','set_home_mode','scene','cancel_behavior'].includes(k);
    const lightTaken=others.some(a=>lighting(a.type));
    const choices=[...base,...Object.entries(this._linkedActionNames())];
    return choices.filter(([k])=>{
      if(standalone&&!['automation','script','set_home_mode'].includes(k))return false;
      if(k===current.type)return true;
      if(lightTaken&&lighting(k))return false;
      if(k==='slow_off'&&!this._hasBulbs())return false;
      if(['slow_off','delayed_off'].includes(k)&&others.some(a=>a.behavior_id==='__timed_off__'))return false;
      if(k==='set_home_mode'&&(rule.trigger?.type==='home_mode'||others.some(a=>a.type===k)))return false;
      return true;
    });
  },
  _linkedActionFields(rule,action,path,f){
    const kind=action.type;
    const others=[rule.action,...rule.extra_actions||[]].filter(a=>a&&a!==action);
    const field=(k,title,choices)=>f(path+'.'+k,title,action[k]||'',[['',this._t("Choose…")],...choices]);
    if(['slow_off','delayed_off'].includes(kind)){
      const label=kind==='slow_off'?this._t("Fade-out duration (seconds)"):this._t("Delay before OFF (seconds)");
      return f(path+'.duration_seconds',label,action.duration_seconds??300,null,'number',{min:5,max:3600,step:5});
    }
    if(['automation','script','scene'].includes(kind)){
      const key=kind+'_entity';
      const omit=new Set([rule.trigger?.entity_id,...others.map(a=>a[key])].filter(Boolean));
      const ids=omit.size?[...new Set([...Object.keys(this._hass?.states||{}),...Object.keys(this._entityMeta)])].filter(id=>!omit.has(id)):null;
      const label=kind==='automation'?this._t("Automation"):kind==='script'?this._t("Script"):this._t("Scene");
      return f(path+'.'+key,label,action[key],null,'entity',{domains:[kind],restrict:ids})
        +(kind==='automation'?f(path+'.skip_condition',this._t("Skip automation conditions"),!!action.skip_condition,null,'check'):'');
    }
    if(kind==='set_home_mode')return f(path+'.home_mode',this._t("Home mode"),action.home_mode||'home',this._modeChoices());
    if(kind==='color_effect'){
      const targets=(this._draft.lights||[]).filter(id=>(this._hass?.states?.[id]?.attributes?.supported_color_modes||[]).some(m=>['hs','xy','rgb','rgbw','rgbww'].includes(m)));
      return field('effect_target',this._t("Color bulb"),targets.map(id=>[id,id]))
        +f(path+'.palette',this._t("Palette"),action.palette,[['rainbow',this._t("Rainbow")],['aurora',this._t("Aurora")]])
        +f(path+'.brightness_pct',this._t("Brightness (%)"),action.brightness_pct,null,'number',{min:1,max:100})
        +f(path+'.duration_seconds',this._t("Duration (seconds)"),action.duration_seconds,null,'number',{min:5,max:300})
        +f(path+'.start_mode',this._t("When the effect starts"),action.start_mode||'turn_on',[
          ['turn_on',this._t("Turn on if off")],['only_on',this._t("Only if already on")]])
        +f(path+'.finish_mode',this._t("When the effect ends"),action.finish_mode||'restore',[
          ['restore',this._t("Restore original state")],['profile',this._t("Apply current lighting profile")],
          ['off',this._t("Turn off")],['keep',this._t("Keep last color and brightness")]])
        +`<p class="hint">${this._html("Manual control stops the effect and cancels the end action.")}</p>`;
    }
    if(kind==='room_scene')return field('room_scene_id',this._t("LightLayer scene"),(this._entry?.room_scenes||[]).map(s=>[s.id,s.name]));
    if(kind==='apply_scheme'){
      const schemes=(this._sharedProfiles||[]).filter(s=>s.id);
      return field('scheme_id',this._t("Lighting scheme"),schemes.map(s=>[s.id,s.name]))
        +`<p class="hint">${this._html("Turn on using this scheme’s current values. The saved scheme stays the same.")}</p>`;
    }
    if(['activate_behavior','cancel_behavior'].includes(kind)){
      const choices=(this._draft.behaviors||[]).filter(b=>b.id&&b.enabled!==false&&['wake_up','while'].includes(b.type)).map(b=>[b.id,b.name]);
      if(kind==='cancel_behavior'&&!this._timedOffAction(rule))choices.push(['__timed_off__',this._t("Delayed or gradual switch-off")]);
      const available=choices.filter(([id])=>!others.some(a=>a.behavior_id===id));
      if(action.behavior_id&&!available.some(([id])=>action.behavior_id===id))available.push([action.behavior_id,this._t("Disabled or missing behavior"),true]);
      return field('behavior_id',this._t("Behavior"),available)+(available.length?'':`<p class="hint">${this._html("Save an enabled Wake up or While behavior first.")}</p>`);
    }
    return '';
  },
  _extraActionEditor(rule,i,f){
    const extra=rule.extra_actions||[];
    const rows=extra.map((action,j)=>{
      const path='extra_actions.'+j;
      const choices=this._localActionChoices(rule,action,[
        ['scene',this._t("Run scene")],['delayed_off',this._t("Turn off after delay")],['slow_off',this._t("Gradual switch-off")]
      ]);
      return `<div class="grid">
        ${f(path+'.type',this._t("Action {0}",{0:j+2}),action.type,choices)}
        ${this._linkedActionFields(rule,action,path,f)}
        <div class="inline">
          <button class="btn" data-action="move-extra" data-index="${i}" data-extra="${j}" data-direction="-1" aria-label="${this._html("Move up")}" ${!j?'disabled':''}>↑</button>
          <button class="btn" data-action="move-extra" data-index="${i}" data-extra="${j}" data-direction="1" aria-label="${this._html("Move down")}" ${j===extra.length-1?'disabled':''}>↓</button>
          <button class="btn danger" data-action="remove-extra" data-index="${i}" data-extra="${j}">${this._html("Remove")}</button>
        </div></div>`;
    }).join('');
    return `${rows}<div class="inline">
      <button class="btn" data-action="add-extra" data-index="${i}" ${extra.length>=8?'disabled':''}>${this._html("+ Add action")}</button>
      ${extra.length?f('execution_mode',this._t("Run actions"),rule.execution_mode||'parallel',[['parallel',this._t("In parallel")],['sequential',this._t("In order")]]):''}</div>
      ${extra.length?`<p class="hint">${this._html("In order starts the primary action first. Scripts may keep running after the next action starts.")}</p>`:''}
      ${extra.length&&this._timedOffAction(rule)?`<p class="hint">${this._html("In an ordered sequence, the next action can run as soon as the timer or fade starts. To wait for switch-off, enable behavior status and use the completed event in Home Assistant.")}</p>`:''}`;
  },
  _editExtraAction(kind,{index,extra,direction}){
    const rule=this._draft.rules[Number(index)];
    if(!rule)return;
    const rows=rule.extra_actions??=[];
    const i=Number(extra);
    if(kind==='add-extra'){
      if(rows.length>=8)return;
      rows.push(this._newLocalAction('automation'));
      rule.execution_mode??='parallel';
    }else if(!rows[i])return;
    else if(kind==='remove-extra'){
      rows.splice(i,1);
      if(!rows.length){delete rule.extra_actions;delete rule.execution_mode;}
    }else{
      const j=i+Number(direction);if(!rows[j])return;
      [rows[i],rows[j]]=[rows[j],rows[i]];
    }
    this._dirty=true;this._render();
  },
  _behaviorPriority(r,f){
    const value=r.priority??({motion:20,wake_up:50,while:80})[r.type];
    return f('priority',this._t("Priority (1–100)"),value,null,'number',{min:1,max:100})
      +`<p class="hint">${this._html("Higher priority wins. Ties follow the order shown. Manual control takes precedence.")}</p>`;
  },
  _openProbe(){
    if(this._busy||this._learning||this._stopProbe||!this._hass?.user?.is_admin)return;
    const dialog=document.createElement('dialog');
    dialog.className='import-dialog binding-review-dialog';
    dialog.setAttribute('aria-labelledby','probe-title');
    dialog.innerHTML=`<header class="import-header"><h2 id="probe-title">${this._html("Switch input tester")}</h2></header>
      <div class="import-body">
      <p>${this._html("LightLayer ignores this device for up to 90 seconds. Other automations and wired relays may still operate.")}</p>

      <div class="grid">
      <label class="field">${this._html("Device")}<select id="device"><option value="">—</option></select></label>
      <label class="field" hidden>${this._html("Input")}<select id="channel"></select></label>
      <label class="field">${this._html("Test mode")}<select id="mode">
        <option value="free">${this._html("Free testing · All gestures")}</option>
        <option value="guided">${this._html("Guided testing")}</option></select></label>
      <label class="field" hidden>${this._html("Test gesture")}<select id="attempt">
        <option value="single">${this._html("Press and release")}</option><option value="double">${this._html("Double press")}</option>
        <option value="triple">${this._html("Triple press")}</option><option value="hold">${this._html("Hold and release")}</option>
        <option value="rotate">${this._html("Turn the dial")}</option></select></label>
      </div>
      <p id="prompt"></p>
      <button class="btn" id="next-gesture" hidden></button>
      <details id="timing"><summary>${this._html("Input behavior and timing")}</summary><div class="grid">
      <label class="field">${this._html("Input behavior")}<select id="behavior"><option value="toggle">Toggle</option><option value="follow">Follow</option></select></label>
      <label class="field">${this._html("Window (ms)")}<input type="number" id="window" required min="300" max="1500" value="650"></label>
      <label class="field">${this._html("Hold threshold (ms)")}<input type="number" id="threshold" required min="100" max="5000" value="600"></label>
      <label class="field">${this._html("Minimum gap (ms)")}<input type="number" id="gap" required min="0" max="200" value="50"></label></div>
      </details>
      <p role="status"></p><strong id="comparison" aria-live="polite"></strong>
      <p id="observed"></p><div id="signals" style="overflow-wrap:anywhere"></div>
      <p class="hint">${this._html("Software pairs are estimates. An ON and OFF edge may be one press.")}</p>
      <p class="hint">${this._html("Export before changing device or closing. Both modes share one report.")}</p><details id="report" hidden><summary>${this._html("Support report")}</summary><label><input type="checkbox" id="identify"> ${this._html("Include manufacturer, model and firmware")}</label><pre style="white-space:pre-wrap;overflow-wrap:anywhere"></pre>
      <p>${this._html("Check the report before sharing. Download it and attach it to a new GitHub issue. Include the model and firmware if known.")}</p>
      <button class="btn" id="download">${this._html("Export JSON")}</button>
      <a href="https://github.com/raimoren/ha-lightlayer/issues/new" target="_blank" rel="noopener noreferrer">${this._html("New GitHub issue")}</a></details></div>
      <footer class="import-footer"><button id="listen" disabled class="btn primary">${this._html("Start listening")}</button>
      <button id="stop" disabled class="btn">${this._html("Stop listening")}</button><button id="close" class="btn">${this._html("Close")}</button></footer>`;
    this.shadowRoot.append(dialog);
    const q=s=>dialog.querySelector(s),device=q('#device'),channel=q('#channel'),status=q('[role=status]'),signals=q('#signals');
    const report={version:this._backendVersion,attempts:[]};
    const mode=q('#mode'),step=q('#attempt'),next=q('#next-gesture');
    const names=Object.fromEntries(Array.from(step.options,o=>[o.value,o.text]));
    names.release=this._t("Release");
    const prompt=()=>{
      const guided=mode.value==='guided';
      step.parentElement.hidden=!guided;
      next.hidden=!guided;
      const done=report.attempts.some(a=>a.gesture===step.value);
      next.textContent=done?this._t("Next gesture"):this._t("Skip gesture");
      const instruction=step.value==='hold'?this._t("Hold for at least {0} ms, then release.",{0:q('#threshold').valueAsNumber}):names[step.value];
      q('#prompt').textContent=guided
        ? `${step.selectedIndex+1}/${step.length} · ${instruction} · ${this._t("Start listening, perform the gesture once and stop to review. Start again to retry.")}`
        : this._t("Start once and try any gestures. Times are relative to the first signal.");
    };
    const change=()=>{
      status.textContent=signals.textContent=q('#comparison').textContent='';
      prompt();
    };
    mode.onchange=step.onchange=channel.onchange=change;
    q('#threshold').oninput=prompt;
    next.onclick=()=>{
      if(step.selectedIndex===step.length-1){
        mode.value='free';step.selectedIndex=0;change();
        status.textContent=this._t("Guide finished. Review the shared report.");
      }else{step.selectedIndex++;change();}
    };
    prompt();
    for(const d of this._devices)device.add(new Option([d.name,d.model].filter(Boolean).join(' · ')||d.id,d.id));
    let active=null,timer,model={},current=null;
    const preview=()=>{
      q('pre').textContent=JSON.stringify(q('#identify').checked?{...report,model}:report,null,2);
    };
    q('#identify').onchange=preview;
    const failed=this._t("Unable to listen. Check device availability and other active tests.");
    const lock=busy=>{
      for(const field of dialog.querySelectorAll('select,input'))field.disabled=busy;
      next.disabled=busy;q('#download').disabled=busy;
      q('#listen').disabled=busy||!device.value;q('#stop').disabled=!busy;
    };
    device.onchange=async()=>{
      const device_id=device.value;
      q('#listen').disabled=true;channel.replaceChildren(new Option(this._t("Automatic inputs"),''));
      channel.parentElement.hidden=true;report.attempts=[];q('#identify').checked=false;q('#report').hidden=true;
      status.textContent=signals.textContent=q('pre').textContent='';
      step.selectedIndex=0;q('#observed').textContent='';change();
      if(!device_id)return;
      try{
        const info=await this._ws('device_info',{device_id});
        if(device.value!==device_id||!dialog.open)return;
        model={manufacturer:info.manufacturer,model:info.model,firmware:info.fingerprint?.firmware};
        if(info.tasmota_profile?.matches)for(const id of info.tasmota_inputs||[])channel.add(new Option(id,id));
        channel.parentElement.hidden=channel.options.length===1;
        q('#listen').disabled=false;
      }catch{if(device.value===device_id)status.textContent=failed;}
    };
    const render=(attempt,trace)=>{
      attempt.trace=trace;
      Object.assign(attempt,probeObservations(trace,attempt.threshold_ms));
      const labels={native:this._t("Reported by device"),estimate:this._t("Timing estimate")};
      const detected=attempt.observations;
      if(attempt.mode==='guided'){
        const matches=detected.filter(o=>o.gesture===attempt.gesture);
        const conflict=detected.some(o=>o.gesture!=='release'&&o.gesture!==attempt.gesture);
        attempt.result=!trace.events.length?'missing':matches.some(o=>o.source==='native')&&!conflict?'matched':
          matches.length?'possible':'unconfirmed';
        const results={missing:this._t("No signal observed"),matched:this._t("Gesture confirmed"),
          possible:this._t("Possible match"),unconfirmed:this._t("Gesture not confirmed")};
        q('#comparison').textContent=names[attempt.gesture]+' · '+results[attempt.result];
      }
      const all=report.attempts.flatMap(a=>a.observations||[]);
      const groups=[];
      for(const source of ['native','estimate',null]){
        const list=Object.keys(names).filter(g=>source?all.some(o=>o.source===source&&o.gesture===g):!all.some(o=>o.gesture===g));
        if(list.length)groups.push((labels[source]||this._t("Not observed"))+' — '+list.map(g=>names[g]).join(', '));
      }
      q('#observed').textContent=groups.join(' · ');
      const rows=detected.slice(-12).map(o=>[
        '+'+o.ms+' ms','#'+o.channel,names[o.gesture]||o.gesture,labels[o.source],
        o.duration_ms===undefined?'':o.duration_ms+' ms'].filter(Boolean).join(' · '));
      const lines=trace.events.slice(-12).map(e=>`+${e.ms} ms · #${e.channel} · ${e.kind} · ${e.action} → ${e.gesture}`);
      signals.replaceChildren();
      for(const text of [...rows,lines.length?this._t("Device signals")+' ('+trace.events.length+')':this._t("No signal observed"),...lines,
        ...trace.pairs.map(p=>`#${p.channel} ${p.edge==='both'?this._t("Both edges"):p.edge||''} · ${this._t("Native doubles")} ${p.native} · ${this._t("Software pairs")} ${p.software}`)]){
        const row=document.createElement('div');row.textContent=text;signals.append(row);
      }
      q('#report').hidden=false;preview();
    };
    const stop=async(message=this._t("Input test stopped"),finalRead=false)=>{
      const probe_id=active;
      if(!probe_id)return;
      active=null;clearTimeout(timer);q('#stop').disabled=true;
      if(finalRead&&current){
        try{
          const {trace}=await this._ws('learn_status',{probe_id});
          if(trace)render(current,trace);
        }catch{message=failed;}
      }
      current=null;
      try{await this._ws('learn_cancel',{probe_id});}catch{message=failed;}
      status.textContent=message;lock(false);prompt();
    };
    const close=()=>{this._stopProbe=null;void stop();dialog.remove();};
    this._stopProbe=close;dialog.oncancel=e=>{e.preventDefault();close();};
    q('#close').onclick=close;q('#stop').onclick=()=>stop(undefined,true);
    q('#listen').onclick=async()=>{
      if(active||!device.value||!q('#window').reportValidity()||!q('#threshold').reportValidity()||!q('#gap').reportValidity())return;
      const probe_id=active=Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');
      const args={device_id:device.value,test_only:true,probe_id,tasmota_input:channel.value,
        window_ms:q('#window').valueAsNumber,gap_ms:q('#gap').valueAsNumber,entity_behavior:q('#behavior').value};
      lock(true);signals.textContent='';status.textContent=this._t("Listening for input…");
      q('#comparison').textContent='';
      const attempt={mode:mode.value,gesture:mode.value==='free'?'all':step.value,threshold_ms:q('#threshold').valueAsNumber};
      const poll=async()=>{
        try{
          const {running,trace}=await this._ws('learn_status',{probe_id});
          if(active!==probe_id)return;
          if(!running)return stop();
          render(attempt,trace);
          if(trace.events.length>=300)return stop(this._t("Signal limit reached"));
          timer=setTimeout(poll,400);
        }catch{if(active===probe_id)await stop(failed);}
      };
      try{
        await this._ws('learn_start',args);
        if(active!==probe_id){await this._ws('learn_cancel',{probe_id});return;}
        current=attempt;report.attempts.push(attempt);await poll();
      }catch{if(active===probe_id)await stop(failed);}
    };
    q('#download').onclick=()=>{
      const a=document.createElement('a');a.download='lightlayer-switch.json';
      a.href=URL.createObjectURL(new Blob([q('pre').textContent],{type:'application/json'}));
      a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
    };
    dialog.showModal();
  },
  _bind(){
    this._bindMultis();this._bindBranches();
    this.shadowRoot.querySelectorAll('[data-expose-gestures]').forEach(x=>x.addEventListener('change',()=>this._setGestureExposure(x.dataset.exposeGestures,x.checked)));
    this.shadowRoot.querySelectorAll('[data-gesture-mode]').forEach(x=>x.addEventListener('change',()=>this._setGestureExposure(x.dataset.gestureMode,true,x.value)));
    this.shadowRoot.querySelectorAll('[data-action]').forEach(x=>x.addEventListener('click',()=>this._act(x.dataset.action,x).catch(e=>{this._error=this._t("Action failed: {0}",{0:String(e.message||e)});this._render();})));
    this._bindStateCombos();this._bindRuleConditions();this.shadowRoot.querySelectorAll('[data-recipe-update-key]').forEach(x=>x.onchange=()=>{const r=this._recipeUpdateReview;if(!r)return;if(x.checked)r.selected.add(x.dataset.recipeUpdateKey);else r.selected.delete(x.dataset.recipeUpdateKey);this._render();});this._bindControls();this._bindLights();this.shadowRoot.querySelectorAll('[data-live-filter]').forEach(b=>b.addEventListener('click',()=>{this._liveFilter=b.dataset.liveFilter;this._updateLive();}));this._bindBehaviorMenu();this._bindVisibility();this._bindGuide();this._bindStarter();this._bindCharts();this._bindBuilder();this._bindInsights();this.shadowRoot.querySelectorAll('.picker[data-picker]').forEach(wrapper=>this._bindPicker(wrapper));
    const grouping=this.shadowRoot.querySelector('[data-overview-grouping]');
    if(grouping)this._bindOverviewGroups(grouping.value);
    if(grouping)grouping.onchange=()=>{
      const key=this._overviewPreference();
      this._groupPreferences.set(key,grouping.value);
      try{localStorage.setItem(key,grouping.value);}catch{}
      this._render();
    };
    this.shadowRoot.querySelectorAll('[data-view-filter]').forEach(bar=>{bar.querySelectorAll('input,select').forEach(x=>x.addEventListener(x.tagName==='INPUT'?'input':'change',()=>this._applyViewFilter(bar)));this._applyViewFilter(bar);});
    this.shadowRoot.querySelectorAll('[data-import-controller]').forEach(x=>x.addEventListener('change',()=>this._importBackup(x)));
    if(this._mode==='device-library')this._mountDevices(this.shadowRoot.querySelector('[data-device-browser]'),this._libraryKind||'light');
    this.shadowRoot.querySelectorAll('[data-global]').forEach(x=>x.addEventListener('click',()=>{if(x.dataset.libraryTab)this._switchLibraryTab=x.dataset.libraryTab;this._global(x.dataset.global);}));
    this.shadowRoot.querySelectorAll('[data-zone]').forEach(x=>x.addEventListener('click',()=>this._chooseZone(x.dataset.zone)));
    this.shadowRoot.querySelector('[data-draft-graph]')?.addEventListener('click',e=>{const b=e.target.closest('[data-graph-jump]');if(!b)return;const el=this.shadowRoot.getElementById(b.dataset.graphJump);if(!el)return;for(let p=el;p;p=p.parentElement){if(p.tagName==='DETAILS')p.open=true;}el.scrollIntoView({behavior:'smooth',block:'start'});el.classList.remove('jump-highlight');void el.offsetWidth;el.classList.add('jump-highlight');el.addEventListener('animationend',()=>el.classList.remove('jump-highlight'),{once:true});});
    this.shadowRoot.querySelector('[data-create-from]')?.addEventListener('change',e=>this._chooseCreation(e.target.value));
    this.shadowRoot.querySelectorAll('[data-map-id]').forEach(x=>x.onchange=()=>this._creation.map.set(x.dataset.mapId,x.value));
    this.shadowRoot.querySelectorAll('[data-scroll]').forEach(x=>x.addEventListener('click',()=>{const el=this.shadowRoot.getElementById(x.dataset.scroll);if(!el&&this._wizardStep!=null&&x.dataset.scroll==='lightlayer-inputs'){this._wizardGo(2);return;}if(el){for(let p=el;p;p=p.parentElement){if(p.tagName==='DETAILS')p.open=true;}el.scrollIntoView({behavior:'smooth',block:'start'});}}));

    this.shadowRoot.getElementById('em-prefix')?.addEventListener('input',e=>{this._renamePrefix=e.target.value;});
    this.shadowRoot.getElementById('em-suffix')?.addEventListener('input',e=>{this._renameSuffix=e.target.value;});
    this.shadowRoot.querySelectorAll('[data-rename-select]').forEach(x=>x.addEventListener('change',()=>{this._renameSelection=(this._renameSelection||[]).filter(id=>id!==x.dataset.renameSelect);if(x.checked&&this._renameSelection.length<25)this._renameSelection.push(x.dataset.renameSelect);this._render();}));
    const emSearch=this.shadowRoot.getElementById('em-search');emSearch?.addEventListener('input',()=>{this._entityQuery=emSearch.value;const pos=emSearch.selectionStart;this._render();const e=this.shadowRoot.getElementById('em-search');e?.focus();e?.setSelectionRange(pos,pos);});
    this.shadowRoot.getElementById('em-domain')?.addEventListener('change',e=>{this._entityDomain=e.target.value;this._render();});
    this.shadowRoot.getElementById('em-name')?.addEventListener('input',e=>{if(this._entityEdit)this._entityEdit.name=e.target.value;});
    this.shadowRoot.getElementById('em-target')?.addEventListener('input',e=>{if(this._entityEdit)this._entityEdit.targetId=e.target.value;});
    this.shadowRoot.getElementById('em-repair')?.addEventListener('input',e=>{if(this._entityEdit)this._entityEdit.repairFrom=e.target.value;});
    this.shadowRoot.getElementById('em-id')?.addEventListener('change',e=>{if(this._entityEdit)this._entityEdit.renameId=e.target.checked;});
    this._updateSleepStatus();
    this.shadowRoot.querySelectorAll('[data-threshold-mode]').forEach(x=>x.addEventListener('change',()=>this._switchThreshold(x)));
    this.shadowRoot.querySelectorAll('[data-lux-field]').forEach(x=>x.addEventListener('change',()=>{
      const scope=x.dataset.scheduleScope,v=this._periodSettings(scope);
      v[x.dataset.luxField]=x.type==='number'&&x.value!==''?Number(x.value):x.value;
      this._periodChanged(scope);
    }));
    this.shadowRoot.querySelectorAll('[data-period-field]').forEach(x=>x.addEventListener('change',()=>{
      const scope=x.dataset.scheduleScope;
      if(!this._periodSettings(scope))return;
      const model=this._chartModel(scope),index=Number(x.dataset.period),p={...model.rows[index]};
      if(x.dataset.periodField==='anchor'&&p.anchor!==x.value){
        if(x.value==='daylight'){
          const [h,m]=this._resolvedClock(p).split(':').map(Number);
          p.offset=this._dayPercent(h*60+m);
        }else if(p.anchor==='daylight')p.offset=0;
      }
      p[x.dataset.periodField]=x.type==='number'?num(x.value):x.value;
      this._writePoint(model,index,p);
    }));

    this.shadowRoot.querySelectorAll('[data-field]').forEach(x=>x.addEventListener('change',()=>{
      if(x.dataset.field==='name'&&this._zoneKey&&!this._draft.standalone)return;
      if(this._roomLedger?.draft===this._draft&&x.dataset.field!=='area_id'){
        this._roomLedger.applied.delete(x.dataset.field);
        this._roomLedger.edited.add(x.dataset.field);
      }
      if(x.dataset.field==='area_id')this._setAreaSelection(x.value);
      else this._draft[x.dataset.field]=x.type==='checkbox'?x.checked:x.type==='number'?num(x.value):x.type==='time'?x.value+':00':x.value;
      this._dirty=true;
      if(x.dataset.field==='lighting_type')this._error='';
      if(x.dataset.field==='keep_relay_power'){
        const preview=this.shadowRoot.querySelector('.wiring-preview');
        if(preview)preview.outerHTML=this._wiringPreview();
      }
      // These scalar values affect only the saved settings, never the light preview.
      if(['verify_attempts','verify_timeout','verify_brightness_tolerance','verify_kelvin_tolerance','scheme_hold_minutes'].includes(x.dataset.field)){
        this._syncSaveBar();
        return;
      }
      if(x.dataset.field==='verify_outputs'||x.dataset.field==='scheme_resume'){
        const verify=x.dataset.field==='verify_outputs';
        const group=this.shadowRoot.querySelector(verify?'[data-verification-fields]':'[data-hold-fields]');
        if(group){
          group.hidden=verify?!x.checked&&!(this._draft.lights.length&&this._externalModes().includes('enforce')):x.value!=='timed';
          this._syncSaveBar();
          return;
        }
      }
      if(['hide_managed_lights','hide_managed_relays','area_id','entity_behavior','lighting_type','scheme_id','schedule_mode','set_color_temperature','default_when_enabled','verify_outputs','scheme_resume','external_policy','external_on','external_off','external_brightness','external_temperature'].includes(x.dataset.field))this._render();else this._updateSave();}));
    this.shadowRoot.querySelectorAll('[data-recipe-policy]').forEach(x=>x.addEventListener('change',()=>{
      const link=(this._draft.recipe_links||[]).find(l=>l.group===x.dataset.recipePolicy);if(!link)return;
      if(x.value==='auto'&&!window.confirm(this._t("Automatically apply compatible library mapping updates when the overview or switch library is opened? The controller may reload and active timers may stop."))){x.value=link.policy;return;}
      link.policy=x.value;this._dirty=true;this._updateSave();
    }));
    this.shadowRoot.querySelectorAll('[data-long-ms]').forEach(x=>x.onchange=()=>{
      const v=Number(x.value);
      if(!Number.isInteger(v)||v!==0&&(v<100||v>5000)){x.setCustomValidity(this._t("Enter 0 or 100–5000 ms."));x.reportValidity();return;}
      this._draft.sources[Number(x.dataset.longMs)].long_press_ms=v;this._dirty=true;this._render();
    });
    this.shadowRoot.querySelectorAll('[data-press-edge]').forEach(x=>x.addEventListener('change',()=>{this._draft.sources[Number(x.dataset.pressEdge)].press_edge=x.value;this._dirty=true;this._render();}));
    this.shadowRoot.querySelectorAll('[data-behavior-path]').forEach(x=>x.addEventListener('change',()=>{const r=this._draft[x.dataset.behaviorScope][Number(x.dataset.behaviorIndex)];const path=x.dataset.behaviorPath.split('.');const parent=path.slice(0,-1).reduce((obj,k)=>obj[k],r);const key=path.at(-1);if(x.dataset.behaviorScope==='rules'&&x.dataset.behaviorPath==='action.brightness_mode'){if(this._setBrightnessMode(r,x.value))this._dirty=true;this._render();return;}if(x.dataset.behaviorScope==='rules'&&x.dataset.behaviorPath==='action.type'&&x.value==='brightness_step'&&['brightness_step','smart_hold'].includes(r.action.type))return;if(x.dataset.behaviorScope==='rules'&&['trigger.source','trigger.gesture'].includes(x.dataset.behaviorPath)){this._setPhysicalTrigger(r.trigger,this._draft.sources,false,key,x.value);this._dirty=true;this._render();return;}if(x.dataset.behaviorScope==='rules'&&parent===r.action&&r.action.type==='brightness_step'&&['direction','step_pct'].includes(key)){this._setBrightnessField(r.action,key,key==='step_pct'?num(x.value):x.value);}else parent[key]=x.type==='checkbox'?x.checked:x.type==='number'?num(x.value):x.value;if(x.dataset.behaviorScope==='rules'&&x.dataset.behaviorPath==='trigger.type'){const v=x.value;r.trigger={type:v,...(v==='input'?this._newPhysicalTrigger(this._draft.sources,false):v==='entity'?{entity_id:'',to:''}:v==='numeric'?{entity_id:'',compare:'below',threshold:10}:v==='time'?{at:'07:00'}:v==='home_mode'?{mode:'home'}:{event_type:'custom_event'})};}if(x.dataset.behaviorScope==='rules'&&x.dataset.behaviorPath==='trigger.entity_id'&&r.trigger.type==='entity'){r.trigger.to='';}if(x.dataset.behaviorScope==='rules'&&x.dataset.behaviorPath==='action.type'){r.action=this._newLocalAction(x.value);}if(path[0]==='extra_actions'&&key==='type')r.extra_actions[path[1]]=this._newLocalAction(x.value);this._dirty=true;if(path[0]==='extra_actions'||['automation_entity','scene_entity','script_entity','behavior_id'].includes(key)||['enabled','trigger','trigger.type','trigger.entity_id','trigger.source','trigger.gesture','action.type','action.direction','condition','effect','change_color_temp','wake_target','hold_mode','color_mode','lux_entity','target','motion_adaptive','lux_fallback','motion_match'].includes(x.dataset.behaviorPath)||x.dataset.behaviorPath.endsWith('.condition')){this._render();}else this._updateSave();}));
    this.shadowRoot.querySelectorAll('[data-cap-id]').forEach(x=>x.onchange=()=>{
      const id=x.dataset.capId,key=x.dataset.capKey,t=this._draft.per_light[id]??={};
      if(x.value==='auto')delete t[key];else t[key]=x.value==='yes';
      if(!Object.keys(t).length)delete this._draft.per_light[id];
      this._dirty=true;this._render();
      this.shadowRoot.getElementById('caps-'+id)?.querySelector('[data-cap-key="'+key+'"]')?.focus();
    });
    this.shadowRoot.querySelectorAll('[data-tuning]').forEach(x=>x.addEventListener('change',()=>{
      const ent=x.dataset.tuning,key=x.dataset.tuneKey;
      this._draft.per_light[ent]??={};if(x.value==='')delete this._draft.per_light[ent][key];
      else this._draft.per_light[ent][key]=key==='fade_strategy'?x.value:num(x.value);
      this._dirty=true;this._updateSave();}));
    this._bindRoles();
    this.shadowRoot.querySelectorAll('[id^="ent-"]').forEach(x=>x.addEventListener('change',()=>{
      this._draft[x.id.substring(4)]=x.value;this._dirty=true;this._updateSave();}));
    this.shadowRoot.querySelectorAll('[data-rule-field]').forEach(x=>x.addEventListener('change',()=>{
      const r=this._sharedRules[this._editRule];if(!r)return;const key=x.dataset.ruleField;if(key==='brightness_mode')return;
      const v=key==='threshold'&&x.type!=='number'?x.value:['debounce','cooldown','threshold','brightness_pct','kelvin','transition','step_pct','step_kelvin'].includes(key)?num(x.value):x.value;
      if(key==='name')r.name=v;
      else if(key==='type'){
        r.trigger= {type:v,...(v==='media'?{entity_id:'',media_source:'',playback:'playing',debounce:1,restore:false}:v==='input'?this._newPhysicalTrigger(this._ruleSources.map(x=>x.source),true):v==='entity'?{entity_id:'',to:''}:v==='numeric'?{entity_id:'',compare:'below',threshold:10}:v==='time'?{at:'07:00'}:v==='home_mode'?{mode:'home'}:{event_type:'custom_event'})};this._render();
      }else if(key==='restore'){r.trigger.restore=v==='true';}
      else if(key==='playback'){r.trigger.playback=v;if(['idle','off'].includes(v))r.trigger.restore=false;this._render();}
      else if(key==='action'){
        if(r.trigger.type==='media'&&['scene','relay_on','relay_off'].includes(v))r.trigger.restore=false;
        if(['scene','relay_on','relay_off'].includes(v))delete r.all_lights;
        r.action={type:v,...(v==='profile'?{profile:'night',brightness_pct:0,kelvin:0,transition:-1}:v==='on'?{brightness_pct:0,kelvin:0,transition:-1}:v==='scene'?{scene_entity:''}:v.startsWith('relay_')?{relay_entity:''}:{})};this._render();
      }else if(['period','light_state','cooldown','home_mode'].includes(key))r.when[key]=v;
      else if(r.action.type==='brightness_step'&&['direction','step_pct'].includes(key))this._setBrightnessField(r.action,key,v);
      else if(['brightness_pct','kelvin','transition','profile','scene_entity','relay_entity','step_pct','step_kelvin'].includes(key))r.action[key]=v;
      else if(['source','gesture'].includes(key)&&r.trigger.type==='input'){this._setPhysicalTrigger(r.trigger,this._ruleSources.map(x=>x.source),true,key,v);this._render();}
      else {r.trigger[key]=v;if(key==='entity_id'&&r.trigger.type==='entity'){r.trigger.to='';this._render();}}
      this._markSharedDirty();
    }));
    this.shadowRoot.querySelector('[data-rule-all]')?.addEventListener('change',e=>{
      const r=this._sharedRules[this._editRule];
      if(e.target.checked){r.all_lights=true;r.targets=[];}else delete r.all_lights;
      this._markSharedDirty();this._render();
    });
    const expose=this.shadowRoot.querySelector('[data-rule-expose]');
    expose?.addEventListener('change',()=>{
      this._sharedRules[this._editRule].expose_switch=expose.checked;this._markSharedDirty();});
    const ren=this.shadowRoot.querySelector('[data-rule-enabled]');if(ren)ren.addEventListener('change',()=>{
      this._sharedRules[this._editRule].enabled=ren.checked;this._markSharedDirty();});
    const presetName=this.shadowRoot.querySelector('[data-preset-name]');if(presetName)presetName.addEventListener('change',()=>{
      this._sharedProfiles[this._editPreset].name=presetName.value;this._markSharedDirty();});
    if(this._mode==='profiles')this._sharedSupport();
    this.shadowRoot.querySelectorAll('[data-preset-field]').forEach(x=>x.addEventListener('change',()=>{
      const p=this._sharedProfiles[this._editPreset];if(!p)return;const k=x.dataset.presetField;
      p.settings[k]=x.type==='checkbox'?x.checked:x.type==='number'?num(x.value):x.type==='time'?x.value+':00':x.value;
      this._markSharedDirty();if(['schedule_mode','set_color_temperature','profile_apply_mode'].includes(k))this._render();else {const el=this.shadowRoot.querySelector('[data-preset-schedule]');if(el)el.innerHTML=this._schedulePreview({...this._defaults,...p.settings});}}));
    this.shadowRoot.querySelectorAll('[data-manual-preset]').forEach(x=>{x.addEventListener('input',()=>{if(this._manualPreset)this._manualPreset[x.dataset.manualPreset]=x.value;});if(x.dataset.manualPreset==='kind')x.addEventListener('change',()=>{if(this._manualPreset){this._manualPreset.domain=x.value==='entity'?'binary_sensor':'';if(x.value==='entity')this._manualPreset.gesture='single';this._render();}});});
    const converterFilter=this.shadowRoot.getElementById('converter-filter');converterFilter?.addEventListener('change',()=>{this._converterFilter=converterFilter.value;this._converterPage=0;this._converterInstalledPage=0;this._render();const models=this.shadowRoot.getElementById('bundled-converter-models');if(models)models.open=true;});
    const converterSearch=this.shadowRoot.getElementById('converter-search');converterSearch?.addEventListener('input',()=>{this._converterQuery=converterSearch.value;this._converterPage=0;this._converterInstalledPage=0;const pos=converterSearch.selectionStart;this._render();const e=this.shadowRoot.getElementById('converter-search');const models=this.shadowRoot.getElementById('bundled-converter-models');if(models&&this._converterQuery)models.open=true;e?.focus();e?.setSelectionRange(pos,pos);});
    const inventorySearch=this.shadowRoot.getElementById('inventory-search');inventorySearch?.addEventListener('input',()=>{this._inventoryQuery=inventorySearch.value;const pos=inventorySearch.selectionStart;this._render();const e=this.shadowRoot.getElementById('inventory-search');e?.focus();e?.setSelectionRange(pos,pos);});
    const inventoryFilter=this.shadowRoot.getElementById('inventory-filter');inventoryFilter?.addEventListener('change',()=>{this._inventoryFilter=inventoryFilter.value;this._render();});
    const catalogProvider=this.shadowRoot.getElementById('catalog-provider');catalogProvider?.addEventListener('change',()=>{this._catalogProvider=catalogProvider.value;this._catalogPage=0;this._render();});
    const librarySearch=this.shadowRoot.getElementById('switch-library-search');librarySearch?.addEventListener('input',()=>{this._libraryQuery=librarySearch.value;this._catalogPage=0;const pos=librarySearch.selectionStart;this._render();const e=this.shadowRoot.getElementById('switch-library-search');e?.focus();e?.setSelectionRange(pos,pos);});
    for(const id of ['tasmota-type','tasmota-behavior','tasmota-polarity']){const el=this.shadowRoot.getElementById(id);if(el)el.addEventListener('change',()=>{const choice=this._tasmotaSelections();if(id==='tasmota-type')choice.behavior=choice.switch_type==='momentary'?'dimmer':'toggle';this._tasmotaChoice=choice;this._tasmotaPlan=null;this._render();});}
    const tasmotaConsole=this.shadowRoot.getElementById('tasmota-console');if(tasmotaConsole)tasmotaConsole.addEventListener('input',()=>{this._tasmotaConsole=tasmotaConsole.value;});
    for(const channel of ['l1','l2']){const target=this.shadowRoot.getElementById('aqara-t2-light-'+channel);if(target)target.addEventListener('change',()=>{if(this._aqaraTargets?.id!==this._deviceId)this._aqaraTargets={id:this._deviceId};this._aqaraTargets[channel]=target.value;});}
    const aqaraType=this.shadowRoot.getElementById('aqara-t2-type');if(aqaraType)aqaraType.addEventListener('change',()=>{if(this._busy||this._learning)return;this._aqaraChoice={id:this._deviceId,type:aqaraType.value};this._render();});
    const mapping=this.shadowRoot.getElementById('setup-mapping');if(mapping)mapping.addEventListener('change',()=>{this._setupChoice={draft:this._draft,device:this._deviceId,id:mapping.value};this._render();});
    const dev=this.shadowRoot.getElementById('learn-device');if(dev)dev.addEventListener('change',()=>{if(this._busy||this._learning)return;this._error='';this._inventoryReviewDevice='';this._setupChoice=null;this._deviceId=dev.value;this._tasmotaConsole='';this._tasmotaReview=null;this._tasmotaPlan=null;this._tasmotaChoice=null;this._tasmotaAutoDevice='';this._tasmotaReadState=null;this._tasmotaReadError='';this._tasmotaNeedsRead=false;this._tasmotaCompletion=null;this._tasmotaRolloutOrigin=null;this._tasmotaRelatedErrors={};this._tasmotaWizardOpen='';if(this._recipeUpdateReview?.tasmotaReview){this._recipeUpdateRequest=null;this._recipeUpdateReview=null;}this._firmwareRetest=null;this._remoteRole='';this._deviceInfo=null;this._doubleTest=null;this._inputCalibration=[];this._guidedResult=null;this._render();if(this._deviceId)this._scan();});
    const entry=this.shadowRoot.getElementById('entry-select');if(entry)entry.addEventListener('change',()=>{
      if(!this._guardEdits()){entry.value=this._entryId;return;}
      this._wizardStep=null;this._wizardResumeStep=null;this._starterData=null;this._newScheme='';this._tour=false;this._entryId=entry.value;this._resetLightsSelection();this._visibilityDraft=null;this._visibilityDirty=false;this._visibilityZone='';this._mapFocus='';this._mapArea='';this._simResult=null;this._sharedRules=this._clone(this._entry?.shared_behaviors||[]);this._sharedProfiles=this._clone(this._entry?.lighting_schemes||[]);this._sharedDirty=false;if(this._mode==='zone'&&this._draft?.standalone)this._mode='standalone';const first=this._zones[0];this._zoneKey=first?.key||'';this._draft=this._makeDraft(first);this._dirty=false;this._recipeUpdateReview=null;this._recipeUpdateRequest=null;this._render();if(['dashboard','switch-library'].includes(this._mode))this._refreshRecipeAvailability();});
  }
,
  // Wake-up times originate in HA, which may be in a different time zone than the browser.
  _wakeTime(value){
    const stamp=Date.parse(value||'');
    if(!Number.isFinite(stamp))return '';
    const language=this._locale.language,timeZone=this._hass?.config?.time_zone;
    const key=language+'|'+timeZone;
    if(this._wakeClock?.key!==key){
      const format={dateStyle:'short',timeStyle:'short'};
      let clock;
      try{clock=new Intl.DateTimeFormat(language,{...format,timeZone});}
      catch{clock=new Intl.DateTimeFormat(language,format);}
      this._wakeClock={key,clock};
    }
    return this._wakeClock.clock.format(stamp);
  },
  _wakeStatus(b,rule){
    const labels={
      holding:this._t("Holding wake-up values"), scheduled:this._t("Scheduled"), running:this._t("Running now"), waiting:this._t("Waiting for trigger"),
      disabled:this._t("Disabled"), unavailable:this._t("Unavailable"), missed:this._t("Missed"),
      skipped:this._t("Skipped"), completed:this._t("Completed"), cancelled:this._t("Cancelled"), failed:this._t("Failed"),
      invalid_alarm:this._t("Invalid alarm time"), source_unavailable:this._t("Trigger source unavailable"),
      start_missed:this._t("Fade start already passed"), alarm_elapsed:this._t("Alarm time already passed"),
      alarm_changed:this._t("Alarm changed"), alarm_cancelled:this._t("Alarm cancelled"),
      another_behavior_active:this._t("Another behavior is active"), startup_state_unknown:this._t("Initial light state unknown"),
      manual_override:this._t("Manual override"), lights_already_on_or_unavailable:this._t("Light already on or unavailable"),
      no_dimmable_light:this._t("No dimmable light available"), power_not_ready:this._t("Supply relay not ready"),
      output_unavailable:this._t("Output unavailable"), output_failed:this._t("Output command failed"),
      physical:this._t("Physical switch"), virtual_light:this._t("HA control"), external_service:this._t("External control"),
      superseded:this._t("Replaced by another behavior"), unload:this._t("Integration stopped"), interrupted:this._t("Interrupted")
    };
    const title=key=>Object.hasOwn(labels,key)?labels[key]:'';
    const source=rule?.trigger==='sunrise'?this._t("Sunrise"):rule?.trigger==='sunset'?this._t("Sunset"):
      rule?.entity_id?this._entityName(rule.entity_id):'';
    const start=this._wakeTime(b.start),alarm=this._wakeTime(b.alarm);
    const lines=[[title(b.status),title(b.reason),source].filter(Boolean).join(' · ')];
    if(start||alarm)lines.push([start&&this._t("Fade start {0}",{0:start}),alarm&&this._t("Target {0}",{0:alarm})].filter(Boolean).join(' · '));
    if(b.last_outcome){
      const same=b.last_outcome===b.status||b.status==='missed'&&b.last_outcome==='skipped';
      const when=this._wakeTime(b.last_at);
      if(same&&b.last_reason===b.reason){
        if(when)lines[0]+=' · '+when;
      }else{
        const result=[title(b.last_outcome),title(b.last_reason),when].filter(Boolean);
        if(result.length)lines.push(this._t("Last result: {0}",{0:result.join(' · ')}));
      }
    }
    return lines.join('\n');
  },
  _wakeOverview(z,attrs){
    if(attrs.channel!==z.key||!Array.isArray(attrs.behaviors))return '';
    return attrs.behaviors.filter(b=>b.type==='wake_up'&&b.status).map(b=>{
      const rule=(z.behaviors||[]).find(r=>r.id===b.id&&r.type==='wake_up');
      return `<div class="live-detail wake-status"><b>${esc(b.name)}</b> · ${esc(this._wakeStatus(b,rule))}</div>`;
    }).join('');
  },
  _wakeTestReason(reason){
    const labels={
      not_saved:this._t("Enable the wake-up and save the light before testing it."),
      busy:this._t("Check that management is active and no effect or alarm is due to run."),
      power_off:this._t("The supply relay must already be on."),
      unavailable:this._t("Output unavailable"),
      not_dimmable:this._t("This output cannot be dimmed."),
      already_on:this._t("Turn the light off before testing it."),
      unsupported:this._t("This output does not support a live test.")
    };
    return Object.hasOwn(labels,reason)?labels[reason]:this._t("Could not verify the test settings. Close this dialog and try again.");
  },
  async _liveWakeTest(button){
    const rule=this._draft?.behaviors?.[Number(button.dataset.index)];
    if(rule?.type!=='wake_up'||this._busy||this._learning||this._dismissWakeTest||!this._hass?.user?.is_admin)return;
    const identity={entry_id:this._entryId,light_key:this._zoneKey,behavior_id:rule.id};
    const call=(action,args)=>this._ws('wake_test',{...identity,action,...args});
    const dialog=document.createElement('dialog');
    dialog.className='import-dialog wake-test';
    dialog.setAttribute('aria-labelledby','wake-test-title');
    dialog.innerHTML=`
      <header class="import-header"><h2 id="wake-test-title">${this._html("Test on real lights")}</h2>
        <p class="hint">${esc(this._draft.name)} · ${esc(rule.name)}</p></header>
      <div class="import-body">
        <p class="hint">${rule.wake_target==='profile'?this._html("Profile at the end of the fade"):this._html("Fixed values")}</p>
        <div data-wake-plan></div>
        <p data-wake-result role="status">${this._html("Checking lights…")}</p>
      </div>
      <footer class="import-footer">
        <button type="button" class="btn" data-wake-close autofocus>${this._html("Close")}</button>
        <button type="button" class="btn primary" data-wake-start hidden>${this._html("Start live test")}</button>
        <button type="button" class="btn danger" data-wake-stop hidden>${this._html("Stop test")}</button>
      </footer>`;
    const result=dialog.querySelector('[data-wake-result]'),start=dialog.querySelector('[data-wake-start]');
    const stop=dialog.querySelector('[data-wake-stop]'),close=dialog.querySelector('[data-wake-close]');
    let testId, poll, sequence=0, stopping=false, disposed=false;
    const checkLights=this._t("Check the lights. They may still be on.");
    const current=()=>!disposed&&dialog.isConnected&&dialog.open;
    const update=async action=>{
      clearTimeout(poll);
      const request=++sequence;
      try{
        const reply=await call(action,{test_id:testId});
        // A status read may finish after Stop has already been sent.
        if(!current()||request!==sequence)return;
        if(reply.test_id!==testId)throw new Error();
        if(reply.state==='running'||reply.state==='stopping'){
          const label=reply.state==='running'?this._t("Running now"):this._t("Stopping test…");
          if(result.textContent!==label)result.textContent=label;
          poll=setTimeout(()=>update('status'),800);
          return;
        }
        const outcomes={completed:this._t("Completed"),cancelled:this._t("Cancelled"),interrupted:this._t("Interrupted")};
        const state=Object.hasOwn(outcomes,reply.state)?outcomes[reply.state]:this._t("Failed");
        result.textContent=state+' · '+(reply.restored?this._t("Test lights switched off."):checkLights);
        testId=null;
        stop.hidden=true;
        close.focus();
      }catch{
        if(!current()||request!==sequence)return;
        result.textContent=this._t("Could not confirm the test status.")+' '+checkLights;
        stopping=false;
        stop.disabled=false;
      }
    };
    const requestStop=()=>{
      stopping=true;
      stop.disabled=true;
      result.textContent=this._t("Stopping test…");
      if(testId)void update('stop');
    };
    const dismiss=()=>{
      if(disposed)return;
      disposed=true;
      clearTimeout(poll);
      window.removeEventListener('pagehide',dismiss);
      if(testId&&!stopping)requestStop();
      dialog.remove();
      this._dismissWakeTest=null;
    };
    this._dismissWakeTest=dismiss;
    window.addEventListener('pagehide',dismiss);
    stop.onclick=requestStop;
    close.onclick=()=>dialog.close();
    dialog.onclose=dismiss;
    this.shadowRoot.append(dialog);
    dialog.showModal();
    if(this._dirty||!identity.light_key||!rule.id||rule.enabled===false){
      result.textContent=this._wakeTestReason('not_saved');
      return;
    }
    let plan;
    try{plan=await call('preview');}
    catch{result.textContent=this._wakeTestReason();return;}
    if(!current())return;
    const targets=Array.isArray(plan?.targets)?plan.targets:[];
    // Never enable a live test if the server could not describe every output.
    const complete=t=>t?.entity_id&&(t.reason||
      Number.isFinite(t.start_brightness)&&Number.isFinite(t.end_brightness)&&
      (t.start_kelvin===null&&t.end_kelvin===null||Number.isFinite(t.start_kelvin)&&Number.isFinite(t.end_kelvin)));
    if(!targets.every(complete)){result.textContent=this._wakeTestReason();return;}
    const showTarget=t=>{
      const name=this._entityName(t.entity_id);
      const colors=t.start_kelvin!=null&&t.end_kelvin!=null
        ?`${esc(t.start_kelvin)} → ${esc(t.end_kelvin)} K`:this._html("Keep current color");
      return `<div class="wake-test-target"><b>${esc(name)}</b> <span class="small">${esc(t.entity_id)}</span>
        ${t.reason?`<div>${esc(this._wakeTestReason(t.reason))}</div>`:`
          <div>${this._html("Brightness")} · ${esc(t.start_brightness)}% → ${esc(t.end_brightness)}%</div>
          <div>${this._html("Color temperature")} · ${colors}</div>`}</div>`;
    };
    dialog.querySelector('[data-wake-plan]').innerHTML=targets.map(showTarget).join('');
    if(plan?.ready!==true||plan.reason||!plan.plan_id||!targets.length||targets.some(t=>t.reason)||!Number.isFinite(plan.duration)||plan.duration<=0){
      result.textContent=targets.some(t=>t.reason&&(!plan.reason||t.reason===plan.reason))
        ?this._t("All lights must be powered, dimmable and switched off."):this._wakeTestReason(plan?.reason);
      return;
    }
    result.textContent=this._t("The lights above will fade up over {0} seconds. Manual control takes priority. The test only switches off lights it still controls and leaves your alarm unchanged. Automations that monitor these lights may run.",{0:plan.duration});
    start.hidden=false;
    start.onclick=async()=>{
      if(!current()||start.hidden||this._dirty||!this._hass?.user?.is_admin)return;
      start.hidden=true;
      stop.hidden=false;
      stop.focus();
      result.textContent=this._t("Starting test…");
      try{
        const reply=await call('start',{plan_id:plan.plan_id,confirm:true});
        if(!reply?.test_id)throw new Error();
        testId=reply.test_id;
        if(!current()||stopping)requestStop();
        else void update('status');
      }catch{
        result.textContent=this._wakeTestReason()+' '+checkLights;
        stop.hidden=true;
      }
    };
  },
  async _previewWake(button){
    let rule=this._draft?.behaviors?.[Number(button.dataset.index)];
    if(rule?.type!=='wake_up'||this._busy||this.shadowRoot.querySelector('.wake-preview'))return;
    const inputs=button.closest('.behavior-card').querySelectorAll('input[type=number][data-behavior-path]');
    for(const input of inputs){
      if(!input.value||!input.checkValidity()){
        input.required=true;
        input.reportValidity();
        return;
      }
    }
    rule={...rule};
    if(rule.wake_target==='profile'){
      const {settings}=this._effectiveFadeSettings(this._draft);
      const schedule=Object.fromEntries(Object.entries(settings).filter(([k])=>/^(schedule_|day_|evening_|night_|set_color_temperature$)/.test(k)));
      button.disabled=true;
      try{
        const resolved=await this._ws('wake_target',{entry_id:this._entryId,rule,schedule});
        if(!button.isConnected)return;
        Object.assign(rule,resolved);
      }catch{
        this._error=this._t("Cannot resolve the wake-up target. Check the alarm and lighting profile.");
        this._render();return;
      }finally{button.disabled=false;}
    }
    const duration=rule.duration_minutes*60;
    const targets=(this._draft.lights||[]).map(id=>this._entityName(id)).join(', ');
    const dialog=document.createElement('dialog');
    dialog.className='import-dialog wake-preview';
    dialog.setAttribute('aria-labelledby','wake-preview-title');
    dialog.innerHTML=`
      <div class="import-header"><h2 id="wake-preview-title">${this._html("Wake-up simulation")}</h2>
        <p class="hint">${esc(rule.name)} · ${esc(targets||this._t("No outputs"))} · ${rule.wake_target==='profile'?this._html("Profile at the end of the fade"):this._html("Fixed values")}</p></div>
      <div class="import-body">
        <p class="hint">${this._html("The draft fade plays in 10 seconds. Values are shown before per-light adjustments. Lights and alarms stay unchanged.")}</p>
        <div class="inline"><b class="grow">${this._html("Brightness")}</b><strong data-wake-values></strong></div>
        <progress max="100" aria-label="${this._html("Brightness")}"></progress>
        <div class="inline"><label for="wake-preview-time" class="grow">${this._html("Simulated time")}</label><span data-wake-time></span></div>
        <input id="wake-preview-time" type="range" min="0" max="${esc(duration)}" value="0">
      </div>
      <div class="import-footer"><button class="btn" type="button" data-wake-play></button>
        <button class="btn primary" type="button" data-wake-close>${this._html("Close")}</button></div>`;
    const slider=dialog.querySelector('input'),play=dialog.querySelector('[data-wake-play]');
    const clock=sec=>Math.floor(sec/60)+':'+String(Math.floor(sec%60)).padStart(2,'0');
    // Match sunrise_progress and sunrise_values, including Python's ties-to-even rounding.
    const round=n=>n%1===.5?2*Math.round(n/2):Math.round(n);
    const paint=seconds=>{
      const elapsed=seconds>=duration?duration:Math.floor(seconds/rule.step_seconds)*rule.step_seconds;
      const progress=(elapsed/duration)**(rule.curve==='ease_in'?1.5:1);
      const mix=(a,b)=>round(a+(b-a)*progress);
      const brightness=mix(rule.start_brightness,rule.end_brightness);
      dialog.querySelector('progress').value=brightness;
      dialog.querySelector('[data-wake-values]').textContent=brightness+'%'+(rule.change_color_temp?' · '+mix(rule.start_kelvin,rule.end_kelvin)+' K':'');
      dialog.querySelector('[data-wake-time]').textContent=clock(seconds)+' / '+clock(duration);
      slider.value=seconds;
      slider.setAttribute('aria-valuetext',clock(seconds));
    };
    let timer;
    const pause=()=>{
      clearInterval(timer); timer=null;
      play.textContent=Number(slider.value)>=duration?this._t("Replay"):this._t("Resume");
    };
    const start=()=>{
      const offset=Number(slider.value)>=duration?0:Number(slider.value);
      const began=performance.now();
      paint(offset);
      play.textContent=this._t("Pause");
      timer=setInterval(()=>{
        if(!dialog.isConnected||!dialog.open){pause();return;}
        const seconds=Math.min(duration,offset+(performance.now()-began)*duration/10000);
        paint(seconds);
        if(seconds>=duration)pause();
      },100);
    };
    play.onclick=()=>timer?pause():start();
    slider.oninput=()=>{pause();paint(Number(slider.value));};
    dialog.querySelector('[data-wake-close]').onclick=()=>dialog.close();
    dialog.onclose=()=>{pause();dialog.remove();};
    this.shadowRoot.append(dialog);
    dialog.showModal();
    start();
  },
  async _act(action,button){
    if(action==='manage-presets')return this._presetEditor();
    if(action==='reset-one')return this._resetPresetField(button.dataset.resetField);
    if(action==='room-defaults')return this._roomEditor();
    if(action==='follow-room'){
      this._setAreaSelection(button.dataset.room);this._dirty=true;this._render();return;
    }
    if(action==='apply-room'){
      if(window.confirm(this._t("Apply room values to the draft? This replaces matching individual settings."))){
        this._prefillRoom(true);this._dirty=true;this._render();
      }
      return;
    }
    if(action.startsWith('light-preset-'))return this._presetAction(action.slice(13));
    if(action.startsWith('builder-'))return this._builderAction(action.slice(8));
    if(action.startsWith('setup-'))return this._setupAction(action,button);
    if(action==='effective-day')return this._effectiveDay(button);
    if(action==='external-control'){
      const d=button.dataset;
      button.disabled=true;
      try{
        await this._ws('external_control',{entry_id:this._entryId,light_key:d.key,output:d.output,generation:Number(d.generation),action:d.operation});
        return this._act('fetch-activity');
      }catch{this._error=this._t("Refresh activity and check the output again.");this._render();}
      return;
    }
    if(['add-extra','remove-extra','move-extra'].includes(action))return this._editExtraAction(action,button.dataset);
    if(action==='edit-standalone'){this._chooseZone(button.dataset.key||'',true);return;}
    if(action==='test-wake')return this._previewWake(button);
    if(action==='live-wake')return this._liveWakeTest(button);
    if(action==='link-setup-choice'){
      if(this._mode!=='zone'||this._busy||this._learning||this._inputLearningPending)return;
      const choice=this._setupSelection();
      if(!choice||choice.id!==button.dataset.choiceId||choice.blocked||choice.linked)return;
      await this._act(choice.type==='preset'?'use-switch-preset':'use-advertised-recipe',{dataset:{presetId:choice.recipe.id,recipeId:choice.recipe.id,setupChoice:choice.id}});return;
    }
    if(action==='open-input-learning'){this._openInputLearning();return;}
    if(action==='close-input-learning'){await this._closeInputLearning();return;}
    if(action==='select-input-learning'||action==='retry-input-learning'){
      if(!this._inputLearningCurrent()||this._learning||this._inputLearningPending)return;
      if(action==='select-input-learning'&&['guided','basic','double'].includes(button.dataset.kind))this._inputLearningDialog.kind=button.dataset.kind;
      this._guidedResult=null;this._doubleTest=null;this._inputCalibration=[];this._error='';this._render();return;
    }
    if(action==='start-input-learning'){
      if(!this._inputLearningCurrent()||this._learning||this._inputLearningPending)return;
      const d=this._inputLearningDialog;await this._learningOperation(()=>this._startLearn(d.kind==='double',d.kind==='guided',d.role,d.source));return;
    }
    if(action==='input-binding-cancel'){this._inputBindingReview=null;this._render();return;}
    if(action==='input-binding-apply'){await this._applyInputBindingReview();return;}
    if(action==='mapping-switch-open'){
      if(this._busy||this._learning||this._dirty||this._sharedDirty||this._visibilityDirty||this._mappingSwitchReview)return;
      const r={entry_id:this._entryId,device_id:button.dataset.deviceId,light_key:button.dataset.zoneKey,group:button.dataset.group};
      if(!r.entry_id||!r.device_id||!r.light_key||!r.group)return;
      this._mappingSwitchReview=r;await this._previewMappingSwitch(r);return;
    }
    if(action==='mapping-switch-close'){if(!this._busy){this._mappingSwitchReview=null;this._render();}return;}
    if(action==='mapping-switch-refresh'){if(!this._busy&&this._mappingSwitchReview)await this._previewMappingSwitch(this._mappingSwitchReview);return;}
    if(action==='mapping-switch-apply'){
      const r=this._mappingSwitchReview,selected=r?.data?.options?.find(o=>o.plan_hash===r.selected);
      if(this._busy||this._learning||!selected||r.entry_id!==this._entryId||this._dirty||this._sharedDirty||this._visibilityDirty)return;
      this._busy=true;r.error='';this._render();
      try{
        await this._ws('mapping_switch_apply',{entry_id:r.entry_id,device_id:r.device_id,light_key:r.light_key,group:r.group,revision:r.data.revision,plan_hash:selected.plan_hash});
        this._mappingSwitchReview=null;this._recipeAvailabilityResult=null;this._recipeAvailabilityRequest=null;this._busy=false;await this._load(true);
        if(this._mode==='switch-library'){if(this._deviceId===r.device_id)this._deviceInfo=null;await this._loadSwitchLibrary();if(this._deviceId===r.device_id&&this._switchLibraryTab==='learn')await this._scan(false);}
        else await this._refreshRecipeAvailability();
        this._message=this._t("Replacement mapping saved. Physically test the switch.");
      }catch(e){if(this._mappingSwitchReview===r){r.error=String(e.message||e);r.data=null;r.selected='';}else this._error=String(e.message||e);}
      finally{this._busy=false;this._render();}
      return;
    }

    if(['named-schedule','basic-schedule','add-period','remove-period'].includes(action)){const scope=button.dataset.scheduleScope,v=this._periodSettings(scope);if(!v)return;v.schedule_periods??=[];if(action==='named-schedule'){if(v.schedule_mode==='illuminance'&&!v.schedule_sensor)v.schedule_mode='fixed';this._pointListOpen??=new WeakSet();this._pointListOpen.add(v);v.schedule_periods=['day','evening','night'].filter(p=>v.schedule_mode!=='sun_binary'||p!=='evening').map(p=>({...(v.schedule_colors?.[p]?{rgb:v.schedule_colors[p]}:{}),name:label(p),category:p,anchor:['sun','sun_binary'].includes(v.schedule_mode)&&p==='day'?'sunrise':(v.schedule_mode==='sun'&&p==='evening'||v.schedule_mode==='sun_binary'&&p==='night')?'sunset':'clock',time:String(v[p+'_start']||this._defaults[p+'_start']||'07:00').slice(0,5),offset:0,weekdays:[0,1,2,3,4,5,6],brightness:v[p+'_brightness']??85,kelvin:v[p+'_kelvin']??4000}));}else if(action==='basic-schedule'){if(!window.confirm(this._t("Remove the named periods and return to the preserved three-period schedule?")))return;v.schedule_periods=[];}else if(action==='add-period'){
      const model=this._chartModel(scope),rows=model.rows;
      if(rows.length>=1440)return;
      let i=rows.length+1;
      while(rows.some(p=>p.name===this._t("Period ")+i))i++;
      const used=new Set(rows.filter(p=>p.anchor==='clock'&&p.weekdays.some(d=>model.days.includes(d))).map(p=>p.time));
      const clock=m=>String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0');
      let minute=720;
      while(used.has(clock(minute)))minute=(minute+1)%1440;
      return this._writePoint(model,-1,{name:this._t("Period ")+i,category:'day',anchor:'clock',time:clock(minute),offset:0,weekdays:model.days,brightness:75,kelvin:3500});
    }else{
      return this._removePoint(scope,Number(button.dataset.index));
    }this._periodChanged(scope);return;}
    if(action==='replace-output'){if(this._dirty||this._sharedDirty||this._learning){this._error=this._t("Save or discard your draft before replacing an output.");this._render();return;}const old=button.dataset.old,newId=this.shadowRoot.getElementById(button.dataset.replacementPicker)?.value;if(!newId||newId===old){this._error=this._t("Choose a replacement output.");this._render();return;}const req={entry_id:this._entryId,light_key:this._zoneKey,old,new:newId,revision:this._entry.revision};try{const p=await this._ws('replace_output',req);const describe=x=>`${x.state} · ${x.color_modes.join(', ')||this._t("ON/OFF or unknown")} · ${x.transition?this._t("native transition"):this._t("no reported native transition")}`;if(!window.confirm(this._t("Replace {0} with {1}?\n\nOld: {2}\nNew: {3}\n\n{4} managed lights, {5} shared behaviors updated. The generated light ID stays unchanged. Native HA references are not rewritten. Verify the physical wiring. No device commands will be sent.",{0:(p.old),1:(p.new),2:(describe(p.before)),3:(describe(p.after)),4:(p.changed_lights),5:(p.changed_shared_behaviors)})))return;await this._ws('replace_output',{...req,apply:true});await this._load();this._message=this._t("Physical output replaced; test normal ON and OFF.");this._render();}catch(e){this._error=String(e.message||e);this._render();}return;}
    if(action.startsWith('why-')){
      const {key,ref}=button.dataset,z=this._zones.find(x=>x.key===key);
      if(!z||!this._controlState(z).owned)return;
      if(action==='why-sensor'){
        this.dispatchEvent(new CustomEvent('hass-more-info',{detail:{entityId:ref},bubbles:true,composed:true}));
      }else if(action==='why-scene'){
        const scene=this._entry.room_scenes?.find(s=>s.id===ref);
        if(!scene||this._sceneEdit)return;
        this._global('scenes');
        if(this._mode==='scenes'){this._sceneEdit=this._clone(scene);this._render();}
      }else if(action==='why-shared'){
        this._global('rules');
        if(this._mode==='rules'){this._editRule=this._sharedRules.findIndex(r=>r.id===ref);this._render();}
      }else if(action==='why-local'){
        this._chooseZone(key);
        if(this._mode==='zone'&&this._zoneKey===key){
          const el=this.shadowRoot.getElementById('lightlayer-local-'+this._draft.rules.findIndex(r=>r.id===ref));
          for(let node=el;node;node=node.parentElement)if(node.tagName==='DETAILS')node.open=true;
          el?.scrollIntoView({block:'center'});
        }
      }
      return;
    }
    if(action==='resume-scheme'||action==='occupancy-suspend'||action==='occupancy-resume'){try{const args={entry_id:this._entryId,light_key:button.dataset.key};if(action==='resume-scheme')await this._ws('resume_scheme',args);else {
      let minutes=0;
      if(action==='occupancy-suspend'){
        minutes=await this._pauseDuration();
        if(minutes===null)return;
      }
      await this._ws('suspend_occupancy',{...args,minutes});
    }}catch(e){this._error=String(e.message||e);this._render();}return;}
    if(action==='apply-calibration'){const i=Number(button.dataset.index);const input=this._draft.sources[i];if(input?.kind==='entity'&&['on','off'].includes(button.dataset.edge)&&this._draft.entity_behavior!=='follow'){input.press_edge=button.dataset.edge;this._dirty=true;this._render();}return;}

    if(action==='own-rename'||action==='em-edit'){if(this._busy||this._entityEdit)return;if(this._dirty||this._sharedDirty||this._visibilityDirty||this._learning){this._error=this._t("Save or discard pending changes and finish input testing before renaming.");this._render();return;}const id=button.dataset.entity,meta=this._entityMeta[id];if(!this._ownedEntities().has(id))return;if(!meta?.registry_id){this._error=this._t("Refresh entity data to select this entity.");this._render();return;}this._entityEdit={id,registryId:meta.registry_id,name:action==='own-rename'?this._draft.name:meta.name||this._entityName(id),renameId:true,repairFrom:button.dataset.previous||'',origin:action};this._entityPlan=null;this._error='';this._message='';this._render();return;}
    if(action==='em-refresh'){if(this._busy)return;this._entityPlan=null;await this._load();await this._act('em-history');return;}
    if(action==='em-queue-build'){if(this._busy)return;this._renameQueue=(this._renameSelection||[]).filter(id=>this._ownedEntities().has(id)&&this._entityMeta[id]?.registry_id).map(id=>({id,registryId:this._entityMeta[id].registry_id,name:((this._renamePrefix||'')+(this._entityMeta[id].name||this._entityName(id))+(this._renameSuffix||'')).trim()}));this._renameSelection=[];this._render();return;}
    if(action==='em-queue-clear'){if(this._busy)return;this._renameQueue=[];this._render();return;}
    if(action==='em-queue-next'){if(this._busy||!this._renameQueue?.length)return;const d=this._renameQueue[0];if(!this._ownedEntities().has(d.id)||this._entityMeta[d.id]?.registry_id!==d.registryId){this._renameQueue.shift();this._error=this._t("Queued entity changed; skipped. Refresh and reselect if needed.");this._render();return;}this._entityEdit={...d,renameId:true,queued:true};this._entityPlan=null;this._error='';this._render();return;}
    if(action==='em-cancel'||action==='em-cancel-plan'){if(this._busy)return;const d=this._entityEdit;this._entityPlan=null;this._error='';if(action==='em-cancel')this._entityEdit=null;this._render();if(action==='em-cancel')this._focusRenameOrigin(d);return;}
    if(['em-history','em-preview','em-apply','em-rollback','em-backup','em-audit'].includes(action)){
      if(this._busy)return;const d=this._entityEdit,p=this._entityPlan;let renamedId;if(action==='em-preview'&&!d||action==='em-apply'&&!p)return;
      if(action==='em-apply'&&!window.confirm(this._t("Apply the rename in LightLayer? Update external references manually.")))return;
      if(action==='em-rollback'&&!window.confirm(this._t("Restore the original name, ID and LightLayer settings only?")))return;
      this._busy=true;this._error='';this._message='';this._render();try{
        if(action==='em-audit')this._entityAudit=await this._boardReferences(await this._ws('entity_audit'));
        if(action==='em-backup'){if(!window.confirm(this._t("Rename backups may contain complete HA YAML files or dashboard configurations, including private values. Keep them private and do not attach them to public issues. Download?")))return;const backup=await this._ws('entity_backup',{operation:button.dataset.operation});const url=URL.createObjectURL(new Blob([JSON.stringify(backup,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='lightlayer-rename-backup-'+backup.id+'.json';a.click();URL.revokeObjectURL(url);}
        if(action==='em-history'){this._entityHistory=await this._ws('entity_history');this._entityEvents=await this._ws('entity_events');}
        if(action==='em-preview'){const plan=await this._ws('entity_preview',{entity_id:d.id,registry_id:d.registryId,name:d.name,rename_id:d.renameId,repair_from:d.repairFrom||'',target_id:d.targetId||''});this._entityPlan=plan.old===plan.new?plan:await this._boardReferences(plan,plan.old);}
        if(action==='em-apply'||action==='em-rollback'){const result=action==='em-apply'?await this._ws('entity_apply',{token:p.token,indices:[],reload:false}):await this._ws('entity_rollback',{operation:button.dataset.operation});if(action==='em-apply'&&d?.queued&&this._renameQueue?.[0]?.id===d.id)this._renameQueue.shift();this._entityPlan=null;this._entityEdit=null;if(action==='em-apply')renamedId=result.new;this._busy=false;await this._load();this._entityHistory=await this._ws('entity_history');this._entityEvents=await this._ws('entity_events');this._message=`${result.status}: ${result.old} → ${result.new}`;if(result.warnings?.length)this._error=result.warnings.join('; ');}
      }catch(e){this._error=String(e.message||e);if(action==='em-apply')this._entityPlan=null;}finally{this._busy=false;this._render();if(renamedId)this._focusRenameOrigin(d,renamedId);}return;}

    if(action==='zone-history'||action==='all-history'){const before=this._historyFilters;this._historyFilters={query:'',zone:action==='zone-history'?button.dataset.key:'',kind:''};this._global('activity');if(this._mode!=='activity')this._historyFilters=before;return;}
    if(action==='add-condition'||action==='remove-condition'){const r=this._draft.behaviors[Number(button.dataset.index)];r.conditions??=[];if(action==='add-condition')r.conditions.push({entity_id:'',condition:'on',empty_value:'',threshold:10,hysteresis:2});else r.conditions.splice(Number(button.dataset.condition),1);this._dirty=true;this._render();return;}
    if(action==='add-behavior'){const kind=button.dataset.kind;if(this._draft.standalone&&kind!=='when'||!['when','wake_up','while','motion'].includes(kind)||kind==='motion'&&(this._draft.behaviors||[]).some(r=>r.type==='motion'))return;this._newBehavior(kind);this._dirty=true;this._render();const el=this.shadowRoot.getElementById(kind==='when'?`lightlayer-local-${this._draft.rules.length-1}`:`lightlayer-behavior-${this._draft.behaviors.length-1}`);if(el){el.open=true;el.scrollIntoView({block:'start'});}return;}
    if(action==='remove-behavior'||action==='move-behavior'){const rows=this._draft[button.dataset.scope];const i=Number(button.dataset.index);if(action==='remove-behavior'){rows.splice(i,1);}else{const j=i+Number(button.dataset.direction);if(j<0||j>=rows.length)return;[rows[i],rows[j]]=[rows[j],rows[i]];}this._dirty=true;this._render();return;}

    if(action==='cancel-sleep'){const entry=this._entryId;const key=button.dataset.sleepKey;button.disabled=true;try{await this._ws('cancel_sleep_fade',{entry_id:entry,light_key:key});}catch(e){this._error=e.message||String(e);this._render();}finally{button.disabled=false;}return;}

    if(action==='zone-visibility'){const zone=this._zoneKey;this._global('visibility');if(this._mode==='visibility'){this._visibilityZone=zone;this._render();}return;}
    if(action==='vis-clear-overrides'){if(!window.confirm(this._t("Reset all individual visibility exceptions to the controller default?")))return;this._visibilityDraft.overrides={};this._visibilityDirty=true;this._render();return;}
    if(action==='vis-discard'){this._visibilityDraft=null;this._visibilityDirty=false;this._render();return;}
    if(action==='vis-save'){if(this._busy)return;if(!window.confirm(this._t("Apply the visibility policy? Eligible entities set to Hide will be hidden again, including entities manually made visible in HA.")))return;this._busy=true;this._error='';this._message='';this._render();try{const result=await this._ws('save_visibility',{entry_id:this._entryId,policy:this._visibilityDraft,previous:this._visibilityPolicy(),revision:this._entry.revision});this._visibilityDirty=false;this._visibilityDraft=null;this._busy=false;await this._load();if(result.errors?.length)this._error=this._t("Settings saved, but some registry changes failed: ")+result.errors.join(', ');else this._message=this._t("Visibility policy applied. Check the actual registry states below. No light or relay commands were sent.");}catch(e){this._error=String(e.message||e);}finally{this._busy=false;this._render();}return;}

    if(action==='map-clear'||action==='map-unfocus'){this._mapFocus='';if(action==='map-clear'){
      this._mapQuery='';this._pathFilters={};this._groupPaths='';
      try{localStorage.removeItem('lightlayer.map.'+this._entryId);}catch{}
    }this._render();return;}
    if(action==='download-switch-library'){
      try{const data=await this._ws('switch_library');if(!data.available)throw new Error(this._t("Switch library unavailable."));const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='lightlayer-switch-library.json';a.click();URL.revokeObjectURL(url);}catch(e){this._error=String(e.message||e);this._render();}return;
    }

    if(action==='download-debug'){
      if(!this._entryId)return;if(!window.confirm(this._t("Detailed debug logs include your entity and device identifiers, names, rules, timestamps and possibly private error details. Download locally and review before sharing. Continue?")))return;const id=this._entryId;this._error='';if(button)button.disabled=true;
      try{const report=await this._ws('debug_report',{entry_id:id});
        const stamp=new Date().toISOString().replace(/[:.]/g,'-');
        const url=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}));
        const a=document.createElement('a');a.href=url;a.download=`lightlayer-debug-${id.slice(0,8)}-${stamp}.json`;
        document.body.appendChild(a);try{a.click();}finally{a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}
      }catch(e){this._error=this._t("Unable to download debug logs: ")+String(e.message||e);}
      finally{if(button)button.disabled=false;this._render();}return;
    }

    if(action==='fetch-activity'||action==='scan-conflicts'||action==='simulate-rule'){
      if(!this._entryId)return;const id=this._entryId;const index=this._editRule;const signature=JSON.stringify(this._sharedRules);this._error='';if(button)button.disabled=true;
      try{if(action==='fetch-activity'){const data=await this._ws('activity',{entry_id:id});this._activity=data;this._activityEntry=id;}else if(action==='scan-conflicts'){const data=await this._ws('conflicts',{entry_id:id});this._conflicts=data;this._conflictEntry=id;}else{const data=await this._ws('simulate',{entry_id:id,rules:this._sharedRules,rule_index:index,mode:this._simMode||'current',profile:this._simProfile||'current',light_state:this._simState||'current',gesture:this._simGesture||'toggle'});if(signature===JSON.stringify(this._sharedRules))this._simResult={entry:id,index,data};}}
      catch(e){this._error=String(e.message||e);}finally{this._render();}return;
    }

    if(action==='refresh-view'){this._render();return;}
    if(action==='confirm-supply'||action==='dismiss-supply'){this._reviewSupply(button,action==='confirm-supply');return;}
    if(action==='enable-power-relay'){if(!this._draft||this._busy||this._learning||this._wiringVisibility().relays)return;this._draft.lighting_type='SMART_RELAY_SMART_LIGHT';this._dirty=true;this._error='';this._render();return;}
    if(action==='bulk-lights'){if(!this._wiringVisibility().lights)return;const f=this._pickerFilters['add-light']||{};if(!f.area&&!f.query?.trim()){this._error=this._t("Choose an HA Area or enter a search before adding matching lights.");this._render();return;}
      const taken=new Set(this._entries.flatMap(e=>(e.managed_lights||[]).flatMap(z=>[...(z.lights||[]),...(z.relay_outputs||[]),...(z.behaviors||[]).map(r=>r.target)].filter(Boolean))));
      const selected=[...this.shadowRoot.getElementById('add-light').options].filter(o=>o.value&&o.dataset.matches==='yes'&&!taken.has(o.value)&&!this._draft.lights.includes(o.value)&&this._entityMeta[o.value]?.platform!=='lightlayer').map(o=>o.value);
      if(!selected.length){this._error=this._t("No unassigned matching lights to add.");this._render();return;}
      if(!window.confirm(this._t("Add ")+selected.length+this._t(" matching lights to this light draft?\n\n")+selected.join('\n')+this._t("\n\nExisting lights are not modified. No light commands are sent.")))return;
      this._draft.lights.push(...selected);this._suggestNewArea();this._dirty=true;this._error='';this._message=this._t("Added {0} light(s) to the draft. Save to apply.",{0:(selected.length)});this._render();return;}

    if(action==='duplicate-rule'){const original=this._sharedRules[Number(button.dataset.index)];if(!original)return;this._sharedRules.push({...this._clone(original),id:'',name:original.name+this._t(" (copy)"),enabled:false});this._editRule=this._sharedRules.length-1;this._markSharedDirty();this._render();return;}

    if(action==='select-controller'){
      if(!this._guardEdits())return;
      this._entryId=button.dataset.entryId;this._resetLightsSelection();this._visibilityDraft=null;this._visibilityDirty=false;this._visibilityZone='';this._mapFocus='';this._mapArea='';this._simResult=null;
      this._sharedRules=this._clone(this._entry?.shared_behaviors||[]);
      this._sharedProfiles=this._clone(this._entry?.lighting_schemes||[]);
      this._sharedDirty=false;this._dirty=false;
      const first=this._zones[0];this._zoneKey=first?.key||'';
      this._draft=this._makeDraft(first);this._mode='dashboard';this._render();return;
    }
    if(action==='choose-backup'){
      if(this._busy)return;
      const picker=[...this.shadowRoot.querySelectorAll('[data-import-controller]')].find(x=>x.dataset.importController===button.dataset.entryId);
      if(picker){picker.value='';picker.click();}return;
    }
    if(action==='export-controller'){
      const entry=this._entries.find(e=>e.id===button.dataset.entryId);
      if(!entry)return;
      let library;
      try{library=await this._ws('switch_presets',{backup_only:true});}
      catch(e){this._error=String(e.message||e);this._render();return;}
      const blob=new Blob([JSON.stringify({schema_version:4,controller_backup:1,name:entry.title,
        room_scenes:entry.room_scenes||[],room_defaults:entry.room_defaults||[],light_presets:entry.light_presets||[],initial_setup:entry.initial_setup??null,home_mode:entry.home_mode||'home',
        visibility_entities:Object.fromEntries((entry.visibility_entities||[]).filter(x=>x.registry_id&&Object.hasOwn(entry.visibility_policy?.overrides||{},x.registry_id)).map(x=>[x.registry_id,x.entity_id])),
        switch_presets:library.switch_presets,ignored_matches:library.ignored_matches,converter_choices:library.converter_choices,overview:this._backupView(entry.id),managed_lights:entry.managed_lights.map(z=>({...z,area_id:Object.hasOwn(entry.entity_areas||{},z.key)?entry.entity_areas[z.key]||'':z.area_id})),
        standalone_controls:entry.standalone_controls||[],shared_behaviors:entry.shared_behaviors,lighting_schemes:entry.lighting_schemes,visibility_policy:entry.visibility_policy})],{type:'application/json'});
      if(blob.size>4000000){this._error=this._t("Controller backup exceeds 4 MB");this._render();return;}
      const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;
      a.download=`lightlayer-backup-${entry.id.slice(0,8)}.json`;a.click();URL.revokeObjectURL(url);return;
    }
    if(action==='remove-controller'){
      const entry=this._entries.find(e=>e.id===button.dataset.entryId);
      if(!entry)return;
      const typed=window.prompt(this._t("Remove controller “{0}” and its {1} virtual light(s)?\n\nThis cannot be undone. Physical Zigbee devices and relay states will NOT be changed.\n\nType REMOVE to confirm:",{0:(entry.title),1:(entry.managed_lights.length)}));
      if(typed!=='REMOVE')return;
      this._busy=true;this._error='';
      try{await this._ws('remove_controller',{entry_id:entry.id,confirmation:`REMOVE ${entry.id}`});
        this._entryId='';this._resetLightsSelection();this._zoneKey='';this._draft=null;this._sharedDirty=false;this._dirty=false;
        this._busy=false;await this._load();this._mode='controllers';this._message=this._t("Controller removed from Home Assistant. Physical relay states were not modified.");
      }catch(e){this._error=this._t("Removal failed: {0}",{0:(e.message||e)});}
      finally{this._busy=false;this._render();}return;
    }
    if(action==='new-rule'){
      this._sharedRules.push({id:'',name:this._t("New behavior"),enabled:true,targets:this._zones[0]?[this._zones[0].key]:[],
        trigger:this._newPhysicalTrigger(this._ruleSources.map(x=>x.source),true),when:{period:'any',light_state:'any',cooldown:0},action:{type:'toggle'}});
      this._editRule=this._sharedRules.length-1;this._markSharedDirty();this._render();return;}
    if(action==='edit-rule'){this._simResult=null;this._editRule=Number(button.dataset.index);this._render();return;}
    if(action==='close-rule'){this._editRule=-1;this._render();return;}
    if(action==='remove-rule'){this._sharedRules.splice(Number(button.dataset.index),1);this._editRule=-1;this._markSharedDirty();this._render();return;}
    if(action==='new-preset'){
      const sourceZone=this._zones.find(z=>z.key===this._zoneKey);
      const settings={};for(const k of ['schedule_sensor','schedule_low','schedule_high','schedule_margin','schedule_mode','profile_apply_mode','day_start','day_brightness','day_kelvin','evening_start','evening_brightness','evening_kelvin','night_start','night_brightness','night_kelvin','fade_in','fade_out','delay_ms','fade_strategy','reverse_off'])settings[k]=sourceZone?.[k]??this._defaults[k];
      const initialZone=[];settings.lux_control=this._clone(sourceZone?.lux_control||{});settings.schedule_season=sourceZone?.schedule_season||"off";settings.schedule_colors=this._clone(sourceZone?.schedule_colors||{});settings.schedule_periods=this._clone(sourceZone?.schedule_periods||[]);settings.schedule_interpolation=sourceZone?.schedule_interpolation||'step';settings.set_color_temperature=sourceZone?.set_color_temperature??true;
      this._sharedProfiles.push({id:'',name:this._t("New lighting scheme"),targets:initialZone,settings});
      this._editPreset=this._sharedProfiles.length-1;this._markSharedDirty();this._render();return;}
    if(action==='edit-preset'){this._editPreset=Number(button.dataset.index);this._render();return;}
    if(action==='close-preset'){this._editPreset=-1;this._render();return;}
    if(action==='remove-preset'){const p=this._sharedProfiles[Number(button.dataset.index)];if(p?.targets.length&&!window.confirm(this._t("Delete this scheme? Assigned lights will return to their preserved custom settings.")))return;this._sharedProfiles.splice(Number(button.dataset.index),1);this._editPreset=-1;this._markSharedDirty();this._render();return;}
    if(action==='discard-shared'){if(!this._guardEdits())return;this._sharedDirty=false;this._sharedRules=this._clone(this._entry?.shared_behaviors||[]);this._sharedProfiles=this._clone(this._entry?.lighting_schemes||[]);this._editRule=-1;this._editPreset=-1;this._render();return;}
    if(action==='save-shared'){await this._saveShared();return;}
    if(action==='open-shared'){this._global('profiles');return;}
    if(action==='discover-lights')return this._discoverLights();
    if(action==='new-zone'){this._newZone();return;}
    if(action==='wizard-step'){if(this._wizardStep!=null)this._wizardGo(Number(button.dataset.step));return;}
    if(action==='wizard-cancel'){if(this._wizardStep!=null)this._global(this._wizardOrigin);return;}
    if(action==='wizard-full-editor'){if(this._zoneKey||this._wizardStep==null||this._learning||this._busy)return;this._wizardResumeStep=this._wizardStep;this._wizardStep=null;this._error='';this._render();return;}
    if(action==='wizard-resume'){if(this._zoneKey||this._wizardResumeStep==null||this._learning||this._busy)return;this._wizardStep=this._wizardResumeStep;this._wizardResumeStep=null;this._error='';this._render();return;}

    if(action==='discard'){this._chooseZone(this._zoneKey);return;}
    if(action==='save-zone'){await this._save();return;}
    if(action==='delete-zone'){await this._delete();return;}
    if(action==='scan-device'){if(this._busy||this._learning)return;if(this._isTasmotaDevice(this._devices.find(d=>d.id===this._deviceId)))this._tasmotaAutoDevice='';await this._scan();return;}
    if(action==='firmware-retest-device'){if(this._mode!=='switch-library'||this._busy||this._learning)return;const r=this._library?.firmware_retests?.find(x=>x.device_id===button.dataset.deviceId&&x.preset_id===button.dataset.presetId);if(!r)return;this._firmwareRetest=r;this._deviceId=r.device_id;if(!this._devices.some(d=>d.id===r.device_id))this._devices.push({id:r.device_id,name:r.name,manufacturer:r.preset.device.manufacturer,model:r.preset.device.model,fingerprint:r.preset.device});this._deviceInfo=null;this._guidedResult=null;this._switchLibraryTab='learn';await this._scan();return;}
    if(action==='switch-library-tab'){const tab=['official','converters','matter'].includes(button.dataset.tab)?'catalog':button.dataset.tab;if(this._mode!=='switch-library'||this._learning||this._busy||!['installed','catalog','local','learn','review'].includes(tab))return;this._tasmotaConsole='';this._tasmotaReview=null;this._tasmotaPlan=null;this._tasmotaChoice=null;this._tasmotaAutoDevice='';this._tasmotaReadState=null;this._tasmotaReadError='';this._tasmotaNeedsRead=false;this._tasmotaCompletion=null;this._tasmotaRolloutOrigin=null;this._tasmotaRelatedErrors={};this._tasmotaWizardOpen='';if(this._recipeUpdateReview?.tasmotaReview){this._recipeUpdateRequest=null;this._recipeUpdateReview=null;}this._inventoryReturnZone='';this._inventoryReviewDevice='';this._catalogModel='';this._catalogContext=null;this._catalogProvider='all';this._catalogPage=0;this._libraryQuery='';this._switchLibraryTab=tab;if(tab==='installed'){this._render();await this._loadSwitchLibrary();return;}if(tab==='learn'&&this._deviceId){if(this._deviceInfo?.id===this._deviceId&&this._deviceInfo.fingerprint?.integrations?.includes('tasmota')){await this._readTasmotaConfig();return;}if(this._isTasmotaDevice(this._devices.find(d=>d.id===this._deviceId))){this._deviceInfo=null;this._error='';this._render();await this._scan();return;}}this._render();return;}
    if(action==='open-catalog-model'){
      if(this._mode!=='switch-library'||this._busy||this._learning)return;
      const model=this._catalogModels().find(m=>m.key===button.dataset.modelKey);if(!model)return;
      this._catalogContext={origin:this._catalogModel?(this._catalogContext?.origin||this._switchLibraryTab):(this._switchLibraryTab||'installed'),device:button.dataset.deviceId||'',zone:button.dataset.zoneKey||'',group:button.dataset.group||'',recipe:button.dataset.presetId||''};
      this._recipeUpdateRequest=null;this._recipeUpdateReview=null;this._catalogModel=model.key;const requested=model.recipes.find(p=>p.id===button.dataset.presetId);this._switchLibraryTab=requested?(this._libraryRecipe(requested)?'catalog':'local'):this._switchLibraryTab==='local'?'local':'catalog';this._render();this.shadowRoot.querySelector('.page-title')?.scrollIntoView?.({block:'start'});return;
    }
    if(action==='back-catalog-model'){
      if(this._mode!=='switch-library'||this._busy||this._learning)return;
      const origin=this._catalogContext?.origin;this._recipeUpdateRequest=null;this._recipeUpdateReview=null;this._catalogModel='';this._catalogContext=null;this._switchLibraryTab=origin==='installed'?'installed':origin==='learn'?'learn':origin==='local'?'local':'catalog';this._render();return;
    }
    if(action==='catalog-page'){this._catalogPage=Math.max(0,(this._catalogPage||0)+Number(button.dataset.step));this._render();return;}
    if(action==='link-matching-recipe'){await this._linkMatchingRecipe(button);return;}
    if(action==='resolve-converter-mapping'){await this._resolveConverterMapping(button.dataset.matchId,button.dataset.decision);return;}
    if(action==='resolve-recipe-duplicate'){await this._resolveDuplicate(button.dataset.matchId,button.dataset.decision);return;}
    if(action==='refresh-switch-library'){await this._loadSwitchLibrary();return;}
    if(action==='extend-profile'){
      if(this._busy||this._learning)return;
      const base=(this._library?.presets||[]).find(p=>p.id===button.dataset.presetId);if(!base)return;
      this._manualPreset={...this._manualDefaults(base.device),baseId:base.id,baseKind:base.kind,baseSnapshot:this._clone(base),variant_name:(base.variant?.name||base.device.model)+' — '+this._t("Custom"),kind:base.kind,actions:(base.actions||[]).join(', '),button:base.button,entity_marker:base.entity_marker,domain:base.domain,edge:base.edge||'both',gesture:base.gesture,window_ms:base.window_ms,gap_ms:base.gap_ms,...Object.fromEntries(['operation_mode','detach_relay','external_trigger_mode','switch_type'].map(k=>['mode_'+k,(base.modes?.[k]||[]).join(', ')]))};
      this._switchLibraryTab='local';this._catalogModel='';this._catalogContext=null;this._render();return;
    }
    if(action==='new-manual-preset'||action==='manual-from-device'){this._manualPreset=this._manualDefaults(action==='manual-from-device'?this._deviceInfo?.fingerprint:{});if(this._mode==='switch-library'){this._switchLibraryTab='local';this._catalogModel='';}this._render();return;}
    if(action==='cancel-manual-preset'){this._manualPreset=null;this._render();return;}
    if(action==='save-manual-preset'){await this._saveManualPreset();return;}
    if(action==='delete-switch-preset'){if(!window.confirm(this._t("Remove this saved recipe? Linked lights are not changed.")))return;try{await this._ws('switch_preset_delete',{preset_id:button.dataset.presetId});await this._loadSwitchLibrary();if(this._deviceId)await this._scan();}catch(e){this._error=String(e.message||e);this._render();}return;}
    if(action==='export-switch-presets'){const presets=(this._library?.presets||[]).filter(p=>p.origin==='learned').map(({id,...p})=>p);const url=URL.createObjectURL(new Blob([JSON.stringify({schema_version:1,presets},null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='lightlayer-learned-recipes.json';a.click();URL.revokeObjectURL(url);return;}
    if(action==='assign-input-behavior'){const s=this._draft?.sources?.[Number(button.dataset.index)],gesture=button.dataset.gesture;if(!s||this._learning||!this._inputGestures(this._draft,s).includes(gesture))return;const routes=this._gestureAssignments(this._draft,s,gesture);if(routes.local.length||routes.routed.length||routes.fallback||routes.sharedOnly)return;if((this._draft.rules||[]).length>=40){this._error=this._t("Input or rule limit reached.");this._render();return;}this._newBehavior('when');const rule=this._draft.rules.at(-1);Object.assign(rule,{name:this._gestureTitle(gesture),enabled:false,trigger:{type:'input',source:this._sourceId(s),gesture}});if(!this._draft.standalone&&['toggle','on','off'].includes(gesture))rule.action.type=gesture;if(!this._draft.standalone&&gesture==='rotate')rule.action={type:'brightness_step',step_pct:s.remote_role?.endsWith('_down')?-5:5};this._dirty=true;this._render();const el=this.shadowRoot.getElementById(`lightlayer-local-${this._draft.rules.length-1}`);if(el){el.open=true;el.scrollIntoView({block:'start'});}return;}
    if(action==='recipe-updates-review'){const id=button.dataset.presetId,p=(this._library?.presets||[]).find(r=>r.id===id)||this._recipeAvailability?.offers?.find(r=>r.id===id);const tasmota=!!(p?.origin==='learned'&&p.device?.integrations?.includes('tasmota'));if(this._mode==='switch-library'&&!(['catalog','local'].includes(this._switchLibraryTab)&&this._catalogModel))this._switchLibraryTab='review';await this._checkRecipeUpdates(id,true,false,tasmota);this.shadowRoot.querySelector('.recipe-update-review')?.scrollIntoView({block:'nearest'});return;}
    if(action==='recipe-updates-refresh'){await this._checkRecipeUpdates(this._recipeUpdateReview?.presetId,true,!!this._recipeUpdateReview?.allowFirmwareMismatch,!!this._recipeUpdateReview?.tasmotaReview);return;}
    if(action==='recipe-updates-firmware'){const review=this._recipeUpdateReview;if(review&&!this._busy&&!this._learning)await this._checkRecipeUpdates(review.presetId,true,!review.allowFirmwareMismatch);return;}
    if(action==='recipe-updates-apply'){await this._applyRecipeUpdates();return;}
    if(action==='recipe-updates-dismiss'){this._recipeUpdateRequest=null;this._recipeUpdateReview=null;this._render();return;}
    if(action==='converter-page'){const key=button.dataset.scope==='installed'?'_converterInstalledPage':'_converterPage';this[key]=Math.max(0,(this[key]||0)+Number(button.dataset.step));this._render();return;}
    if(action==='return-inventory-origin'){
      if(this._mode==='switch-library'&&!this._busy&&!this._learning)this._returnInventoryOrigin();return;
    }
    if(action==='review-linked-switch'){
      if(this._mode!=='zone'||!this._zoneKey||this._busy||this._learning||this._dirty)return;
      const key=this._zoneKey,group=this._inputGroups(this._draft.sources).find(g=>g.key===button.dataset.group);
      if(!group)return;
      this._busy=true;this._render();
      try{
        await this._loadSwitchLibrary();
        const info=(this._library?.installed_switches?.devices||[]).find(d=>group.items.every(({source})=>this._inventoryOwns(d,source)));
        if(!info)throw Error(this._t("The linked switch could not be identified. Inspect it in the Switch library."));
        this._busy=false;this._mode='switch-library';
        await this._act('inspect-installed-switch',{dataset:{deviceId:info.id,returnZone:key}});
      }catch(e){this._error=String(e.message||e);}
      finally{this._busy=false;this._render();}
      return;
    }
    if(action==='open-reviewed-light'){
      if(this._mode!=='switch-library'||this._busy||this._learning)return;
      const device=this._deviceId,key=button.dataset.zoneKey;
      this._inventoryReturnZone='';this._chooseZone(key);
      if(this._mode==='zone'&&this._zoneKey===key){this._deviceId=device;await this._scan();this._focusSwitchSection(true);}
      return;
    }
    if(action==='inspect-installed-switch'){
      if(this._busy||this._learning||this._mode!=='switch-library')return;
      const info=this._installedDevices().find(d=>d.id===button.dataset.deviceId);if(!info)return;
      if(!this._devices.some(d=>d.id===info.id))this._devices.push({id:info.id,name:info.name,manufacturer:info.manufacturer,model:info.model,fingerprint:info.fingerprint});
      this._inventoryReturnZone=button.dataset.returnZone||'';this._inventoryReviewDevice=info.id;this._deviceId=info.id;this._deviceInfo=null;this._guidedResult=null;this._firmwareRetest=(this._library?.firmware_retests||[]).find(r=>r.device_id===info.id)||null;this._tasmotaCompletion=null;this._tasmotaAutoDevice='';this._tasmotaReadState=null;this._tasmotaReview=null;this._tasmotaPlan=null;this._tasmotaChoice=null;this._tasmotaConsole='';this._tasmotaReadError='';this._tasmotaNeedsRead=false;this._tasmotaWizardOpen='';this._switchLibraryTab='learn';this._render();await this._scan();return;
    }
    if(['apply-inventory-mapping','decline-inventory-mapping','reopen-inventory-mapping'].includes(action)){
      if(this._busy||this._learning||this._mode!=='switch-library'||this._deviceInfo?.id!==this._deviceId)return;
      const info=this._deviceInfo,key=button.dataset.zoneKey,group=button.dataset.group,id=button.dataset.recipeId,type=button.dataset.mappingType;
      const row=this._inventoryMappings(info).find(r=>r.zone.key===key&&r.group===group&&r.identity&&(r.candidate?.r.id||'')===id&&(r.candidate?.type||'')===type);
      if(!row)return;
      if(action==='apply-inventory-mapping')await this._applyInventoryMapping(row);
      else await this._resolveInventoryReview(row.identity,action.startsWith('decline')?'decline':'reopen');
      return;
    }
    if(['decline-inventory-hardware','reopen-inventory-hardware'].includes(action)){
      if(this._busy||this._learning||this._mode!=='switch-library'||this._deviceInfo?.id!==this._deviceId)return;
      const info=this._deviceInfo,field=button.dataset.field;
      const r=(info.relay_settings||[]).find(r=>r.property===field&&r.status==='different');
      const identity=r?this._inventoryHardwareIdentity(info,field,r.actual,r.expected):/^aqara_l[12]$/.test(field)?this._inventoryAqaraHardwareIdentity(info,field.slice(6),this._aqaraT2Choice(info)):null;
      await this._resolveInventoryReview(identity,action.startsWith('decline')?'decline':'reopen');return;
    }
    if(action==='apply-relay-detach'){
      if(this._learning||this._busy||this._deviceInfo?.id!==this._deviceId)return;
      const info=this._deviceInfo,row=(info.relay_settings||[]).find(r=>r.can_apply&&r.status==='different'&&r.property==='detach_relay_mode');
      if(!row||!window.confirm(this._t("Enable detached relay mode on this switch? Direct relay control may stop until LightLayer is configured. Relay power is not changed.")))return;
      this._busy=true;this._error='';this._render();
      try{await this._ws('relay_detach_apply',{device_id:info.id,expected:row.actual,confirmed:true});await this._scan(false);this._message=this._t("Detached relay setting confirmed. Physically test the switch after linking.");}
      catch(e){this._error=String(e.message||e);info.relay_settings=[];}
      finally{this._busy=false;this._render();}return;
    }
    if(action==='inspect-converter-device'){if(this._busy||this._learning||this._mode!=='switch-library'||!this._library?.converter_devices?.some(d=>d.id===button.dataset.deviceId))return;const matched=this._library.converter_devices.find(d=>d.id===button.dataset.deviceId);if(!this._devices.some(d=>d.id===matched.id))this._devices.push({id:matched.id,name:matched.name,manufacturer:matched.vendor,model:matched.model});this._deviceId=button.dataset.deviceId;this._firmwareRetest=null;this._deviceInfo=null;this._guidedResult=null;this._switchLibraryTab='learn';await this._scan();this.shadowRoot.getElementById('learn-device-card')?.scrollIntoView({block:'start'});return;}
    if(action==='aqara-t2-apply'){await this._applyAqaraT2(button.dataset.channel);return;}
    if(action==='aqara-t2-use'){
      if(this._mode!=='switch-library'||this._busy||this._learning)return;
      const channel=button.dataset.channel,info=this._deviceInfo,recipe=this._aqaraChannelRecipe(info,channel),rows=this._aqaraChannelUsage(info,channel),candidate=rows.find(r=>r.zone.key===button.dataset.zoneKey&&(r.status==='update'||r.status==='output'&&rows.length===1)),key=rows.length?(candidate?.zone.key||null):(this._aqaraTargets&&this._aqaraTargets.id===info?.id?this._aqaraTargets[channel]:this.shadowRoot.getElementById('aqara-t2-light-'+channel)?.value);
      if(!this._aqaraT2Ready(info,recipe)||!this._zones.some(z=>z.key===key)){this._error=this._t("Select a light with matching switch settings first.");this._render();return;}
      this._chooseZone(key);if(this._mode!=='zone'||this._zoneKey!==key)return;
      this._deviceId=info.id;await this._act('use-advertised-recipe',{dataset:{recipeId:recipe.id}});return;
    }
    if(action==='use-advertised-recipe'){if(this._mode!=='zone'||this._busy||this._learning)return;const id=button.dataset.recipeId,key=this._zoneKey,device=this._deviceId;this._deviceInfo=null;await this._scan();if(this._mode!=='zone'||key!==this._zoneKey||device!==this._deviceId)return;const recipe=this._deviceInfo?.advertised_recipes?.find(p=>p.id===id);const state=this._advertisedSelection(recipe);if(button.dataset.setupChoice&&!this._setupChoices().some(c=>c.id===button.dataset.setupChoice&&!c.blocked&&!c.linked)){this._error=this._t("Mapping changed. Select the control again.");this._render();return;}if(!recipe||state.blocked||state.full||!state.sources.length||(this._deviceInfo?.aqara_t2&&!this._aqaraT2Ready(this._deviceInfo,recipe))){this._error=this._t("Advertised mapping changed or would mix input transports. Use guided learning.");this._render();return;}if(!window.confirm(this._t("Use these advertised inputs? They have not been physically tested. Save the light and test the switch before relying on it.")))return;const preset={gesture:recipe.gesture,kind:state.sources[0].kind,window_ms:this._draft.double_press_window_ms??650,gap_ms:this._draft.double_press_debounce_ms??50};if(recipe.gesture==='single'&&state.sources.some(src=>(this._draft.sources||[]).some(s=>this._sourceId(s)===this._sourceId(src)&&['native','software'].includes(s.preferred_double)))){this._error=this._t("Keep the verified double-tap setting. Use guided learning before replacing it.");this._render();return;}if(this._applySwitchRecipe(state.sources,preset,null,true)){this._message=this._t("Advertised input added to the draft. Save and physically test it.");this._render();}return;}
    if(action==='use-switch-preset'){if(this._mode!=='zone'||this._busy||this._learning)return;const id=button.dataset.presetId,key=this._zoneKey,device=this._deviceId;this._deviceInfo=null;await this._scan();if(this._mode!=='zone'||key!==this._zoneKey||device!==this._deviceId)return;const selected=this._deviceInfo?.presets?.find(p=>p.id===id);if(!selected){this._error=this._t("Preset no longer matches. Use guided learning instead.");this._render();return;}const state=this._presetSelection(selected);if(button.dataset.setupChoice&&!this._setupChoices().some(c=>c.id===button.dataset.setupChoice&&!c.blocked&&!c.linked)){this._error=this._t("Mapping changed. Select the control again.");this._render();return;}if(state.blocked){this._error=this._t("Use guided learning to avoid mixing input transports.");this._render();return;}if(this._applySwitchRecipe(state.sources,{...selected.preset,kind:state.sources[0].kind},selected)&&['learned','community'].includes(selected.preset.origin)&&selected.preset.device?.firmware)await this._checkRecipeUpdates(id);return;}
    if(action==='use-guided-result'){const result=this._guidedResult;if(!result||this._busy||this._learning||this._inputLearningPending)return;const resolved=this._deviceInfo?.presets?.find(p=>p.id===result.preset_id)||result;const state=this._presetSelection(resolved);if(state.blocked){this._error=this._t("Use guided learning to avoid mixing input transports.");this._render();return;}const modal=this._inputLearningCurrent();if(modal&&this._learnedMappingConflict(state.sources)){this._error=this._t("This physical control is already linked with a different mapping. Review or replace its mapping rather than adding a second input.");this._render();return;}const preset=result.preset?{...result.preset,kind:state.sources[0].kind}:null;if(this._applySwitchRecipe(state.sources,preset,{id:result.preset_id,revision:result.preset_revision})){if(modal){this._inputLearningDialog=null;this._render();}if(result.preset_id&&result.preset?.device?.firmware)await this._checkRecipeUpdates(result.preset_id);}return;}
    if(action==='test-control'){const source=this._draft.sources[Number(button.dataset.index)];if(!source||this._learning)return;const device=this._controlDeviceId(source)||this._deviceId;if(!device){this._error=this._t("Select and inspect the device that owns this control.");this._render();return;}if(device!==this._deviceId){this._deviceId=device;this._deviceInfo=null;}this._openInputLearning('capability','',source);return;}
    if(action==='capability-next'){await this._learningOperation(()=>this._nextLearnPhase());return;}
    if(action==='add-smart-hold'){this._addSmartHold(this._draft.sources[Number(button.dataset.index)]);this._render();return;}
    if(action==='link-control-gestures'){const profile=this._controlProfile(this._draft.sources[Number(button.dataset.index)]);if(profile)this._linkControlBindings(Object.values(profile.bindings||{}));this._render();return;}
    if(action==='copy-tasmota-command'){
      const input=this.shadowRoot.getElementById('tasmota-command');
      try{await navigator.clipboard.writeText(this._tasmotaCommand());this._message=this._t("Console command copied.");this._render();}
      catch(e){input?.focus();input?.select();}return;
    }
    if(action==='review-saved-tasmota-recipe'){const r=this._deviceInfo?.presets?.find(x=>x.id===button.dataset.presetId&&x.preset?.origin==='learned'&&x.preset.device?.integrations?.includes('tasmota'));if(r&&!this._learning&&!this._busy)await this._showTasmotaCompletion({result:'verified',preset:r.preset,preset_id:r.id,preset_revision:r.revision,sources:r.sources},true);return;}
    if(action==='review-tasmota-lights'){const r=this._tasmotaCompletion?.result;if(r?.preset_id&&!this._busy&&!this._learning)await this._checkRecipeUpdates(r.preset_id,true,false,true);return;}
    if(action==='open-tasmota-wizard'){if(this._busy||this._learning)return;this._tasmotaWizardOpen=this._deviceId;this._render();return;}
    if(action==='close-tasmota-wizard'){if(this._busy||this._learning)return;this._tasmotaWizardOpen='';this._render();return;}
    if(action==='reopen-tasmota-wizard'){if(this._busy||this._learning)return;this._tasmotaWizardOpen=this._deviceId;this._tasmotaCompletion=null;this._guidedResult=null;this._recipeUpdateReview=null;this._recipeUpdateRequest=null;this._render();return;}
    if(action==='check-tasmota-related'){await this._checkTasmotaRelated(button.dataset.deviceId);return;}
    if(action==='check-tasmota-all'){await this._checkTasmotaRelated();return;}
    if(action==='configure-tasmota-related'){await this._configureTasmotaRelated(button.dataset.deviceId);return;}
    if(action==='return-tasmota-report'){await this._returnTasmotaReport();return;}
    if(action==='read-tasmota-config'){await this._readTasmotaConfig();return;}
    if(action==='preview-tasmota-config'){await this._previewTasmotaConfig();return;}
    if(action==='apply-tasmota-config'){await this._applyTasmotaConfig();return;}
    if(action==='inspect-tasmota-config'){await this._inspectTasmotaConfig();return;}
    if(action==='learn-tasmota'){
      const input=this.shadowRoot.getElementById('tasmota-input')?.value;
      const r=this._tasmotaReview?.id===this._deviceId?this._tasmotaReview.report:this._deviceInfo?.tasmota_profile;
      if(r?.matches&&r.inputs.includes(input)&&!this._busy&&!this._learning&&!this._tasmotaNeedsRead)await this._startLearn(false,true,'',null,input);return;
    }
    if(action==='learn-guided'){if(this._mode==='zone'){this._openInputLearning();return;}await this._startLearn(false,true);return;}
    if(action==='learn-next'){await this._learningOperation(()=>this._nextLearnPhase());return;}
    if(action==='use-matter-mapping'){
      if(this._mode!=='zone'||this._busy||this._learning)return;
      const entity=button.dataset.entity,role=button.dataset.role,key=this._zoneKey,device=this._deviceId;
      this._deviceInfo=null;await this._scan();
      if(this._mode!=='zone'||key!==this._zoneKey||device!==this._deviceId)return;
      const endpoint=this._deviceInfo?.matter_profile?.endpoints?.find(e=>e.entity_id===entity&&e.role===role&&e.available);
      if(!endpoint){this._error=this._t("Matter mapping changed. Learn the control instead.");this._render();return;}
      if(!window.confirm(this._t("Link this documented control? Test the physical switch after saving.")))return;
      this._linkRemote({kind:'event',entity_id:entity,device_id:device,remote_role:role});this._render();return;
    }
    if(action==='learn-remote'){const role=this.shadowRoot.getElementById('matter-remote-role')?.value;if(role){if(this._mode==='zone')this._openInputLearning('remote',role);else await this._startLearn(false,false,role);}return;}
    if(action==='reuse-remote'){const s=this._zones.flatMap(z=>z.sources||[]).find(x=>x.remote_role&&x.device_id===this._deviceId&&x.entity_id===button.dataset.entity);if(s){this._linkRemote(s);this._render();}return;}
    if(action==='learn-start'||action==='learn-double'){await this._startLearn(action==='learn-double');return;}
    if(action==='learn-stop'){await this._learningOperation(()=>this._finishLearn());return;}
    if(action==='learn-cancel'||action==='cancel-active-switch-test'){if(this._inputLearningCurrent())await this._closeInputLearning();else await this._cancelLearn();return;}
    if(action==='add-entity-input'){
      const entity=this.shadowRoot.getElementById('manual-source')?.value;
      if(entity&&!this._draft.sources.some(s=>s.entity_id===entity)){
        this._draft.sources.push({kind:entity.startsWith('event.')?'event':'entity',entity_id:entity});this._dirty=true;this._render();}
      return;}
    if(action==='diagnose')return this._diagnose(button.dataset.key);
    if(action==='press-history'){
      const key=this._zoneKey;
      const dialog=document.createElement('dialog');
      dialog.className='import-dialog';
      dialog.setAttribute('aria-label',this._t("Press timing"));
      dialog.innerHTML=`<div class="import-header"><h2>${esc(this._draft.name)}</h2></div><div class="import-body"></div><div class="import-footer"><button class="btn">${this._html("Refresh")}</button><button class="btn">${this._html("Close")}</button></div>`;
      this.shadowRoot.append(dialog);
      dialog.onclose=()=>dialog.remove();
      const [refresh,close]=dialog.querySelectorAll('button'),body=dialog.querySelector('.import-body');
      close.onclick=()=>dialog.close();
      refresh.onclick=async()=>{
        refresh.disabled=true;
        try{
          const data=await this._ws('activity',{entry_id:this._entryId});
          body.innerHTML=this._pressTiming((data.events||[]).filter(e=>e.zone===key).reverse());
          body.querySelector('details').open=true;
        }catch{body.textContent=this._t("Could not load activity.");}
        finally{refresh.disabled=false;}
      };
      dialog.showModal();await refresh.onclick();return;
    }
    if(action==='devices-pick')return this._pickDevice(button.dataset.kind);
    if(action==='devices-refresh'){this._catalogRequests?.clear();return this._load();}
    if(action==='devices-tab'){
      if(this._busy||this._learning)return;
      this._libraryKind=button.dataset.kind;
      if(this._mode==='device-library')this._render();else this._global('device-library');
      return;
    }
    if(action==='light-library'){await this._lightLibrary();return;}
    if(action==='timing-open'){await this._timingDialog();return;}
    if(action==='probe-bulb'){await this._probeDialog();return;}
    if(action==='guided-profiles'){await this._guidedProfiles();return;}
    if(action==='reset-capabilities'){
      const id=button.dataset.entity,t=this._draft.per_light[id];
      for(const key of ['cap_brightness','cap_temperature','cap_transition'])delete t[key];
      if(!Object.keys(t).length)delete this._draft.per_light[id];
      this._dirty=true;this._render();return;
    }
    if(action==='reset-light-tuning'){
      const id=button.dataset.entity,ref=this._draft.per_light[id]?.library_reference;
      if(ref)this._draft.per_light[id]={library_reference:ref};else delete this._draft.per_light[id];this._dirty=true;this._render();return;}
    if(action==='remove-source'){this._unlinkSource(Number(button.dataset.index));return;}
    if(action==='remove-control'){this._unlinkControl(button.dataset.group);return;}
    if(action==='refresh-control-events'){await this._refreshControlEvents(button.dataset.group);return;}
    for(const kind of ['light','relay']){
      const key=kind==='light'?'lights':'relay_outputs';
      if(action==='add-'+kind){if(!this._wiringVisibility()[kind==='light'?'lights':'relays'])return;const entity=this.shadowRoot.getElementById('add-'+kind)?.value;
        if(entity&&!this._draft[key].includes(entity)){this._draft[key].push(entity);this._error='';this._suggestNewArea();this.shadowRoot.getElementById('add-'+kind).value='';this._dirty=true;this._render();}return;}
      if(action==='remove-'+kind){const idx=Number(button.dataset.index);const [old]=this._draft[key].splice(idx,1);
        if(kind==='light')delete this._draft.per_light[old];this._error='';this._suggestNewArea();this._dirty=true;this._render();return;}
      if(action==='move-'+kind){const idx=Number(button.dataset.index),dest=idx+Number(button.dataset.direction);
        if(dest>=0&&dest<this._draft[key].length){const [e]=this._draft[key].splice(idx,1);this._draft[key].splice(dest,0,e);this._dirty=true;this._render();}return;}
    }
  }

};}
