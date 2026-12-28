import { LightLayerLocale } from './i18n.js?v=1.1.0rc11';
/* Household control card. All control uses HA permission-checked entity actions. */
const DOMAIN='lightlayer';
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
class LightLayerHouseholdCard extends HTMLElement {
  constructor(){super();this._locale=new LightLayerLocale();this.attachShadow({mode:'open'});this._config={entities:[]};this._pending=new Set();this._errors=Object.create(null);this._editing=null;this._lastHTML=null;}
  setConfig(config){
    if(typeof config?.controller==='string'&&config.controller&&!config.entities){
      this._config={...config,entities:[]};this._editing=null;this._render();return;
    }
    if(!Array.isArray(config?.entities)||!config.entities.length||config.entities.length>40)throw Error(this._t("Select 1–40 managed light entities"));
    const entities=config.entities.map(x=>typeof x==='string'?{entity:x}:x);
    if(entities.some(x=>!x||typeof x.entity!=='string'||!/^light\.[a-z0-9_]+$/.test(x.entity)))throw Error(this._t("Only light entity IDs are accepted"));
    if(new Set(entities.map(x=>x.entity)).size!==entities.length)throw Error(this._t("Duplicate entities"));
    this._config={...config,controller:null,entities};this._editing=null;this._render();
  }
  _t(source,args){return this._locale.text(source,args);}
  _html(source,args){return this._locale.html(source,args);}
  set hass(v){this._hass=v;this._locale.update(v,()=>{if(this.isConnected)this._requestRender();});this._requestRender();}
  _requestRender(){if(!this._editing)this._render();}
  _finishEdit(input){if(this._editing===input){this._editing=null;this._lastHTML=null;}this._requestRender();}

  getCardSize(){return Math.max(2,Math.ceil(this._config.entities.length/2)*3);}
  getGridOptions(){return {columns:12,min_columns:6,min_rows:3};}
  _state(e){return this._hass?.states?.[e.entity];}
  _managed(state,id){const a=state?.attributes||{},platform=this._hass?.entities?.[id]?.platform;return !!state&&typeof a.channel==='string'&&Object.hasOwn(a,'scheme_resume_policy')&&['on','off','unknown'].includes(a.observed_state)&&(!platform||platform===DOMAIN);}
  _dimmable(state){const a=state?.attributes||{};return Array.isArray(a.supported_color_modes)&&a.supported_color_modes.some(x=>!['onoff','unknown'].includes(x));}
  _reportedOn(state){return state?.attributes?.observed_state==='on';}
  _intentOn(state){const a=state?.attributes||{};return a.output_sequence_running&&['on','off'].includes(a.desired_state)?a.desired_state==='on':this._reportedOn(state);}

