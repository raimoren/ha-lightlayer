/* The chart edits the same draft as the numeric fields. Clock coordinates are
 * local wall time. Solar anchors retain their offset and use fallback times. */
export function scheduleChart(esc){
  const keys=['day','evening','night'],week=[0,1,2,3,4,5,6];
  const clamp=(n,min,max)=>Math.max(min,Math.min(max,n));
  const minutes=t=>Number(t.slice(0,2))*60+Number(t.slice(3,5));
  const clock=m=>[Math.floor(m/60),m%60].map(n=>String(n).padStart(2,'0')).join(':');
  const offsetText=n=>(n<0?'-':'+')+clock(Math.abs(n));
  const formats=new Map();
  // Apply offsets to an instant before converting to the controller's local day.
  function sunDay(calendar,day,delta=0){
    return calendar?.days[2+(day-calendar.weekday+7)%7+delta];
  }
  function summerWeight(mode,sun){
    if(mode==='summer')return 1;
    if(mode==='winter')return 0;
    if(mode==='auto'&&sun?.sunset>sun?.sunrise)return clamp(((sun.sunset-sun.sunrise)/3600000-8)/8,0,1);
    return null;
  }
  function applySeason(p,weight){
    if(weight===null)return p;
    const out={...p};
    for(const k of ['brightness','kelvin']){
      const a=p.winter?.[k]??p[k],b=p.summer?.[k]??p[k];
      out[k]=Math.round(a+(b-a)*weight);
    }
    return out;
  }
  function percentAt(calendar,day,x,delta=0){
    const time=offset=>solarTime(calendar,day,{anchor:'daylight',offset},delta);
    const start=time(0),end=time(100);
    return start!==null&&end>start?clamp(Math.round((x-start)*100/(end-start)),0,100):50;
  }
  function solarTime(calendar,day,p,delta=0){
    if(!calendar||!p.anchor||p.anchor==='clock')return null;
    const i=2+(day-calendar.weekday+7)%7;
    const sun=calendar.days[i+delta];
    const at=p.anchor==='daylight'
      ? (sun?.sunset>sun?.sunrise?p.offset===0?sun.sunrise:p.offset===100?sun.sunset:Math.round((sun.sunrise+(sun.sunset-sun.sunrise)*p.offset/100)/60000)*60000:NaN)
      : sun?.[p.anchor]+60000*p.offset;
    if(!Number.isFinite(at))return null;
    const zone=calendar.zone;
    if(!formats.has(zone))formats.set(zone,new Intl.DateTimeFormat('en-GB',{
      timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}));
    const parts=Object.fromEntries(formats.get(zone).formatToParts(at).map(x=>[x.type,x.value]));
    const date=Date.UTC(+parts.year,+parts.month-1,+parts.day);
    return (date-Date.parse(calendar.days[i].date))/60000+Number(parts.hour)*60+Number(parts.minute);
  }
  // Approximate display whites, independent of bulb gamut and display calibration.
  const whites=[[1800,[255,128,20]],[2700,[255,167,87]],[4000,[255,206,157]],
    [5500,[255,237,222]],[6500,[255,254,250]],[10000,[198,218,255]]];
  const hex=channels=>'#'+channels.map(n=>Math.round(n).toString(16).padStart(2,'0')).join('');
  const mix=(a,b,f)=>hex(a.map((n,i)=>n+(b[i]-n)*f));
  const channels=c=>c.slice(1).match(/../g).map(n=>parseInt(n,16));
  const valid=c=>/^#[0-9a-f]{6}$/i.test(c)&&c!=='#000000';
  function white(k){
    k=clamp(Number(k)||3000,1800,10000);
    const i=whites.findIndex(([limit])=>k<=limit);
    if(!i)return hex(whites[0][1]);
    const [lo,a]=whites[i-1],[hi,b]=whites[i];
    return mix(a,b,(k-lo)/(hi-lo));
  }
  const lightFill='linear-gradient(#fff4bd,#eba43a)';
  function paint(model,key){
    const color=p=>key==='rgb'?(valid(p.rgb)?p.rgb:model.limits.kelvin?white(p.kelvin):'#555964'):white(p.kelvin);
    const points=[{...model.at(0),x:0},...model.today,{...model.at(1440),x:1440}];
    const stops=[],clip=['0% 100%'];
    let last;
    for(const p of points){
      const x=p.x/14.4+'%';
      const smooth=model.linear&&(key!=='rgb'||!!last?.rgb===!!p.rgb);
      if(last&&!smooth)stops.push(color(last)+' '+x);
      stops.push(color(p)+' '+x);
      if(key!=='rgb'){
        const [lo,hi]=model.limits[key];
        const point=v=>x+' '+(100-clamp((v-lo)*100/(hi-lo),0,100))+'%';
        if(last&&!model.linear)clip.push(point(last[key]));
        clip.push(point(p[key]));
      }
      last=p;
    }
    const fill=key==='brightness'?lightFill:('linear-gradient(to right,'+stops.join(',')+')');
    return 'background:'+fill+(key==='rgb'?'':';clip-path:polygon('+clip.join(',')+',100% 100%)');
  }
  function series(rows,day,linear,calendar,mode){
    const points=[];
    for(const delta of [-2,-1,0,1,2]){
      const weight=summerWeight(mode,sunDay(calendar,day,delta));
      rows.forEach((p,index)=>{
        if(!p.time||!p.weekdays.includes((day+delta+7)%7))return;
        const solar=solarTime(calendar,day,p,delta);
        const x=solar??(minutes(p.time)+delta*1440);
        points.push({...applySeason(p,weight),index,x,delta,solar:solar!==null,time:clock((x%1440+1440)%1440)});
      });
    }
    points.sort((a,b)=>a.x-b.x||a.index-b.index);
    const today=points.filter(p=>p.x>=0&&p.x<1440);
    function at(t){
      const i=points.findLastIndex(p=>p.x<=t),a=points[i]||points[0],b=points[i+1];
      if(!a)return {brightness:50,kelvin:3000,category:'day'};
      if(!linear||!b||a.x===b.x)return a;
      const ratio=(t-a.x)/(b.x-a.x);
      return {...a,rgb:valid(a.rgb)&&valid(b.rgb)?mix(channels(a.rgb),channels(b.rgb),ratio):a.rgb,
        brightness:Math.round(a.brightness+(b.brightness-a.brightness)*ratio),
        kelvin:25*Math.round((a.kelvin+(b.kelvin-a.kelvin)*ratio)/25)};
    }
    return {today,at};
  }
  return {
    _dayNames(){
      return [this._t("Mon"),this._t("Tue"),this._t("Wed"),this._t("Thu"),this._t("Fri"),this._t("Sat"),this._t("Sun")];
    },
    _groupName(days){
      if(days.length===7)return this._t("Every day");
      if(days.join()==='0,1,2,3,4')return this._t("Workdays");
      if(days.join()==='5,6')return this._t("Weekend");
      return days.map(d=>this._dayNames()[d]).join(', ');
    },
    _weekRows(v){
      const rows=v.schedule_periods||[];
      if(!rows.length||rows.every(p=>p.weekdays.length===7||Object.hasOwn(p,'schedule_group')))return rows;
      // RC2 split shared points on edit. Reunite equivalent days in the view,
      // but never merge intentional copies, or change the saved draft on open.
      const signatures=new Map();
      const source=week.map(day=>{
        const points=rows.filter(p=>p.weekdays.includes(day));
        if(points.some(p=>Object.hasOwn(p,'schedule_group')))return day;
        const key=JSON.stringify(points.map(p=>[p.category,p.anchor,p.time,p.offset,p.brightness,p.kelvin,
          p.rgb,p.winter?.brightness,p.winter?.kelvin,p.summer?.brightness,p.summer?.kelvin]));
        if(!signatures.has(key))signatures.set(key,day);
        return signatures.get(key);
      });
      return rows.map(p=>({...p,weekdays:week.filter(d=>p.weekdays.includes(source[d]))})).filter(p=>p.weekdays.length);
    },
    _dayScope(v,rows=this._weekRows(v)){
      this._dayScopes??=new WeakMap();
      const saved=this._dayScopes.get(v);
      // Legacy points can span multiple schedules. Partition by the complete
      // set of starts, without touching the draft just for viewing it.
      const sets=new Map();
      for(const d of week){
        const indices=[];
        rows.forEach((p,i)=>{if(p.weekdays.includes(d))indices.push(i);});
        const key=indices.join();
        if(!sets.has(key))sets.set(key,{indices,days:[],label:rows[indices[0]]?.schedule_group||''});
        sets.get(key).days.push(d);
      }
      const groups=[...sets.values()];
      const focus=saved?.focus??this._liveCalendar?.weekday??this._scheduleDay??0;
      const active=groups.findIndex(g=>g.days.includes(focus));
      groups.forEach((g,i)=>{
        g.name=g.label||this._groupName(g.days);
        g.color=['#029ad0','#df8728','#9766d9','#18986e','#d95678','#859927','#96705a'][i];
      });
      return {groups,active,focus,days:groups[active].days,compare:groups.length>1&&!!saved?.compare};
    },
    _weekControls(model){
      const {groups,active,compare}=model;
      if(!model.named&&model.v.schedule_mode==='illuminance')return '';
      return `<div class="ll-week">
        <div class="inline" role="group" aria-label="${this._html("Edit points for")}">
        ${groups.map((g,i)=>`<button type="button" class="btn ll-schedule" data-schedule-tab="${i}" aria-pressed="${i===active}" style="--tab-color:${g.color}">
          <strong>${esc(g.name)}</strong><small>${esc(g.days.map(d=>this._dayNames()[d]).join(' '))}</small></button>`).join('')}
        <button type="button" class="btn" data-schedule-op="manage" aria-label="${this._html("Manage schedule")}">⋯</button>
        ${groups.length<7?`<button type="button" class="btn" data-schedule-op="new">+ ${this._html("Add schedule")}</button>`:''}</div>
        ${groups.length>1?`<label class="inline"><input type="checkbox" data-compare ${compare?'checked':''}>${this._html("Compare schedules")}</label>`:''}
        ${compare?`<div class="inline ll-legend">${groups.map((g,i)=>`<span style="--tab-color:${g.color}" class="${i===active?'current':''}">${esc(g.name)} · ${esc(this._dayNames()[i===active?model.day:g.days[0]])}</span>`).join('')}</div>
        <div data-comparison class="hint" aria-live="off"></div>`:''}
      </div>`;
    },
    _bindWeek(box,model){
      const settings=this._periodSettings(model.scope);
      const select=(focus,compare)=>{
        this._dayScopes.set(settings,{focus,compare});
        this._chartPage=0;
        this._render();
      };
      for(const b of box.querySelectorAll('[data-schedule-tab]')){
        b.onclick=()=>select(model.groups[Number(b.dataset.scheduleTab)].days[0],model.compare);
      }
      const toggle=box.querySelector('[data-compare]');
      if(toggle)toggle.onchange=()=>select(model.day,toggle.checked);
      for(const b of box.querySelectorAll('[data-schedule-op]')){
        b.onclick=()=>this._scheduleDialog(model,b.dataset.scheduleOp);
      }
    },
    _scheduleDialog(model,op){
      const {scope,groups,active,days}=model,settings=this._periodSettings(scope);
      const dialog=document.createElement('dialog');
      dialog.className='ll-point-editor';
      const current=groups[active],names=this._dayNames();
      const create=op==='new',merge=op==='merge',edit=op==='manage';
      const options=groups.map((g,i)=>`<option value="${i}" ${active===i?'selected':''}>${esc(g.name)} · ${esc(g.days.map(d=>names[d]).join(' '))}</option>`);
      const others=options.filter((_,i)=>i!==active).join('');
      dialog.innerHTML=`<form><h2>${create?this._html("Add schedule"):esc(current.name)}</h2>
        ${create?`<label class="field">${this._html("Copy from")}<select name="source">${options.join('')}</select></label>`:''}
        ${merge?'':`<label class="field">${this._html("Schedule name")}<input name="label" maxlength="40" value="${esc(edit?current.label:'')}" placeholder="${this._html("Automatic")}"></label>
        <fieldset class="ll-copy-days"><legend>${this._html("Weekdays")}</legend>
        <div><button type="button" class="btn" data-preset="work">${this._html("Workdays")}</button>
        <button type="button" class="btn" data-preset="end">${this._html("Weekend")}</button>
        <button type="button" class="btn" data-preset="custom">${this._html("Custom")}</button></div>
        <div>${names.map((name,i)=>`<label><input type="checkbox" name="dest" value="${i}" ${edit&&days.includes(i)?'checked':''}> ${esc(name)}</label>`).join('')}</div></fieldset>`}
        ${!create&&others?`<label class="field" data-transfer>${this._html("Move released days to")}<select name="target">${others}</select></label>`:''}
        <p role="status" class="warning"></p>
        <div class="inline"><button type="button" class="btn" data-cancel>${this._html("Cancel")}</button>
        <button type="submit" class="btn primary">${merge?this._html("Merge and remove"):create?this._html("Create schedule"):this._html("Apply")}</button></div>
        ${edit?`<div class="inline">${groups.length<7?`<button type="button" class="btn" data-next="new">${this._html("Duplicate")}</button>`:''}
        ${others?`<button type="button" class="btn danger" data-next="merge">${this._html("Merge and remove")}</button>`:''}</div>`:''}</form>`;
      const form=dialog.querySelector('form'),fields=form.elements;
      const selected=()=>new FormData(form).getAll('dest').map(Number);
      const status=form.querySelector('[role=status]');
      const refresh=()=>{
        const chosen=selected(),released=days.filter(d=>!chosen.includes(d));
        const transfer=form.querySelector('[data-transfer]');
        if(transfer)transfer.hidden=!released.length;
        const changes=groups.filter((g,i)=>(create?i!==Number(fields.source.value):i!==active)&&g.days.some(d=>chosen.includes(d)));
        if(!create&&released.length)changes.push(current);
        const invalid=!merge&&(!chosen.length||(create&&chosen.length===7)||(edit&&!others&&released.length));
        status.textContent=invalid?this._t("Keep at least one day in each schedule."):
          changes.length?this._t("This replaces the schedule for: ")+changes.flatMap(g=>g.days.filter(d=>g===current&&!create?!chosen.includes(d):chosen.includes(d))).map(d=>names[d]).join(', '):'';
        form.querySelector('[type=submit]').disabled=invalid;
      };
      for(const b of form.querySelectorAll('[data-preset]'))b.onclick=()=>{
        for(const x of form.querySelectorAll('[name=dest]'))x.checked=b.dataset.preset==='work'?+x.value<5:b.dataset.preset==='end'&&+x.value>=5;
        refresh();
      };
      for(const b of form.querySelectorAll('[data-next]'))b.onclick=()=>{
        dialog.close();dialog.remove();this._scheduleDialog(model,b.dataset.next);
      };
      form.onchange=refresh;
      form.oninput=refresh;
      form.querySelector('[data-cancel]').onclick=()=>dialog.close();
      dialog.onclose=()=>dialog.remove();
      form.onsubmit=e=>{
        e.preventDefault();
        if(form.querySelector('[type=submit]').disabled)return;
        const chosen=selected(),target=Number(fields.target?.value);
        const plan=groups.map((g,i)=>({...g,days:week.filter(d=>chosen.includes(d)?edit&&i===active:
          !create&&days.includes(d)?i===target:g.days.includes(d))}));
        if(create)plan.push({...groups[Number(fields.source.value)],days:chosen});
        if(!merge)plan[create?groups.length:active].label=fields.label.value.trim();
        const keep=plan.filter(g=>g.days.length);
        const labels=keep.map(g=>(g.label||this._groupName(g.days)).toLowerCase());
        if(new Set(labels).size!==labels.length){status.textContent=this._t("Choose a different schedule name.");return;}
        refresh();
        if(status.textContent&&!window.confirm(status.textContent))return;
        const next=this._groupRows(model,keep);
        if(next.length>1440){status.textContent=this._t("Too many periods. Remove a point before splitting days.");return;}
        settings.schedule_periods=next;
        this._dayScopes.set(settings,{focus:merge?plan[target].days[0]:chosen[0],compare:model.compare&&keep.length>1});
        dialog.close();
        this._chartPage=0;
        this._periodChanged(scope);
      };
      refresh();
      this.shadowRoot.append(dialog);
      dialog.showModal();
    },
    _groupRows(model,plan){
      // Keep relative order for coincident solar events and unique period names.
      const names=new Set();
      return plan.flatMap(g=>(model.named?g.indices.map(i=>model.rows[i]):model.rows).map(row=>{
        let name=row.name,n=2;
        while(names.has(name.toLowerCase())){
          const suffix=' ('+(n++)+')';
          name=row.name.slice(0,60-suffix.length)+suffix;
        }
        names.add(name.toLowerCase());
        return {...structuredClone(row),name,weekdays:[...g.days],schedule_group:g.label};
      }));
    },
    _scopedPoint(model,index,point){
      const {rows,days}=model;
      if(index<0)return {...point,weekdays:[...days],schedule_group:model.groups[model.active].label};
      const original=rows[index];
      const weekdays=original.weekdays.filter(d=>days.includes(d));
      if(weekdays.length===original.weekdays.length)return point;
      // Period names are unique in stored schedules. Leave the original on the untouched days.
      let name=point.name;
      if(name===original.name){
        const label=weekdays.map(d=>this._dayNames()[d]).join(', ');
        let n=1;
        do{
          const suffix=' ('+label+(n===1?'':' '+n)+')';
          name=original.name.slice(0,60-suffix.length)+suffix;
          n++;
        }while(rows.some(p=>p.name.toLowerCase()===name.toLowerCase()));
      }
      return {...point,name,weekdays};
    },
    _writePoint(model,index,point){
      const {rows,scope}=model,settings=this._periodSettings(scope);
      const next=rows.slice(),updated=this._scopedPoint(model,index,point);
      if(!updated.weekdays.length&&rows[index]?.weekdays.length)return;
      if(index>=0&&JSON.stringify(rows[index])===JSON.stringify(point))return;
      if(index<0){index=next.length;next.push(updated);}
      else{
        const old=rows[index],other=old.weekdays.filter(d=>!model.days.includes(d));
        if(other.length){
          next[index]={...old,weekdays:other};
          next.splice(++index,0,updated);
        }else next[index]=updated;
      }
      if(next.length>1440){this._error=this._t("Too many periods. Remove a point before splitting days.");this._render();return;}
      settings.schedule_periods=next;
      this._showPeriod(next,index,model.days);
      this._periodChanged(scope);
    },
    _removePoint(scope,index){
      const model=this._chartModel(scope);
      const rows=model.rows.slice(),old=rows[index];
      const keep=old.weekdays.filter(d=>!model.days.includes(d));
      if(keep.length)rows[index]={...old,weekdays:keep};else rows.splice(index,1);
      if(week.some(d=>!rows.some(p=>p.weekdays.includes(d)))){
        this._error=this._t("Keep at least one point on every day.");
        this._render();return;
      }
      const settings=this._periodSettings(scope);
      settings.schedule_periods=rows;
      this._periodChanged(scope);
    },
    // Sort only the view. Original indices bind edits and preserve tie priority.
    _timeBasis(v,scope){
      const {focus}=this._dayScope(v);
      const solar=v.schedule_periods.some(p=>p.weekdays.includes(focus)&&p.anchor!=='clock');
      return `<label class="field">${this._html("Time basis")}
        <select data-basis="${scope}"><option value="fixed" ${solar?'':'selected'}>${this._html("Fixed clock times")}</option>
        <option value="sun" ${solar?'selected':''}>${this._html("Sunrise and sunset")}</option></select></label>`;
    },
    _changeBasis(scope,basis){
      const v=this._periodSettings(scope),model=this._chartModel(scope);
      if(model.rows.some(p=>p.weekdays.includes(model.day)&&p.weekdays.length!==model.days.length)){
        const expanded=this._groupRows(model,model.groups);
        if(expanded.length>1440){this._error=this._t("Too many periods. Remove a point before splitting days.");this._render();return;}
        v.schedule_periods=expanded;
      }else v.schedule_periods=model.rows;
      const rows=v.schedule_periods.filter(p=>p.weekdays.includes(model.day));
      this._anchors??=new WeakMap();
      const starts=this._periodOrder(rows);
      const restored=rows.some(p=>this._anchors.has(p));
      const dawn=starts.find(i=>rows[i].category==='day')??starts[0];
      const dusk=starts.find(i=>i!==dawn&&rows[i].category==='evening')??starts.filter(i=>i!==dawn).at(-1);
      rows.forEach((p,i)=>{
        if(basis==='fixed'){
          if(p.anchor!=='clock'){
            this._anchors.set(p,{anchor:p.anchor,offset:p.offset,time:p.time});
            p.time=this._resolvedClock(p);
          }
          p.anchor='clock';p.offset=0;
        }else if(restored)Object.assign(p,this._anchors.get(p)||{});
        else if(i===dawn||i===dusk){p.anchor=i===dawn?'sunrise':'sunset';p.offset=0;}
      });
      if(model.days.length===7)v.schedule_mode=basis;
      this._chartPage=0;
      this._periodChanged(scope);
    },
    _resolvedSeries(rows,day,linear,mode){
      return series(rows,day,linear,this._solar,mode);
    },
    _dayPercent(x){return percentAt(this._solar,Number(this._scheduleDay??0),x);},
    _resolvedClock(p){
      const m=solarTime(this._solar,Number(this._scheduleDay??0),p);
      return m===null?p.time:clock((m%1440+1440)%1440);
    },
    _periodOrder(rows){
      const times=rows.map(p=>minutes(this._resolvedClock(p)||'00:00'));
      return rows.map((_,i)=>i).sort((a,b)=>times[a]-times[b]);
    },
    _solarRows(v){
      const rows=this._chartRows({...this._defaults,...v,schedule_periods:[]});
      rows[0].anchor='sunrise';
      rows[v.schedule_mode==='sun'?1:2].anchor='sunset';
      if(v.schedule_mode==='sun_binary')rows.splice(1,1);
      return rows;
    },
    _basicOrder(v){
      const rows=v.schedule_mode==='sun'?this._solarRows(v):this._chartRows({...this._defaults,...v,schedule_periods:[]});
      if(v.schedule_mode==='sun_binary'){
        rows[0].anchor='sunrise';
        rows[2].anchor='sunset';
      }
      return this._periodOrder(rows).map(i=>rows[i].category);
    },
    _showPeriod(rows,index,days=week){
      this._chartPage=Math.max(0,Math.floor(this._periodOrder(rows).filter(i=>rows[i].weekdays.some(d=>days.includes(d))).indexOf(index)/6));
    },
    _scheduleDesigner(v,scope){
    const rows=this._weekRows(v);
    const days=this._dayScope(v,rows).days;
    const visible=this._periodOrder(rows).filter(i=>!rows[i].weekdays.length||rows[i].weekdays.some(d=>days.includes(d)));
    const page=Math.min(this._chartPage||0,Math.max(0,Math.ceil(visible.length/6)-1)),first=page*6;
    const pager=visible.length>6?`<div class="inline"><button type="button" class="btn" data-chart-page="${page-1}" ${page?'':'disabled'}>←</button>${first+1}–${Math.min(first+6,visible.length)} / ${visible.length}<button type="button" class="btn" data-chart-page="${page+1}" ${first+6>=visible.length?'disabled':''}>→</button></div>`:'';
    const attrs=`data-schedule-scope="${scope}"`;const sel=(i,k,value,options)=>`<select ${attrs} data-period="${i}" data-period-field="${k}">${options.map(([a,b])=>`<option value="${esc(a)}" ${value===a?'selected':''}>${esc(b)}</option>`).join('')}</select>`;const field=(i,k,title,ty,val,limits='')=>`<div class="field"><label>${esc(title)}</label><input ${attrs} data-period="${i}" data-period-field="${k}" type="${ty}" ${limits} value="${esc(val)}"></div>`;return `<details class="card" id="ll-points-${scope}" ${!rows.length||this._pointListOpen?.has(v)?'open':''}><summary>${this._html("Schedule points")} · ${visible.length||this._chartModel(scope).rows.length}</summary><div class="inline">${days.length<7?'':rows.length?`<button class="btn" data-action="basic-schedule" ${attrs}>${this._html("Use three periods")}</button>`:`<button class="btn" data-action="named-schedule" ${attrs}>${this._html("Customize periods")}</button>`}</div>${rows.length?`<p class="hint">${this._html("Each start lasts until the next start. Assign a Day / Evening / Night category for existing behavior conditions. Choose at least one period for every day.")}</p>${pager}${visible.slice(first,first+6).map(i=>{const p=rows[i];return `<div class="card" style="margin-top:12px"><div class="inline"><b class="grow">${esc(this._resolvedClock(p))} · ${esc(p.name||this._t("Period ")+(i+1))}</b><button class="btn danger" data-action="remove-period" data-index="${i}" ${attrs}>${this._html("Remove")}</button></div><div class="grid">${field(i,'name',this._t("Period name"),'text',p.name,'maxlength="60"')}<div class="field"><label>${this._html("Rule category")}</label>${sel(i,'category',p.category,[['day',this._t("Day")],['evening',this._t("Evening")],['night',this._t("Night")]])}</div><div class="field"><label>${this._html("Time anchor")}</label>${sel(i,'anchor',p.anchor,[['clock',this._t("Clock time")],['sunrise',this._t("Sunrise")],['sunset',this._t("Sunset")],['daylight',this._t("Daylight (%)")]])}</div>${field(i,'time',p.anchor==='clock'?this._t("Starts at"):this._t("Fallback clock time"),'time',p.time)}${p.anchor==='daylight'?field(i,'offset',this._t("Daylight (%)"),'number',p.offset,'min="0" max="100"'):p.anchor!=='clock'?field(i,'offset',this._t("Solar offset (min)"),'number',p.offset,'min="-180" max="180"'):''}${field(i,'brightness',this._t("Brightness (%)"),'number',p.brightness,'min="1" max="100"')}${v.set_color_temperature===false?'':field(i,'kelvin',this._t("Color temperature (K)"),'number',p.kelvin,'min="1800" max="10000" step="1"')}</div></div>`}).join('')}<button class="btn" data-action="add-period" ${attrs} ${rows.length>=1440?'disabled':''}>${this._html("+ Add period")}</button>`:`<p class="hint">${this._html("Start with the three familiar periods, or add named clock / solar periods with weekday schedules.")}</p>`}</details>`;},
    _chartRows(v){
      if(v.schedule_periods?.length)return v.schedule_periods;
      const labels=[this._t("Day"),this._t("Evening"),this._t("Night")];
      return keys.map((category,i)=>({...(v.schedule_colors?.[category]?{rgb:v.schedule_colors[category]}:{}),category,name:labels[i],weekdays:[...week],anchor:'clock',offset:0,
        time:String(v[category+'_start']||['07:00','18:00','22:00'][i]).slice(0,5),
        brightness:v[category+'_brightness']??[85,50,10][i],kelvin:v[category+'_kelvin']??[4000,3000,2200][i]}));
    },
    _chartLimits(scope,v){
      const limits={brightness:[1,100],kelvin:v.set_color_temperature===false?null:[1800,10000]};
      if(scope!=='local')return limits;
      const ids=v.lights||[],caps=this._outputDiscovery?.lights||{};
      if(!ids.length)return limits;
      const supports=(id,field,key)=>v.per_light?.[id]?.[field]??(caps[id]?.available?caps[id][key]:null);
      if(ids.every(id=>supports(id,'cap_brightness','brightness')===false))limits.brightness=null;
      const whites=ids.filter(id=>supports(id,'cap_temperature','color_temperature')!==false);
      if(!whites.length)limits.kelvin=null;
      else if(limits.kelvin&&whites.length===1){
        const id=whites[0],cap=caps[id],t=v.per_light?.[id],offset=Number(t?.kelvin_offset??v.output_roles?.[t?.role]?.kelvin_offset??0);
        const lo=Math.max(1800,(cap?.min_color_temp_kelvin??1800)-offset),hi=Math.min(10000,(cap?.max_color_temp_kelvin??10000)-offset);
        if(lo<hi)limits.kelvin=[lo,hi];
      }
      return limits;
    },
    _chartModel(scope){
      const v={...this._defaults,...this._periodSettings(scope)},named=!!v.schedule_periods?.length;
      const normalized=this._weekRows(v);
      const {days,focus:day,groups,active,compare}=this._dayScope(this._periodSettings(scope),normalized);
      this._scheduleDay=day;
      if(this._previewCalendar)this._solar={...this._previewCalendar,weekday:day};
      const sun=!named&&['sun','sun_binary'].includes(v.schedule_mode);
      const rows=named?normalized:sun?this._solarRows(v):this._chartRows(v),linear=(named||v.schedule_mode!=='illuminance')&&v.schedule_interpolation==='linear';
      const solar=rows.some(p=>p.anchor!=='clock');
      const fallback=(!named&&v.schedule_mode==='illuminance')||
        rows.some(p=>p.weekdays.includes(day)&&p.anchor!=='clock'&&solarTime(this._solar,day,p)===null);
      const colors=!!v.schedule_colors?.enabled;
      const overlays=compare?groups.filter((_,i)=>i!==active).map(g=>{
        const other=g.days[0];
        const calendar=this._previewCalendar?{...this._previewCalendar,weekday:other}:this._solar;
        return {...g,...series(rows,other,linear,calendar,v.schedule_season)};
      }):[];
      return {scope,v,rows,colors,named,day,days,groups,active,compare,overlays,linear,fallback,solar,canAdd:(named||sun||!fallback)&&rows.length<1440,
        limits:this._chartLimits(scope,v),...series(rows,day,linear,this._solar,v.schedule_season)};
    },
    _chartPath(model,key){
      const [lo,hi]=model.limits[key],y=n=>100-clamp((n-lo)*100/(hi-lo),0,100);
      let d=`M0 ${y(model.at(0)[key])}`;
      for(const p of model.today)d+=model.linear?` L${p.x} ${y(p[key])}`:` H${p.x} V${y(p[key])}`;
      return d+(model.linear?` L1440 ${y(model.at(1440)[key])}`:' H1440');
    },
    _seasonControls(model){
      if(!model.named)return '';
      const mode=model.v.schedule_season||'off',sun=sunDay(this._solar,model.day);
      const weight=summerWeight(mode,sun);
      const warnings=new Set();
      // Compare against a long day centered on local noon, independent of storage order.
      const reference=p=>({sunrise:240+p.offset,sunset:1200+p.offset,daylight:240+9.6*p.offset,
        clock:minutes(model.rows[p.index].time)})[p.anchor];
      const points=model.today;
      for(let i=1;i<points.length;i++){
        const a=points[i-1],b=points[i];
        if(a.x===b.x||(!a.delta&&!b.delta&&reference(a)>reference(b))){
          warnings.add(a.name+' '+a.time+' / '+b.name+' '+b.time);
        }
      }
      return `<div class="inline">
        <label class="field">${this._html("Seasonal values")}<select data-season>
        ${[['off',this._t("Off")],['auto',this._t("By day length")],['winter',this._t("Winter")],['summer',this._t("Summer")]]
          .map(([k,label])=>`<option value="${k}" ${mode===k?'selected':''}>${esc(label)}</option>`).join('')}</select></label>
        <label class="field">${this._html("Preview date")}<input type="date" min="1971-01-01" max="2099-12-31" data-sun-date value="${esc(sun?.date||'')}"></label>
        ${this._previewCalendar?`<button type="button" class="btn" data-sun-reset>${this._html("Today")}</button>`:''}</div>
        ${mode!=='off'?`<p class="hint">${this._html("Edit seasonal values in each point. The graph shows the result.")}
        ${mode==='auto'?this._html("Winter up to 8 hours of daylight, summer from 16 hours. Between them the values blend. This does not measure lux.")+' '+
          (weight===null?this._html("No solar data. Using base values."):this._html("Summer")+' '+Math.round(weight*100)+'%'):''}</p>`:''}
        ${warnings.size?`<p role="status" class="warning">${this._html("Points coincide or change order compared with a 04:00–20:00 day. At equal times the last entry wins.")}
          ${esc([...warnings].join(' · '))}</p>`:''}`;
    },
    _interpolationControls({v,named,linear}){
      if(!named&&v.schedule_mode==='illuminance')return '';
      return `<div class="ll-interpolation" role="group" aria-label="${this._html("Between periods")}">
        <span>${this._html("Between periods")}</span>
        <div><button type="button" class="btn" data-interpolation="step" aria-pressed="${!linear}">${this._html("Step")}</button>
        <button type="button" class="btn" data-interpolation="linear" aria-pressed="${linear}">${this._html("Smooth")}</button></div>
        ${linear&&v.profile_apply_mode!=='continuous'?`<small class="hint">${this._html("Smooth values are calculated at switch-on. Enable Update while ON for ongoing adjustment.")}</small>`:''}
      </div>`;
    },
    _chartContent(model){
      const {named,day,fallback,canAdd,limits,today}=model;
      const track=(key,name,unit)=>{
        const band=key==='rgb';
        if(band?!model.colors:!limits[key])return '';
        const [lo,hi]=limits[key]||[0,1];
        return `<section><div class="ll-plot-label"><b>${name}</b><span>${band?"":lo+"–"+hi+" "+unit}</span></div>
          <div class="ll-plot" data-track="${key}" style="--curve:${model.groups[model.active].color};${band&&model.compare?'height:'+(40+model.overlays.length*8)+'px':''}">
          <div class="ll-fill" style="${paint(model,key)}"></div>
          ${band?model.overlays.map((g,i)=>`<div class="ll-color-row" title="${esc(g.name)}" style="bottom:${i*8}px;border-color:${g.color};${paint({...model,...g},key)}"></div>`).join(''):''}
          ${band?'':`<svg viewBox="0 0 1440 100" preserveAspectRatio="none" aria-hidden="true">${model.overlays.map(g=>`<path class="ll-overlay" style="stroke:${g.color}" d="${this._chartPath({...model,...g},key)}"/>`).join('')}
            <path style="stroke:${model.groups[model.active].color}" d="${this._chartPath(model,key)}"/></svg>`}
          ${today.map(p=>{
            const hint=`${p.name} · ${p.time}${p.anchor==='daylight'?' · '+p.offset+'%':p.solar?' · '+(p.anchor==='sunrise'?this._t('Sunrise'):this._t('Sunset'))+' '+offsetText(p.offset):''} · ${band?p.rgb||this._t('Use white settings'):p[key]} ${unit}`;
            if(!model.days.some(d=>model.rows[p.index].weekdays.includes(d)))return `<span class="ll-node" aria-hidden="true" style="pointer-events:none;opacity:.5;left:${p.x/14.4}%;bottom:${band?50:clamp((p[key]-lo)*100/(hi-lo),0,100)}%"></span>`;
            return `<button type="button" class="ll-node" data-node="${p.index}" aria-label="${esc(hint)}" title="${esc(hint)}" style="left:${p.x/14.4}%;bottom:${band?50:clamp((p[key]-lo)*100/(hi-lo),0,100)}%"></button>`;
          }).join('')}</div></section>`;
      };
      if(!limits.brightness&&!limits.kelvin)return this._weekControls(model);
      return `${this._weekControls(model)}<div class="inline"><b class="grow">${this._html("Daily schedule")}</b>
        ${canAdd?`<button type="button" class="btn" data-point-add>+ ${this._html("Add point")}</button>`:''}</div>
        <p class="hint">${this._html("Drag a point or select it to edit exact values. All charts share the same times.")}
        ${canAdd?this._html("Select an empty spot to add a period.") :''}</p>
        ${model.solar&&!fallback?`<p class="hint">${this._html("Home Assistant solar times")} · ${esc(this._solar.days[2+(day-this._solar.weekday+7)%7].date)}</p>`:''}
        ${fallback?`<p class="hint">${model.solar?this._html("Solar calculation unavailable. Using fallback times."):this._html("These are fallback clock times. Solar and sensor rules still take priority.")}</p>`:''}
        ${model.named?`<small class="hint">${this._html("Season mode, color control and transitions apply to the whole week.")}</small>`:''}
        ${this._luxControl(model.v)}
        ${this._seasonControls(model)}
        <label class="inline"><input type="checkbox" data-enable-colors ${model.colors?'checked':''}>${this._html("Control colors")}</label>
        ${model.colors?`<p class="hint">${this._html("Select a point to choose a color. Lights without color support keep their white settings.")}</p>`:''}
        ${this._interpolationControls(model)}
        <div class="ll-tracks">
        ${track('brightness',this._html("Brightness"),'%')}
        ${track('kelvin',this._html("Color temperature (K)"),'K')}
        ${track('rgb',this._html("Point color"),'')}
        <div class="ll-ticks">${[0,6,12,18,24].map(h=>`<span>${clock(h*60)}</span>`).join('')}</div>
        <div class="ll-cursor" hidden><output></output></div></div>`;
    },
    _chart(scope){
      return `<div class="ll-chart" data-chart="${scope}">${this._chartContent(this._chartModel(scope))}</div>`;
    },
    _fadeChart(scope){
      return `<div class="ll-fades" data-fade-chart="${scope}">${['fade_in','fade_out'].map((k,i)=>`
        <div><div class="ll-plot-label"><b>${i?this._html("Fade out"):this._html("Fade in")}</b><output></output></div>
        <div class="ll-plot" data-fade-key="${k}"><div class="ll-fill" aria-hidden="true"></div><svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><path ${scope==='starter'&&!i?'id="starter-curve"':''}/></svg>
        <button type="button" role="slider" aria-label="${i?this._html("Fade out"):this._html("Fade in")}" aria-valuemin="0" aria-valuemax="60" class="ll-node" style="bottom:${i?0:100}%"></button></div>
        <div class="ll-ticks"><span>0 s</span><span></span></div></div>`).join('')}</div>`;
    },
    _pointError(model,index,point){
      const {rows}=model;
      point=this._scopedPoint(model,index,point);
      const duplicate=rows.some((p,i)=>i!==index&&p.anchor===point.anchor&&
        (p.anchor==='clock'?p.time===point.time:p.offset===point.offset)&&p.weekdays.some(d=>point.weekdays.includes(d)));
      if(duplicate)return this._t("Another period already starts at that time.");
      if(rows.some((p,i)=>i!==index&&p.name.trim().toLowerCase()===point.name.trim().toLowerCase())||!point.name.trim())
        return this._t("Choose a unique period name.");
      return '';
    },
    _commitPoint(model,index,point){
      const {scope,named,rows}=model,v=this._periodSettings(scope);
      if(!named&&model.days.length===7&&index>=0&&point.anchor===rows[index].anchor&&point.offset===rows[index].offset){
        const k=rows[index].category;
        v[k+'_start']=point.time+(scope==='starter'?'':':00');
        v[k+'_brightness']=point.brightness;v[k+'_kelvin']=point.kelvin;
        if(model.colors){
          if(point.rgb)v.schedule_colors[k]=point.rgb;
          else delete v.schedule_colors[k];
        }
      }else{
        return this._writePoint(model,index,point);
      }
      this._periodChanged(scope);
    },
    _editPoint(model,index,minute,attempt=null,warning=''){
      const {rows,named,limits,canAdd}=model;
      if(index<0&&!canAdd)return;
      const add=index<0,initial=model.at(minute);
      let n=rows.length+1;
      while(rows.some(p=>p.name===this._t("Period ")+n))n++;
      const point=attempt??(add?{name:this._t("Period ")+n,time:clock(minute),category:initial.category,anchor:'clock',
        offset:0,weekdays:[...model.days],...(model.colors&&initial.rgb?{rgb:initial.rgb}:{}),brightness:initial.brightness,kelvin:initial.kelvin}:{...rows[index]});
      const dialog=document.createElement('dialog');
      dialog.className='ll-point-editor';
      const number=(key,title)=>{
        if(!limits[key])return '';
        const [lo,hi]=limits[key];
        return `<label class="field">${title}<input type="number" required name="${key}" min="${lo}" max="${hi}" value="${clamp(point[key],lo,hi)}"></label>`;
      };
      dialog.innerHTML=`<form>
        <h2>${add?this._html("Add point"):this._html("Edit point")}</h2>
        <div class="grid cols2"><label class="field">${this._html("Time anchor")}
          <select name="anchor">${[['clock',this._t("Clock time")],['sunrise',this._t("Sunrise")],['sunset',this._t("Sunset")],['daylight',this._t("Daylight (%)")]].map(([k,n])=>`<option value="${k}" ${k===point.anchor?'selected':''}>${esc(n)}</option>`).join('')}</select></label>
          <label class="field" data-offset>${this._html("Offset (±H:MM)")}<input name="offset" required value="${offsetText(point.offset)}" placeholder="+1:10"></label>
          <label class="field" data-percent>${this._html("Daylight (%)")}<input type="number" name="percent" required min="0" max="100"
            value="${point.anchor==='daylight'?point.offset:percentAt(this._solar,model.day,minutes(this._resolvedClock(point)))}"></label></div>
        <label class="field"><span data-time-label></span><input type="time" name="time" autofocus required value="${esc(point.time)}"></label>
        ${add||named?`<label class="field">${this._html("Period name")}<input name="name" required maxlength="60" value="${esc(point.name)}"></label>`:''}
        <div class="grid cols2">${number('brightness',this._html("Brightness (%)"))}${number('kelvin',this._html("Color temperature (K)"))}</div>
        ${model.named&&model.v.schedule_season&&model.v.schedule_season!=='off'?`
          <p class="hint">${this._html("Leave empty to use the base value.")}</p>
          ${['winter','summer'].map(season=>`<fieldset><legend>${season==='winter'?this._html("Winter"):this._html("Summer")}</legend>
            <div class="grid cols2">${['brightness','kelvin'].filter(k=>limits[k]).map(k=>`<label class="field">
              ${k==='brightness'?this._html("Brightness (%)"):this._html("Color temperature (K)")}
              <input type="number" name="${season}-${k}" min="${limits[k][0]}" max="${limits[k][1]}" placeholder="${point[k]}" value="${point[season]?.[k]??''}"></label>`).join('')}</div>
          </fieldset>`).join('')}`:''}
        ${model.colors?`<div class="inline">
          <label><input type="checkbox" name="customColor" ${point.rgb?'checked':''}> ${this._html("Point color")}</label>
          <input type="color" aria-label="${this._html("Point color")}" name="rgb" value="${valid(point.rgb)?point.rgb:white(point.kelvin)}">
          <small>${this._html("Uncheck to use white settings.")}</small></div>`:''}
        <p class="hint">${this._html("Edit points for")} · ${esc(point.weekdays.filter(d=>model.days.includes(d)).map(d=>this._dayNames()[d]).join(', '))}</p>
        <p role="alert"></p><div class="inline"><button class="btn" type="button">${this._html("Cancel")}</button><button type="submit" class="btn primary">${this._html("OK")}</button></div>
      </form>`;
      const form=dialog.querySelector('form');
      if(model.colors)form.elements.rgb.oninput=()=>{form.elements.customColor.checked=true;};
      const anchor=form.elements.namedItem('anchor'),offset=form.elements.namedItem('offset');
      const sync=()=>{
        const fixed=anchor.value==='clock';
        const proportional=anchor.value==='daylight';
        form.elements.percent.disabled=!proportional;
        form.querySelector('[data-percent]').style.display=proportional?'':'none';
        offset.disabled=fixed||proportional;
        form.querySelector('[data-offset]').style.display=offset.disabled?'none':'';
        form.querySelector('[data-time-label]').textContent=fixed?this._t("Start time"):this._t("Fallback clock time");
      };
      anchor.onchange=sync;sync();
      form.querySelector('[role=alert]').textContent=warning;
      form.querySelector('button').onclick=()=>dialog.close();
      dialog.onclose=()=>dialog.remove();
      form.onsubmit=e=>{
        e.preventDefault();
        const fields=new FormData(form);
        for(const season of ['winter','summer']){
          const values={...point[season]};
          for(const k of ['brightness','kelvin']){
            const value=fields.get(season+'-'+k);
            if(value==='')delete values[k];
            else if(value!==null)values[k]=Number(value);
          }
          if(Object.keys(values).length)point[season]=values;
          else delete point[season];
        }
        if(model.colors){
          if(fields.has('customColor')){
            if(!valid(fields.get('rgb'))){
              form.querySelector('[role=alert]').textContent=this._t("Choose a color other than black. Use brightness to dim.");
              return;
            }
            point.rgb=fields.get('rgb');
          }else delete point.rgb;
        }
        point.anchor=anchor.value;
        const parts=/^([+-]?)([0-3]|0[0-3]):([0-5][0-9])$/.exec(offset.value.trim());
        point.offset=point.anchor==='daylight'?Number(fields.get('percent')):offset.disabled?0:parts?(parts[1]==='-'?-1:1)*(Number(parts[2])*60+Number(parts[3])):NaN;
        if(!Number.isFinite(point.offset)||Math.abs(point.offset)>180){
          form.querySelector('[role=alert]').textContent=this._t("Enter an offset from -3:00 to +3:00.");
          return;
        }
        point.time=fields.get('time');
        if(add&&point.anchor!=='clock'&&point.time===clock(minute))point.time=this._resolvedClock(point);
        if(fields.has('name'))point.name=fields.get('name').trim();
        for(const k of ['brightness','kelvin'])if(fields.has(k))point[k]=Number(fields.get(k));
        if(add)point.category=model.at(minutes(this._resolvedClock(point))).category;
        const error=this._pointError(model,index,point);
        if(error){form.querySelector('[role=alert]').textContent=error;return;}
        dialog.close();
        this._commitPoint(model,index,point);
      };
      this.shadowRoot.append(dialog);
      dialog.showModal();
    },
    _bindDayChart(box){
      const scope=box.dataset.chart;
      const refresh=()=>{
        box.innerHTML=this._chartContent(this._chartModel(scope));
        this._bindDayChart(box);
      };
      box.refresh=refresh;
      const model=this._chartModel(scope);
      this._bindWeek(box,model);
      for(const button of box.querySelectorAll('[data-interpolation]')){
        button.onclick=()=>{
          if(button.getAttribute('aria-pressed')==='true')return;
          const mode=button.dataset.interpolation;
          this._periodSettings(scope).schedule_interpolation=mode;
          this._periodChanged(scope);
          this.shadowRoot.querySelector(`[data-chart="${scope}"] [data-interpolation="${mode}"]`)?.focus({preventScroll:true});
        };
      }
      const list=this.shadowRoot.getElementById('ll-points-'+scope);
      if(list){
        const settings=this._periodSettings(scope);
        this._pointListOpen??=new WeakSet();
        list.ontoggle=()=>{
          if(list.isConnected&&model.named)this._pointListOpen[list.open?'add':'delete'](settings);
        };
      }
      for(const field of box.querySelectorAll('[data-feedback]')){
        field.onchange=()=>{
          const settings=this._periodSettings(scope),key=field.dataset.feedback;
          settings.lux_control=key==='sensor'&&!field.value?{}:{...settings.lux_control,[key]:key==='sensor'?field.value:field.valueAsNumber};
          this._periodChanged(scope);
        };
      }
      const season=box.querySelector('[data-season]');
      if(season)season.onchange=()=>{
        this._periodSettings(scope).schedule_season=season.value;
        this._periodChanged(scope);
      };
      const date=box.querySelector('[data-sun-date]'),reset=box.querySelector('[data-sun-reset]');
      const preview=async value=>{
        const token=this._dateRequest=Symbol();
        try{
          const calendar=value?await this._ws('preview_sun',{date:value}):this._liveCalendar;
          if(token!==this._dateRequest||!box.isConnected)return;
          this._previewCalendar=value?calendar:null;
          this._solar=calendar;
          // Calendar dates affect solar calculations only.
          this._render();
        }catch(e){this._error=e.message;this._render();}
      };
      if(date)date.onchange=()=>{if(date.validity.valid)preview(date.value);};
      if(reset)reset.onclick=()=>preview('');
      const toggle=box.querySelector('[data-enable-colors]');
      if(toggle)toggle.onchange=()=>{
        const settings=this._periodSettings(scope);
        settings.schedule_colors={...settings.schedule_colors,enabled:toggle.checked};
        this._periodChanged(scope);
      };
      const add=box.querySelector('[data-point-add]');
      if(add)add.onclick=()=>{
        const used=new Set(model.today.map(p=>p.x));
        let m=720;
        while(used.has(m)&&used.size<1440)m=(m+1)%1440;
        this._editPoint(model,-1,m);
      };
      const cursor=box.querySelector('.ll-cursor');
      const comparison=box.querySelector('[data-comparison]');
      const readout=(t,active=model)=>{
        if(!comparison)return;
        comparison.textContent=clock(t)+' · '+model.groups.map((g,i)=>{
          const p=(i===model.active?active:model.overlays.find(o=>o.days===g.days)).at(t);
          return [g.name,model.limits.brightness&&p.brightness+'%',model.limits.kelvin&&p.kelvin+' K',model.colors&&(p.rgb||this._t("Use white settings"))].filter(Boolean).join(' ');
        }).join(' · ');
      };
      readout(720);
      for(const plot of box.querySelectorAll('[data-track]')){
        const key=plot.dataset.track,[lo,hi]=model.limits[key]||[0,1];
        let drag;
        const minute=e=>{
          const rect=plot.getBoundingClientRect();
          return clamp(Math.round((e.clientX-rect.left)*1440/rect.width),0,1439);
        };
        function show(t,text,preview){
          readout(t,preview);cursor.hidden=false;cursor.style.left=t/14.4+'%';
          cursor.classList.toggle('ll-left',t>900);
          cursor.firstElementChild.textContent=text;
        }
        plot.onpointerdown=e=>{
          const node=e.target.closest('[data-node]');
          if(!node||!e.isPrimary||e.button!==0)return;
          const i=Number(node.dataset.node);
          drag={i,x:e.clientX,y:e.clientY,id:e.pointerId,node,point:{...model.rows[i]}};
          node.setPointerCapture(e.pointerId);
        };
        plot.onpointerleave=()=>{if(!drag)cursor.hidden=true;};
        plot.onpointermove=e=>{
          const t=minute(e);
          if(!drag){
            const p=model.at(t);
            const label=[clock(t),model.limits.brightness&&p.brightness+'%',model.limits.kelvin&&p.kelvin+' K',model.colors&&p.rgb].filter(Boolean).join(' · ');
            show(t,(!e.target.closest('[data-node]')&&model.canAdd?'+ ':'')+label);
            return;
          }
          if(drag.id!==e.pointerId)return;
          const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
          if(!drag.moved&&Math.hypot(dx,dy)<4)return;
          drag.moved=true;
          const {i,point}=drag,original=model.rows[i],rect=plot.getBoundingClientRect();
          // Ignore small sideways jitter when adjusting a value on touch screens.
          const origin=model.today.find(p=>p.index===i);
          const shift=Math.abs(dx)<4?0:Math.round(dx*1440/rect.width);
          let x=clamp(origin.x+shift,0,1439);
          if(origin.solar){
            point.offset=original.anchor==='daylight'
              ? (shift?percentAt(this._solar,model.day,x,origin.delta):original.offset)
              : clamp(original.offset+x-origin.x,-180,180);
            x=solarTime(this._solar,model.day,point,origin.delta);
          }else point.time=clock(x);
          const step=key==='kelvin'?25:1;
          if(key!=='rgb'){
            const mode=model.v.schedule_season;
            const target=['winter','summer'].includes(mode)?mode:null;
            const value=clamp(origin[key]-step*Math.round(dy*(hi-lo)/rect.height/step),lo,hi);
            if(target){
              if(Math.abs(dy)>=4)point[target]={...original[target],[key]:value};
              else if(original[target])point[target]=original[target];else delete point[target];
            }else if(mode!=='auto'||(original.summer?.[key]==null&&original.winter?.[key]==null)){
              point[key]=Math.abs(dy)>=4?value:original[key];
            }
          }
          const rows=model.rows.slice();rows[i]=point;
          const updated={...model,...series(rows,model.day,model.linear,this._solar,model.v.schedule_season)};
          const visible=updated.today.find(p=>p.index===i)||point;
          for(const row of box.querySelectorAll('[data-track]')){
            const k=row.dataset.track,[min,max]=model.limits[k]||[0,1];
            row.querySelector('.ll-fill').style.cssText=paint(updated,k);
            const node=row.querySelector(`[data-node="${i}"]`);
            if(!node)continue;
            node.style.left=x/14.4+'%';if(k==='rgb')continue;
            node.style.bottom=clamp((visible[k]-min)*100/(max-min),0,100)+'%';
            row.querySelector('path:not(.ll-overlay)').setAttribute('d',this._chartPath(updated,k));
          }
          show(x,this._pointError(model,i,point)||(key==='rgb'?clock(x):`${clock(x)} · ${visible[key]}${key==='kelvin'?' K':'%'}`),updated);
        };
        plot.onpointercancel=()=>{drag=null;refresh();};
        plot.onpointerup=e=>{
          if(!drag||drag.id!==e.pointerId)return;
          const {i,point,moved}=drag;drag=null;
          if(!moved)return;
          const error=this._pointError(model,i,point);
          if(error){refresh();this._editPoint(model,i,minutes(point.time),point,error);return;}
          this._commitPoint(model,i,point);
        };
        plot.onclick=e=>{
          const node=e.target.closest('[data-node]');
          if(node||model.canAdd)this._editPoint(model,node?Number(node.dataset.node):-1,minute(e));
        };
      }
    },
    _bindFadeChart(box){
      const scope=box.dataset.fadeChart,v=this._periodSettings(scope);
      for(const plot of box.querySelectorAll('[data-fade-key]')){
        const key=plot.dataset.fadeKey,off=key==='fade_out';
        const field=this.shadowRoot.querySelector(`[${scope==='starter'?'data-start-key':scope==='shared'?'data-preset-field':'data-field'}="${key}"]`);
        if(!field)continue;
        const handle=plot.querySelector('button'),unit=plot.parentElement.querySelector('.ll-ticks span:last-child');
        let span=60;
        const draw=(value,resize=false)=>{
          if(resize){
            const max=Math.max(...['fade_in','fade_out'].map(k=>Number(this._periodSettings(scope)?.[k]??this._defaults[k])||0));
            span=[5,10,20,30,60].find(x=>x>=max)||60;
          }
          const instant=v.fade_strategy==='instant';
          handle.disabled=instant||field.disabled;
          const seconds=instant?0:clamp(Number(value)||0,0,60);
          const x=clamp(seconds*100/span,0,100);
          const fill=plot.querySelector('.ll-fill');
          fill.style.background=lightFill;
          fill.style.clipPath=off?`polygon(0 0,${x}% 100%,0 100%)`:`polygon(0 100%,${x}% 0,100% 0,100% 100%)`;
          handle.style.left=x+'%';
          handle.setAttribute('aria-valuenow',seconds);
          handle.setAttribute('aria-valuetext',seconds+' s');
          plot.parentElement.querySelector('output').textContent=seconds+' s';
          unit.textContent=span+' s';
          plot.querySelector('path').setAttribute('d',`M0 ${off?0:100} L${x} ${off?100:0} H100`);
        };
        const commit=value=>{
          field.value=String(clamp(value,0,60));
          field.dispatchEvent(new Event('input',{bubbles:true}));
          field.dispatchEvent(new Event('change',{bubbles:true}));
          box.querySelectorAll('[data-fade-key]').forEach(p=>p.refresh?.());
        };
        plot.refresh=()=>draw(field.value,true);
        field.addEventListener('input',()=>box.querySelectorAll('[data-fade-key]').forEach(p=>p.refresh?.()));
        handle.onkeydown=e=>{
          const change={ArrowUp:1,ArrowRight:1,ArrowDown:-1,ArrowLeft:-1}[e.key];
          if(change){e.preventDefault();commit(Math.round(Number(field.value)*10+change)/10);}
        };
        const time=e=>{const r=plot.getBoundingClientRect();return clamp(Math.round(span*10*(e.clientX-r.left)/r.width)/10,0,60);};
        plot.onpointerdown=e=>{
          if(handle.disabled||field.disabled||e.button!==0||!e.isPrimary)return;
          plot.setPointerCapture(e.pointerId);draw(time(e));
        };
        plot.onpointermove=e=>{if(plot.hasPointerCapture(e.pointerId))draw(time(e));};
        plot.onpointerup=e=>{if(plot.hasPointerCapture(e.pointerId))commit(time(e));};
        plot.onpointercancel=plot.refresh;
        plot.refresh();
      }
    },
    _bindCharts(){
      const root=this.shadowRoot;
      for(const box of root.querySelectorAll('[data-chart]'))this._bindDayChart(box);
      for(const box of root.querySelectorAll('[data-fade-chart]'))this._bindFadeChart(box);
      root.querySelectorAll('[data-chart-page]').forEach(button=>button.onclick=()=>{
        this._chartPage=Number(button.dataset.chartPage);this._render();
      });
      root.querySelectorAll('[data-basis]').forEach(x=>x.onchange=()=>this._changeBasis(x.dataset.basis,x.value));
      if(this._chartSync)return;
      this._chartSync=e=>{
        const key=e.target.dataset?.startKey||e.target.dataset?.presetField||e.target.dataset?.field;
        if(!key)return;
        if(/^(day|evening|night)_start$/.test(key)&&e.target.value){
          this._render();
          return;
        }
        if(/^(day|evening|night)_(start|brightness|kelvin)$|^set_color_temperature$/.test(key))
          root.querySelectorAll('[data-chart]').forEach(box=>box.refresh?.());
        if(['fade_strategy','fade_in','fade_out'].includes(key))root.querySelectorAll('[data-fade-key]').forEach(plot=>plot.refresh?.());
      };
      root.addEventListener('change',this._chartSync);
    }
  };
}
