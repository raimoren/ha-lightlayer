const fs=require('fs'),assert=require('node:assert/strict'),vm=require('vm');
const source=require('./panel_test_source.cjs')(process.argv[2]||'custom_components/lightlayer/frontend/panel.js');
const context={catalogView:()=>({}),entityManagerView:()=>({}),HTMLElement:class{attachShadow(){}},LightLayerLocale:class {},customElements:{get(){return false},define(){}},window:{confirm(){return false}},console};
vm.runInNewContext(source+'\nthis.Cls=LightLayerPanel;',context);
const p=new context.Cls();p._t=s=>s;p._html=s=>s;p._render=()=>{};
const button=(dataset)=>({dataset,querySelector(){return null},handlers:{},addEventListener(e,fn){this.handlers[e]=fn;},disabled:false});
// Saved output replacement button carried data-picker, but was not a picker wrapper.
const replacement=button({action:'replace-output',picker:'replacement-light-0',replacementPicker:'replacement-light-0'});
const unlink=button({action:'remove-control',group:'g'});
const real={dataset:{picker:'learn-device'},querySelector(){return null}};
let pickerCalls=[];const original=p._bindPicker.bind(p);
p._bindPicker=el=>{pickerCalls.push(el); if(el!==real)original(el);};
p.shadowRoot={querySelectorAll(sel){if(sel==='[data-picker]')return [real,replacement];if(sel==='.picker[data-picker]')return [real];if(sel==='[data-action]')return [replacement,unlink];return []},querySelector(){return null},getElementById(){return null},addEventListener(){}};
for(const method of ['_bindStateCombos','_bindRuleConditions','_bindControls','_bindLights','_bindBehaviorMenu','_bindVisibility','_bindInsights','_updateSleepStatus','_updateSave','_updateSharedSave'])p[method]=()=>{};
const actions=[];p._act=async(action,el)=>{actions.push([action,el.dataset.group]);};
(async()=>{
 p._bind();assert.deepEqual(pickerCalls,[real]);assert.equal(typeof unlink.handlers.click,'function');await unlink.handlers.click({preventDefault(){},stopPropagation(){}});assert.deepEqual(actions,[['remove-control','g']]);
 // Click the actual action handler, not just a spy.
 p._act=context.Cls.prototype._act.bind(p);p._entryId='e';p._zoneKey='hall';p._mode='zone';p._entries=[{id:'e',managed_lights:[],shared_behaviors:[]}];const a={kind:'mqtt_device',device_id:'d',subtype:'toggle_l1'},b={kind:'mqtt_device',device_id:'d',subtype:'double_l1'},other={kind:'mqtt_device',device_id:'d',subtype:'toggle_l2'};p._draft={sources:[a,b,other],rules:[],recipe_links:[]};unlink.dataset.group=p._inputGroupKey(a);await unlink.handlers.click();assert.equal(p._draft.sources.length,1);assert.equal(p._sourceId(p._draft.sources[0]),p._sourceId(other));assert.equal(p._dirty,true);
 assert.doesNotThrow(()=>original(replacement)); // Structure guard protects against future accidental non-picker elements.
 // The actual replacement action still resolves its picker via the renamed attribute.
 p._dirty=false;p._sharedDirty=false;replacement.dataset.old='light.old';p.shadowRoot.getElementById=id=>id==='replacement-light-0'?{value:'light.new'}:null;let request=null;p._ws=async(t,d)=>{request={t,d};return {old:d.old,new:d.new,before:{state:'off',color_modes:[],transition:false},after:{state:'off',color_modes:[],transition:false},changed_lights:1,changed_shared_behaviors:0}};await replacement.handlers.click();assert.equal(request.t,'replace_output');assert.equal(request.d.new,'light.new');
 console.log('Saved output replacement button no longer aborts action binding. Actual Unlink and replacement-review click paths passed.');
})().catch(err=>{console.error(err.stack);process.exitCode=1;});