  async _call(eid,domain,service,data={}){
    const state=this._hass?.states?.[eid];
    if(this._pending.has(eid)||!this._config.entities.some(x=>x.entity===eid)||!this._managed(state,eid)||!['on','off'].includes(state.state)||typeof this._hass?.callService!=='function'){this._lastHTML=null;this._requestRender();return;}
    if(Object.hasOwn(data,'brightness_pct')&&(!this._reportedOn(state)||!this._dimmable(state)||state.attributes.desired_state==='off'||!Number.isInteger(data.brightness_pct)||data.brightness_pct<1||data.brightness_pct>100)){this._lastHTML=null;this._requestRender();return;}
    this._pending.add(eid);delete this._errors[eid];this._requestRender();
    try{await this._hass.callService(domain,service,{entity_id:eid,...data});}
    catch(e){this._errors[eid]=String(e?.message||e);}
    finally{this._pending.delete(eid);this._requestRender();}
  }
  _render(){const h=this._hass;if(!h)return;
    if(this._config.controller){
      this._config.entities=Object.entries(h.states||{}).filter(([id,state])=>id.startsWith('light.')&&
        state.attributes?.lightlayer_controller===this._config.controller&&this._managed(state,id))
        .map(([entity])=>({entity}));
    }
    const groups=new Map();for(const e of this._config.entities){const key=e.group||'';if(!groups.has(key))groups.set(key,[]);groups.get(key).push(e);}const row=e=>{const st=this._state(e),a=st?.attributes||{},on=this._reportedOn(st),intent=this._intentOn(st),ok=this._managed(st,e.entity)&&['on','off'].includes(st.state),busy=this._pending.has(e.entity),pct=typeof a.brightness==='number'&&Number.isFinite(a.brightness)?Math.max(1,Math.min(100,Math.round(a.brightness*100/255))):null,dim=this._dimmable(st);const remaining=Math.max(0,Number(a.sleep_fade_remaining_seconds||0));return `<article><div class="row"><button class="power ${on?'on':''}" data-id="${esc(e.entity)}" data-action="${intent?'off':'on'}" ${!ok||busy?'disabled':''} aria-label="${esc(intent?this._t("Turn off"):this._t("Turn on"))} ${esc(e.name||a.friendly_name||e.entity)}"><ha-icon icon="mdi:${on?'lightbulb-on':'lightbulb-off-outline'}"></ha-icon></button><div class="grow"><b>${esc(e.name||a.friendly_name||e.entity)}</b><small>${!ok?this._html("Unavailable / not a managed light"):on?(dim&&pct!==null?this._html("{0}% · ON",{0:(pct)}):this._t("ON")):a.observed_state==='unknown'?this._html("Not available"):this._t("OFF")}</small></div><button class="more" data-id="${esc(e.entity)}" data-action="more" ${!this._managed(st,e.entity)?'disabled':''} aria-label="${this._html("More information")} · ${esc(e.name||a.friendly_name||e.entity)}">⋯</button></div>${dim&&!this._config.compact?`<input data-id="${esc(e.entity)}" type="range" min="1" max="100" value="${pct??1}" ${!ok||!on||busy||pct===null||a.desired_state==='off'?'disabled':''} aria-label="${this._html("Brightness for {3}",{3:(esc(e.name||a.friendly_name||e.entity))})}">`:''}<div class="status">${a.sleep_fade_active?`${a.sleep_fade_mode==='delayed_off'?this._t("Delayed OFF"):this._t("Fading out")} · ${Math.floor(remaining/60)}:${String(remaining%60).padStart(2,'0')} <button data-id="${esc(e.entity)}" data-action="cancel" ${!ok||busy?'disabled':''}>${this._html("Cancel")}</button>`:a.scheme_override_active?`${this._html("Manual {0}",{0:(esc((a.scheme_override_attributes||[]).map(x=>this._t(x)).join(' / ')))})} <button data-id="${esc(e.entity)}" data-action="resume" ${!ok||busy?'disabled':''}>${this._html("Resume")}</button>`:esc(["Day","Evening","Night"].includes(a.scheme_period)?this._t(a.scheme_period):a.scheme_period||this._t("Ready"))}${a.last_error?this._t(" · Needs attention"):''}</div>${this._errors[e.entity]?`<small role="alert">${esc(this._errors[e.entity])}</small>`:''}</article>`;};const html=`<style>:host{display:block}ha-card{padding:16px;box-sizing:border-box}h2{font-size:20px;margin:0 0 12px}h3{font-size:14px;color:var(--secondary-text-color);margin:14px 0 6px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,190px),1fr));gap:10px}article{display:flex;flex-direction:column;justify-content:space-between;border:1px solid var(--divider-color,#444);border-radius:14px;padding:12px;gap:12px;min-height:110px}.row{display:flex;gap:10px;align-items:center}.grow{flex:1;min-width:0}b,small{display:block;overflow-wrap:anywhere}small,.status{font-size:12px;color:var(--secondary-text-color,#999)}button{background:var(--secondary-background-color,#333);color:var(--primary-text-color);border:0;border-radius:10px;padding:8px;cursor:pointer}button:disabled{opacity:.5;cursor:default}.power{width:44px;height:44px;flex-shrink:0}.power.on{color:var(--state-light-active-color,#e4ad43)}.more{font-size:20px;min-width:44px;min-height:44px}.status button{min-height:36px}.status,h2,h3{overflow-wrap:anywhere}input{width:100%;accent-color:var(--primary-color)}.status{min-height:24px}button:focus-visible,input:focus-visible{outline:2px solid var(--primary-color);outline-offset:3px}${this._config.compact?'.status{display:none}article{padding:6px}':''}</style><ha-card><h2>${esc(this._config.title||this._t("Home lighting"))}</h2>${[...groups].map(([group,items])=>`${group?`<h3>${esc(group)}</h3>`:''}<div class="grid">${items.map(row).join('')}</div>`).join('')}</ha-card>`;
    if(html===this._lastHTML)return;
    const focus=this.shadowRoot.activeElement, focusId=focus?.dataset.id, focusAction=focus?.dataset.action, wasRange=focus?.type==='range';
    this._lastHTML=html;this.shadowRoot.innerHTML=html;
    if(focusId){const next=[...this.shadowRoot.querySelectorAll('[data-id]')].find(x=>x.dataset.id===focusId&&(wasRange?x.type==='range':x.dataset.action===focusAction));if(next&&!next.disabled)next.focus({preventScroll:true});}
    this.shadowRoot.querySelectorAll('button[data-action]').forEach(b=>b.onclick=()=>{const eid=b.dataset.id,a=b.dataset.action;if(a==='more'){if(!this._managed(this._hass?.states?.[eid],eid))return;this.dispatchEvent(new CustomEvent('hass-more-info',{detail:{entityId:eid},bubbles:true,composed:true}));return;}if(a==='resume'||a==='cancel')this._call(eid,DOMAIN,a==='resume'?'resume_scheme':'cancel_timed_off');else this._call(eid,'light',a==='on'?'turn_on':'turn_off');});
    this.shadowRoot.querySelectorAll('input[type=range]').forEach(x=>{
      x.onpointerdown=x.oninput=()=>{this._editing=x;};
      x.onpointerup=()=>setTimeout(()=>this._finishEdit(x),0);
      x.onpointercancel=()=>this._finishEdit(x);
      x.onblur=()=>{if(this._editing===x){this._editing=null;this._lastHTML=null;queueMicrotask(()=>this._requestRender());}};
      x.onchange=()=>{this._editing=null;void this._call(x.dataset.id,'light','turn_on',{brightness_pct:Number(x.value)});};
    });
  }
}
if(!customElements.get('lightlayer-household-card'))customElements.define('lightlayer-household-card',LightLayerHouseholdCard);
window.customCards=window.customCards||[];if(!window.customCards.some(c=>c.type==='lightlayer-household-card'))window.customCards.push({type:'lightlayer-household-card',name:'LightLayer – Household lights',description:'Control selected managed lights using normal Home Assistant permissions.'});
