/* Guided diagnostics stay outside the normal editor. */
export function guidedView(esc){return {
  async _effectiveDay(button){
    const target=button.closest('.named-schedule').querySelector('[data-effective-preview]');
    button.disabled=true;
    try{
      const data=await this._ws('effective_day',{entry_id:this._entryId,weekday:Number(button.dataset.day),schedule:JSON.parse(button.dataset.plan)});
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
    const pin=()=>draft.per_light?.[output.value]?.library_reference;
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
  async _probeDialog(){
    if(!this._hass?.user?.is_admin||this._dirty||!this._zoneKey||this.shadowRoot.querySelector('[data-probe-dialog]'))return;
    const dialog=document.createElement('dialog'),entry_id=this._entryId,light_key=this._zoneKey;
    dialog.className='import-dialog';dialog.dataset.probeDialog='';
    dialog.setAttribute('aria-labelledby','probe-title');
    dialog.innerHTML=`<header class="import-header"><h2 id="probe-title">${this._html("Test one bulb")}</h2>
      <label class="field">${this._html("Output")}<select>${this._draft.lights.map(id=>`<option value="${esc(id)}">${esc(this._entityName(id))} · ${esc(id)}</option>`).join('')}</select></label></header>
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
