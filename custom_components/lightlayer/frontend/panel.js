import { scheduleChart } from './schedule-chart.js?v=1.2.0b1';
import { connectionsView } from './connections-view.js?v=1.2.0b1';
import { guidedView } from './guided-view.js?v=1.2.0b1';
import { bindFieldHelp, clearFieldHelp } from './panel-help.js?v=1.2.0b1';
import { panelActions } from './panel-actions.js?v=1.2.0b1';
import { LightLayerLocale } from './i18n.js?v=1.2.0b1';
import { STYLES } from './panel-styles.js?v=1.2.0b1';
import { catalogView } from './switch-catalog-view.js?v=1.2.0b1';
import { wizardView, wizardIssue, outputRoles } from './light-wizard.js?v=1.2.0b1';
import { entityManagerView } from './entity-manager-view.js?v=1.2.0b1';
/* LightLayer — full-page Home Assistant editor.
 * Uses HA's authenticated WebSocket connection and normal generated-light services.
 */
const API = 'lightlayer/';
const esc = (v) => String(v ?? '').replaceAll('&', '&amp;').replaceAll('<', '&lt;')
  .replaceAll('>', '&gt;').replaceAll('"', '&quot;').replaceAll("'", '&#39;');
const label = (id) => id.replace(/^[^.]+\./, '').replaceAll('_', ' ');
const fold = (v)=>String(v??'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLocaleLowerCase();
const num = (v) => v === '' ? 0 : Number(v);

const LIGHTING_TYPES=[['auto','Automatic (detect from outputs)'],['SMART_RELAY_NORMAL_LIGHT','Smart relay + conventional light'],['SMART_RELAY_SMART_LIGHT','Smart relay + smart light'],['DIRECT_CONNECT_SMART_LIGHT','Directly powered smart light'],['SMART_LIGHT_WITH_NORMAL_SWITCH','Smart light + normal switch']];
const SELECTS = {
  schedule_mode: [['illuminance','Illuminance sensor'],['fixed','Fixed clock times'],['sun','Sunrise / sunset + evening'],['sun_binary','Sun above horizon = Day; otherwise Night']],
  profile_apply_mode: [['on_turn_on','Apply only when switched on'],['continuous','Update while ON']],
  scheme_resume: [['next_on','Next OFF → ON'],['timed','After a timeout'],['manual','Only when resumed manually']],
  fade_strategy: [['auto','Automatic'],['native','Native bulb fade'],['hybrid','Hybrid dim then OFF'],['two_step','Start at 1% then fade'],['software','Software steps'],['instant','Instant']],
  startup_policy: [['adopt','Adopt physical states'],['restore','Restore saved desired state']],
  external_policy: [['adopt','Follow external light changes'],['ignore','Keep independent'],['enforce','Restore requested state']],
  entity_behavior: [['toggle','Toggle on each genuine transition'],['follow','Follow actual ON/OFF position']],
  alert_condition: [['on','ON means empty'],['off','OFF means empty'],['equals','Text matches'],['below','Numeric level below threshold']],
  alert_effect: [['blink','Blink'],['breathe','Breathing glow']],
  alert_switch_behavior: [['dismiss_and_control','Dismiss and also toggle'],['dismiss_only','Only dismiss']],
  wakeup_curve: [['ease_in','Gradual sunrise'],['linear','Linear']],
  wakeup_strategy: [['stepped','Short transitions (best compatibility)'],['native','One long transition (exact HA-style fade)']],
  motion_mode: [['standard','Motion — switch only if off'],['presence','Presence — always restore ON; cancel pending fade-out']],
};

class LightLayerPanel extends HTMLElement {
  constructor(){super();this._locale=new LightLayerLocale();this.attachShadow({mode:'open'});this._loaded=false;this._busy=false;
    this._entries=[];this._devices=[];this._areas=[];this._backendVersion='';this._defaults={};this._entryId='';this._zoneKey='';
    this._draft=null;this._wizardStep=null;this._wizardResumeStep=null;this._wizardOrigin='lights';this._dirty=false;this._tab='overview';this._message='';this._error='';
    this._deviceId='';this._deviceInfo=null;this._tasmotaConsole='';this._tasmotaReview=null;this._tasmotaPlan=null;this._tasmotaChoice=null;this._tasmotaAutoDevice='';this._tasmotaReadState=null;this._tasmotaReadError='';this._tasmotaNeedsRead=false;this._tasmotaCompletion=null;this._tasmotaRolloutOrigin=null;this._tasmotaRelatedErrors={};this._tasmotaWizardOpen='';if(this._recipeUpdateReview?.tasmotaReview){this._recipeUpdateRequest=null;this._recipeUpdateReview=null;}this._learning=false;this._learnTimer=null;this._testOnly=false;this._doubleTest=null;
    this._learnCount=0;this._lastSamples=[];this._guided=false;this._learnPhase='single';this._phaseCount=0;this._guidedProgress=null;this._inputTestMuted=false;this._guidedResult=null;this._library=null;this._libraryQuery='';this._manualPreset=null;this._narrow=false;this._hass=null;
    this._mode='dashboard';this._selectedLights=new Set();this._lightsAreaOpen=Object.create(null);this._lightsQuery='';this._lightsArea='';this._lightsState='';this._lightsScroll=0;this._lightsLayout='list';this._controlPending=new Set();this._controlErrors=new Map();this._sharedRules=[];this._sharedProfiles=[];
    this._sharedDirty=false;this._editRule=-1;this._editPreset=-1;this._entityMeta={};this._pickerFilters={};this._viewFilters={};this._visibilityDraft=null;this._visibilityDirty=false;this._visibilityQuery='';this._visibilityZone='';this._visibilityRole='';this._importPreview=null;}
  _t(source,args){return this._locale.text(source,args);}
  _html(source,args){return this._locale.html(source,args);}
  set hass(v){const previous=this._hass;this._hass=v;
    if(previous && this._loaded && this._entryId && previous.states!==v?.states &&
       Object.entries(v?.states||{}).some(([id,x])=>id.startsWith('switch.') &&
         x.attributes?.lightlayer_behavior_controller===this._entryId &&
         ['on','off'].includes(x.state) && previous.states?.[id]?.state!==x.state)){
      clearTimeout(this._behaviorRefresh);
      this._behaviorRefresh=setTimeout(()=>{
        if(this.isConnected&&!this._dirty&&!this._sharedDirty&&!this._busy)this._load(true);
      },400);
    }
    if(previous&&this._loaded&&['dashboard','zone','switch-library'].includes(this._mode)&&!this._busy&&!this._learning&&Object.keys(v?.states||{}).some(id=>id.startsWith('select.')&&/external.trigger.mode|switch.type|operation.mode|detach.relay/i.test(id+' '+(v.states[id]?.attributes?.friendly_name||''))&&previous.states?.[id]?.state!==v.states[id]?.state)){clearTimeout(this._modeDriftTimer);this._modeDriftTimer=setTimeout(()=>this._refreshRecipeAvailability(),700);}this._locale.update(v,()=>{if(this.isConnected)this._render();});if(this.isConnected && !this._loaded && !this._busy)this._load();const entry=this._entry;const actual=v?.states?.[entry?.mode_entity_id]?.state;if(entry&&this._modeChoices().some(([m])=>m===actual)){entry.home_mode=actual;const select=this.shadowRoot.getElementById('home-mode');if(select&&!this._modeChanging)select.value=actual;}this._updateSleepStatus();this._updateLive();}
  set narrow(v){this._narrow=v;}
  set panel(v){this._panel=v;}
  connectedCallback(){this._sleepTick??=setInterval(()=>{this._updateSleepStatus();this._updateLive();this._refreshAreas();},1000);this._render();if(this._hass && !this._loaded)this._load();}
  disconnectedCallback(){this._stopProbe?.();this._closeMulti?.();this._dismissWakeTest?.();clearFieldHelp(this);clearInterval(this._sleepTick);this._sleepTick=null;this._stopPolling();if(this._learning && this._hass){this._ws('learn_cancel').catch(()=>{});}}
  _ws(type, data={}){return this._hass.callWS({type:API+type,...data});}
  get _entry(){return this._entries.find(e=>e.id===this._entryId);}
  get _zones(){return this._entry?.managed_lights||[];}
  get _ruleSources(){const sources=new Map();for(const z of this._zones)for(const source of z.sources||[]){
    const id=this._sourceId(source);
    if(!sources.has(id))sources.set(id,{id,source,zone:z.name});}
    return [...sources.values()];}
  _scopeLabel(targets){return (targets||[]).map(k=>this._zones.find(z=>z.key===k)?.name||k).join(', ')||this._t("No lights");}
  _guardEdits(){if(this._learning||this._inputLearningPending||this._inputLearningCurrent()){this._error=this._draft?.standalone?this._t("Finish or cancel the active input test first."):this._t("Finish or cancel the active input test before leaving this light.");this._render();return false;}return !(this._dirty||this._sharedDirty||this._visibilityDirty)||window.confirm(this._t("Discard unsaved changes?"));}
  _global(mode){if(this._busy||!this._guardEdits())return;this._wizardStep=null;this._wizardResumeStep=null;this._tasmotaConsole='';this._tasmotaReview=null;this._tasmotaPlan=null;this._tasmotaChoice=null;this._tasmotaAutoDevice='';this._tasmotaReadState=null;this._tasmotaReadError='';this._tasmotaNeedsRead=false;this._tasmotaCompletion=null;this._tasmotaRolloutOrigin=null;this._tasmotaRelatedErrors={};this._tasmotaWizardOpen='';if(this._recipeUpdateReview?.tasmotaReview){this._recipeUpdateRequest=null;this._recipeUpdateReview=null;}if(this._mode==='lights'){this._lightsScroll=this.shadowRoot.querySelector('.editor')?.scrollTop||0;}if(mode==='device-library')this._catalogRequests?.clear();if(mode==='own-entities'||mode==='entities'){mode='entities';this._entityDomain='';this._entityQuery='';this._renameSelection=[];this._renameQueue=[];}this._entityEdit=null;this._entityPlan=null;this._visibilityDirty=false;this._visibilityDraft=null;this._mode=mode;this._dirty=false;this._sharedDirty=false;this._sharedRules=this._clone(this._entry?.shared_behaviors||[]);this._sharedProfiles=this._clone(this._entry?.lighting_schemes||[]);
    this._simResult=null;this._editRule=-1;this._editPreset=-1;this._message='';this._error='';this._render();if(mode==='activity')this._act('fetch-activity');if(mode==='conflicts')this._act('scan-conflicts');if(mode==='entities')this._act('em-history');if(mode==='switch-library')this._loadSwitchLibrary();if(mode==='dashboard')this._refreshRecipeAvailability();} 

  _clone(obj){return JSON.parse(JSON.stringify(obj));}
  _areaName(id){return this._areas.find(a=>a.id===id)?.name||'';}
  _suggestNewArea(){
    if(this._draft?.standalone)return false;
    if(!this._draft||this._zoneKey||this._areaEdited)return false;
    const ids=[...(this._draft.lights||[]),...(this._draft.relay_outputs||[])];
    const room=ids.length?this._entityArea(ids[0]):'';
    const area=room&&this._areaName(room)&&ids.every(id=>this._entityArea(id)===room)?room:'';
    if(this._draft.area_id===area)return false;
    this._draft.area_id=area;this._prefillRoom();return true;
  }
  _setAreaSelection(value){
    const actual=this._entry?.entity_areas?.[this._zoneKey]||'';
    if(!this._zoneKey){
      this._areaEdited=value!=='__automatic__';
      if(this._areaEdited)this._draft.area_id=value==='__unassigned__'?'':value;
      else this._suggestNewArea();
      this._prefillRoom();
      return;
    }
    if(!this._areaEdited)this._areaBaseline=actual;
    this._areaEdited=value!=='__keep__'&&(value==='__unassigned__'?'':value)!==actual;
    this._draft.area_id=value==='__keep__'?actual:value==='__unassigned__'?'':value;
  }
  _areaField(){return this._areaSelect()+this._roomReview();}
  _areaSelect(){
    if(!this._zoneKey){
      const area=this._draft?.area_id||'',automatic=!this._areaEdited;
      const selected=automatic?'__automatic__':area||'__unassigned__';
      const hasOutputs=!!(this._draft?.lights?.length||this._draft?.relay_outputs?.length);
      const automaticLabel=automatic&&area?this._t("Automatic — {0}",{0:this._areaName(area)}):this._t("Automatic — use output room");
      const hint=!automatic?'':hasOutputs?(area?this._t("Selected outputs share this room. You can choose a different room.") :this._t("The outputs do not share a known room. Choose one manually or leave the light unassigned.")):this._t("Choose a room now, or automatically use the room of your selected outputs.");
      return `<div class="field"><label for="draft-area">${this._html("Home Assistant Area (room)")}</label>
      <select id="draft-area" data-field="area_id">
        <option value="__automatic__" ${selected==='__automatic__'?'selected':''}>${esc(automaticLabel)}</option>
        <option value="__unassigned__" ${selected==='__unassigned__'?'selected':''}>${this._html("No area assigned")}</option>
        ${this._areas.map(a=>`<option value="${esc(a.id)}" ${selected===a.id?'selected':''}>${esc(a.name)}</option>`).join('')}
      </select>
      <p class="hint">${esc(hint)} ${this._html("Only the new virtual light receives this area. Physical devices keep their own areas.")} ${this._areas.length?'':this._html("Create an Area in Home Assistant Settings → Areas, labels & zones first.")}</p></div>`;
    }
    const area=this._draft?.area_id;
    const selected=area===undefined||area===null?'__keep__':area===''?'__unassigned__':area;
    const actual=this._entry?.entity_areas?.[this._zoneKey]||null;
    const current=actual?(this._areaName(actual)||this._t("Area removed")):this._t("Not assigned");
    return `<div class="field"><label>${this._html("Home Assistant Area (room)")}</label>
      <select data-field="area_id">
        <option value="__keep__" ${selected==='__keep__'?'selected':''}>${this._html("Keep existing HA assignment")}</option>
        <option value="__unassigned__" ${selected==='__unassigned__'?'selected':''}>${this._html("No area (clear assignment)")}</option>
        ${this._areas.map(a=>`<option value="${esc(a.id)}" ${selected===a.id?'selected':''}>${esc(a.name)}</option>`).join('')}
      </select>
      <p class="hint">${this._html("Current virtual light area:")} <b>${esc(current)}</b>${this._html(". Choose Hallway, Living room, etc. to organize this light in HA. Physical bulbs and relays keep their own areas. {4}",{4:(this._areas.length?'':this._t("Create an Area in Home Assistant Settings → Areas, labels & zones first."))})}</p>
      </div>`;
  }
  _makeDraft(zone){
    const areas=this._entry?.entity_areas||{};
    const area=zone?.key?(Object.hasOwn(areas,zone.key)?areas[zone.key]||'':zone.area_id??null):'';
    this._areaEdited=false;this._areaBaseline=area||'';
    return {...this._clone(this._defaults), ...this._clone(zone||{}),area_id:area,
    name:zone?.name||this._t("New light"),key:zone?.key||'',lighting_type:zone?.lighting_type||'auto',scheme_id:this._sharedProfiles.find(p=>(p.targets||[]).includes(zone?.key))?.id||'',
    lights:[...(zone?.lights||[])],relay_outputs:[...(zone?.relay_outputs||[])],
    sources:this._clone(zone?.sources||[]),recipe_links:this._clone(zone?.recipe_links||[]),behaviors:this._clone(zone?.behaviors||[]),rules:this._clone(zone?.rules||[]),per_light:this._clone(zone?.per_light||{})};}
  _applyAreaAssignments(data){
    if(!Array.isArray(data?.entries)||!Array.isArray(data?.areas))return;
    let changed=JSON.stringify(this._areas)!==JSON.stringify(data.areas);
    changed=this._refreshOutputRooms(data.output_rooms)||changed;
    this._areas=data.areas;
    for(const result of data.entries){const entry=this._entries.find(e=>e.id===result.id);if(!entry)continue;
      if(JSON.stringify(entry.entity_areas||{})!==JSON.stringify(result.entity_areas||{}))changed=true;
      entry.entity_areas=result.entity_areas||{};
    }
    const areas=this._entry?.entity_areas||{};
    if(this._zoneKey&&this._draft&&!this._areaEdited&&Object.hasOwn(areas,this._zoneKey)){
      const actual=areas[this._zoneKey]||'';
      if(this._draft.area_id!==actual){this._previousRoom={draft:this._draft,area:this._draft.area_id};this._draft.area_id=actual;changed=true;}
      this._areaBaseline=actual;
    }
    if(this._mode==='zone'&&this._suggestNewArea())changed=true;
    if(changed)this._render();
  }
  async _refreshAreas(){
    if(!this.isConnected||!this._loaded||this._busy||this._learning||!['zone','lights','dashboard'].includes(this._mode)||this._areaRefreshPending||Date.now()-(this._lastAreaRefresh||0)<5000)return;
    this._lastAreaRefresh=Date.now();this._areaRefreshPending=true;
    try{const data=await this._ws('area_assignments');if(this.isConnected&&!this._busy&&!this._learning&&['zone','lights','dashboard'].includes(this._mode))this._applyAreaAssignments(data);}catch(e){/* A reconnect or previous backend can temporarily lack this endpoint. */}
    finally{this._areaRefreshPending=false;}
  }
  async _load(preserve=false){if(!this._hass || this._busy)return;
    this._busy=true;try{const data=await this._ws('panel_data');this._entries=data.entries||[];
      this._switchPresets=data.switch_presets||[];this._controlProfiles=data.control_profiles||[];this._devices=data.devices||[];this._areas=data.areas||[];this._entityMeta=data.entity_meta||{};this._defaults=data.defaults||{};this._liveCalendar=data.solar_calendar;this._solar=this._previewCalendar||this._liveCalendar;this._scheduleDay??=this._solar?.weekday;this._backendVersion=data.version||this._t("Unknown");
      if(!preserve || !this._sharedDirty){
        const entry=this._entries.find(e=>e.id===this._entryId)||this._entries[0];
        this._sharedRules=this._clone(entry?.shared_behaviors||[]);
        this._sharedProfiles=this._clone(entry?.lighting_schemes||[]);
      }
      if(!this._entries.find(e=>e.id===this._entryId)){this._entryId=this._entries[0]?.id||'';this._resetLightsSelection();}
      this._selectedLights=new Set([...this._selectedLights].filter(k=>this._zones.some(z=>z.key===k)));
      const pendingNew=preserve&&this._mode==='zone'&&this._dirty&&!this._zoneKey;
      const standalone=this._mode==='zone'&&this._draft?.standalone;
      const zone=pendingNew?null:standalone?this._entry?.standalone_controls?.find(c=>c.key===this._zoneKey):this._zones.find(z=>z.key===this._zoneKey)||this._zones[0];
      if(!pendingNew&&standalone&&!zone)this._mode='standalone';
      if(zone){this._zoneKey=zone.key;if(!preserve || !this._dirty)this._draft=this._makeDraft(zone);}
      else if(this._entryId){this._zoneKey='';if(!this._draft || !this._dirty)this._draft=this._makeDraft();}
      if(pendingNew&&!standalone)this._suggestNewArea();
      if(!preserve||!this._visibilityDirty){this._visibilityDraft=null;this._visibilityDirty=false;}if(!this._loaded&&this._mode==='dashboard'&&this._offerSetup())this._mode='setup';
      this._loaded=true;this._error='';
    }catch(err){this._error=this._t("Could not load configuration: {0}",{0:(err.message||err)});}
    finally{this._busy=false;this._render();if(['dashboard','switch-library'].includes(this._mode))this._refreshRecipeAvailability();}}
  _chooseZone(key,standalone=false){if(this._busy||!this._guardEdits())return;this._wizardStep=null;this._wizardResumeStep=null;this._tasmotaConsole='';this._tasmotaReview=null;this._tasmotaPlan=null;this._tasmotaChoice=null;this._tasmotaAutoDevice='';this._tasmotaReadState=null;this._tasmotaReadError='';this._tasmotaNeedsRead=false;this._tasmotaCompletion=null;this._tasmotaRolloutOrigin=null;this._tasmotaRelatedErrors={};this._tasmotaWizardOpen='';if(this._recipeUpdateReview?.tasmotaReview){this._recipeUpdateRequest=null;this._recipeUpdateReview=null;}if(this._mode==='lights')this._lightsScroll=this.shadowRoot.querySelector('.editor')?.scrollTop||0;this._entityEdit=null;this._entityPlan=null;this._visibilityDirty=false;this._visibilityDraft=null;this._sharedDirty=false;this._sharedRules=this._clone(this._entry?.shared_behaviors||[]);this._sharedProfiles=this._clone(this._entry?.lighting_schemes||[]);this._mode='zone';
    const zone=standalone?this._entry?.standalone_controls?.find(c=>c.key===key):this._zones.find(z=>z.key===key);
    this._zoneKey=key;
    this._draft=this._makeDraft(zone);
    if(standalone){
      Object.assign(this._draft,{standalone:true,name:zone?.name||'',management_enabled:zone?.management_enabled!==false,default_when_enabled:false,lights:[],relay_outputs:[],behaviors:[]});
      for(const id of ['learn-device','manual-source'])delete this._pickerFilters[id];
    }
    this._dirty=standalone&&!zone;this._message='';this._error='';
    this._deviceId='';this._deviceInfo=null;this._tasmotaConsole='';this._tasmotaReview=null;this._tasmotaPlan=null;this._tasmotaChoice=null;this._tasmotaAutoDevice='';this._tasmotaReadState=null;this._tasmotaReadError='';this._tasmotaNeedsRead=false;this._tasmotaCompletion=null;this._tasmotaRolloutOrigin=null;this._tasmotaRelatedErrors={};this._tasmotaWizardOpen='';if(this._recipeUpdateReview?.tasmotaReview){this._recipeUpdateRequest=null;this._recipeUpdateReview=null;}this._inputCalibration=[];this._doubleTest=null;this._guidedResult=null;this._tab='overview';this._render();this._refreshRecipeAvailability();}
  _newZone(guided=false){if(this._busy||!this._guardEdits())return;this._tour=guided===true;this._creation=null;this._newScheme='';this._wizardOrigin=this._mode==='dashboard'?'dashboard':'lights';this._wizardStep=0;this._wizardResumeStep=null;this._message='';this._tasmotaConsole='';this._tasmotaReview=null;this._tasmotaPlan=null;this._tasmotaChoice=null;this._tasmotaAutoDevice='';this._tasmotaReadState=null;this._tasmotaReadError='';this._tasmotaNeedsRead=false;this._tasmotaCompletion=null;this._tasmotaRolloutOrigin=null;this._tasmotaRelatedErrors={};this._tasmotaWizardOpen='';if(this._recipeUpdateReview?.tasmotaReview){this._recipeUpdateRequest=null;this._recipeUpdateReview=null;}if(this._mode==='lights')this._lightsScroll=this.shadowRoot.querySelector('.editor')?.scrollTop||0;this._visibilityDirty=false;this._visibilityDraft=null;this._sharedDirty=false;this._sharedRules=this._clone(this._entry?.shared_behaviors||[]);this._sharedProfiles=this._clone(this._entry?.lighting_schemes||[]);this._mode='zone';
    this._zoneKey='';this._draft=this._makeDraft();this._draft.name='';this._dirty=true;for(const id of ['add-light','add-relay','learn-device','manual-source'])delete this._pickerFilters[id];
    this._deviceInfo=null;this._deviceId='';this._inputCalibration=[];this._doubleTest=null;this._guidedResult=null;this._tab='overview';this._error='';this._render();}
  _scheme(z,profiles=this._sharedProfiles){return (profiles||[]).find(p=>z===this._draft&&Object.hasOwn(z,'scheme_id')?p.id===z.scheme_id:(p.targets||[]).includes(z.key));}
  _effectiveFadeSettings(z,profiles=this._sharedProfiles){const p=this._scheme(z,profiles);return {settings:{...this._defaults,...z,...(p?.settings||{})},preset:p?.name||''};}
  _lightingType(z=this._draft){if(z.lighting_type&&z.lighting_type!=='auto')return z.lighting_type;return z.relay_outputs?.length?(z.lights?.length?'SMART_RELAY_SMART_LIGHT':'SMART_RELAY_NORMAL_LIGHT'):'DIRECT_CONNECT_SMART_LIGHT';}
  _typeLabel(z=this._draft){if(z?.branches?.length)return this._t("Lighting branches");return this._t(LIGHTING_TYPES.find(([k])=>k===this._lightingType(z))?.[1]||'Automatic');}
  _hasBulbs(z=this._draft){return this._lightingType(z)!=='SMART_RELAY_NORMAL_LIGHT';}
  _namedSchedulePreview(v,bulbs=true){const periods=v.schedule_periods||[];const day=Number(this._scheduleDay??0);const toMin=t=>{const [h,m]=String(t||'00:00').split(':').map(Number);return h*60+m;};const resolved=this._resolvedSeries(periods,day,v.schedule_interpolation==='linear',v.schedule_season),fallback=resolved.today;const val=t=>resolved.at(t).brightness;const times=[0,...fallback.map(p=>toMin(p.time)).filter(t=>t>0&&t<1440),1440];const x=t=>30+t/1440*600,y=b=>115-b;const path=times.map((t,i)=>i===0?`M${x(t)} ${y(val(t))}`:v.schedule_interpolation==='linear'?`L${x(t)} ${y(val(t===1440?1439.999:t))}`:`H${x(t)} V${y(val(t===1440?1439.999:t))}`).join(' ');return `<div class="card named-schedule"><div class="inline"><b class="grow">${this._html("{0} · {1} periods",{0:(esc(v.schedule_interpolation==='linear'?this._t("Smooth transitions"):this._t("Fixed periods"))),1:(periods.length)})}</b><span>${this._html("Preview day")} · ${esc(this._dayNames()[day])}</span><button type="button" class="btn" data-action="effective-day" data-day="${day}" data-bulbs="${bulbs?'1':'0'}" data-plan="${esc(JSON.stringify({schedule_periods:periods,schedule_season:v.schedule_season||'off',schedule_interpolation:v.schedule_interpolation||'step'}))}">${this._html("Use HA times")}</button></div><div data-effective-preview><p class="hint">${fallback.some(p=>p.solar)?this._html("Home Assistant solar times"):this._html("Clock / fallback preview. Actual solar times use HA's location and current date. Live status reports the effective period.")}</p>${bulbs?`<svg viewBox="0 0 655 145" style="width:100%;max-height:220px" role="img" aria-label="${this._html("Brightness schedule preview")}"><path d="M30 15 V115 H630" fill="none" stroke="currentColor" opacity=".35"/>${[0,25,50,75,100].map(b=>`<line x1="30" x2="630" y1="${y(b)}" y2="${y(b)}" stroke="currentColor" opacity=".13"/><text x="24" y="${y(b)+4}" font-size="11" fill="currentColor" text-anchor="end">${b}%</text>`).join('')}<path d="${path} L630 115 H30 Z" fill="#d5a248" opacity=".16"/><path d="${path}" fill="none" stroke="#d5a248" stroke-width="3" stroke-linejoin="round"/>${[0,6,12,18,24].map(h=>`<text x="${x(h*60)}" y="136" text-anchor="middle" font-size="12" fill="currentColor">${String(h).padStart(2,'0')}:00</text>`).join('')}</svg>`:''}<div class="scheme-preview">${fallback.map(p=>`<div class="scheme-period"><b>${esc(p.name)}</b><span>${esc(p.anchor==='clock'?p.time:p.anchor==='daylight'?p.time+' · '+p.offset+'%':p.time+' · '+p.anchor+' '+(p.offset>=0?'+':'')+p.offset+' min')}</span>${bulbs?`<strong>${esc(p.brightness)}%</strong>${v.set_color_temperature===false?'':`<small>${esc(p.kelvin)} K</small>`}`:`<small>${this._html("ON / OFF only")}</small>`}<small>${this._html("{3} rule category",{3:(esc(this._t(p.category)))})}</small></div>`).join('')}</div></div></div>`;}
  _calibrationMarkup(){const rows=this._inputCalibration||[];return rows.length?`<div class="card"><h3>${this._html("Input timing")}</h3><p class="hint">${this._html("Test three separate single presses, then two quick taps. Compare intervals; a short ON → OFF pulse may be one press, not two. Suggestions require your confirmation.")}</p>${rows.map(r=>{const i=this._draft.sources.findIndex(s=>this._sourceId(s)===r.source);return `<div class="row"><div class="grow"><b>${esc(r.actions.join(' → '))}</b><div class="meta">${this._html("Intervals: {1} ms · {2}",{1:(esc(r.intervals_ms.join(', ')||'—')),2:(r.native_double_observed?this._t("Native double observed"):this._t("No native double observed"))})}</div>${r.suggested_press_edge?`<div class="meta">${this._html("Possible momentary input · {0} press · {1} ms pulse",{0:(esc(r.suggested_press_edge.toUpperCase())),1:(esc(r.pulse_ms))})}</div>`:''}</div>${r.suggested_press_edge&&i>=0&&!this._testOnly&&this._draft.entity_behavior!=='follow'?`<button class="btn" data-action="apply-calibration" data-index="${i}" data-edge="${esc(r.suggested_press_edge)}">${this._html("Use {2} press",{2:(esc(r.suggested_press_edge.toUpperCase()))})}</button>`:''}</div>`;}).join('')}</div>`:'';}
  _presetTitle(p){return [p.variant?.name,p.kind,p.actions?.join(' / ')||p.domain,p.button?this._t("Button {0}",{0:p.button}):'',p.entity_marker||'',p.edge?this._t("Press edge: {0}",{0:p.edge.toUpperCase()}):''].filter(Boolean).join(' · ');}
  _presetGesture(p){return p.gesture==='native'?this._t("Double tap (device event)"):p.gesture==='software'?this._t("Double tap (software)"):this._t("Native double tap not confirmed");}
  _presetOrigin(p,id=p.id){if(p.variant)return this._t("Extended profile — untested");if(this._libraryRecipe(p,id))return this._t(p.origin==='community'?"Community recipe":"Library mapping · verified locally");return this._t(p.origin==='manual'?"Manual — untested":"Learned recipe");}
  get _recipeAvailability(){return this._recipeAvailabilityResult?.entryId===this._entryId?this._recipeAvailabilityResult:null;}
  async _refreshRecipeAvailability(){
    if(!this._entryId||!this._hass)return;
    const entryId=this._entryId,request={};this._recipeAvailabilityRequest=request;
    const before=this._recipeAvailability;
    try{
      const data=await this._ws('recipe_updates_available',{entry_id:entryId});
      if(this._recipeAvailabilityRequest!==request||this._entryId!==entryId)return;
      if(!Array.isArray(data?.offers)||!Array.isArray(data?.alternatives))throw new Error('Unavailable');
      this._recipeAvailabilityResult={...data,entryId};
      const next=data.automatic_offers?.[0];
      if(next&&!this._busy&&!this._learning&&!this._dirty&&!this._sharedDirty&&!this._visibilityDirty&&!this._recipeUpdateReview&&!this._mappingSwitchReview&&!this._tasmotaCompletion&&!this._tasmotaRolloutOrigin&&!this._autoRecipePending&&['dashboard','switch-library'].includes(this._mode)){
        this._autoRecipePending=true;this._busy=true;
        try{
          const result=await this._ws('recipe_updates_apply',{entry_id:entryId,...next,automatic:true});
          this._message=this._t("Automatically updated library mappings for {0} light(s).",{0:result.changed});
          this._busy=false;this._autoRecipePending=false;
          await this._load(true);return;
        }catch(e){this._error=this._t("Automatic mapping update was not applied. Review switch updates.")+' '+String(e.message||e);this._busy=false;this._autoRecipePending=false;}
      }
    }catch(e){
      if(this._recipeAvailabilityRequest!==request||this._entryId!==entryId)return;
      this._recipeAvailabilityResult={entryId,error:true};
    }
    if((['dashboard','switch-library'].includes(this._mode)||this._mode==='zone'&&!this._dirty&&!this._learning&&!this._busy)&&JSON.stringify(before)!==JSON.stringify(this._recipeAvailability))this._render();
  }
  _modeDriftRows(device=null,zone=null){return (this._recipeAvailability?.mode_drift||[]).filter(r=>(!device||r.device_id===device)&&(!zone||r.key===zone));}
  _mappingSwitchButton(device,key,group,primary=false){return `<button class="btn ${primary?'primary':''}" data-action="mapping-switch-open" data-device-id="${esc(device)}" data-zone-key="${esc(key)}" data-group="${esc(group)}" ${this._busy||this._learning||this._dirty||this._sharedDirty||this._visibilityDirty?'disabled':''}>${this._html("Switch to existing mapping")}</button>`;}
  _modeDriftMarkup(rows,review=false){if(!rows.length)return '';return `<div class="callout"><b>${this._html("Switch configuration changed")}</b><p class="hint">${this._html("The reported input mode differs from the learned recipe. A different event may be emitted. Switch to a compatible existing mapping, or relearn the same input if no compatible profile is available.")}</p>${rows.map(r=>`<div class="row"><div class="grow"><b>${esc(r.device)} · ${esc(r.light)}</b>${r.differences.map(d=>`<div class="meta">${esc(d.field.replaceAll('_',' '))}: ${esc(d.expected.join(' / '))} → ${esc(d.actual.join(' / '))}</div>`).join('')}</div><div class="inline">${this._mappingSwitchButton(r.device_id,r.key,r.group,true)}${review?`<button class="btn" data-action="inspect-installed-switch" data-device-id="${esc(r.device_id)}" ${this._busy||this._learning?'disabled':''}>${this._html("Review switch setup")}</button>`:this._mode==='zone'?`<button class="btn" data-action="review-linked-switch" data-group="${esc(r.group)}" ${this._busy||this._learning||this._dirty?'disabled':''}>${this._html("Review library mapping")}</button>`:''}</div></div>`).join('')}</div>`;}
  _mappingSwitchDialogMarkup(){
    const r=this._mappingSwitchReview;if(!r||r.entry_id!==this._entryId)return '';
    const data=r.data,options=data?.options||[],selected=options.find(o=>o.plan_hash===r.selected),disabled=this._busy?'disabled':'';
    const modeText=m=>Object.entries(m||{}).map(([k,v])=>k.replaceAll('_',' ')+': '+v.join(' / ')).join(' · ');
    const sourceText=s=>[s.event,s.transport==='mqtt_device'?this._t("Zigbee/MQTT device event"):s.transport==='z2m_action'?this._t("Zigbee2MQTT action (direct)"):s.transport,this._presetGesture({gesture:s.gesture}),s.edge?this._t("Press edge: {0}",{0:s.edge}):''].filter(Boolean).join(' · ');
    const origin=o=>o.variant||this._t(o.origin==='learned'?"Learned recipe":o.origin==='community'?"Community recipe":"Manual — untested");
    return `<dialog class="import-dialog mapping-switch-dialog" id="mapping-switch-dialog" aria-labelledby="mapping-switch-title"><div class="import-header"><h2 id="mapping-switch-title">${this._html("Switch to existing mapping")}</h2><p class="hint">${esc(data?[data.device,data.light].join(' · '):'')}</p></div><div class="import-body">
      ${r.error?`<div class="alert error">${esc(r.error)}</div>`:''}
      ${!data&&!r.error?`<p class="hint">${this._html("Checking compatible switch mappings…")}</p>`:''}
      ${data?`<div class="meta">${this._html("Current device settings")}: ${esc(modeText(data.modes)||'—')}</div>
        ${options.length?`<h3>${this._html("Compatible existing mappings")}</h3><div class="import-list">${options.map(o=>`<div class="import-row"><label><input type="radio" name="mapping-switch-choice" data-mapping-switch-choice value="${esc(o.plan_hash)}" ${o.plan_hash===r.selected?'checked':''} ${disabled}><span><strong>${esc(o.after.map(s=>s.event).join(' / '))}</strong><span class="small">${esc(origin(o))} · ${esc(o.after[0].transport==='z2m_action'?'Zigbee2MQTT':o.after[0].transport==='mqtt_device'?'MQTT':o.after[0].transport)} · ${esc(this._presetGesture({gesture:o.mode}))}</span></span></label></div>`).join('')}</div>`:`<div class="callout"><b>${this._html("No compatible replacement is ready")}</b><p class="hint">${this._html("Check the reasons below. If no compatible recipe exists, use guided learning for the same physical input.")}</p></div>`}
        ${selected?`<h3>${this._html("Exact changes")}</h3><div class="grid cols2"><div class="card"><b>${this._html("Current mapping")}</b>${selected.before.map(s=>`<div class="meta">${esc(sourceText(s))}</div>`).join('')}</div><div class="card"><b>${this._html("Replacement mapping")}</b>${selected.after.map(s=>`<div class="meta">${esc(sourceText(s))}</div>`).join('')}</div></div>
          ${selected.rules.length?`<h3>${this._html("Behaviors to relink")}</h3>${selected.rules.map(rule=>`<div class="row"><div class="grow"><b>${esc(rule.name)}</b>${rule.shared?` <span class="tag">${this._html("Shared behavior")}</span>`:''}<div class="meta">${esc(rule.before)} · ${esc(this._gestureTitle(rule.gesture_before)||'')} → ${esc(rule.after)} · ${esc(this._gestureTitle(rule.gesture_after)||'')}${rule.release_changed?' · '+this._html("Release input updated"):''}</div></div></div>`).join('')}`:`<p class="hint">${this._html("No behavior references need to change.")}</p>`}
          ${selected.default_intent_changed?`<p class="callout">${this._html("The new input reports different single-press actions. Verify the default switching behavior after applying.")}</p>`:''}
          ${selected.timing_differs?`<p class="callout">${this._html("The recipe uses different double-press timing. Existing light timing is preserved; review it if the gesture is unreliable.")}</p>`:''}
          <p class="hint">${this._html("Old input listeners are replaced, not added twice. Light outputs, hardware settings, behavior actions and conditions stay unchanged. Applying reloads the controller; active sequences may stop. Test the switch afterwards.")}</p>`:''}
        ${data.blocked?.length?`<details class="minor-details" id="mapping-switch-blocked"><summary>${this._html("Other mappings requiring review")}</summary>${data.blocked.map(m=>`<div class="meta">${esc(m)}</div>`).join('')}</details>`:''}
      `:''}</div><div class="import-footer"><button class="btn" data-action="mapping-switch-close" ${disabled}>${this._html("Cancel")}</button><div class="inline"><button class="btn" data-action="mapping-switch-refresh" ${disabled}>${this._html("Refresh")}</button><button class="btn primary" data-action="mapping-switch-apply" ${!selected||this._busy?'disabled':''}>${this._html("Apply replacement mapping")}</button></div></div></dialog>`;
  }
  _bindMappingSwitchDialog(){const dialog=this.shadowRoot.getElementById('mapping-switch-dialog');if(!dialog)return;const r=this._mappingSwitchReview;dialog.addEventListener('cancel',e=>{e.preventDefault();if(!this._busy){this._mappingSwitchReview=null;this._render();}});dialog.querySelectorAll('[data-mapping-switch-choice]').forEach(x=>x.addEventListener('change',()=>{if(x.checked&&r===this._mappingSwitchReview){r.selected=x.value;this._render();}}));if(!dialog.open)dialog.showModal();}
  async _previewMappingSwitch(r){this._busy=true;r.data=null;r.selected='';r.error='';this._render();try{r.data=await this._ws('mapping_switch_preview',{entry_id:r.entry_id,device_id:r.device_id,light_key:r.light_key,group:r.group});if(r.data.options?.length===1)r.selected=r.data.options[0].plan_hash;}catch(e){r.error=String(e.message||e);}finally{this._busy=false;this._render();}}
  _availableRecipeMarkup(library=false){
    const data=this._recipeAvailability,updates=data?.update_count||0,pending=data?.needs_event_count||0,firmware=data?.firmware_review_count||0,alternatives=data?.alternatives||[],duplicates=data?.duplicate_count||0,coverage=data?.converter_review_count||0,retests=data?.firmware_retest_count||0,missingLinks=data?.missing_links||[];
    const title=this._html("Switch configuration updates"),drift=this._modeDriftRows();
    const count=this._html("{0} light(s) can be updated",{0:updates});
    const waiting=this._html("{0} light(s) need an input event",{0:pending});
    const firmwareCount=this._html("{0} light(s) with different firmware to review",{0:firmware});
    const status=[drift.length?this._html("{0} input mapping(s) have changed switch settings",{0:drift.length}):'',updates?count:"",pending?waiting:"",firmware?firmwareCount:"",duplicates?this._html("{0} identical bundled recipe(s) to review",{0:duplicates}):"",coverage?this._html("{0} converter mapping(s) to review",{0:coverage}):"",retests?this._html("{0} device(s) require firmware retesting",{0:retests}):"",missingLinks.length?this._html("{0} light(s) reference an unavailable library recipe",{0:missingLinks.length}):""].filter(Boolean).join(" · ");
    if(!library){
      if(!status&&!alternatives.length)return '';
      return `<div class="card recipe-update-notice"><div class="row"><div class="grow"><b>${title}</b><div class="meta">${status||this._html("Alternative community mappings are available.")}</div></div><button class="btn primary" data-global="switch-library" data-library-tab="review">${this._html("Review switch updates")}</button></div></div>`;
    }
    const rows=items=>items.map(p=>`<div class="row"><div class="grow"><b>${esc([p.device.manufacturer,p.device.model,p.device.firmware].filter(Boolean).join(' · '))}</b><div class="meta">${esc(this._presetOrigin(p))} · ${esc(this._presetTitle(p))} · ${esc(this._presetGesture(p))}</div><div class="meta">${[p.update_count?this._html("{0} light(s) can be updated",{0:p.update_count}):'',p.needs_event_count?this._html("{0} light(s) need an input event",{0:p.needs_event_count}):'',p.firmware_review_count?this._html("{0} light(s) with different firmware to review",{0:p.firmware_review_count}):''].filter(Boolean).join(' · ')}</div></div><button class="btn" data-action="recipe-updates-review" data-preset-id="${esc(p.id)}" ${this._busy||this._learning?'disabled':''}>${this._html("Review linked lights")}</button></div>`).join('');
    return `<div class="card" id="available-switch-updates"><h2>${title}</h2>${!data?'<p class="hint">'+this._html("Checking compatible switch mappings…")+'</p>':data.error?'<p class="hint">'+this._html("Could not check switch mappings. Refresh to try again.")+'</p>':`<p class="hint">${status||this._html("No pending recommended switch updates for this controller.")}</p>${data.community_available===false?'<p class="hint">'+this._html("Bundled community catalog is unavailable.")+'</p>':''}${missingLinks.length?`<div class="callout"><b>${this._html("Saved input mappings are still active. Reapply a matching recipe to restore the library link.")}</b><div class="meta">${missingLinks.map(x=>esc(x.light)).join(" · ")}</div></div>`:""}${this._modeDriftMarkup(drift,true)}${rows(data.offers)}${alternatives.length?`<details class="minor-details" id="alternative-switch-mappings"><summary>${this._html("Alternative community mappings ({0})",{0:alternatives.length})}</summary><p class="hint">${this._html("A locally learned recipe takes priority. Review a release mapping separately if you want to use it instead.")}</p>${rows(alternatives)}</details>`:''}`}</div>`;
  }
  _recipeExcludedMarkup(review){
    const rows=review.excluded_devices||[];
    const labels={not_linked:"Not linked to a LightLayer light in this controller",current_light:"Light currently being edited",identity:"Different device identity",input_mode:"Different input mode",unavailable:"Device details unavailable",endpoint:"Different input channel or transport",mixed_transport:"Multiple transports linked to the same physical input",unresolved:"Input could not be resolved",firmware:"Different firmware"};
    const modeText=m=>Object.entries(m||{}).map(([k,v])=>k+': '+v.join(', ')).join(' · ')||'—';
    const value=v=>esc(Array.isArray(v)?v.join(', '):v||'—');
    const hasFirmware=rows.some(x=>x.reason==='firmware');
    return `${hasFirmware||review.allowFirmwareMismatch?`<div class="callout"><b>${this._html("Firmware mismatch")}</b><p class="hint">${this._html("Only the firmware version may differ. Other compatibility checks still apply. Retest the physical switch after updating.")}</p><button class="btn" data-action="recipe-updates-firmware" ${this._learning||this._busy?'disabled':''}>${this._html(review.allowFirmwareMismatch?"Require matching firmware":"Review different firmware")}</button></div>`:''}${rows.length?`<details class="minor-details" id="excluded-switch-devices"><summary>${this._html("Other matching-model devices ({0})",{0:rows.length})}</summary>${rows.map(r=>`<div class="row"><div class="grow"><b>${esc(r.name)}</b><div class="meta">${esc(r.lights.join(' · '))}</div><div class="meta">${this._html(labels[r.reason]||"Input could not be resolved")}${r.reason==='firmware'?' · '+this._html("Device firmware: {0} · Recipe firmware: {1}",{0:value(r.firmware),1:value(r.expected_firmware)}):''}</div>${(r.differences||[]).map(d=>`<div class="meta">${esc(d.field)}: ${value(d.actual)} → ${value(d.expected)}</div>`).join('')}${r.reason==='input_mode'?`<div class="meta">${esc(modeText(r.actual_modes))} → ${esc(modeText(r.expected_modes))}</div>`:''}</div></div>`).join('')}</details>`:''}`;
  }
  _recipeUpdatesMarkup(){
    const review=this._recipeUpdateReview;
    if(!review||review.entryId!==this._entryId||review.exclude!==(this._mode==='zone'?this._zoneKey:'')||!['zone','switch-library'].includes(this._mode))return '';
    const n=review.selected.size,available=review.candidates.filter(c=>c.status==='update').length;
    const actionable=review.candidates.filter(c=>c.status!=='unchanged'),unchanged=review.candidates.filter(c=>c.status==='unchanged');
    if(!actionable.length&&!review.showEmpty)return '';

    const modes={double_auto:this._t("Double tap (automatic)"),double_native:this._t("Double tap (device event)"),double:this._t("Double tap (device event)"),double_software:this._t("Double tap (software)")};
    return `<div class="card recipe-update-review"><h3>${this._html("Matching linked lights")}</h3>${review.recipe?`<p class="hint"><b>${esc([review.recipe.device.manufacturer,review.recipe.device.model,review.recipe.device.firmware].filter(Boolean).join(" · "))}</b> · ${esc(this._presetOrigin(review.recipe))} · ${esc(this._presetTitle(review.recipe))}</p>`:''}<p class="hint">${available?this._html("{0} light(s) can be updated",{0:available}):review.tasmotaReview?this._html("No eligible light changes in this review yet."):this._html("No configuration changes needed.")}${actionable.length>available?' · '+this._html("{0} light(s) need an input event",{0:actionable.length-available}):''}</p><p class="hint">${this._html("Review matching devices before updating. Existing actions, conditions, timing and enabled status are kept. Other Home Assistant automations are not changed.")}</p>${actionable.map(c=>`<div class="recipe-update-row"><label><input type="checkbox" data-recipe-update-key="${esc(c.key)}" ${review.selected.has(c.key)?'checked':''} ${c.status!=='update'||this._busy?'disabled':''}><b>${esc(c.name)}</b></label><span class="tag">${this._html(c.status==='unchanged'?"No change":c.status==='needs_event'?"Needs input event":c.new_inputs?"New input":"Update")}</span><div class="meta">${esc(c.devices.join(' · '))}</div>${c.new_inputs?`<div class="meta"><b>${this._html("This light uses the relay as an output. Add its learned switch input without altering the output settings.")}</b></div>`:''}${c.recipe_links?`<div class="meta">${this._html("Library recipe link or revision will be updated.")}</div>`:""}${(c.firmware_exceptions||[]).map(x=>`<div class="meta"><b>${this._html("Firmware mismatch")}</b> · ${esc(x.device)} · ${this._html("Device firmware: {0} · Recipe firmware: {1}",{0:esc(x.actual),1:esc(x.expected)})}</div>`).join('')}${(c.pending||[]).map(x=>`<div class="meta">${esc(x.device)} · ${this._html("Missing advertised actions: {0}",{0:esc(x.actions.join(', '))})}. ${this._html("Perform the gesture on this device, then review again.")}</div>`).join('')}${(c.replaced||[]).length?`<div class="meta"><b>${this._html("Replace old state input: {0}",{0:esc(c.replaced.join(', '))})}</b> · ${this._html("The old listener is removed; linked local rule triggers are updated. Review and test before relying on it.")}</div>`:''}${c.added.length?`<div class="meta">${this._html("Link actions: {0}",{0:esc(c.added.join(', '))})}</div>`:''}${c.input_updates?`<div class="meta">${this._html("Input settings to update: {0}",{0:c.input_updates})}</div>`:''}${c.rules.map(r=>`<div class="meta">${esc(r.name)}: ${esc(modes[r.from]||r.from)} → ${esc(modes[r.to]||r.to)}${r.enabled?'':' · '+this._html("Disabled")}</div>`).join('')}</div>`).join('')}${unchanged.length?`<details class="minor-details" id="already-current-switch-lights"><summary>${this._html("Already up to date ({0})",{0:unchanged.length})}</summary>${unchanged.map(c=>`<div class="row"><div class="grow"><b>${esc(c.name)}</b><div class="meta">${esc(c.devices.join(' · '))}</div></div><span class="tag">${this._html("No change")}</span></div>`).join('')}</details>`:''}${review.tasmotaReview?'':this._recipeExcludedMarkup(review)}<div class="inline"><button class="btn primary" data-action="recipe-updates-apply"  ${!n||n>40||this._busy||this._learning?'disabled':''}>${this._html("Update {0} selected light(s)",{0:n})}</button><button class="btn" data-action="recipe-updates-refresh" ${this._busy?'disabled':''}>${this._html("Review again")}</button><button class="btn" data-action="recipe-updates-dismiss" ${this._busy?'disabled':''}>${this._html("Not now")}</button></div>${this._tasmotaRelatedMarkup(review)}</div>`;
  }
  async _checkRecipeUpdates(presetId,showEmpty=false,allowFirmwareMismatch=false,tasmotaReview=false){
    if(!presetId||!this._entryId||!['zone','switch-library'].includes(this._mode))return;
    const entryId=this._entryId,exclude=this._mode==='zone'?this._zoneKey:'',request={};
    this._recipeUpdateRequest=request;this._recipeUpdateReview=null;this._render();
    try{
      const data=await this._ws('recipe_updates_preview',{entry_id:entryId,preset_id:presetId,exclude_light_key:exclude,...(allowFirmwareMismatch?{allow_firmware_mismatch:true}:{}),...(tasmotaReview?{tasmota_review:true}:{})});
      if(this._recipeUpdateRequest!==request||this._entryId!==entryId||exclude!==(this._mode==='zone'?this._zoneKey:'')||!['zone','switch-library'].includes(this._mode))return;
      const candidates=data.candidates||[],changed=candidates.filter(c=>c.status==='update'&&!(c.firmware_exceptions||[]).length&&!(c.replaced||[]).length&&!c.new_inputs);
      this._recipeUpdateReview={...data,entryId,exclude,presetId,showEmpty,allowFirmwareMismatch,tasmotaReview,candidates,selected:new Set(changed.length<=40?changed.map(c=>c.key):[])};
    }catch(e){if(this._recipeUpdateRequest===request){this._error=this._t("Could not review matching lights: {0}",{0:String(e.message||e)});}}
    this._render();
  }
  async _applyRecipeUpdates(){
    const r=this._recipeUpdateReview;
    if(this._busy||this._learning||!['zone','switch-library'].includes(this._mode)||!r||r.entryId!==this._entryId||r.exclude!==(this._mode==='zone'?this._zoneKey:'')||!r.selected.size||r.selected.size>40)return;
    const firmwareOverride=r.candidates.some(c=>r.selected.has(c.key)&&(c.firmware_exceptions||[]).length);
    if(!window.confirm(this._t("Update the selected saved lights? This reloads the controller; active timers or sequences may stop. Existing actions and conditions will be kept.")+(firmwareOverride?'\n\n'+this._t("Selected lights use a different firmware. Confirm only if you will retest their physical switches.") :'')))return;
    this._busy=true;this._error='';this._render();
    const draft=this._draft,zoneKey=this._zoneKey,dirty=this._dirty;
    try{
      const result=await this._ws('recipe_updates_apply',{entry_id:r.entryId,preset_id:r.presetId,exclude_light_key:r.exclude,revision:r.revision,plan_hash:r.plan_hash,light_keys:[...r.selected],...(r.allowFirmwareMismatch?{allow_firmware_mismatch:true}:{}),...(r.tasmotaReview?{tasmota_review:true}:{})});
      this._recipeUpdateReview=null;this._busy=false;await this._load(true);
      if(dirty&&this._mode==='zone'){this._draft=draft;this._zoneKey=zoneKey;this._dirty=true;}
      this._message=this._t("Updated {0} compatible light(s). Existing behaviors were kept.",{0:result.changed});if(r.tasmotaReview)await this._checkRecipeUpdates(r.presetId,true,false,true);
    }catch(e){this._error=String(e.message||e);}
    finally{this._busy=false;this._render();}
  }
  _presetSelection(resolved,d=this._draft,info=this._deviceInfo,comparison=false){
    if(!resolved)return {sources:[],blocked:true};
    const primary=resolved.sources||[],inZone=comparison||this._mode==='zone';
    if(inZone&&primary.some(s=>s.kind==='tasmota_action')){const ids=new Set(primary.map(s=>s.device_id)),other=(d?.sources||[]).some(s=>s.kind!=='tasmota_action'&&ids.has(s.device_id||this._entityMeta?.[s.entity_id]?.device_id));return {sources:other?[]:primary,blocked:other};}
    if(!inZone||!primary.some(s=>['mqtt_device','z2m_action'].includes(s.kind)))return {sources:primary,blocked:!primary.length};
    if(!info||(!comparison&&(!this._deviceId||(info.id&&info.id!==this._deviceId))))return {sources:[],blocked:true};
    const id=comparison?info.id:this._deviceId,topic=info.mqtt_topic,linked=d?.sources||[];
    const raw=!!topic&&linked.some(s=>s.kind==='z2m_action'&&s.topic===topic);
    const mqtt=linked.some(s=>s.kind==='mqtt_device'&&s.device_id===id);
    const entity=linked.some(s=>['entity','event'].includes(s.kind)&&(s.device_id===id||this._entityMeta?.[s.entity_id]?.device_id===id));
    const options=resolved.transport_options||[primary];
    const kind=raw?'z2m_action':mqtt?'mqtt_device':null;
    let sources=kind?(options.find(o=>o.length&&o.every(s=>s.kind===kind))||[]):primary;
    if(!comparison&&!kind&&!entity&&!this._zones.some(z=>(z.sources||[]).some(s=>s.device_id===id||s.kind==='z2m_action'&&s.topic===topic))&&sources.length&&sources.every(s=>s.kind==='mqtt_device')){
      const rawOption=options.find(o=>o.length&&o.every(s=>s.kind==='z2m_action'&&s.topic===topic));
      if(rawOption&&this._knownControlBindings(rawOption,info,[]).length>this._knownControlBindings(sources,info,[]).length)sources=rawOption;
    }
    return {sources,blocked:!!(raw&&mqtt||entity||!sources.length)};
  }
  _isTasmotaDevice(d){return !!d&&(d.fingerprint?.integrations?.includes('tasmota')||fold(d.manufacturer||'')==='tasmota');}
  _tasmotaCommand(){return "Backlog Status 2; Module; Template; GPIO; SwitchMode1; SwitchMode2; SwitchMode3; SwitchMode4; SwitchMode5; SwitchMode6; SwitchMode7; SwitchMode8; SwitchDebounce; ButtonDebounce; SetOption1; SetOption11; SetOption13; SetOption32; SetOption61; SetOption73; SetOption114; SwitchTopic; ButtonTopic; Rule1; Rule2; Rule3";}
  _tasmotaCompletionMarkup(){
    const completion=this._tasmotaCompletion;if(!completion||completion.id!==this._deviceId||this._learning)return '';
    const r=completion.result,settings=completion.report?.settings||{},mode=settings['SwitchMode'+(completion.report?.configuration?.channel||1)];
    const learned=!!r.sources?.length,preset=r.preset,disabled=this._busy?'disabled':'';
    const details=preset?this._presetGesture(preset):this._t(learned?"Input learned for this device only.":"No reliable input identified.");
    const link=this._mode==='zone'&&learned&&!this._presetSelection(r).blocked;
    return `<div class="card tasmota-completion"><div class="row"><div class="grow"><h3>${this._html(completion.saved?"Saved Tasmota recipe":learned?"Tasmota learning complete":"Tasmota learning incomplete")}</h3><div class="meta">${esc(this._deviceInfo?.name||completion.id)} · ${esc(settings.firmware||preset?.device?.firmware||'')}</div></div><span class="tag">${this._html(learned?"Tested":"Retest required")}</span></div>
      <div class="row"><span class="grow">${this._html("Configuration")}</span><b>${this._html(completion.report?.live?"Configuration read from device":"Saved configuration")}</b></div>
      ${mode!==undefined?`<div class="row"><span class="grow">${this._html("Switch mode")}</span><b>${esc(mode)}${settings.SetOption32!==undefined&&[11,12].includes(mode)?' · '+esc(settings.SetOption32*100)+' ms':''}</b></div>`:''}
      <div class="row"><span class="grow">${this._html("Learning result")}</span><b>${esc(details)}</b></div>
      ${r.sample_count!==undefined?`<div class="row"><span class="grow">${this._html("Observed events")}</span><b>${esc(r.sample_count)}</b></div>`:''}
      ${preset?`<div class="row"><span class="grow">${this._html("Recipe")}</span><b>${this._html("Recipe learned and stored locally.")}</b></div>`:''}
      ${preset?.kind==='tasmota_action'?`<p class="hint">${this._html("Test hold and release in Switch capabilities after linking; assign dimming actions there.")}</p>`:''}
      <p class="hint">${this._html("No light settings were changed during learning.")}</p>
      ${this._mode==='zone'&&learned&&!link?`<p class="hint">${this._html("An old input is already linked. Review its replacement from the Switch library to keep existing rule references.")}</p>`:''}
      <div class="inline">${link?`<button class="btn primary" data-action="use-guided-result" ${disabled}>${this._html("Link learned control")}</button>`:''}
      ${preset&&r.preset_id?`<button class="btn primary" data-action="review-tasmota-lights" ${disabled}>${this._html("Review linked lights")}</button>`:''}
      <button class="btn" data-action="reopen-tasmota-wizard" ${disabled}>${this._html("Reopen setup")}</button>
      ${this._tasmotaRolloutOrigin?`<button class="btn" data-action="return-tasmota-report" ${disabled}>${this._html("Back to original report")}</button>`:''}</div></div>`;
  }
  _tasmotaReportChoice(report){
    const c=report?.settings||{}, channel=report?.configuration?.channel||1, mode=c['SwitchMode'+channel];
    const current=this._tasmotaChoice?.id===this._deviceId?this._tasmotaChoice:null;
    // A verified 11/12 configuration determines the momentary dimmer intent.
    // 15/16 cannot reveal whether the physical switch springs back.
    if([11,12].includes(mode)&&c.SetOption32===5&&c.SetOption114===true)return {switch_type:'momentary',behavior:'dimmer',polarity:mode===12?'inverted':'normal'};
    if([15,16].includes(mode)&&current&&current.behavior!=='dimmer')return {switch_type:current.switch_type,behavior:current.behavior,polarity:mode===16?'inverted':'normal'};
    return null;
  }
  async _showTasmotaCompletion(result,saved=false){
    const id=this._deviceId,report=this._tasmotaReview?.id===id?this._tasmotaReview.report:this._deviceInfo?.tasmota_profile;
    this._guidedResult=result;
    this._tasmotaCompletion={id,result,report,choice:this._tasmotaReportChoice(report),saved};
    this._tasmotaRelatedErrors={};
    this._recipeUpdateReview=null;this._recipeUpdateRequest=null;this._render();
    if(result.preset_id&&result.preset)await this._checkRecipeUpdates(result.preset_id,true,false,true);
  }
  _tasmotaRelatedMarkup(review){
    if(!review?.tasmotaReview)return '';
    const rows=review.tasmota_devices||[],origin=this._tasmotaCompletion?.id;
    const labels={match:"Settings match (live check)",cached_match:"Last saved settings match — check live",different:"Settings differ (live check)",cached_different:"Last saved settings differ — check live",unknown:"Configuration not verified"};
    const disabled=this._busy||this._learning?'disabled':'';
    const checks=rows.filter(r=>!['match','different'].includes(r.settings_state));
    return `<div class="tasmota-related"><div class="row"><div class="grow"><h3>${this._html("Same-model Tasmota devices")}</h3><div class="meta">${this._html("Check current settings before applying the learned mapping. Hardware changes require a separate reviewed wizard and physical test.")}</div></div>${checks.length>1?`<button class="btn" data-action="check-tasmota-all" ${disabled}>${this._html("Check all settings")}</button>`:''}</div>
      ${this._tasmotaCheckProgress?`<p class="meta">${esc(this._tasmotaCheckProgress)}</p>`:''}
      ${rows.length?rows.map(r=>`<div class="recipe-update-row"><div class="row"><div class="grow"><b>${esc(r.name)}</b>${r.device_id===origin?` <span class="tag">${this._html("Learned device")}</span>`:''}<div class="meta">${esc(r.lights.join(' · '))}</div><div class="meta">${this._html(labels[r.settings_state]||labels.unknown)}</div>${!r.identity_matches?`<div class="meta">${this._html(r.firmware_only_difference?"Different firmware — retest required":"Different device identity")}</div>`:''}${r.settings_state==='match'&&r.identity_matches&&r.manual_lights?.length?`<div class="meta">${this._html("Mapping needs manual review: {0}",{0:esc(r.manual_lights.join(' · '))})}</div>`:''}${r.eligible===false?`<div class="meta">${this._html("Manual configuration required")}</div>`:''}${this._tasmotaRelatedErrors?.[r.device_id]?`<div class="meta">${esc(this._tasmotaRelatedErrors[r.device_id])}</div>`:''}</div>
      <div class="inline"><button class="btn" data-action="check-tasmota-related" data-device-id="${esc(r.device_id)}" ${disabled}>${this._html("Check live settings")}</button>${this._mode==='switch-library'&&r.device_id!==origin&&(r.identity_matches||r.firmware_only_difference)&&(!r.identity_matches||r.settings_state!=='match')?`<button class="btn" data-action="configure-tasmota-related" data-device-id="${esc(r.device_id)}" ${disabled}>${this._html("Review settings with wizard")}</button>`:''}</div></div></div>`).join(''):`<p class="hint">${this._html("No same-model devices are linked to lights in this controller.")}</p>`}</div>`;
  }
  async _checkTasmotaRelated(deviceId=''){
    const review=this._recipeUpdateReview;if(!review?.tasmotaReview||this._busy||this._learning)return;
    const rows=(review.tasmota_devices||[]).filter(r=>deviceId?r.device_id===deviceId:!['match','different'].includes(r.settings_state)).slice(0,12);
    if(!rows.length)return;
    this._busy=true;this._tasmotaRelatedErrors=this._tasmotaRelatedErrors||{};this._render();
    try{
      for(let i=0;i<rows.length;i++){
        const row=rows[i];this._tasmotaCheckProgress=this._t("Checking Tasmota {0} of {1}",{0:i+1,1:rows.length});this._render();
        try{const report=await this._ws('tasmota_read',{device_id:row.device_id});delete this._tasmotaRelatedErrors[row.device_id];
          if(this._tasmotaCompletion?.id===row.device_id){this._tasmotaCompletion.report=report;this._tasmotaReview={id:row.device_id,report};}
        }catch(e){this._tasmotaRelatedErrors[row.device_id]=String(e.message||e);}
      }
    }finally{this._tasmotaCheckProgress='';this._busy=false;}
    await this._checkRecipeUpdates(review.presetId,true,false,true);
  }
  async _configureTasmotaRelated(deviceId){
    const review=this._recipeUpdateReview,row=review?.tasmota_devices?.find(r=>r.device_id===deviceId);
    if(!review?.tasmotaReview||!row||(!row.identity_matches&&!row.firmware_only_difference)||this._mode!=='switch-library'||this._busy||this._learning)return;
    this._tasmotaRolloutOrigin=this._tasmotaCompletion||null;this._tasmotaWizardOpen=deviceId;
    const choice=this._tasmotaCompletion?.choice;
    this._tasmotaCompletion=null;this._guidedResult=null;this._deviceInfo=null;this._deviceId=deviceId;this._tasmotaReview=null;this._tasmotaPlan=null;this._tasmotaAutoDevice='';this._tasmotaReadState=null;this._tasmotaReadError='';this._tasmotaNeedsRead=false;this._tasmotaConsole='';
    this._tasmotaChoice=choice?{...choice,id:deviceId}:null;this._recipeUpdateReview=null;this._recipeUpdateRequest=null;this._switchLibraryTab='learn';this._render();
    await this._scan();this.shadowRoot.getElementById('learn-device-card')?.scrollIntoView?.({block:'start'});
  }
  async _returnTasmotaReport(){
    const origin=this._tasmotaRolloutOrigin;if(!origin||this._busy||this._learning)return;
    this._tasmotaRolloutOrigin=null;this._tasmotaCompletion=origin;this._guidedResult=origin.result;this._deviceId=origin.id;this._deviceInfo=null;this._tasmotaReview={id:origin.id,report:origin.report};this._tasmotaChoice=origin.choice?{id:origin.id,...origin.choice}:null;
    this._tasmotaAutoDevice=origin.id;this._tasmotaReadState=null;this._tasmotaReadError='';this._tasmotaPlan=null;this._tasmotaNeedsRead=false;this._recipeUpdateReview=null;this._recipeUpdateRequest=null;
    await this._scan(false);if(origin.result.preset_id)await this._checkRecipeUpdates(origin.result.preset_id,true,false,true);this._render();
  }
  _tasmotaWizardMarkup(){
    const info=this._deviceInfo;if(!info||info.id!==this._deviceId||!info.fingerprint?.integrations?.includes('tasmota'))return '';
    const review=this._tasmotaReview?.id===info.id?this._tasmotaReview.report:info.tasmota_profile;
    const matched=(info.presets||[]).filter(r=>r.preset?.origin==='learned'&&r.preset.device?.integrations?.includes('tasmota'));
    if(!this._learning&&!this._tasmotaRolloutOrigin&&this._tasmotaWizardOpen!==info.id){
      if(matched.length&&!(this._tasmotaReadState?.id===info.id&&this._tasmotaReadState.status==='failed'))return `<div class="row"><div class="grow"><b>${this._html("Matching Tasmota preset available")}</b>${this._tasmotaReadError?`<div class="meta">${esc(this._tasmotaReadError)}</div>`:''}</div><button class="btn" data-action="open-tasmota-wizard" ${this._busy?'disabled':''}>${this._html("Configure / retest")}</button></div>`;
    }
    const c=review?.settings||{},modeNames={0:"Toggle",1:"Follow state",2:"Inverted follow",3:"Momentary press",4:"Inverted momentary press",5:"Momentary press with hold",6:"Inverted momentary press with hold",7:"Toggle on both edges",8:"Multi-change toggle",9:"Multi-change follow",10:"Inverted multi-change follow",11:"Push-button dimming and double press",12:"Inverted push-button dimming and double press",15:"Detached state reporting",16:"Inverted detached state reporting"};
    const flag=(v)=>this._html(v===true?"Yes":v===false?"No":"Unknown");
    const inputs=review?.inputs||info.tasmota_inputs||[];
    const dimmerInputs=inputs.filter(id=>/^Switch[1-8]$/.test(id));
    const selectable=dimmerInputs.length?dimmerInputs:inputs;
    return `<div class="card tasmota-wizard"><div class="row"><h3 class="grow">${this._html("Tasmota learning wizard")}</h3>${matched.length&&!this._learning&&!this._tasmotaRolloutOrigin?`<button class="btn" data-action="close-tasmota-wizard" ${this._busy?'disabled':''}>${this._html("Close wizard")}</button>`:''}</div>
      <p class="hint">${this._html("Read current device settings, choose the physical switch and expected behavior, then review and confirm any changes before learning the input.")}</p>
      ${this._tasmotaRolloutOrigin?`<div class="callout"><b>${this._html("Configure another matching device")}</b><p class="hint">${this._html("Suggested choices come from the learned device when known. Confirm the actual switch type and polarity before applying any settings; other settings are not copied.")}</p><button class="btn" data-action="return-tasmota-report" ${this._busy||this._learning?'disabled':''}>${this._html("Back to original report")}</button></div>`:''}

      <div class="row"><button class="btn" data-action="read-tasmota-config" ${this._learning||this._busy?'disabled':''}>${this._html("Read configuration from Tasmota")}</button>${review?.live?`<span class="meta">${this._html("Live configuration verified")}</span>`:''}</div>
      ${this._tasmotaReadError?`<div class="callout"><p>${esc(this._tasmotaReadError)}</p></div>`:''}
      ${this._tasmotaReadState?.id===info.id&&this._tasmotaReadState.status==='failed'&&!review?.live?`<details class="minor-details"><summary>${this._html("Manual fallback: import from console")}</summary><p class="hint">${this._html("Run this read-only command in the Tasmota web console. Paste the replies below. Do not paste passwords or a full backup.")}</p>
      <div class="field"><label for="tasmota-command">${this._html("Console command")}</label><textarea id="tasmota-command" rows="3" readonly>${esc(this._tasmotaCommand())}</textarea></div><button class="btn" data-action="copy-tasmota-command">${this._html("Copy command")}</button>
      <div class="field"><label for="tasmota-console">${this._html("Console output")}</label><textarea id="tasmota-console" rows="5" maxlength="32000" ${this._learning||this._busy?'disabled':''} placeholder="${this._html("Paste console replies here…")}">${esc(this._tasmotaConsole||'')}</textarea></div>
      <button class="btn primary" data-action="inspect-tasmota-config" ${this._learning||this._busy?'disabled':''}>${this._html("Inspect and save configuration")}</button>
      <p class="hint">${this._html("Input settings, template metadata and the exact local RESULT topic are saved privately. Rule text and raw logs are discarded.")}</p></details>`: ''}
      ${review?`<div class="callout"><b>${this._html("2. Review configuration")}</b><div class="meta">${esc(c.module||'')} · ${esc(c.firmware||'')}</div><div class="row"><span class="grow">${this._html("Switch mode")}</span><b>${c.SwitchMode1===undefined?this._html("Unknown"):esc(c.SwitchMode1)+' · '+this._html(modeNames[c.SwitchMode1]||"Other mode")}</b></div><div class="row"><span class="grow">${this._html("External switch detached")}</span><b>${flag(c.SetOption114)}</b></div><div class="row"><span class="grow">${this._html("Onboard button detached")}</span><b>${flag(c.SetOption73)}</b></div><div class="row"><span class="grow">${this._html("Switch debounce")}</span><b>${c.SwitchDebounce===undefined?'—':esc(c.SwitchDebounce)+' ms'}</b></div><div class="row"><span class="grow">${this._html("Active custom rules or topics")}</span><b>${flag(review.custom)}</b></div>
      ${!review.matches?`<p class="hint">${this._html("The pasted model or firmware does not match this Home Assistant device. Export the current configuration again.")}</p>`:review.portable?`<p class="hint">${this._html("Configuration eligible for a reusable recipe after physical testing. Identical imported configurations and firmware are required for reuse.")}</p>`:`<p class="hint">${this._html("Configuration is incomplete, coupled, or uses custom rules/topics. Learn this input for this device only.")}</p>`}
      <p class="hint">${this._html(review.live?"Live settings were read from the verified device. Refresh after firmware or configuration changes. Physical testing is still required.":"This is an imported snapshot, not a live configuration read. Refresh it after firmware or setting changes. Test only the selected physical control; coupled relays and external automations may still react.")}</p>
      ${dimmerInputs.length?`<p class="hint">${this._html("Dimmer mode separates single and double presses using the device's RESULT messages. After linking, test capabilities to enable hold dimming.")}</p>`:''}
      ${this._tasmotaConfigureMarkup(review)}
      ${review.matches&&selectable.length&&!this._tasmotaNeedsRead?`<div class="field"><label for="tasmota-input">${this._html("3. Choose physical input and learn")}</label><select id="tasmota-input" ${this._learning?'disabled':''}>${selectable.length>1?`<option value="">${this._html("Select an input")}</option>`:''}${selectable.map(id=>`<option value="${esc(id)}">${esc(/^Switch[1-8]$/.test(id)?id+' · '+this._t("Tasmota dimmer events"):this._entityName(id))}</option>`).join('')}</select></div><button class="btn primary" data-action="learn-tasmota" ${this._learning||this._busy?'disabled':''}>${this._html("Start Tasmota guided test")}</button>`:review.matches&&!this._tasmotaNeedsRead?`<p class="hint">${this._html("No native Tasmota binary sensor or event entity was found. Check Home Assistant discovery; a relay output is not a switch input.")}</p>`:''}
      </div>`:''}
    </div>`;
  }
  _tasmotaConfigureMarkup(review){
    if(!review?.live)return '';
    const eligibility=review.configuration||{};
    if(!eligibility.eligible)return `<div class="callout"><b>${this._html("Manual configuration required")}</b><p class="hint">${esc(eligibility.reason||'')}</p></div>`;
    const choice=this._tasmotaChoice?.id===this._deviceId?this._tasmotaChoice:null;
    const c=review.settings||{},channel=eligibility.channel;
    const mode=c['SwitchMode'+channel],type=choice?.switch_type||'momentary',
      behavior=choice?.behavior||(type==='momentary'?'dimmer':'toggle'),
      polarity=choice?.polarity||([2,4,6,10,12,14,16].includes(mode)?'inverted':'normal');
    const disabled=this._busy||this._learning?'disabled':'';
    const options=(values,current)=>values.map(([value,label])=>`<option value="${esc(value)}" ${value===current?'selected':''}>${this._html(label)}</option>`).join('');
    const plan=this._tasmotaPlan?.id===this._deviceId?this._tasmotaPlan.plan:null;
    const val=v=>typeof v==='boolean'?(v?'1 (ON)':'0 (OFF)'):esc(v);
    return `<div class="card"><h3>${this._html("Configure physical switch")}</h3>
      <p class="hint">${this._html("Choose the control connected to the external switch terminals. The relay will be detached so LightLayer can handle the input.")}</p>
      <div class="grid cols2"><div class="field"><label for="tasmota-type">${this._html("Physical switch")}</label><select id="tasmota-type" ${disabled}>${options([['momentary','Momentary push-button (springs back)'],['latching','Latching switch (stays in position)']],type)}</select></div>
      <div class="field"><label for="tasmota-behavior">${this._html("Expected behavior")}</label><select id="tasmota-behavior" ${disabled}>${options(type==='momentary'?[['dimmer','On/off, double press and hold dimming (recommended)'],['toggle','On/off only']]:[['toggle','Toggle on every position change'],['follow','Follow the switch position']],behavior)}</select></div>
      <div class="field"><label for="tasmota-polarity">${this._html("Input polarity")}</label><select id="tasmota-polarity" ${disabled}>${options([['normal','Normal'],['inverted','Inverted']],polarity)}</select><small>${this._html("Suggested from current switch mode; confirm with a physical test.")}</small></div></div>
      <p class="hint">${this._html(type==='momentary'?(behavior==='dimmer'?"Recommended: a short press toggles, double press is a separate gesture, and holding reports repeated dimming events after 500 ms. Assign the actual double and hold actions after learning.":"The input reports its state. Learn the press edge so releasing does not toggle the light again."):"A latching switch reports state changes; hold dimming and double press are not offered. Select toggle or follow behavior for this input in the LightLayer light configuration.")}</p>
      <button class="btn primary" data-action="preview-tasmota-config" ${disabled}>${this._html("Review proposed settings")}</button>
      ${plan?`<div class="callout"><b>${this._html(plan.changes.length?"Review before applying":"No change — already configured")}</b>
      <div class="meta">${this._html("External switch")}: Switch${esc(plan.channel)}</div>
      ${Object.entries(plan.target||{}).map(([command,value])=>{const change=plan.changes.find(x=>x.command===command);return `<div class="row"><span class="grow">${esc(command)}</span><b>${change?val(change.before)+' → '+val(change.after):val(value)+' · '+this._html("No change")}</b></div>`;}).join('')}
      <p class="hint">${this._html("SetOption114 detaches external switches from relay outputs. SetOption32 is a device-wide hold threshold; 5 means 500 ms and can also affect onboard-button reset timing. GPIO, firmware, rules, debounce and relay power are not changed.")}</p>
      ${plan.changes.length?`<p class="hint">${this._html("Existing physical control may stop working until the new input is learned. Other Home Assistant automations are not paused. The review expires after two minutes; the device is read again before applying.")}</p><button class="btn primary" data-action="apply-tasmota-config" ${disabled}>${this._html("Apply reviewed settings")}</button>`:`<p class="hint">${this._html("No commands are needed. Test the physical input next.")}</p>`}</div>`:''}</div>`;
  }
  _tasmotaSelections(){
    return {id:this._deviceId,switch_type:this.shadowRoot.getElementById('tasmota-type')?.value||'momentary',behavior:this.shadowRoot.getElementById('tasmota-behavior')?.value||'dimmer',polarity:this.shadowRoot.getElementById('tasmota-polarity')?.value||'normal'};
  }
  async _readTasmotaConfig(){
    if(this._learning||this._busy||this._deviceInfo?.id!==this._deviceId||!this._deviceInfo?.fingerprint?.integrations?.includes('tasmota'))return;
    const id=this._deviceId,state={id,status:'reading'};
    this._busy=true;this._tasmotaReadState=state;this._tasmotaAutoDevice=id;this._tasmotaReadError='';this._tasmotaPlan=null;this._error='';this._render();
    try{
      const report=await this._ws('tasmota_read',{device_id:id});
      if(id!==this._deviceId||this._tasmotaReadState!==state)return;
      this._tasmotaReview={id,report};this._tasmotaNeedsRead=false;this._tasmotaConsole='';
      const refreshed=await this._scan(false);
      if(id!==this._deviceId||this._tasmotaReadState!==state)return;
      state.status=refreshed===false?'recipes_failed':'ready';
      this._message=this._t("Live Tasmota configuration read. No settings changed.");
    }catch(e){if(id===this._deviceId&&this._tasmotaReadState===state){state.status='failed';this._tasmotaReadError=String(e.message||e);this._tasmotaReview=null;}}
    finally{this._busy=false;this._render();}
  }
  async _previewTasmotaConfig(){
    if(this._busy||this._learning)return;
    const choice=this._tasmotaSelections();this._tasmotaChoice=choice;this._tasmotaPlan=null;this._busy=true;this._error='';this._render();
    try{
      const {id,...choices}=choice;
      const result=await this._ws('tasmota_plan',{device_id:id,...choices});
      if(id!==this._deviceId)return;
      this._tasmotaReview={id,report:result.report};this._tasmotaPlan={id,plan:result.plan};this._tasmotaNeedsRead=false;
    }catch(e){this._error=String(e.message||e);}
    finally{this._busy=false;this._render();}
  }
  async _applyTasmotaConfig(){
    if(this._busy||this._learning||this._tasmotaPlan?.id!==this._deviceId)return;
    const id=this._deviceId,plan=this._tasmotaPlan.plan;
    if(!plan.token||!plan.changes.length||!window.confirm(this._t("Apply these reviewed Tasmota settings? Physical control may need to be learned again.")))return;
    this._busy=true;this._error='';this._tasmotaPlan=null;this._render();
    try{
      const result=await this._ws('tasmota_apply',{device_id:id,token:plan.token,confirmed:true});
      if(id!==this._deviceId)return;
      this._tasmotaReview={id,report:result.report};this._tasmotaNeedsRead=false;await this._scan(false);
      this._message=this._t("Tasmota settings applied and verified. Learn and test the physical switch next.");
    }catch(e){this._tasmotaReadError=String(e.message||e);this._tasmotaReview=null;this._tasmotaNeedsRead=true;}
    finally{this._busy=false;this._render();}
  }
  async _inspectTasmotaConfig(){
    if(this._learning||this._busy||!this._deviceInfo?.fingerprint?.integrations?.includes('tasmota'))return;
    const device=this._deviceId,raw=this.shadowRoot.getElementById('tasmota-console')?.value||this._tasmotaConsole||'';
    if(!raw.trim()){this._error=this._t("Paste the Tasmota console output first.");this._render();return;}
    this._busy=true;this._error='';
    try{
      const report=await this._ws('tasmota_inspect',{device_id:device,console_text:raw});
      if(device!==this._deviceId)return;
      this._tasmotaReview={id:device,report};this._tasmotaConsole='';this._tasmotaPlan=null;this._tasmotaReadError='';if(report.matches)this._tasmotaNeedsRead=false;
      if(report.matches){await this._scan(false);this._tasmotaReview=null;this._message=this._t("Tasmota configuration saved. Test the physical input next.");}
    }catch(e){this._error=String(e.message||e);}
    finally{this._busy=false;this._render();}
  }
  _switchPresetMarkup(){if(!this._deviceId)return '';
    const state=this._tasmotaReadState?.id===this._deviceId?this._tasmotaReadState:null;
    const selectedTasmota=this._isTasmotaDevice(this._devices.find(d=>d.id===this._deviceId));
    const selectedAqara=(this._library?.converter_devices||[]).some(d=>d.id===this._deviceId&&d.vendor==='Aqara'&&d.model==='LLKZMK12LM')||this._devices.some(d=>d.id===this._deviceId&&d.model==='LLKZMK12LM');
    if(selectedAqara&&this._deviceInfo?.id!==this._deviceId&&!this._error)return `<p class="hint" role="status">${this._html("Checking Aqara T2 settings…")}</p>`;
    if(state?.status==='reading'||(selectedTasmota&&this._deviceInfo?.id!==this._deviceId&&!this._error))return `<p class="hint" role="status">${this._html("Checking Tasmota configuration…")}</p>`;
    if(state?.status==='recipes_failed')return `<div class="callout"><p>${this._html("Device settings were read, but matching recipes could not be refreshed.")}</p><button class="btn" data-action="read-tasmota-config">${this._html("Read configuration from Tasmota")}</button></div>`;
    if(selectedTasmota&&this._deviceInfo?.id!==this._deviceId)return '';
    if(this._tasmotaCompletion?.id===this._deviceId&&!this._learning)return this._tasmotaCompletionMarkup();
    const info=this._deviceInfo,presets=info?.presets||[],result=this._guidedResult,inLibrary=this._mode==='switch-library';
    if(inLibrary&&info?.id===this._inventoryReviewDevice&&!this._learning&&this._powerOnlyDevice(info))return `<div class="card"><b>${this._html("Power supply only")}</b><p class="hint">${this._html("This relay supplies power to lights controlled by other switches. No input mapping is needed.")}</p></div>`;
    const wizard=this._tasmotaWizardMarkup();
    const verified=(this._tasmotaReview?.id===this._deviceId?this._tasmotaReview.report:info?.tasmota_profile)?.live;
    if(wizard&&verified&&!presets.length&&!result&&!this._learning&&!this._firmwareRetest)return wizard;
    // Model catalog declarations alone do not provide an applicable input; the
    // backend resolves advertised recipes against the installed device and route.
    const advertised=info?.id===this._deviceId?(info.advertised_recipes||[]).filter(r=>r.sources?.length):[];
    const applicable=advertised.filter(r=>inLibrary||!this._advertisedSelection(r).blocked);
    const ready=applicable.filter(r=>!info.aqara_t2||this._aqaraT2Ready(info,r));
    const matchingPreset=presets.some(r=>{const state=this._presetSelection(r);return !state.blocked&&state.sources.length;});
    const retest=this._firmwareRetest?.device_id===this._deviceId;
    const pendingRetest=!!info?.firmware_retests?.length;
    const optional=!(info&&this._modeDriftRows(info.id).length)&&!this._learning&&!retest&&!pendingRetest&&(matchingPreset||applicable.length>0);
    if(inLibrary&&!this._learning&&!retest&&!pendingRetest&&!result&&!presets.length&&!advertised.length&&info?.matter_profile?.endpoints?.some(e=>e.role)){
      return `<div class="card"><b>${this._html("Library mapping available")}</b><p class="hint">${this._html("Use the documented Matter controls in the light's Switch section. Learn only controls that are not recognized or do not work.")}</p></div>`;
    }
    const advertisedHint=applicable.length?this._html(ready.length===applicable.length?"Learning is not required for the advertised gestures. Physically test the switch after linking.":"Review the switch settings above before using the advertised inputs."):'';
    const blockedHint=(advertised.length||presets.length)?this._html("A mapping exists, but review the existing input before applying it. Use guided learning if needed."):'';
    const optionalMarkup=()=>`<details class="minor-details" id="optional-switch-learning-${esc(this._deviceId)}"><summary>${this._html("Test or learn additional gestures (optional)")}</summary>${this._guidedFlowMarkup(true)}</details>`;
    // A converter-only mapping needs no second setup wizard. Keep diagnostics
    // accessible, but do not imply that a reusable learned recipe is mandatory.
    if(optional&&applicable.length&&!presets.length&&!result&&!wizard&&!info?.duplicate_matches?.length&&!info?.converter_reviews?.some(r=>r.status!=='not_applicable')){
      return `<div class="card"><b>${this._html("Library mapping available")}</b><p class="hint">${advertisedHint}</p>${optionalMarkup()}</div>`;
    }
    return `${wizard}<div class="card"><h3>${this._html("Switch setup")}</h3>
      ${this._learning?`<div class="alert switch-test-active"><span>${this._html("A switch test is running. Finish or cancel it before applying a preset.")}</span><button class="btn" data-action="cancel-active-switch-test">${this._html("Cancel test")}</button></div>`:''}
      ${this._duplicateMatchMarkup([...(this._deviceInfo?.duplicate_matches||[]),...(result?.duplicate_match&&!(this._deviceInfo?.duplicate_matches||[]).some(m=>m.id===result.duplicate_match.id)?[result.duplicate_match]:[])])}
      ${this._converterReviewMarkup([...new Map([...(this._deviceInfo?.converter_reviews||[]),...(result?.converter_review?[result.converter_review]:[])].map(r=>[r.preset_id,r])).values()].filter(r=>r.status!=='not_applicable'&&!(this._deviceInfo?.duplicate_matches||[]).some(m=>m.local_id===r.preset_id)&&result?.duplicate_match?.local_id!==r.preset_id))}

      ${this._mode==='zone'&&this._deviceInfo?.firmware_retests?.length?`<div class="callout">${this._html("This firmware has not been verified for a learned input. Review firmware retests in the Switch library.")}</div>`:''}
      ${inLibrary&&this._firmwareRetest?.device_id===this._deviceId?`<div class="callout"><b>${this._html("Retest the same physical input")}</b><div class="meta">${esc(this._presetTitle(this._firmwareRetest.preset))} · ${esc(this._firmwareRetest.previous_versions.join(', '))} → ${esc(this._firmwareRetest.firmware)} · ${esc(this._firmwareRetest.preset.window_ms)}/${esc(this._firmwareRetest.preset.gap_ms)} ms</div></div>`:''}
      ${presets.length?`<p class="hint">${matchingPreset?this._html(presets.every(r=>r.preset.origin==='manual')?"An untested profile is available. Verify the physical switch after applying it.":"A matching recipe is ready. Choose the correct button or channel; no learning test is required. If it does not work, run guided learning."):advertisedHint||blockedHint}</p>${presets.map(r=>{const state=this._presetSelection(r);return `<div class="row"><div class="grow"><b>${esc(this._presetTitle(r.preset))}</b><div class="meta">${esc(this._presetOrigin(r.preset,r.id))} · ${esc(this._presetGesture(r.preset))}</div><small>${esc(r.preset.window_ms)}/${esc(r.preset.gap_ms)} ms · ${esc((state.sources.length?state.sources:r.sources).map(s=>this._sourceTitle(s)).join(' · '))}</small>${state.blocked&&!inLibrary?`<div class="meta">${this._html("Use guided learning to avoid mixing input transports.")}</div>`:''}</div>${!inLibrary?`<button class="btn primary" data-action="use-switch-preset" data-preset-id="${esc(r.id)}" ${this._learning||this._busy||state.blocked?'disabled':''}>${this._html(r.preset.origin==='manual'?"Link control (untested)":"Link control")}</button>`:r.preset.origin==='learned'&&r.preset.device?.integrations?.includes('tasmota')?`<button class="btn primary" data-action="review-saved-tasmota-recipe" data-preset-id="${esc(r.id)}" ${this._busy||this._learning?'disabled':''}>${this._html("Review linked lights")}</button>`:''}</div>`;}).join('')}`:`<p class="hint">${advertisedHint||blockedHint||this._html(this._deviceInfo?"No reusable recipe matched this device. Learn the physical switch to create one.":"Checking for a reusable switch recipe…")}</p>`}
      ${result?`<div class="callout"><b>${this._html(result.preset?result.converter_review?.decision==='adopted'?"Bundled mapping selected. Existing lights are unchanged.":result.preset.origin==='community'?"Bundled recipe selected. Existing lights are unchanged.":"Recipe learned and stored locally.":result.sources?.length?"Input learned for this device only.":"No reliable input identified.")}</b>${result.preset?`<div>${esc(this._presetTitle(result.preset))} · ${esc(this._presetGesture(result.preset))}</div>`:`<div class="meta">${result.sources?.length?this._html("The physical input can be used here, but the model or endpoint is not reusable."):result.result==='ambiguous'?this._html("More than one input channel was observed. Retry using only one physical button."):this._html("Three isolated presses were not identified. Check the device mode and retry or use basic learning.")}</div>`}${!inLibrary&&result.sources?.length?`<button class="btn primary" data-action="use-guided-result">${this._html("Link learned control")}</button>`:''} ${result.verified_firmware_versions?.length>1?`<div class="meta"><b>${this._html("Verified on firmware: {0}",{0:esc(result.verified_firmware_versions.join(', '))})}</b></div>`:''}<small>${this._html("No light settings were changed during learning.")}</small></div>`:''}
      ${this._deviceInfo?.fingerprint?.integrations?.includes('tasmota')&&!this._learning?(presets.some(r=>r.preset?.origin==='learned')&&this._tasmotaWizardOpen!==this._deviceId&&!this._tasmotaRolloutOrigin?'':`<details class="minor-details"><summary>${this._html("Basic guided learning")}</summary>${this._guidedFlowMarkup()}</details>`):optional?optionalMarkup():this._guidedFlowMarkup()}</div>`;}
  _testMuteMarkup(){return this._learning&&this._inputTestMuted?`<p class="hint"><b>${this._html("Test isolation active — LightLayer ignores this device’s input actions.")}</b> ${this._html("Normal control returns when the test ends, or after 90 seconds. External automations and wired relays may still react.")}</p>`:'';}
  _guidedProgressMarkup(){const p=this._guidedProgress;if(!p)return '';if(this._learnPhase==='single')return p.single_count==null?`<p>${this._html("Identifying the press edge; releases are not presses.")}</p>`:`<p><b>${this._html("Single presses: {0} / 3",{0:p.single_count})}</b></p>`;if(p.single_verified===false)return `<p class="hint">${this._html("Single-press learning was not confirmed. Cancel and restart with three isolated presses.")}</p>`;return `<p><b>${this._html("Double taps: {0} / 2",{0:p.double_count})}</b> · ${this._html("Native: {0} · Software: {1}",{0:p.native_count,1:p.software_count})}</p><p class="hint">${p.double_verified?this._html("Two double taps verified. Wait two seconds and finish."):p.double_count<2?this._html("Repeat until two double taps are detected, or finish to keep single-press support."):this._html("Double evidence is not yet reliable. Retry if necessary.")}</p>`;}
  _guidedStepStatusMarkup(){return `${this._testMuteMarkup()}${this._guidedProgressMarkup()}<div class="meta">${this._html("{0} events in this step",{0:esc(this._phaseCount)})} · ${this._html("Window: {0} ms · Minimum gap: {1} ms",{0:esc(this._learnTiming?.window_ms??650),1:esc(this._learnTiming?.gap_ms??50)})}</div>`;}
  _guidedFlowMarkup(optional=false,inDialog=false){const running=this._learning&&this._guided;return `<div class="card">${inDialog?'':`<h3>${this._html("Guided switch learning")}</h3>`}
    ${!running?`<p class="hint">${this._html("Press the same physical button three times, then double-tap it twice. LightLayer pauses this device’s input actions while testing; external automations and wired relays may still react.")}</p><button class="btn ${optional||this._deviceInfo?.presets?.length?'':'primary'}" data-action="learn-guided" ${this._learning||!this._deviceId?'disabled':''}>${this._html("Start guided learning")}</button>`:`<div class="callout"><b>${this._learnPhase==='single'?this._html("Step 1 of 2 — Single presses"):this._html("Step 2 of 2 — Double taps")}</b>
      <p>${this._learnPhase==='single'?this._html("Press and release ONE button exactly 3 times. Wait at least 2 seconds between presses. After the last press wait 2 seconds, then continue."):this._html("Double-tap the SAME button twice. Press twice quickly within the detection window, wait at least 2 seconds, then repeat. Wait 2 seconds after the last pair, then finish.")}</p>
      <div data-learning-guided-status>${this._guidedStepStatusMarkup()}</div><div class="inline">${this._learnPhase==='single'?'<button class="btn primary" data-action="learn-next">'+this._html("Continue to double taps")+'</button>':'<button class="btn primary" data-action="learn-stop">'+this._html("Finish guided learning")+'</button>'}${inDialog?'':`<button class="btn" data-action="learn-cancel">${this._html("Cancel")}</button>`}</div></div>`}</div>`;}
  _manualDefaults(f={}){return {manufacturer:f.manufacturer||'',model:f.model||'',model_id:f.model_id||'',hardware:f.hardware||'',firmware:f.firmware||'',integrations:(f.integrations||[]).join(', '),kind:'mqtt_device',actions:'',button:'',entity_marker:'',domain:'',edge:'both',gesture:'single',window_ms:650,gap_ms:50};}
  _manualPresetMarkup(){const p=this._manualPreset;if(!p)return '';const locked=p.baseKind==='tasmota_action',freeze=k=>locked&&!['variant_name','window_ms','gap_ms'].includes(k)?'disabled':'';const input=(k,name,type='text')=>`<div class="field"><label>${this._html(name)}</label><input data-manual-preset="${k}" type="${type}" value="${esc(p[k])}" ${freeze(k)}></div>`;const select=(k,name,options)=>`<div class="field"><label>${this._html(name)}</label><select data-manual-preset="${k}" ${freeze(k)}>${options.map(([v,t])=>`<option value="${esc(v)}" ${p[k]===v?'selected':''}>${esc(this._t(t))}</option>`).join('')}</select></div>`;
    return `<div class="card"><h3>${this._html(p.baseId?"Extend profile":"Manual switch recipe")}</h3><p class="hint">${this._html("Manual recipes are untested. Enter exact reported product identity, integration and action names for one physical channel only. They are never presented as learned evidence.")}</p><div class="grid cols2">
      ${p.baseId?input('variant_name','Profile name'):''}
      ${input('manufacturer','Manufacturer')}${input('model','Model')}${input('model_id','Model ID')}${input('hardware','Hardware revision')}${input('firmware','Firmware revision')}${input('integrations','Integrations (comma separated)')}
      ${select('kind','Input transport',[['mqtt_device','MQTT device action'],['z2m_action','Zigbee2MQTT raw action'],['event','HA event entity'],['entity','HA state input'],...(locked?[['tasmota_action','Tasmota dimmer events']]:[])])}${p.kind==='entity'?select('domain','State entity domain',[['binary_sensor','Binary sensor'],['input_boolean','Input boolean']])+select('edge','Press edge',[['both','Both edges'],['on','ON press'],['off','OFF press']]):input('actions','Exact action names (comma separated)')+(p.kind==='event'?input('button','Button discriminator (optional)'):'')}
      ${['entity','event'].includes(p.kind)?input('entity_marker','Device endpoint marker (optional)'):''}
      ${select('gesture','Detection mode',[['single','Single press only'],['native','Double tap (device event)'],['software','Double tap (software)']])}${input('window_ms','Double press window (ms)','number')}${input('gap_ms','Minimum gap (ms)','number')}</div>${p.baseId?`<p class="hint">${this._html(locked?"Tasmota copies can change timing only. Use the Tasmota wizard for physical switch changes.":"Expected device settings must match before this profile can be used. Saving a profile does not change the device.")}</p>${!locked?`<div class="grid cols2">${['operation_mode','detach_relay','external_trigger_mode','switch_type'].map(k=>input('mode_'+k,this._catalogModeLabel(k)+' ('+this._t("comma separated") +')')).join('')}</div>`:''}`:''}<div class="inline"><button class="btn primary" data-action="save-manual-preset">${this._html(p.baseId?"Save extended profile":"Save manual recipe")}</button><button class="btn" data-action="cancel-manual-preset">${this._html("Cancel")}</button></div></div>`;}
  _converterActions(actions,limit=24){
    const values=actions||[];
    return `<div class="converter-actions">${values.slice(0,limit).map(a=>`<code>${esc(a)}</code>`).join('')}${values.length>limit?`<details class="minor-details"><summary>${this._html("{0} more actions",{0:values.length-limit})}</summary><div class="converter-actions">${values.slice(limit).map(a=>`<code>${esc(a)}</code>`).join('')}</div></details>`:''}</div>`;
  }
  _converterFirmwareRules(rules){
    return (rules||[]).map(r=>`<div class="meta">${this._html("From firmware {0}: {1}",{0:esc(r.minimum),1:esc(r.actions_from.filter(a=>!r.actions_before.includes(a)).join(', '))})}</div>`).join('');
  }
  _converterRelayModes(model){
    const modes=model?.relay_modes||[];
    if(!modes.length)return '';
    const labels={detach:"Detached relay",partial:"Partial decoupling",smart_bulb:"Smart bulb mode",scene:"Scene mode — verify relay behavior",procedure:"Decoupling requires additional physical steps"};
    const types=[...new Set(modes.map(m=>m.kind))];
    const conditional=modes.some(m=>m.conditional);
    return `<div class="meta"><b>${types.map(k=>this._html(labels[k]||"Detached relay")).join(' · ')}</b>${conditional?' · '+this._html("Depends on installed device mode or endpoints"):''}</div><details class="minor-details"><summary>${this._html("Relay settings ({0})",{0:modes.length})}</summary>${modes.map(m=>`<div class="meta"><code>${esc(m.property)}</code> · ${esc(m.detached_values.join(' / '))} · ${this._html(labels[m.kind]||"Detached relay")}${m.conditional?' · '+this._html("Conditional"):''}</div>`).join('')}${model.relay_mode_variants&&model.relay_mode_variants<model.variants?`<p class="hint">${this._html("Only some converter variants advertise these modes.")}</p>`:''}</details>`;
  }
  _converterAlias(model){return model?.vendor==='IKEA'?({E2489:'BILRESA – dual button',E2490:'BILRESA – scroll wheel'}[model.model]||''):'';}
  _converterFilterMatch(model,filter){
    const modes=model?.relay_modes||[];
    if(filter==='all')return true;
    if(filter==='remotes')return !!this._converterAlias(model);
    if(filter==='other')return modes.some(m=>['scene','procedure','partial'].includes(m.kind));
    return modes.some(m=>['detach','smart_bulb'].includes(m.kind));
  }
  _converterLibraryMarkup(){
    const data=this._library||{},catalog=data.converter_catalog;
    if(!catalog)return '';
    const filter=this._converterFilter||'relay';
    const query=fold(this._converterQuery||''),matches=x=>this._converterFilterMatch(x,filter)&&fold([x.name,x.vendor,x.model,this._converterAlias(x),x.firmware,...(x.actions||[]),...(x.relay_modes||[]).flatMap(m=>[m.property,...m.detached_values])].filter(Boolean).join(' ')).includes(query);
    const models=(catalog.models||[]).filter(matches);
    const pageSize=20,pages=Math.max(1,Math.ceil(models.length/pageSize)),page=Math.min(this._converterPage||0,pages-1);
    const nav=(scope,index,total)=>total>1?`<div class="inline"><button class="btn" data-action="converter-page" data-scope="${scope}" data-step="-1" ${index===0?'disabled':''}>${this._html("Previous")}</button><span class="meta grow">${this._html("Page {0} of {1}",{0:index+1,1:total})}</span><button class="btn" data-action="converter-page" data-scope="${scope}" data-step="1" ${index+1>=total?'disabled':''}>${this._html("Next")}</button></div>`:'';
    const rules=catalog.firmware_rules||[];
    return `<div class="card converter-library"><h2>${this._html("Zigbee2MQTT converter library")}</h2><p class="hint">${this._html("Converter capabilities are advertised, not physically verified. Installed device definitions take precedence over the bundled model list.")}</p><div class="inline"><div class="field grow"><label for="converter-filter">${this._html("Switch capability")}</label><select id="converter-filter">${[['relay',"Detached relay / smart bulb"],['other',"Scene or partial decoupling"],['remotes',"IKEA BILRESA"],['all',"All converter switches"]].map(([v,label])=>`<option value="${v}" ${filter===v?'selected':''}>${this._html(label)}</option>`).join('')}</select></div><div class="field grow"><label for="converter-search">${this._html("Search")}</label><input id="converter-search" type="search" value="${esc(this._converterQuery||'')}" placeholder="${this._html("Search manufacturer, model or action…")}"></div></div><details id="bundled-converter-models" class="minor-details" open><summary>${this._html("Bundled converter models ({0})",{0:models.length})}</summary>${catalog.available===false?`<p class="hint">${this._html("Bundled converter catalog unavailable.")}</p>`:`<p class="meta">${esc(catalog.converter_version)} · <a href="https://github.com/Koenkk/zigbee-herdsman-converters" target="_blank" rel="noopener noreferrer">zigbee-herdsman-converters</a></p>${models.slice(page*pageSize,(page+1)*pageSize).map(m=>`<div class="row"><div class="grow"><b>${esc(m.vendor)} · ${esc(m.model)}${this._converterAlias(m)?" · "+esc(this._converterAlias(m)):""}</b><div class="meta">${this._html("Possible model actions — firmware and mode may differ")}</div>${this._converterRelayModes(m)}${m.actions?.length?this._converterActions(m.actions,12):`<div class="meta">${this._html("No action enum — use guided learning to verify inputs.")}</div>`}${this._converterFirmwareRules(rules.filter(r=>r.vendor===m.vendor&&r.model===m.model))}</div></div>`).join('')||'<p class="hint">'+this._html("No matching converter models.")+'</p>'}${nav('models',page,pages)}`}</details></div>`;
  }
  _advertisedSelection(recipe,d=this._draft,info=this._deviceInfo,comparison=false){
    if(!recipe||!d||!info||(!comparison&&info.id!==this._deviceId))return {sources:[],blocked:true};
    const raw=!!info.mqtt_topic&&(d.sources||[]).some(s=>s.kind==='z2m_action'&&s.topic===info.mqtt_topic);
    const mqtt=(d.sources||[]).some(s=>s.kind==='mqtt_device'&&s.device_id===info.id);
    // Keep an existing transport. Never subscribe the same physical device twice.
    let sources=recipe.sources||[];
    if(raw&&!mqtt)sources=recipe.actions.map(a=>({kind:'z2m_action',topic:info.mqtt_topic,subtype:a}));
    if(!comparison&&!raw&&!mqtt&&info.mqtt_topic&&info.converter_device?.action_enum&&sources.length&&sources.every(s=>s.kind==='mqtt_device')&&!info.aqara_t2&&!this._zones.some(z=>(z.sources||[]).some(s=>s.device_id===info.id||s.kind==='z2m_action'&&s.topic===info.mqtt_topic))){
      const rawPrimary=recipe.actions.map(subtype=>({kind:'z2m_action',topic:info.mqtt_topic,subtype})),allRaw=this._knownControlBindings(rawPrimary,info,[]);
      if(allRaw.some(s=>!(info.sources||[]).some(x=>x.kind==='mqtt_device'&&x.device_id===info.id&&x.subtype===s.subtype)))sources=rawPrimary;
    }
    const blocked=(raw&&mqtt)||(mqtt&&sources.some(s=>s.kind!=='mqtt_device'))||(d.sources||[]).some(s=>['entity','event'].includes(s.kind)&&(s.device_id===info.id||this._entityMeta?.[s.entity_id]?.device_id===info.id||(info.relays||[]).includes(s.entity_id)||(info.sources||[]).some(x=>x.entity_id&&x.entity_id===s.entity_id)));
    const existing=new Map((d.sources||[]).map(s=>[this._sourceId(s),s]));
    const linked=sources.length&&sources.every(s=>existing.has(this._sourceId(s)));
    const full=linked&&sources.every(s=>recipe.gesture==='single'||existing.get(this._sourceId(s))?.preferred_double===recipe.gesture);
    return {sources,blocked,full};
  }
  _aqaraT2Choice(info){const settings=info?.aqara_t2?.settings;return this._aqaraChoice&&this._aqaraChoice.id===info?.id?this._aqaraChoice.type: ['momentary','toggle'].includes(settings?.switch_type)?settings.switch_type:'';}
  _aqaraT2Ready(info,recipe){
    const settings=info?.aqara_t2?.settings,action=recipe?.actions?.length===1?recipe.actions[0]:'';
    const channel=action==='single_l1'?'l1':action==='single_l2'?'l2':'';
    return !!(settings&&channel&&settings.mode==='power'&&settings['operation_mode_'+channel]==='decoupled'&&['momentary','toggle'].includes(settings.switch_type)&&settings.switch_type===this._aqaraT2Choice(info));
  }
  _aqaraChannelRecipe(info,channel){return (info?.advertised_recipes||[]).find(r=>r.actions?.length===1&&r.actions[0]==='single_'+channel);}
  _aqaraMqttOwner(info,s){return (s.kind==='mqtt_device'&&s.device_id===info.id)||(s.kind==='z2m_action'&&!!info.mqtt_topic&&s.topic===info.mqtt_topic);}
  _aqaraInputMapping(info,channel,z){
    const recipe=this._aqaraChannelRecipe(info,channel),state=this._advertisedSelection(recipe,z,info,true);
    const existing=(z?.sources||[]).filter(s=>this._aqaraMqttOwner(info,s)&&String(s.subtype||'').endsWith('_'+channel));
    const local=existing.some(s=>s.subtype!=='single_'+channel||['native','software'].includes(s.preferred_double));
    // Missing preferred_double is the default single-press mapping. A single
    // advertised input is a minimum capability, not a downgrade of local gestures.
    return {status:!recipe||state.blocked||!state.sources?.length?'review':state.full?'same':existing.length?'update':'new',local,action:recipe?.actions[0]||''};
  }
  _aqaraMappingMarkup(mapping){
    const label=({same:"No change",saved:"Saved settings match",new:"New",update:"Update",review:"Review"})[mapping.status];
    return `<div class="meta"><b>${this._html("Light input mapping: {0}",{0:this._html(label)})}</b></div>${['new','update'].includes(mapping.status)&&mapping.action?`<div class="meta">${this._html("Add input: {0}",{0:esc(mapping.action)})}</div>`:''}${mapping.local?`<div class="meta">${this._html("Local gestures retained")}</div>`:''}`;
  }
  _aqaraChannelUsage(info,channel){
    if(!info?.id||!['l1','l2'].includes(channel))return [];
    const relays=new Set(info.relays||[]),entities=new Set((info.sources||[]).map(s=>s.entity_id).filter(Boolean));
    const marker=id=>['l1','l2'].includes(info.entity_markers?.[id])?info.entity_markers[id]:'';
    const rows=[];
    for(const z of this._zones){
      let linked=false,related=false,review=false,unknown=false,output=false;
      for(const src of z.sources||[]){
        if(this._aqaraMqttOwner(info,src)){
          const c=String(src.subtype||'').match(/(?:^|_)(l[12])$/)?.[1];
          if(src.subtype==='single_'+channel)linked=true;
          else if(c===channel)related=true;
          else if(!c)unknown=true;
        }else if(['entity','event'].includes(src.kind)&&(relays.has(src.entity_id)||entities.has(src.entity_id)||this._entityMeta?.[src.entity_id]?.device_id===info.id||src.device_id===info.id)){
          const c=marker(src.entity_id);if(c===channel)review=true;else if(!c)unknown=true;
        }
      }
      for(const id of [...(z.relay_outputs||[]),...(z.lights||[])]){
        if(!relays.has(id))continue;
        const c=marker(id);if(c===channel)output=true;else if(!c)unknown=true;
      }
      const mapping=this._aqaraInputMapping(info,channel,z);
      const status=(linked||related)?(mapping.status==='same'?'linked':mapping.status==='update'&&!unknown?'update':'review'):review?'review':unknown?'unknown':output?(z.sources?.length?'power_only':mapping.status==='new'?'output':'review'):'';
      if(status)rows.push({zone:z,status,mapping:['unknown','review'].includes(status)?{...mapping,status:'review'}:mapping});
    }
    // A real physical input assignment takes precedence over relay ownership.
    // In detached mode a relay output can intentionally serve a different light.
    const inputs=rows.filter(r=>['linked','update','review'].includes(r.status));
    return inputs.length?inputs:rows;
  }
  _aqaraChannelTargets(info,channel,ready,disabled){
    const rows=this._aqaraChannelUsage(info,channel);
    if(rows.length){
      return rows.map(({zone:z,status,mapping})=>`<div class="row"><div class="grow"><b>${esc(z.name||z.key)}</b><div class="meta">${this._html(({linked:"Already linked",update:"Existing channel assignment",review:"Review existing input",output:"Relay output assigned",power_only:"Power supply only",unknown:"Channel not identified"})[status])}</div>${status==='power_only'?'':this._aqaraMappingMarkup(mapping)}</div>${ready&&(status==='update'||status==='output'&&rows.length===1)?`<button class="btn primary" data-action="aqara-t2-use" data-channel="${channel}" data-zone-key="${esc(z.key)}" ${disabled}>${this._html(status==='update'?"Review & apply mapping":"Apply mapping")}</button>`:`<button class="btn" data-zone="${esc(z.key)}" ${disabled}>${this._html("Open light")}</button>`}</div>`).join('');
    }
    if(!ready)return '';
    const targets=this._aqaraTargets?.id===info.id?this._aqaraTargets:{};
    return `<div class="row"><select id="aqara-t2-light-${channel}" class="grow" ${disabled}><option value="">${this._html("Select a light")}</option>${this._zones.map(z=>`<option value="${esc(z.key)}" ${targets[channel]===z.key?'selected':''}>${esc(z.name||z.key)}</option>`).join('')}</select><button class="btn primary" data-action="aqara-t2-use" data-channel="${channel}" ${disabled||!this._zones.length?'disabled':''}>${this._html("Use on light")}</button></div>`;
  }
  _aqaraT2Markup(info){
    if(!info.aqara_t2||this._mode==='switch-library'&&info.id===this._inventoryReviewDevice&&this._powerOnlyDevice(info))return '';
    const settings=info.aqara_t2.settings,disabled=this._busy||this._learning?'disabled':'';
    if(!settings)return `<div class="callout"><b>${this._html("Aqara T2 switch setup")}</b><p>${this._html("Could not read the supported Aqara T2 settings from Zigbee2MQTT.")}</p><button class="btn" data-action="scan-device" ${disabled}>${this._html("Inspect")}</button></div>`;
    if(settings.mode!=='power')return `<div class="callout"><b>${this._html("Manual configuration required")}</b><p>${this._html("The Aqara T2 is not in power mode. LightLayer will not change its output mode.")}</p><div class="meta">mode: ${esc(settings.mode)}</div></div>`;
    const choice=this._aqaraT2Choice(info),inZone=this._mode==='zone',typeLabel=v=>this._t(v==='momentary'?"Momentary push-button (springs back)":v==='toggle'?"Latching switch (stays in position)":v||"Unknown");
    return `<div class="card"><h3>${this._html("Aqara T2 switch setup")}</h3>
      <p class="hint">${this._html("The converter advertises independent single presses for L1 and L2. Double press and hold are not verified.")}</p>
      <div class="field"><label for="aqara-t2-type">${this._html("Physical switch")}</label><select id="aqara-t2-type" ${disabled}><option value="">${this._html("Select the physical switch type")}</option>${['momentary','toggle'].map(v=>`<option value="${v}" ${choice===v?'selected':''}>${esc(typeLabel(v))}</option>`).join('')}</select><small>${this._html("Switch type is shared by both channels. Change it only if both physical controls are compatible.")}</small></div>
      ${['l1','l2'].map(channel=>{const key='operation_mode_'+channel,recipe=this._aqaraChannelRecipe(info,channel),ready=this._aqaraT2Ready(info,recipe),mapping=inZone?this._aqaraInputMapping(info,channel,this._draft):null,settingsMatch=!!choice&&settings[key]==='decoupled'&&settings.switch_type===choice,changed=!!choice&&!settingsMatch,reviewing=this._inventoryReviewDevice===info.id,identity=this._inventoryAqaraHardwareIdentity(info,channel,choice);
        if(reviewing&&changed&&this._inventoryDeclined(identity))return `<details class="minor-details"><summary>${esc(channel.toUpperCase())} · ${this._html("Kept current configuration")}</summary><button class="btn" data-action="reopen-inventory-hardware" data-field="aqara_${channel}" ${disabled}>${this._html("Review again")}</button></details>`;
        return `<div class="callout"><div class="row"><b class="grow">${esc(channel.toUpperCase())} · single_${channel}</b><span class="tag">${this._html("Device settings: {0}",{0:this._html(settingsMatch?"No change":changed?"Update":"Review")})}</span></div>
          <div class="row"><span class="grow">${this._html("Operation mode")}</span><b>${esc(settings[key])}${settings[key]!=='decoupled'?' → decoupled':''}</b></div>
          <div class="row"><span class="grow">${this._html("Physical switch")}</span><b>${esc(typeLabel(settings.switch_type))}${choice&&choice!==settings.switch_type?' → '+esc(typeLabel(choice)):''}</b></div>
          ${inZone?this._aqaraMappingMarkup(mapping):this._inventoryReviewDevice===info.id?'':this._aqaraChannelTargets(info,channel,ready,disabled)}
          ${ready?(inZone&&['new','update'].includes(mapping.status)?`<button class="btn primary" data-action="use-advertised-recipe" data-recipe-id="${esc(recipe.id)}" ${disabled}>${this._html(mapping.status==='update'?"Review & apply mapping":"Apply mapping")}</button>`:''):changed?`<button class="btn primary" data-action="aqara-t2-apply" data-channel="${channel}" ${disabled||!recipe?'disabled':''}>${this._html("Apply reviewed settings")}</button>${reviewing?`<button class="btn" data-action="decline-inventory-hardware" data-field="aqara_${channel}" ${disabled}>${this._html("Keep current")}</button>`:''}`:''}
          </div>`;}).join('')}
      <p class="hint">${this._html("Only the chosen relay input is detached. Relay power, output mode and interlock are not changed. Test the physical switch after linking.")}</p></div>`;
  }
  async _applyAqaraT2(channel){
    const info=this._deviceInfo,type=this._aqaraT2Choice(info),expected=info?.aqara_t2?.settings;
    if(this._learning||this._busy||info?.id!==this._deviceId||!expected||!['l1','l2'].includes(channel)||!['momentary','toggle'].includes(type)||expected.mode!=='power')return;
    if(!window.confirm(this._t("Apply the reviewed Aqara T2 settings? Switch type applies to both channels. Detaching an input may stop its direct relay control until LightLayer is configured.")))return;
    const id=info.id;this._busy=true;this._error='';this._render();
    try{const result=await this._ws('aqara_t2_apply',{device_id:id,channel,switch_type:type,expected,confirmed:true});
      if(this._deviceId!==id)return;info.aqara_t2={settings:result.settings,error:null};
      this._message=this._t("Aqara T2 settings applied and read back. Test the physical input after linking.");
    }catch(e){if(this._deviceId===id){info.aqara_t2={settings:null,error:String(e.message||e)};this._error=String(e.message||e);}}
    finally{this._busy=false;this._render();}
  }
  _converterDeviceMarkup(includeAqara=true,includeMappings=true){
    const info=this._deviceInfo;if(!info||info.id!==this._deviceId)return '';
    const local=info.converter_device,model=info.converter_model;
    if(!local&&!model)return '';
    const inZone=this._mode==='zone',recipes=info.advertised_recipes||[];
    // Model-only data can be browsed, never converted into a device input.
    return `<div class="card" id="converter-device"><h3>${this._html("Converter capabilities")}</h3>${local?`<b>${esc(local.vendor)} · ${esc(local.model)} ${local.firmware?' · '+esc(local.firmware):''}</b><div class="meta">${this._html("Advertised by installed converter")} · ${this._html("Not physically verified")}</div>${this._converterRelayModes(local)}${!local.relay_modes?.length&&model?.relay_modes?.length?`<div class="meta">${this._html("No relay separation setting declared by this installed converter.")}</div>`: ''}
${local.action_enum?this._converterActions(local.actions):`<p class="hint">${this._html("The installed converter does not declare an action enum.")}</p>`}`:''}${model?`<details class="minor-details"><summary>${this._html("Bundled model capabilities")}</summary><div class="meta">${esc(model.converter_version)} · ${this._html("Possible model actions — firmware and mode may differ")}</div>${this._converterRelayModes(model)}${this._converterActions(model.actions)}${this._converterFirmwareRules(model.firmware_rules)}</details>`:''}${includeAqara?this._aqaraT2Markup(info):''}${includeMappings&&local&&recipes.length&&inZone&&!info.aqara_t2?`<p class="hint">${this._html("Link the physical button or channel once. Available events are selectable in behaviors. Advertised events are not physically verified.")}</p>${recipes.map(r=>{const state=this._advertisedSelection(r);return `<div class="row"><div class="grow"><b>${esc(this._inputGroupTitle({key:this._inputGroupKey(state.sources[0]||r.sources[0]),items:[{source:state.sources[0]||r.sources[0]}]}))}</b><div class="meta">${esc([...new Set([...(state.sources.length?state.sources:r.sources),...(!state.blocked?this._knownControlBindings(state.sources,info):[])].map(s=>this._gestureTitle(({double:'double_native'})[this._gestureIntent(s)]||this._gestureIntent(s))))].join(' · '))}</div>${state.blocked?`<div class="meta">${this._html("Use guided learning to avoid mixing input transports.")}</div>`:''}</div><button class="btn" data-action="use-advertised-recipe" data-recipe-id="${esc(r.id)}" ${state.blocked||state.full||this._learning||this._busy?'disabled':''}>${this._html(state.full?"Already linked":"Link control")}</button></div>`;}).join('')}`:''}</div>`;
  }
  _libraryLabel(p){return [p.device.manufacturer,p.device.model,p.device.model_id,p.device.hardware,p.device.firmware,...(p.device.integrations||[])].filter(Boolean).join(' · ');}
  _duplicateMatchMarkup(matches,showIgnored=false){
    const rows=(matches||[]).filter(m=>!!m.ignored===showIgnored);
    if(!rows.length)return '';
    const used=m=>this._entries.some(e=>(e.managed_lights||[]).some(z=>(z.recipe_links||[]).some(l=>l.preset_id===m.local_id)));
    const apply=m=>this._installedDevices().flatMap(info=>this._inventoryMappings(info).filter(row=>this._matchingRecipePlan(info,row,(info.library_presets||info.presets||[]).find(p=>p.id===m.official_id))).map(row=>`<div class="row"><span class="grow">${esc(row.zone.name)}</span><button class="btn primary" data-action="link-matching-recipe" data-device-id="${esc(info.id)}" data-zone-key="${esc(row.zone.key)}" data-group="${esc(row.group)}" data-preset-id="${esc(m.official_id)}" ${this._busy||this._learning?'disabled':''}>${this._html("Apply bundled recipe")}</button></div>`)).join('');
    const btn=(m,decision,label,primary=false)=>`<button class="btn ${primary?'primary':''}" data-action="resolve-recipe-duplicate" data-match-id="${esc(m.id)}" data-decision="${decision}" ${this._busy||this._learning?'disabled':''}>${this._html(label)}</button>`;
    return `<div class="card duplicate-recipes"><h3>${this._html(showIgnored?"Kept local recipes":"Identical bundled recipe available")}</h3>${!showIgnored?`<p class="hint">${this._html("The full mapping, firmware, input mode and timing match. Choose which recipe to keep. Existing lights and automations will not change.")}</p>`:''}${rows.map(m=>`<div class="row"><div class="grow"><b>${esc(this._libraryLabel(m.local))}</b><div class="meta">${esc(this._presetTitle(m.local))} · ${esc(this._presetGesture(m.local))} · ${esc(m.local.window_ms)}/${esc(m.local.gap_ms)} ms</div><div class="meta">${this._html("No configuration difference")}</div></div><div class="inline">${showIgnored?btn(m,'reopen',"Review again"):(used(m)||apply(m)?'':btn(m,'use_official',"Use bundled recipe",true))+btn(m,'keep_local',"Keep my recipe")}</div></div>${showIgnored?'':apply(m)}`).join('')}</div>`;
  }
  _converterReviewFor(id){
    if(!id)return null;
    const catalog=['switch-library','device-library'].includes(this._mode);
    const rows=catalog?(this._library?.converter_reviews||[]):(this._deviceInfo?.converter_reviews||[]);
    const guided=this._guidedResult?.converter_review;
    return !catalog&&guided?.preset_id===id?guided:rows.find(r=>r.preset_id===id);
  }
  _libraryRecipe(p,id=p.id){
    const r=this._converterReviewFor(id);
    return p.origin==='community'||(!p.variant&&r?.decision==='adopted'&&!r.stale&&r.status==='covered');
  }
  _converterStatus(r){
    if(r.stale)return this._t("Bundled coverage changed — retained local mapping");
    if(r.decision==='adopted')return this._t("Library mapping · verified locally");
    if(r.decision==='kept')return this._t("Local mapping retained");
    return this._t(({covered:"All learned actions covered",partial:"Some learned actions are not covered",unknown_firmware:"Firmware compatibility unknown",ambiguous:"Converter model or firmware is ambiguous",no_model:"No matching bundled converter",unavailable:"Bundled converter catalog unavailable",not_applicable:"Not a Zigbee2MQTT mapping"})[r.status]||"Bundled converter catalog unavailable");
  }
  _converterReviewMarkup(rows){
    rows=rows.filter(r=>r.status!=='not_applicable'&&(r.decision!=='adopted'||r.stale));
    if(!rows.length)return '';
    const button=(r,decision,label,primary=false)=>`<button class="btn ${primary?'primary':''}" data-action="resolve-converter-mapping" data-match-id="${esc(r.id)}" data-decision="${decision}" ${this._busy||this._learning?'disabled':''}>${this._html(label)}</button>`;
    return `<div class="card converter-reviews"><h3>${this._html("Converter mapping review")}</h3><p class="hint">${this._html("Use the bundled action mapping with your original firmware, mode and timing. Existing lights and automations will not change. Converter declarations are not new physical tests.")}</p>${rows.map(r=>`<div class="row"><div class="grow"><b>${esc(this._libraryLabel(r.preset))}</b><div class="meta">${esc(this._converterStatus(r))} · ${esc(r.preset.actions.join(' / '))}${r.preset.gesture==='software'?' · '+esc(r.preset.window_ms)+'/'+esc(r.preset.gap_ms)+' ms':''}</div>${Object.keys(r.preset.modes||{}).length?`<div class="meta">${esc(Object.entries(r.preset.modes).map(([k,v])=>k+": "+v.join(", ")).join(" · "))}</div>`:''}${r.model?`<div class="meta">${esc(r.model.vendor)} · ${esc(r.model.model)} · ${esc(r.model.converter_version)}</div>`:''}${r.missing_actions?.length?`<div class="meta">${this._html("Missing actions: {0}",{0:esc(r.missing_actions.join(', '))})}</div>`:''}${r.status==='covered'?`<div class="meta">${this._html("No configuration difference")}</div>`:''}</div><div class="inline">${r.stale||r.decision?button(r,'reopen',"Review again"):r.status==='covered'?button(r,'use_bundled',"Use library mapping",true)+button(r,'keep_local',"Keep my recipe"):''}</div></div>`).join('')}</div>`;
  }
  async _resolveConverterMapping(matchId,decision){
    if(this._busy||this._learning||!['zone','switch-library'].includes(this._mode))return;
    const rows=[...(this._mode==='switch-library'?this._library?.converter_reviews||[]:this._deviceInfo?.converter_reviews||[]),...(this._guidedResult?.converter_review?[this._guidedResult.converter_review]:[])];
    const r=rows.find(x=>x.id===matchId);
    if(!r||!['use_bundled','keep_local','reopen'].includes(decision)||(decision!=='reopen'&&r.status!=='covered'))return;
    if(decision==='use_bundled'&&!window.confirm(this._t("Use the bundled mapping with your learned settings? Your local recipe is retained as a fallback and existing light behavior is unchanged.")))return;
    this._busy=true;this._error='';this._render();
    try{
      const result=await this._ws('converter_mapping_resolve',{match_id:matchId,decision});
      if(!result||result.decision!==decision||result.preset_id!==r.preset_id)throw Error(this._t("Recipe match has changed. Refresh the library and review again."));
      if(this._guidedResult?.converter_review?.id===matchId){this._guidedResult.converter_review={...r,decision:decision==='use_bundled'?'adopted':decision==='keep_local'?'kept':null,stale:false};}
      if(this._mode==='switch-library'){if(this._catalogModel&&this._switchLibraryTab==='local'&&decision==='use_bundled')this._switchLibraryTab='catalog';await this._loadSwitchLibrary();}
      else this._refreshRecipeAvailability();
      if(this._deviceId)await this._scan();
      this._message=this._t(decision==='use_bundled'?"Bundled mapping selected. Existing lights are unchanged.":decision==='keep_local'?"Local mapping retained.":"Converter mapping review reopened.");
    }catch(e){this._error=String(e.message||e);}
    finally{this._busy=false;this._render();}
  }
  _converterRecipeHint(p){
    const row=this._converterReviewFor(p.id);
    if(row)return `<div class="meta">${esc(row.decision==='adopted'&&!row.stale?this._t("Local settings preserved"):this._converterStatus(row))}</div>`;
    if(p.origin!=='learned'||!['mqtt_device','z2m_action'].includes(p.kind)||!p.actions?.length)return '';
    const models=this._library?.converter_catalog?.models||[],d=p.device;
    const matches=models.filter(m=>fold(m.vendor)===fold(d.manufacturer)&&[d.model,d.model_id].some(n=>n&&fold(n)===fold(m.model)));
    if(matches.length!==1||!p.actions.every(a=>matches[0].actions?.includes(a)))return '';
    return `<div class="meta">${this._html("Bundled converter lists these actions; full recipe and firmware compatibility are not verified.")}</div>`;
  }
  _firmwareRetestsMarkup(rows){
    if(!rows?.length)return '';
    return `<div class="card"><h3>${this._html("Firmware retests")}</h3><p class="hint">${this._html("The reported firmware has not been learned for these inputs. Test the same physical button again. Identical results verify both firmware versions; different results are retained separately.")}</p>${rows.map(r=>`<div class="row"><div class="grow"><b>${esc(r.name)}</b><div class="meta">${esc(r.previous_versions.join(', '))} → ${esc(r.firmware)} · ${esc(this._presetTitle(r.preset))}</div>${r.mode_changed?`<div class="meta">${this._html("Input mode differs from the previous test.")}</div>`:''}</div><button class="btn primary" data-action="firmware-retest-device" data-device-id="${esc(r.device_id)}" data-preset-id="${esc(r.preset_id)}" ${this._busy||this._learning?'disabled':''}>${this._html("Retest")}</button></div>`).join('')}</div>`;
  }
  _installedDevices(){
    const inventory=this._library?.installed_switches,entries=inventory?.devices;
    if(!Array.isArray(entries))return [];
    // Old responses could include every HA switch entity. Only a scoped
    // response or a confirmed existing light association belongs here.
    const used=inventory.scope==='lightlayer'?entries:entries.filter(d=>this._inventoryMappings(d).length);
    return used.map(d=>this._deviceInfo?.id===d.id&&this._switchLibraryTab==='learn'?{...d,...this._deviceInfo}:d);
  }
  _inventoryOwns(info,source){
    if(source.kind==='z2m_action')return !!info.mqtt_topic&&source.topic===info.mqtt_topic;
    if(source.device_id===info.id)return true;
    const entity=source.entity_id;
    return !!entity&&(this._entityMeta?.[entity]?.device_id===info.id||(info.sources||[]).some(s=>s.entity_id===entity)||(info.relays||[]).includes(entity));
  }
  _reviewJson(value){
    const sort=v=>Array.isArray(v)?v.map(sort):v&&typeof v==='object'?Object.fromEntries(Object.keys(v).sort().map(k=>[k,sort(v[k])])):v;
    return JSON.stringify(sort(value));
  }
  _inventoryReviewIdentity(info,row){
    const candidate=row.candidate,zone=row.zone,related=(zone.sources||[]).filter(s=>this._inventoryOwns(info,s));
    const relatedIds=new Set(related.map(s=>this._sourceId(s)));
    const settings=info.aqara_t2?.settings||info.aqara_reported_settings||null;
    const key=this._reviewJson([this._entryId,info.id,zone.key,row.group,'mapping']);
    const signature=this._reviewJson({v:1,fingerprint:info.fingerprint||{},settings:info.settings||{},
      aqara:settings?['mode','switch_type','operation_mode_l1','operation_mode_l2'].map(k=>settings[k]||''):null,
      relay:(info.relay_settings||[]).map(r=>[r.property,r.actual,r.expected]),
      converter:info.converter_device?{model:info.converter_device.model,firmware:info.converter_device.firmware,actions:[...(info.converter_device.actions||[])].sort()}:null,
      sources:related,outputs:row.outputs||[],rules:(zone.rules||[]).filter(r=>relatedIds.has(r.trigger?.source)||relatedIds.has(r.action?.release_source)).map(r=>[r.id,r.name,r.enabled,r.trigger,...(relatedIds.has(r.action?.release_source)?[r.action.release_source]:[])]),
      shared:(this._entry?.shared_behaviors||[]).filter(r=>relatedIds.has(r.trigger?.source)||relatedIds.has(r.action?.release_source)).map(r=>[r.id,r.trigger,r.enabled,...(relatedIds.has(r.action?.release_source)?[r.action.release_source]:[])]),
      timing:[zone.entity_behavior,zone.double_press_window_ms,zone.double_press_debounce_ms],
      recipe:candidate?{id:candidate.r.id,type:candidate.type,revision:candidate.r.revision||'',gesture:candidate.gesture,sources:candidate.state.sources,alternatives:candidate.alternatives||[],...(candidate.state.migration?{migration:candidate.state.migration}:{})}:null,
      reason:row.reason||''});
    return {key,signature};
  }
  _inventoryDeclined(identity){return !!identity&&this._library?.inventory_declined?.[identity.key]===identity.signature;}
  _inventoryTransportMigration(info,zone,recipe,state){
    // HA device triggers may not be discovered until the gesture is observed.
    // Replace an exact single-channel association, never add a second transport.
    const topic=info.mqtt_topic,profile=info.converter_device,sources=state.sources||[],related=(zone.sources||[]).filter(s=>this._inventoryOwns(info,s));
    if(!state.blocked||!topic||!profile?.action_enum||!sources.length||!sources.every(s=>s.kind==='z2m_action'&&s.topic===topic&&profile.actions?.includes(s.subtype)))return null;
    const existing=related.filter(s=>s.kind==='mqtt_device'&&s.device_id===info.id),matched=existing.filter(s=>sources.some(x=>x.subtype===s.subtype));
    if(!matched.length)return null;
    const groups=[...new Set(matched.map(s=>this._inputGroupKey(s)))];
    // SONOFF exposes several HA configuration switches in addition to
    // its one physical relay; those entities must not count as channels.
    const singleChannel=info.channel_count===1||profile.vendor==='SONOFF'&&profile.model==='ZBMINIR2';
    const complete=singleChannel&&groups.length===1&&existing.length===related.length&&existing.length===matched.length&&new Set(existing.map(s=>s.subtype)).size===existing.length&&
      new Set(sources.map(s=>this._inputGroupKey(s))).size===1&&
      !(recipe.gesture==='single'&&existing.some(s=>['native','software'].includes(s.preferred_double)))&&zone.entity_behavior!=='follow';
    return {groups,group:complete?groups[0]:'',allowed:complete};
  }
  _inventoryMappings(info,presetId=''){
    const choices=[...(presetId?(info.library_presets||info.presets||[]).filter(r=>r.id===presetId):(info.presets||[])).map(r=>({type:'preset',r,priority:({learned:0,community:1,manual:2})[r.preset?.origin]??2,gesture:r.preset?.gesture})),
      ...(presetId?[]:info.advertised_recipes||[]).map(r=>({type:'advertised',r,priority:3,gesture:r.gesture}))];
    const rows=[],allLinked=this._zones.flatMap(z=>(z.sources||[]).filter(src=>this._inventoryOwns(info,src)));
    const aqara=info.converter_device?.model==='LLKZMK12LM';
    for(const z of this._zones){
      const linked=(z.sources||[]).filter(src=>this._inventoryOwns(info,src)),outputs=[...(z.relay_outputs||[]),...(z.lights||[])].filter(id=>(info.relays||[]).includes(id));
      if(!linked.length&&!outputs.length)continue;
      const options=choices.map(c=>{let state=c.type==='preset'?this._presetSelection(c.r,z,info,true):this._advertisedSelection(c.r,z,info,true);
        const migration=c.type==='advertised'?this._inventoryTransportMigration(info,z,c.r,state):null;
        const groups=new Set((state.sources.length?state.sources:c.r.sources||[]).map(x=>this._inputGroupKey(x)));
        if(migration){for(const group of migration.groups)groups.add(group);if(migration.allowed)state={...state,blocked:false,migration:migration.group};}
        return {...c,state,groups};});
      const groups=new Map();
      for(const src of linked){const key=this._inputGroupKey(src);if(!groups.has(key))groups.set(key,[]);groups.get(key).push(src);}
      const evaluate=(c,existing)=>{
        const ids=new Map(existing.map(src=>[this._sourceId(src),src]));
        const missing=c.state.sources.filter(src=>!ids.has(this._sourceId(src)));
        const modeChange=existing.some(src=>['native','software','single'].includes(src.preferred_double)&&['native','software'].includes(c.gesture)&&src.preferred_double!==c.gesture);
        const edgeChange=c.state.sources.some(src=>src.kind==='entity'&&src.press_edge&&ids.has(this._sourceId(src))&&ids.get(this._sourceId(src)).press_edge!==src.press_edge);
        const status=c.state.blocked||!c.state.sources.length||modeChange||edgeChange?'review':missing.length?(existing.length?'update':'new'):'same';
        return {...c,status,missing:missing.map(src=>src.subtype||src.event_type||src.entity_id),reason:c.state.blocked?'transport':!c.state.sources.length?'unavailable':''};
      };
      const choose=(candidates,existing)=>{
        if(!candidates.length)return null;
        const ranked=candidates.map(c=>evaluate(c,existing)).sort((a,b)=>a.priority-b.priority);
        const usable=ranked.filter(c=>!c.reason),pool=usable.length?usable:ranked;
        const best=pool.filter(c=>c.priority===pool[0].priority),same=best.find(c=>c.status==='same');if(same)return same;
        const safe=best.filter(c=>!c.reason);
        if(safe.length===1)return safe[0];
        return {...best[0],status:'review',reason:safe.length>1?'multiple':best[0].reason||'unavailable',alternatives:best.map(c=>[c.r.id,c.r.revision||'',c.gesture])};
      };
      if(groups.size){
        for(const [group,existing] of groups){
          const selected=choose(options.filter(c=>c.groups.has(group)),existing);
          const endpoint=(info.matter_profile?.endpoints||[]).find(e=>e.role&&existing.some(src=>src.entity_id===e.entity_id&&src.remote_role===e.role));
          rows.push({zone:z,group,status:selected?.status||(endpoint?'same':'review'),candidate:selected||null,existing,outputs,reason:selected?.reason||(!selected&&!endpoint?'unmatched':''),
            label:existing.map(src=>src.subtype||src.remote_role||src.event_type||this._entityName(src.entity_id)).join(' / ')});
        }
      } else {
        const channel=outputs.length===1?info.entity_markers?.[outputs[0]]:'';
        const applicable=['l1','l2'].includes(channel)?options.filter(c=>c.r.actions?.includes('single_'+channel)||c.r.preset?.actions?.includes('single_'+channel)):options;
        const selected=choose(applicable,[]);
        const ambiguous=((info.channel_count>1||aqara)&&!['l1','l2'].includes(channel))||outputs.length!==1;
        // A detached relay output does not imply a new input binding. If this
        // physical channel is already mapped to any light, retain output-only.
        const mappedElsewhere=selected?allLinked.some(src=>selected.groups.has(this._inputGroupKey(src))):false;
        const aqaraAssigned=aqara&&['l1','l2'].includes(channel)&&this._aqaraChannelUsage(info,channel).some(r=>r.zone.key!==z.key&&['linked','update','review'].includes(r.status));
        const powerOnly=!!z.sources?.length;
        const outputOnly=powerOnly||mappedElsewhere||aqaraAssigned||(ambiguous&&allLinked.length>0);
        rows.push({zone:z,group:'output',status:outputOnly?'output':ambiguous?'review':selected?.status||'review',candidate:outputOnly||ambiguous?null:selected,existing:[],outputs,
          reason:outputOnly?'output':ambiguous?'channel':selected?.reason||(!selected?'unmatched':''),powerOnly,label:this._t(powerOnly?"Power supply only":"Relay output assigned")});
      }
    }
    return rows.map(row=>{const drift=this._modeDriftRows(info.id,row.zone.key).some(d=>d.group===row.group);if(drift&&row.existing?.length)row={...row,status:'review',reason:'mode_drift'};if(['same','output'].includes(row.status))return row;const identity=this._inventoryReviewIdentity(info,row);return {...row,identity,declined:this._inventoryDeclined(identity)};});
  }
  _inventoryPlan(info,row){
    const c=row.candidate;
    if(!c||row.reason||c.reason||c.state.blocked||!c.state.sources.length||['same','output'].includes(row.status))return null;
    if(this._isTasmotaDevice(info))return null; // use the verified Tasmota-specific settings workflow
    const sources=c.state.sources,groups=new Set(sources.map(s=>this._inputGroupKey(s)));
    if(groups.size!==1||row.group!=='output'&&!groups.has(row.group)&&c.state.migration!==row.group||sources.some(s=>!this._inventoryOwns(info,s)))return null;
    const group=[...groups][0],zone=this._clone(row.zone),ids=new Set((row.existing||[]).map(s=>this._sourceId(s)));
    if(c.gesture==='software'&&(row.existing||[]).some(s=>s.preferred_double==='native'&&!sources.some(x=>this._sourceId(x)===this._sourceId(s))))return null;
    const changes=[],rules=[],replacements=new Map();
    if(c.state.migration){
      const verified=this._inventoryTransportMigration(info,row.zone,c.r,{...c.state,blocked:true});
      if(!verified?.allowed||verified.group!==row.group)return null;
      const shared=this._entry?.shared_behaviors||[];
      if(shared.some(r=>ids.has(r.trigger?.source)||ids.has(r.action?.release_source)))return null;
      for(const source of row.existing||[]){
        const replacement=sources.find(x=>x.subtype===source.subtype),id=this._sourceId(source);
        const index=zone.sources.findIndex(x=>this._sourceId(x)===id);
        if(!replacement||index<0)return null;
        const next=this._inheritGestureSettings({...this._clone(replacement),preferred_double:c.gesture},row.existing||[]);
        replacements.set(id,this._sourceId(next));zone.sources[index]=next;
        changes.push({label:source.subtype,before:this._clone(source),after:this._clone(next)});
      }
    }
    const byId=new Map((zone.sources||=[]).map(s=>[this._sourceId(s),s]));
    for(const source of sources){
      const id=this._sourceId(source),current=byId.get(id);
      if(!current){const next=this._inheritGestureSettings({...this._clone(source),preferred_double:c.gesture},row.existing||[]);zone.sources.push(next);changes.push({label:source.subtype||source.event_type||source.entity_id,before:null,after:next});continue;}
      const before=this._clone(current);
      if(['native','software'].includes(c.gesture))current.preferred_double=c.gesture;
      if(source.kind==='entity'&&source.press_edge)current.press_edge=source.press_edge;
      if(this._reviewJson(before)!==this._reviewJson(current))changes.push({label:source.subtype||source.event_type||source.entity_id,before,after:this._clone(current)});
    }
    const target=c.gesture==='native'?'double_native':c.gesture==='software'?'double_software':'';
    const doubleGestures=['double','double_auto','double_native','double_software'];
    // A shared behavior cannot be safely rewritten by a light-only save.
    if(target&&(this._entry?.shared_behaviors||[]).some(r=>ids.has(r.trigger?.source)&&doubleGestures.includes(r.trigger?.gesture)&&r.trigger.gesture!==target))return null;
    for(const rule of zone.rules||[]){
      const t=rule.trigger||{},old=t.source,from=t.gesture;
      const relink=t.type==='input'&&replacements.has(old),release=replacements.has(rule.action?.release_source);
      if(t.type==='input'&&ids.has(old)&&target&&doubleGestures.includes(t.gesture))t.gesture=target;
      if(relink)t.source=replacements.get(old);
      if(release)rule.action.release_source=replacements.get(rule.action.release_source);
      if(relink||release||from!==t.gesture)rules.push({name:rule.name||rule.id,from,to:t.gesture,enabled:rule.enabled!==false,relinked:relink||release});
    }
    if(!changes.length&&!rules.length)return null;
    const preset=c.r.preset,ref=c.r;let linkChange='';
    if(c.type==='preset'&&['learned','community'].includes(preset?.origin)&&preset.device?.firmware&&/^[a-f0-9]{20}$/.test(ref.id||'')&&/^[a-f0-9]{64}$/.test(ref.revision||'')){
      const old=(zone.recipe_links||[]).find(l=>l.group===group);
      zone.recipe_links=(zone.recipe_links||[]).filter(l=>l.group!==group);
      linkChange=this._t("Record the selected library recipe for future update reviews.");
      zone.recipe_links.push({group,preset_id:ref.id,revision:ref.revision,policy:old?.preset_id===ref.id?old.policy:'review',baseline:zone.sources.filter(s=>this._inputGroupKey(s)===group).map(s=>[this._sourceId(s),s.preferred_double||'',s.press_edge||'']).sort((a,b)=>a[0]<b[0]?-1:a[0]>b[0]?1:0)});
    }else if(c.type==='advertised'){
      // Explicitly choosing a converter mapping over a previous linked recipe
      // must not allow that old recipe to silently overwrite the choice.
      if(c.state.migration&&(zone.recipe_links||[]).some(l=>l.group===row.group)){
        zone.recipe_links=zone.recipe_links.filter(l=>l.group!==row.group);
        linkChange=this._t("The old recipe link will be removed because its input transport is being replaced.");
      }
      for(const link of zone.recipe_links||[])if(link.group===group&&link.policy!=='custom'){link.policy='custom';linkChange=this._t("Keep this mapping as a custom choice instead of automatic library updates.");}
    }
    return {zone,changes,rules,linkChange,migration:!!c.state.migration};
  }
  _inventoryReviewReason(row,plan){
    if(row.candidate?.state.migration&&!plan)return this._t("The library mapping exists, but an existing shared behavior or input reference prevents a safe automatic replacement.");
    return this._t(({mode_drift:"Switch to a compatible existing mapping, or relearn the input if no suitable profile exists.",transport:"The existing input uses a different or mixed transport. No safe automatic replacement is available.",multiple:"More than one library mapping matches. The physical button or channel must first be identified.",channel:"The relay output does not identify a unique physical input.",unavailable:"The library mapping cannot be resolved on this device.",unmatched:"No library mapping matches this particular input.",output:"This relay output is assigned separately; the physical input is not missing."})[row.reason]||(!plan?"This change requires manual review of the existing input or shared behavior.":""));
  }
  _inventoryInputDescription(s){return [s.subtype||s.event_type||s.entity_id||s.kind,s.kind==='mqtt_device'?this._t("Zigbee/MQTT device event"):s.kind==='z2m_action'?this._t("Zigbee2MQTT action (direct)"):'',s.preferred_double?this._presetGesture({gesture:s.preferred_double}):this._t("Current/default gesture"),s.press_edge].filter(Boolean).join(' · ');}
  _inventoryMappingReviewRow(info,row){
    const status=row.declined?'kept':row.status,plan=this._inventoryPlan(info,row),c=row.candidate;
    const attrs=`data-zone-key="${esc(row.zone.key)}" data-group="${esc(row.group)}" data-recipe-id="${esc(c?.r.id||'')}" data-mapping-type="${esc(c?.type||'')}"`,disabled=this._busy||this._learning?'disabled':'';
    if(row.declined)return `<details class="minor-details"><summary><b>${esc(row.zone.name)}</b> · ${this._html("Kept current configuration")}</summary><div class="row"><span class="grow">${this._html("This exact proposal was declined.")}</span><button class="btn" data-action="reopen-inventory-mapping" ${attrs} ${disabled}>${this._html("Review again")}</button></div></details>`;
    if(['same','output'].includes(status))return `<div class="row"><div class="grow"><b>${esc(row.zone.name)}</b><div class="meta">${esc(row.label)} · ${this._inventoryStatus(status)}</div>${status==='output'?'<div class="meta">'+esc(this._inventoryReviewReason(row,null))+'</div>':this._catalogMappingLink(info,row)}</div>${row.existing?.length?this._mappingSwitchButton(info.id,row.zone.key,row.group):''}${this._matchingRecipeButtons(info,row)}</div>`;
    const current=(row.existing||[]).map(s=>this._inventoryInputDescription(s)),proposed=c?.state.sources?.map(s=>this._inventoryInputDescription({...s,preferred_double:c.gesture}))||[];
    const ready=this._inventoryAqaraReady(info,row);
    return `<div class="callout"><div class="row"><b class="grow">${esc(row.zone.name)}</b>${this._inventoryStatus(status)}</div>
      <div class="row"><div class="grow"><b>${this._html("Current mapping")}</b><div class="meta">${esc(current.join(' / ')||this._t("No linked input"))}</div>${this._catalogMappingLink(info,row)}</div><div class="grow"><b>${this._html("Library mapping")}</b><div class="meta">${esc(proposed.join(' / ')||this._t("No matching mapping"))}</div></div></div>
      ${plan?`${plan.migration?'<p class="hint">'+this._html("Replace the existing MQTT trigger with the exact direct Zigbee2MQTT actions. The old trigger is removed, not duplicated.")+'</p>':''}<div class="meta"><b>${this._html("Exact changes")}</b></div>${plan.changes.map(x=>`<div class="meta">${x.before?esc(this._inventoryInputDescription(x.before))+' → '+esc(this._inventoryInputDescription(x.after)):this._html("Add input: {0}",{0:esc(x.label)})+' · '+esc(this._presetGesture({gesture:x.after.preferred_double}))}</div>`).join('')}${plan.rules.map(r=>`<div class="meta">${esc(r.name)}: ${esc(r.from||'')} → ${esc(r.to||'')}${r.relinked?' · '+this._html("Input reference updated"):''}</div>`).join('')}${plan.linkChange?`<div class="meta">${esc(plan.linkChange)}</div>`:''}<p class="hint">${this._html("Other inputs, output assignments, light timing and behavior actions stay unchanged.")}</p>${!ready?'<p class="hint">'+this._html("Review the switch settings above before using the advertised inputs.")+'</p>':''}`:`<p class="hint">${esc(this._inventoryReviewReason(row,plan))}</p>`}
      <div class="row">${plan&&ready?`<button class="btn primary" data-action="apply-inventory-mapping" ${attrs} ${disabled}>${this._html("Apply changes")}</button>`:''}<button class="btn" data-action="decline-inventory-mapping" ${attrs} ${disabled}>${this._html("Keep current")}</button>${row.existing?.length?this._mappingSwitchButton(info.id,row.zone.key,row.group,row.reason==='mode_drift'):''}${!plan&&row.reason!=='mode_drift'?this._matchingRecipeButtons(info,row):''}${!plan?`<button class="btn" data-action="open-reviewed-light" data-zone-key="${esc(row.zone.key)}" ${disabled}>${this._html("Open switch settings")}</button>`:''}</div></div>`;
  }
  _inventoryHardwareIdentity(info,field,actual,expected){
    return {key:this._reviewJson([this._entryId,info.id,'hardware',field]),signature:this._reviewJson({v:1,fingerprint:info.fingerprint||{},actual,expected,converter:info.converter_device?.model||''})};
  }
  _inventoryAqaraHardwareIdentity(info,channel,choice){
    const s=info.aqara_t2?.settings||info.aqara_reported_settings;
    return s?this._inventoryHardwareIdentity(info,'aqara_'+channel,[s.mode,s.switch_type,s['operation_mode_'+channel]],['power',choice,'decoupled']):null;
  }
  _inventoryAqaraReady(info,row){
    if(!info.aqara_t2)return true;
    const channel=row.candidate?.state.sources[0]?.subtype?.match(/_(l[12])$/)?.[1];
    return !!channel&&this._aqaraT2Ready(info,this._aqaraChannelRecipe(info,channel));
  }
  _focusSwitchSection(discover=false){
    const el=this.shadowRoot.getElementById('lightlayer-inputs');
    if(el){for(let p=el;p;p=p.parentElement){if(p.tagName==='DETAILS')p.open=true;}el.scrollIntoView?.({behavior:'smooth',block:'start'});}
    if(discover){const picker=this.shadowRoot.getElementById('lightlayer-switch-discovery');if(picker)picker.open=true;}
  }
  _returnInventoryOrigin(){
    const key=this._inventoryReturnZone;this._inventoryReturnZone='';this._inventoryReviewDevice='';this._switchLibraryTab='installed';
    if(key&&this._zones.some(z=>z.key===key)){this._chooseZone(key);this._focusSwitchSection();}
    else {this._inventoryReviewDevice='';this._switchLibraryTab='installed';}
    this._render();
  }
  _linkedSwitchReviewMarkup(group){
    if(!this._zoneKey||!group.items.some(({source:s})=>s.device_id||s.kind==='z2m_action'||this._entityMeta?.[s.entity_id]?.device_id))return '';
    const disabled=this._dirty||this._busy||this._learning;
    return `<div class="meta">${this._html(disabled?"Save light changes before reviewing the switch mapping.":"Compare this linked control with the switch library without unlinking it.")}</div><button class="btn" data-action="review-linked-switch" data-group="${esc(group.key)}" ${disabled?'disabled':''}>${this._html("Review library mapping")}</button>`;
  }
  async _resolveInventoryReview(identity,decision){
    if(!identity)return;
    this._busy=true;this._error='';this._render();
    try{
      const saved=await this._ws('inventory_review_decision',{...identity,decision});
      if(!this._library)this._library={};this._library.inventory_declined=saved.declined||{};
      this._message=this._t(decision==='decline'?"Current configuration kept. This exact proposal will stay dismissed.":"Proposal reopened.");
    }catch(e){this._error=String(e.message||e);}
    finally{this._busy=false;this._render();}
  }
  async _applyInventoryMapping(row){
    const info=this._deviceInfo,identity=row.identity,revision=this._entry?.revision;
    if(!identity||!revision||row.declined||!this._inventoryPlan(info,row)||!this._inventoryAqaraReady(info,row))return;
    if(!window.confirm(this._t("Apply the displayed changes to this light? No relay settings will be changed. Physically test the switch afterwards.")))return;
    this._busy=true;this._error='';this._message='';this._render();
    try{
      if(!await this._scan(false))throw Error(this._t("Could not verify the current switch settings."));
      const fresh=this._deviceInfo,selected=this._inventoryMappings(fresh).find(r=>r.identity?.key===identity.key&&r.identity.signature===identity.signature);
      if(!selected||selected.declined||!this._inventoryAqaraReady(fresh,selected))throw Error(this._t("The mapping or switch settings changed. Review the refreshed proposal."));
      const plan=this._inventoryPlan(fresh,selected);
      if(!plan||revision!==this._entry?.revision)throw Error(this._t("The mapping or switch settings changed. Review the refreshed proposal."));
      await this._ws('save_zone',{entry_id:this._entryId,light_key:selected.zone.key,zone:plan.zone,area_changed:false,revision});
      this._busy=false;await this._load();await this._loadSwitchLibrary();
      if(this._inventoryReturnZone===selected.zone.key)this._returnInventoryOrigin();
      else if(this._inventoryReviewDevice===fresh.id&&!this._inventoryMappings(fresh).some(r=>!r.declined&&!['same','output'].includes(r.status))&&['same','saved','na','kept'].includes(this._inventoryHardware(fresh))){
        this._inventoryReviewDevice='';this._switchLibraryTab='installed';
      }
      this._message=this._t("Reviewed mapping saved. Physically test this switch.");
    }catch(e){this._error=String(e.message||e);}
    finally{this._busy=false;this._render();}
  }
  _inventoryKnown(info){return !!(info.presets?.length||info.advertised_recipes?.length||info.matter_profile?.endpoints?.some(e=>e.role));}
  _powerOnlyDevice(info){const rows=this._inventoryMappings(info);return rows.length>0&&rows.every(r=>r.powerOnly);}
  _inventoryHardware(info){
    if(info.unavailable)return 'check';
    if(this._modeDriftRows(info.id).length)return 'review';
    if(this._powerOnlyDevice(info))return 'na';
    if(info.aqara_t2?.settings||info.aqara_reported_settings){
      const a=info.aqara_t2?.settings||info.aqara_reported_settings;if(a.mode!=='power'||!['momentary','toggle'].includes(a.switch_type))return 'check';
      const differing=['l1','l2'].filter(c=>a['operation_mode_'+c]!=='decoupled');return differing.length?differing.every(c=>this._inventoryDeclined(this._inventoryAqaraHardwareIdentity(info,c,a.switch_type)))?'kept':'update':'same';
    }
    if(this._isTasmotaDevice(info))return info.presets?.length&&(info.tasmota_configuration||info.tasmota_profile?.matches)?(info.tasmota_live?'same':'saved'):'check';
    const settings=info.relay_settings||[];
    const differing=settings.filter(r=>r.status==='different');
    if(differing.length)return differing.every(r=>this._inventoryDeclined(this._inventoryHardwareIdentity(info,r.property,r.actual,r.expected)))?'kept':'update';
    if(info.converter_device?.model==='LLKZMK12LM')return 'check';
    if(settings.length)return settings.some(r=>r.status==='unknown')?'check':'same';
    return info.converter_device?.relay_modes?.length?'check':'na';
  }
  _inventoryMappingStatus(info,rows){
    if(info.unavailable)return 'check';
    if(this._modeDriftRows(info.id).length)return 'review';
    if(rows.length&&rows.every(r=>r.powerOnly))return 'output';
    if((this._library?.firmware_retests||[]).some(r=>r.device_id===info.id))return 'retest';
    if(!this._inventoryKnown(info)&&rows.some(r=>!r.declined&&r.status!=='output'))return 'unknown';
    const pending=rows.filter(r=>!r.declined);
    if(pending.some(r=>r.status==='review'))return 'review';
    if(pending.some(r=>r.status==='update'))return 'update';
    if(pending.some(r=>r.status==='new'))return 'new';
    if(rows.some(r=>r.declined))return 'kept';
    return rows.length?(rows.every(r=>r.status==='output')?'output':'same'):'unlinked';
  }
  _inventoryStatusText(status){return this._t(({same:"No change",saved:"Saved settings match",new:"New",update:"Update available",review:"Review required",unknown:"Unknown mapping",check:"Check settings",na:"Not applicable",retest:"Firmware retest",unlinked:"Not linked",kept:"Kept current configuration",output:"Output only"})[status]||"Review required");}
  _inventoryStatus(status){return `<span class="inventory-status ${['same','saved','na'].includes(status)?'inventory-ok':['new','update','review','unknown','retest','check'].includes(status)?'inventory-review':''}">${esc(this._inventoryStatusText(status))}</span>`;}
  _installedSwitchesMarkup(){
    const installed=this._installedDevices(),query=fold(this._inventoryQuery||''),filter=this._inventoryFilter||'all';
    const rows=installed.map(info=>{const mappings=this._inventoryMappings(info),hardware=this._inventoryHardware(info),status=this._inventoryMappingStatus(info,mappings);return {info,mappings,hardware,status};});
    const needsAction=r=>!['same','saved','na','kept'].includes(r.hardware)||!['same','unlinked','kept','output'].includes(r.status);
    const filtered=rows.filter(r=> (filter==='all'||filter==='linked'||filter==='review'&&needsAction(r)||filter==='unknown'&&r.status==='unknown')&&fold([r.info.name,r.info.manufacturer,r.info.model,r.info.converter_device?.model,...r.mappings.map(m=>m.zone.name)].join(' ')).includes(query)).sort((a,b)=>Number(needsAction(b))-Number(needsAction(a))||String(a.info.name).localeCompare(String(b.info.name)));
    const disabled=this._busy||this._learning?'disabled':'';
    return `<div class="card"><div class="row"><div class="grow"><h2>${this._html("Installed switches ({0})",{0:installed.length})}</h2><p class="hint">${this._html("Only switches assigned to LightLayer lights are shown. Compare device settings and input mappings before applying any changes.")}</p></div><button class="btn" data-action="switch-library-tab" data-tab="learn" ${disabled}>${this._html("Find another device")}</button></div>
      <div class="inline"><div class="field grow"><label for="inventory-search">${this._html("Search")}</label><input id="inventory-search" type="search" value="${esc(this._inventoryQuery||'')}" placeholder="${this._html("Search switches or linked lights…")}"></div><div class="field"><label for="inventory-filter">${this._html("Filter")}</label><select id="inventory-filter">${[['all',"All used switches"],['review',"Needs attention"],['unknown',"Unknown mapping"]].map(([value,label])=>`<option value="${value}" ${filter===value?'selected':''}>${this._html(label)}</option>`).join('')}</select></div></div>
      <div class="inventory-grid inventory-heading"><b>${this._html("Switch")}</b><b>${this._html("Linked lights")}</b><b>${this._html("Device settings")}</b><b>${this._html("Light input mapping")}</b><span></span></div>
      ${filtered.map(({info,mappings,hardware,status})=>{const names=[...new Set(mappings.map(m=>m.zone.name))],fp=info.fingerprint||{},model=info.converter_device?.model||info.model||fp.model,firmware=info.converter_device?.firmware||fp.firmware,protocol=info.converter_device?'Zigbee2MQTT':this._isTasmotaDevice(info)?'Tasmota':info.matter_profile?'Matter':(fp.integrations||[]).join(', '),inputs=mappings.filter(m=>m.status!=='output'),row=inputs[0],ref=row&&this._catalogMappingRef(info,row),identity=this._catalogDeviceIdentity(info),choices=inputs.some(m=>m.status==='same'&&this._matchingRecipeOptions(info,m).length),review=hardware==='update'||['new','update','review'].includes(status),inspect=`data-action="inspect-installed-switch" data-device-id="${esc(info.id)}" ${disabled}`;return `<div class="inventory-grid inventory-row"><div><b>${esc(info.name||info.id)}</b><div class="meta">${esc([info.converter_device?.vendor||info.manufacturer,model,firmware,protocol].filter(Boolean).join(' · '))}</div></div><div><span class="inventory-mobile-label">${this._html("Linked lights")}</span>${names.length?names.map(n=>`<div>${esc(n)}</div>`).join(''):'—'}</div><div><span class="inventory-mobile-label">${this._html("Device settings")}</span>${this._inventoryStatus(hardware)}</div><div><span class="inventory-mobile-label">${this._html("Light input mapping")}</span>${mappings.length&&mappings.every(m=>m.powerOnly)?this._html("Power supply only"):this._inventoryStatus(status)}${[...new Set(inputs.map(m=>{const r=this._catalogMappingRef(info,m);return [r.status,r.recipe?.variant?.name|| (r.recipe?this._presetOrigin(r.recipe):''),r.actions.join(' / ')].filter(Boolean).join(' · ')}))].map(v=>`<div class="meta">${esc(v)}</div>`).join('')}${choices&&inputs.some(m=>!this._catalogMappingRef(info,m).link)?`<div class="meta">${this._html("Profile available to link")}</div>`:''}</div><div class="inventory-controls">${review?`<button class="btn primary" ${inspect}>${this._html("Review")}</button>`:''}<details class="inventory-menu"><summary class="btn" aria-label="${this._html("Actions")}" title="${this._html("Actions")}">⋯</summary><div>${choices&&!review?`<button ${inspect}>${this._html("Choose profile")}</button>`:''}${identity.vendor&&identity.model?`<button data-action="open-catalog-model" data-model-key="${esc(identity.key)}" data-device-id="${esc(info.id)}" data-zone-key="${esc(row?.zone.key||'')}" data-preset-id="${esc(ref?.recipe?.id||'')}" ${disabled}>${this._html("View configuration")}</button>`:''}${!review||!identity.vendor||!identity.model?`<button ${inspect}>${this._html(status==='unknown'?"Inspect & learn":"Inspect switch")}</button>`:''}</div></details></div></div>`;}).join('')||`<p class="hint">${this._html(installed.length?"No switches match this filter.":"No switches are used by LightLayer yet.")}</p>`}
      ${this._library?.installed_switches?.truncated?`<p class="hint">${this._html("Showing the first 250 switches used by LightLayer. Find another device to inspect the rest.")}</p>`:''}</div>`;
  }
  _deviceRelaySettingsMarkup(info){
    if(info.aqara_t2||this._isTasmotaDevice(info)||this._powerOnlyDevice(info))return '';
    const rows=info.relay_settings||[],disabled=this._learning||this._busy?'disabled':'';
    if(!rows.length)return '';
    return `<div class="card"><h3>${this._html("Device settings")}</h3>${rows.map(r=>{
      const identity=this._inventoryHardwareIdentity(info,r.property,r.actual,r.expected),declined=r.status==='different'&&this._inventoryDeclined(identity),label=r.property==='detach_relay_mode'?this._html("Detached relay"):esc(r.property);
      if(declined)return `<details class="minor-details"><summary>${label} · ${this._html("Kept current configuration")}</summary><button class="btn" data-action="reopen-inventory-hardware" data-field="${esc(r.property)}" ${disabled}>${this._html("Review again")}</button></details>`;
      return `<div class="row"><div class="grow"><b>${label}</b><div class="meta">${esc(r.actual??this._t("Unknown"))}${r.status==='different'?' → '+esc(r.expected.join(' / ')):''} · ${this._inventoryStatus(r.status==='same'?'same':r.status==='different'?'update':'check')}</div></div>${r.can_apply&&r.status==='different'?`<button class="btn primary" data-action="apply-relay-detach" ${disabled}>${this._html("Apply reviewed settings")}</button>`:r.status!=='same'?`<span class="meta">${this._html("Check in the device integration")}</span>`:''}${r.status==='different'?`<button class="btn" data-action="decline-inventory-hardware" data-field="${esc(r.property)}" ${disabled}>${this._html("Keep current")}</button>`:''}</div>`;
    }).join('')}</div>`;
  }
  _deviceMappingReviewMarkup(info){
    if(!info||info.id!==this._deviceId||info.aqara_t2&&this._inventoryReviewDevice!==info.id||this._isTasmotaDevice(info)&&this._inventoryReviewDevice!==info.id)return '';
    const rows=this._inventoryMappings(info);
    const pending=rows.filter(r=>!r.declined&&!['same','output'].includes(r.status));
    const kept=rows.filter(r=>r.declined),choices=rows.filter(r=>!r.declined&&r.status==='same'&&this._matchingRecipeOptions(info,r).length),same=rows.filter(r=>['same','output'].includes(r.status)&&!choices.includes(r));
    return `<div class="card"><h3>${this._html("Light input mappings")}</h3>${this._modeDriftMarkup(this._modeDriftRows(info.id))}
      ${pending.length?pending.map(r=>this._inventoryMappingReviewRow(info,r)).join(''):rows.length?`<p class="hint">${this._html("No pending mapping changes.")}</p>`:`<p class="hint">${this._html("This switch is not linked to any managed light. Choose a light's Switch section to link it.")}</p>`}
      ${choices.length?`<h4>${this._html("Available profiles")}</h4>${choices.map(r=>this._inventoryMappingReviewRow(info,r)).join('')}`:''}
      ${same.length?`<details class="minor-details"><summary>${this._html("Matching and output-only assignments")} (${same.length})</summary>${same.map(r=>this._inventoryMappingReviewRow(info,r)).join('')}</details>`:''}
      ${kept.length?`<details class="minor-details"><summary>${this._html("Declined proposals")} (${kept.length})</summary>${kept.map(r=>this._inventoryMappingReviewRow(info,r)).join('')}</details>`:''}</div>`;
  }
  // Catalog identity is model-level, not a claim that providers share a recipe.
  _catalogVendor(v){return ['ikea','ikea of sweden'].includes(fold(v))?'IKEA':String(v||'').trim();}
  _catalogIdentity(vendor,model,modelId='',canonical=false){
    vendor=this._catalogVendor(vendor);
    const matches=canonical?[]:(this._library?.converter_catalog?.models||[]).filter(m=>fold(this._catalogVendor(m.vendor))===fold(vendor)&&[model,modelId].some(n=>n&&fold(n)===fold(m.model)));
    if(matches.length===1){vendor=matches[0].vendor;model=matches[0].model;}
    const docs=(this._library?.matter_catalog||[]).filter(m=>fold(this._catalogVendor(m.vendor))===fold(vendor)&&[m.model,...(m.aliases||[])].some(a=>[model,modelId].some(n=>n&&fold(a)===fold(n))));
    if(docs.length===1){vendor=docs[0].vendor;model=matches.length===1?matches[0].model:(docs[0].aliases||[]).find(a=>/^[A-Z][0-9]{4}$/.test(a))||docs[0].model;}
    return {vendor,model:String(model||modelId||'').trim(),key:this._reviewJson([fold(vendor),fold(model||modelId)])};
  }
  _catalogDeviceIdentity(info){
    const c=info.converter_device,m=info.matter_profile?.profile,fp=info.fingerprint||{};
    return c?this._catalogIdentity(c.vendor,c.model):m?this._catalogIdentity(m.vendor,m.model):this._catalogIdentity(fp.manufacturer||info.manufacturer,fp.model||info.model,fp.model_id);
  }
  _catalogProviders(fp={},kind='',info=null){
    if(info?.converter_device||kind==='z2m_action')return ['Zigbee2MQTT'];
    const names={mqtt:'MQTT',matter:'Matter',tasmota:'Tasmota',zha:'ZHA',deconz:'deCONZ','zwave_js':'Z-Wave JS',esphome:'ESPHome'};
    const integrations=fp.integrations||[];
    return [...new Set([...(info?.matter_profile?['Matter']:[]),...(kind==='tasmota_action'?['Tasmota']:[]),...integrations.map(v=>names[v]||v)])].filter(Boolean);
  }
  _catalogModels(){
    const data=this._library||{},models=new Map();
    const add=(identity,providers,kind,value)=>{
      if(!identity.vendor||!identity.model)return;
      if(!models.has(identity.key))models.set(identity.key,{...identity,providers:new Set(),converter:[],matter:[],liveConverter:[],liveMatter:[],recipes:[],observations:[],installed:[]});
      const m=models.get(identity.key);providers.forEach(p=>m.providers.add(p));m[kind].push(value);
    };
    for(const c of data.converter_catalog?.models||[])add(this._catalogIdentity(c.vendor,c.model,'',true),['Zigbee2MQTT'],'converter',c);
    for(const m of data.matter_catalog||[])add(this._catalogIdentity(m.vendor,m.model),['Matter'],'matter',m);
    const seen=new Set(),addLive=(identity,provider,kind,v)=>{
      const key=this._reviewJson([identity.key,kind,v]);if(seen.has(key))return;seen.add(key);add(identity,[provider],kind,v);
    };
    const converterDevices=[...(data.converter_devices||[]),...this._installedDevices().map(i=>i.converter_device).filter(Boolean)];
    for(const c of converterDevices)addLive(this._catalogIdentity(c.vendor,c.model,'',true),'Zigbee2MQTT','liveConverter',{firmware:c.firmware,actions:[...new Set(c.actions||[])].sort(),action_enum:c.action_enum??!!c.actions?.length,relay_modes:c.relay_modes||[],source:c.source});
    for(const m of data.matter_devices||[])addLive(this._catalogIdentity(m.profile?.vendor||m.vendor,m.profile?.model||m.model),'Matter','liveMatter',{firmware:m.firmware,endpoints:(m.endpoints||[]).map(e=>({endpoint:e.endpoint,role:e.role,events:e.events||[]})).sort((a,b)=>(a.endpoint??0)-(b.endpoint??0))});
    for(const p of data.presets||[]){const d=p.device||{};add(this._catalogIdentity(d.manufacturer,d.model,d.model_id),this._catalogPresetProviders(p),'recipes',p);}
    for(const p of data.community_profiles||[]){const d=p.device||{};add(this._catalogIdentity(d.manufacturer,d.model,d.model_id),this._catalogProviders(d),'observations',p);}
    for(const info of this._installedDevices())add(this._catalogDeviceIdentity(info),this._catalogProviders(info.fingerprint||{},'',info),'installed',info);
    return [...models.values()].sort((a,b)=>a.vendor.localeCompare(b.vendor)||a.model.localeCompare(b.model));
  }
  _catalogMappingRef(info,row){
    const link=(row.zone.recipe_links||[]).find(l=>l.group===row.group),c=row.candidate;
    const actions=(row.existing||[]).map(s=>s.subtype||s.remote_role||s.event_type||s.entity_id||s.kind);
    let status=this._t("Custom mapping"),recipe=null;
    if(link){
      recipe=(this._library?.presets||[]).find(p=>p.id===link.preset_id)||null;
      const snapshot=(row.existing||[]).map(s=>[this._sourceId(s),s.preferred_double||'',s.press_edge||'']).sort((a,b)=>a[0]<b[0]?-1:a[0]>b[0]?1:0);
      const modified=this._reviewJson(snapshot)!==this._reviewJson(link.baseline);
      const resolved=(info.library_presets||info.presets||[]).find(r=>r.id===link.preset_id);
      status=!recipe?this._t("Saved recipe unavailable"):modified?this._t("Linked recipe — modified"):link.policy==='custom'?this._t("Linked recipe — custom policy"):resolved?.revision===link.revision?this._t("Linked recipe"):this._t("Linked recipe — review revision");
    }else if(row.status==='same'){
      if(c?.type==='advertised')status=this._t("Converter mapping · no recipe linked");
      else if(c?.type==='preset'){status=this._t("Matching recipe · not linked");recipe={...c.r.preset,id:c.r.id};}
      else if(info.matter_profile)status=this._t("Matter mapping · no recipe linked");
    }else if(row.status==='output')status=this._t("Output only");
    else if(!actions.length)status=this._t("No linked input");
    else if(c)status=this._t("Current mapping differs");
    if(!link&&row.status==='same'&&c){
      const ids=new Set((c.state.sources||[]).map(s=>this._sourceId(s)));
      if((row.existing||[]).some(s=>!ids.has(this._sourceId(s))))status=this._t("Library inputs + local gestures");
    }
    return {status,recipe,link,actions,candidate:c};
  }
  _matchingRecipePlan(info,row,resolved){
    if(!resolved||!(['learned','community'].includes(resolved.preset?.origin)||resolved.preset?.variant)||!resolved.preset?.device?.firmware&&!resolved.preset?.variant||
      !/^[a-f0-9]{20}$/.test(resolved.id||'')||!/^[a-f0-9]{64}$/.test(resolved.revision||'')||!row.existing?.length)return null;
    const variant=this._presetSelection(resolved,row.zone,info,true),sources=variant.sources;
    if(variant.blocked||sources.length!==row.existing.length||!sources.every(x=>this._inputGroupKey(x)===row.group&&this._inventoryOwns(info,x)))return null;
    const byId=new Map(row.existing.map(x=>[this._sourceId(x),x]));
    if(!sources.every(x=>byId.has(this._sourceId(x))))return null;
    const gesture=resolved.preset.gesture;
    if(sources.some(x=>{const current=byId.get(this._sourceId(x));return current.preferred_double&&current.preferred_double!==gesture||x.press_edge&&x.press_edge!==current.press_edge;}))return null;
    if(this._isTasmotaDevice(info)&&!['saved','same'].includes(this._inventoryHardware(info)))return null;
    const old=(row.zone.recipe_links||[]).find(l=>l.group===row.group);
    if(old?.preset_id===resolved.id&&old.revision===resolved.revision&&(!resolved.preset.variant||row.zone.double_press_window_ms===resolved.preset.window_ms&&row.zone.double_press_debounce_ms===resolved.preset.gap_ms))return null;
    const zone=this._clone(row.zone);
    if(resolved.preset.variant){zone.double_press_window_ms=resolved.preset.window_ms;zone.double_press_debounce_ms=resolved.preset.gap_ms;}
    const baseline=row.existing.map(x=>[this._sourceId(x),x.preferred_double||'',x.press_edge||'']).sort((a,b)=>a[0]<b[0]?-1:a[0]>b[0]?1:0);
    zone.recipe_links=(zone.recipe_links||[]).filter(l=>l.group!==row.group);
    zone.recipe_links.push({group:row.group,preset_id:resolved.id,revision:resolved.revision,policy:resolved.preset.variant?'custom':'review',baseline});
    return zone;
  }
  _matchingRecipeOptions(info,row){return info.unavailable||row.declined||row.status==='output'?[]:(info.library_presets||info.presets||[]).filter(r=>this._matchingRecipePlan(info,row,r));}
  _matchingRecipeButtons(info,row,catalog=false){
    if(this._busy||this._learning)return '';
    return this._matchingRecipeOptions(info,row).map(r=>`<button class="btn" data-action="link-matching-recipe" data-device-id="${esc(info.id)}" data-zone-key="${esc(row.zone.key)}" data-group="${esc(row.group)}" data-preset-id="${esc(r.id)}">${r.preset.variant?this._html("Use {0}",{0:esc(r.preset.variant.name)}):this._html(catalog&&this._libraryRecipe(r.preset,r.id)?"Use library settings":r.preset.origin==='community'?"Apply bundled recipe":"Link matching recipe")}</button>`).join('');
  }
  async _linkMatchingRecipe(button){
    if(this._mode!=='switch-library'||this._busy||this._learning)return;
    const {deviceId,zoneKey,group,presetId}=button.dataset,revision=this._entry?.revision;
    const info=this._installedDevices().find(d=>d.id===deviceId),row=info&&this._inventoryMappings(info).find(r=>r.zone.key===zoneKey&&r.group===group);
    const preset=(info?.library_presets||info?.presets||[]).find(r=>r.id===presetId),plan=row&&this._matchingRecipePlan(info,row,preset);
    if(!revision||!plan)return;
    if(!window.confirm(preset.preset.variant?this._t("Apply extended profile {0}? Timing for all inputs on this light: {1}/{2} → {3}/{4} ms. No device settings will be written.",{0:preset.preset.variant.name,1:row.zone.double_press_window_ms,2:row.zone.double_press_debounce_ms,3:preset.preset.window_ms,4:preset.preset.gap_ms}):this._t("Link this matching recipe? The existing input actions, light timing and device settings will stay unchanged. Future changes require your review.")))return;
    this._busy=true;this._error='';this._message='';this._render();
    try{
      const fresh=await this._ws('device_info',{device_id:deviceId});
      const selected=this._inventoryMappings(fresh).find(r=>r.zone.key===zoneKey&&r.group===group);
      const current=(fresh.library_presets||fresh.presets||[]).find(r=>r.id===presetId&&r.revision===preset.revision);
      const next=selected&&this._matchingRecipePlan(fresh,selected,current);
      if(!next||revision!==this._entry?.revision||this._reviewJson(plan)!==this._reviewJson(next))throw Error(this._t("The mapping or switch settings changed. Review the refreshed proposal."));
      await this._ws('save_zone',{entry_id:this._entryId,light_key:zoneKey,zone:next,area_changed:false,revision});
      this._busy=false;await this._load();await this._loadSwitchLibrary();
      this._message=this._t(preset.preset.variant?"Extended profile applied. Test the switch after saving.":"Matching recipe linked. Existing light behavior is unchanged.");
      if(preset.preset.origin==='community'){
        const duplicates=(this._library?.duplicate_matches||[]).filter(m=>m.official_id===presetId);
        for(const m of duplicates){
          const inUse=this._entries.some(e=>(e.managed_lights||[]).some(z=>(z.recipe_links||[]).some(l=>l.preset_id===m.local_id)));
          if(inUse){this._message+=' '+this._t("The local recipe is still used by other lights. Link their bundled recipe before removing it.");continue;}
          if(window.confirm(this._t("The bundled recipe is now linked. Remove the identical local recipe from your library?"))){
            await this._ws('switch_preset_duplicate_resolve',{match_id:m.id,decision:'use_official'});await this._loadSwitchLibrary();
            this._message+=' '+this._t("Identical local recipe removed.");
          }else{
            await this._ws('switch_preset_duplicate_resolve',{match_id:m.id,decision:'keep_local'});await this._loadSwitchLibrary();
          }
        }
      }
    }catch(e){this._error=String(e.message||e);}
    finally{this._busy=false;this._render();}
  }
  _switchLibraryView(){
    const data=this._library||{},q=fold(this._libraryQuery||''),match=p=>fold(this._libraryLabel(p)).includes(q);
    const coverage=data.converter_reviews||[];
    const duplicates=data.duplicate_matches||[],pending=duplicates.filter(m=>!m.ignored).length,exactIds=new Set(duplicates.map(m=>m.local_id));
    const converterPending=coverage.filter(r=>r.stale||r.status==='covered'&&!r.decision&&!exactIds.has(r.preset_id)).length;
    const retests=data.firmware_retests||[],retestCount=new Set(retests.map(r=>r.device_id)).size;
    const selectedTasmota=this._isTasmotaDevice(this._devices.find(d=>d.id===this._deviceId))||this._isTasmotaDevice(this._deviceInfo);
    const tab=this._switchLibraryTab||'installed',tabs=[['installed',"Installed switches",this._installedDevices().length],['catalog',"Device catalog",null],['local',"My recipes",new Set((data.presets||[]).filter(p=>!this._libraryRecipe(p)).map(({device:d})=>this._catalogIdentity(d.manufacturer,d.model,d.model_id).key)).size],['review',"Review & updates",(pending+retestCount+converterPending)||null],...(tab==='learn'?[['learn',"Device setup",null]]:[])];
    const observations=(items,isLocal)=>items.filter(match).map(p=>`<div class="row"><div class="grow"><b>${esc(this._libraryLabel(p))}</b><div class="meta">${isLocal?this._html("{0} completed tests · {1} without events",{0:esc(p.test_count),1:esc(p.no_event_tests)}):this._html("{0} reviewed reports",{0:esc(p.reports.length)})}</div></div></div>`).join('')||'<div class="empty">'+this._html(isLocal?"No local observations.":"No matching community profile in this release.")+'</div>';
    return `<div class="page-title"><div><button class="quick-link" data-action="devices-tab" data-kind="switch" ${this._learning?'disabled':''}>‹ ${this._html("Device Library")}</button><h1>${this._html("Switch library")}</h1></div><button class="btn" data-action="refresh-switch-library" ${this._busy?'disabled':''}>${this._html("Refresh")}</button></div>
      <nav class="section-nav" aria-label="${this._html("Switch library")}">${tabs.map(([key,label,count])=>`<button class="tab ${tab===key?'active':''}" aria-pressed="${tab===key}" data-action="switch-library-tab" data-tab="${key}" ${this._learning&&tab!==key?'disabled':''}>${this._html(label)}${count!==null?' ('+count+')':''}</button>`).join('')}</nav>
      ${!this._library?'<p class="hint">'+this._html("Checking compatible switch mappings…")+'</p>':''}
      ${(pending||retestCount||converterPending)&&tab!=='review'?`<div class="callout"><div class="row"><div class="grow"><b>${[pending?this._html("{0} identical bundled recipe(s) to review",{0:pending}):'',converterPending?this._html("{0} converter mapping(s) to review",{0:converterPending}):'',retestCount?this._html("{0} device(s) require firmware retesting",{0:retestCount}):''].filter(Boolean).join(" · ")}</b></div><button class="btn" data-action="switch-library-tab" data-tab="review" ${this._learning?'disabled':''}>${this._html("Review")}</button></div></div>`:''}
      ${tab==='installed'?this._installedSwitchesMarkup():''}
      ${['catalog','local'].includes(tab)?this._catalogMarkup():''}
      ${tab==='learn'?`<div class="card" id="learn-device-card"><div class="row"><h2 class="grow">${this._html(this._inventoryReviewDevice===this._deviceId&&this._deviceId?"Review switch setup":"Device setup")}</h2><button class="btn" data-action="${this._inventoryReturnZone?'return-inventory-origin':'switch-library-tab'}" data-tab="installed" ${this._busy||this._learning?'disabled':''}>${this._html(this._inventoryReturnZone?"Back to light":"Back to installed switches")}</button></div>${this._inventoryReviewDevice===this._deviceId&&this._deviceId?`<div class="row"><b class="grow">${esc(this._deviceInfo?.name||this._devices.find(d=>d.id===this._deviceId)?.name||this._deviceId)}</b><button class="btn" data-action="scan-device" ${this._busy||this._learning?'disabled':''}>${this._html("Refresh")}</button></div>`:`<div class="list-add">${this._picker('learn-device',this._devices.map(d=>({value:d.id,title:[d.name,d.manufacturer,d.model].filter(Boolean).join(' · '),area:d.area_id||''})),this._deviceId,this._learning||this._busy?'disabled':'')}<button class="btn" data-action="scan-device" ${this._learning||this._busy?'disabled':''}>${this._html("Inspect")}</button>${!selectedTasmota?`<button class="btn" data-action="manual-from-device" ${!this._deviceInfo?.fingerprint||this._learning||this._busy?'disabled':''}>${this._html("Manual entry for this model")}</button>`:''}</div>`}${this._deviceInfo?.id===this._deviceId?this._deviceRelaySettingsMarkup(this._deviceInfo)+(this._deviceInfo.aqara_t2?'':this._deviceMappingReviewMarkup(this._deviceInfo)):''}${selectedTasmota?'':this._deviceInfo?.aqara_t2?`${this._aqaraT2Markup(this._deviceInfo)}${this._deviceMappingReviewMarkup(this._deviceInfo)}<details class="minor-details"><summary>${this._html("Device details")}</summary>${this._switchProfileMarkup()}${this._converterDeviceMarkup(false)}${this._inventoryReviewDevice===this._deviceId?`<button class="btn" data-action="manual-from-device" ${!this._deviceInfo?.fingerprint||this._busy||this._learning?'disabled':''}>${this._html("Manual entry for this model")}</button>`:''}</details>`:`<details class="minor-details" id="switch-device-details"><summary>${this._html("Device details")}</summary>${this._switchProfileMarkup()}${this._converterDeviceMarkup()}${this._deviceInfo?.matter_profile?this._matterEndpointsMarkup(this._deviceInfo.matter_profile):''}${this._inventoryReviewDevice===this._deviceId?`<button class="btn" data-action="manual-from-device" ${!this._deviceInfo?.fingerprint||this._busy||this._learning?'disabled':''}>${this._html("Manual entry for this model")}</button>`:''}</details>`}${this._switchPresetMarkup()}</div>${this._recipeUpdatesMarkup()}<details class="card minor-details" id="switch-control-history"><summary>${this._html("Tested physical controls")}</summary>${(data.controls||[]).map(p=>`<details class="minor-details"><summary>${esc(this._sourceTitle(p.source))}</summary>${this._capabilityRows(p.source,p)}</details>`).join('')||this._html("No control capability tests yet. Test a linked control in a light's Switch section.")}</details><details class="card minor-details" id="switch-learning-history"><summary>${this._html("Local observations")}</summary>${observations(data.local?.profiles||[],true)}</details>${this._doubleTestMarkup()}`:''}
      ${tab==='review'?`${this._firmwareRetestsMarkup(retests)}${this._duplicateMatchMarkup(duplicates)}${this._converterReviewMarkup(coverage.filter(r=>r.stale||r.status!=='not_applicable'&&r.decision!=='adopted'&&!exactIds.has(r.preset_id)))}${!pending?`<div class="card"><h3>${this._html("No identical bundled recipes to review.")}</h3></div>`:''}${duplicates.some(m=>m.ignored)?`<details class="minor-details"><summary>${this._html("Kept local recipes")} (${duplicates.filter(m=>m.ignored).length})</summary>${this._duplicateMatchMarkup(duplicates,true)}</details>`:''}${this._recipeUpdatesMarkup()}${this._availableRecipeMarkup(true)}`:''}`;
  }
  async _resolveDuplicate(matchId,decision){
    if(this._busy||this._learning||!['zone','switch-library'].includes(this._mode))return;
    const matches=[...(this._library?.duplicate_matches||[]),...(this._deviceInfo?.duplicate_matches||[]),...(this._guidedResult?.duplicate_match?[this._guidedResult.duplicate_match]:[])];
    const m=matches.find(x=>x.id===matchId);
    if(!m||!['use_official','keep_local','reopen'].includes(decision))return;
    if(decision==='use_official'&&!window.confirm(this._t("Remove the identical learned recipe and use the bundled recipe instead? Existing lights are not changed.")))return;
    this._busy=true;this._error='';this._render();
    try{
      const result=await this._ws('switch_preset_duplicate_resolve',{match_id:matchId,decision});
      if(!result||result.decision!==decision)throw Error(this._t("Recipe match has changed. Refresh the library and review again."));
      if(this._guidedResult?.preset_id===result.local_id){
        if(decision==='use_official'){this._guidedResult.preset_id=result.official_id;this._guidedResult.preset=result.official;this._guidedResult.duplicate_match=null;}
        else if(this._guidedResult.duplicate_match)this._guidedResult.duplicate_match.ignored=decision==='keep_local';
      }
      if(decision==='use_official'&&this._recipeUpdateReview?.presetId===result.local_id)this._recipeUpdateReview=null;
      if(this._mode==='switch-library')await this._loadSwitchLibrary();
      else this._refreshRecipeAvailability();
      if(this._deviceId)await this._scan();
      this._message=this._t(decision==='use_official'?"Bundled recipe selected. Existing lights are unchanged.":decision==='keep_local'?"Local recipe kept. This identical match will not be suggested again.":"Recipe match reopened for review.");
    }catch(e){this._error=String(e.message||e);}
    finally{this._busy=false;this._render();}
  }
  _switchProfileMarkup(){
    const selected=this._devices.find(d=>d.id===this._deviceId);const local=this._deviceInfo?.switch_profile||selected?.switch_profile;const community=this._deviceInfo?.community_switch_profile||selected?.community_switch_profile;const available=this._deviceInfo?.community_catalog_available??selected?.community_catalog_available;const identity=local?.device||community?.device||this._deviceInfo?.fingerprint||selected?.fingerprint;
    if(!this._deviceId)return '';
    return `<div class="callout"><b>${this._html("Switch library")}</b>
      ${identity?`<div class="meta">${esc([identity.manufacturer,identity.model,identity.firmware,identity.hardware,...(identity.integrations||[])].filter(Boolean).join(' · '))}</div>`:''}
      <div><b>${this._html("Local observations")}</b></div>
      ${local?`<div>${this._html("{0} completed tests · {1} without events",{0:esc(local.test_count),1:esc(local.no_event_tests)})}</div><div>${this._html("Native double observed in {0} tests · Software pair candidates in {1} tests",{0:esc(local.native_observed_tests),1:esc(local.software_candidate_tests)})}</div>`:`<div class="meta">${this._html(identity?"No completed tests for this device profile yet.":"Product identity unavailable; tests cannot be matched to a model.")}</div>`}
      <div><b>${this._html("Community observations")}</b></div>
      ${community?`<div>${this._html("{0} reviewed reports · Native double observed in {1} · Software pair candidates in {2}",{0:esc(community.report_count),1:esc(community.native_observed_reports),2:esc(community.software_candidate_reports)})}</div>
        ${community.timing_settings?.length?`<div class="meta">${this._html("Candidate test settings (window / minimum gap): {0} ms",{0:esc(community.timing_settings.map(t=>t.window_ms+'/'+t.gap_ms).join(' · '))})}${community.timing_settings_count>community.timing_settings.length?'…':''}</div>`:''}
        ${community.pair_gap_range_ms?`<div class="meta">${this._html("Observed candidate pair gaps: {0}–{1} ms",{0:esc(community.pair_gap_range_ms[0]),1:esc(community.pair_gap_range_ms[1])})}</div>`:''}
        ${community.possible_momentary_edges?.length?`<div class="meta">${this._html("Possible momentary press edges: {0}",{0:esc(community.possible_momentary_edges.map(e=>e.toUpperCase()).join(', '))})}</div>`:''}
        ${community.standard_action_patterns?.length?`<div class="meta">${this._html("Observed standard actions: {0}",{0:esc(community.standard_action_patterns.join(', '))})}</div>`:''}
        ${Object.keys(community.observed_modes||{}).length?`<div class="meta">${this._html("Observed device modes: {0}",{0:esc(Object.entries(community.observed_modes).map(([k,v])=>k+': '+v.join(', ')).join(' · '))})}</div>`:''}
        ${community.source_ids?.length?`<div class="meta">${this._html("Review references: {0}",{0:esc(community.source_ids.join(', '))})}</div>`:''}
        <small>${this._html("Reviewed reports are submitted observations, not independent devices or proof of support. No settings are applied automatically.")}</small>`:`<div class="meta">${available===false?this._html("Community catalog unavailable. Local learning still works."):this._html("No matching community profile in this release.")}</div>`}
      ${identity?`<small>${this._html("Matches reported model, revisions and integration. Wiring and device mode may differ; verify before applying settings.")}</small>`:''}</div>`;
  }
  _rememberSwitchProfile(profile,deviceId){if(!profile)return;if(this._deviceInfo&&this._deviceId===deviceId)this._deviceInfo.switch_profile=profile;const key=d=>JSON.stringify([d?.manufacturer,d?.model,d?.model_id,d?.hardware,d?.firmware,...(d?.integrations||[])].map(v=>String(v||'').toLowerCase()));for(const device of this._devices)if(device.id===deviceId||(device.fingerprint&&key(device.fingerprint)===key(profile.device)))device.switch_profile=profile;}
  _doubleTestMarkup(){const report=this._doubleTest;if(!report)return '';return `<div class="card"><h3>${this._html("Double-tap test results")}</h3><div class="meta">${this._html("Window: {0} ms · Minimum gap: {1} ms",{0:esc(report.window_ms),1:esc(report.gap_ms)})}</div><p class="hint">${this._html("Native events and software pairs are separate observations. Do not add the counts; one physical gesture may appear in both or on multiple transports.")}</p>${!(report.rows||[]).length?`<div class="empty">${this._html("No input events observed yet.")}</div>`:report.rows.map(r=>`<div class="auto-row"><b>${esc(this._sourceTitle(r.input))} · ${esc(r.input.kind)}</b>${r.edge?`<small>${this._html("Press interpretation: {0}",{0:esc(r.edge==='both'?this._t("Latching switch – both edges"):r.edge==='on'?this._t("Momentary button – ON press"):this._t("Momentary button – OFF press"))})}${!r.edge_known?' · '+this._html("Unconfirmed – compare interpretations"):''}</small>`:''}<span>${this._html("Native double-type events: {0} · Software pairs: {1}",{0:esc(r.native_count),1:esc(r.software_count)})}</span>${r.native_actions?.length?`<small>${this._html("Native actions: {0}",{0:esc(r.native_actions.join(', '))})}</small>`:''}<small>${this._html("Recognized pair gaps: {0} ms · Ignored edges or duplicates: {1}",{0:esc(r.gaps_ms.join(', ')||'—'),1:esc(r.ignored_count)})}</small><small>${this._html("Observed: {0}",{0:esc(r.actions.join(' → '))})}</small>${r.edge==='both'?`<small>${this._html("Both edges can count a momentary release as a press; select the correct edge before relying on this result.")}</small>`:''}</div>`).join('')}<p class="hint">${this._html("No native event observed is not proof that the device lacks native double tap. This timing preview does not test rule conditions or switch outputs.")}</p></div>`;}
  _periodSettings(scope){if(scope==='starter')return this._starter();return scope==='shared'?this._sharedProfiles[this._editPreset]?.settings:this._draft;}
  _periodChanged(scope){if(scope==='starter'){this._render();return;}if(scope==='shared')this._markSharedDirty();else this._dirty=true;this._render();}
  _typePicker(){const d=this._draft,t=this._lightingType(d);return `<div class="card"><h2>${this._html("Lighting type")}</h2>${this._field('lighting_type',this._t("Wiring type"),'select',{choices:LIGHTING_TYPES.map(([v,n])=>[v,this._t(n)])})}${this._wiringPreview()}<p class="small">${this._html("Changing type never removes existing entities automatically. Resolve incompatible outputs before saving.")}</p>${(d.lighting_type!=='auto'&&((t==='SMART_RELAY_NORMAL_LIGHT'&&(d.lights.length||!d.relay_outputs.length))||(t==='SMART_RELAY_SMART_LIGHT'&&(!d.lights.length||!d.relay_outputs.length))||(['DIRECT_CONNECT_SMART_LIGHT','SMART_LIGHT_WITH_NORMAL_SWITCH'].includes(t)&&(!d.lights.length||d.relay_outputs.length))))?`<div class="alert">${this._html("Output selection does not yet match this lighting type. Adjust Outputs before saving.")}</div>`:''}</div>`;}
  _schedulePreview(v,bulbs=true){if(v.schedule_periods?.length)return this._namedSchedulePreview(v,bulbs);if(v.schedule_interpolation==='linear'&&v.schedule_mode!=='illuminance'){
    const rows=['sun','sun_binary'].includes(v.schedule_mode)?this._solarRows(v):this._chartRows(v);
    return this._namedSchedulePreview({...v,schedule_periods:rows},bulbs);
  }
  if(this._solar&&['sun','sun_binary'].includes(v.schedule_mode))return this._namedSchedulePreview({...v,schedule_periods:this._solarRows(v)},bulbs);const periods=['day','evening','night'].sort((a,b)=>String(v[a+'_start']).localeCompare(String(v[b+'_start'])));const mode=v.schedule_mode||'fixed';const rows=mode==='illuminance'?[['day','> '+(v.schedule_high??200)+' lx'],['evening',(v.schedule_low??20)+' – '+(v.schedule_high??200)+' lx'],['night','< '+(v.schedule_low??20)+' lx']]:mode==='fixed'?periods.map((p,i)=>[p,String(v[p+'_start']||'').slice(0,5)+' – '+String(v[periods[(i+1)%3]+'_start']||'').slice(0,5)+(i===2?this._t(" (+1 day)"):'')]):mode==='sun_binary'?[['day',this._t("Sun above horizon")],['night',this._t("Sun below horizon")]]:[['day',this._t("Sun above horizon")],['evening',this._t("Sun below horizon · ")+String(v.evening_start).slice(0,5)+' – '+String(v.night_start).slice(0,5)],['night',this._t("Other time below horizon")]];return `<div class="scheme-preview">${rows.map(([p,range])=>`<div class="scheme-period"><b>${esc(this._t(p.charAt(0).toUpperCase()+p.slice(1)))}</b><span>${esc(range)}</span>${bulbs?`<strong>${esc(v[p+'_brightness'])}%</strong>${v.set_color_temperature!==false?`<small>${esc(v[p+'_kelvin'])} K</small>`:''}`:`<small>${this._html("ON / OFF only")}</small>`}</div>`).join('')}</div>`;}

  _fadeName(method){return ({native:this._t("Native fade"),hybrid:this._t("Dim then OFF"),two_step:this._t("Start low, then fade"),software:this._t("Software steps"),instant:this._t("Instant"),already_off:this._t("Already OFF"),timed_steps:this._t("Timed software steps"),delayed_off:this._t("Wait then OFF")})[method]||method;}
  _fadePreview(z,id,on,profiles=this._sharedProfiles){const {settings,preset}=this._effectiveFadeSettings(z,profiles);const t=settings.per_light?.[id]||{},own=t.fade_strategy&&t.fade_strategy!=='auto',configured=own?t.fade_strategy:settings.fade_strategy||'auto';let method=configured==='auto'?(on?'native':'hybrid'):configured;const v=t[on?'fade_in':'fade_out'];let seconds=Number(v!=null&&v>=0?v:settings[on?'fade_in':'fade_out']||0);const st=this._hass?.states?.[id],a=st?.attributes||{},known=['on','off'].includes(st?.state);const modes=Array.isArray(a.supported_color_modes)?a.supported_color_modes.filter(m=>['onoff','brightness','color_temp','hs','xy','rgb','rgbw','rgbww','white'].includes(m)):[],dim=t.cap_brightness??(modes.length?modes.some(m=>m!=='onoff'):Number.isFinite(a.brightness)&&a.brightness>0&&a.brightness<=255),transition=t.cap_transition??!!(Number(a.supported_features||0)&32);let reason=own?this._t("Individual light"):preset?this._t("Lighting scheme: ")+preset:this._t("Zone default");if(configured==='auto')reason+=this._t(" · automatic");if(!known)return {method,seconds,reason,known:false};if(method==='instant'||seconds<=0){method='instant';seconds=0;reason+=this._t(" · zero duration / instant");}else if(!transition&&!(method==='software'&&dim)){method='instant';seconds=0;reason+=this._t(" · no usable transition support");}else if(method==='software'&&!dim){method='native';reason+=this._t(" · software requires dimming");}else if(!on&&['hybrid','two_step'].includes(method)){method=dim?'hybrid':'native';if(!dim)reason+=this._t(" · no brightness control");}else if(on&&method==='two_step'&&(!dim||st.state==='on')){method='native';reason+=this._t(" · already ON or no brightness control");}else if(on&&method==='hybrid')method='native';return {method,seconds,reason,known:true};}
  _fadePreviewMarkup(z,only=null,profiles=this._sharedProfiles){if(!z)return '';const ids=only?[only]:(z.lights||[]);if(!ids.length)return `<span class="small">${this._html("No dimmable light outputs configured. Relays switch ON/OFF.")}</span>`;const a=this._liveData(z).a;return ids.map(id=>{const on=this._fadePreview(z,id,true,profiles),off=this._fadePreview(z,id,false,profiles),last=a.last_fade_decisions?.[id];const fmt=d=>this._fadeName(d.method)+' · '+d.seconds+' s'+(!d.known?this._t(" (capabilities unknown)"):'');return `<div class="auto-row"><b>${esc(this._entityName(id))}</b><span>${this._html("ON: {1} · OFF: {2}",{1:(esc(fmt(on))),2:(esc(fmt(off)))})}</span><small>${esc(on.reason===off.reason?on.reason:this._t("ON: ")+on.reason+this._t("; OFF: ")+off.reason)}</small>${last?`<small>${this._html("Last runtime selection: {0} · {1} · {2} s · {3} · {4}",{0:(esc(last.direction.toUpperCase())),1:(esc(this._fadeName(last.method))),2:(esc(last.seconds)),3:(esc(last.reason)),4:(esc(new Date(last.at).toLocaleTimeString()))})}</small>`:`<small>${this._html("No runtime selection recorded yet.")}</small>`}</div>`;}).join('');}
  _gesturePreview(r){if(!r||!['double_auto','double_software','double_native','double'].includes(r.trigger?.gesture))return '';const t=r.trigger,s=(this._draft.sources||[]).find(x=>this._sourceId(x)===t.source),mode=t.gesture;const a=this._liveData(this._draft).a,last=a.last_gesture_decisions?.[r.id];let text=mode==='double_native'?this._t("Only a learned native double event is accepted."):mode==='double_software'?this._t("Only two ordinary presses are accepted."):s?.kind==='entity'?this._t("State input: software detection; a state change does not carry a native double event."):this._t("Native double or two ordinary presses; whichever is received and recognized. Native support is not guaranteed by this setting.");if(mode!=='double_native')text+=this._t(" Window {0} ms.",{0:(this._draft.double_press_window_ms??650)});if(s?.kind==='entity'&&(!s.press_edge||s.press_edge==='both'))text+=this._t(" Both edges count: for momentary buttons select the active press edge to avoid counting releases.");return `<div class="auto-row"><b>${this._html("Effective gesture policy")}</b><span>${esc(text)}</span><small>${last?this._t("Last runtime selection: ")+esc(last.method==='native'?this._t("Native device event"):this._t("Software double tap"))+' · '+(last.accepted?this._t("Rule accepted"):this._t("Rule rejected / blocked"))+' · '+esc(new Date(last.at).toLocaleTimeString()):this._t("No runtime selection recorded yet.")}</small></div>`;}
  _updateAutomatic(){const root=this.shadowRoot;if(!root)return;for(const el of root.querySelectorAll('[data-auto-fade]')){const html=this._fadePreviewMarkup(this._draft,el.dataset.autoFade||null);this._patchPreview(el,html);}for(const el of root.querySelectorAll('[data-auto-gesture]')){const html=this._gesturePreview(this._draft?.rules?.[Number(el.dataset.autoGesture)]);this._patchPreview(el,html);el.hidden=!html;}for(const el of root.querySelectorAll('[data-auto-preset]')){const p=this._sharedProfiles[this._editPreset];const html=p?this._zones.filter(z=>(p.targets||[]).includes(z.key)).map(z=>`<div class="auto-row"><b>${esc(z.name)}</b>${this._fadePreviewMarkup(z,null,this._sharedProfiles)}</div>`).join('')||this._t("Select target lights to preview."):'';this._patchPreview(el,html);}}
  _field(k,title,type='text',opts={}){
    const value=this._draft?.[k]??'';
    if(type==='check')return `<div class="field check"><input type="checkbox" data-field="${k}" ${value?'checked':''} id="id-${k}"><label for="id-${k}">${esc(title)}</label></div>`;
    if(type==='select')return `<div class="field"><label>${esc(title)}</label><select data-field="${k}">${(opts.choices||(SELECTS[k]||[]).map(([v,n])=>[v,this._t(n)])).map(([v,n])=>`<option value="${esc(v)}" ${v===value?'selected':''}>${esc(n)}</option>`).join('')}</select></div>`;
    const attrs=type==='number'?`min="${opts.min??0}" max="${opts.max??100000}" step="${opts.step??1}"`:'';
    return `<div class="field"><label>${esc(title)}</label><input data-field="${k}" type="${type}" value="${esc(type==='time'?String(value).substring(0,5):value)}" ${attrs} ${opts.placeholder?`placeholder="${esc(opts.placeholder)}"`:''}></div>`;
  }
  _entityName(id){return this._hass?.states?.[id]?.attributes?.friendly_name||this._entityMeta[id]?.name||label(id||'');}
  _entityArea(id){return this._entityMeta[id]?.area_id||'';}
  _ownedOutputs(){return new Set(this._entries.flatMap(e=>(e.managed_lights||[]).flatMap(z=>[...(z.lights||[]),...(z.relay_outputs||[]),...(z.behaviors||[]).map(r=>r.target)].filter(Boolean))));}
  _visibilityLabel(entity){if(!this._entityMeta[entity])return `<span class="small">${this._html("Visibility unknown")}</span>`;const h=this._entityMeta[entity]?.hidden_by;return h?`<span class="tag" title="${this._html("Hidden in HA ({0})",{0:(esc(h))})}">${this._html("Hidden in HA")}</span>`:`<span class="small">${this._html("Visible in HA")}</span>`;}
  _entityPicker(id,domains,selected='',attrs='',restrict=null){
    const doms=Array.isArray(domains)?domains:[domains];
    const states=this._hass?.states||{};
    const ids=[...new Set([...Object.keys(states),...Object.keys(this._entityMeta),...(selected?[selected]:[])])].filter(x=>(doms.some(d=>x.startsWith(d+'.'))&&!this._entityMeta[x]?.disabled_by&&(!restrict||restrict.includes(x)))||x===selected);
    ids.sort((a,b)=>this._entityName(a).localeCompare(this._entityName(b))||a.localeCompare(b));
    const owned=this._ownedOutputs();for(const x of [...(this._draft?.lights||[]),...(this._draft?.relay_outputs||[])])owned.add(x);
    const options=ids.filter(x=>x===selected||!['add-light','add-relay'].includes(id)||(!owned.has(x)&&this._entityMeta[x]?.platform!=='lightlayer')).map(x=>({value:x,title:this._entityName(x)+' · '+x+(this._entityMeta[x]?.hidden_by?this._t(" · Hidden in HA"):''),area:this._entityArea(x),domain:x.split('.')[0],state:states[x]?.state||'unavailable'}));
    const markup=this._picker(id,options,selected,attrs,doms.length>1,true);
    if(!attrs||!this._draft||this._mode!=='zone')return markup;
    return markup+`<button class="quick-link" type="button" data-picker-info ${selected?'':'hidden'}>${this._html("Open HA entity details")} ↗</button>`;
  }
  _triggerStates(id,previous=''){
    const e=this._hass?.states?.[id], a=e?.attributes||{}, domain=(id||'').split('.')[0];
    const known={switch:['on','off'],light:['on','off'],binary_sensor:['on','off'],input_boolean:['on','off'],person:['home','not_home'],device_tracker:['home','not_home'],sun:['above_horizon','below_horizon'],cover:['open','closed','opening','closing'],lock:['locked','unlocked','locking','unlocking','jammed'],climate:a.hvac_modes||[],alarm_control_panel:['disarmed','armed_home','armed_away','armed_night','armed_vacation','armed_custom_bypass','pending','arming','disarming','triggered'],vacuum:['cleaning','docked','paused','idle','returning','error'],media_player:['on','off','idle','playing','paused','standby','buffering']};
    return [...new Set([...(known[domain]||[]),...(Array.isArray(a.options)?a.options:[]),e?.state,previous].filter(v=>typeof v==='string'&&v&&!['unknown','unavailable'].includes(v)))];
  }
  _stateInput(title,value,id,attrs){return `<div class="field"><label>${esc(title)}</label><div class="state-combo"><div class="state-combo-row"><input ${attrs} data-state-combo role="combobox" aria-autocomplete="list" aria-expanded="false" aria-label="${esc(title)}" value="${esc(id?value||'':'')}" placeholder="${this._html(id?"Choose or enter state":"Select entity")}" autocomplete="off" ${id?'':'disabled'}><button type="button" class="picker-toggle" ${id?'':'disabled'} data-state-toggle aria-label="${this._html("Show choices")}" tabindex="-1">▾</button></div><div class="combo-results" role="listbox" hidden>${(id?this._triggerStates(id,value):[]).map(v=>`<button type="button" role="option" tabindex="-1" data-state-choice="${esc(v)}">${esc(v)}</button>`).join('')}</div></div></div>`;}
  _bindStateCombos(){let n=0;for(const w of this.shadowRoot.querySelectorAll('.state-combo')){
    const input=w.querySelector('[data-state-combo]'),toggle=w.querySelector('[data-state-toggle]'),popup=w.querySelector('.combo-results'),buttons=[...popup.querySelectorAll('button')];let cursor=-1;
    popup.id='state-choices-'+n++;input.setAttribute('aria-controls',popup.id);buttons.forEach((b,i)=>b.id=popup.id+'-'+i);
    const rows=()=>buttons.filter(b=>!b.hidden);
    const show=(open,filter=false)=>{popup.hidden=!open;input.setAttribute('aria-expanded',String(open));cursor=-1;input.removeAttribute('aria-activedescendant');buttons.forEach(b=>{b.hidden=filter&&!fold(b.dataset.stateChoice).includes(fold(input.value));b.classList.remove('combo-active');b.setAttribute('aria-selected',String(b.dataset.stateChoice===input.value));});};
    toggle.addEventListener('pointerdown',e=>e.preventDefault());toggle.addEventListener('click',()=>{if(popup.hidden){input.focus();show(true);}else show(false);});
    input.addEventListener('focus',()=>show(true));input.addEventListener('click',()=>{if(popup.hidden)show(true);});input.addEventListener('input',()=>show(true,true));
    input.addEventListener('keydown',e=>{if(e.key==='Escape'||e.key==='Tab')show(false);else if(['ArrowDown','ArrowUp'].includes(e.key)){e.preventDefault();if(popup.hidden)show(true);const list=rows();if(list.length){cursor=cursor<0?(e.key==='ArrowDown'?0:list.length-1):(cursor+(e.key==='ArrowDown'?1:-1)+list.length)%list.length;list.forEach((b,i)=>b.classList.toggle('combo-active',i===cursor));input.setAttribute('aria-activedescendant',list[cursor].id);list[cursor].scrollIntoView({block:'nearest'});}}else if(e.key==='Enter'&&!popup.hidden){e.preventDefault();if(cursor>=0)rows()[cursor]?.click();else{show(false);input.dispatchEvent(new Event('change',{bubbles:true}));}}});
    w.addEventListener('focusout',e=>{if(!w.contains(e.relatedTarget))show(false);});
    for(const b of buttons){b.addEventListener('pointerdown',e=>e.preventDefault());b.addEventListener('click',()=>{input.value=b.dataset.stateChoice;show(false);input.dispatchEvent(new Event('change',{bubbles:true}));});}
  }}

  _picker(id,options,selected,attrs='',domainFilter=false,areaFilter=true){
    const f=this._pickerFilters[id]||{};
    const selectedOption=options.find(o=>o.value===selected);
    const areas=areaFilter?`<select data-pick-filter="area" aria-label="${this._html("Filter by HA Area")}"><option value="">${this._html("All areas")}</option><option value="__none__" ${f.area==='__none__'?'selected':''}>${this._html("Unassigned")}</option>${this._areas.map(a=>`<option value="${esc(a.id)}" ${f.area===a.id?'selected':''}>${esc(a.name)}</option>`).join('')}</select>`:'';
    const domains=[...new Set(options.map(o=>o.domain).filter(Boolean))].sort();
    const extra=areas+(domainFilter?`<select data-pick-filter="domain" aria-label="${this._html("Entity type")}"><option value="">${this._html("All types")}</option>${domains.map(d=>`<option value="${esc(d)}" ${f.domain===d?'selected':''}>${esc(d)}</option>`).join('')}</select>`:'')+(options.some(o=>o.state!==undefined)?`<select data-pick-filter="state" aria-label="${this._html("Availability and state")}">${[['',this._t("All states")],['available',this._t("Available")],['unavailable',this._t("Unavailable / unknown")],['on',this._t("ON")],['off',this._t("OFF")]].map(([v,n])=>`<option value="${v}" ${(f.state||'')===v?'selected':''}>${n}</option>`).join('')}</select>`:'');
    const active=[f.area,f.domain,f.state].filter(Boolean).length;
    const display=o=>o.title+(o.area?' · '+this._areaName(o.area):'')+(o.state?' · '+o.state:'');
    return `<div class="picker" data-picker="${esc(id)}"><div class="picker-combo"><div class="picker-combo-row"><input data-pick-filter="query" data-combo-input type="search" role="combobox" aria-autocomplete="list" aria-controls="choices-${esc(id)}" aria-expanded="false" aria-label="${this._html("Search name or ID…")}" placeholder="${this._html("Choose or search…")}" value="${esc(selectedOption?display(selectedOption):id==='add-light'?f.query||'':'')}" autocomplete="off"><button type="button" class="picker-toggle" data-combo-toggle aria-label="${this._html("Show choices")}" tabindex="-1">▾</button></div><div class="combo-results" id="choices-${esc(id)}" role="listbox" hidden></div></div><select id="${esc(id)}" ${attrs} hidden tabindex="-1" aria-hidden="true"><option value="">${this._html("Choose…")}</option>${options.map(o=>`<option value="${esc(o.value)}" data-area="${esc(o.area||'')}" data-domain="${esc(o.domain||'')}" data-state="${esc(o.state||'')}" data-search="${esc(o.search||'')}" ${o.value===selected?'selected':''}>${esc(display(o))}</option>`).join('')}</select>${extra?`<details class="picker-filters minor-details" id="filters-${esc(id)}" ${active?'open':''}><summary>${this._html("Filters{2}",{2:(active?' ('+active+this._t(" active)"):'')})}</summary><div class="picker-tools">${extra}</div></details>`:''}<span class="pick-count" aria-live="polite"></span></div>`;
  }
  _filterPicker(wrapper){const select=wrapper.querySelector('select[id]');if(!select)return;
    const filters=Object.fromEntries([...wrapper.querySelectorAll('[data-pick-filter]')].map(e=>[e.dataset.pickFilter,e.value]));
    const input=wrapper.querySelector('[data-combo-input]');
    if(!input.dataset.editing&&!(wrapper.dataset.picker==='add-light'&&!select.value))filters.query='';
    this._pickerFilters[wrapper.dataset.picker]=filters;
    const words=fold(filters.query).split(/\s+/).filter(Boolean);let count=0;const active=[filters.area,filters.domain,filters.state].filter(Boolean).length;const summary=wrapper.querySelector('.picker-filters summary');if(summary)summary.textContent=this._t("Filters")+(active?' ('+active+this._t(" active)"):'');
    for(const o of select.options){if(!o.value)continue;const available=!['unavailable','unknown',''].includes(o.dataset.state);const match=words.every(w=>fold(o.textContent+' '+o.value+' '+o.dataset.search).includes(w))&&(!filters.area||(filters.area==='__none__'?!o.dataset.area:o.dataset.area===filters.area))&&(!filters.domain||o.dataset.domain===filters.domain)&&(!filters.state||(filters.state==='available'?available:filters.state==='unavailable'?!available:o.dataset.state===filters.state));
      o.dataset.matches=match?'yes':'no';o.hidden=!match&&o.value!==select.value;o.disabled=!match&&o.value!==select.value;if(match)count++;}
    wrapper.querySelector('.pick-count').textContent=this._t("{0} match{1}{2}",{0:(count),1:(this._locale.language==='en'&&count!==1?'es':''),2:(select.value&&[...select.options].some(o=>o.value===select.value&&o.dataset.matches==='no')?this._t(" · selection retained"):'')});
  }
  _bindPicker(wrapper){
    const input=wrapper.querySelector('[data-combo-input]'),select=wrapper.querySelector('select[id]'),popup=wrapper.querySelector('.combo-results'),toggle=wrapper.querySelector('[data-combo-toggle]'),bulk=wrapper.dataset.picker==='add-light';
    if(!input||!select||!popup||!toggle)return;
    const info=wrapper.nextElementSibling;
    if(info?.hasAttribute('data-picker-info')){
      select.addEventListener('change',()=>{info.hidden=!select.value;});
      info.onclick=()=>{if(select.value)this.dispatchEvent(new CustomEvent('hass-more-info',{detail:{entityId:select.value},bubbles:true,composed:true}));};
    }
    const selectedText=()=>select.value?select.selectedOptions[0]?.textContent||'':'';
    const rows=()=>[...popup.querySelectorAll('[role="option"]')];
    let cursor=-1;
    const highlight=i=>{const list=rows();cursor=i;list.forEach((b,j)=>b.classList.toggle('combo-active',j===i));if(list[i]){input.setAttribute('aria-activedescendant',list[i].id);list[i].scrollIntoView({block:'nearest'});}else input.removeAttribute('aria-activedescendant');};
    const close=()=>{popup.hidden=true;input.setAttribute('aria-expanded','false');input.removeAttribute('aria-activedescendant');if(!bulk||select.value||!input.dataset.editing)input.value=selectedText()||(bulk?this._pickerFilters[wrapper.dataset.picker]?.query||'':'');delete input.dataset.editing;this._filterPicker(wrapper);};
    const choose=o=>{select.value=o.value;delete input.dataset.editing;input.value=selectedText();this._pickerFilters[wrapper.dataset.picker].query='';close();select.dispatchEvent(new Event('change',{bubbles:true}));};
    const show=()=>{this._filterPicker(wrapper);popup.replaceChildren();let index=0;
      for(const o of select.options){if(o.value&&o.dataset.matches!=='yes'||!o.value&&input.dataset.editing&&input.value.trim())continue;const b=document.createElement('button');b.type='button';b.tabIndex=-1;b.id=popup.id+'-'+index++;b.setAttribute('role','option');b.setAttribute('aria-selected',String(o.value===select.value));b.textContent=o.textContent;b.addEventListener('pointerdown',e=>e.preventDefault());b.addEventListener('click',()=>choose(o));popup.append(b);}
      if(!rows().length){const empty=document.createElement('div');empty.className='combo-empty';empty.textContent=this._t("No matches");popup.append(empty);}
      popup.hidden=false;input.setAttribute('aria-expanded','true');cursor=-1;input.removeAttribute('aria-activedescendant');
      const box=wrapper.querySelector('.picker-combo'),rect=box.getBoundingClientRect(),modalBody=wrapper.closest('.import-body'),editor=(modalBody||this.shadowRoot.querySelector('.editor'))?.getBoundingClientRect();
      if(modalBody){const above=Math.max(0,rect.top-Math.max(0,editor?.top??0)-5),below=Math.max(0,Math.min(window.innerHeight,editor?.bottom??window.innerHeight)-rect.bottom-5),openAbove=below<250&&above>below;popup.classList.toggle('combo-above',openAbove);popup.style.maxHeight=Math.max(42,Math.min(250,openAbove?above:below))+'px';}
      else popup.classList.toggle('combo-above',rect.bottom+250>Math.min(window.innerHeight,editor?.bottom??window.innerHeight)&&rect.top-Math.max(0,editor?.top??0)>250);
    };
    if(select.value)input.value=selectedText();
    this._filterPicker(wrapper);
    input.addEventListener('focus',()=>{input.select();show();});
    input.addEventListener('click',()=>{if(popup.hidden)show();});
    input.addEventListener('input',()=>{if(bulk)select.value='';input.dataset.editing='1';show();});
    toggle.addEventListener('pointerdown',e=>e.preventDefault());
    toggle.addEventListener('click',()=>{if(!popup.hidden){close();return;}if(this.shadowRoot.activeElement!==input)input.focus();else show();});
    input.addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();close();}else if(['ArrowDown','ArrowUp'].includes(e.key)){e.preventDefault();if(popup.hidden)show();const list=rows();if(list.length)highlight(cursor<0?(e.key==='ArrowDown'?(list[0].textContent===this._t("Choose…")&&list.length>1?1:0):list.length-1):(cursor+(e.key==='ArrowDown'?1:-1)+list.length)%list.length);}else if(e.key==='Enter'&&!popup.hidden){e.preventDefault();const list=rows();(list[cursor]||list.find(b=>b.textContent!==this._t("Choose…")))?.click();}else if(e.key==='Tab')close();});
    wrapper.addEventListener('focusout',e=>{if(!wrapper.contains(e.relatedTarget)||e.relatedTarget?.matches('[data-pick-filter]:not(input)'))close();});
    (wrapper.closest('.shell')||wrapper.closest('.import-dialog')||wrapper.parentElement)?.addEventListener('pointerdown',e=>{if(!popup.hidden&&!wrapper.contains(e.target))close();});
    wrapper.querySelectorAll('[data-pick-filter]:not(input)').forEach(x=>x.addEventListener('change',()=>{this._filterPicker(wrapper);if(!popup.hidden)show();}));
    select.addEventListener('change',()=>{delete input.dataset.editing;input.value=selectedText();this._filterPicker(wrapper);});
  }
  _entitySelector(id,domains,selected=''){return this._entityPicker(id,domains,selected);}
  _textField(k,title,domains){return `<div class="field"><label>${esc(title)}</label>${this._entitySelector('ent-'+k,domains,this._draft[k]||'')}<input type="hidden" data-entity-key="${k}"></div>`;}
  _overview(){const id=this._entry?.light_entity_ids?.[this._zoneKey],saved=!!this._zoneKey;
    return `<div class="grid cols2">${saved?`<div class="field"><label for="saved-light-name">${this._html("Light name")}</label><input id="saved-light-name" value="${esc(this._draft.name)}" readonly></div>`:this._field('name',this._t("Light name"))}${this._areaField()}</div>
      <div class="row"><div class="grow"><b>${this._html("Generated HA entity")}</b><div class="small">${id?this._haLink(id):this._html("Assigned when saved")}</div></div>${saved?`<button class="btn" data-action="own-rename" data-entity="${esc(id||'')}" ${!id||this._busy?'disabled':''}>${this._html("Rename HA entity")}</button>`:''}</div>${saved?`<p class="hint">${this._html("Use Rename HA entity to change the light name or entity ID and review dependencies without leaving this light. Save any pending light changes first.")}</p>`:''}`;
  }
  _controllerManager(){
    const count=this._entries.length,disabled=this._busy?'disabled':'';
    return `<div class="page-title"><div><span class="eyebrow">${this._html("CONFIGURATION")}</span><h1>${this._html("Configuration backups")}</h1><p>${this._html("Export your LightLayer configuration or import lights and lighting schemes from a JSON backup.")}</p></div></div>
      ${count>1?`<div class="alert"><b>${this._html("{0} controllers found.",{0:(count)})}</b> ${this._html("Choose the correct controller below before importing. To manage instances, expand Controller management.")}</div>`:
      count===0?`<div class="card"><h2>${this._html("No controller configured")}</h2><p class="hint">${this._html("Add LightLayer in Home Assistant Settings → Devices &amp; services before importing a configuration.")}</p></div>`:''}
      ${this._entries.map(e=>`<div class="card controller-card"><div class="row"><div class="grow"><h2>${esc(e.title)}</h2><div class="meta">${this._html("{1} lights · {2} lighting schemes · {3} shared behaviors",{1:(e.managed_lights?.length||0),2:(e.lighting_schemes?.length||0),3:(e.shared_behaviors?.length||0)})}</div></div>${count>1&&e.id===this._entryId?`<span class="tag">${this._html("Active controller")}</span>`:''}</div>
        <div class="backup-actions"><div class="backup-action"><h3>${this._html("Export configuration")}</h3><p class="hint">${this._html("Download a JSON copy of your lights, standalone controls, lighting schemes, shared behaviors and visibility policy.")}</p><button class="btn primary" data-action="export-controller" data-entry-id="${esc(e.id)}" ${disabled}>${this._html("Download JSON")}</button></div>
        <div class="backup-action"><h3>${this._html("Import configuration")}</h3><p class="hint">${this._html("Review new, changed and unchanged lights in your schema v4 JSON backup. Choose whether to import lighting schemes, shared behaviors and the visibility policy.")}</p><button class="btn" data-action="choose-backup" data-entry-id="${esc(e.id)}" ${disabled}>${this._html("Choose JSON file")}</button><input type="file" accept="application/json,.json" data-import-controller="${esc(e.id)}" aria-label="${this._html("Import configuration for {10}",{10:(esc(e.title))})}" hidden ${disabled}></div></div>
        <p class="small backup-note">${this._html("The controller-wide visibility policy can only be imported with a backup covering all lights. This is not a full Home Assistant restore.")}</p></div>`).join('')}
      <details class="card" id="controller-maintenance"><summary>${this._html("Controller management")}</summary><p class="hint">${this._html("Advanced maintenance of Home Assistant integration instances. These actions are not needed for normal configuration backups.")}</p>
      ${this._entries.map(e=>`<div class="row maintenance-row"><div class="grow"><b>${esc(e.title)}</b><div class="meta">${this._html("{1} lights · {2} inputs · {3}",{1:(e.managed_lights?.length||0),2:(e.managed_lights?.reduce((n,z)=>n+(z.sources?.length||0),0)||0),3:(esc(e.state||'unknown'))})}</div><code>${esc(e.id)}</code></div><div class="inline">${count>1?`<button class="btn" data-action="select-controller" data-entry-id="${esc(e.id)}" ${disabled}>${this._html("Open controller")}</button>`:''}<button class="btn danger" data-action="remove-controller" data-entry-id="${esc(e.id)}" ${disabled}>${this._html("Remove controller")}</button></div></div>`).join('')}
      <details class="minor-details" id="uninstall-instructions"><summary>${this._html("Uninstall LightLayer")}</summary><p class="hint">${this._html("Removing a controller uses Home Assistant's config-entry removal API. Export first. To uninstall the entire custom integration, remove all its entries, delete its folder under")} <code>custom_components</code>${this._html(", then restart HA. Do not edit")} <code>.storage</code> manually.</p></details></details>`;
  }
  _sleepCard(key){return `<div class="row" data-sleep-zone="${esc(key)}" style="margin:8px 0;padding:10px;border:1px solid var(--lightlayer-line);border-radius:8px" hidden><div class="grow"><b>${this._html("Timed OFF ·")} <span data-sleep-time></span></b><div class="meta" data-sleep-detail></div></div><button class="btn" data-action="cancel-sleep" data-sleep-key="${esc(key)}">${this._html("Cancel timed OFF")}</button></div>`;}
  _updateSleepStatus(){for(const el of this.shadowRoot.querySelectorAll('[data-sleep-zone]')){const id=this._entry?.light_entity_ids?.[el.dataset.sleepZone];const a=this._hass?.states?.[id]?.attributes||{};const active=a.sleep_fade_active===true;const cancelled=a.sleep_fade_status==='cancelled';const completed=a.sleep_fade_status==='completed';const failed=a.sleep_fade_status==='failed';el.hidden=!(active||cancelled||completed||failed);el.style.display=el.hidden?'none':'';const end=Date.parse(a.sleep_fade_ends_at||'');const n=Math.max(0,Math.ceil(Number.isFinite(end)?(end-Date.now())/1000:Number(a.sleep_fade_remaining_seconds)||0));el.querySelector('[data-sleep-time]').textContent=active?(n?this._t("{0}:{1} remaining",{0:(Math.floor(n/60)),1:(String(n%60).padStart(2,'0'))}):this._t("Finishing…")):cancelled?this._t("Cancelled"):failed?this._t("Failed"):this._t("Completed");el.querySelector('[data-sleep-detail]').textContent=active?(a.sleep_fade_mode==='delayed_off'?this._t("Light stays on until scheduled OFF. New control cancels it."):this._t("Brightness fades toward OFF. New control cancels it.")):cancelled?this._t("Reason: {0}",{0:(String(a.sleep_fade_cancel_reason||'manual').replaceAll('_',' '))}):failed?this._t("Check Activity history for target errors."):this._t("Last timed OFF completed.");const btn=el.querySelector('button');btn.hidden=!active;btn.style.display=active?'':'none';}}
  _wizardGo(step){if(this._busy||this._learning||!Number.isInteger(step)||step<0||step>5||!this._draft||this._zoneKey)return;const from=this._wizardStep;const failure=step>from?Array.from({length:step},(_,i)=>i).find(i=>wizardIssue(this,i,step===2)):undefined;if(failure!==undefined){this._wizardStep=failure;this._error=wizardIssue(this,failure);}else{this._wizardStep=step;this._error='';}this._render();const editor=this.shadowRoot.querySelector('.editor');if(editor)editor.scrollTop=0;this.shadowRoot.getElementById('light-wizard')?.querySelector('h2')?.focus({preventScroll:true});}
  _zoneEditor(){
    if(this._draft?.standalone)return this._standaloneEditor();
    if(this._wizardStep!=null&&!this._zoneKey)return wizardView(this,esc);
    const d=this._draft;
    const part=(id,n,title,description,render,advanced=false)=>{
      const inside=`<div class="stage-top"><span class="stage-number">${n}</span><div><h2>${title}</h2><p class="hint">${description}</p></div></div>${render}`;
      return advanced?`<details class="stage" id="${id}"><summary><span class="stage-number">${n}</span><span>${title}<small>${description}</small></span></summary><div class="stage-body">${render}</div></details>`:
        `<section class="stage" id="${id}">${inside}</section>`;
    };
    return `<button class="quick-link" data-global="lights">‹ ${this._html("Back to lights")}</button>${!this._zoneKey&&this._wizardResumeStep!=null?`<button class="btn" data-action="wizard-resume">${this._html("Return to setup wizard")}</button>`:''}<div class="page-title zone-hero"><div><span class="eyebrow">${this._html("LIGHT · {0}",{0:(this._zoneKey?'EDIT':'NEW')})}</span><h1>${esc(d.name)}</h1>
         <p>${this._html("Configure outputs, lighting scheme and behaviors.")}</p></div>
         ${this._zoneKey?`<button class="btn danger" data-action="delete-zone">${this._html("Delete light")}</button>`:''}</div>
      ${this._zoneKey?`<div class="card live-strip"><div data-live-zone="${esc(this._zoneKey)}"></div><button class="quick-link" data-action="zone-history" data-key="${esc(this._zoneKey)}">${this._html("View activity for this light ↗")}</button></div>`:''}
      ${this._sleepCard(this._zoneKey)}

      <details class="card" id="lightlayer-connections" open><summary>${this._html("Connections preview")}</summary><p class="hint">${this._html("Select a connection block to open its settings. Save the light to apply changes.")}</p><div data-draft-graph>${this._zoneGraph(d,true)}</div></details>
      <div class="jumpbar"><button class="btn jump" data-scroll="lightlayer-identity">${this._html("Entity")}</button><button class="btn jump" data-scroll="lightlayer-inputs">${this._html("Switch")}</button><button class="btn jump" data-scroll="lightlayer-outputs">${this._html("Light")}</button><button class="btn jump" data-scroll="lightlayer-behavior">${this._html("Scheme")}</button><button class="btn jump" data-scroll="lightlayer-behaviors">${this._html("Behaviors")}</button><button class="btn jump" data-scroll="lightlayer-advanced">${this._html("Advanced")}</button></div>
      ${part('lightlayer-identity','1',this._t("Entity"),this._t("Name, generated HA entity and room."),this._overview()+this._lightPresetControls())}
      ${part('lightlayer-inputs','2',this._t("Switch"),this._t("Link the switch or button that sends commands. It does not have to be the relay supplying power to the light."),(this._zoneKey&&this._hass?.user?.is_admin?`<button class="quick-link" data-action="press-history">${this._html("Press timing")}</button>`:'')+this._inputs()+(this._inputLearningCurrent()?'':this._capabilityProgressMarkup()+this._doubleTestMarkup()+this._calibrationMarkup()))}
      ${part('lightlayer-outputs','3',this._t("Light"),this._t("Wiring type, bulbs and the relay supplying power to this light."),this._targets())}
      ${part('lightlayer-behavior','4',this._t("Lighting scheme"),this._t("Choose a reusable central scheme or independent settings for this light."),this._profiles())}
      ${this._behaviorEditor(this._defaultWhenMarkup(d))}
      ${part('lightlayer-advanced','6',this._t("Advanced"),this._t("Input reliability, startup recovery, gestures and diagnostic state."),this._advanced()+this._field('expose_runtime',this._t("Expose behavior status in Home Assistant"),'check')+this._diagnostics(),true)}
      <div class="bar"><span class="small grow">${this._dirty?this._t("● Unsaved light changes"):this._t("All light settings saved")} ${this._busy?this._t("· Saving…"):''}</span>
        <button class="btn" data-action="discard" ${!this._dirty?'disabled':''}>${this._html("Discard")}</button><button class="btn primary" data-action="save-zone" ${!this._dirty||this._busy?'disabled':''}>${this._html("Save light")}</button></div>`;
  }
  _remoteRoles(){return [...Array.from({length:8},(_,i)=>[`button_${i+1}`,this._t("Button {0}",{0:i+1})]),['button_initial',this._t("Initial press only")],...Array.from({length:3},(_,i)=>[[`wheel_${i+1}_press`,this._t("Channel {0} · Press",{0:i+1})],[`wheel_${i+1}_up`,this._t("Channel {0} · Clockwise",{0:i+1})],[`wheel_${i+1}_down`,this._t("Channel {0} · Counterclockwise",{0:i+1})]]).flat()];}
  _remoteRoleTitle(role){return this._remoteRoles().find(([v])=>v===role)?.[1]||role;}
  _matterEndpointsMarkup(info,link=false){
    if(!info)return '';
    const p=info.profile,used=new Set((this._draft?.sources||[]).map(s=>s.entity_id));
    return `<div class="meta">${esc([info.vendor,info.model,info.firmware].filter(Boolean).join(' · '))}</div>
    ${p?`<p class="hint">${esc(p.model)} · <a href="${esc(p.source)}" target="_blank" rel="noopener noreferrer">${this._html("Documentation")}</a> · ${this._html("Not physically verified")}</p>`:''}
    ${p?.layout==='wheel'&&!info.layout_documented?`<p class="hint">${this._html("Firmware or endpoint layout differs from the documented wheel. Learn each control before linking.")}</p>`:''}
    ${(info.endpoints||[]).map(e=>`<div class="row"><div class="grow"><b>${esc(this._entityName(e.entity_id))}</b><div class="meta">${e.endpoint!==null?this._html("Endpoint {0}",{0:e.endpoint})+" · ":''}${e.role?esc(this._remoteRoleTitle(e.role))+" · ":''}${this._html(e.events.length?"Advertised by Home Assistant":"No advertised event types")}</div>${this._converterActions(e.events,12)}${!e.available?`<small>${this._html("Unavailable")}</small>`:''}</div>${link&&e.role?`<button class="btn" data-action="use-matter-mapping" data-entity="${esc(e.entity_id)}" data-role="${esc(e.role)}" ${used.has(e.entity_id)||this._learning||this._busy?'disabled':''}>${this._html(used.has(e.entity_id)?"Already linked":"Use detected mapping")}</button>`:''}</div>`).join('')}`;
  }
  _matterLibraryMarkup(){
    const data=this._library||{},models=data.matter_catalog||[];
    return `<div class="card"><h2>${this._html("Matter switch library")}</h2><p class="hint">${this._html("Live Home Assistant event capabilities and documented model references. These are not verified recipes. Existing light mappings never change automatically.")}</p><details class="minor-details" open><summary>${this._html("Documented models ({0})",{0:models.length})}</summary>${models.map(m=>`<div class="row"><div class="grow"><b>${esc(m.vendor)} · ${esc(m.model)}</b><div class="meta">${esc(m.evidence)} · ${m.firmware.length?esc(m.firmware.join(', ')):this._html("Firmware not specified")}</div>${this._converterActions(m.events,12)}<a href="${esc(m.source)}" target="_blank" rel="noopener noreferrer">${this._html("Documentation")}</a></div></div>`).join('')}</details></div>`;
  }
  _remoteMarkup(){
    if(!this._deviceInfo?.matter_event_entities?.length)return '';
    const profile=this._deviceInfo.matter_profile,model=profile?.profile;
    const roles=this._remoteRoles();
    const options=roles.filter(([r])=>model?.layout==='wheel'?r.startsWith('wheel_'):model?.layout==='buttons'?r==='button_initial'||(r.startsWith('button_')&&Number(r.split('_')[1])<=model.controls):true);
    const used=new Set((this._draft.sources||[]).map(s=>s.entity_id));
    const known=[...new Map(this._zones.flatMap(z=>z.sources||[]).filter(s=>s.remote_role&&s.device_id===this._deviceId&&!used.has(s.entity_id)&&this._deviceInfo.matter_event_entities.includes(s.entity_id)).map(s=>[s.entity_id,s])).values()];
    return `<div class="card"><h3>${this._html("Matter controls")}</h3>${this._matterEndpointsMarkup(profile,true)}<details class="minor-details" ${this._learning||!profile?.endpoints?.some(e=>e.role)?'open':''}><summary>${this._html("Matter remote learning")}</summary><p class="hint">${this._html("Select the physical control, then press once or move one wheel notch twice, with a pause between each. Select the wheel's channel on the remote first.")}</p>
    <div class="list-add"><select id="matter-remote-role" aria-label="${this._html("Physical control")}" ${this._learning?'disabled':''}>${options.map(([role,name])=>`<option value="${role}" ${this._remoteRole===role?'selected':''}>${esc(name)}</option>`).join('')}</select><button class="btn primary" data-action="learn-remote" ${this._learning?'disabled':''}>${this._html("Learn control")}</button></div>
    ${this._learning&&this._remoteRole?`<p><b>${esc(this._remoteRoleTitle(this._remoteRole))}</b> · ${this._html("Use detected input when two separate events have arrived.")}</p>`:''}</details>
    ${known.length?`<p class="small">${this._html("Reuse controls learned on another light")}</p>${known.map(s=>`<div class="row"><span class="grow">${esc(this._remoteRoleTitle(s.remote_role))} · ${esc(this._entityName(s.entity_id))}</span><button class="btn" data-action="reuse-remote" data-entity="${esc(s.entity_id)}" ${this._learning?'disabled':''}>${this._html("Link")}</button></div>`).join('')}`:''}
    <p class="hint">${this._draft.standalone?this._html("Matter controls report native clicks and rotation events."):this._html("Native Matter clicks and rotation batches are independent. Wheel changes only affect lights that are on. Fast rotation may be reported in batches or missed by Home Assistant.")}</p></div>`;
  }
  _linkRemote(s){
    if(!s?.remote_role||!this._draft||this._draft.sources.some(x=>x.entity_id===s.entity_id))return false;
    if(this._draft.sources.length>=30||!this._draft.standalone&&(this._draft.rules||[]).length>=40){this._error=this._t("Input or rule limit reached.");return false;}
    this._draft.sources.push({...s});this._draft.rules??=[];
    if(this._draft.standalone){this._dirty=true;return true;}
    const rotate=/_up$|_down$/.test(s.remote_role);
    const action=rotate?{type:'brightness_step',step_pct:s.remote_role.endsWith('_up')?5:-5}:{type:'toggle'};
    this._draft.rules.push({id:'',name:this._remoteRoleTitle(s.remote_role),enabled:true,trigger:{type:'input',source:this._sourceId(s),gesture:rotate?'rotate':'toggle'},action,when:{period:'any',light_state:'any',cooldown:0,home_mode:'any'}});
    this._dirty=true;return true;
  }
  _controlProfile(source){if(!source)return null;const id=this._sourceId(source);return [...(this._controlProfiles||[])].reverse().find(p=>[p.source,p.hold_source,p.release_source,...Object.values(p.bindings||{})].filter(Boolean).some(s=>this._sourceId(s)===id))||null;}
  _capabilityStatus(source,key,profile=this._controlProfile(source)){
    if(profile?.capabilities?.[key])return profile.capabilities[key];
    const wheel=source?.remote_role&&/_up$|_down$/.test(source.remote_role);
    if(source?.kind==='tasmota_action'&&['triple','rotate'].includes(key))return 'unavailable';
    if(wheel&&key!=='rotate'||!wheel&&key==='rotate'||source?.kind==='entity'&&['hold','release','triple','double'].includes(key))return 'unavailable';
    if(source?.remote_role){
      const events=this._hass?.states?.[source.entity_id]?.attributes?.event_types;
      if(Array.isArray(events)&&events.length){
        const initial=source.remote_role==='button_initial';
        const expected={single:initial?'initial_press':'multi_press_1',double:initial?null:'multi_press_2',triple:initial?null:'multi_press_3',hold:initial?null:'long_press',release:initial?null:'long_release',rotate:'multi_press_1'};
        return events.includes(expected[key])?'advertised':'unavailable';
      }
      if(source.remote_role==='button_initial'&&key!=='single')return 'unavailable';
    }
    return 'not_tested';
  }
  _capabilityLabel(status){return ({advertised:this._t("Advertised"),detected:this._t("Detected"),unavailable:this._t("Unavailable"),not_detected:this._t("Not detected"),not_tested:this._t("Not tested")})[status]||this._t("Not tested");}
  _capabilityRows(source,profile=this._controlProfile(source)){
    const labels=[['single',this._t("Single press")],['double',this._t("Native double press")],['triple',this._t("Triple press")],['hold',this._t("Long press")],['release',this._t("Release")],['rotate',this._t("Wheel rotation")]];
    return labels.map(([key,title])=>{const state=this._capabilityStatus(source,key,profile);return `<div class="row"><span class="grow">${esc(title)}</span><small class="${state==='detected'?'':'meta'}" data-capability="${key}" data-status="${esc(state)}">${esc(this._capabilityLabel(state))}</small></div>`;}).join('');
  }
  _physicalInputGroups(sources){
    return this._inputGroups([...new Map(sources.map(x=>[this._sourceId(x),x])).values()]).map(group=>{
      const items=group.items.map(x=>x.source),first=items[0],endpoint=group.key.startsWith('gesture|')?group.key.split('|').at(-1):'';
      const channel=String(first.subtype||first.event_type||'').match(/(?:^|[_-])(?:l|ch|channel|relay)[_-]?(\d+)(?:$|[_-])/i);
      const name=this._graphDeviceName(first);
      const control=first.remote_role?this._remoteRoleTitle(first.remote_role):first.button?this._t("Button ")+first.button:channel?this._t("Channel {0}",{0:channel[1]}):endpoint&&endpoint!=='multi_press'?endpoint:'';
      // Keep arbitrary named actions distinct. Only recognized gesture families can be combined safely.
      const suffix=control||(!group.key.startsWith('gesture|')&&!first.entity_id&&!first.remote_role&&first.subtype?first.subtype:'');
      const owners=[...new Set(this._ruleSources.filter(r=>items.some(x=>this._sourceId(x)===r.id)).map(r=>r.zone))];
      return {key:group.key,items,value:this._sourceId(first),title:[name,suffix,...(owners.length&& !owners.includes(name)?[owners.join(', ')]:[])].filter(Boolean).join(' · '),search:items.map(x=>this._sourceTitle(x)+' '+this._sourceId(x)).join(' ')};
    }).sort((a,b)=>a.title.localeCompare(b.title));
  }
  _physicalGroup(sources,id){return this._physicalInputGroups(sources).find(g=>g.items.some(x=>this._sourceId(x)===id));}
  _physicalGestureSources(group,gesture,shared=false){
    if(!group)return [];
    const intended=gesture==='double_native'?'double':gesture;
    return group.items.filter(source=>{
      const kind=source.kind,role=source.remote_role,action=source.event_type||source.subtype||'',intent=this._gestureIntent(source);
      if(role){
        if(/_up$|_down$/.test(role))return gesture==='rotate';
        if(role==='button_initial')return gesture==='toggle';
        return gesture==='toggle'||['double','double_native','triple','long','release'].includes(gesture)&&this._capabilityStatus(source,({double:'double',double_native:'double',long:'hold'})[gesture]||gesture)!=='unavailable';
      }
      if(kind==='entity'){
        const follow=this._draft?.entity_behavior==='follow';
        if(!shared&&!follow&&gesture==='long')return source.long_press_ms>0&&['on','off'].includes(source.press_edge);
        // State inputs are decoded using each runtime target's state-input mode.
        if(shared){const targets=this._zones.filter(z=>this._ruleKeys(this._sharedRules[this._editRule]).includes(z.key));return gesture==='any'||targets.length>0&&(targets.every(z=>z.entity_behavior==='follow')?['on','off'].includes(gesture):targets.every(z=>z.entity_behavior!=='follow')&&gesture==='toggle');}
        return follow?['on','off','toggle','double_auto','double_software'].includes(gesture):['toggle','double_auto','double_software'].includes(gesture);
      }
      if(kind==='event'&&!action){
        const intents=this._eventGestureIntents(source),known=intents.length?intents:action?[this._gestureIntent(source)]:[];
        if(['double_auto','double_software'].includes(gesture))return !shared&&known.some(g=>['toggle','on','off'].includes(g));
        if(gesture==='toggle'&&!shared)return known.some(g=>['toggle','on','off'].includes(g));
        return known.includes(intended);
      }
      if(gesture==='double_auto'&&intent==='double')return !shared;
      if(['double_auto','double_software'].includes(gesture))return !shared&&kind!=='tasmota_action'&&['toggle','on','off'].includes(intent);
      if(gesture==='toggle'&&!shared)return ['toggle','on','off'].includes(intent);
      return intended===intent;
    });
  }
  _physicalGestureChoices(group,current,shared=false,sourceId=''){
    if(!group)return current?[[current,this._bindingGestureLabel(current,shared)+' · '+this._t("Unavailable"),true]]:[['',this._t("Select physical input"),true]];
    const choices=[['toggle',this._t(shared?"Single press":"Single press (toggle / ON / OFF)")],['on',this._t("ON")],['off',this._t("OFF")],...(shared?[['double',this._t("Double tap (device event)")]]:[['double_auto',this._t("Double tap (automatic)")],['double_software',this._t("Double tap (software)")],['double_native',this._t("Double tap (device event)")],...(current==='double'?[['double',this._t("Double tap (device event)")]]:[])]),['triple',this._t("Triple press")],['long',this._t("Long press")],['release',this._t("Release")],['rotate',this._t("Wheel rotation")]];
    const result=choices.filter(([g])=>this._physicalGestureSources(group,g,shared).length).map(([g,title])=>{const remote=group.items.find(x=>x.remote_role),cap=({toggle:'single',double:'double',double_native:'double',triple:'triple',long:'hold',release:'release',rotate:'rotate'})[g];return [g,remote&&cap?title+' · '+this._capabilityLabel(this._capabilityStatus(remote,cap)):title];});
    if(!result.length||current==='any'||group.items.some(x=>x.kind==='event'&&!x.event_type&&!x.subtype)||shared&&group.items.some(x=>x.kind==='entity')){
      const source=group.items.find(x=>this._sourceId(x)===sourceId)||group.items[0];
      const name=this._t("Any")+(group.items.length>1?' · '+this._gestureTitle(({double:'double_native'})[this._gestureIntent(source)]||this._gestureIntent(source)):'');
      result.push(['any',name]);
    }
    if(current&&!result.some(([g])=>g===current))result.push([current,(choices.find(([g])=>g===current)?.[1]||current)+' · '+this._t("Unavailable"),true]);
    return result;
  }
  _setPhysicalTrigger(trigger,sources,shared,key,value){
    const group=this._physicalGroup(sources,key==='source'?value:trigger.source);
    if(!group){if(key==='source')trigger.source=value||'';return;}
    const current=key==='gesture'?value:trigger.gesture;
    const choices=this._physicalGestureChoices(group,key==='source'?'':current,shared,trigger.source);
    const gesture=key==='gesture'?value:current||choices.find(([, ,disabled])=>!disabled)?.[0]||'';
    const candidates=gesture==='any'?group.items:this._physicalGestureSources(group,gesture,shared);
    if(!candidates.length){if(key==='source'){trigger.source=value;trigger.gesture=gesture;}return;}
    const existing=candidates.find(x=>this._sourceId(x)===trigger.source);
    // Prefer a real ordinary toggle source over a sibling ON/OFF source.
    const preferred=gesture==='toggle'?candidates.find(x=>this._gestureIntent(x)==='toggle'):null;
    trigger.source=this._sourceId(existing||preferred||candidates[0]);trigger.gesture=gesture;
  }
  _newPhysicalTrigger(sources,shared){
    const trigger={type:'input',source:'',gesture:''};if(sources.length)this._setPhysicalTrigger(trigger,sources,shared,'source',this._sourceId(sources[0]));return trigger;
  }
  _physicalInputField(id,label,trigger,sources,attrs){
    const groups=this._physicalInputGroups(sources),group=groups.find(g=>g.items.some(x=>this._sourceId(x)===trigger.source));
    if(!groups.length)return `<div class="callout">${this._draft?.standalone?this._html("Link a button or remote first."):this._html("No physical input linked. Link one in a light or select another trigger.")}</div>`;
    const options=groups.map(({value,title,search})=>({value,title,search}));
    return `<div class="field"><label>${esc(label)}</label>${this._picker(id,options,group?.value||'',attrs,false,false)}</div>`;
  }
  _physicalInputWarning(group,trigger,shared){
    if(!group&&this._draft?.standalone)return '';
    if(!group)return `<p class="hint binding-problem">${this._html("The previously linked input is no longer available. Save to review compatible replacements.")}</p>`;
    if(!trigger.source||!trigger.gesture||trigger.gesture==='any')return '';
    const candidates=this._physicalGestureSources(group,trigger.gesture,shared);
    if(candidates.some(x=>this._sourceId(x)===trigger.source))return '';
    if(!shared&&['double','double_native','double_auto','double_software'].includes(trigger.gesture)&&candidates.length)return '';
    return `<p class="hint">${this._html("The saved gesture does not match the linked event. Reselect the physical input or choose a supported gesture to update the mapping.")}</p>`;
  }
  _canHoldDim(){const ids=this._draft?.lights||[];return ids.some(id=>{const modes=this._hass?.states?.[id]?.attributes?.supported_color_modes;return !Array.isArray(modes)||!modes.length||modes.some(m=>!['onoff','unknown'].includes(m));});}
  _switchCapabilitiesMarkup(source,index){
    const profile=this._controlProfile(source),canHold=!!profile?.smart_hold&&this._canHoldDim();
    return `<details class="minor-details"><summary>${this._html("Switch capabilities")}${profile?' · '+this._html("Tested"):''}</summary>${this._capabilityRows(source,profile)}
      <div class="inline"><button class="btn" data-action="test-control" data-index="${index}" ${this._learning?'disabled':''}>${this._html("Test capabilities")}</button>
      ${this._draft.standalone?'':`<button class="btn" data-action="add-smart-hold" data-index="${index}" ${!canHold||this._learning?'disabled':''}>${this._html("Add smart hold dimming")}</button>`}
      </div>
      ${!this._draft.standalone&&!canHold?`<p class="hint">${esc(this._smartHoldHint(source))}</p>`:''}</details>`;
  }
  _linkControlBindings(bindings){
    const sources=this._draft.sources, additions=[];
    for(const s of bindings.filter(Boolean))if(![...sources,...additions].some(x=>this._sourceId(x)===this._sourceId(s)))additions.push({...s});
    if(sources.length+additions.length>30){this._error=this._t("Input or rule limit reached.");return false;}
    for(const source of additions)this._inheritGestureSettings(source,sources.filter(s=>this._inputGroupKey(s)===this._inputGroupKey(source)));
    sources.push(...additions);this._dirty=true;return true;
  }
  _smartHoldProfile(trigger){
    if(trigger?.type!=='input'||trigger.gesture!=='long'||!this._canHoldDim())return null;
    const source=(this._draft?.sources||[]).find(s=>this._sourceId(s)===trigger.source);
    if(!source)return null;
    const profiles=[...(this._controlProfiles||[])].reverse(),group=this._inputGroupKey(source);
    // Use the newest test of this physical control, never resurrect an older
    // positive result after a newer failed test. Verified aliases are allowed.
    const p=profiles.find(p=>[p.source,p.hold_source].filter(Boolean)
      .some(s=>this._sourceId(s)===trigger.source||this._inputGroupKey(s)===group));
    return p?.smart_hold&&p.hold_source&&p.release_source?p:null;
  }
  _smartHoldHint(source){
    const p=this._controlProfile(source);
    if(!this._canHoldDim())return this._t("Smart hold needs a dimmable light.");
    if(p?.capabilities?.hold==='detected'&&p.capabilities.release==='detected'&&!p.smart_hold)return this._t("Long press and release were detected but not verified as one hold. Run the hold test again, then release after three seconds.");
    if(p?.capabilities?.hold==='detected'&&p.capabilities.release!=='detected')return this._t("Long press detected, release not verified. Test hold and release to enable continuous dimming.");
    return this._t("Smart hold needs verified hold and release events and a dimmable light.");
  }
  _smartHoldAction(profile){
    return {type:'smart_hold',release_source:this._sourceId(profile.release_source),duration_seconds:5,minimum_pct:5,off_at_minimum:true,direction:'state_full_range'};
  }
  _configureSmartHold(rule){
    const profile=this._smartHoldProfile(rule.trigger);
    if(!profile||!this._linkControlBindings([profile.hold_source,profile.release_source]))return false;
    rule.trigger.source=this._sourceId(profile.hold_source);
    rule.action=this._smartHoldAction(profile);
    return true;
  }
  _setBrightnessMode(rule,mode){
    const previous=rule.action;
    if(!['brightness_step','smart_hold'].includes(previous?.type)||!['brightness_step','smart_hold'].includes(mode)||previous.type===mode)return false;
    this._brightnessModeDrafts??=new WeakMap();
    const cache=this._brightnessModeDrafts.get(rule)||{};
    if(mode==='smart_hold'){
      if(!this._configureSmartHold(rule))return false;
      rule.action={...rule.action,...cache.smart_hold,release_source:rule.action.release_source};
      if(!cache.smart_hold&&previous.direction==='alternate')rule.action.direction='alternate';
    }else{
      rule.action=cache.brightness_step?{...cache.brightness_step}:{type:'brightness_step',step_pct:5,direction:previous.direction==='alternate'?'alternate':'increase'};
    }
    cache[previous.type]={...previous};
    this._brightnessModeDrafts.set(rule,cache);
    return true;
  }
  _brightnessModeChoices(allowHold){return [['brightness_step',this._t("Step per event")],['smart_hold',this._t("Continuous while held"),!allowHold]];}
  _addSmartHold(source){
    const profile=this._controlProfile(source);if(!profile?.smart_hold||!this._canHoldDim())return;
    if((this._draft.rules||[]).length>=40){this._error=this._t("Input or rule limit reached.");return;}
    const start=this._sourceId(profile.hold_source);
    if((this._draft.rules||[]).some(r=>r.trigger?.source===start&&r.action?.type==='smart_hold'))return;
    if(!this._linkControlBindings([profile.hold_source,profile.release_source]))return;
    this._draft.rules??=[];this._draft.rules.push({id:'',name:this._t("Smart hold dimming"),enabled:true,trigger:{type:'input',source:start,gesture:'long'},action:this._smartHoldAction(profile),when:{period:'any',light_state:'any',home_mode:'any',cooldown:0}});this._dirty=true;
  }
  _capabilityProgressMarkup(inDialog=false){
    if(!this._learning||!this._capabilitySource)return '';
    const wheel=/_up$|_down$/.test(this._capabilitySource.remote_role||'');
    const hint=wheel?this._t("Turn the selected wheel direction slowly twice."):({single:this._t("Press the selected control once, then pause. Repeat twice."),double:this._t("Double press the same control twice, with a pause."),triple:this._t("Triple press the same control twice, with a pause."),hold:this._t("Hold for about three seconds, then release. Repeat once.")})[this._learnPhase];
    return `<div class="card" id="capability-progress"><h3>${this._html("Switch capability test")} · ${esc(this._sourceTitle(this._capabilitySource))}</h3><p>${esc(hint||'')}</p><div data-learning-capability-status>${this._testMuteMarkup()}${this._capabilityRows(this._capabilitySource,this._controlTest)}</div><div class="inline">${!wheel&&this._learnPhase!=='hold'?`<button class="btn primary" data-action="capability-next">${this._html("Next test")}</button>`:''}<button class="btn" data-action="learn-stop">${this._html("Save test results")}</button>${inDialog?'':`<button class="btn" data-action="learn-cancel">${this._html("Cancel")}</button>`}</div></div>`;
  }
  _inputGroupKey(s){
    const kind=s.kind,owner=kind==='tasmota_action'?`${s.device_id||''}|${s.topic||''}`:kind==='mqtt_device'?s.device_id:kind==='z2m_action'?s.topic:kind==='event'?s.entity_id:'';
    if(!owner||kind==='event'&&(s.button||s.remote_role))return this._sourceId(s);
    const label=String(s.subtype||s.event_type||'').toLowerCase();
    if(kind==='event'&&['multi_press_1','multi_press_2','multi_press_3','long_press','long_release'].includes(label))return `gesture|event|${owner}|multi_press`;
    const tokens=new Set(['on','off','toggle','single','click','double','dbl','2click','triple','3click','long','hold','release','stop','open','close','longpress','longpressstart']),parts=label.split(/[_-]/);
    return parts.some(part=>tokens.has(part))?`gesture|${kind}|${owner}|${parts.filter(part=>!tokens.has(part)).join('_')}`:this._sourceId(s);
  }
  _recipeMappingSnapshot(group){return (this._draft?.sources||[]).filter(s=>this._inputGroupKey(s)===group).map(s=>[this._sourceId(s),s.preferred_double||'',s.press_edge||'']).sort((a,b)=>a[0]<b[0]?-1:a[0]>b[0]?1:0);}
  _recipeLinkMarkup(group){
    const link=(this._draft?.recipe_links||[]).find(x=>x.group===group.key);
    if(!link)return '';
    const modified=JSON.stringify(this._recipeMappingSnapshot(group.key))!==JSON.stringify(link.baseline);
    return `<label class="small">${this._html("Library recipe updates")}<select data-recipe-policy="${esc(group.key)}" ${this._learning?'disabled':''}>${[['review',"Ask before updating"],['auto',"Automatic"],['custom',"Custom — keep my mapping"]].map(([value,label])=>`<option value="${value}" ${link.policy===value?'selected':''}>${this._html(label)}</option>`).join('')}</select></label><div class="meta">${this._html("Linked recipe")} · ${esc(link.revision.slice(0,8))}${modified?' · '+this._html("Locally modified — review required"):''}</div>`;
  }
  _rememberRecipeLink(sources,preset,ref){
    const group=this._inputGroupKey(sources[0]), d=this._draft, old=(d.recipe_links||[]).find(x=>x.group===group);
    const groups=new Set(sources.map(s=>this._inputGroupKey(s)));
    d.recipe_links=(d.recipe_links||[]).filter(x=>!groups.has(x.group));
    if(!ref||(!preset?.device?.firmware&&!preset?.variant)||!(['learned','community'].includes(preset.origin)||preset.variant)||! /^[a-f0-9]{20}$/.test(ref.id||'')||! /^[a-f0-9]{64}$/.test(ref.revision||'')||sources.some(s=>this._inputGroupKey(s)!==group))return;
    d.recipe_links.push({group,preset_id:ref.id,revision:ref.revision,policy:preset.variant?'custom':old?.preset_id===ref.id?old.policy:this._starterDraft===d?this._starterPolicy:'review',baseline:this._recipeMappingSnapshot(group)});
  }
  _inputGroups(sources){
    const groups=new Map();
    (sources||[]).forEach((source,index)=>{const key=this._inputGroupKey(source);if(!groups.has(key))groups.set(key,{key,items:[]});groups.get(key).items.push({source,index});});
    return [...groups.values()];
  }
  _inputGroupTitle(group){
    const s=group.items[0].source;
    const endpoint=group.key.startsWith('gesture|')?group.key.split('|').at(-1):'';
    const channel=String(s.subtype||s.event_type||'').match(/(?:^|[_-])(?:l|ch|channel|relay)[_-]?(\d+)(?:$|[_-])/i);
    const control=s.remote_role?this._remoteRoleTitle(s.remote_role):s.button?this._t("Button ")+s.button:channel?this._t("Channel {0}",{0:channel[1]}):endpoint&&endpoint!=='multi_press'?endpoint:'';
    return [this._graphDeviceName(s),control].filter(Boolean).join(' · ');
  }
  _inputActionTitle(s){
    const action=s.subtype||s.event_type||'',parts=action.toLowerCase().split(/[_-]/);
    if(parts.some(x=>['double','dbl','2click'].includes(x))||action==='multi_press_2')return this._t("Native double press");
    if(parts.some(x=>['toggle','single'].includes(x))||action==='multi_press_1')return this._t("Single press");
    if(parts.some(x=>['release','stop'].includes(x)))return this._t("Release");
    if(parts.some(x=>['long','hold','longpress','longpressstart'].includes(x)))return this._t("Long press");
    return action||this._sourceTitle(s);
  }
  _knownGestureIntent(action){
    const label=String(action||'').toLowerCase(),parts=label.split(/[_-]/);
    if(['multi_press_1','multi_press_2','multi_press_3','initial_press','switch_latched'].includes(label)||parts.some(t=>['single','click','toggle','on','off','open','close','double','dbl','2click','triple','3click','hold','long','longpress','longpressstart','release','stop'].includes(t)))return this._gestureIntent({subtype:label});
    return '';
  }
  _controlDeviceId(source){return source?.device_id||this._entityMeta?.[source?.entity_id]?.device_id||(source?.topic?this._devices.find(d=>d.mqtt_topic===source.topic)?.id||(this._deviceInfo?.mqtt_topic===source.topic?this._deviceInfo.id:''):'')||'';}
  _eventGestureIntents(source){
    const attrs=this._hass?.states?.[source.entity_id]?.attributes||{},values=attrs.event_types;
    const profile=this._controlProfile(source),mapped={single:'toggle',double:'double',triple:'triple',hold:'long',release:'release'};
    return [...new Set([...(Array.isArray(values)?values.map(v=>this._knownGestureIntent(v)):[this._knownGestureIntent(attrs.event_type)]),...Object.entries(profile?.capabilities||{}).filter(([,v])=>['advertised','detected'].includes(v)).map(([k])=>mapped[k])].filter(Boolean))];
  }
  _knownControlBindings(primary,info=this._deviceInfo,linked=this._draft?.sources||[]){
    if(!primary?.length)return [];
    const first=primary[0],group=this._inputGroupKey(first),kind=first.kind;
    // Wildcard event and native Matter controls already receive all their events.
    if(primary.some(x=>this._inputGroupKey(x)!==group)||kind==='entity'||kind==='event'&&(first.remote_role||first.button||!first.event_type))return [];
    const base=[...linked.filter(x=>this._inputGroupKey(x)===group),...primary],ids=new Set(base.map(x=>this._sourceId(x)));
    const intent=x=>this._knownGestureIntent(x.event_type||x.subtype),intents=new Set(base.map(intent));
    const candidates=new Map(),add=(src,verified=false)=>{
      if(!src||src.kind!==kind||this._inputGroupKey(src)!==group||ids.has(this._sourceId(src))||!intent(src))return;
      const id=this._sourceId(src);if(!candidates.has(id)||verified)candidates.set(id,{src,verified});
    };
    // The device response supplies exact available triggers; never synthesize a topic.
    if(info){
      for(const src of info.sources||[])add(src);
      if(kind==='z2m_action'&&info.mqtt_topic===first.topic&&info.converter_device?.action_enum)for(const subtype of info.converter_device.actions||[])if(/^[A-Za-z0-9_-]{1,48}$/.test(subtype))add({kind,topic:first.topic,subtype});
      if(kind==='event')for(const event_type of info.event_types?.[first.entity_id]||[])if(typeof event_type==='string'&&event_type.length<=128&&!event_type.includes('|'))add({...first,event_type});
    }
    for(const src of base){const profile=this._controlProfile(src);for(const binding of Object.values(profile?.bindings||{}))add(binding,true);}
    const ordinary=['toggle','on','off'],out=[];
    const ordinaryOptions=new Set([...candidates.values()].map(x=>intent(x.src)).filter(g=>ordinary.includes(g)));
    const ambiguousOrdinary=!ordinary.some(g=>intents.has(g))&&ordinaryOptions.has('toggle')&&(ordinaryOptions.has('on')||ordinaryOptions.has('off'));
    for(const gesture of ['toggle','on','off','double','triple','long','release']){
      if(intents.has(gesture)||ambiguousOrdinary&&ordinary.includes(gesture))continue;
      // Do not add a competing single-press representation from another mode.
      // A verified ON/OFF pair is the exception; both edges belong to the same control.
      if(ordinary.includes(gesture)&&ordinary.some(g=>intents.has(g))&&!(gesture!=='toggle'&&!intents.has('toggle')&&(intents.has('on')||intents.has('off'))))continue;
      const matches=[...candidates.values()].filter(x=>intent(x.src)===gesture),verified=matches.filter(x=>x.verified);
      const choice=verified.length===1?verified[0]:matches.length===1?matches[0]:null;
      if(!choice)continue; // Ambiguous aliases must be resolved by a physical test.
      out.push({...choice.src});intents.add(gesture);
    }
    return out;
  }
  _addKnownControlEvents(primary,info=this._deviceInfo){
    const additions=this._knownControlBindings(primary,info);
    if(!additions.length)return 0;
    return this._linkControlBindings(additions)?additions.length:-1;
  }
  async _refreshControlEvents(key){
    if(this._busy||this._learning||!this._draft)return;
    const draft=this._draft,zone=this._zoneKey,group=this._inputGroups(draft.sources).find(g=>g.key===key);
    if(!group)return;
    const primary=group.items.map(x=>x.source),device=primary.map(s=>this._controlDeviceId(s)).find(Boolean);
    this._busy=true;this._error='';this._render();
    try{
      const info=device?await this._ws('device_info',{device_id:device}):null;
      if(this._draft!==draft||this._zoneKey!==zone)return;
      const added=this._addKnownControlEvents(primary,info);
      if(added>=0)this._message=this._t(added?'Available events updated for this control. Save to apply.':'No additional compatible events were found. Test capabilities to discover more.');
    }catch(e){this._error=String(e.message||e);}
    finally{this._busy=false;this._render();}
  }
  _gestureIntent(s){
    const action=String(s.subtype||s.event_type||'').toLowerCase(),parts=action.split(/[_-]/);
    if(action==='multi_press_2'||parts.some(t=>['double','dbl','2click'].includes(t)))return 'double';
    if(action==='multi_press_3'||parts.some(t=>['triple','3click'].includes(t)))return 'triple';
    if(parts.some(t=>['release','stop'].includes(t)))return 'release';
    if(parts.some(t=>['hold','long','longpress','longpressstart'].includes(t)))return 'long';
    if(parts.some(t=>['on','open'].includes(t)))return 'on';
    if(parts.some(t=>['off','close'].includes(t)))return 'off';
    return 'toggle';
  }
  _gestureTitle(gesture){return ({toggle:this._t("Single press"),on:this._t("ON"),off:this._t("OFF"),double_native:this._t("Native double press"),double_software:this._t("Double tap (software)"),triple:this._t("Triple press"),long:this._t("Long press"),release:this._t("Release"),rotate:this._t("Wheel rotation")})[gesture]||gesture;}
  _inputGestures(z,source){
    const role=source.remote_role;
    if(role){
      if(/_up$|_down$/.test(role))return ['rotate'];
      if(role==='button_initial')return ['toggle'];
      return ['toggle',...['double_native','triple','long','release'].filter(g=>['advertised','detected'].includes(this._capabilityStatus(source,({double_native:'double',long:'hold'})[g]||g))||(z.rules||[]).some(r=>r.trigger?.source===this._sourceId(source)&&r.trigger.type==='input'&&(r.trigger.gesture===g||g==='double_native'&&['double','double_auto'].includes(r.trigger.gesture))))];
    }
    if(source.kind==='event'&&!source.event_type){
      const intents=this._eventGestureIntents(source),saved=(z.rules||[]).filter(r=>r.trigger?.source===this._sourceId(source)).map(r=>r.trigger.gesture);
      return [...new Set([...intents.map(g=>g==='double'?'double_native':g),...saved.filter(g=>g&&g!=='any').map(g=>g==='double'?'double_native':g)])];
    }
    const intent=source.kind==='entity'?'toggle':this._gestureIntent(source);
    if(source.kind==='entity'&&z.entity_behavior==='follow')return ['on','off'];
    const gestures=[intent==='double'?'double_native':intent];
    if(source.kind==='entity'&&source.long_press_ms>0&&['on','off'].includes(source.press_edge))gestures.push('long');
    const soft=(z.rules||[]).some(r=>r.trigger?.type==='input'&&r.trigger.source===this._sourceId(source)&&['double_software','double_auto'].includes(r.trigger.gesture));
    if(['toggle','on','off'].includes(intent)&&source.kind!=='tasmota_action'&&(source.preferred_double==='software'||soft))gestures.push('double_software');
    return gestures;
  }
  _gestureAssignments(z,source,gesture){
    const id=this._sourceId(source),family=this._inputGroupKey(source),ordinary=['toggle','on','off'].includes(gesture);
    const isDouble=gesture.startsWith('double_'),intent=isDouble?'double':gesture;
    const doubles=['double','double_auto','double_native','double_software'];
    const shared=z.standalone?[]:(this._sharedRules||[]).filter(r=>r.enabled!==false&&r.trigger?.type==='input');
    const claimed=sig=>shared.some(r=>r.trigger.source===sig);
    const local=(z.rules||[]).map((rule,index)=>({rule,index})).filter(({rule:r})=>{
      const t=r.trigger||{};if(t.type!=='input')return false;
      if(gesture==='release'&&r.action?.type==='smart_hold'&&r.action.release_source===id)return true;
      const sibling=(z.sources||[]).find(s=>this._sourceId(s)===t.source);
      const same=t.source===id,related=same||(!source.remote_role&&sibling&&this._inputGroupKey(sibling)===family);
      if(isDouble&&doubles.includes(t.gesture))return (source.remote_role?same:related&&!claimed(id)&&!claimed(t.source))&&['double','double_auto',gesture].includes(t.gesture);
      if(same&&(t.gesture==='any'||!t.gesture||t.gesture===intent))return true;
      return !source.remote_role&&ordinary&&t.gesture==='toggle'&&related&&!claimed(id)&&!claimed(t.source);
    });
    const routed=shared.filter(r=>r.trigger.source===id&&['any',intent].includes(r.trigger.gesture||'any'));
    const blocked=(z.rules||[]).some(r=>r.enabled!==false&&r.trigger?.type==='input'&&r.trigger.source===id&&!doubles.includes(r.trigger.gesture));
    const fallback=ordinary&&!source.remote_role&&!claimed(id)&&!blocked&&!local.some(x=>x.rule.enabled!==false)&&z.default_when_enabled!==false;
    return {local,routed,fallback,sharedOnly:claimed(id)};
  }
  _inputAssignments(z){
    return (z.sources||[]).flatMap((source,index)=>this._inputGestures(z,source).map(gesture=>({source,index,gesture,...this._gestureAssignments(z,source,gesture)})));
  }
  _defaultAction(source,gesture){return gesture==='on'?this._t("Turn on"):gesture==='off'?this._t("Turn off"):this._t("Toggle light");}
  _assignedAction(r){
    const labels={...this._linkedActionNames(),toggle:this._t("Toggle light"),on:this._t("Turn on"),off:this._t("Turn off"),profile:this._t("Apply lighting period"),scene:this._t("Run scene"),relay_on:this._t("Relay ON"),relay_off:this._t("Relay OFF"),slow_off:this._t("Gradual switch-off"),delayed_off:this._t("Delayed OFF"),smart_hold:this._t("Adjust brightness")+" · "+this._t("Continuous while held"),brightness_step:this._t("Adjust brightness")+" · "+this._t("Step per event"),color_temp_step:this._t("Color temperature step")};
    return [r.action,...r.extra_actions||[]].map(a=>labels[a?.type]||this._t("Configured behavior")).join(r.execution_mode==='sequential'?' → ':' + ');
  }
  _gestureAssignmentMarkup(s,i,gesture){
    const {local,routed,fallback,sharedOnly}=this._gestureAssignments(this._draft,s,gesture);
    return `<div class="gesture-assignment"><b>${esc(this._gestureTitle(gesture))}</b>${fallback?`<div class="meta">${esc(this._defaultAction(s,gesture))} · ${this._html("Default behavior")}</div><button class="quick-link" data-scroll="lightlayer-default-when">${this._html("View behavior")}</button>`:''}${local.map(({rule,index})=>`<div class="meta">${esc(this._assignedAction(rule))} · ${rule.enabled===false?this._html("Disabled"):this._html("Assigned")}</div><button class="quick-link" data-scroll="lightlayer-local-${index}">${this._html("View behavior")}</button>`).join('')}${routed.map(r=>`<div class="meta">${esc(this._assignedAction(r))} · ${this._html("Shared behavior")} · ${esc(r.name||'')}</div>`).join('')}${!fallback&&!local.length&&!routed.length?`<div class="meta">${this._html(sharedOnly?"Routed by shared rule":"No behavior assigned")}</div><button class="btn" data-action="assign-input-behavior" data-index="${i}" data-gesture="${gesture}" ${this._learning||sharedOnly?'disabled':''}>${this._html("Assign behavior")}</button>`:''}</div>`;
  }
  _inputGestureMarkup(source,index){return this._inputGestures(this._draft,source).map(g=>this._gestureAssignmentMarkup(source,index,g)).join('');}
  _defaultWhenDescription(z){
    const active=this._inputAssignments(z).filter(x=>x.fallback),count=new Set(active.map(x=>this._inputGroupKey(x.source))).size;
    return count?this._t("{0} linked controls → {1}",{0:count,1:z.entity_behavior==='follow'?this._t("Follow state"):this._t("Toggle light")}):this._t("No active default inputs");
  }
  _defaultWhenMarkup(z){
    if(!z.sources.length&&z.default_when_enabled!==false)return '';
    return `<details class="card behavior-card" id="lightlayer-default-when">${this._behaviorSummary(this._t("When"),this._t("Default switch behavior"),z.default_when_enabled!==false,this._defaultWhenDescription(z))}${this._field('default_when_enabled',this._t("Enable default switch behavior"),'check')}<p class="hint">${this._html("Unclaimed single presses control this light. Additional When rules can handle specific gestures. Disabling this behavior does not unlink inputs or disable HA control.")}</p><button class="btn" data-scroll="lightlayer-inputs">${this._html("Manage physical inputs")}</button>${z.sources.length&&this._wizardStep==null?`<button class="btn" data-scroll="lightlayer-gestures">${this._html("Gesture detection settings")}</button>`:''}</details>`;
  }
  _prospectiveInputSources(){
    return [...this._zones.filter(z=>z.key!==this._zoneKey).flatMap(z=>z.sources||[]),...(this._draft?.sources||[])];
  }
  _pendingSharedRebindings(){
    return this._bindingReplacements?.draft===this._draft?this._bindingReplacements.items:[];
  }
  _missingInputBehaviors(){
    const localIds=new Set((this._draft?.sources||[]).map(s=>this._sourceId(s)));
    const allIds=new Set(this._prospectiveInputSources().map(s=>this._sourceId(s)));
    const updates=new Map(this._pendingSharedRebindings().map(x=>[x.id,x.source]));
    return [...(this._draft?.rules||[]).filter(r=>r.trigger?.type==='input'&&(!localIds.has(r.trigger.source)||(r.action?.type==='smart_hold'&&!localIds.has(r.action.release_source)))),
      ...(this._entry?.shared_behaviors||[]).filter(r=>r.trigger?.type==='input'&&!allIds.has(updates.get(r.id)||r.trigger.source))];
  }
  _unlinkSource(index){this._unlinkSources([index]);}
  _unlinkControl(key){const group=this._inputGroups(this._draft?.sources||[]).find(g=>g.key===key);if(group)this._unlinkSources(group.items.map(x=>x.index));else{this._error=this._t("Configuration changed. Review the current light before unlinking.");this._render();}}
  _unlinkSources(indices){
    if(this._busy||this._learning||!indices.length||indices.some(i=>!Number.isInteger(i)||i<0||!this._draft?.sources?.[i]))return;
    const groups=new Set(indices.map(i=>this._inputGroupKey(this._draft.sources[i])));
    this._inputReplacementDraft=this._draft;
    // Unlink only physical sources, never the automation that references them.
    this._draft.sources=this._draft.sources.filter((_,i)=>!indices.includes(i));
    this._draft.recipe_links=(this._draft.recipe_links||[]).filter(l=>!groups.has(l.group)||this._draft.sources.some(s=>this._inputGroupKey(s)===l.group));
    this._dirty=true;this._error='';this._message=this._t("Input unlinked in the draft. All behaviors are kept. Save will validate their input mappings.");
    this._render();
    const discovery=this.shadowRoot.getElementById('lightlayer-switch-discovery');if(discovery)discovery.open=true;
  }
  _missingInputMarkup(){
    const missing=this._missingInputBehaviors();
    return missing.length?`<div class="callout binding-warning"><b>${this._html("Behaviors need an input mapping ({0})",{0:missing.length})}</b><p class="hint">${this._html("All behavior settings are preserved. Link a replacement switch, then Save to review compatible mappings.")}</p><div class="meta">${esc(missing.map(r=>r.name||this._t("Unnamed item")).join(' · '))}</div></div>`:'';
  }
  _bindingSourceLabel(id,includeEvent=false){
    const src=[...(this._draft?.sources||[]),...this._zones.flatMap(z=>z.sources||[])].find(s=>this._sourceId(s)===id);
    return src?(includeEvent?this._sourceTitle(src):this._inputGroupTitle({key:this._inputGroupKey(src),items:[{source:src}]})):id||this._t("No input selected");
  }
  _bindingGestureLabel(gesture,shared=false){
    return gesture==='double'?this._t(shared?"Double tap (device event)":"Double tap (automatic)"):gesture==='double_auto'?this._t("Double tap (automatic)"):gesture==='any'?this._t("Any gesture"):this._gestureTitle(gesture);
  }
  _bindingIssueReason(reason){
    return this._t(({missing_input:"The previously linked input is no longer available.",unsupported_gesture:"The linked input cannot process this gesture.",missing_release:"The release input for smart hold dimming is missing.",unsupported_release:"The hold and release inputs are not compatible."})[reason]||"Review the input mapping.");
  }
  _bindingReviewCurrent(r=this._inputBindingReview){
    return !!r&&r.draft===this._draft&&r.entry===this._entryId&&r.zone===this._zoneKey&&this._mode==='zone'&&r.snapshot===JSON.stringify(this._draft)&&r.revision===(this._entry?.revision||'');
  }
  _inputBindingReviewMarkup(){
    const r=this._inputBindingReview;if(!this._bindingReviewCurrent(r))return '';
    const ready=r.issues.every((issue,i)=>issue.options[Number(r.selected[i])]!=null&&r.selected[i]!==undefined&&r.selected[i]!=='');
    return `<dialog class="import-dialog binding-review-dialog" id="input-binding-dialog" aria-labelledby="input-binding-title"><header class="import-header"><h2 id="input-binding-title">${this._html("Review behavior input mappings")}</h2><p class="hint">${this._html("Nothing has been saved. Your behaviors, actions, conditions and timing settings are preserved.")}</p></header><div class="import-body"><p>${this._html("Select a compatible replacement for each affected behavior. No gesture or input is changed without your confirmation. Test the physical switch after saving.")}</p><div class="import-list">${r.issues.map((issue,i)=>{
      const rule=issue.scope==='shared'?(this._entry?.shared_behaviors||[]).find(x=>x.id===issue.id):this._draft.rules[issue.index];
      const options=issue.options.map((o,n)=>({value:String(n),title:[this._bindingSourceLabel(o.source,o.gesture==='any'),this._bindingGestureLabel(o.gesture,issue.scope==='shared'),o.release_source?this._t("Release")+': '+this._bindingSourceLabel(o.release_source,true):''].filter(Boolean).join(' · '),search:this._bindingSourceLabel(o.source,true)}));
      const selected=r.selected[i]??'';
      return `<div class="binding-issue"><div class="row"><b class="grow">${esc(issue.name)}</b><span class="tag">${this._html(issue.scope==='shared'?"Shared behavior":"Local behavior")}</span></div><div class="meta">${esc(this._bindingSourceLabel(issue.source,true))} · ${esc(this._bindingGestureLabel(issue.gesture,issue.scope==='shared'))} → ${esc(rule?this._assignedAction(rule):'')}</div><p class="hint binding-problem">${esc(this._bindingIssueReason(issue.reason))}</p>${options.length?`<div class="field"><label>${this._html("Compatible replacement")}</label>${this._picker('binding-choice-'+i,options,selected,'data-binding-choice="'+i+'"',false,false)}</div>`:`<p class="hint">${this._html("No compatible replacement is linked. Return to configuration and link a switch that supports this gesture, or explicitly edit the behavior.")}</p>`}</div>`;
    }).join('')}</div></div><footer class="import-footer"><button class="btn" data-action="input-binding-cancel">${this._html("Return to configuration")}</button><button class="btn primary" data-action="input-binding-apply" ${ready?'':'disabled'}>${this._html("Apply replacements and save")}</button></footer></dialog>`;
  }
  _bindInputBindingReview(){
    const dialog=this.shadowRoot.getElementById('input-binding-dialog');if(!dialog)return;
    dialog.addEventListener('cancel',e=>{e.preventDefault();this._inputBindingReview=null;this._render();});
    dialog.querySelectorAll('[data-binding-choice]').forEach(x=>x.addEventListener('change',()=>{
      if(!this._bindingReviewCurrent())return;this._inputBindingReview.selected[Number(x.dataset.bindingChoice)]=x.value;
      const button=dialog.querySelector('[data-action="input-binding-apply"]'),r=this._inputBindingReview;
      if(button)button.disabled=!r.issues.every((issue,i)=>r.selected[i]!==undefined&&r.selected[i]!==''&&issue.options[Number(r.selected[i])]);
    }));
    if(!dialog.open){if(typeof dialog.showModal==='function')dialog.showModal();else dialog.open=true;}
  }
  async _applyInputBindingReview(){
    const r=this._inputBindingReview;
    if(!this._bindingReviewCurrent(r)||this._busy||this._learning){this._inputBindingReview=null;this._error=this._t("Configuration changed. Review the current light before saving.");this._render();return;}
    const choices=r.issues.map((issue,i)=>r.selected[i]!==undefined&&r.selected[i]!==''?issue.options[Number(r.selected[i])]:null);
    if(choices.some(x=>!x))return;
    const shared=new Map(this._pendingSharedRebindings().map(x=>[x.id,x]));
    // Rebind only the specific fields the user reviewed. Never replace rules.
    for(const [i,issue] of r.issues.entries()){
      const choice=choices[i];
      if(issue.scope==='shared')shared.set(issue.id,{id:issue.id,source:choice.source});
      else{
        const rule=this._draft.rules[issue.index];
        rule.trigger.source=choice.source;rule.trigger.gesture=choice.gesture;
        if(choice.release_source)rule.action.release_source=choice.release_source;
      }
    }
    this._bindingReplacements={draft:this._draft,items:[...shared.values()]};
    this._inputBindingReview=null;this._dirty=true;await this._save();
  }
  _closeSwitchDiscovery(){
    const el=this.shadowRoot.getElementById('lightlayer-switch-discovery');if(el)el.open=false;
  }
  _linkedControlsMarkup(groups){
    return groups.map((group,n)=>{
      const items=group.items,primary=items.find(x=>this._controlProfile(x.source)?.source&&this._sourceId(this._controlProfile(x.source).source)===this._sourceId(x.source))||items.find(x=>this._inputActionTitle(x.source)===this._t("Single press"))||items[0],s=primary.source,i=primary.index;
      const events=items.map(({source,index})=>this._inputGestureMarkup(source,index)).filter(Boolean);
      const edge=s.kind==='entity'?`<label class="small">${this._html("Physical input mode")}<select data-press-edge="${i}" aria-label="${this._html("Physical input mode")}" ${this._draft.entity_behavior==='follow'?'disabled':''}>${[['both',this._t("Latching switch – both edges")],['on',this._t("Momentary button – ON press")],['off',this._t("Momentary button – OFF press")]].map(([v,n])=>`<option value="${v}" ${(s.press_edge||'both')===v?'selected':''}>${n}</option>`).join('')}</select></label>${this._holdInput(s,i)}<div class="meta">${this._draft.entity_behavior==='follow'?this._t("Follow state uses both edges."):s.long_press_ms?'':this._t("Momentary mode ignores release events before double-tap detection.")}</div>`:'';
      const disabled=this._busy||this._learning?'disabled':'';
      return `<div class="input-group" data-device-row><div class="input-group-header"><span class="channel-index">${n+1}</span><div class="grow"><b>${esc(this._inputGroupTitle(group))}</b>${[...new Set(items.map(x=>x.source.entity_id).filter(Boolean))].map(id=>`<div class="meta">${this._haLink(id)}</div>`).join('')}<div class="meta">${this._html("Linked gestures")} · ${esc([...new Set(items.flatMap(({source})=>this._inputGestures(this._draft,source).map(g=>this._gestureTitle(g))))].join(" · "))}</div><div class="meta">${this._switchSupport(s)}</div></div>${this._deviceEditButton('switch-'+n,this._inputGroupTitle(group))}<button type="button" class="btn danger" data-action="remove-control" data-group="${esc(group.key)}" ${disabled}>${this._html("Unlink")}</button></div>${this._deviceDialogStart('switch-'+n,this._inputGroupTitle(group))}<div class="input-actions-list">${events.length?events.map(html=>`<div class="input-action-row"><div class="grow">${html}</div></div>`).join(''):`<p class="hint">${this._html("No specific event types reported. Choose Any in a behavior or test capabilities.")}</p>`}</div><div class="input-group-settings">${edge}${this._gestureExposure(group)}${this._recipeLinkMarkup(group)}${this._linkedSwitchReviewMarkup(group)}${this._switchCapabilitiesMarkup(s,i)}${s.kind!=='entity'&&!(s.kind==='event'&&(!s.event_type||s.button||s.remote_role))?`<button class="btn" data-action="refresh-control-events" data-group="${esc(group.key)}" ${disabled}>${this._html("Refresh available events")}</button>`:''}</div>${this._deviceDialogEnd()}</div>`;
    }).join('');
  }
  _setupGroupKey(source,info=this._deviceInfo){
    const key=this._inputGroupKey(source);
    if(key.startsWith('gesture|')&&((source.kind==='mqtt_device'&&source.device_id===info?.id)||(source.kind==='z2m_action'&&info?.mqtt_topic&&source.topic===info.mqtt_topic)))return 'zigbee|'+key.split('|').at(-1);
    return key;
  }
  _setupChoices(info=this._deviceInfo){
    if(!info||info.id!==this._deviceId||!this._draft)return [];
    const linked=new Set((this._draft.sources||[]).map(s=>this._setupGroupKey(s,info)));
    const build=(r,type)=>{
      const state=type==='preset'?this._presetSelection(r):this._advertisedSelection(r),sources=state.sources.length?state.sources:r.sources||[];
      if(!sources.length)return null;
      const keys=[...new Set(sources.map(s=>this._setupGroupKey(s,info)))],p=r.preset;
      const rank=type==='advertised'?2:p.variant||p.origin==='manual'?3:p.origin==='learned'?0:p.origin==='community'?1:3;
      const provenance=this._t(rank===0?"Locally verified mapping":rank===1?"Community mapping":rank===2?"Converter mapping — not tested":"Untested saved mapping");
      const reason=this._t(rank===0?"A learned recipe matches this device. Reuse it without another learning test.":rank===1?"A bundled recipe matches this device. Check the physical switch after saving.":rank===2?"The installed converter reports these events, but the physical switch has not been tested.":"This saved mapping has not been verified. Learn the switch if you are unsure.");
      const control=this._inputGroupTitle({key:this._inputGroupKey(sources[0]),items:[{source:sources[0]}]});
      const events=[...new Set(sources.map(s=>s.subtype||s.event_type||s.entity_id).filter(Boolean))].join(' / ');
      const gesture=this._presetGesture(p||{gesture:r.gesture});
      const timing=p&&p.gesture==='software'?' · '+p.window_ms+'/'+p.gap_ms+' ms':'';
      const route=state.sources[0]?.kind||sources[0].kind;
      const transport=this._t(route==='z2m_action'?"Direct Zigbee2MQTT":route==='mqtt_device'?"Home Assistant MQTT":route==='entity'||route==='event'?"Home Assistant entity":route);
      return {id:type+':'+r.id,type,recipe:r,rank,provenance,reason,control,events,gesture,timing,transport,keys,sources:state.sources,linked:keys.some(k=>linked.has(k)),blocked:state.blocked||keys.length!==1};
    };
    return [...(info.presets||[]).map(r=>build(r,'preset')),...(info.advertised_recipes||[]).map(r=>build(r,'advertised'))].filter(Boolean).sort((a,b)=>a.rank-b.rank||a.control.localeCompare(b.control)||a.id.localeCompare(b.id));
  }
  _setupSelection(choices=this._setupChoices()){
    const available=choices.filter(c=>!c.blocked&&!c.linked),saved=this._setupChoice;
    if(available.length===1)return available[0];
    if(saved?.draft===this._draft&&saved.device===this._deviceId)return available.find(c=>c.id===saved.id)||null;
    const groups=new Set(available.flatMap(c=>c.keys)),top=available.filter(c=>c.rank===available[0]?.rank);
    return groups.size===1&&top.length===1?top[0]:null;
  }
  _setupMappingMarkup(){
    const choices=this._setupChoices(),available=choices.filter(c=>!c.blocked&&!c.linked),selected=this._setupSelection(choices);
    const disabled=this._learning||this._busy||this._inputLearningPending?'disabled':'';
    const multipleChannels=new Set(available.flatMap(c=>c.keys)).size>1,linked=choices.some(c=>c.linked),best=selected&&selected.rank===Math.min(...available.filter(c=>c.keys[0]===selected.keys[0]).map(c=>c.rank));
    return `<div class="setup-mapping"><h3>${this._html("Choose how to link this switch")}</h3>${this._deviceInfo?.firmware_retests?.length?`<p class="hint">${this._html("This firmware has not been verified for a learned input. Review firmware retests in the Switch library.")}</p>`:''}
      ${available.length?`<p class="hint">${this._html("Select the physical button or channel and its mapping. Each control is linked once; choose its gestures later in Behaviors.")}</p>
      ${available.length>1?`<div class="field"><label for="setup-mapping">${this._html("Control and mapping")}</label>${this._picker('setup-mapping',available.map(c=>({value:c.id,title:[multipleChannels?c.control:'',c.provenance,c.events,c.timing.trim()].filter(Boolean).join(' · '),search:c.control+' '+c.transport})),selected?.id||'',disabled,false,false)}</div>`:''}
      ${selected?`<div class="setup-choice ${best&&selected.rank===0?'setup-recommended':''}"><div class="row"><b class="grow">${esc(selected.control)}</b>${best&&selected.rank===0?`<span class="tag">${this._html("Recommended")}</span>`:''}</div><b>${esc(selected.provenance)}</b><p class="hint">${esc(selected.reason)}</p><div class="meta">${esc(selected.gesture+selected.timing)} · ${esc(selected.transport)}</div><div class="meta">${this._html("Input events: {0}",{0:esc(selected.events)})}</div></div>`:`<p class="callout">${this._html("Choose the correct channel and mapping before linking. Locally verified mappings are listed first.")}</p>`}
      <button class="btn primary" data-action="link-setup-choice" data-choice-id="${esc(selected?.id||'')}" ${disabled||(!selected?'disabled':'')}>${this._html("Link control")}</button>`
      :`<p class="hint">${this._html(linked?"This control is already linked. Review its mapping or refresh events under Linked controls.":choices.length?"No compatible mapping can be linked without changing an existing input. Review the current configuration.":"No matching mapping was found. Learn the physical switch to identify its events.")}</p>`}
      ${available.length&&linked?`<p class="hint">${this._html("Already linked controls are not listed again. Review them under Linked controls.")}</p>`:''}
      <div class="setup-learn"><div class="grow"><b>${this._html("Learn from the physical switch")}</b><div class="hint">${this._html(available.length?"Use learning if the listed mapping does not match your switch or you want to verify its behavior.":"Press the switch when prompted. LightLayer will identify its events and prepare the mapping.")}</div></div><button class="btn ${available.length?'':'primary'}" data-action="open-input-learning" ${disabled}>${this._html("Learn switch…")}</button></div></div>`;
  }
  _deviceSetupMarkup(){
    const info=this._deviceInfo;
    if(!this._deviceId)return `<p class="hint">${this._html("Select a device to see available mappings.")}</p>`;
    if(!info||info.id!==this._deviceId)return `<p class="hint">${this._html("Inspect the selected device to see its mappings.")}</p>`;
    const specialTasmota=this._isTasmotaDevice(info),aqara=!!info.aqara_t2,matter=!!info.matter_event_entities?.length;
    return `${specialTasmota?this._switchPresetMarkup():aqara?this._aqaraT2Markup(info):matter?this._remoteMarkup():this._setupMappingMarkup()}
      ${aqara?`<p class="hint">${this._html("Use the channel setup above to check relay separation before linking. You can also learn the physical input.")}</p><button class="btn" data-action="open-input-learning" ${this._busy||this._learning?'disabled':''}>${this._html("Learn switch…")}</button>`:''}
      <details class="minor-details" id="switch-technical-details"><summary>${this._html("Device information and diagnostics")}</summary>
      ${this._switchProfileMarkup()}${this._converterDeviceMarkup(false,false)}
      <div class="alert"><b>${esc(info.name)}</b> · ${esc(info.model)}<div class="meta">${esc(info.recommendation)}</div>
      ${Object.entries(info.settings||{}).filter(([k])=>k!=='tasmota_config').map(([k,v])=>`<div class="meta">${esc(label(k))}: ${esc(v)}</div>`).join('')}
      <div class="meta">${this._html("Relay outputs: {0}",{0:esc((info.relays||[]).join(', ')||'—')})}</div></div>
      ${specialTasmota||matter?`<button class="btn" data-action="open-input-learning" ${this._learning||this._busy?'disabled':''}>${this._html("Open input tests…")}</button>`:''}
      </details>`;
  }
  _inputLearningCurrent(){
    const d=this._inputLearningDialog;return !!d&&this._mode==='zone'&&d.draft===this._draft&&d.device===this._deviceId&&d.entry===this._entryId&&d.zone===this._zoneKey;
  }
  _openInputLearning(kind='guided',role='',source=null){
    if(this._mode!=='zone'||!this._deviceId||this._busy||this._learning||this._inputLearningPending||this._inputLearningCurrent())return false;
    this._inputLearningDialog={draft:this._draft,device:this._deviceId,entry:this._entryId,zone:this._zoneKey,kind,role,source};
    this._guidedResult=null;this._doubleTest=null;this._inputCalibration=[];this._error='';this._message='';this._render();return true;
  }
  async _closeInputLearning(){
    if(this._inputLearningPending)return;
    if(this._learning){await this._learningOperation(()=>this._cancelLearn());}
    this._inputLearningDialog=null;this._guidedResult=null;this._render();
  }
  _learnedMappingConflict(sources){
    const keys=new Set(sources.map(s=>this._setupGroupKey(s))),existing=(this._draft.sources||[]).filter(s=>keys.has(this._setupGroupKey(s)));
    return keys.size!==1||existing.length>0&&sources.some(s=>!existing.some(x=>this._sourceId(x)===this._sourceId(s)));
  }
  _inputLearningResultMarkup(){
    const result=this._guidedResult;if(!result)return '';
    const resolved=this._deviceInfo?.presets?.find(p=>p.id===result.preset_id)||result,state=this._presetSelection(resolved);
    const conflict=state.sources.length&&this._learnedMappingConflict(state.sources),ok=!!state.sources.length&&!state.blocked&&!conflict;
    return `<div class="setup-choice ${ok?'setup-recommended':''}"><h3>${this._html(ok?"Mapping ready":"No compatible mapping ready")}</h3>
      ${ok?`<b>${esc(this._inputGroupTitle({key:this._inputGroupKey(state.sources[0]),items:[{source:state.sources[0]}]}))}</b><div class="meta">${esc(result.preset?this._presetGesture(result.preset):this._t("Input learned for this device only."))}</div><div class="meta">${this._html("Input events: {0}",{0:esc(state.sources.map(s=>s.subtype||s.event_type||s.entity_id).join(' / '))})}</div><p>${this._draft.standalone?this._html("Link this mapping, then save the control to apply your changes."):this._html("Link this mapping to the current light and return to configuration. Your changes will not take effect until you save the light.")}</p>`:
      `<p class="hint">${this._html(conflict?"This physical control is already linked with a different mapping. Review or replace its mapping rather than adding a second input.":result.result==='ambiguous'?"More than one input channel was observed. Retry using only one physical button.":"No reliable compatible input was found. Check the switch mode and try learning again.")}</p>`}
      <div class="inline">${ok?`<button class="btn primary" data-action="use-guided-result">${this._html("Link and return")}</button>`:''}<button class="btn" data-action="retry-input-learning">${this._html("Learn again")}</button></div></div>`;
  }
  _inputLearningDialogMarkup(){
    if(!this._inputLearningCurrent())return '';
    const d=this._inputLearningDialog,kind=d.kind,pending=this._inputLearningPending,active=this._learning;
    const diagnostic=kind==='double',basic=kind==='basic',remote=kind==='remote',capability=kind==='capability';
    const body=active?(capability?this._capabilityProgressMarkup(true):this._guided?this._guidedFlowMarkup(false,true):`<div class="callout"><p>${this._html(remote?"Perform the selected control twice, with a pause.":diagnostic?"Press one button three times with pauses longer than the window. Then double-tap it two or three times, pausing between pairs.":"Flip ONE physical switch 2–3 times, then click Finish test.")}</p>${this._testMuteMarkup()}<div class="inline"><button class="btn primary" data-action="learn-stop">${this._html(diagnostic?"Finish double-tap test":"Link detected control")}</button></div></div>`)
      :this._guidedResult?this._inputLearningResultMarkup():diagnostic&&this._doubleTest?this._doubleTestMarkup():`<p>${this._html(capability?"Test the selected control and move through the gestures.":remote?"Perform the selected control twice, with a pause.":basic?"Capture events from a single physical button or channel.":diagnostic?"Check single and double presses without linking a control.":this._draft.standalone?"Press the same button three times, then double-tap it twice to learn the mapping.":"Press the same physical button three times, then double-tap it twice. The measured events will be used to prepare a mapping for this light. A reusable recipe may also be saved to the Switch library.")}</p><p class="hint">${this._html("LightLayer pauses this device’s input actions while testing; external automations and wired relays may still react.")}</p><button class="btn primary" data-action="start-input-learning" ${pending?'disabled':''}>${this._html("Start test")}</button>
      ${!remote&&!capability?`<details class="minor-details" id="input-learning-methods"><summary>${this._html("Other test methods")}</summary><div class="inline">${[['guided',"Guided learning"],['basic',"Basic event capture"],['double',"Double-tap diagnostic"]].filter(([k])=>k!==kind).map(([k,t])=>`<button class="btn" data-action="select-input-learning" data-kind="${k}" ${pending?'disabled':''}>${this._html(t)}</button>`).join('')}</div></details>`:''}`;
    return `<dialog class="import-dialog input-learning-dialog" id="input-learning-dialog" aria-labelledby="input-learning-title"><div class="import-header"><h2 id="input-learning-title">${this._html(kind==='guided'?"Learn switch":kind==='basic'?"Basic event capture":kind==='double'?"Double-tap diagnostic":kind==='remote'?"Learn remote control":"Switch capability test")}</h2><p class="hint">${esc(this._deviceInfo?.name||this._devices.find(x=>x.id===d.device)?.name||d.device)} → ${esc(this._draft.name||(this._draft.standalone?this._t("New control"):this._t("New light")))}</p></div><div class="import-body">${this._error?`<div class="alert error" role="alert">${esc(this._error)}</div>`:''}${pending?`<p class="hint" role="status">${this._html("Please wait…")}</p>`:''}${body}
      ${active?`<div class="test-status" data-learning-live-status>${this._learningLiveStatus()}</div>`:''}</div><div class="import-footer"><button class="btn" data-action="close-input-learning" ${pending?'disabled':''}>${this._html(active?"Cancel test":this._guidedResult||this._doubleTest?"Return to configuration":"Cancel")}</button></div></dialog>`;
  }
  _learningLiveStatus(){return `<span class="live-dot"></span> ${this._html("{0} event(s)",{0:this._learnCount})}${this._lastSamples.length?` · ${this._html("Last action:")} ${esc(this._lastSamples.at(-1)?.subtype||this._lastSamples.at(-1)?.event_type||this._lastSamples.at(-1)?.entity_id||'')}`:''}`;}
  _refreshInputLearningStatus(previousPhase){
    if(!this._inputLearningCurrent()||!this._learning||previousPhase!==this._learnPhase)return false;
    const dialog=this.shadowRoot.getElementById('input-learning-dialog');if(!dialog?.open)return false;
    const status=dialog.querySelector('[data-learning-live-status]');if(!status)return false;
    status.innerHTML=this._learningLiveStatus();
    const guided=dialog.querySelector('[data-learning-guided-status]');if(guided)guided.innerHTML=this._guidedStepStatusMarkup();
    const capabilities=dialog.querySelector('[data-learning-capability-status]');if(capabilities)capabilities.innerHTML=this._testMuteMarkup()+this._capabilityRows(this._capabilitySource,this._controlTest);
    return true;
  }
  _bindInputLearningDialog(){
    const dialog=this.shadowRoot.getElementById('input-learning-dialog');if(!dialog)return;
    dialog.addEventListener('cancel',e=>{e.preventDefault();this._closeInputLearning();});
    if(this._inputLearningPending)dialog.querySelectorAll('button').forEach(b=>b.disabled=true);
    if(!dialog.open){if(typeof dialog.showModal==='function')dialog.showModal();else dialog.open=true;}
  }
  async _learningOperation(fn){
    if(this._inputLearningPending)return;
    if(!this._inputLearningCurrent()){await fn();return;}
    this._inputLearningPending=true;this._render();
    try{await fn();}finally{this._inputLearningPending=false;this._render();}
  }
  _inputs(){
    const groups=this._inputGroups(this._draft.sources),linked=this._linkedControlsMarkup(groups);
    return `${this._supplyMarkup()}${this._missingInputMarkup()}${this._modeDriftMarkup(this._modeDriftRows(null,this._zoneKey))}${this._recipeUpdatesMarkup()}${this._draft.sources.some(s=>s.kind==='entity')?this._field('entity_behavior',this._t("For state-based inputs"),'select'):''}<div class="grid cols2 switch-layout">
     <details class="card switch-discovery" id="lightlayer-switch-discovery" ${(!groups.length||this._learning)?'open':''}><summary><span>${this._html("Discover a switch or button")}</span></summary><p class="hint">${this._html("Choose your SONOFF, Aqara, or other physical device. No need to know the action name or MQTT topic.")}</p>
       ${this._devicePicker('switch')}<div class="list-add">${this._picker('learn-device',this._devices.map(d=>({value:d.id,title:[d.name,d.manufacturer,d.model,d.switch_profile?this._t("Tested model"):'',d.community_switch_profile?this._t("Community match"):'',d.preset_count?this._t("Saved recipe"):''].filter(Boolean).join(' · '),area:d.area_id||''})),this._deviceId,this._learning||this._busy?'disabled':'')}<button class="btn" data-action="scan-device" ${this._learning||this._busy?'disabled':''}>${this._html("Inspect")}</button></div>
       ${this._deviceSetupMarkup()}
       </details>
     <div class="card"><h2>${this._html("Linked controls ({0})",{0:groups.length})}</h2>
       ${groups.length?`<p class="hint">${this._draft.standalone?this._html("Choose a gesture to assign an action or publish gestures to Home Assistant."):this._html("Choose events in When or shared behaviors. Unassigned ordinary presses use the default switch behavior; other gestures do nothing until assigned.")}</p>${linked}`:`<div class="empty">${this._html("No input linked yet. Choose a device and link a matching mapping or learn its physical control.")}</div>`}
       <details class="minor-details"><summary>${this._html("Link an HA entity directly")}</summary><p class="hint">${this._html("Useful if a device exposes only an ON/OFF state. Do not select relay state if it can refresh after reconnecting.")}</p>
       <div class="list-add">${this._entitySelector('manual-source',['switch','binary_sensor','input_boolean','event'])}<button class="btn" data-action="add-entity-input">${this._html("Link control")}</button></div></details>
     </div></div>`;
  }
  _wiringVisibility(){const kind=this._draft.lighting_type||'auto';return {lights:kind!=='SMART_RELAY_NORMAL_LIGHT',relays:['auto','SMART_RELAY_NORMAL_LIGHT','SMART_RELAY_SMART_LIGHT'].includes(kind)};}
  _relayRole(){
    const kind=this._draft.lighting_type||'auto';
    if(kind==='SMART_RELAY_NORMAL_LIGHT')return {title:this._t("Light power relay (required)"),hint:this._t("Select the relay that switches power to the ordinary bulbs. The physical control switch can be a different device.")};
    if(kind==='SMART_RELAY_SMART_LIGHT')return {title:this._t("Power supply relay (required)"),hint:this._t("Select the relay that physically powers the smart bulbs. It can be different from the physical control switch.")};
    return {title:this._t("Relay output (optional)"),hint:this._t("Choose the relay that powers the bulbs. Leave empty when smart bulbs have constant power.")};
  }
  _wiringExtras(){const d=this._draft,show=this._wiringVisibility(),items=[...(!show.lights?d.lights.map((id,i)=>({id,i,kind:'light'})):[]),...(!show.relays?d.relay_outputs.map((id,i)=>({id,i,kind:'relay'})):[])];
    return (items.length?`<div class="card wiring-conflict"><h3>${this._html("Outputs incompatible with this wiring")}</h3><p class="hint">${this._html("Your selected devices have been kept. Remove these outputs or choose a compatible wiring type before saving.")}</p>${items.map(({id,i,kind})=>`<div class="row"><div class="grow"><b>${esc(this._entityName(id))}</b><div class="meta">${esc(id)}</div></div><button class="btn danger" data-action="remove-${kind}" data-index="${i}">${this._html("Remove")}</button></div>`).join('')}</div>`:'')+(!show.relays?`<div class="inline wiring-shortcut"><button class="btn" data-action="enable-power-relay">${this._html("Use a separate power supply relay")}</button><span class="small">${this._html("Changes wiring to smart bulbs powered through a relay.")}</span></div>`:'');
  }
  _targets(){const lights=this._draft.lights,relays=this._draft.relay_outputs,{lights:showLights,relays:showRelays}=this._wiringVisibility(),role=this._relayRole();
    const replacement=(entity,i,kind)=>this._zoneKey&&!this._draft.branches?.length?`<details class="minor-details"><summary>${this._html(kind==='light'?"Replace this bulb":"Replace this relay")}</summary><p class="hint">${this._html("Replacing a device? Save your edits first. Choose the new device to compare capabilities and review links before confirming. The LightLayer entity and its scheme stay the same.")}</p><div class="list-add">${this._entitySelector('replacement-'+kind+'-'+i,kind)}<button class="btn" data-action="replace-output" data-old="${esc(entity)}" data-replacement-picker="replacement-${kind}-${i}">${this._html("Review replacement")}</button></div></details>`:'';const lightItem=(entity,i)=>{const t=this._draft.per_light?.[entity]||{};
      return `<div class="target-item" data-device-row><div class="target-main"><div class="channel-index">${i+1}</div><div class="grow"><b>${esc(this._entityName(entity))}</b><div class="meta">${this._haLink(entity)} · ${this._visibilityLabel(entity)}</div><div class="meta" data-bulb-info="${esc(entity)}"></div></div>
        <div class="inline">${this._deviceEditButton('bulb-'+i,this._entityName(entity))}<button class="btn" data-action="move-light" data-index="${i}" data-direction="-1" title="${this._html("Move earlier")}">↑</button><button class="btn" data-action="move-light" data-index="${i}" data-direction="1" title="${this._html("Move later")}">↓</button><button class="btn danger" data-action="remove-light" data-index="${i}" title="${this._html("Remove bulb")}">×</button></div></div>
       ${this._deviceDialogStart('bulb-'+i,this._entityName(entity))}
       ${this._capabilityEditor(entity,t)}
       <details class="minor-details"><summary>${this._html("Individual light settings{7}",{7:(Object.keys(t).some(k=>k!=='library_reference')?this._t(" · overrides saved"):'')})}</summary>${Object.keys(t).some(k=>k!=='library_reference')?`<button class="btn" data-action="reset-light-tuning"  data-entity="${esc(entity)}">${this._html("Reset to light / scheme defaults")}</button>`:''}<div class="tuning">
         ${[['brightness_scale',this._t("Brightness scale (%)"),t.brightness_scale??(t.role?'':100)],['kelvin_offset',this._t("Color temperature offset (K)"),t.kelvin_offset??(t.role?'':0)],['extra_delay_ms',this._t("Additional delay (ms)"),t.extra_delay_ms??0],['fade_in',this._t("Fade IN (s, -1 = inherit)"),t.fade_in??-1],['fade_out',this._t("Fade OUT (s, -1 = inherit)"),t.fade_out??-1]].map(([k,n,v])=>`<div class="field"><label>${esc(n)}</label><input data-tuning="${esc(entity)}" data-tune-key="${k}" type="number" value="${esc(v)}" step="${k==='brightness_scale'?5:k==='kelvin_offset'?100:k.startsWith('fade_')?.1:50}"></div>`).join('')}
         <div class="field"><label>${this._html("Fade method")}</label><select data-tuning="${esc(entity)}" data-tune-key="fade_strategy">${SELECTS.fade_strategy.map(([v,n])=>`<option value="${esc(v)}" ${(t.fade_strategy||'auto')===v?'selected':''}>${esc(this._t(n))}</option>`).join('')}</select><div data-auto-fade="${esc(entity)}"></div></div>
       </div></details>${replacement(entity,i,'light')}${this._deviceDialogEnd()}</div>`;};
    const relayItem=(entity,i)=>`<div class="target-item"><div class="target-main"><div class="channel-index">${i+1}</div><div class="grow"><b>${esc(this._entityName(entity))}</b><div class="meta">${this._haLink(entity)} · ${this._visibilityLabel(entity)}</div><div class="meta">${this._html("Relay ON / OFF")} · ${this._html("No dimming")}</div></div>
      <div class="inline"><button class="btn" data-action="move-relay" data-index="${i}" data-direction="-1">↑</button><button class="btn" data-action="move-relay" data-index="${i}" data-direction="1">↓</button><button class="btn danger" data-action="remove-relay" data-index="${i}">×</button></div></div>${replacement(entity,i,'switch')}</div>`;
    const zoneVisibility=this._visibilityPolicy().default==='zone';
    if(this._draft.branches?.length)return this._branchOutputs(lights,lightItem);
    return `${this._branchCard()}${this._typePicker()}<div class="output-layout">
      ${showLights?`<div class="card output-card"><div class="output-heading"><h2>${this._html("Smart bulbs ({0})",{0:lights.length})}</h2><p class="hint">${this._html("Choose one or more lights. The displayed order controls the sequence; you can customize each lamp's fade behavior.")}</p></div>
        ${this._devicePicker('light')}<div class="list-add">${this._entitySelector('add-light','light')}<button class="btn primary" data-action="add-light">${this._html("+ Add")}</button></div>
        <div class="output-items">${this._zoneKey&&lights.length&&this._hass?.user?.is_admin?`<details class="minor-details"><summary>${this._html("Diagnostics")}</summary><button type="button" class="btn" data-action="timing-open" ${this._dirty?'disabled':''}>${this._html("Light diagnostics")}</button><button type="button" class="btn" data-action="guided-profiles" ${this._dirty?'disabled':''}>${this._html("Guided profile check")}</button><button type="button" class="btn" data-action="probe-bulb" ${this._dirty?'disabled':''}>${this._html("Test one bulb")}</button><p class="hint">${this._html("Uses saved settings only. Save any changes first.")}</p></details>`:''}
        <div class="hint" role="status" data-output-capabilities style="white-space:pre-line;overflow-wrap:anywhere"></div>${this._roleEditor()}${lights.length?lights.map(lightItem).join(''):`<div class="empty">${this._html("No smart lights linked")}</div>`}<div class="inline output-extra">${this._hass?.user?.is_admin?`<button type="button" class="btn" data-action="light-library">${this._html("Light Library")}</button>`:''}<button class="btn" data-action="bulk-lights">${this._html("Add matching lights…")}</button><span class="small">${this._html("Filter first by area or search. Review the list before adding.")}</span></div></div></div>`:''}
      ${showRelays?`<div class="card output-card"><div class="output-heading"><h2>${esc(role.title)}</h2><p class="hint">${esc(role.hint)}</p></div>
        ${this._devicePicker('relay')}<div class="list-add">${this._entitySelector('add-relay','switch')}<button class="btn primary" data-action="add-relay">${this._html("+ Add")}</button></div>
        ${showLights&&lights.length&&relays.length?`<p class="hint">${this._html("Power is restored automatically when you turn the light on.")} <button type="button" class="quick-link" data-scroll="relay-power-settings">${this._html("Power settings")} ↘</button></p>`:''}<div class="output-items">${relays.length?relays.map(relayItem).join(''):`<div class="empty">${this._html("No relay outputs selected")}</div>`}</div></div>`:''}
      </div>${this._wiringExtras()}${showRelays&&relays.length?`<div class="card power-options" id="relay-power-settings">${showLights&&lights.length&&relays.length?`<div class="card" style="margin-top:12px"><h3>${this._html("Smart bulb power supply")}</h3>${this._powerPolicy()}${this._field('power_ready_timeout',this._t("Power readiness timeout per stage (s)"),'number',{min:1,max:120,step:1})}</div>`:''}${showLights&&lights.length&&relays.length||relays.length>1?`<details class="minor-details"><summary>${this._html("Relay timing options")}</summary><div class="grid" style="margin-top:12px">${showLights&&lights.length&&relays.length?this._field('relay_on_settle_ms',this._t("Wait after relay ON (ms)"),'number',{min:0,max:10000,step:50}):''}${relays.length>1?this._field('relay_delay_ms',this._t("Relay sequence delay (ms)"),'number',{min:0,max:10000,step:50}):''}</div></details>`:''}
<p class="hint">${this._html("When the source device or HA is offline, software-linked relays cannot respond. Never use them for safety-critical loads.")}</p></div>`:''}<div class="card"><div class="inline"><h2 class="grow">${this._html("Device visibility")}</h2><button class="btn" data-action="zone-visibility">${this._html("Manage visibility")}</button></div>${this._outputVisibility()}<p class="hint">${this._html("Hidden outputs remain controllable by LightLayer.")}</p>${zoneVisibility?`<div class="grid cols2">${showLights?this._field('hide_managed_lights',this._t("Hide physical lights in HA"),'check'):''}${showRelays?this._field('hide_managed_relays',this._t("Hide physical relays in HA"),'check'):''}</div>`:''}</div><details class="minor-details" id="lightlayer-timeline"><summary>${this._html("Estimated switching sequence")}</summary><div data-timeline>${this._timelineCard()}</div></details>`;
  }
  _profiles(){const d=this._draft,shared=this._scheme(d),bulbs=this._hasBulbs(),v=this._effectiveFadeSettings(d).settings;
    const chooser=this._profileGuide(false)+`<div class="card">${this._field('scheme_id',this._t("Lighting scheme source"),'select',{choices:[['',this._t("Custom · this light only")],...this._sharedProfiles.map(p=>[p.id,p.name])]})}<p class="hint">${this._html("{1} Changes apply when saved.",{1:(shared?this._t("Inherited from the central scheme. Local schedule values are preserved but not used. Explicit individual light adjustments still apply."):this._t("This light uses independent settings."))})}</p><div class="inline"><button class="btn" data-action="open-shared">${this._html("Manage central schemes")}</button></div><div class="hint" role="status" data-profile-support style="white-space:pre-line;overflow-wrap:anywhere"></div>${this._schemeIndicator()}<div data-scheme-preview>${this._schedulePreview(v,bulbs)}</div></div>`;
    if(shared)return chooser+`<div class="card"><h3>${this._html("Inherited settings · {0}",{0:(esc(shared.name))})}</h3>${bulbs?`<p class="hint">${this._html("Fade IN {0} s · Fade OUT {1} s · {2}",{0:(esc(v.fade_in)),1:(esc(v.fade_out)),2:(esc(this._fadeName(v.fade_strategy)))})}</p>${Object.hasOwn(shared.settings,'set_color_temperature')?'':this._field('set_color_temperature',this._t("Apply color temperature (local setting)"),'check')}<details class="minor-details"><summary>${this._html("Local advanced fade options")}</summary>${this._field('min_brightness',this._t("Minimum fade level (%)"),'number',{min:1,max:20})}${this._field('fade_start_delay_ms',this._t("Delay after first dim command (ms)"),'number',{min:0,max:10000,step:10})}</details><details class="minor-details"><summary>${this._html("Effective fade by light")}</summary><div data-auto-fade=""></div></details>`:`<p class="hint">${this._html("Only schedule conditions apply to relay-only lights; brightness and color are ignored.")}</p>`}</div>`;
    const fieldGroup=(p)=>`<div class="card"><h3>${esc(label(p))}</h3><div class="grid">${this._field(p+'_start',this._t("Starts at"),'time')}${bulbs?this._field(p+'_brightness',this._t("Brightness (%)"),'number',{min:1,max:100})+(d.set_color_temperature?this._field(p+'_kelvin',this._t("Color temperature (K)"),'number',{min:1800,max:10000,step:1}):''):''}</div></div>`;
    return chooser+`<div class="card"><h2>${this._html("Custom schedule")}</h2><div class="grid">${d.schedule_periods?.length?this._timeBasis(d,'local'):this._field('schedule_mode',this._t("Time basis"),'select')}${bulbs?this._field('profile_apply_mode',this._t("Apply scheme changes"),'select')+this._field('set_color_temperature',this._t("Apply color temperature (Kelvin)"),'check'):''}</div>${this._luxFields(d,'local')}${this._chart('local')}${!d.schedule_periods?.length&&['sun','sun_binary'].includes(d.schedule_mode)?`<p class="hint">${this._html("Clock times are also used as fallback when the sun entity is unavailable.")}</p>`:''}</div>${d.schedule_periods?.length||this._dayScope(d).days.length<7?'':`<div class="grid cols3">${this._basicOrder(d).map(fieldGroup).join('')}</div>`}${this._scheduleDesigner(d,'local')}
    ${bulbs?`<div class="card"><h2>${this._html("Transitions and order")}</h2>${this._fadeChart('local')}<div class="grid">${this._field('fade_in',this._t("Fade IN (seconds)"),'number',{min:0,max:60,step:.1})}${this._field('fade_out',this._t("Fade OUT (seconds)"),'number',{min:0,max:60,step:.1})}${d.lights.length>1?this._field('delay_ms',this._t("Between lights (ms)"),'number',{min:0,max:60000,step:50}):''}${this._field('fade_strategy',this._t("Default fade method"),'select')}${d.lights.length>1?this._field('reverse_off',this._t("Reverse bulb order when turning OFF"),'check'):''}</div><details class="minor-details"><summary>${this._html("Advanced fade tuning")}</summary>${this._field('min_brightness',this._t("Minimum fade level (%)"),'number',{min:1,max:20})}${this._field('fade_start_delay_ms',this._t("Delay after first dim command (ms)"),'number',{min:0,max:10000,step:10})}</details><div class="auto-panel"><b>${this._html("Effective normal fade · preview of editor settings")}</b><div data-auto-fade=""></div></div></div>`:`<p class="hint">${this._html("Normal relay outputs cannot dim or change color. Timed OFF actions are still available.")}</p>`}`;}
  _managedConditionLights(){
    const lights=new Map();
    for(const entry of this._entries||[]){
      for(const [key,id] of Object.entries(entry.light_entity_ids||{})){
        if(typeof id!=='string'||!id.startsWith('light.'))continue;
        const zone=(entry.managed_lights||[]).find(z=>z.key===key);
        lights.set(id,{value:id,title:zone?.name||this._entityName(id),area:this._entityArea(id)||entry.entity_areas?.[key]||'',state:this._hass?.states?.[id]?.state||'unavailable',domain:'light'});
      }
    }
    // A registry entity may exist during setup before its entry mapping is returned.
    for(const [id,meta] of Object.entries(this._entityMeta||{})){
      if(id.startsWith('light.')&&meta.platform==='lightlayer'&&!lights.has(id)){
        lights.set(id,{value:id,title:this._entityName(id),area:this._entityArea(id),state:this._hass?.states?.[id]?.state||'unavailable',domain:'light'});
      }
    }
    return lights;
  }
  _ruleConditionType(c,managed=this._managedConditionLights()){
    if(c.type!=='state')return c.type;
    // Existing saved state guards are classified by their actual registered ID.
    // The draft-only selection remembers the category while its entity is empty.
    return (c.entity_id?managed.has(c.entity_id):c.selection!=='ha')?'lightlayer_state':'state';
  }
  _newRuleCondition(type='lightlayer_state',entity_id=''){
    if(type==='time')return {type,start:'22:00',end:'06:00'};
    if(type==='numeric')return {type,entity_id,compare:'above',threshold:0};
    return {type:'state',selection:type==='lightlayer_state'?'lightlayer':'ha',entity_id,compare:'is',state:''};
  }
  _ruleConditionText(c){
    if(c.type==='time')return this._t("Time from {0} to {1}",{0:c.start||'—',1:c.end||'—'});
    const name=c.entity_id?this._entityName(c.entity_id):this._t("Select entity");
    const symbol=({is:'=',is_not:'≠',above:'>',below:'<',at_least:'≥',at_most:'≤'})[c.compare]||'=';
    return name+' '+symbol+' '+(c.type==='numeric'?(c.threshold??'—'):(c.state||'—'));
  }
  _ruleConditionSummary(w={}){
    const fixed=[w.period&&w.period!=='any'?this._t("Lighting period")+': '+this._t(w.period):null,w.light_state&&w.light_state!=='any'?this._t("Target light")+': '+this._t(w.light_state.toUpperCase()):null,w.cooldown?this._t("Cooldown ")+w.cooldown+'s':null,w.home_mode&&w.home_mode!=='any'?this._t("Home mode ")+this._t(w.home_mode):null].filter(Boolean);
    const conditions=w.conditions||[];
    return {fixed,conditions:conditions.map(c=>this._ruleConditionText(c)),mode:w.condition_mode==='any'?'any':'all'};
  }
  _ruleConditionGraph(w){
    const {fixed,conditions,mode}=this._ruleConditionSummary(w);
    if(!fixed.length&&!conditions.length)return '';
    return `<span class="rule-if-summary"><span class="node-label">${this._html("IF · Conditions")}</span>${fixed.map(v=>`<small>${esc(v)}</small>`).join('')}${conditions.length>1?`<small class="rule-if-mode">${this._html(mode==='any'?"Any additional condition (OR)":"All additional conditions (AND)")}</small>`:''}${conditions.map(v=>`<small>${esc(v)}</small>`).join('')}</span>`;
  }
  _ruleConditions(when,scope,index){
    const list=when.conditions||[];
    const context=`data-if-scope="${scope}" data-if-rule="${index}"`;
    const availableDomains=[...new Set(['light','switch','binary_sensor','sensor','input_boolean','select','input_select','person','device_tracker','sun','cover','lock','climate','alarm_control_panel','vacuum','media_player','input_text','input_number','number','counter',...Object.keys(this._hass?.states||{}).map(e=>e.split('.')[0]),...Object.keys(this._entityMeta||{}).map(e=>e.split('.')[0])])];
    const managed=this._managedConditionLights();
    const haIds=[...new Set([...Object.keys(this._hass?.states||{}),...Object.keys(this._entityMeta||{})])].filter(id=>!managed.has(id));
    const managedOptions=[...managed.values()].sort((a,b)=>a.title.localeCompare(b.title)||a.value.localeCompare(b.value));
    const select=(attrs,label,value,choices)=>`<div class="field"><label>${this._html(label)}</label><select ${attrs}>${choices.map(([v,t])=>`<option value="${esc(v)}" ${value===v?'selected':''}>${this._html(t)}</option>`).join('')}</select></div>`;
    return `<div class="rule-conditions"><div class="row"><h4 class="grow">${this._html("Additional IF conditions")}</h4><button type="button" class="btn" ${context} data-if-add ${list.length>=12?'disabled':''}>${this._html("+ Add condition")}</button></div>${list.length?`<small class="hint">${this._html(scope==='shared'?"These conditions use the same state snapshot for every target. The filters above still apply to each target individually.":"These conditions are checked when the trigger occurs, in addition to the filters above.")}</small>${list.length>1?select(context+' data-if-key="condition_mode"',"Match",when.condition_mode||'all',[['all',"All additional conditions (AND)"],['any',"Any additional condition (OR)"]]):''}${list.map((c,i)=>{
      const attrs=key=>context+` data-if-index="${i}" data-if-key="${key}"`;
      const kind=this._ruleConditionType(c,managed),isManaged=kind==='lightlayer_state',pickerId=`if-${scope}-${index}-${i}`;
      const type=select(attrs('type'),"Condition type",kind,[['lightlayer_state',"LightLayer light state"],['state',"Home Assistant entity state"],['numeric',"Numeric value"],['time',"Time range"]]);
      const entity=c.type==='time'?'':`<div class="field"><label>${this._html(isManaged?"LightLayer light to check":"Entity to check")}</label>${isManaged?this._picker(pickerId,managedOptions.filter(o=>!this._entityMeta[o.value]?.disabled_by||o.value===c.entity_id),c.entity_id||'',attrs('entity_id'),false,true):this._entityPicker(pickerId,c.type==='numeric'?['sensor','input_number','number','counter']:availableDomains,c.entity_id||'',attrs('entity_id'),haIds)}</div>`;
      const comparison=select(attrs('compare'),"Comparison",c.compare,c.type==='numeric'?[['above',"Above"],['below',"Below"],['at_least',"At least"],['at_most',"At most"]]:[['is',"Is"],['is_not',"Is not"]]);
      const threshold=c.type==='numeric'?this._threshold(this._t("Threshold"),c.threshold,attrs('threshold')+(c.entity_id?'':' disabled'),0,-1e12,1e12):'';
      const time=(key,label)=>`<div class="field"><label>${this._html(label)}</label><input ${attrs(key)} type="time" value="${esc(c[key]||'')}"></div>`;
      return `<div class="rule-condition-row"><div class="rule-condition-head">${type}<button type="button" class="btn danger" ${context} data-if-remove="${i}" aria-label="${this._html("Remove condition")}">${this._html("Remove")}</button></div><div class="grid ${c.type==='time'?'cols2':'rule-condition-fields'}">${c.type==='time'?time('start',"From (local time)")+time('end',"Until (local time)"):entity+comparison+(c.type==='numeric'?threshold:this._stateInput(this._t("State"),c.state,c.entity_id,attrs('state')))}</div></div>`;
    }).join('')}`:''}</div>`;
  }
  _conditionRule(element){const i=Number(element.dataset.ifRule);return element.dataset.ifScope==='shared'?this._sharedRules[i]:this._draft?.rules?.[i];}
  _conditionChanged(element,render=false){
    if(element.dataset.ifScope==='shared'){this._markSharedDirty();if(render)this._render();}
    else {this._dirty=true;if(render)this._render();else this._updateSave();}
  }
  _bindRuleConditions(){
    this.shadowRoot.querySelectorAll('[data-if-add],[data-if-remove]').forEach(x=>x.addEventListener('click',()=>{
      const r=this._conditionRule(x);if(!r)return;r.when??={};r.when.conditions??=[];r.when.condition_mode??='all';
      if(x.hasAttribute('data-if-add')){if(r.when.conditions.length>=12)return;r.when.conditions.push(this._newRuleCondition());}
      else r.when.conditions.splice(Number(x.dataset.ifRemove),1);
      for(const key of Object.keys(this._pickerFilters))if(key.startsWith(`if-${x.dataset.ifScope}-${x.dataset.ifRule}-`))delete this._pickerFilters[key];
      this._conditionChanged(x,true);
    }));
    this.shadowRoot.querySelectorAll('[data-if-key]').forEach(x=>x.addEventListener('change',()=>{
      const r=this._conditionRule(x);if(!r)return;const w=r.when,key=x.dataset.ifKey;
      if(key==='condition_mode'){w.condition_mode=x.value;this._conditionChanged(x);return;}
      const i=Number(x.dataset.ifIndex),c=w.conditions[i];if(!c)return;
      if(key==='type'){
        delete this._pickerFilters[`if-${x.dataset.ifScope}-${x.dataset.ifRule}-${i}`];
        const managed=this._managedConditionLights(),id=c.entity_id||'',next=x.value;
        const compatible=!!id&&(next==='lightlayer_state'?managed.has(id):next==='state'?!managed.has(id):next==='numeric'?!managed.has(id)&&['sensor','input_number','number','counter'].includes(id.split('.')[0]):false);
        w.conditions[i]=this._newRuleCondition(next,compatible?id:'');this._conditionChanged(x,true);return;
      }
      if(key==='entity_id'){
        if(c.type==='state'){c.selection=this._ruleConditionType(c)==='lightlayer_state'?'lightlayer':'ha';c.state='';}
        c.entity_id=x.value;this._conditionChanged(x,true);return;
      }
      c[key]=x.type==='number'?(x.value===''?null:Number(x.value)):x.value;this._conditionChanged(x);
    }));
  }
  _brightnessDirection(a){return a.direction||(a.step_pct<0?'decrease':'increase');}
  _brightnessDirections(){return [['increase',this._t("Increase")],['decrease',this._t("Decrease")],['alternate',this._t("Alternate (dim first)")]];}
  _brightnessStepSummary(a){return `${this._brightnessDirections().find(([v])=>v===this._brightnessDirection(a))?.[1]||''} · ${Math.abs(a.step_pct??5)}%`;}
  _setBrightnessField(a,key,value){
    if(key==='direction'){a.direction=value;a.step_pct=Math.abs(a.step_pct??5);}
    else {a.direction=this._brightnessDirection(a);a.step_pct=value;}
  }
  _behaviorField(scope,i,path,label,value,choices=null,type='text',limits={}){
    const attrs=`data-behavior-scope="${scope}" data-behavior-index="${i}" data-behavior-path="${path}"`;
    if(type==='entity')return `<div class="field"><label>${esc(label)}</label>${this._entityPicker(`behavior-${scope}-${i}-${path}`,limits.domains||['sensor','binary_sensor','input_boolean'],value||'',attrs,limits.restrict||null)}</div>`;
    if(type==='check')return `<label class="field check"><input ${attrs} type="checkbox" ${value?'checked':''}>${esc(label)}</label>`;
    if(choices)return `<div class="field"><label>${esc(label)}</label><select ${attrs}>${choices.map(([v,n,disabled])=>`<option value="${esc(v)}" ${v===value?'selected':''} ${disabled?'disabled':''}>${esc(n)}</option>`).join('')}</select></div>`;
    return `<div class="field"><label>${esc(label)}</label><input ${attrs} type="${type}" value="${esc(value??'')}" ${type==='number'?`min="${limits.min??0}" max="${limits.max??100000}" step="${limits.step??1}"`:''}></div>`;
  }
  _wakeTargetFields(r,f,n){
    const mode=f('wake_target',this._t("Wake-up target"),r.wake_target||'fixed',
      [['fixed',this._t("Fixed values")],['profile',this._t("Profile at the end of the fade")]]);
    if(r.wake_target==='profile')return mode;
    const hold=f('hold_mode',this._t("Keep target values"),r.hold_mode||'resume',[
      ['resume',this._t("Resume automatic control immediately")],
      ['until_action',this._t("Until the next action")],['timed',this._t("For a set duration")]]);
    return mode+n('end_brightness',this._t("Target brightness (%)"),1,100)+hold+
      (r.hold_mode==='timed'?f('hold_minutes',this._t("Hold duration (minutes)"),r.hold_minutes??20,null,'number',{min:1,max:1440,step:1})+
      f('after_hold',this._t("After the hold"),r.after_hold||'profile',[
        ['profile',this._t("Keep on and resume the current profile")],['off',this._t("Turn off")]]):'');
  }
  _behaviorDescription(r){if(r.type==='motion')return this._t("{0} → Occupied / vacant · {1}s OFF delay",{0:(r.motion_entity?this._presenceNames(r):this._t("No sensor selected")),1:(r.motion_timeout??0)});if(r.type==='wake_up')return this._t("{0} → Sunrise · {1} min",{0:(r.entity_id?this._entityName(r.entity_id):r.trigger||this._t("No trigger")),1:(r.duration_minutes||30)});if(r.type==='while')return `${r.entity_id?this._entityName(r.entity_id):this._t("No sensor selected")} · ${r.condition||'on'} → ${String(r.effect||'on').replaceAll('_',' ')}`;const t=r.trigger||{},a=r.action||{},duration=this._timedOffAction(r)?.duration_seconds??a.duration_seconds;const gestures={double_auto:this._t("Double tap (auto)"),double_software:this._t("Double tap (software)"),double_native:this._t("Double tap (device)"),toggle:this._t("Single press"),any:this._t("Any gesture")};const actions={brightness_step:this._t("Adjust brightness")+" · "+this._t("Step per event"),smart_hold:this._t("Adjust brightness")+" · "+this._t("Continuous while held"),slow_off:this._t("Gradual switch-off"),delayed_off:this._t("Delayed OFF"),on:this._t("Turn on"),off:this._t("Turn off"),toggle:this._t("Toggle")};const group=t.type==='input'?this._physicalGroup([...(this._draft?.sources||[]),...this._ruleSources.map(x=>x.source)],t.source):null;const trigger=t.type==='input'?`${group?.title||this._t("Missing linked input")} · ${gestures[t.gesture]||this._gestureTitle(t.gesture==='double'?'double_native':t.gesture)||this._t("Any")}`:t.entity_id?this._entityName(t.entity_id):t.at||t.event_type||t.mode||t.type||this._t("No trigger");return `${trigger} → ${r.extra_actions?.length?this._assignedAction(r):actions[a.type]||this._linkedActionNames()[a.type]||a.type||this._t("No action")}${duration?' · '+duration+'s':''}${r.when?.conditions?.length?' · '+this._t("IF conditions: {0}",{0:r.when.conditions.length}):''}`;}
  _behaviorSummary(kind,name,enabled,desc='',id=''){return `<summary><span class="behavior-summary-text"><span class="behavior-kind">${esc(kind.toUpperCase())}</span><span class="behavior-name">${esc(name)}</span><span class="behavior-description" title="${esc(desc)}">${esc(desc)}</span>${id?`<span class="behavior-runtime" data-behavior-runtime="${esc(id)}" hidden></span>`:''}</span><small class="behavior-summary-status ${enabled?'enabled':''}">${enabled?this._t("Enabled"):this._t("Disabled")}</small><span class="behavior-chevron" aria-hidden="true"></span></summary>`;}
  _behaviorMenu(){
    if(this._draft.standalone)return `<button class="btn primary" data-action="add-behavior" data-kind="when">${this._html("+ Add behavior")}</button>`;
    const hasMotion=(this._draft.behaviors||[]).some(r=>r.type==='motion');const options=[['when','↯',this._t("When"),this._t("Event → action")],['wake_up','☀',this._t("Wake up"),this._hasBulbs()?this._t("Gradual lighting"):this._t("Requires smart bulb outputs")],['while','↻',this._t("While"),this._t("Condition → effect")],['motion','◉',this._t("Motion & Presence"),hasMotion?this._t("Already added to this light"):this._t("Occupancy, lux and absence delay")]];return `<div class="behavior-add"><button class="btn primary" id="behavior-add-toggle" type="button" aria-haspopup="menu" aria-expanded="false" aria-controls="behavior-menu">${this._html("+ Add behavior")} <span aria-hidden="true">⌄</span></button><div id="behavior-menu" class="behavior-menu" role="menu" aria-label="${this._html("Add behavior")}" hidden>${options.map(([kind,symbol,title,description])=>`<button role="menuitem" type="button" data-action="add-behavior" data-kind="${kind}" ${kind==='motion'&&hasMotion||kind==='wake_up'&&!this._hasBulbs()?'disabled':''}><span class="menu-symbol" aria-hidden="true">${symbol}</span><span><b>${title}</b><small>${description}</small></span></button>`).join('')}</div></div>`;}
  _bindBehaviorMenu(){const root=this.shadowRoot,toggle=root.getElementById('behavior-add-toggle'),menu=root.getElementById('behavior-menu');if(!toggle||!menu)return;const wrap=toggle.parentElement;const items=()=>[...menu.querySelectorAll('button:not(:disabled)')];const close=(focus=false)=>{menu.hidden=true;toggle.setAttribute('aria-expanded','false');if(focus)toggle.focus();};const open=()=>{menu.hidden=false;toggle.setAttribute('aria-expanded','true');menu.classList.remove('above');const rect=menu.getBoundingClientRect(),editor=root.querySelector('.editor').getBoundingClientRect();if(rect.bottom>Math.min(editor.bottom,window.innerHeight)&&toggle.getBoundingClientRect().top-editor.top>rect.height+10)menu.classList.add('above');items()[0]?.focus({preventScroll:true});};toggle.addEventListener('click',()=>menu.hidden?open():close(true));wrap.addEventListener('focusout',e=>{if(!wrap.contains(e.relatedTarget))close();});root.querySelector('.shell')?.addEventListener('click',e=>{if(!wrap.contains(e.target))close();});wrap.addEventListener('keydown',e=>{const list=items();if(e.key==='Escape'&&!menu.hidden){e.preventDefault();e.stopPropagation();close(true);}else if(['ArrowDown','ArrowUp','Home','End'].includes(e.key)){e.preventDefault();if(menu.hidden){open();if(e.key==='ArrowUp'||e.key==='End')list.at(-1)?.focus();return;}const i=list.indexOf(root.activeElement);list[e.key==='Home'?0:e.key==='End'?list.length-1:(i+(e.key==='ArrowDown'?1:-1)+list.length)%list.length]?.focus();}else if(e.key==='Tab'&&!menu.hidden){close();toggle.focus();}});}
  _syncBehaviorSummaries(){if(!this._draft)return;const rows=[['lightlayer-default-when',{name:this._t("Default switch behavior"),enabled:this._draft.default_when_enabled!==false}],...(this._draft.rules||[]).map((r,i)=>[`lightlayer-local-${i}`,r]),...(this._draft.behaviors||[]).map((r,i)=>[`lightlayer-behavior-${i}`,r])];for(const [id,r] of rows){const el=this.shadowRoot.getElementById(id);if(!el)continue;const name=el.querySelector(':scope > summary .behavior-name'),status=el.querySelector(':scope > summary .behavior-summary-status');if(name)name.textContent=r.name;if(status){status.textContent=r.enabled===false?this._t("Disabled"):this._t("Enabled");status.classList.toggle('enabled',r.enabled!==false);}}}
  _inactiveBehavior(html,r){if(r.enabled!==false||!r.id)return html;const marker='data-behavior-path="enabled"',i=html.indexOf(marker),end=html.indexOf('</label>',i)+8;if(i<0||end<8)return html;return html.slice(0,end)+`</div><details class="minor-details"><summary>${this._html("Configure inactive behavior")}</summary><div class="grid">`+html.slice(end,html.lastIndexOf('</details>'))+'</details></details>';}
  _behaviorEditor(defaultWhen=''){const d=this._draft;
    const header=(scope,i,title,r)=>`<div class="behavior-tools"><button class="btn" data-action="move-behavior" data-scope="${scope}" data-index="${i}" data-direction="-1" ${i===0?'disabled':''} title="${this._html("Move up / higher priority")}">↑</button><button class="btn" data-action="move-behavior" data-scope="${scope}" data-index="${i}" data-direction="1" ${i===(d[scope]||[]).length-1?'disabled':''} title="${this._html("Move down")}">↓</button><button class="btn danger" data-action="remove-behavior" data-scope="${scope}" data-index="${i}">${this._html("Remove")}</button></div>`;
    const local=(r,i)=>{const t=r.trigger||{},a=r.action||{},w=r.when||{},bulbs=this._hasBulbs();const f=(p,l,v,c=null,ty='text',lim={})=>this._behaviorField('rules',i,p,l,v,c,ty,lim);
      const activeSource=d.sources.find(s=>this._sourceId(s)===t.source),remote=activeSource?.remote_role;
      const trigger=t.type==='input'?this._physicalInputField(`behavior-rules-${i}-trigger.source`,this._t("Linked input"),t,d.sources,`data-behavior-scope="rules" data-behavior-index="${i}" data-behavior-path="trigger.source"`)+f('trigger.gesture',this._t("Gesture"),t.gesture||'',this._physicalGestureChoices(this._physicalGroup(d.sources,t.source),t.gesture,false,t.source))+this._physicalInputWarning(this._physicalGroup(d.sources,t.source),t,false):['entity','numeric'].includes(t.type)?f('trigger.entity_id',this._t("Trigger entity"),t.entity_id,null,'entity',{domains:['binary_sensor','input_boolean','sensor','switch','light','select','input_select','person','device_tracker','sun','cover','lock','climate','alarm_control_panel','vacuum','media_player','input_text','input_number']})+(t.type==='entity'?this._stateInput(this._t("Changes to"),t.to,t.entity_id,`data-behavior-scope="rules" data-behavior-index="${i}" data-behavior-path="trigger.to"`):f('trigger.compare',this._t("Comparison"),t.compare,[['below',this._t("Below")],['above',this._t("Above")]])+this._threshold(this._t("Threshold"),t.threshold,`data-behavior-scope="rules" data-behavior-index="${i}" data-behavior-path="trigger.threshold"`,10,-1e6,1e6)):t.type==='time'?f('trigger.at',this._t("Local time"),t.at,null,'time'):t.type==='home_mode'?f('trigger.mode',this._t("Home mode"),t.mode,this._modeChoices()):f('trigger.event_type',this._t("HA event name"),t.event_type)+f('trigger.field',this._t("Optional event field"),t.field)+f('trigger.equals',this._t("Matching value"),t.equals);
      return `<details class="card behavior-card" id="lightlayer-local-${i}">${this._behaviorSummary(this._t("When"),r.name,r.enabled!==false,this._behaviorDescription(r))}${header('rules',i,this._t("When"),r)}<div class="grid">${f('name',this._t("Name"),r.name)}${f('enabled',this._t("Enabled"),r.enabled!==false,null,'check')}${f('expose_switch',this._t("Expose switch in HA"),!!r.expose_switch,null,'check')}${d.standalone?'':f('trigger.type',this._t("When"),t.type,[['input',this._t("Physical input")],['entity',this._t("State changes")],['numeric',this._t("Numeric threshold crossed")],['time',this._t("Clock time")],['ha_event',this._t("HA event")],['home_mode',this._t("Home mode")]])}${trigger}</div><div class="auto-panel" data-auto-gesture="${i}" hidden></div><h3>${this._html("Then")}</h3><div class="grid">${f('action.type',this._t("Action"),a.type==='smart_hold'?'brightness_step':a.type,this._localActionChoices(r,a,[['toggle',this._t("Toggle")],['on',this._t("Turn on")],['off',this._t("Turn off")],['delayed_off',this._t("Turn off after delay")],['slow_off',this._t("Gradual switch-off")],['profile',this._t("Apply lighting period")],['scene',this._t("Run scene")],['relay_on',this._t("Relay ON")],['relay_off',this._t("Relay OFF")],['brightness_step',this._t("Adjust brightness")],['color_temp_step',this._t("Adjust color temperature")]].filter(([k])=>k===a.type||k==='brightness_step'&&a.type==='smart_hold'||(!k.startsWith('relay_')||d.relay_outputs.length)&&(bulbs||!['profile','slow_off','brightness_step','color_temp_step'].includes(k)))))}${['brightness_step','smart_hold'].includes(a.type)?f('action.brightness_mode',this._t("Brightness adjustment mode"),a.type,this._brightnessModeChoices(a.type==='smart_hold'||!!this._smartHoldProfile(t))):''}${a.type==='brightness_step'&&(t.type!=='input'||t.gesture!=='long')?`<p class="hint">${this._html("Choose a physical input and Long press for continuous dimming.")}</p>`:''}${t.type==='input'&&t.gesture==='long'&&a.type==='brightness_step'&&!this._smartHoldProfile(t)?`<p class="hint">${esc(this._smartHoldHint(activeSource))} ${activeSource?`<button class="quick-link" data-action="test-control" data-index="${d.sources.indexOf(activeSource)}" ${this._learning?'disabled':''}>${this._html("Test capabilities")}</button>`:''}</p>`:''}${a.type==='smart_hold'?f('action.direction',this._t("Brightness direction"),a.direction||'state',[['state_full_range',this._t("Off → brighten, on → dim to off")],['state',this._t("Dim when on, brighten when off")],['alternate',this._t("Alternate (dim first)")]])+f('action.duration_seconds',this._t("Dimming speed (seconds)"),a.duration_seconds??5,null,'number',{min:2,max:15,step:1})+(a.direction==='state_full_range'?`<p class="hint">${this._html("Starts at 1% when off, dims to 1% then turns off if still held. Release to stop at any brightness.")}</p>`:f('action.minimum_pct',this._t("Minimum brightness (%)"),a.minimum_pct??5,null,'number',{min:1,max:30})+f('action.off_at_minimum',this._t("Turn off at minimum brightness"),a.off_at_minimum!==false,null,'check'))+`<div class="meta">${this._html("Release control")}: ${esc(d.sources.find(x=>this._sourceId(x)===a.release_source)?this._sourceTitle(d.sources.find(x=>this._sourceId(x)===a.release_source)):a.release_source)}</div>`:''}${a.type==='brightness_step'?f('action.direction',this._t("Brightness direction"),this._brightnessDirection(a),this._brightnessDirections())+f('action.step_pct',this._t("Brightness step (%)"),Math.abs(a.step_pct??5),null,'number',{min:1,max:100,step:1}):''}${a.type==='color_temp_step'?f('action.step_kelvin',this._t("Temperature step (K per notch; signed)"),a.step_kelvin??200,null,'number',{min:-2000,max:2000,step:50}):''}${bulbs&&['toggle','on','profile'].includes(a.type)?f('action.brightness_pct',this._t("Brightness (0 = scheme)"),a.brightness_pct||0,null,'number',{min:0,max:100})+f('action.kelvin',this._t("Color temperature (0 = scheme)"),a.kelvin||0,null,'number',{min:0,max:10000}):''}${bulbs&&['toggle','on','off','profile'].includes(a.type)?f('action.transition',this._t("Fade seconds (−1 = default)"),a.transition??-1,null,'number',{min:-1,max:60,step:.1}):''}${a.type==='profile'?f('action.profile',this._t("Profile"),a.profile||'night',[['day',this._t("Day")],['evening',this._t("Evening")],['night',this._t("Night")]]):''}${this._linkedActionFields(r,a,'action',f)}${a.type?.startsWith('relay_')?f('action.relay_entity',this._t("Relay"),a.relay_entity,[['',this._t("Choose…")],...d.relay_outputs.map(e=>[e,this._entityName(e)])]):''}</div>${this._extraActionEditor(r,i,f)}<h3>${this._html("Optional conditions")}</h3><div class="grid">${d.standalone?'':f('when.period',this._t("Period"),w.period||'any',[['any',this._t("Any")],['day',this._t("Day")],['evening',this._t("Evening")],['night',this._t("Night")]])}${d.standalone?'':f('when.light_state',this._t("Target light is currently"),w.light_state||'any',[['any',this._t("Any")],['on',this._t("ON")],['off',this._t("OFF")]])}${f('when.home_mode',this._t("Home mode"),w.home_mode||'any',this._modeChoices(true))}${f('when.cooldown',this._t("Cooldown (s)"),w.cooldown||0,null,'number',{max:3600})}</div>${this._ruleConditions(w,'local',i)}<p class="hint">${d.standalone?this._html("Only assigned gestures run actions."):remote?this._html("Matter remote gestures use completed native events, not software double-tap detection."):this._html("Automatic/software double taps use two ordinary events within the light gesture window (no global enable required). Native double requires a learned device event. Use Single press for normal switching and Double tap for the second rule, with the same learned input. If no single rule is configured, keep Default When enabled. Single presses wait for the detection window in automatic/software mode.")}</p></details>`;};
    const motion=(r,i)=>{const f=(p,l,v,c=null,ty='text',lim={})=>this._behaviorField('behaviors',i,p,l,v,c,ty,lim);const n=(p,l,min,max,step=1)=>f(p,l,r[p],null,'number',{min,max,step});return `<details class="card behavior-card" id="lightlayer-behavior-${i}">${this._behaviorSummary(this._t("Motion & Presence"),r.name,r.enabled!==false,this._behaviorDescription(r),r.id)}${header('behaviors',i,this._t("Motion & Presence"),r)}<div class="grid">${f('name',this._t("Name"),r.name)}${f('enabled',this._t("Enabled"),r.enabled!==false,null,'check')}${f('expose_switch',this._t("Expose switch in HA"),!!r.expose_switch,null,'check')}${this._behaviorPriority(r,f)}</div><h3>${this._html("When occupied")}</h3><div class="grid">${this._presencePicker(r,i,f)}${f('lux_entity',this._t("Illuminance sensor (optional)"),r.lux_entity,null,'entity',{domains:['sensor']})}</div><div class="grid motion-tuning">${f('motion_mode',this._t("Sensor behavior"),r.motion_mode,SELECTS.motion_mode.map(([v,n])=>[v,this._t(n)]))}${r.lux_entity?this._threshold(this._t("Maximum ambient light (lux)"),r.lux_threshold,`data-behavior-scope="behaviors" data-behavior-index="${i}" data-behavior-path="lux_threshold"`,40,0,100000):''}${this._hasBulbs()?n('motion_on_brightness',this._t("Presence brightness (0 = scheme)"),0,100)+n('motion_on_transition',this._t("Presence fade IN (−1 = zone fade)"),-1,60,.1):''}</div><details class="minor-details"><summary>${this._html("Continuous lighting limit")}</summary>${f('motion_on_limit',this._t("Maximum sensor lighting (min, 0 = disabled)"),r.motion_on_limit??0,null,'number',{min:0,max:1440,step:1})}<p class="hint">${this._html("Repeated detection does not extend this limit. After shutdown the sensor must clear before it can turn the light on again. Manual control cancels the limit.")}</p></details><h3>${this._html("When vacant")}</h3><div class="grid">${n('motion_timeout',this._t("OFF delay after absence (s)"),0,7200)}${n('manual_hold_minutes',this._t("Manual override (min)"),0,1440)}${f('motion_resume',this._t("After a pause"),r.motion_resume??'recheck',[['recheck',this._t("Recheck vacancy and use OFF delay")],['off',this._t("Turn off immediately if vacant")],['next',this._t("Wait for the next sensor change")],['manual',this._t("Hold until the next manual action")]])}${r.lux_entity?f('lux_fallback',this._t("Missing illuminance"),r.lux_fallback??'ignore',[['ignore',this._t("Ignore lux")],['block',this._t("Block activation")],['recent',this._t("Use recent lux or block")],['schedule',this._t("Allow only Evening or Night")]])+(r.lux_fallback==='recent'?f('lux_max_age',this._t("Maximum reading age (min)"),r.lux_max_age??10,null,'number',{min:1,max:1440}):''):''}${f('motion_adaptive',this._t("Adapt vacancy delay"),r.motion_adaptive??false,null,'check')}${r.motion_adaptive?f('motion_max_timeout',this._t("Maximum vacancy delay (s)"),r.motion_max_timeout??Math.max(600,r.motion_timeout||0),null,'number',{min:r.motion_timeout??0,max:7200,step:1}):''}</div>${r.motion_adaptive?`<p class="hint">${this._html("Recent quick returns after automatic OFF increase the delay up to the maximum; longer vacancies reduce it towards the base delay.")}</p>`:''}<p class="hint">${this._html("Uses the shared zone fade-out and output order. Returning presence cancels the absence timer; presence mode also restores ON during an unfinished fade-out. Manual override temporarily suppresses occupancy actions. Only one occupancy behavior per light.")}</p></details>`;};
    const special=(r,i)=>{if(r.type==='motion')return motion(r,i);const f=(p,l,v,c=null,ty='text',lim={})=>this._behaviorField('behaviors',i,p,l,v,c,ty,lim);const wake=r.type==='wake_up';const entity=(p,l,dom)=>f(p,l,r[p],null,'entity',{domains:dom});const n=(p,l,min,max,step=1)=>f(p,l,r[p],null,'number',{min,max,step});
      const cond=[['on',this._t("Is ON")],['off',this._t("Is OFF")],['equals',this._t("State equals")],['below',this._t("Below threshold")],['above',this._t("Above threshold")]];
      return `<details class="card behavior-card" id="lightlayer-behavior-${i}">${this._behaviorSummary(wake?this._t("Wake up"):this._t("While"),r.name,r.enabled!==false,this._behaviorDescription(r),r.id)}${header('behaviors',i,wake?this._t("Wake up"):this._t("While"),r)}<div class="grid">${f('name',this._t("Name"),r.name)}${f('enabled',this._t("Enabled"),r.enabled!==false,null,'check')}${f('expose_switch',this._t("Expose switch in HA"),!!r.expose_switch,null,'check')}${this._behaviorPriority(r,f)}${wake?f('trigger',this._t("Start / target time"),r.trigger,[['timestamp',this._t("Timestamp / alarm entity")],['sunrise',this._t("Before sunrise")],['sunset',this._t("Before sunset")],['state',this._t("On binary state change")],['event',this._t("On event entity")]])+(['sunrise','sunset'].includes(r.trigger)?'':entity('entity_id',this._t("Trigger entity"),r.trigger==='event'?['event']:r.trigger==='state'?['binary_sensor','input_boolean','switch']:['sensor','input_datetime']))+(r.trigger==='state'?f('state',this._t("Changes to"),r.state||'on',[['on',this._t("ON")],['off',this._t("OFF")]]):r.trigger==='event'?f('event_type',this._t("Event type (empty = any)"),r.event_type):r.trigger==='timestamp'?entity('cancel_event',this._t("Optional alarm cancellation event"),['event']):'')+n('duration_minutes',['state','event'].includes(r.trigger)?this._t("Fade duration (minutes)"):this._t("Start before target time (minutes)"),1,180)+n('step_seconds',this._t("Update interval (s)"),5,180)+n('start_brightness',this._t("Start brightness (%)"),1,100)+this._wakeTargetFields(r,f,n)+f('curve',this._t("Curve"),r.curve,[['ease_in',this._t("Ease in")],['linear',this._t("Linear")]])+f('only_if_off',this._t("Only if lights are OFF"),r.only_if_off,null,'check')+f('change_color_temp',this._t("Adjust color temperature"),r.change_color_temp,null,'check')+(r.change_color_temp?n('start_kelvin',this._t("Start color temperature (K)"),1800,10000)+(r.wake_target==='profile'?'':n('end_kelvin',this._t("End color temperature (K)"),1800,10000)):''):`${entity('entity_id',this._t("Condition entity"),['sensor','binary_sensor','input_boolean','switch','input_select','select','light','person','device_tracker','sun'])}${f('condition',this._t("While condition"),r.condition,cond)}${r.condition==='equals'?f('empty_value',this._t("Matching state"),r.empty_value):['above','below'].includes(r.condition)?n('threshold',this._t("Threshold"),-99999,99999,.1)+n('hysteresis',this._t("Hysteresis"),0,99999,.1):''}${entity('target',this._t("Target (empty = all light outputs)"),['light','switch'])}${f('effect',this._t("Do while true"),r.effect,[['on',this._t("Keep ON / set brightness & color")],['off',this._t("Keep OFF")],['blink',this._t("Blink")],['breathe',this._t("Breathing glow")],['fade_in',this._t("Fade IN")],['fade_out',this._t("Fade OUT")]].filter(([k])=>k===r.effect||(!['blink','breathe','fade_in','fade_out'].includes(k)||(!r.target?.startsWith('switch.')&&(this._hasBulbs()||r.target?.startsWith('light.'))))))}${['blink','breathe'].includes(r.effect)?n('on_seconds',this._t("Bright seconds"),.1,60,.1)+n('off_seconds',this._t("Dim / off seconds"),.1,60,.1):''}${['fade_in','fade_out'].includes(r.effect)?n('fade_seconds',this._t("Fade duration (s)"),0,3600):''}${r.effect!=='off'&&!r.target?.startsWith('switch.')&&(this._hasBulbs()||r.target?.startsWith('light.'))?n('brightness',this._t("Brightness (%)"),1,100)+f('color_mode',this._t("Color"),r.color_mode||(r.change_color_temp?'temperature':'none'),[['none',this._t("Keep current color")],['temperature',this._t("Color temperature")],['rgb',this._t("RGB color")]])+((r.color_mode||(r.change_color_temp?'temperature':'none'))==='temperature'?n('kelvin',this._t("Color temperature (K)"),1800,10000):r.color_mode==='rgb'?f('rgb_color',this._t("RGB color"),r.rgb_color||'#ffb060',null,'color'):''):''}${f('switch_behavior',this._t("Physical switch"),r.switch_behavior,[['dismiss_and_control',this._t("Dismiss and also control")],['dismiss_only',this._t("Only dismiss")]])}${f('restore',this._t("Restore prior state after condition ends"),r.restore,null,'check')}`}</div>${wake?`<div class="inline"><button type="button" class="btn" data-action="test-wake" data-index="${i}">${this._html("Test behavior")}</button><span class="small grow">${this._html("On-screen simulation only")}</span>${this._hass?.user?.is_admin?`<button type="button" class="btn" data-action="live-wake" data-index="${i}">${this._html("Test on real lights…")}</button>`:''}</div>`:`<h3>${this._html("Additional conditions")}</h3>${f('condition_mode',this._t("Match conditions"),r.condition_mode||'all',[['all',this._t("ALL (AND)")],['any',this._t("ANY (OR)")]])}${(r.conditions||[]).map((c,j)=>`<div class="card"><div class="grid">${f(`conditions.${j}.entity_id`,this._t("Condition entity"),c.entity_id,null,'entity',{domains:['sensor','binary_sensor','input_boolean','switch','input_select','select','light','person','device_tracker','sun']})}${f(`conditions.${j}.condition`,this._t("Comparison"),c.condition,cond)}${c.condition==='equals'?f(`conditions.${j}.empty_value`,this._t("Matching state"),c.empty_value):['above','below'].includes(c.condition)?f(`conditions.${j}.threshold`,this._t("Threshold"),c.threshold,null,'number',{min:-99999,max:99999,step:.1})+f(`conditions.${j}.hysteresis`,this._t("Hysteresis"),c.hysteresis,null,'number',{min:0,max:99999,step:.1}):''}</div><button class="btn danger" data-action="remove-condition" data-index="${i}" data-condition="${j}">${this._html("Remove condition")}</button></div>`).join('')}<button class="btn" data-action="add-condition" data-index="${i}">${this._html("+ Add condition")}</button>`}<p class="hint">${wake?this._t("Timestamp schedules end at the selected time. State/event triggers start the fade immediately. Software steps avoid unsupported long hardware transitions."):this._t("First matching While wins. Manual control dismisses it until the condition clears. A static action sends one command; blink/breathe repeat while active.")}</p></details>`;};
    return `<section class="stage" id="lightlayer-behaviors"><div class="behavior-stage-head"><div class="stage-top">${d.standalone?'':'<span class="stage-number">5</span>'}<div><h2>${this._html("Behaviors")}</h2><p class="hint">${d.standalone?this._html("Assign an action to a gesture."):this._html("Add independent triggers and actions. Outputs are shared by default.")}</p></div></div>${this._behaviorMenu()}</div><div class="behavior-list">${defaultWhen}${(d.rules||[]).map((r,i)=>this._inactiveBehavior(local(r,i),r)).join('')}${(d.behaviors||[]).map((r,i)=>this._inactiveBehavior(special(r,i),r)).join('')}</div></section>`;
  }
  _newBehavior(kind){const d=this._draft;if(d.standalone&&kind!=='when')return;if(kind==='when'){d.rules??=[];d.rules.push({id:'',name:this._t("New When"),enabled:false,trigger:this._newPhysicalTrigger(d.sources,false),action:d.standalone?this._newLocalAction('automation'):{type:'on',brightness_pct:0,kelvin:0,transition:-1},when:{period:'any',light_state:'any',home_mode:'any',cooldown:0}});return;}
    d.behaviors??=[];if(kind==='motion'){if(d.behaviors.some(r=>r.type==='motion'))return;d.behaviors.push({id:'',name:this._t("Motion & Presence"),type:kind,enabled:false,motion_entity:'',lux_entity:'',motion_mode:'presence',motion_timeout:120,motion_on_brightness:0,motion_on_transition:-1,lux_threshold:40,manual_hold_minutes:15});this._motionBase={obj:d.behaviors.at(-1),values:{...d.behaviors.at(-1)}};this._prefillRoom();return;}d.behaviors.push(kind==='wake_up'?{id:'',name:this._t("Wake up"),type:kind,enabled:false,trigger:'timestamp',entity_id:'',cancel_event:'',state:'on',event_type:'',duration_minutes:30,step_seconds:10,wake_target:'fixed',hold_mode:'until_action',hold_minutes:20,after_hold:'profile',start_brightness:1,end_brightness:100,start_kelvin:1800,end_kelvin:4000,curve:'ease_in',only_if_off:true,change_color_temp:true}:{id:'',name:this._t("While"),type:kind,enabled:false,entity_id:'',target:'',condition:'on',empty_value:'empty',threshold:10,hysteresis:2,effect:'on',switch_behavior:'dismiss_and_control',on_seconds:.6,off_seconds:1.4,brightness:35,kelvin:2200,fade_seconds:5,restore:true,change_color_temp:true,condition_mode:'all',conditions:[],color_mode:'temperature',rgb_color:'#ffb060'});
  }
  _behaviorGraph(z,interactive,targets){const j=(id)=>interactive?[id,id,id]:null;return (z.rules||[]).map((r,i)=>{const t=r.trigger||{},a=r.action||{},timer=this._timedOffAction(r);const src=(z.sources||[]).find(s=>this._sourceId(s)===t.source);const trigger=src?this._sourceTitle(src):t.entity_id?this._entityName(t.entity_id):t.at||t.event_type||t.mode||t.type;return this._connection((src?this._graphSource(src,[this._gestureTitle(t.gesture),r.name||this._t("When"),r.enabled===false?this._t("Disabled"): '']):this._graphItem(trigger||this._t("Choose trigger"),[r.name||this._t("When"),r.enabled===false?this._t("Disabled"):'']))+this._ruleConditionGraph(r.when),this._graphItem(this._assignedAction(r),[timer?`${timer.duration_seconds??300} s`:'',a.brightness_pct?`${a.brightness_pct}%`:'',a.transition>=0?`${a.transition}${this._t(" s fade")}`:''].filter(Boolean)),this._actionTargets(r,targets),j(`lightlayer-local-${i}`));}).join('')+(z.behaviors||[]).map((r,i)=>{if(r.type==='motion')return this._connection(`<b>${this._html("MOTION &amp; PRESENCE · {0}",{0:(esc(r.name))})}</b><small>${esc(r.motion_entity?this._presenceNames(r):this._t("Choose sensor"))}${r.enabled===false?this._t(" · Disabled"):''}${r.lux_entity?this._t(" · Lux: ")+esc(this._entityName(r.lux_entity)):''}</small>`,`<b>${this._html("Occupancy + fades")}</b><small>${this._html("Absence delay {0}s · {1}",{0:(esc(r.motion_timeout)),1:(r.motion_mode==='presence'?this._t("Presence"):this._t("Motion"))})}</small>`,targets,interactive?[`lightlayer-behavior-${i}`,`lightlayer-behavior-${i}`,'lightlayer-outputs']:null);const wake=r.type==='wake_up';const trigger=['sunrise','sunset'].includes(r.trigger)?r.trigger:r.entity_id?this._entityName(r.entity_id):this._t("Choose trigger");return this._connection(`<b>${wake?this._t("WAKE UP"):'WHILE'} · ${esc(r.name)}</b><small>${esc(trigger)}${r.enabled===false?this._t(" · Disabled"):''}</small>`,`<b>${wake?this._t("Gradual lighting"):esc(r.effect)}</b><small>${wake?`${esc(r.duration_minutes)} min · ${esc(r.start_brightness)} → ${r.wake_target==='profile'?this._html("Profile at the end of the fade"):esc(r.end_brightness)+'%'}`:esc(r.condition)}</small>`,r.target?this._entityPill(r.target):targets,j(`lightlayer-behavior-${i}`));}).join('');}
  _advanced(){const d=this._draft,hasInputs=d.sources.length>0,hasDouble=(d.rules||[]).some(r=>r.enabled!==false&&r.trigger?.type==='input'&&['double','double_auto','double_software'].includes(r.trigger.gesture)),timing=hasDouble||d.sources.some(s=>s.expose_gestures&&s.gesture_mode!=='native');
    return `<div class="card"><h2>${this._html("State synchronization & reliability")}</h2><div class="grid">${hasInputs?this._field('debounce_ms',this._t("Input debounce (ms)"),'number',{min:0,max:5000,step:50})+this._field('startup_ignore_seconds',this._t("Ignore inputs after HA restart (s)"),'number',{min:0,max:30}):''}${this._field('startup_policy',this._t("On restart"),'select')}${d.relay_outputs.length>1&&!this._scheme(d)&&d.lights.length<=1?this._field('reverse_off',this._t("Reverse output order when turning OFF"),'check'):''}</div>${this._externalOptions()}
<details class="minor-details" id="lightlayer-feedback"><summary>${this._html("Command verification")}</summary>
<p class="hint">${this._html("Verify the reported state and supported brightness / temperature after normal switching. Retries are bounded and cancel on new control. Never power-cycle a device.")}</p>${d.lights.length>1?`${this._field('native_group_commands',this._t("Use matching native groups"),'check')}<p class="hint">${this._html("Sends one command to an exact Hue or Zigbee2MQTT group when all bulbs need the same settings. Each bulb is checked separately.")}</p>${this._field('adaptive_profile_spacing',this._t("Space automatic profile commands after slow HA feedback"),'check')}<p class="hint">${this._html("Adds up to 250 ms between bulbs, at most one second per profile refresh. Manual commands and OFF are unaffected.")}</p>`:''}
${this._field('verify_outputs',this._t("Verify output feedback"),'check')}<div class="grid" data-verification-fields ${d.verify_outputs||(d.lights.length&&this._externalModes().includes('enforce'))?'':'hidden'}>${this._field('verify_attempts',this._t("Maximum retries"),'number',{min:0,max:3})}${this._field('verify_timeout',this._t("Feedback timeout (s)"),'number',{min:1,max:15})}${this._hasBulbs()?this._field('verify_brightness_tolerance',this._t("Brightness tolerance (percentage points)"),'number',{min:1,max:20})+this._field('verify_kelvin_tolerance',this._t("Temperature tolerance (K)"),'number',{min:50,max:1000,step:50}):''}</div></details>
${this._hasBulbs()?`<details class="minor-details" id="lightlayer-manual"><summary>${this._html("Manual scheme override")}</summary>
<p class="hint">${this._html("Explicit HA brightness and color changes suspend only the affected scheme attributes. Schedule changes never turn on an OFF bulb. Use the live overview to resume.")}</p>${this._field('scheme_resume',this._t("Resume automatic scheme"),'select')}<div data-hold-fields ${d.scheme_resume==='timed'?'':'hidden'}>${this._field('scheme_hold_minutes',this._t("Hold duration (minutes)"),'number',{min:1,max:1440})}</div></details>`:''}
${hasInputs?`<details class="minor-details" id="lightlayer-gestures"><summary>${this._html("Gesture detection")}</summary>
<p class="hint">${this._html("Configure actions in When behaviors. Momentary inputs count the selected press edge, not the release.")}</p>${timing?`<div class="grid">${this._gestureTiming()}</div>`:`<p class="small">${this._html("Double-tap timing appears when a software or automatic double-tap When is enabled.")}</p>`}</details>`:''}</div>`;}
  _diagnostics(){const matches=Object.entries(this._hass?.states||{}).filter(([id,state])=>id.startsWith('light.')&&state.attributes.channel===this._draft.key);
    const st=matches.find(([id,s])=>s.attributes?.target_lights?.join(',')===this._draft.lights.join(','))||matches[0];
    return `<details class="card minor-details" id="runtime-diagnostics"><summary>${this._html("Runtime diagnostics")}</summary><p class="hint">${this._html("Read-only state and diagnostics of the generated HA entity.")}</p>
      ${st?`<div class="grid"><div class="metric">${this._html("Virtual entity")}<b style="font-size:13px">${esc(st[0])}</b></div><div class="metric">${this._html("Current state")}<b>${esc(st[1].state)}</b></div><div class="metric">${this._html("Ignored events")}<b>${esc(st[1].attributes.ignored_input_count??0)}</b></div></div><details class="minor-details"><summary>${this._html("Raw entity attributes")}</summary><pre>${esc(JSON.stringify(st[1].attributes,null,2))}</pre></details>`:`<div class="empty">${this._html("This light has not been saved or its virtual light is unavailable. Save and wait for Home Assistant to reload it.")}</div>`}
    </details>`;}
  _sourceId(s){return s.kind==='tasmota_action'?`tasmota_action|${s.device_id||''}|${s.topic||''}|${s.subtype||''}`:s.kind==='event'&&s.remote_role?`event|${s.entity_id}|matter`:s.kind==='z2m_action'?`z2m_action|${s.topic||''}|${s.subtype||''}`:s.kind==='event'&&s.button?`event|${s.entity_id}|button:${s.button}`:['kind','device_id','subtype','entity_id','event_type'].map(k=>String(s[k]||'')).join('|');}
  _sourceTitle(s){return [this._graphDeviceName(s),s.remote_role?this._remoteRoleTitle(s.remote_role):s.subtype||s.event_type,s.button?this._t("Button ")+s.button:''].filter(Boolean).join(' · ');}
  _graphItem(name,details=[]){return `<span class="graph-item"><b>${esc(name)}</b>${details.filter(Boolean).map(d=>`<small>${esc(d)}</small>`).join('')}</span>`;}
  _graphDeviceName(s){
    // Use the same display name resolver in all input lists and maps. A raw
    // topic remains the routing identity, never an inferred HA device ID.
    if(s.kind==='z2m_action'&&s.topic){
      const known=this._devices.filter(d=>d.mqtt_topic===s.topic);
      if(known.length===1&&known[0].name)return known[0].name;
      // The current learning scan knows the exact topic even for an unsaved input.
      if(!known.length&&this._deviceInfo?.mqtt_topic===s.topic&&this._deviceInfo.name)return this._deviceInfo.name;
      // Without metadata, show the configured Z2M friendly name (not the transport
      // prefix), retaining the full topic in source identity and diagnostics.
      return s.topic.startsWith('zigbee2mqtt/')?s.topic.slice('zigbee2mqtt/'.length)||s.topic:s.topic;
    }
    const device=this._devices.find(d=>d.id===s.device_id);
    return device?.name||(s.entity_id?this._entityName(s.entity_id):s.topic||s.device_id||this._t("Physical input"));
  }
  _graphSource(s,details=[]){const action=String(s.subtype||s.event_type||'');const channel=action.match(/(?:^|[_-])(?:l|ch|channel|relay)[_-]?(\d+)(?:$|[_-])/i);const endpoint=s.button?this._t("Button ")+s.button:channel?this._t("Channel {0}",{0:channel[1]}):s.remote_role?this._remoteRoleTitle(s.remote_role):'';return this._graphItem(this._graphDeviceName(s),[ [endpoint,details[0]].filter(Boolean).join(' · '),...details.slice(1)]);}
  _entityPill(id){const state=this._hass?.states?.[id]?.state||'unavailable';return `<span class="entity-pill" data-live-entity="${esc(id)}"><i class="state-dot ${esc(state==='on'?'on':state==='unknown'?'unknown':state==='unavailable'?'unavailable':'')}"></i><b class="graph-entity-name">${esc(this._entityName(id))}</b><small>${esc(id)} · <span data-live-entity-state>${esc(this._t(state))}</span></small></span>`;}
  _connection(trigger,action,target,jumps=null){const normalize=content=>content.includes('class="graph-item"')||content.includes('class="entity-pill"')||content.includes('class="entity-pill ')?content:`<span class="graph-item">${content}</span>`;const node=(kind,label,content,i)=>jumps?`<button type="button" class="node ${kind} graph-jump" data-graph-jump="${esc(jumps[i])}" title="${this._html("Open {2} settings",{2:(esc(label.toLowerCase()))})}"><span class="node-label">${esc(label)} <span aria-hidden="true">↗</span></span>${normalize(content)}</button>`:`<div class="node ${kind}"><span class="node-label">${esc(label)}</span>${normalize(content)}</div>`;return `<div class="connection">${node('trigger',this._t("01 · When"),trigger,0)}<div class="edge" aria-hidden="true">→</div>${node('action',this._t("02 · Then"),action,1)}<div class="edge" aria-hidden="true">→</div>${node('target',this._t("03 · Where"),target,2)}</div>`;}
  _zoneGraph(z,interactive=false){const jumps=(...ids)=>interactive?ids:null;
    const assignments=this._inputAssignments(z);
    const inputs=assignments.filter(x=>x.fallback);const triggers=inputs.map(x=>this._graphSource(x.source,[this._gestureTitle(x.gesture),this._defaultAction(x.source,x.gesture)])).join('');
    const routed=assignments.filter(x=>x.routed.length).map(x=>x.source),unassigned=assignments.filter(x=>!x.fallback&&!x.routed.length&&!x.local.some(({rule})=>rule.enabled!==false));
    const normal=!!triggers;const outputs=[...(z.lights||[]),...(z.relay_outputs||[])];const ownTargets=outputs.map(id=>this._entityPill(id)).join('')||`<small>${this._html("No outputs")}</small>`;
    const {settings,preset}=this._effectiveFadeSettings(z);
    const flow=normal||(!(z.sources||[]).length&&!(z.behaviors||[]).length&&!(z.rules||[]).length)?this._connection(triggers||this._graphItem(this._t("No physical input")),`<b>${normal?this._t("Default switch behavior"):z.default_when_enabled===false?this._t("Default When disabled"):this._t("Light control")}</b><small>${this._hasBulbs(z)?`${this._html("Day {0}% · Night {1}%",{0:(esc(settings.day_brightness)),1:(esc(settings.night_brightness))})}<br>${this._html("Fade {2}s / {3}s",{2:(esc(settings.fade_in)),3:(esc(settings.fade_out))})}`:this._t("Relay ON / OFF")}${preset?' · '+esc(preset):''}</small>`,ownTargets,jumps('lightlayer-inputs',normal?'lightlayer-default-when':'lightlayer-behavior','lightlayer-outputs')):'';
    const shared=this._sharedRules.filter(r=>r.enabled!==false&&this._ruleKeys(r).includes(z.key));
    return flow+(routed.length?`<div class="callout"><b>${this._html("Inputs routed by shared behaviors")}</b>${routed.map(s=>`<span class="entity-pill">${this._graphSource(s)}</span>`).join('')}<small>${this._html("See Shared behaviors for actual destinations.")}</small></div>`:'')+this._behaviorGraph(z,interactive,ownTargets)+(unassigned.length?`<div class="callout"><b>${this._html("Gestures without an active behavior")}</b>${unassigned.map(x=>`<span class="entity-pill">${this._graphSource(x.source,[this._gestureTitle(x.gesture),x.local.length?this._t("Disabled"):this._t("No behavior assigned")])}</span>`).join('')}</div>`:'')+(shared.length?`<div class="status-line">${shared.map(r=>`<span class="chip">${this._html("Rule: {0}",{0:(esc(r.name))})}</span>`).join('')}</div>`:'');}
  _ruleGraph(r){const t=r.trigger||{},a=r.action||{},w=r.when||{};const src=this._ruleSources.find(s=>s.id===t.source)?.source;
    const trigger=t.type==='media'?this._graphItem([t.entity_id||this._t("Media playback"),t.playback,t.media_source].filter(Boolean).join(' · ')):t.type==='input'?src?this._graphSource(src,[this._gestureTitle(t.gesture)]):this._graphItem(this._t("Select linked input")):t.type==='time'?`<b>${esc(t.at||'—')}</b><small>${this._html("Local time")}</small>`:t.type==='home_mode'?`<b>${this._html("Home mode → {0}",{0:(esc(t.mode))})}</b><small>${this._html("Mode changed")}</small>`:t.type==='ha_event'?`<b>${esc(t.event_type||this._t("HA event"))}</b><small>${esc(t.field?`${t.field} = ${t.equals}`:this._t("Any matching event"))}</small>`:`${t.entity_id?this._entityPill(t.entity_id):`<small>${this._html("Select entity")}</small>`}<small>${esc(t.type==='numeric'?`${t.compare} ${t.threshold}`:this._t("Changes to {0}",{0:(t.to||'—')}))}</small>`;
    const actionNames={brightness_step:this._t("Adjust brightness"),toggle:this._t("Toggle light"),on:this._t("Turn on"),off:this._t("Turn off"),profile:this._t("Apply lighting period"),scene:this._t("Run scene"),relay_on:this._t("Relay ON"),relay_off:this._t("Relay OFF")};
    const action=`<b>${esc(actionNames[a.type]||a.type||this._t("Choose action"))}</b><small>${[a.type==='brightness_step'?this._brightnessStepSummary(a):null,a.profile,a.brightness_pct?`${a.brightness_pct}%`:null,a.kelvin?`${a.kelvin} K`:null,a.transition>=0?this._t("{0}s fade",{0:(a.transition)}):null,a.scene_entity,a.relay_entity].filter(Boolean).map(esc).join(' · ')||this._t("Zone defaults")}</small>`;
    const target=r.all_lights?this._html("All lights (including future lights)"):this._ruleKeys(r).map(key=>{const z=this._zones.find(z=>z.key===key);const ids=a.type?.startsWith('relay_')?[a.relay_entity].filter(Boolean):a.type==='scene'?[]:[...(z?.lights||[]),...(z?.relay_outputs||[])];return `<span class="entity-pill">${esc(z?.name||key)}<small>${esc(this._areaName(this._entry?.entity_areas?.[key])||this._t("Unassigned"))}${a.type==='scene'?this._t(" · Scene action (HA determines outputs)"):''}</small>${ids.map(id=>`<small>• ${esc(this._entityName(id))}</small>`).join('')}</span>`;}).join('')||`<small>${this._html("No target light")}</small>`;
    return this._connection(trigger+this._ruleConditionGraph(w),action,target);
  }
  _updateGraph(){const g=this.shadowRoot.querySelector('[data-draft-graph]');if(g&&this._draft)this._patchPreview(g,this._zoneGraph(this._draft,true));const r=this.shadowRoot.querySelector('[data-rule-graph]');if(r&&this._sharedRules[this._editRule])this._patchPreview(r,this._ruleGraph(this._sharedRules[this._editRule]));const timeline=this.shadowRoot.querySelector('[data-timeline]');if(timeline&&this._draft)this._patchPreview(timeline,this._timelineCard());}
  _viewFilter(key,items,areas=false){const f=this._viewFilters[key]||{};return `<div class="filterbar" data-view-filter="${key}"><input type="search" data-view-query placeholder="${this._html("Search {1}…",{1:(key==='zones'?this._t("lights, devices or entities"):this._t("behaviors, triggers or targets"))})}" value="${esc(f.query||'')}" aria-label="${this._html("Search {3}",{3:(key)})}">${areas?`<select data-view-area aria-label="${this._html("Filter lights by HA Area")}"><option value="">${this._html("All areas")}</option><option value="__none__" ${f.area==='__none__'?'selected':''}>${this._html("Unassigned")}</option>${this._areas.map(a=>`<option value="${esc(a.id)}" ${f.area===a.id?'selected':''}>${esc(a.name)}</option>`).join('')}</select>`:`<select data-view-status aria-label="${this._html("Rule status")}"><option value="">${this._html("All rules")}</option><option value="enabled" ${f.status==='enabled'?'selected':''}>${this._html("Enabled")}</option><option value="disabled" ${f.status==='disabled'?'selected':''}>${this._html("Disabled")}</option></select>`}${key==='zones'&&this._mode==='dashboard'?this._overviewSelector():''}<span class="small" data-view-count></span></div>`;}
  _lightSearchText(z){
    if(!z)return '';
    const inputs=(z.sources||[]).flatMap(x=>[this._sourceTitle(x),x.entity_id,x.topic,x.device_id]);
    const referenced=[...(z.lights||[]),...(z.relay_outputs||[]),this._entry?.light_entity_ids?.[z.key],...(z.behaviors||[]).flatMap(b=>[b.motion_entity,...(b.motion_additional||[]),b.lux_entity,b.entity_id,b.target]),...(z.rules||[]).flatMap(r=>[r.trigger?.entity_id,r.action?.scene_entity,r.action?.relay_entity])].filter(Boolean);
    return [z.name,this._areaName(this._entry?.entity_areas?.[z.key]),this._scheme(z)?.name,...inputs,...referenced.flatMap(id=>[id,this._entityName(id)])].filter(Boolean).join(' ');
  }
  _applyViewFilter(bar){const key=bar.dataset.viewFilter;const f={query:bar.querySelector('[data-view-query]')?.value||'',area:bar.querySelector('[data-view-area]')?.value||'',status:bar.querySelector('[data-view-status]')?.value||''};this._viewFilters[key]=f;let count=0;for(const card of this.shadowRoot.querySelectorAll(`[data-view-item="${key}"]`)){const match=fold(f.query).split(/\s+/).filter(Boolean).every(w=>fold(key==='zones'?this._lightSearchText(this._zones.find(z=>z.key===card.dataset.liveKey)):card.textContent).includes(w))&&(!f.area||(f.area==='__none__'?!card.dataset.area:card.dataset.area===f.area))&&(!f.status||card.dataset.status===f.status);const l=key==='zones'?this._liveData(this._zones.find(z=>z.key===card.dataset.liveKey)||{}):null;const f2=this._liveFilter||'all';const visible=match&&(!l||f2==='all'||(f2==='on'?l.state==='on':f2==='active'?l.active:l.problem));card.hidden=!visible;if(visible)count++;}
    if(key==='zones')for(const section of this.shadowRoot.querySelectorAll('[data-overview-group]')){
      section.hidden=!section.querySelector('.zone-card:not([hidden])');
    }
    bar.querySelector('[data-view-count]').textContent=this._t("{0} shown",{0:(count)});const empty=this.shadowRoot.querySelector('[data-live-empty]');if(key==='zones'&&empty)empty.hidden=count>0;}
  _modeChoices(any=false){return [...(any?[['any',this._t("Any mode")]]:[]),...['home','away','sleep','guest','vacation'].map(x=>[x,this._t(x[0].toUpperCase()+x.slice(1))])];}
  _modeControl(){const current=this._entry?.home_mode||'home';return `<div class="mode-control"><span class="eyebrow">${this._html("HOME MODE")}</span><select id="home-mode" aria-label="${this._html("Current home mode")}" ${!this._entryId?'disabled':''}>${this._modeChoices().map(([v,n])=>`<option value="${v}" ${v===current?'selected':''}>${n}</option>`).join('')}</select></div>`;}
  _activityView(){const data=this._activityEntry===this._entryId?this._activity:null;const list=[...(data?.events||[])].reverse();return `<div class="page-title"><div><span class="eyebrow">${this._html("RUNTIME INSPECTOR")}</span><h1>${this._html("Activity history")}</h1><p>${this._html("See accepted inputs, skipped conditions, target commands, failures and interruptions.")}</p></div><div class="row" style="display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end"><button class="btn" data-action="fetch-activity">${this._html("Refresh history")}</button><button class="btn" data-action="download-switch-library" title="${this._html("Export model observations only; review product metadata before sharing.")}">${this._html("Download switch library")}</button><button class="btn primary" data-action="download-debug">${this._html("Download debug logs")}</button></div></div>${this._pressTiming(list)}${this._outputFeedback(data?.zones)}<div class="card"><div class="filterbar"><input id="history-search" type="search" value="${esc(this._historyFilters?.query||'')}" placeholder="${this._html("Search event, device or reason…")}"><select id="history-zone"><option value="">${this._html("All lights")}</option>${this._zones.map(z=>`<option value="${esc(z.key)}" ${this._historyFilters?.zone===z.key?'selected':''}>${esc(z.name)}</option>`).join('')}</select><select id="history-kind"><option value="">${this._html("All events")}</option><option value="problem" ${this._historyFilters?.kind==='problem'?'selected':''}>${this._html("Ignored / errors")}</option><option value="rule" ${this._historyFilters?.kind==='rule'?'selected':''}>${this._html("Rules")}</option><option value="command" ${this._historyFilters?.kind==='command'?'selected':''}>${this._html("Commands")}</option></select></div><div class="activity-list">${list.map(e=>{const type=e.event||'';const problem=type!=='input_release_ignored'&&/skip|error|fail|suppress|unmatched|blocked|ignored|no_eligible/.test(type);const kind=problem?'problem':type.startsWith('rule')?'rule':/command|sequence|desired/.test(type)?'command':'other';const detail=Object.entries(e).filter(([k])=>!['at','zone','zone_name','event','generation'].includes(k)).map(([k,v])=>`${k}: ${typeof v==='object'?JSON.stringify(v):v}`).join(' · ');return `<article class="activity-row" data-history-row data-zone-key="${esc(e.zone)}" data-kind="${kind}"><div class="activity-mark ${problem?'problem':''}"></div><div class="activity-time">${esc(new Date(e.at).toLocaleString())}<small>${esc(e.zone_name||e.zone)}</small></div><div class="grow"><b>${esc(this._eventTitle(e))}</b><small class="history-raw">${esc(type)}</small><small class="history-detail">${esc(detail)}</small></div><span class="chip">#${esc(e.generation??'—')}</span></article>`;}).join('')||`<div class="empty">${data?this._t("No recorded activity yet."):this._t("Click Refresh history to load the journal.")}</div>`}</div><p class="small">${this._html("Last 500 entries per controller. Service success means the command was sent, not proof of the physical light output. Journal is saved locally in HA. Download debug logs exports the full journal and current saved configuration/runtime, regardless of filters. Review entity names, device IDs and error details before sharing.")}</p></div>`;}
  _conflictsView(){const data=this._conflictEntry===this._entryId?this._conflicts:null;return `<div class="page-title"><div><span class="eyebrow">${this._html("HEALTH CHECK")}</span><h1>${this._html("Configuration validation")}</h1><p>${this._html("Find enabled HA automations that reference controlled outputs, shared ownership and unavailable devices.")}</p></div><button class="btn primary" data-action="scan-conflicts">${this._html("Scan now")}</button></div><div class="callout">${this._html("References can be triggers or conditions. Script and scene paths show possible actions. Dynamic targets and groups may be incomplete.")}</div>${data?`<div class="grid stats"><div class="metric">${this._html("Automation candidates")}<b>${data.automations.length}</b></div><div class="metric">${this._html("Overlapping outputs")}<b>${data.collisions.length}</b></div><div class="metric">${this._html("Unavailable")}<b>${data.unavailable.length}</b></div></div>${data.status!=='available'?`<div class="alert error">${this._html("HA automation inspection was incomplete. Other checks remain available.")}</div>`:''}${this._conflictPaths(data)}<div class="card"><h2>${this._html("Existing HA automations")}</h2>${data.automations.map(a=>`<article class="rule-card"><div class="rule-head"><b>${esc(a.name)}</b><button class="btn" data-more-info="${esc(a.automation)}" title="${this._html("Open HA entity details")}">${esc(a.automation)} ↗</button></div>${a.targets.map(t=>`<div class="row"><div><b>${esc(this._entityName(t.entity))}</b><small>${esc(t.entity)} · ${esc(t.zones.map(z=>z.name).join(', '))}</small></div><span class="chip ${t.via.includes(this._t("explicit action target"))?'warn':''}">${esc(t.via.join(' · '))}</span></div>`).join('')}</article>`).join('')||`<p class="hint">${this._html("No enabled automation references found by this scan.")}</p>`}</div><div class="card"><h2>${this._html("Overlapping outputs")}</h2>${data.collisions.map(c=>`<p><b>${esc(c.entity)}</b> · ${esc(c.owners.map(o=>o.name+' ('+o.entry.slice(0,8)+')').join(', '))}</p>`).join('')||`<p class="hint">${this._html("No duplicate ownership found.")}</p>`}</div><div class="card"><h2>${this._html("Unavailable entities")}</h2>${data.unavailable.map(e=>this._entityPill(e)).join('')||`<p class="hint">${this._html("All configured outputs available at scan time.")}</p>`}</div>`:`<div class="card empty">${this._html("Run a scan to check your current HA configuration.")}</div>`}`;}
  _timeline(z,desired){const {settings}=this._effectiveFadeSettings(z);let lights=[...(settings.lights||[])],relays=[...(settings.relay_outputs||[])];if(!desired&&settings.reverse_off){lights.reverse();relays.reverse();}
    const gap=Number(settings.delay_ms||0)/1000,rgap=Number(settings.relay_delay_ms||0)/1000;const offset=desired&&lights.length&&relays.length?(relays.length-1)*rgap+Number(settings.relay_on_settle_ms||0)/1000:0;
    const rows=lights.map((id,i)=>{const t=settings.per_light?.[id]||{};const value=t[desired?'fade_in':'fade_out'];const configured=value!=null&&value>=0?Number(value):Number(settings[desired?'fade_in':'fade_out']||0);let fade=configured,method=t.fade_strategy&&t.fade_strategy!=='auto'?t.fade_strategy:settings.fade_strategy;if(method==='auto')method=desired?'native':'hybrid';if(method==='instant')fade=0;const st=this._hass?.states?.[id];if(st&&!(Number(st.attributes?.supported_features||0)&32)&&method!=='software')fade=0;const modes=st?.attributes?.supported_color_modes||[];if(st&&modes.length&&!modes.some(m=>m!=='onoff'))fade=0;if(desired&&method==='two_step'&&fade&&st?.state!=='on')fade+=Number(settings.fade_start_delay_ms||120)/1000;if(!desired&&['hybrid','two_step'].includes(method)&&fade)fade+=.07;return {id,start:offset+i*gap+Number(t.extra_delay_ms||0)/1000,fade,configured,method,relay:false};});
    const end=Math.max(0,...rows.map(r=>r.start+Math.max(r.fade,r.configured)));if(!desired&&lights.length&&settings.keep_relay_power)relays=[];relays.forEach((id,i)=>rows.push({id,start:(desired?0:end)+i*rgap,fade:0,method:'relay',relay:true}));rows.sort((a,b)=>a.start-b.start);const total=Math.max(.1,...rows.map(r=>r.start+r.fade));return `<div class="timeline"><div class="timeline-axis"><span>0 s</span><span>${(total/2).toFixed(1)} s</span><span>${total.toFixed(1)} s</span></div>${rows.map(r=>`<div class="timeline-row"><span title="${esc(r.id)}">${esc(this._entityName(r.id))}<small>${r.start.toFixed(2)}s · ${r.relay?this._t("relay command"):r.fade.toFixed(2)+'s '+r.method}</small></span><div class="timeline-track"><div class="timeline-bar ${r.relay?'relay':''}" style="left:${Math.min(99,r.start/total*100)}%;width:${Math.max(1,r.fade/total*100)}%"></div></div></div>`).join('')||`<div class="empty">${this._html("Select outputs to see timing.")}</div>`}</div>`;}
  _timelineCard(){return `<div class="card"><h2>${this._html("Sequence timeline")}</h2><p class="hint">${this._html("Estimated command timing for normal light operations, including output order, per-light delays, fades and relay power-up. Edit individual light settings above; the preview updates immediately.")}</p><div class="grid cols2"><div><h3>${this._html("Turn ON")}</h3>${this._timeline(this._draft,true)}</div><div><h3>${this._html("Turn OFF")}</h3>${this._timeline(this._draft,false)}</div></div><p class="small">${this._html("Actual timing can be longer while waiting for confirmed relay power or bulbs to reconnect. Native bulb timing and behavior overrides are not measured here.")}</p></div>`;}
  _simulation(r){const result=this._simResult&&this._simResult.index===this._editRule&&this._simResult.entry===this._entryId?this._simResult.data:null;return `<div class="card simulation"><div class="page-title"><div><h2>${this._html("Dry-run simulation")}</h2><p>${this._html("Evaluate this draft against current or hypothetical light state, time profile and home mode, including cooldown. No commands or events are sent.")}</p></div><button class="btn primary" data-action="simulate-rule">${this._html("Simulate")}</button></div><div class="field"><label>${this._html("Home mode scenario")}</label><select id="sim-mode">${[['current',this._t("Current mode")],...this._modeChoices()].map(([v,n])=>`<option value="${v}" ${(this._simMode||'current')===v?'selected':''}>${n}</option>`).join('')}</select></div><div class="grid cols3" style="margin-top:12px"><div class="field"><label>${this._html("Lighting period scenario")}</label><select id="sim-profile">${[['current',this._t("Current profile")],['day',this._t("Day")],['evening',this._t("Evening")],['night',this._t("Night")]].map(([v,n])=>`<option value="${v}" ${(this._simProfile||'current')===v?'selected':''}>${n}</option>`).join('')}</select></div><div class="field"><label>${this._html("Target light state scenario")}</label><select id="sim-state">${[['current',this._t("Current desired state")],['on',this._t("ON")],['off',this._t("OFF")]].map(([v,n])=>`<option value="${v}" ${(this._simState||'current')===v?'selected':''}>${n}</option>`).join('')}</select></div>${r.trigger?.type==='input'&&r.trigger?.gesture==='any'?`<div class="field"><label>${this._html("Simulated gesture")}</label><select id="sim-gesture">${['toggle','on','off','double','long','release'].map(v=>`<option value="${v}" ${(this._simGesture||'toggle')===v?'selected':''}>${v}</option>`).join('')}</select></div>`:''}</div>${r.when?.conditions?.length?`<p class="hint">${this._html("Additional IF conditions use current Home Assistant states and local time, not the target state or profile overrides.")}</p>`:''}${result?`<div class="simulation-results"><p class="hint">${this._html("Mode: {0} · Rule: {1}",{0:(esc(result.mode)),1:(esc(result.rule))})}</p>${result.zones.map(z=>`<article class="rule-card"><div class="rule-head"><b>${esc(z.name)}</b><span class="chip ${z.blocked?'warn':''}">${esc(z.blocked?this._t("Blocked: ")+z.blocked:this._t("Would execute"))}</span></div><p class="small">${this._html("Initial state {3} · {4} profile{5}",{3:(esc(z.state)),4:(esc(z.profile)),5:(z.rule?this._t(" · Matched ")+esc(z.rule):'')})}</p>${(z.warnings||[]).map(w=>`<p class="hint">${esc(w)}</p>`).join('')}${z.commands.map(c=>`<div class="row"><div><b>${esc(this._entityName(c.entity))}</b><small>${esc(c.action)}${c.brightness?' · '+esc(c.brightness)+'%':''}${c.kelvin?' · '+esc(c.kelvin)+' K':''}${c.available===false?this._t(" · unavailable"):''}</small></div><span class="chip">+${esc(c.start)}s · ${esc(c.duration)}s</span></div>`).join('')}</article>`).join('')}</div>`:`<p class="hint">${this._html("No simulation run yet. You can preview before saving.")}</p>`}<p class="small">${this._html("This assumes the selected trigger occurs and previews its target lights only. Other simultaneous rules, hardware latency, motion/wake-up effects and alert dismissal are not fully simulated.")}</p></div>`;}

  _eventTitle(e){const t=e?.event||'';const titles={occupancy_limit_reached:this._t("Automatic lighting time limit reached. Waiting for fresh occupancy."),occupancy_limit_rearmed:this._t("Occupancy sensor cleared after time limit"),power_recovery_started:this._t("Restoring relay power"),power_waiting_for_lights:this._t("Waiting for bulbs to reconnect"),power_recovery_finished:this._t("Power and bulbs ready"),power_recovery_partial:this._t("Some bulbs still unavailable"),power_recovery_failed:this._t("Power recovery failed"),external_light_state_adopted:this._t("Physical state synchronized"),input_received:this._t("Switch input received"),input_callback_received:this._t("Input signal received"),double_press_waiting:this._t("Waiting for second tap"),double_press_detected:this._t("Double tap recognized"),single_press_confirmed:this._t("Single press recognized"),default_when_dispatched:this._t("Normal switch action"),rule_triggered:this._t("Rule executed"),rule_condition_skipped:this._t("Rule condition not met"),gesture_no_eligible_rule:this._t("No matching eligible action"),gesture_method_selected:this._t("Gesture method selected"),fade_method_selected:this._t("Fade method selected"),duplicate_suppressed:this._t("Duplicate input filtered"),input_release_ignored:this._t("Button release ignored"),desired_state:this._t("Lighting command requested"),target_command_ok:this._t("Output command sent"),relay_command_sent:this._t("Relay command sent"),output_confirmed:this._t("Output confirmed by reported state"),output_retry:this._t("Retrying output command"),output_verification_failed:this._t("Output verification failed"),output_sequence_error:this._t("Output sequence failed"),sequence_error:this._t("Output sequence failed"),sequence_commands_finished:this._t("Command sequence finished"),slow_off_started:this._t("Timed OFF started"),slow_off_completed:this._t("Timed OFF completed"),slow_off_cancelled:this._t("Timed OFF cancelled"),target_error:this._t("Output unavailable or failed"),registry_reference_updated:this._t("HA reference updated"),adopted_after_startup:this._t("State restored from outputs"),sequence_interrupted:this._t("Previous sequence interrupted")};return titles[t]||t.replaceAll('_',' ')||this._t("No recorded activity");}
  _controlState(z){
    const id=this._entry?.light_entity_ids?.[z.key], state=this._hass?.states?.[id], a=state?.attributes||{};
    const registered=this._entityMeta[id]?.platform;
    // Reject stale mappings, missing entities and physical outputs. A known supply
    // relay may keep a generated light available even while bulbs are unpowered.
    const owned=typeof id==='string'&&/^light\.[a-z0-9_]+$/.test(id)&&a.channel===z.key&&['on','off','unknown'].includes(a.observed_state)&&(!registered||registered==='lightlayer')&&!(z.lights||[]).includes(id);
    const available=owned&&['on','off'].includes(state?.state)&&typeof this._hass?.callService==='function';
    const observed=['on','off'].includes(state?.state)?a.observed_state:'unknown';
    const busy=this._controlPending.has(id);
    const modes=Array.isArray(a.supported_color_modes)?a.supported_color_modes:[];
    const bulbs=(z.lights||[]).map(eid=>this._hass?.states?.[eid]);
    const known=bulbs.filter(st=>Array.isArray(st?.attributes?.supported_color_modes)&&st.attributes.supported_color_modes.length);
    const dim=modes.some(m=>!['onoff','unknown'].includes(m))&&bulbs.length>0&&(!known.length||known.length<bulbs.length||known.some(st=>st.attributes.supported_color_modes.some(m=>!['onoff','unknown'].includes(m))));
    const brightness=typeof a.brightness==='number'&&Number.isFinite(a.brightness)?Math.max(1,Math.min(100,Math.round(a.brightness*100/255))):null;
    const onDisabled=!available||busy||(observed==='on'&&a.desired_state!=='off'&&!a.sleep_fade_active&&!a.active_behavior);
    const offDisabled=!available||busy||(observed==='off'&&a.desired_state!=='on');
    return {id,a,owned,available,observed,busy,dim,brightness,onDisabled,offDisabled};
  }
  _communicationState(z,c){
    const l=this._liveData(z),verification=Object.values(c.a.output_verification||{});
    const error=this._controlErrors.get(c.id)||(!c.available?this._t("Managed light is not available"):'')||c.a.last_error||(verification.some(v=>v.status==='failed')?this._t("Output verification failed"):'');
    if(c.busy)return {state:'pending',text:this._t("Sending command…")};
    if(c.owned&&c.a.output_sequence_running)return {state:'pending',text:l.recent?.event==='power_waiting_for_lights'?this._t("Waiting for bulbs"):l.recent?.event==='power_recovery_started'?this._t("Restoring power"):this._t("Sending output sequence")};
    if(c.owned&&verification.some(v=>v.status==='pending'))return {state:'pending',text:this._t("Verifying output…")};
    if(!error&&c.owned&&c.a.external_warning)return {state:'error',text:c.a.external_warning==='repeated'?this._t("Repeated output conflicts"):this._t("Output mismatch")};
    return error?{state:'error',text:String(error)}:{state:'idle',text:''};
  }
  _communicationLogs(c){
    // Inspect only the bounded, privacy-minimized HA state activity for this owned light.
    // These are runtime summaries, not packet captures or proof of physical delivery.
    const allowed=new Set(['desired_state','relay_command_sent','target_command_ok','target_error','output_confirmed','output_retry','output_verification_failed','output_sequence_error','sequence_commands_finished','sequence_error','sequence_interrupted','bulb_command_skipped','supply_off_skipped','power_recovery_started','power_waiting_for_lights','power_recovery_finished','power_recovery_partial','power_recovery_failed','output_interrupted_external_service','output_interrupted_external_state']);
    if(!c.owned||!Array.isArray(c.a.recent_activity))return [];
    return c.a.recent_activity.filter(e=>e&&allowed.has(e.event)).slice(-5).reverse().map(e=>({event:e.event,at:typeof e.at==='string'?e.at:''}));
  }
  _communicationPopover(c,communication){
    const logs=this._communicationLogs(c);
    const rows=logs.map(e=>{
      const date=new Date(e.at),valid=Number.isFinite(date.getTime());
      return `<div class="communication-log"><time${valid?` datetime="${esc(date.toISOString())}"`:''}>${valid?esc(date.toLocaleTimeString(this._locale.language)):'—'}</time><span>${esc(this._eventTitle(e))}</span></div>`;
    }).join('');
    return `<div class="communication-current">${esc(communication.text||this._t("Idle"))}</div><div class="communication-heading">${this._html("Recent communication")}</div>${rows||`<div class="communication-empty">${this._html("No recent communication recorded")}</div>`}`;
  }
  _bindCommunication(indicator){
    const trigger=indicator.querySelector('summary');
    // Hover opens temporarily; clicking (including touch/keyboard) pins the same
    // disclosure. Escape, a second click or leaving an unpinned hover closes it.
    indicator.addEventListener('pointerenter',e=>{if(e.pointerType==='mouse'){indicator._hovering=true;indicator.open=true;}});
    indicator.addEventListener('pointerleave',e=>{if(e.pointerType==='mouse'){indicator._hovering=false;if(!indicator._pinned)indicator.open=false;}});
    trigger.addEventListener('click',e=>{e.preventDefault();indicator._pinned=!indicator._pinned;indicator.open=indicator._pinned;});
    indicator.addEventListener('keydown',e=>{if(e.key==='Escape'){indicator._pinned=false;indicator.open=false;trigger.focus();}});
    indicator.addEventListener('focusout',e=>{if(!indicator.contains(e.relatedTarget)&&!indicator._hovering){indicator._pinned=false;indicator.open=false;}});
  }
  _communicationMarkup(){
    return `<details class="control-communication" data-control-communication="idle"><summary aria-label="${this._html("Communication status")}"><span class="communication-dot" aria-hidden="true"></span></summary><div class="communication-popover"></div></details><span class="communication-announcement" role="status" aria-live="polite"></span>`;
  }
  _controlMarkup(z){
    return `<div class="control-power"><div class="control-observed" aria-live="polite" data-control-observed="unknown"><span class="control-state-label">${this._html("Reported state")}</span><strong><i aria-hidden="true"></i><span data-control-state>${this._html("Not available")}</span></strong></div><div class="control-actions"><button class="btn" data-control-command="on" aria-label="${this._html("Turn on")} · ${esc(z.name)}">${this._html("Turn on")}</button><button class="btn" data-control-command="off" aria-label="${this._html("Turn off")} · ${esc(z.name)}">${this._html("Turn off")}</button><button class="btn control-more" data-control-command="more" aria-label="${this._html("More information")} · ${esc(z.name)}" title="${this._html("More information")}">⋯</button>${this._communicationMarkup()}</div></div><div class="control-brightness" hidden><label><span>${this._html("Brightness")}</span><output data-control-value>—</output><input data-control-brightness type="range" min="1" max="100" step="1" value="1" aria-label="${this._html("Brightness")} · ${esc(z.name)}"></label></div>`;
  }
  _updateControls(){
    for(const el of this.shadowRoot.querySelectorAll('[data-live-control]')){
      const z=this._zones.find(z=>z.key===el.dataset.liveControl);if(!z)continue;
      const c=this._controlState(z),on=el.querySelector('[data-control-command="on"]'),off=el.querySelector('[data-control-command="off"]'),more=el.querySelector('[data-control-command="more"]');
      const power=el.querySelector('[data-control-command=power]');
      if(power){const onState=c.owned&&c.observed==='on';power.dataset.state=c.owned?c.observed:'unknown';power.setAttribute('aria-checked',String(onState));power.title=onState?this._t("Turn off"):this._t("Turn on");power.disabled=this._busy||!c.available||c.busy||(onState?c.offDisabled:c.onDisabled);}else{on.disabled=c.onDisabled;off.disabled=c.offDisabled;more.disabled=!c.owned;}
      // Show reported state, not the last button pressed or a pending command.
      // A stale/foreign mapping must not show a successful ON or OFF state.
      const state=this._liveData(z).state;
      const observed=el.querySelector('[data-control-observed]'),stateText=el.querySelector('[data-control-state]');
      const stateLabel=state==='on'?this._t("ON"):state==='off'?this._t("OFF"):this._t("Not available");
      if(observed&&observed.dataset.controlObserved!==state)observed.dataset.controlObserved=state;
      if(stateText&&stateText.textContent!==stateLabel)stateText.textContent=stateLabel;
      on?.setAttribute('aria-pressed',String(c.owned&&c.observed==='on'));off?.setAttribute('aria-pressed',String(c.owned&&c.observed==='off'));
      const wrap=el.querySelector('.control-brightness'),slider=el.querySelector('[data-control-brightness]'),value=el.querySelector('[data-control-value]');
      wrap.hidden=!c.dim;slider.disabled=!!(power&&this._busy)||!c.available||c.busy||c.observed!=='on'||c.a.desired_state==='off'||c.brightness===null;
      // Do not reset the thumb while the user is dragging. Only a committed
      // change sends a service call; periodic updates never send commands.
      if(!slider._editing||slider.disabled){slider._editing=false;const actual=c.available&&c.observed==='on'?c.brightness:null;slider.value=String(actual??1);value.textContent=actual===null?'—':`${actual}%`;if(power)this._updateBulb(el,z,c);}
      const communication=this._communicationState(z,c),indicator=el.querySelector('[data-control-communication]'),trigger=indicator.querySelector('summary'),message=indicator.querySelector('.communication-popover'),announcement=el.querySelector('.communication-announcement');
      if(indicator.dataset.controlCommunication!==communication.state)indicator.dataset.controlCommunication=communication.state;
      const label=communication.text||this._t("Idle");
      if(announcement.textContent!==communication.text)announcement.textContent=communication.text;
      trigger.setAttribute('aria-label',this._t("Communication status")+': '+label);
      const html=this._communicationPopover(c,communication);if(message._historyHTML!==html){message.innerHTML=html;message._historyHTML=html;}
    }
  }
  _bindControls(){
    for(const el of this.shadowRoot.querySelectorAll('[data-live-control]')){
      const key=el.dataset.liveControl;
      this._bindCommunication(el.querySelector('[data-control-communication]'));
      for(const b of el.querySelectorAll('[data-control-command]'))b.onclick=()=>this._controlLight(key,b.dataset.controlCommand);
      const slider=el.querySelector('[data-control-brightness]');
      slider.onpointerdown=()=>{slider._editing=true;};
      slider.oninput=()=>{slider._editing=true;el.querySelector('[data-control-value]').textContent=`${slider.value}%`;el.style.setProperty('--level',`${slider.value}%`);};
      slider.onchange=()=>{const value=Number(slider.value);slider._editing=false;void this._controlLight(key,'brightness',value);};
      const reset=()=>{slider._editing=false;this._updateControls();};
      slider.onpointerup=()=>setTimeout(reset,0);slider.onpointercancel=reset;slider.onblur=reset;
    }
  }
  async _controlLight(key,command,value){
    const z=this._zones.find(z=>z.key===key);if(!z)return;
    const c=this._controlState(z);
    if(command==='more'){if(c.owned)this.dispatchEvent(new CustomEvent('hass-more-info',{detail:{entityId:c.id},bubbles:true,composed:true}));return;}
    if(!c.available||c.busy)return 'skipped';
    if(command==='power')command=c.observed==='on'?'off':'on';
    if(command==='on'&&c.onDisabled||command==='off'&&c.offDisabled)return;
    if(!['on','off','brightness'].includes(command))return;
    if(command==='brightness'&&(!c.dim||c.observed!=='on'||c.a.desired_state==='off'||c.brightness===null||!Number.isInteger(value)||value<1||value>100))return;
    const data={entity_id:c.id};if(command==='brightness')data.brightness_pct=value;
    this._controlErrors.delete(c.id);this._controlPending.add(c.id);this._updateControls();
    try{await this._hass.callService('light',command==='off'?'turn_off':'turn_on',data);return 'sent';}
    catch(e){this._controlErrors.set(c.id,this._t("Command failed: {0}",{0:String(e?.message||e)}));return 'failed';}
    finally{this._controlPending.delete(c.id);this._updateControls();}
  }
  _liveData(z){const id=this._entry?.light_entity_ids?.[z.key];const v=this._hass?.states?.[id];const a=v?.attributes||{};const outputs=[...new Set([...(z.lights||[]),...(z.relay_outputs||[]),...(z.behaviors||[]).filter(r=>r.enabled!==false).map(r=>r.target)].filter(Boolean))].map(id=>({id,state:this._hass?.states?.[id]?.state||'unavailable'}));const bad=outputs.filter(x=>['unknown','unavailable'].includes(x.state));const invalidMapping=(a.channel!=null&&a.channel!==z.key)||(this._entityMeta[id]?.platform&&this._entityMeta[id].platform!=='lightlayer');const state=invalidMapping||!['on','off'].includes(v?.state)?'unknown':(['on','off','unknown'].includes(a.observed_state)?a.observed_state:v.state);const events=Array.isArray(a.recent_activity)?a.recent_activity:[];const recent=events.at(-1);const reason=events.slice().reverse().find(e=>['desired_state','rule_triggered','default_when_dispatched','gesture_no_eligible_rule','rule_condition_skipped','slow_off_started','slow_off_cancelled','adopted_after_startup'].includes(e.event));const waiting=Number(a.pending_press_count||0)>0;const sequence=!!a.output_sequence_running;const active=!!(a.sleep_fade_active||a.active_behavior||waiting||sequence);const supplyOff=!!((z.lights||[]).length&&(z.relay_outputs||[]).length&&(z.relay_outputs||[]).some(eid=>this._hass?.states?.[eid]?.state==='off'));const problem=!!(bad.length||a.last_error||state==='unknown'||!outputs.length||(supplyOff&&(a.desired_state==='on'||z.keep_relay_power)));const tone=problem?'problem':active?'active':state;const activity=a.sleep_fade_active?(a.sleep_fade_mode==='delayed_off'?this._t("Delayed OFF"):this._t("Gradual switch-off")):a.active_behavior?String(a.active_behavior):waiting?this._t("Waiting for second tap"):sequence?(recent?.event==='power_waiting_for_lights'?this._t("Waiting for bulbs"):recent?.event==='power_recovery_started'?this._t("Restoring power"):this._t("Sending output sequence")):this._t("Idle");return {id,a,state,outputs,bad,active,problem,tone,activity,recent,reason,supplyOff};}
  _liveMarkup(z,view='full'){const l=this._liveData(z),a=l.a;const on=l.outputs.filter(x=>x.state==='on').length;const why=l.reason;const reasons={physical:this._t("Physical switch"),virtual_light:this._t("HA control"),motion:this._t("Motion / presence"),schedule:this._t("Lighting schedule"),external:this._t("External control")};const whyText=why?[this._eventTitle(why),why.rule,reasons[why.reason]||why.reason,why.condition].filter(Boolean).join(' · '):'';const t=Date.parse(l.recent?.at||'');const status=l.state==='unknown'?this._t("Not available"):l.state==='on'?this._t("ON"):this._t("OFF");const error=l.bad.length?this._t("{0} unavailable output{1}",{0:(l.bad.length),1:(l.bad.length===1?'':'s')}):a.last_error?String(a.last_error):!l.outputs.length?this._t("No outputs configured"):l.state==='unknown'?this._t("Virtual light state not available"):'';const next=a.wake_up_next_alarm;const nextTime=this._wakeTime(next);
    const stateLine=`<div class="live-state-line"><strong>${esc(status)}</strong><span class="live-pill ${esc(l.tone)}">${esc(l.problem?this._t("Needs attention"):l.active?l.activity:l.state==='on'?this._t("Light on"):this._t("Idle"))}</span></div>`;
    const outputSummary=`<div class="live-detail">${this._html("{3}/{4} outputs ON{5}{6}",{3:(on),4:(l.outputs.length),5:(a.active_profile&&(view==='full'||!a.scheme_period)?' · '+esc(a.active_profile)+this._t(" profile"):''),6:((a.manual_override_active&&(view==='full'||!a.scheme_override_active))?this._t(" · Manual override"):'')})}</div>`;
    const communicationDetails=`${Object.keys(a.output_verification||{}).length?`<div class="live-detail"><b>${this._html("Verification:")}</b> ${esc(Object.values(a.output_verification).map(v=>v.status).join(' · '))}</div>`:''}${l.supplyOff?`<div class="live-detail">${this._html("Supply relay OFF · restored on next ON request")}</div>`:''}${a.desired_state&&a.observed_state&&a.desired_state!==a.observed_state?`<div class="live-detail">${this._html("Requested: {0} · reported: {1}",{0:(esc(this._t(a.desired_state.toUpperCase()))),1:(esc(this._t(a.observed_state.toUpperCase())))})}</div>`:''}${error?`<div class="live-detail"><b>${esc(error)}</b></div>`:''}`;
    const summary=`${view==='compact'?'':outputSummary}${a.scheme_period?`<div class="live-detail">${this._html("Scheme: {0} · {1}%{2}{3}",{0:(esc(["Day","Evening","Night"].includes(a.scheme_period)?this._t(a.scheme_period):a.scheme_period)),1:(esc(a.scheme_brightness)),2:(a.scheme_kelvin?' · '+esc(a.scheme_kelvin)+' K':''),3:(a.scheme_schedule_note?' · '+esc(a.scheme_schedule_note):'')})}</div>`:''}${a.scheme_override_active?`<div class="live-detail"><b>${this._html("Scheme paused: {0}",{0:(esc((a.scheme_override_attributes||[]).map(x=>this._t(x)).join(', ')))})}</b>${a.scheme_override_remaining_seconds?' · '+esc(a.scheme_override_remaining_seconds)+this._t(" s left"):''} <button class="quick-link" data-live-action="resume-scheme" data-key="${esc(z.key)}">${this._html("Resume")}</button></div>`:''}${(z.behaviors||[]).some(b=>b.type==='motion'&&b.enabled!==false)?`<div class="live-detail">${a.occupancy_suspended_seconds?`${a.occupancy_suspended_seconds===-1?this._html("Occupancy paused"):this._html("Occupancy paused · {0} min" ,{0:(Math.ceil(a.occupancy_suspended_seconds/60))})} <button class="quick-link" data-live-action="occupancy-resume" data-key="${esc(z.key)}">${this._html("Resume")}</button>`:`${this._html("Vacancy delay {0} s",{0:(esc(a.occupancy_current_timeout??'—'))})} <button class="quick-link" data-live-action="occupancy-suspend" data-key="${esc(z.key)}">${this._html("Pause…")}</button>`}</div>`:''}${view==='full'?communicationDetails:''}${view==='full'&&l.problem&&l.active?`<div class="live-detail">${esc(l.activity)}</div>`:''}`;
    const details=`<div class="live-output-list">${l.outputs.map(x=>`<span class="live-output" title="${esc(x.id)}"><i class="state-dot ${esc(x.state)}"></i>${esc(this._entityName(x.id))} · ${esc(this._t(x.state))}</span>`).join('')}</div>${Object.keys(a.last_fade_decisions||{}).length?`<div class="live-detail">${this._html("Last fade: {0}",{0:(esc([...new Set(Object.values(a.last_fade_decisions).map(d=>d.direction.toUpperCase()+' · '+this._fadeName(d.method)))].join(' / ')))})}</div>`:''}${Object.keys(a.last_gesture_decisions||{}).length?`<div class="live-detail">${this._html("Last double: {0}",{0:(esc(Object.values(a.last_gesture_decisions).sort((x,y)=>String(y.at).localeCompare(String(x.at)))[0].method))})}</div>`:''}`;
    const nextAlarm=this._wakeOverview(z,a)||`${nextTime?`<div class="live-detail">${this._html("Next wake-up:")} <b>${esc(nextTime)}</b></div>`:''}`;
    const activity=`<div class="live-activity"><small>${this._html("LAST ACTIVITY{19}",{19:(Number.isFinite(t)?' · '+esc(new Date(t).toLocaleTimeString(this._locale.language)):'')})}</small><b>${esc(this._eventTitle(l.recent))}</b>${whyText?`<small>${this._html("Context: {0}",{0:(esc(whyText))})}</small>`:''}</div>`;
    // Status, warnings, active behaviors and action buttons are always visible.
    // Physical output names and the historical decisions remain available on demand.
    if(view==='compact'){
      const behaviorActive=!!(a.sleep_fade_active||a.active_behavior||Number(a.pending_press_count||0)>0);
      const note=[l.problem?this._t("Needs attention"):'',error,behaviorActive?l.activity:''].filter(Boolean).join(' · ');
      const outputText=this._t("{3}/{4} outputs ON{5}{6}",{3:on,4:l.outputs.length,5:a.active_profile&&!a.scheme_period?' · '+a.active_profile+this._t(" profile"):'',6:a.manual_override_active&&!a.scheme_override_active?this._t(" · Manual override"):''});
      const line=[note,outputText].filter(Boolean).join(' · ');
      const latest=`<div class="compact-activity" title="${esc(l.recent?this._eventTitle(l.recent):'')}"><span class="small">${l.recent&&Number.isFinite(t)?esc(new Date(t).toLocaleTimeString(this._locale.language)):this._html("LAST ACTIVITY{19}",{19:''})}</span><span>${l.recent?esc(this._eventTitle(l.recent)):'—'}</span></div>`;
      return `<div class="live-detail compact-line${l.problem?' compact-warning':''}" title="${esc(line)}">${esc(line)}</div>${summary}${nextAlarm}${latest}`;
    }
    if(view==='details')return `${this._explainLight(z,l)}${communicationDetails}${details}${activity}`;
    return `${stateLine}${summary}${details}${nextAlarm}${activity}`;
  }
  _updateLive(){this._sceneStatus();this._refreshOutputCapabilities();this._updateAutomatic();this._updateControls();const root=this.shadowRoot;if(!root)return;const zones=this._zones;const live=new Map(zones.map(z=>[z.key,this._liveData(z)]));for(const el of root.querySelectorAll('[data-live-zone],[data-live-detail-zone]')){const z=zones.find(x=>x.key===(el.dataset.liveZone||el.dataset.liveDetailZone));if(!z)continue;const html=this._liveMarkup(z,el.dataset.liveView||'full');if(el._liveHTML!==html){el.innerHTML=html;el._liveHTML=html;el.querySelectorAll('[data-live-action]').forEach(b=>b.addEventListener('click',()=>this._act(b.dataset.liveAction,b))); }const card=el.closest('.zone-card');if(card)card.dataset.liveTone=live.get(z.key).tone;}for(const el of root.querySelectorAll('[data-side-live]')){const l=live.get(el.dataset.sideLive);if(!l)continue;const cls='side-live live-pill '+l.tone,txt=l.problem?'!':l.active?this._t("Active"):l.state==='on'?this._t("ON"):l.state==='off'?this._t("OFF"):'?';if(el.className!==cls)el.className=cls;if(el.textContent!==txt)el.textContent=txt;el.title=l.problem?this._t("Needs attention"):l.activity;}this._updateLightsList();this._updateOverviewBrief();const counts={all:zones.length,on:0,active:0,problem:0};for(const l of live.values()){if(l.state==='on')counts.on++;if(l.active)counts.active++;if(l.problem)counts.problem++;}for(const el of root.querySelectorAll('[data-live-count]'))el.textContent=counts[el.dataset.liveCount];for(const el of root.querySelectorAll('[data-live-filter]'))el.setAttribute('aria-pressed',String((this._liveFilter||'all')===el.dataset.liveFilter));const bar=root.querySelector('[data-view-filter="zones"]');if(bar)this._applyViewFilter(bar);for(const el of root.querySelectorAll('[data-live-entity]')){const state=this._hass?.states?.[el.dataset.liveEntity]?.state||'unavailable';el.querySelector('i').className='state-dot '+state;el.querySelector('[data-live-entity-state]').textContent=this._t(state);}for(const el of root.querySelectorAll('[data-behavior-runtime]')){const l=live.get(this._zoneKey);const b=l?.a.channel===this._zoneKey&&l.a.behaviors?.find(x=>x.id===el.dataset.behaviorRuntime);let status='';if(b?.type==='wake_up'&&b.status){const rule=this._zones.find(z=>z.key===this._zoneKey)?.behaviors?.find(r=>r.id===b.id);status=(this._dirty?this._t("Saved behavior")+' · ':'')+this._wakeStatus(b,rule);}else if(b?.active)status=this._t("Running now");else if(b?.dismissed)status=this._t("Dismissed until reset");else if(b?.next_alarm&&Number.isFinite(Date.parse(b.next_alarm)))status=this._t("Next: ")+this._wakeTime(b.next_alarm);else if(b?.condition_met===true)status=this._t("Condition met");el.textContent=status;el.hidden=!status;}}
  _dashboard(){if(this._entryId&&!this._zones.length)return `<div class="page-title"><div><span class="eyebrow">${this._html("GET STARTED")}</span><h1>${this._html("Create your first light")}</h1><p>${this._html("Combine the devices you already have into a managed Home Assistant light.")}</p></div><button class="btn primary" data-action="new-zone">${this._html("+ Add first light")}</button></div><div class="card"><h2>${this._html("Start with one light")}</h2><p class="hint">${this._html("Your existing hardware and HA automations are not changed just by opening this editor.")}</p><div class="row"><div class="grow"><b>${this._html("1. Choose the wiring type")}</b><div class="meta">${this._html("Conventional light behind a smart relay, smart bulb with a power relay, or directly powered smart bulb.")}</div></div></div><div class="row"><div class="grow"><b>${this._html("2. Select controlled devices")}</b><div class="meta">${this._html("Choose the existing HA light or switch entities. Only link relays that actually control or supply this light.")}</div></div></div><div class="row"><div class="grow"><b>${this._html("3. Configure switching and lighting")}</b><div class="meta">${this._html("Link a physical input if needed, select a lighting scheme or custom values, then add optional behaviors.")}</div></div></div><div class="row"><div class="grow"><b>${this._html("4. Save and test")}</b><div class="meta">${this._html("Use the generated light in HA. Test ON and OFF, then test the switch. Resolve conflicts before hiding original devices.")}</div></div></div><div class="callout">${this._html("For smart bulbs, configure relay detachment on the device itself when appropriate. LightLayer never assumes which relay provides power. Keep other automations from controlling the same outputs while testing.")}</div><button class="btn primary" data-action="new-zone">${this._html("Configure a light")}</button></div><div class="card"><h2>${this._html("Already have a backup?")}</h2><p>${this._html("Import a schema-v4 configuration rather than creating lights again.")}</p><div class="inline"><button class="btn" data-global="controllers">${this._html("Configuration backups")}</button><button class="btn" data-action="setup-open">${this._html("Setup guide")}</button></div></div>`;return `<div class="page-title"><div><span class="eyebrow">${this._html("CONTROL CENTER")}</span><h1>${this._html("Lighting overview")}</h1><p>${this._html("Live light state, active behavior and recent activity.")}</p><p class="hint">${this._html("Control managed lights directly; changes use the same rules as normal HA light controls.")}</p></div><button class="btn primary" data-action="new-zone">${this._html("+ New light")}</button></div>${this._availableRecipeMarkup()}${this._lightsCards()}<div class="section-title"><h2>${this._html("Shared configuration")}</h2></div><div class="card"><div class="row"><div><b>${this._html("Shared behaviors")}</b><div class="meta">${this._html("{3} enabled · {4} total",{3:(this._sharedRules.filter(r=>r.enabled!==false).length),4:(this._sharedRules.length)})}</div></div><button class="btn" data-global="rules">${this._html("Manage behaviors")}</button></div><div class="row"><div><b>${this._html("Lighting schemes")}</b><div class="meta">${this._html("{5} schemes",{5:(this._sharedProfiles.length)})}</div></div><button class="btn" data-global="profiles">${this._html("Manage schemes")}</button></div></div>`;}
  _overviewCard(z,mode){const area=this._entry?.entity_areas?.[z.key]||'';return `<article class="card zone-card" data-view-item="zones" data-live-key="${esc(z.key)}" data-area="${esc(area)}"><div class="zone-top"><div>${mode==='room'?'':`<span class="eyebrow">${esc(this._areaName(area)||this._t("UNASSIGNED"))}</span>`}<h2>${esc(z.name)}</h2><span class="small">${esc(this._typeLabel(z))} · ${esc(this._scheme(z)?.name||this._t("Custom"))}</span></div><button class="btn" data-zone="${esc(z.key)}">${this._html("Configure")}</button></div><div data-live-control="${esc(z.key)}" class="overview-control">${this._controlMarkup(z)}</div><div data-live-zone="${esc(z.key)}" data-live-view="compact" class="compact-live">${this._liveMarkup(z,'compact')}</div>${this._sleepCard(z.key)}<div class="live-card-footer">${this._hass?.user?.is_admin?`<button class="quick-link" data-action="diagnose" data-key="${esc(z.key)}">${this._html("Diagnose this light")}</button>`:''}<details class="live-connections" id="overview-connections-${esc(z.key)}"><summary>${this._html("Why this state? · Connections")}</summary><div data-live-detail-zone="${esc(z.key)}" data-live-view="details">${this._liveMarkup(z,'details')}</div><div class="small live-connection-count">${this._html("{10} inputs · {11} enabled local behaviors",{10:((z.sources||[]).length),11:((z.rules||[]).filter(r=>r.enabled!==false).length+(z.behaviors||[]).filter(r=>r.enabled!==false).length+(z.default_when_enabled!==false?1:0))})}</div>${this._zoneGraph(z)}</details><button class="quick-link" data-action="zone-history" data-key="${esc(z.key)}">${this._html("View activity ↗")}</button></div></article>`;}
  _lightsCards(){return `<div class="live-metrics" aria-label="${this._html("Filter live lights")}">${[['all',this._t("All lights")],['on',this._t("Lights on")],['active',this._t("Active actions")],['problem',this._t("Needs attention")]].map(([key,title])=>`<button class="live-metric" data-live-filter="${key}" aria-pressed="false"><b data-live-count="${key}">0</b><span>${esc(title)}</span></button>`).join('')}</div><div class="section-title"><h2>${this._html("Lights")}</h2><button class="btn" data-action="all-history">${this._html("Activity history")}</button></div>${this._viewFilter('zones',this._zones,true)}<div class="live-legend">${this._html("Live HA states · Command status does not prove physical light output.")}</div>${this._overviewCards()}<div class="empty live-empty" data-live-empty hidden>${this._html("No lights match the selected filters.")}</div>`;}
  _resetLightsSelection(){this._batchPreview=null;this._lastBatch=null;this._selectedLights.clear();this._lightsAreaOpen=Object.create(null);this._lightsQuery='';this._lightsArea='';this._lightsState='';this._lightsScroll=0;}
  _compactStatus(z){const l=this._liveData(z),a=l.a;const enabled=this._controlState(z).owned&&typeof a.management_enabled==='boolean'?a.management_enabled:z.management_enabled!==false;const state=l.state==='on'?this._t("ON"):l.state==='off'?this._t("OFF"):this._t("Not available");const flags=[l.problem?this._t("Needs attention"):null,!enabled?this._t("Disabled"):this._t("Enabled")].filter(Boolean).join(' · ');const scheme=this._scheme(z)?.name||a.scheme_period||a.active_profile;const action=(a.sleep_fade_active||a.active_behavior||Number(a.pending_press_count||0)>0)?l.activity:(enabled&&scheme?String(scheme):'');const temp=l.state==='on'&&a.color_temp_kelvin?`${a.color_temp_kelvin} K`:'';const end=Date.parse(a.sleep_fade_ends_at||'');const remaining=a.sleep_fade_active?Math.max(0,Math.ceil(Number.isFinite(end)?(end-Date.now())/1000:Number(a.sleep_fade_remaining_seconds)||0)):null;const meta=[action,temp,remaining!==null?`${Math.floor(remaining/60)}:${String(remaining%60).padStart(2,'0')}`:null,l.bad.length?this._t("{0} unavailable output{1}",{0:l.bad.length,1:l.bad.length===1?'':'s'}):null].filter(Boolean).join(' · ');return `<div class="live-state-line"><span class="light-state-text">${esc(state)}</span><span class="live-pill ${esc(l.problem?'problem':enabled&&l.state==='on'?'on':'off')}">${esc(flags)}</span></div><div class="meta" title="${esc(meta)}">${esc(meta)}</div>${a.sleep_fade_active?`<button class="quick-link" data-live-action="cancel-sleep" data-sleep-key="${esc(z.key)}">${this._html("Cancel timed OFF")}</button>`:''}${enabled&&a.scheme_override_active?`<button class="quick-link" data-live-action="resume-scheme" data-key="${esc(z.key)}">${this._html("Resume scheme")}</button>`:''}`;}
  _bulbMeter(){
    const glass='M10 28C10 22 3 21 3 13a12 12 0 0 1 24 0c0 8-7 9-7 15Z';
    return `<svg class="bulb-meter" viewBox="0 0 30 38" aria-hidden="true">
      <path d="${glass}" fill="none" stroke="var(--primary-text-color,#fff)" stroke-opacity=".42" stroke-width="3.5"/>
      <path d="${glass}" fill="currentColor" fill-opacity=".12" stroke="currentColor" stroke-width="1.8"/>
      <path class="bulb-fill" d="${glass}" fill="currentColor"/>
      <path d="M10 32h10m-8 4h6" stroke="currentColor" stroke-linecap="round" stroke-width="2.5"/>
    </svg>`;
  }
  _updateBulb(el,z,c){
    const lit=c.owned&&c.observed==='on';
    const physical=(z.lights||[]).map(id=>this._hass?.states?.[id]).filter(st=>st?.state==='on');
    const color=[c.a,...physical.map(st=>st.attributes)]
      .find(a=>a&&(!a.color_mode||['rgb','rgbw','rgbww','hs','xy'].includes(a.color_mode))&&Array.isArray(a.rgb_color)&&a.rgb_color.length===3&&a.rgb_color.every(v=>Number.isInteger(v)&&v>=0&&v<=255))?.rgb_color;
    // Show hue independently of dimming. The fill height already encodes brightness.
    const peak=color&&Math.max(...color);
    const hue=peak?`rgb(${color.map(v=>Math.round(v*255/peak)).join(',')})`:'#ffc440';
    el.style.setProperty('--bulb-color',lit?hue:'var(--secondary-text-color,#90959d)');
    el.style.setProperty('--level',`${lit?(c.dim?c.brightness??0:100):0}%`);
    el.querySelector('.bulb-static').hidden=c.dim;
  }
  _compactControl(z){return `<div class="list-control" data-live-control="${esc(z.key)}"><span class="bulb-static" hidden>${this._bulbMeter()}</span><div class="control-brightness" hidden><label><span class="bulb-slider">${this._bulbMeter()}<input data-control-brightness type="range" min="1" max="100" step="1" value="1" aria-label="${this._html("Brightness")} · ${esc(z.name)}"></span><output data-control-value>—</output></label></div><div class="control-switch-stack">${this._communicationMarkup()}<button class="light-power-switch" type="button" role="switch" aria-checked="false" data-state="unknown" data-control-command="power" aria-label="${this._html("Power")} · ${esc(z.name)}" title="${this._html("Power")}" disabled></button></div></div>`;}
  _lightRow(z){return `<article class="lights-row" data-light-row="${esc(z.key)}"><input type="checkbox" data-select-light="${esc(z.key)}" aria-label="${this._html("Select light")} · ${esc(z.name)}" ${this._selectedLights.has(z.key)?'checked':''}><div class="lights-name"><button data-zone="${esc(z.key)}">${esc(z.name)}</button><div class="meta">${this._html("{4} input(s) · {5} bulb(s) · {6} relay(s)",{4:z.sources?.length||0,5:z.lights?.length||0,6:z.relay_outputs?.length||0})}</div></div><div class="lights-status" data-lights-status="${esc(z.key)}">${this._compactStatus(z)}</div>${this._compactControl(z)}<details class="light-menu" id="light-menu-${esc(z.key)}"><summary aria-label="${this._html("Light actions")} · ${esc(z.name)}">⋮</summary><div class="light-menu-items"><button data-zone="${esc(z.key)}">${this._html("Configure")}</button><button data-row-operation="${z.management_enabled===false?'enable':'disable'}" data-key="${esc(z.key)}">${z.management_enabled===false?this._html("Enable"):this._html("Disable")}</button><button data-row-more="${esc(z.key)}">${this._html("More information")}</button><button data-action="zone-history" data-key="${esc(z.key)}">${this._html("Activity history")}</button><button class="danger" data-row-operation="remove" data-key="${esc(z.key)}">${this._html("Remove")}</button></div></details></article>`;}
  _lightsGroups(){const groups=new Map();for(const z of this._zones){const id=this._entry?.entity_areas?.[z.key]||'';if(!groups.has(id))groups.set(id,[]);groups.get(id).push(z);}return [...groups.entries()].sort(([a],[b])=>a===''?1:b===''?-1:this._areaName(a).localeCompare(this._areaName(b))).map(([id,zones])=>{const title=this._areaName(id)||this._t("Unassigned");return `<details class="lights-group" data-lights-group="${esc(id)}" ${this._lightsAreaOpen[id]!==false?'open':''}><summary><strong>${esc(title)}</strong><span class="small" data-area-count>${zones.length}</span><label class="area-check"><input aria-label="${this._html("Select area")} · ${esc(title)}" type="checkbox" data-select-area="${esc(id)}"></label></summary><div class="lights-rows">${zones.slice().sort((a,b)=>a.name.localeCompare(b.name)).map(z=>this._lightRow(z)).join('')}</div></details>`;}).join('');}
  async _previewBatch(operation,keys){
    if(this._busy||!keys.length)return;
    const request={entry_id:this._entryId,light_keys:keys,operation,revision:this._entry.revision};
    if(operation==='undo')request.token=this._lastBatch?.token;
    this._busy=true;this._error='';this._message='';
    try{
      const result=await this._ws('manage_lights',{...request,preview:true});
      if(request.entry_id!==this._entryId||this._mode!=='lights')return;
      if(operation!=='undo'&&(keys.length!==this._selectedLights.size||keys.some(k=>!this._selectedLights.has(k))))return;
      this._batchPreview={request,rows:result.rows,changed:result.changed};
    }catch(e){this._error=String(e.message||e);}
    finally{this._busy=false;this._render();this.shadowRoot.querySelector('[data-batch-cancel]')?.focus();}
  }
  _batchSummary(){
    const preview=this._batchPreview;
    if(!preview||preview.request.entry_id!==this._entryId)return this._lastBatch?.entry===this._entryId?
      `<button class="btn" data-batch-undo>${this._html("Undo last batch")}</button>`:'';
    const labels={enable:this._t("Paused → enabled"),disable:this._t("Enabled → paused"),
      remove:this._t("Remove light and shared memberships"),restore:this._t("Restore removed light"),
      conflict:this._t("Skipped · outputs changed"),skip:this._t("Skipped · already set"),unavailable:this._t("Unavailable · refresh and retry")};
    const blocked=!preview.changed||preview.rows.some(row=>!Object.hasOwn(labels,row.status)||row.status==='unavailable');
    return `<section class="card" data-batch-summary><h2>${this._html("Review changes")}</h2>
      <div style="max-height:35vh;overflow:auto;overflow-wrap:anywhere">${preview.rows.map(row=>`<p><b>${esc(row.name)}</b> · ${esc(labels[row.status]||'—')}</p>`).join('')}</div>
      <div class="inline"><button class="btn" data-batch-cancel>${this._html("Cancel")}</button>
      <button class="btn ${preview.request.operation==='remove'?'danger':'primary'}" data-batch-apply ${blocked||this._busy?'disabled':''}>${this._html("Apply changes ({0})",{0:preview.changed})}</button></div></section>`;
  }
  _lightsPage(){const selected=this._selectedLights.size;return `<div class="page-title"><div><h1>${this._html("Lights")}</h1><p>${this._html("{0} managed lights",{0:this._zones.length})}</p></div>${this._defaultsActions()}<button class="btn primary" data-action="new-zone" ${!this._entryId?'disabled':''}>${this._html("+ Add light")}</button></div><div class="lights-list-top">${this._lightsLayout==='list'?`<label><input type="checkbox" data-select-matching> ${this._html("Select matching lights")}</label>`:''}<div class="inline"><button class="btn" data-lights-layout="list" aria-pressed="${this._lightsLayout==='list'}">${this._html("List")}</button><button class="btn" data-lights-layout="cards" aria-pressed="${this._lightsLayout==='cards'}">${this._html("Cards")}</button></div></div>${this._lightsLayout==='cards'?this._lightsCards():`<div class="lights-tools"><input type="search" data-lights-query value="${esc(this._lightsQuery)}" placeholder="${this._html("Search lights…")}" aria-label="${this._html("Search lights…")}"><select data-lights-area aria-label="${this._html("Filter lights by HA Area")}"><option value="">${this._html("All areas")}</option><option value="__none__" ${this._lightsArea==='__none__'?'selected':''}>${this._html("Unassigned")}</option>${this._areas.map(a=>`<option value="${esc(a.id)}" ${a.id===this._lightsArea?'selected':''}>${esc(a.name)}</option>`).join('')}</select><select data-lights-state aria-label="${this._html("Filter lights by state")}">${[['','All states'],['on','Lights on'],['off','Lights off'],['active','Active actions'],['problem','Needs attention'],['enabled','Enabled'],['disabled','Disabled']].map(([key,label])=>`<option value="${key}" ${this._lightsState===key?'selected':''}>${esc(this._t(label))}</option>`).join('')}</select></div><div class="lights-toolbar" data-bulk-toolbar ${selected?'':'hidden'}><span class="lights-select-count" data-selected-count>${this._html("{0} selected",{0:selected})}</span><button class="btn" data-bulk-operation="on">${this._html("Turn on")}</button><button class="btn" data-bulk-operation="off">${this._html("Turn off")}</button><span class="divider-v"></span><button class="btn" data-bulk-operation="enable">${this._html("Enable")}</button><button class="btn" data-bulk-operation="disable">${this._html("Disable")}</button><span class="divider-v"></span><button class="btn danger" data-bulk-operation="remove">${this._html("Remove")}</button><button class="quick-link clear-selection" data-clear-selection>${this._html("Clear selection")}</button></div>${this._batchSummary()}${this._lightsGroups()}<p class="empty" data-lights-empty hidden>${this._html("No lights match the selected filters.")}</p>`}`;}
  _matchesLight(z){const f=this._lightsState,l=this._liveData(z),area=this._entry?.entity_areas?.[z.key]||'';return fold(this._lightsQuery).split(/\s+/).filter(Boolean).every(w=>fold(this._lightSearchText(z)).includes(w))&&(!this._lightsArea||(this._lightsArea==='__none__'?!area:area===this._lightsArea))&&(!f||(f==='on'||f==='off'?l.state===f:f==='active'?l.active:f==='problem'?l.problem:f==='enabled'?z.management_enabled!==false:z.management_enabled===false));}
  _updateLightsSelection(){
    const pending=this._batchPreview?.request;
    if(pending&&pending.operation!=="undo"&&(pending.light_keys.length!==this._selectedLights.size||pending.light_keys.some(k=>!this._selectedLights.has(k)))){this._batchPreview=null;this._render();return;}
    const root=this.shadowRoot,keys=this._zones.map(z=>z.key);this._selectedLights=new Set([...this._selectedLights].filter(k=>keys.includes(k)));const count=this._selectedLights.size,bar=root.querySelector('[data-bulk-toolbar]');if(bar){bar.hidden=!count;const hidden=this._zones.filter(z=>this._selectedLights.has(z.key)&&!this._matchesLight(z)).length;bar.querySelector('[data-selected-count]').textContent=hidden?this._t("{0} selected · {1} outside filter",{0:count,1:hidden}):this._t("{0} selected",{0:count});bar.querySelectorAll('button').forEach(b=>b.disabled=this._busy);}const matching=this._zones.filter(z=>this._matchesLight(z)).map(z=>z.key);const all=root.querySelector('[data-select-matching]');if(all){all.disabled=this._busy||this._lightsLayout!=='list'||!matching.length;all.checked=!!matching.length&&matching.every(k=>this._selectedLights.has(k));all.indeterminate=!all.checked&&matching.some(k=>this._selectedLights.has(k));}for(const box of root.querySelectorAll('[data-select-light]')){box.checked=this._selectedLights.has(box.dataset.selectLight);box.disabled=this._busy;}for(const box of root.querySelectorAll('[data-select-area]')){const group=box.closest('[data-lights-group]'),ids=[...group.querySelectorAll('[data-light-row]:not([hidden])')].map(r=>r.dataset.lightRow);box.disabled=this._busy||!ids.length;box.checked=!!ids.length&&ids.every(k=>this._selectedLights.has(k));box.indeterminate=!box.checked&&ids.some(k=>this._selectedLights.has(k));}}
  _updateLightsList(){const root=this.shadowRoot;if(this._mode!=='lights'||this._lightsLayout!=='list')return;let shown=0;for(const row of root.querySelectorAll('[data-light-row]')){const z=this._zones.find(z=>z.key===row.dataset.lightRow);if(!z)continue;const l=this._liveData(z);row.dataset.lightState=l.state;row.hidden=!this._matchesLight(z);if(!row.hidden)shown++;const el=row.querySelector('[data-lights-status]');const html=this._compactStatus(z);if(el._liveHTML!==html){el.innerHTML=html;el._liveHTML=html;el.querySelectorAll('[data-live-action]').forEach(b=>b.onclick=()=>this._act(b.dataset.liveAction,b));}}for(const group of root.querySelectorAll('[data-lights-group]')){const n=group.querySelectorAll('[data-light-row]:not([hidden])').length;group.hidden=!n;group.querySelector('[data-area-count]').textContent=this._t("{0} lights",{0:n});}const empty=root.querySelector('[data-lights-empty]');if(empty)empty.hidden=!!shown;this._updateLightsSelection();}
  _updateOverviewBrief(){for(const el of this.shadowRoot.querySelectorAll('[data-overview-brief]')){const mode=el.dataset.overviewBrief;const rows=this._zones.map(z=>({z,l:this._liveData(z)})).filter(({l,z})=>mode==='problem'?l.problem:mode==='active'?l.active:z.management_enabled!==false&&l.a.wake_up_next_alarm&&Date.parse(l.a.wake_up_next_alarm)>Date.now()).slice(0,6);const html=rows.length?rows.map(({z,l})=>`<div class="overview-brief"><div><button data-zone="${esc(z.key)}">${esc(z.name)}</button><div class="meta">${esc(mode==='problem'?this._t("Needs attention"):mode==='active'?l.activity:this._wakeTime(l.a.wake_up_next_alarm))}</div></div><span class="live-pill ${esc(l.tone)}">${esc(l.state==='on'?this._t("ON"):l.state==='off'?this._t("OFF"):this._t("Not available"))}</span></div>`).join(''):`<p class="hint">${this._html("Nothing to show")}</p>`;if(el._liveHTML!==html){el.innerHTML=html;el._liveHTML=html;el.querySelectorAll('[data-zone]').forEach(b=>b.onclick=()=>this._chooseZone(b.dataset.zone));}}}
  _bindLights(){this._bindRoomScenes();const root=this.shadowRoot;for(const b of root.querySelectorAll('[data-lights-jump]'))b.onclick=()=>{this._lightsLayout='list';this._lightsState=b.dataset.lightsJump==='all'?'':b.dataset.lightsJump;this._lightsArea='';this._lightsQuery='';this._global('lights');};for(const b of root.querySelectorAll('[data-lights-layout]'))b.onclick=()=>{if(this._busy)return;this._lightsLayout=b.dataset.lightsLayout;this._selectedLights.clear();this._render();root.querySelector('[data-lights-layout][aria-pressed=true]')?.focus({preventScroll:true});};for(const [selector,field,event] of [['[data-lights-query]','_lightsQuery','input'],['[data-lights-area]','_lightsArea','change'],['[data-lights-state]','_lightsState','change']]){const e=root.querySelector(selector);if(e)e.addEventListener(event,()=>{this[field]=e.value;this._updateLightsList();});}for(const menu of root.querySelectorAll('.light-menu')){menu.addEventListener('toggle',()=>{if(menu.open)for(const other of root.querySelectorAll('.light-menu[open]'))if(other!==menu)other.open=false;});menu.addEventListener('keydown',e=>{if(e.key==='Escape'){menu.open=false;menu.querySelector('summary').focus();}});}for(const g of root.querySelectorAll('[data-lights-group]'))g.addEventListener('toggle',()=>{this._lightsAreaOpen[g.dataset.lightsGroup]=g.open;});for(const b of root.querySelectorAll('[data-select-light]'))b.onchange=()=>{b.checked?this._selectedLights.add(b.dataset.selectLight):this._selectedLights.delete(b.dataset.selectLight);this._updateLightsSelection();};for(const b of root.querySelectorAll('[data-select-area]')){b.closest('label').onclick=e=>e.stopPropagation();b.onchange=()=>{for(const r of b.closest('[data-lights-group]').querySelectorAll('[data-light-row]:not([hidden])'))b.checked?this._selectedLights.add(r.dataset.lightRow):this._selectedLights.delete(r.dataset.lightRow);this._updateLightsSelection();};}const all=root.querySelector('[data-select-matching]');if(all)all.onchange=()=>{for(const z of this._zones.filter(z=>this._matchesLight(z)))all.checked?this._selectedLights.add(z.key):this._selectedLights.delete(z.key);this._updateLightsSelection();};const clear=root.querySelector('[data-clear-selection]');if(clear)clear.onclick=()=>{this._selectedLights.clear();this._updateLightsSelection();};
    const undo=root.querySelector('[data-batch-undo]'),cancel=root.querySelector('[data-batch-cancel]'),apply=root.querySelector('[data-batch-apply]');
    if(undo)undo.onclick=()=>this._previewBatch('undo',this._lastBatch.keys);
    if(cancel)cancel.onclick=()=>{this._batchPreview=null;this._render();};
    if(apply)apply.onclick=()=>{
      const request=this._batchPreview.request;
      this._batchPreview=null;
      this._manageLights(request.operation,request.light_keys,request);
    };
    for(const b of root.querySelectorAll('[data-bulk-operation]'))b.onclick=()=>{
      const op=b.dataset.bulkOperation,keys=[...this._selectedLights];
      if(['on','off'].includes(op))this._manageLights(op,keys);
      else this._previewBatch(op,keys);
    };
    for(const b of root.querySelectorAll('[data-row-operation]')){b.disabled=this._busy;b.onclick=()=>{b.closest('details').open=false;this._manageLights(b.dataset.rowOperation,[b.dataset.key]);};}for(const b of root.querySelectorAll('[data-row-more]'))b.onclick=()=>{b.closest('details').open=false;this._controlLight(b.dataset.rowMore,'more');};this._updateLightsList();}
  async _manageLights(operation,keys,request=null){if(this._busy||!keys.length||!request&&keys.some(k=>!this._zones.some(z=>z.key===k)))return;const names=keys.map(k=>this._zones.find(z=>z.key===k)?.name);if(!request&&operation==='remove'&&!window.confirm(this._t("Remove {0} managed light(s)? Configuration and shared memberships will be removed. Physical power commands will not be sent.\n\n{1}",{0:keys.length,1:names.join(', ')})))return;this._busy=true;this._message='';this._error='';this._render();try{if(operation==='on'||operation==='off'){let sent=0,skipped=0,failed=0;for(const key of keys){const result=await this._controlLight(key,operation);if(result==='sent')sent++;else if(result==='failed')failed++;else skipped++;}this._message=this._t("{0} command(s) sent · {1} skipped · {2} failed",{0:sent,1:skipped,2:failed});}else{const result=await this._ws('manage_lights',request||{entry_id:this._entryId,light_keys:keys,operation,revision:this._entry.revision});if(request&&result.token)this._lastBatch={entry:request.entry_id,keys:result.keys,token:result.token};
      else if(result.changed||operation==='undo')this._lastBatch=null;
      if(operation==='remove')keys.forEach(k=>this._selectedLights.delete(k));this._busy=false;await this._load();this._message=this._t("{0} managed light(s) updated",{0:result.changed});}}catch(e){this._error=String(e.message||e);}finally{this._busy=false;this._render();}}
  _ruleKeys(r){return r?.all_lights?this._zones.map(z=>z.key):r?.targets||[];}
  _ruleTargets(r){
    const option=['scene','relay_on','relay_off'].includes(r.action.type)?'':`<label class="zone-check"><input type="checkbox" data-rule-all ${r.all_lights?'checked':''}><span>${this._html("All lights (including future lights)")}</span></label>`;
    return option+(r.all_lights?`<p class="hint">${this._html("New LightLayer lights join on the next trigger. Adding a light does not run this behavior.")}</p>`:this._checkZones(r.targets,'rule'));
  }
  _checkZones(targets,kind){
    const options=this._zones.map(z=>{
      const other=kind==='preset'&&this._sharedProfiles.find((p,i)=>i!==this._editPreset&&p.targets.includes(z.key));
      const note=this._t("{5} · {6} lights · {7} relays{8}",{5:this._areaName(this._entry?.entity_areas?.[z.key])||this._t("Unassigned"),6:z.lights?.length||0,7:z.relay_outputs?.length||0,8:other?this._t(" · Assigned to ")+other.name:''});
      return [z.key,z.name,note,!!other];
    });
    return this._multi(kind,this._t("Lights"),options,targets||[],keys=>{
      const item=kind==='preset'?this._sharedProfiles[this._editPreset]:this._sharedRules[this._editRule];
      item.targets=keys;this._markSharedDirty();this._render();
    });
  }

  _ruleField(labelText,key,value,options){const opts=options||[];
    if(opts.length)return `<div class="field"><label>${esc(labelText)}</label><select data-rule-field="${key}">${opts.map(([val,title,disabled])=>`<option value="${esc(val)}" ${String(value)===String(val)?'selected':''} ${disabled?'disabled':''}>${esc(title)}</option>`).join('')}</select></div>`;
    return `<div class="field"><label>${esc(labelText)}</label><input data-rule-field="${key}" type="text" value="${esc(value??'')}"></div>`;
  }
  _rulesView(){const idx=this._editRule,r=idx>=0?this._sharedRules[idx]:null;
    let form='';if(r){const t=r.trigger||{},a=r.action||{},w=r.when||{};
      const sources=this._ruleSources.map(x=>x.source),group=this._physicalGroup(sources,t.source);
      const entityList=(domains,v,key,title)=>{return `<div class="field"><label>${esc(title)}</label>${this._entityPicker('rule-'+key,domains,v||'',`data-rule-field="${key}"`)}</div>`;};
      let triggerDetails='';
      if(t.type==='input')triggerDetails=this._physicalInputField('rule-source',this._t("Physical input"),t,sources,'data-rule-field="source"');
      if(t.type==='entity')triggerDetails=entityList(['switch','binary_sensor','input_boolean','sensor','light','select','input_select','person','device_tracker','sun','cover','lock','climate','alarm_control_panel','vacuum','media_player','input_text','input_number'],t.entity_id,'entity_id',this._t("Entity to watch"))+this._stateInput(this._t("Change to"),t.to,t.entity_id,'data-rule-field="to"');
      if(t.type==='numeric')triggerDetails=entityList(['sensor'],t.entity_id,'entity_id',this._t("Entity to watch"))+this._ruleField(this._t("Crosses threshold"),'compare',t.compare||'below',[['below',this._t("Falls below")],['above',this._t("Rises above")]])+this._threshold(this._t("Threshold"),t.threshold,'data-rule-field="threshold"',10,-1e6,1e6);
      if(t.type==='time')triggerDetails=`<div class="field"><label>${this._html("At time (local)")}</label><input data-rule-field="at" type="time" value="${esc(t.at||'07:00')}"></div>`;
      if(t.type==='media'){
        triggerDetails=entityList(['media_player'],t.entity_id,'entity_id',this._t("Player (blank for all)"))+
          this._ruleField(this._t("Playback state"),'playback',t.playback,[
            ['playing',this._t("Playing")],['paused',this._t("Paused")],['idle',this._t("Stopped")],['off',this._t("OFF")]])+
          `<details class="minor-details"><summary>${this._html("Playback options")}</summary>
          ${this._ruleField(this._t("Exact source (optional)"),'media_source',t.media_source)}
          ${this._ruleField(this._t("Stable state (0–60 seconds)"),'debounce',t.debounce)}
          ${['playing','paused'].includes(t.playback)&&!['scene','relay_on','relay_off'].includes(a.type)?this._ruleField(this._t("After playback"),'restore',!!t.restore,[[false,this._t("Keep changes")],[true,this._t("Restore previous light state")]]):''}
          <p class="hint">${this._html("Use one rule per state. Playing takes precedence over pause, stop and off. A stop or off action overrides restoration. Manual adjustments take priority.")}</p></details>`;
      }
      if(t.type==='home_mode')triggerDetails=this._ruleField(this._t("When mode becomes"),'mode',t.mode||'home',this._modeChoices());
      if(t.type==='ha_event')triggerDetails=this._ruleField(this._t("Event type"),'event_type',t.event_type||'custom_event')+this._ruleField(this._t("Optional field"),'field',t.field||'')+this._ruleField(this._t("Field must equal"),'equals',t.equals||'');
      if(t.type==='input')triggerDetails+=this._ruleField(this._t("Gesture"),'gesture',t.gesture||'',this._physicalGestureChoices(group,t.gesture,true,t.source))+this._physicalInputWarning(group,t,true);
      let actionExtra='';
      if(a.type==='on'||a.type==='profile')actionExtra=`<div class="grid cols3">${this._ruleField(this._t("Brightness % (0 = light default)"),'brightness_pct',a.brightness_pct??0)}${this._ruleField(this._t("Kelvin (0 = light default)"),'kelvin',a.kelvin??0)}${this._ruleField(this._t("Fade seconds (-1 = light default)"),'transition',a.transition??-1)}</div>`;
      if(a.type==='brightness_step')actionExtra=this._ruleField(this._t("Brightness adjustment mode"),'brightness_mode','brightness_step',this._brightnessModeChoices(false))+`<p class="hint">${this._html("Continuous dimming is available in individual light behaviors only.")}</p><div class="grid cols2">${this._ruleField(this._t("Brightness direction"),'direction',this._brightnessDirection(a),this._brightnessDirections())}${this._ruleField(this._t("Brightness step (%)"),'step_pct',Math.abs(a.step_pct??5))}</div>`;
      if(a.type==='color_temp_step')actionExtra=this._ruleField(this._t("Temperature step (K per notch; signed)"),'step_kelvin',a.step_kelvin??200);
      if(a.type==='profile')actionExtra+=this._ruleField(this._t("Lighting period"),'profile',a.profile||'night',[['day',this._t("Day")],['evening',this._t("Evening")],['night',this._t("Night")]]);
      if(a.type==='scene')actionExtra=entityList(['scene'],a.scene_entity,'scene_entity',this._t("Scene"));
      if(a.type==='relay_on'||a.type==='relay_off'){
        const assigned=this._zones.filter(z=>this._ruleKeys(r).includes(z.key)).flatMap(z=>z.relay_outputs||[]);
        actionExtra=`<div class="field"><label>${this._html("Assigned relay")}</label>${this._entityPicker('rule-relay_entity',['switch'],a.relay_entity||'','data-rule-field="relay_entity"',assigned)}</div>`;
      }
      form=`<div class="card"><div class="page-title"><div><h2>${esc(r.name||this._t("New behavior"))}</h2><p class="hint">${this._html("Each target evaluates its own lighting period, state and cooldown. Additional IF conditions are evaluated against the same snapshot before any target acts. For software double taps and gradual switch-off, use a local When behavior.")}</p></div><button class="btn" data-action="close-rule">${this._html("Close editor")}</button></div>
         <div data-rule-graph>${this._ruleGraph(r)}</div><div class="step"><span class="step-dot">1</span><div><h3>${this._html("WHEN · Trigger")}</h3><div class="grid cols2">${this._ruleField(this._t("Rule name"),'name',r.name||this._t("New behavior"))}${this._ruleField(this._t("Trigger"),'type',t.type,[['input',this._t("A linked physical input")],['entity',this._t("An entity changes state")],['numeric',this._t("A sensor crosses a value")],['time',this._t("At a specific time")],['ha_event',this._t("A Home Assistant event")],['media',this._t("Media playback")],['home_mode',this._t("Home mode changes")]])}</div>
         <div class="grid cols2" style="margin-top:12px">${triggerDetails}</div></div></div>
         <div class="step"><span class="step-dot">2</span><div><h3>${this._html("IF · Optional conditions")}</h3><div class="grid cols3">${this._ruleField(this._t("Lighting period"),'period',w.period||'any',[['any',this._t("Always")],['day',this._t("Day")],['evening',this._t("Evening")],['night',this._t("Night")]])}${this._ruleField(this._t("Target light is currently"),'light_state',w.light_state||'any',[['any',this._t("Any state")],['on',this._t("ON")],['off',this._t("OFF")]])}${this._ruleField(this._t("Cooldown (seconds)"),'cooldown',w.cooldown??0)}${this._ruleField(this._t("Home mode"),'home_mode',w.home_mode||'any',this._modeChoices(true))}</div>${this._ruleConditions(w,'shared',idx)}</div></div>
         <div class="step"><span class="step-dot">3</span><div><h3>${this._html("THEN · Action")}</h3>${this._ruleField(this._t("Action"),'action',a.type||'toggle',[['toggle',this._t("Toggle light")],['on',this._t("Turn on")],['off',this._t("Turn off")],['profile',this._t("Apply lighting period")],['scene',this._t("Run HA scene")],['relay_on',this._t("Turn ON assigned relay (one zone)")],['relay_off',this._t("Turn OFF assigned relay (one zone)")],['brightness_step',this._t("Adjust brightness")],['color_temp_step',this._t("Adjust color temperature")]])}
         <div style="margin-top:12px">${actionExtra}</div></div></div>
         <div class="step"><span class="step-dot">4</span><div><h3>${this._html("WHERE · Target lights")}</h3><p class="hint">${this._html("Select one or multiple lights. A shared physical input can be used even if it belongs to a different light.")}</p>${this._ruleTargets(r)}</div></div>
         <div class="inline"><label class="zone-check" style="width:auto"><input type="checkbox" data-rule-enabled ${r.enabled!==false?'checked':''}><span>${this._html("Behavior enabled")}</span></label><label class="zone-check"><input type="checkbox" data-rule-expose ${r.expose_switch?'checked':''}><span>${this._html("Expose switch in HA")}</span></label></div>
         <p class="hint">${this._html("All edits remain a draft until you click “Save shared rules”. Existing physical detach settings are not changed.")}</p></div>${this._simulation(r)}`;
    }
    return `<div class="page-title"><div><h1>${this._html("Shared behaviors")}</h1><p>${this._html("Reusable automation rules for one or several lights. No separate HA automations.")}</p></div><button class="btn primary" data-action="new-rule" ${!this._zones.length?'disabled':''}>${this._html("+ Add behavior")}</button></div>
      ${form}<div class="card"><h2>${this._html("Shared behaviors ({2})",{2:(this._sharedRules.length)})}</h2>${this._viewFilter('rules',this._sharedRules)}${this._sharedRules.length?this._sharedRules.map((item,i)=>`<article class="rule-card ${item.enabled===false?'disabled':''}" data-view-item="rules" data-status="${item.enabled===false?'disabled':'enabled'}"><div class="rule-head"><div class="grow"><b>${esc(item.name)}</b> <span class="chip">${item.enabled===false?this._t("Disabled"):this._t("Enabled")}</span></div><button class="btn" data-action="edit-rule" data-index="${i}">${this._html("Edit")}</button><button class="btn" data-action="duplicate-rule" data-index="${i}" title="${this._html("Copy as disabled draft")}">${this._html("Duplicate")}</button><button class="btn danger" data-action="remove-rule" data-index="${i}" title="${this._html("Remove rule")}">×</button></div>${this._ruleGraph(item)}</article>`).join(''):`<div class="empty">${this._html("No shared rules yet. Add one to link switch events, sensors or schedules to zones.")}</div>`}</div>
      ${this._sharedSaveBar()}`;
  }
  _presetField(key,value,starter=false){
    const attr=starter?'data-start-key':'data-preset-field';
    const isSelect=['schedule_mode','fade_strategy','profile_apply_mode'].includes(key);
    if(['reverse_off','set_color_temperature'].includes(key))return `<div class="field check"><input type="checkbox" ${attr}="${key}" ${value?'checked':''} id="preset-${key}"><label for="preset-${key}">${key==='reverse_off'?this._t("Reverse OFF order"):this._t("Apply color temperature")}</label></div>`;
    const kind=key.endsWith('_start')?'time':isSelect?'select':'number';
    const bounds=key.endsWith('_brightness')?'min="1" max="100" step="1"':
      key.endsWith('_kelvin')?'min="1800" max="10000" step="1"':
      key==='delay_ms'?'min="0" max="60000" step="1"':'min="0" max="60" step="any"';
    const opts=isSelect?(SELECTS[key]||[]).map(([v,n])=>[v,this._t(n)]):[];
    return `<div class="field"><label>${esc(({schedule_mode:this._t("Time basis"),profile_apply_mode:this._t("Apply scheme changes"),fade_strategy:this._t("Default fade method"),fade_in:this._t("Fade IN (seconds)"),fade_out:this._t("Fade OUT (seconds)"),delay_ms:this._t("Between lights (ms)")})[key]||(key.endsWith('_start')?this._t("Starts at"):key.endsWith('_brightness')?this._t("Brightness (%)"):key.endsWith('_kelvin')?this._t("Color temperature (K)"):label(key)))}</label>${kind==='select'?`<select ${attr}="${key}">${opts.map(([v,n])=>`<option value="${esc(v)}" ${v===value?'selected':''}>${esc(n)}</option>`).join('')}</select>`:`<input ${attr}="${key}" type="${kind}" required ${kind==='number'?bounds:''} value="${esc(kind==='time'?String(value||'').slice(0,5):value)}">`}</div>`;
  }
  _schemeControls(v,scope){
    const starter=scope==='starter',named=!!v.schedule_periods?.length;
    const field=k=>this._presetField(k,v[k]??this._defaults[k],starter);
    const heading=(n,title)=>`<h3>${starter?n+' · ':''}${title}</h3>`;
    const periodNames={day:this._html("Day"),evening:this._html("Evening"),night:this._html("Night")};
    const parts=v.set_color_temperature===false?['start','brightness']:['start','brightness','kelvin'];
    return `<section data-scheme-controls="${scope}">
      ${heading(1,this._html("Schedule settings"))}
      <div class="grid cols3">${named?this._timeBasis(v,scope):field('schedule_mode')}${field('profile_apply_mode')}${field('set_color_temperature')}</div>
      ${this._luxFields(v,scope)}
      ${!named&&v.schedule_mode?.startsWith('sun')?`<p class="hint">${this._html("Clock times are also used as fallback when the sun entity is unavailable.")}</p>`:''}
      ${!starter&&!Object.hasOwn(v,'set_color_temperature')?`<p class="hint">${this._html("Color-temperature control remains local until explicitly set here.")}</p>`:''}
      ${heading(2,v.set_color_temperature===false?this._html("Brightness"):this._html("Brightness and temperature"))}
      ${starter&&v.set_color_temperature!==false?`<p class="hint">${this._html("A lower Kelvin value is warmer. Bulbs use only supported settings.")}</p>`:''}
      ${this._chart(scope)}
      ${named?'':`<div class="grid cols3 scheme-edit-periods">${this._basicOrder(v).map(k=>
        `<div class="scheme-edit-period"><h3>${periodNames[k]}</h3>${parts.map(part=>field(k+'_'+part)).join('')}</div>`).join('')}</div>`}
      ${this._scheduleDesigner(v,scope)}
      ${heading(3,this._html("Transitions and order"))}
      <div class="grid cols3">${['fade_strategy','delay_ms','reverse_off'].map(field).join('')}</div>
      ${starter?`<p>${this._html("Drag the endpoints to change fade duration. Both charts use seconds. Zero means instant. The preview sends no commands.")}</p>`:''}
      ${this._fadeChart(scope)}
      <div class="grid cols2">${field('fade_in')}${field('fade_out')}</div>
    </section>`;
  }
  _profilesView(){const idx=this._editPreset,p=idx>=0?this._sharedProfiles[idx]:null;
    const form=p?this._profileGuide(true)+`<div class="card"><div class="page-title"><div><h2>${this._html("Edit lighting scheme")}</h2><p class="hint">${this._html("Assigned lights inherit the saved schedule and transitions. Inputs, power wiring and behaviors remain local.")}</p></div><button class="btn" data-action="close-preset">${this._html("Close")}</button></div>
      <div class="field" style="margin:16px 0"><label>${this._html("Scheme name")}</label><input data-preset-name type="text" value="${esc(p.name)}"></div>
      ${this._checkZones(p.targets,'preset')}
      <p class="hint">${this._html("You can also select this scheme directly in a light editor. Select only lights not assigned to a different scheme.")}</p>
      <div data-shared-support>${this._schemeIndicator()}</div>${this._schemeControls(p.settings,'shared')}<div data-preset-schedule>${this._schedulePreview({...this._defaults,...p.settings})}</div><div class="auto-panel"><b>${this._html("Effective fade by target light · draft scheme")}</b><div data-auto-preset></div></div></div>`:'';
    return `<div class="page-title"><div><h1>${this._html("Lighting schemes")}</h1><p>${this._html("Set your lighting behavior once and reuse it across rooms.")}</p></div><button class="btn primary" data-action="new-preset">${this._html("+ New scheme")}</button></div>
      <div class="card"><h2>${this._html("Schemes ({0})",{0:(this._sharedProfiles.length)})}</h2>${this._sharedProfiles.length?this._sharedProfiles.map((item,i)=>`<div class="row"><div class="grow"><b>${esc(item.name)}</b><div class="meta">${esc(this._scopeLabel(item.targets))} · ${item.settings?.schedule_periods?.length?esc(item.settings.schedule_periods.length)+this._t(" named periods · ")+(item.settings.schedule_interpolation==='linear'?this._t("Smooth"):this._t("Fixed")):esc(item.settings?.day_brightness||85)+'% / '+esc(item.settings?.evening_brightness||45)+'% / '+esc(item.settings?.night_brightness||15)+'%'}</div></div><button class="btn" data-action="edit-preset" data-index="${i}">${this._html("Edit")}</button><button class="btn danger" data-action="remove-preset" data-index="${i}">×</button></div>`).join(''):`<div class="empty">${this._html("No lighting schemes yet. Create one, then select it in any zone.")}</div>`}</div>
      ${form}${this._sharedSaveBar()}`;
  }
  _sharedSaveBar(){return `<div class="bar"><span class="small grow">${this._sharedDirty?this._t("● Unsaved changes"):this._t("All changes saved")}</span><button class="btn" data-action="discard-shared" ${!this._sharedDirty?'disabled':''}>${this._html("Discard")}</button><button class="btn primary" data-action="save-shared" ${!this._sharedDirty||this._busy?'disabled':''}>${this._html("Save {3}",{3:(this._mode==='profiles'?this._t("lighting schemes"):this._t("shared rules"))})}</button></div>`;}
  _markSharedDirty(){this._updateAutomatic();this._simResult=null;const sim=this.shadowRoot.querySelector('.simulation');if(sim){const note=sim.querySelector('.simulation-results');if(note)note.remove();}this._sharedDirty=true;this._updateGraph();const el=this.shadowRoot.querySelector('.bar .small');if(el)el.textContent=this._t("● Unsaved changes");const b=this.shadowRoot.querySelector('[data-action="save-shared"]');if(b)b.disabled=false;}
  _visibilityPolicy(){return this._entry?.visibility_policy||{default:'zone',overrides:{}};}
  _visibilityView(actions=true){
    const policy=this._visibilityDraft||(this._visibilityDraft=this._clone(this._visibilityPolicy()));
    const rows=this._entry?.visibility_entities||[];
    const opts=(values,selected)=>values.map(([v,n])=>`<option value="${esc(v)}" ${selected===v?'selected':''}>${esc(n)}</option>`).join('');
    const roles=[...new Set(rows.flatMap(r=>r.roles))].sort();
    const renderRow=r=>{const override=policy.overrides[r.registry_id]||'inherit';
      const hide=override==='hide'||(override==='inherit'&&(policy.default==='hide'||(policy.default==='zone'&&r.legacy_hide)));
      const expected=hide?(r.eligible?this._t("Hide"):this._t("Not eligible")):this._t("Do not hide");
      const mismatch=hide&&r.eligible&&!r.hidden_by;
      return `<div class="row visibility-row" data-vis-row data-zones="${esc(r.zones.join(' '))}" data-roles="${esc(r.roles.join('|'))}" data-current="${r.hidden_by?'hidden':'visible'}"><div class="grow"><b>${esc(this._entityName(r.entity_id))}</b><div class="meta">${this._haLink(r.entity_id)} · ${esc(r.roles.join(', '))}</div><div class="meta">${esc(r.zones.map(k=>this._zones.find(z=>z.key===k)?.name||k).join(', '))}</div></div><div class="vis-status"><span class="tag">${r.hidden_by?this._t("Hidden in HA"):r.registry_id?this._t("Visible in HA"):this._t("Not registered")}</span><div class="meta">${this._html("Policy: {8}{9}",{8:(esc(expected)),9:(!r.eligible?this._t(" · unavailable for hiding"):'')})}</div>${mismatch?`<div class="meta" style="color:var(--ll-warning-text)">${this._html("Policy not applied · reapply visibility")}</div>`:''}</div><div class="field vis-choice"><label>${this._html("Individual exception")}</label><select data-vis-override="${esc(r.registry_id||'')}" aria-label="${this._html("Visibility for {12}",{12:(esc(r.entity_id))})}" ${!r.registry_id?'disabled':''}>${opts([['inherit',this._t("Use default")],['hide',this._t("Hide in HA")],['visible',this._t("Keep visible")]],override)}</select></div></div>`;};
    const count=rows.filter(r=>r.hidden_by).length;
    const mismatches=rows.filter(r=>r.requested_hide&&r.eligible&&!r.hidden_by).length;
    return `<div class="page-title"><div><span class="eyebrow">${this._html("ENTITY MANAGEMENT")}</span><h1>${this._html("Device visibility")}</h1><p>${this._html("Choose what HA displays, independently of what LightLayer can use.")}</p></div></div><div class="card"><div class="grid stats"><div class="metric">${this._html("Used entities")}<b>${rows.length}</b></div><div class="metric">${this._html("Hidden in HA")}<b>${count}</b></div><div class="metric">${this._html("Individual exceptions")}<b>${rows.filter(r=>policy.overrides[r.registry_id]).length}</b></div></div><h3>${this._html("Default for this controller")}</h3>${mismatches?`<p class="hint" style="color:var(--ll-warning-text)">${this._html("{0} eligible entities are visible despite the saved Hide policy. Reapply visibility to retry. Other controllers’ Keep visible exceptions still take precedence.",{0:(mismatches)})}</p>`:''}<div class="field"><label>${this._html("Visibility policy")}</label><select id="vis-default">${opts([['zone',this._t("Use individual light settings (legacy)")],['hide',this._t("Hide all used entities")],['visible',this._t("Keep all used entities visible")]],policy.default)}</select></div><p class="hint">${this._html("Newly assigned entities inherit this policy. Individual exceptions override it. Hidden entities remain enabled and can still be selected in LightLayer. This also applies to configured sensors, switches, events and scenes. Area/device/label actions in HA may exclude hidden entities. This does not rewrite existing dashboards or automations.")}</p><p class="hint">${this._html("Keep visible releases only hiding applied by this integration; manually hidden entities stay hidden. Virtual LightLayer entities and unrelated device entities are never hidden here.")}</p></div><div class="card"><div class="inline"><h2 class="grow">${this._html("Used entities")}</h2><button class="btn" data-action="vis-clear-overrides">${this._html("Reset exceptions")}</button></div><div class="filterbar"><input id="vis-search" type="search" placeholder="${this._html("Search name or entity ID…")}" value="${esc(this._visibilityQuery)}"><select id="vis-zone" aria-label="${this._html("Filter by zone")}">${opts([['',this._t("All lights")],...this._zones.map(z=>[z.key,z.name])],this._visibilityZone)}</select><select id="vis-role" aria-label="${this._html("Filter by role")}">${opts([['',this._t("All roles")],...roles.map(r=>[r,r])],this._visibilityRole)}</select><select id="vis-state" aria-label="${this._html("Filter by current visibility")}">${opts([['',this._t("All visibility states")],['hidden',this._t("Hidden in HA")],['visible',this._t("Visible / unregistered")]],this._visibilityState||'')}</select></div><p class="small" id="vis-count"></p>${rows.map(renderRow).join('')||`<div class="empty">${this._html("Add devices or entities to a light first.")}</div>`}</div>${actions?`<div class="bar"><span class="small grow">${this._visibilityDirty?this._t("● Unsaved visibility settings"):this._t("All visibility settings saved")}</span><button class="btn" data-action="vis-discard" ${this._visibilityDirty?'':'disabled'}>${this._html("Discard")}</button><button class="btn primary" data-action="vis-save" ${this._busy?'disabled':''}>${this._visibilityDirty?this._t("Save visibility"):this._t("Reapply visibility")}</button></div>`:''}`;
  }
  _bindVisibility(){
    const root=this.shadowRoot;
    const filter=()=>{this._visibilityQuery=root.getElementById('vis-search')?.value||'';this._visibilityZone=root.getElementById('vis-zone')?.value||'';this._visibilityRole=root.getElementById('vis-role')?.value||'';this._visibilityState=root.getElementById('vis-state')?.value||'';let count=0;
      for(const row of root.querySelectorAll('[data-vis-row]')){row.hidden=!(fold(row.textContent).includes(fold(this._visibilityQuery))&&(!this._visibilityZone||row.dataset.zones.split(' ').includes(this._visibilityZone))&&(!this._visibilityRole||row.dataset.roles.split('|').includes(this._visibilityRole))&&(!this._visibilityState||row.dataset.current===this._visibilityState));if(!row.hidden)count++;}const el=root.getElementById('vis-count');if(el)el.textContent=this._t("{0} matching entities",{0:(count)});};
    for(const id of ['vis-search','vis-zone','vis-role','vis-state'])root.getElementById(id)?.addEventListener(id==='vis-search'?'input':'change',filter);
    if(this._mode==='visibility')filter();
    root.getElementById('vis-default')?.addEventListener('change',e=>{this._visibilityDraft.default=e.target.value;this._visibilityDirty=true;this._render();});
    root.querySelectorAll('[data-vis-override]').forEach(x=>x.addEventListener('change',()=>{if(x.value==='inherit')delete this._visibilityDraft.overrides[x.dataset.visOverride];else this._visibilityDraft.overrides[x.dataset.visOverride]=x.value;this._visibilityDirty=true;this._render();}));
  }
  _ownedEntities(){return new Set([...Object.keys(this._entityMeta).filter(id=>this._entityMeta[id]?.platform==='lightlayer'),...this._entries.flatMap(e=>[e.mode_entity_id,...Object.values(e.light_entity_ids||{})]).filter(Boolean)]);}
  _ownedEntityLabel(id){for(const e of this._entries){if(e.mode_entity_id===id)return this._t("Home Mode · ")+e.title;const z=(e.managed_lights||[]).find(z=>e.light_entity_ids?.[z.key]===id);if(z)return this._t("Light · ")+z.name;}return this._t("LightLayer-generated entity");}
  _render(){if(!this.isConnected)return;this._stopProbe?.();this._closeMulti?.();this._multiHandlers?.clear();this._dismissWakeTest?.();clearFieldHelp(this);
    for(const group of this.shadowRoot.querySelectorAll('[data-lights-group]'))this._lightsAreaOpen[group.dataset.lightsGroup]=group.open;
    const navFocus=this.shadowRoot.activeElement?.matches(".sidebar button.zone-button");
    const viewKey=[this._entryId,this._mode,this._zoneKey,this._editRule,this._editPreset,this._wizardStep??'editor'].join('|');const same=this._renderedView===viewKey;
    const previousScroll=same?(this.shadowRoot.querySelector('.editor')?.scrollTop||0):this._mode==='lights'?this._lightsScroll:0;const sideScroll=this.shadowRoot.querySelector('.sidebar')?.scrollLeft||0;const sideScrollTop=this.shadowRoot.querySelector('.sidebar')?.scrollTop||0;
    const opened=same?new Map([...this.shadowRoot.querySelectorAll('details:not([data-lights-group])')].map((d,i)=>[d.id||`anonymous-${i}`,d.open])):new Map();
    const tempSelections=same?Object.fromEntries(['add-light','add-relay','manual-source'].map(id=>[id,this.shadowRoot.getElementById(id)?.value||''])):{};
    this._renderedView=viewKey;
    const primary=this._mode==='builder'?this._builderView():this._mode==='setup'?this._setupView():this._mode==='dashboard'?this._dashboard():this._mode==='scenes'?this._roomScenes():this._mode==='lights'?this._lightsPage():this._mode==='standalone'?this._standalonePage():this._mode==='rules'?this._rulesView():this._mode==='profiles'?this._profilesView():this._mode==='controllers'?this._controllerManager():this._mode==='map'?this._mapView():this._mode==='activity'?this._activityView():this._mode==='device-library'?this._deviceLibraryView():this._mode==='switch-library'?this._switchLibraryView():this._mode==='conflicts'?this._conflictsView():this._mode==='visibility'?this._visibilityView():this._mode==='entities'?this._entityManagerView():'';
    if(!this._mount){
      this.shadowRoot.innerHTML=`<style>${STYLES}</style><div style="display:contents"></div>`;
      this._mount=this.shadowRoot.lastElementChild||this.shadowRoot;
    }
    this._mount.innerHTML=`<div class="shell"><div class="topbar"><div class="brand"><b>LightLayer</b><span class="small">${this._html("Lights · Behaviors · Lighting schemes")}</span></div>${this._modeControl()}<span class="tag">${esc(this._backendVersion || this._t("Loading version…"))}</span></div>
      <div class="main"><aside class="sidebar">
        ${this._entries.length>1?`<div class="alert error"><b>${this._html("{0} controller instances",{0:(this._entries.length)})}</b><br>${this._html("Check which one you want to keep.")}</div><div class="field" style="margin:8px"><label>${this._html("Active controller")}</label><select id="entry-select">${this._entries.map(e=>`<option value="${esc(e.id)}" ${e.id===this._entryId?'selected':''}>${this._html("{2} ({3} zones)",{2:(esc(e.title)),3:(e.managed_lights?.length||0)})}</option>`).join('')}</select></div>`:''}
        <button class="zone-button ${this._mode==='dashboard'?'active':''}" data-global="dashboard"><strong>${this._html("▦ Overview")}</strong><span>${this._html("Live state and active behaviors")}</span></button>
        <button class="zone-button ${this._mode==='lights'||this._mode==='zone'&&!this._draft?.standalone?'active':''}" data-global="lights"><strong>${this._html("Lights")}</strong><span>${this._html("{0} managed lights",{0:this._zones.length})}</span></button>
        <button class="zone-button ${this._mode==='standalone'||this._mode==='zone'&&this._draft?.standalone?'active':''}" data-global="standalone"><strong>${this._html("Standalone controls")}</strong><span>${this._html("Buttons and remotes without lights")}</span></button>
        <div class="side-head">${this._html("Lighting configuration")}</div>
        <button class="zone-button ${this._mode==='rules'?'active':''}" data-global="rules"><strong>${this._html("⚡ Shared behaviors")}</strong><span>${this._html("Behaviors spanning multiple lights")}</span></button>
        <button class="zone-button ${this._mode==='profiles'?'active':''}" data-global="profiles"><strong>${this._html("◷ Lighting schemes")}</strong><span>${this._html("Schedules, brightness and fades")}</span></button>
        <button class="zone-button ${this._mode==='scenes'?'active':''}" data-global="scenes"><strong>${this._html("Scenes")}</strong><span>${this._html("Room favorites and reusable scenes")}</span></button>
        <details class="settings-nav" id="settings-nav" ${['builder','setup','entities','visibility','map','device-library','switch-library','activity','conflicts','controllers'].includes(this._mode)?'open':''}>
        <summary class="zone-button">${this._html("Settings")}</summary><div class="settings-links">
        <button class="zone-button ${this._mode==='builder'?'active':''}" data-action="builder-open"><strong>${this._html("Dashboard builder")}</strong></button>
        <button class="zone-button ${this._mode==='setup'?'active':''}" data-action="setup-open"><strong>${this._html("Setup guide")}</strong></button>
        <div class="side-head">${this._html("Entities & outputs")}</div>
        <button class="zone-button ${this._mode==='entities'?'active':''}" data-global="entities"><strong>${this._html("◈ LightLayer entities")}</strong><span>${this._html("Exposed to Home Assistant")}</span></button>
        <button class="zone-button ${this._mode==='visibility'?'active':''}" data-global="visibility"><strong>${this._html("◉ Device visibility")}</strong><span>${this._html("Hide physical outputs, not virtual lights")}</span></button>
        <div class="side-head">${this._html("Explore & diagnose")}</div>
        <button class="zone-button ${this._mode==='map'?'active':''}" data-global="map"><strong>${this._html("↔ Connections")}</strong><span>${this._html("All triggers and outputs")}</span></button>
        ${this._hass?.user?.is_admin?`<button class="zone-button ${['device-library','switch-library'].includes(this._mode)?'active':''}" data-global="device-library"><strong><svg aria-hidden="true" width="1em" height="1em" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" style="vertical-align:-.12em"><path d="M2 3h4v14H2zM8 3h3v14H8zM13 4l3-1 3 13-3 1z"/></svg> ${this._html("Device Library")}</strong><span>${this._html("Lights, switches and relays")}</span></button>`:''}
        ${this._hass?.user?.is_admin&&this._zones.length?`<button class="zone-button" data-action="diagnose"><strong>◉ ${this._html("Diagnostics")}</strong><span>${this._html("Inspect a light or run tests")}</span></button>`:''}
        ${this._hass?.user?.is_admin?`<button class="zone-button" id="switch-probe"><strong>◉ ${this._html("Switch input tester")}</strong><span>${this._html("Observe gestures and export a support report")}</span></button>`:''}
        <button class="zone-button ${this._mode==='activity'?'active':''}" data-global="activity"><strong>${this._html("◷ Activity history")}</strong><span>${this._html("Why actions ran or were skipped")}</span></button>
        <button class="zone-button ${this._mode==='conflicts'?'active':''}" data-global="conflicts"><strong>${this._html("⚑ Configuration validation")}</strong><span>${this._html("Find overlapping HA automations")}</span></button>
        <button class="zone-button ${this._mode==='controllers'?'active':''}" data-global="controllers"><strong>${this._html("⇅ Configuration backups")}</strong><span>${this._html("Export and import JSON")}</span></button>
        </div></details>
        <p class="small" style="margin:18px 10px">${this._html("Lights manage their own inputs, bulbs and effects. Rules can target multiple lights.")}</p></aside>
        <section class="editor">${this._error?`<div class="alert error" role="alert">${esc(this._error)}</div>`:''}${this._message?`<div class="alert success" role="status">${esc(this._message)}</div>`:''}
         ${!this._entryId && this._mode!=='controllers'?`<div class="card"><h2>${this._html("No controller configured")}</h2><p>${this._html("Use Settings → Devices & services → Add integration → LightLayer, or open Configuration backups for controller management.")}</p><button class="btn primary" data-global="controllers">${this._html("Configuration backups")}</button></div>`:
         this._mode!=='zone'?primary:!this._draft?`<div class="card">${this._html("Loading configuration...")}</div>`:this._zoneEditor()}
          </section></div></div>${this._importDialogMarkup()}${this._renameDialogMarkup()}${this._mappingSwitchDialogMarkup()}${this._inputBindingReviewMarkup()}${this._inputLearningDialogMarkup()}`;
    if(same){[...this.shadowRoot.querySelectorAll('details:not([data-lights-group])')].forEach((d,i)=>{const k=d.id||`anonymous-${i}`;if(opened.has(k))d.open=opened.get(k);});for(const [id,value] of Object.entries(tempSelections)){const sel=this.shadowRoot.getElementById(id);if(sel&&[...sel.options].some(o=>o.value===value))sel.value=value;}}
    if(this._learning&&this._mode==='zone'){const discovery=this.shadowRoot.getElementById('lightlayer-switch-discovery');if(discovery)discovery.open=true;}
    this.shadowRoot.getElementById('switch-probe')?.addEventListener('click',()=>this._openProbe());
    this._bind();bindFieldHelp(this);this._bindImportPreview();this._bindRenameDialog();this._bindMappingSwitchDialog();this._bindInputBindingReview();this._bindInputLearningDialog();this._updateSleepStatus();this._updateLive();
    // Read layout only after binding help, restoring disclosures and writing live values.
    const editor=this.shadowRoot.querySelector('.editor');if(editor)editor.scrollTop=previousScroll;const side=this.shadowRoot.querySelector('.sidebar');if(side){side.scrollLeft=sideScroll;side.scrollTop=sideScrollTop;const current=side.querySelector('.active');current?.setAttribute('aria-current','page');if(current&&side.scrollWidth>side.clientWidth){const a=current.getBoundingClientRect(),b=side.getBoundingClientRect();if(a.left<b.left)side.scrollLeft+=a.left-b.left-8;else if(a.right>b.right)side.scrollLeft+=a.right-b.right+8;}}
    this._bindPanelNavigation(navFocus);
  }
  _updateSave(){if(this._outputDiscovery?.lights)this._profileSupport(this._outputDiscovery.lights);const preview=this.shadowRoot.querySelector('[data-scheme-preview]');if(preview)this._patchPreview(preview,this._schedulePreview(this._effectiveFadeSettings(this._draft).settings,this._hasBulbs()));this._syncBehaviorSummaries();const defaultDesc=this.shadowRoot.getElementById('lightlayer-default-when')?.querySelector('.behavior-description');if(defaultDesc)defaultDesc.title=defaultDesc.textContent=this._defaultWhenDescription(this._draft);for(const [prefix,rows] of [['lightlayer-local-',this._draft?.rules||[]],['lightlayer-behavior-',this._draft?.behaviors||[]]])rows.forEach((r,i)=>{const el=this.shadowRoot.getElementById(prefix+i)?.querySelector('.behavior-description');if(el)el.title=el.textContent=this._behaviorDescription(r);});this._updateLive();this._updateGraph();this._syncSaveBar();}
  _bindInsights(){
    this.shadowRoot.querySelectorAll('[data-more-info]').forEach(x=>x.addEventListener('click',()=>this.dispatchEvent(new CustomEvent('hass-more-info',{detail:{entityId:x.dataset.moreInfo},bubbles:true,composed:true}))));
    const mode=this.shadowRoot.getElementById('home-mode');mode?.addEventListener('change',async()=>{const previous=this._entry?.home_mode||'home';if(!window.confirm(this._t("Change home mode to ")+mode.value+this._t("? Enabled rules triggered by this mode change may operate lights or relays."))){mode.value=previous;return;}this._modeChanging=true;mode.disabled=true;try{const entry=this._entry;const result=await this._ws('home_mode',{entry_id:entry.id,mode:mode.value});entry.home_mode=result.mode;this._message=this._t("Home mode: ")+result.mode;this._simResult=null;}catch(e){this._error=String(e.message||e);mode.value=previous;}finally{this._modeChanging=false;this._render();}});
    const search=this.shadowRoot.getElementById('map-search');search?.addEventListener('input',()=>{this._mapQuery=search.value;const pos=search.selectionStart;this._render();const next=this.shadowRoot.getElementById('map-search');next?.focus();next?.setSelectionRange(pos,pos);});
    this._bindConnections();
    this.shadowRoot.querySelectorAll('[data-map-focus]').forEach(x=>x.addEventListener('click',()=>{this._mapFocus=this._mapFocus===x.dataset.mapFocus?'':x.dataset.mapFocus;this._render();}));
    this.shadowRoot.querySelectorAll('[data-map-rule]').forEach(x=>x.addEventListener('click',()=>{const i=Number(x.dataset.mapRule);this._global('rules');if(this._mode==='rules'){this._editRule=i;this._render();}}));
    const filter=()=>{const q=fold(this.shadowRoot.getElementById('history-search')?.value||'');const z=this.shadowRoot.getElementById('history-zone')?.value||'';const k=this.shadowRoot.getElementById('history-kind')?.value||'';this._historyFilters={query:this.shadowRoot.getElementById('history-search')?.value||'',zone:z,kind:k};for(const row of this.shadowRoot.querySelectorAll('[data-history-row]'))row.hidden=!fold(row.textContent).includes(q)||(z&&row.dataset.zoneKey!==z)||(k&&row.dataset.kind!==k);};
    for(const id of ['history-search','history-zone','history-kind']){const el=this.shadowRoot.getElementById(id);el?.addEventListener(id==='history-search'?'input':'change',filter);}
    if(this._mode==='activity')filter();for(const [id,key] of [['sim-mode','_simMode'],['sim-profile','_simProfile'],['sim-state','_simState'],['sim-gesture','_simGesture']]){const sim=this.shadowRoot.getElementById(id);sim?.addEventListener('change',()=>{this[key]=sim.value;this._simResult=null;this._render();});}
  }
  async _saveShared(){
    const editor=this.shadowRoot.querySelector('[data-scheme-controls="shared"]');
    if(editor){
      if(!this._checkSchemeFields(editor))return;
      this._error=this._schemeError({...this._defaults,...this._periodSettings('shared')});
      if(this._error){this._render();return;}
    }
    this._busy=true;this._error='';this._message='';this._render();
    try{const result=await this._ws('save_shared',{entry_id:this._entryId,rules:this._sharedRules,profiles:this._sharedProfiles,revision:this._entry?.revision||''});
      this._sharedDirty=false;this._editRule=-1;this._editPreset=-1;this._busy=false;await this._load();
      this._message=this._t("Saved {0} rules and {1} lighting schemes. No lights or relays were switched during setup.",{0:(result.rules),1:(result.profiles)});
    }catch(e){this._error=this._t("Save failed: {0}",{0:(e.message||e)});}
    finally{this._busy=false;this._render();}
  }
  async _loadSwitchLibrary(){this._refreshRecipeAvailability();try{this._library=await this._ws('switch_presets');this._error='';}catch(e){this._error=String(e.message||e);}this._render();}
  async _saveManualPreset(){const m=this._manualPreset;if(!m)return;const split=s=>String(s||'').split(',').map(x=>x.trim()).filter(Boolean);const device={manufacturer:m.manufacturer.trim(),model:m.model.trim(),model_id:m.model_id.trim(),hardware:m.hardware.trim(),firmware:m.firmware.trim(),integrations:[...new Set(split(m.integrations).map(x=>x.toLowerCase()))].sort()};const kind=m.kind;let preset={device,kind,actions:kind==='entity'?[]:split(m.actions),button:kind==='event'?m.button.trim():'',entity_marker:['entity','event'].includes(kind)?m.entity_marker.trim():'',domain:kind==='event'?'event':kind==='entity'?m.domain:'',edge:kind==='entity'?m.edge:null,gesture:m.gesture,window_ms:Number(m.window_ms),gap_ms:Number(m.gap_ms),modes:{},origin:'manual'};if(m.baseId){if(m.baseKind==='tasmota_action'){const {id,variant,...base}=m.baseSnapshot;preset={...base,origin:'manual',window_ms:Number(m.window_ms),gap_ms:Number(m.gap_ms)};}else{preset.modes=Object.fromEntries(['operation_mode','detach_relay','external_trigger_mode','switch_type'].map(k=>[k,split(m['mode_'+k]).map(v=>v.toLowerCase()).sort()]).filter(([,v])=>v.length));}}try{await this._ws('switch_preset_save',{preset,...(m.baseId?{base_preset_id:m.baseId,variant_name:m.variant_name.trim()}: {})});this._manualPreset=null;this._message=this._t(m.baseId?"Extended profile saved. It is not marked as learned.":"Manual recipe saved. It is not marked as learned.");await this._loadSwitchLibrary();if(this._deviceId)await this._scan();}catch(e){this._error=String(e.message||e);this._render();}}
  _applySwitchRecipe(sources,preset,ref=null,preserveRecipeLinks=false){if(this._mode!=='zone'||!this._draft||this._learning)return;const d=this._draft,used=new Map((d.sources||[]).map(s=>[this._sourceId(s),s]));const added=(sources||[]).filter(s=>!used.has(this._sourceId(s)));const existing=(sources||[]).filter(s=>used.has(this._sourceId(s)));const extra=this._knownControlBindings(sources);if(d.sources.length+added.length+extra.length>30){this._error=this._t("Input or rule limit reached.");this._render();return;}if(!added.length&&!existing.length){this._error=this._t("This input is already linked or unavailable.");this._render();return;}if(existing.length&&!window.confirm(this._t("Update matching linked input settings? Other inputs and rules will be kept.")))return;const first=!d.sources.length&&!this._zoneKey&&this._inputReplacementDraft!==d;if(preset?.variant&&first&&!window.confirm(this._t("Use this extended, untested profile? Physically test the switch after saving.")))return;if(preset?.variant&&!first){
      const group=this._inputGroupKey(sources[0]),same=(d.sources||[]).filter(s=>this._inputGroupKey(s)===group),ids=new Set(same.map(s=>this._sourceId(s))),target=preset.gesture==='native'?'double_native':preset.gesture==='software'?'double_software':'';
      if(same.some(s=>!sources.some(x=>this._sourceId(x)===this._sourceId(s)))||(this._entry?.shared_behaviors||[]).some(r=>ids.has(r.trigger?.source)&&['double','double_auto','double_native','double_software'].includes(r.trigger?.gesture)&&target!==r.trigger.gesture)){
        this._error=this._t("This profile differs from existing inputs or shared behaviors. Review those settings before applying.");this._render();return;
      }
      const rules=(d.rules||[]).filter(r=>r.trigger?.type==='input'&&ids.has(r.trigger.source)&&['double','double_auto','double_native','double_software'].includes(r.trigger.gesture)&&r.trigger.gesture!==target);
      if(rules.length&&!target){this._error=this._t("This profile differs from existing inputs or shared behaviors. Review those settings before applying.");this._render();return;}
      if(!window.confirm(this._t("Apply the extended profile? The timing applies to all switch inputs on this light. Review any affected double-press rules after saving.")))return;
      for(const rule of rules)rule.trigger.gesture=target;
      d.double_press_window_ms=preset.window_ms;d.double_press_debounce_ms=preset.gap_ms;
    }if(first&&preset){d.double_press_window_ms=preset.window_ms;d.double_press_debounce_ms=preset.gap_ms;if(preset.kind==='entity')d.entity_behavior='toggle';}for(const source of existing){const current=used.get(this._sourceId(source));if(source.kind==='entity'&&source.press_edge)current.press_edge=source.press_edge;if(preset)current.preferred_double=preset.gesture;}this._linkControlBindings([...added.map(s=>preset?{...s,preferred_double:preset.gesture}:s),...extra]);if(!preserveRecipeLinks)this._rememberRecipeLink(sources,preset,ref);this._dirty=true;this._error='';this._message=this._t("Physical control linked with its available events. Save to activate it.")+(preset?' '+this._presetGesture(preset):'');if(!first&&preset&&!preset.variant)this._message+=' '+this._t("Existing light timing settings were kept.");this._guidedResult=null;this._tasmotaCompletion=null;this._closeSwitchDiscovery();this._render();return true;}
  async _scan(autoRead=true){
    if(!this._deviceId){this._error=this._t("Select a device first.");this._render();return false;}
    const id=this._deviceId;
    try{const info=await this._ws('device_info',{device_id:id});if(this._deviceId!==id)return false;this._deviceInfo=info;const device=this._devices.find(d=>d.id===id);if(device)device.preset_count=info.presets?.length||0;this._error='';}
    catch(e){if(this._deviceId!==id)return false;this._error=String(e.message||e);this._render();return false;}
    if(autoRead&&!this._busy&&!this._learning&&this._tasmotaAutoDevice!==id&&this._deviceInfo?.id===id&&this._deviceInfo.fingerprint?.integrations?.includes('tasmota'))await this._readTasmotaConfig();
    else this._render();
    return true;
  }
  async _startLearn(testOnly=false,guided=false,remoteRole='',capabilitySource=null,tasmotaInput=''){if(!this._deviceId||this._learning)return;try{
      if(!this._deviceInfo)await this._scan();if(!this._deviceInfo)return;
      this._capabilitySource=capabilitySource;this._controlTest=null;this._remoteRole=remoteRole;this._testOnly=testOnly;this._guided=guided;this._tasmotaLearning=!!(guided&&this._deviceInfo?.fingerprint?.integrations?.includes('tasmota'));this._tasmotaCompletion=null;this._learnPhase='single';this._phaseCount=0;this._guidedProgress=null;this._inputTestMuted=false;this._guidedResult=null;this._doubleTest=null;
      const reference=guided&&this._mode==='switch-library'&&this._firmwareRetest?.device_id===this._deviceId?this._firmwareRetest.preset:null;
      const d=reference?{double_press_window_ms:reference.window_ms,double_press_debounce_ms:reference.gap_ms}:this._mode==='switch-library'?{}:this._draft||{};
      const timing={test_only:testOnly,guided,remote_role:remoteRole,capability_source:capabilitySource||{},window_ms:Math.round(Number(d.double_press_window_ms??650)),gap_ms:Math.round(Number(d.double_press_debounce_ms??50)),entity_behavior:d.entity_behavior||'toggle',press_edges:Object.fromEntries((d.sources||[]).filter(s=>s.kind==='entity').map(s=>[s.entity_id,s.press_edge||'both']))};
      this._learnTiming=timing;const start=await this._ws('learn_start',{device_id:this._deviceId,...timing,...(tasmotaInput?{tasmota_input:tasmotaInput}:{})});this._inputTestMuted=!!start.inputs_muted;this._learning=true;this._learnCount=0;this._lastSamples=[];this._inputCalibration=[];
      this._error='';this._message=capabilitySource?this._t("Test the selected control and move through the gestures."):remoteRole?this._t("Perform the selected control twice, with a pause."):guided?this._t("Guided learning started. Follow the two steps."):testOnly?this._t("Double-tap test started. Test one physical button only."):this._t("Flip ONE physical switch 2–3 times, then click Finish test.");
      this._learnTimer=setInterval(()=>this._pollLearn(),1000);
    }catch(e){this._error=String(e.message||e);}this._render();}
  async _nextLearnPhase(){if(!this._learning||(!this._capabilitySource&&(!this._guided||this._learnPhase!=='single')))return;try{const phase=await this._ws('learn_phase');this._learnPhase=phase.phase||'double';this._phaseCount=0;this._guidedProgress=null;this._error='';}catch(e){this._error=String(e.message||e);}this._render();}
  async _pollLearn(){if(!this._learning)return;const timer=this._learnTimer,previousPhase=this._learnPhase;try{const s=await this._ws('learn_status');if(this._learnTimer!==timer)return;this._learnCount=s.count;if(this._capabilitySource){this._controlTest=s.control_profile;this._learnPhase=s.phase||this._learnPhase;}if(s.inputs_muted!==undefined)this._inputTestMuted=!!s.inputs_muted;if(this._guided){this._guidedProgress=s.guided_progress||null;this._phaseCount=s.phase_count??0;if(s.phase&&!(this._learnPhase==='double'&&s.phase==='single'))this._learnPhase=s.phase;}this._lastSamples=s.samples||[];if(s.running){this._inputCalibration=s.calibration||[];this._doubleTest=s.double_test||this._doubleTest;}
      if(!s.running){this._learning=false;this._stopPolling();this._error=this._t("Learning timed out. Start a new test.");}
      if(!this._refreshInputLearningStatus(previousPhase))this._render();}catch(e){if(this._learnTimer!==timer)return;this._stopPolling();this._learning=false;this._inputTestMuted=false;this._ws('learn_cancel').catch(()=>{});this._error=String(e.message||e);this._render();}}
  _stopPolling(){if(this._learnTimer){clearInterval(this._learnTimer);this._learnTimer=null;}}
  async _finishLearn(){this._stopPolling();const deviceId=this._deviceId;try{const result=await this._ws('learn_finish',{assigned:this._mode==='switch-library'?[]:(this._draft?.sources||[])});this._inputCalibration=result.calibration||[];this._doubleTest=result.double_test||null;this._rememberSwitchProfile(result.switch_profile,deviceId);
       if(result.result==='capabilities'){const profile=result.control_profile;this._controlProfiles=(this._controlProfiles||[]).filter(p=>this._sourceId(p.source)!==this._sourceId(profile.source));this._controlProfiles.push(profile);const group=this._inputGroups(this._draft?.sources||[]).find(g=>g.key===this._inputGroupKey(profile.source));let added=0;if(this._mode==='zone'&&group){if(profile.smart_hold){const pair=[profile.hold_source,profile.release_source].filter(x=>x&&!this._draft.sources.some(s=>this._sourceId(s)===this._sourceId(x)));if(pair.length){const before=this._draft.sources.length;added=this._linkControlBindings(pair)?this._draft.sources.length-before:-1;}}if(added>=0){const extra=this._addKnownControlEvents(group.items.map(x=>x.source),this._deviceInfo);added=extra<0?-1:added+extra;}}this._message=added>0?this._t("Available events updated for this control. Save to apply."):result.saved?this._t("Control capabilities saved to the Switch Library."):this._t("Control test completed, but the library could not be saved.");if(added>=0){this._error='';if(this._inputLearningCurrent())this._inputLearningDialog=null;}this._learning=false;this._capabilitySource=null;this._inputTestMuted=false;this._render();return;}
       if(result.remote){if(result.result==='verified'&&result.sources?.length){if(this._linkRemote(result.sources[0])){this._message=this._draft.standalone?this._t("Control learned. Assign a gesture or publish it to Home Assistant."):this._t("Control learned. Review its When behavior and save the light.");this._error='';if(this._inputLearningCurrent())this._inputLearningDialog=null;}else if(!this._error)this._error=this._t("This input is already linked or unavailable.");}else this._error=this._t("Control not identified ({0}). Repeat only the selected control twice.",{0:result.result});this._learning=false;this._inputTestMuted=false;this._render();return;}
       if(this._guided){const retest=this._firmwareRetest;this._firmwareRetest=null;this._guidedResult=result;this._learning=false;this._guided=false;this._message=result.preset?this._t("Recipe learned and stored locally."):result.sources?.length?this._t("Input learned for this device only."):this._t("No reliable input identified.");this._inputTestMuted=false;if(this._tasmotaLearning&&deviceId===this._deviceId&&!this._inputLearningCurrent()){this._tasmotaLearning=false;await this._showTasmotaCompletion(result);if(this._mode==='switch-library')await this._loadSwitchLibrary();await this._scan(false);return;}if(this._mode==='switch-library')await this._loadSwitchLibrary();await this._scan();if(retest&&result.preset){this._message+=' '+this._t(result.equivalent_recipe_ids?.includes(retest.preset_id)?"The same configuration is verified on both firmware versions.":"New firmware recipe saved separately; previous recipes remain unchanged.");}if(!this._inputLearningCurrent()&&result.preset_id&&result.preset?.device?.firmware)await this._checkRecipeUpdates(result.preset_id);this._render();return;}
       if(result.result==='test_only'){this._error='';this._message=this._t("Double-tap test finished. No input linked or settings changed.");}
       else if(this._testOnly||result.result!=='verified'||!result.sources.length){this._error=this._t("Input not identified ({0}). Flip only one switch at least twice and retry.",{0:(result.result)});}
      else{if(this._inputLearningCurrent()&&this._learnedMappingConflict(result.sources)){this._error=this._t("This physical control is already linked with a different mapping. Review or replace its mapping rather than adding a second input.");this._learning=false;this._inputTestMuted=false;this._render();return;}const extra=this._knownControlBindings(result.sources);if(!this._linkControlBindings([...result.sources,...extra])){this._learning=false;this._inputTestMuted=false;this._render();return;}this._error='';this._message=this._t("Physical control linked with its available events. Save to activate it.");if(this._inputLearningCurrent()){this._inputLearningDialog=null;this._closeSwitchDiscovery();}
        if(result.used_fallback)this._message+=this._t(" State-change fallback was used; verify that restoring a relay state does not create false actions.");if(result.used_raw_z2m)this._message+=this._t(" Zigbee2MQTT direct MQTT action successfully recognized.");}
    }catch(e){this._ws('learn_cancel').catch(()=>{});this._error=String(e.message||e);}this._learning=false;this._inputTestMuted=false;this._render();}
  async _cancelLearn(){this._stopPolling();this._firmwareRetest=null;this._learning=false;this._capabilitySource=null;this._controlTest=null;this._guided=false;this._guidedResult=null;this._doubleTest=null;this._inputCalibration=[];this._inputTestMuted=false;try{await this._ws('learn_cancel');}catch(e){this._error=String(e.message||e);this._render();return;}this._error='';this._message=this._t("Test cancelled.");this._render();}
  async _save(){if(!this._draft||this._busy||this._learning)return;
    if(this._draft.standalone)return this._saveStandalone();
    if(this._wizardStep!=null){if(this._wizardStep!==5||this._zoneKey)return;const failure=[0,1,2,4].find(i=>wizardIssue(this,i));if(failure!==undefined){this._wizardStep=failure;this._error=wizardIssue(this,failure);this._render();return;}}
    if(!this._draft.name.trim()){this._error=this._t("Enter a light name.");this._render();return;}
    if(!this._draft.lights.length&&!this._draft.relay_outputs.length){this._error=this._t("Add at least one smart light or relay output.");this._render();const e=this.shadowRoot.getElementById('lightlayer-outputs');if(e)e.scrollIntoView({behavior:'smooth'});return;}
    const draft=this._draft, snapshot=JSON.stringify(draft),entry=this._entryId,zone=this._zoneKey,revision=this._entry?.revision||'';
    const replacements=this._pendingSharedRebindings();
    const payload={entry_id:entry,light_key:zone,zone:draft,revision,shared_input_rebindings:replacements};
    this._busy=true;this._error='';this._message='';this._render();
    try{
      const validation=await this._ws('validate_input_bindings',payload);
      if(draft!==this._draft||entry!==this._entryId||zone!==this._zoneKey||snapshot!==JSON.stringify(this._draft)){this._error=this._t("Configuration changed. Review the current light before saving.");return;}
      if(!Array.isArray(validation.issues))throw new Error(this._t("Could not validate behavior input mappings."));
      if(validation.issues.length){
        const selected={};validation.issues.forEach((issue,i)=>{const same=issue.options.map((o,n)=>o.gesture===issue.gesture?n:-1).filter(n=>n>=0);if(same.length===1)selected[i]=String(same[0]);});
        this._inputBindingReview={draft,entry,zone,revision,snapshot,issues:validation.issues,selected};
        this._error=this._t("Review the affected behaviors before saving. No rules have been removed.");return;
      }
      const result=await this._ws('save_zone',{...payload,area_changed:!this._zoneKey||!!this._areaEdited,expected_area:this._areaBaseline||'',profile_id:draft.scheme_id||'',...(!this._zoneKey&&!draft.scheme_id&&this._newScheme?.trim()?{create_scheme:this._newScheme.trim()}:{})});
      this._inputBindingReview=null;this._bindingReplacements=null;
      this._zoneKey=result.light_key;this._wizardStep=null;this._wizardResumeStep=null;this._dirty=false;this._busy=false;await this._load();this._message=result.rename_warning|| (result.renamed_entity_id?this._t("Saved. HA entity ID: {0}.",{0:(result.renamed_entity_id)}):null)|| (result.area_applied===false?this._t("Light saved, but the Area assignment could not be applied. Check the current Home Assistant Area and retry."):this._t("Saved. HA Area and managed output visibility applied where possible. No relay commands were sent."));
    }catch(e){this._error=this._t("Save failed: {0}",{0:(e.message||e)});if(this._bindingReplacements?.draft===draft)this._bindingReplacements=null;}
    finally{this._busy=false;this._render();}}
  async _delete(){if(!this._zoneKey||this._busy||this._learning)return;
    const standalone=!!this._draft?.standalone;
    if(!window.confirm(standalone?this._t("Delete this control and all its actions?"):this._t("Delete this light? Its virtual light will be removed. Physical relay states will not be changed.")))return;
    try{await this._ws('delete_zone',{entry_id:this._entryId,light_key:this._zoneKey,...(standalone?{standalone}:{}),revision:this._entry?.revision||''});
      this._zoneKey='';this._dirty=false;this._mode=standalone?'standalone':'lights';await this._load();this._message=standalone?this._t("Control deleted."):this._t("Light deleted.");this._render();
    }catch(e){this._error=String(e.message||e);this._render();}}
}
Object.assign(LightLayerPanel.prototype,scheduleChart(esc),outputRoles(esc),connectionsView(esc,fold),guidedView(esc),catalogView(esc,fold),entityManagerView(esc,fold),panelActions(esc,label,fold,num,LIGHTING_TYPES,SELECTS));
if(!customElements.get('lightlayer-panel'))customElements.define('lightlayer-panel',LightLayerPanel);
