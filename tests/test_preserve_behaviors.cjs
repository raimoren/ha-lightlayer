const fs=require('fs'),assert=require('node:assert/strict'),vm=require('vm');
const source=require('./panel_test_source.cjs')('custom_components/lightlayer/frontend/panel.js');
const context={catalogView:()=>({}),entityManagerView:()=>({}),HTMLElement:class{attachShadow(){}},LightLayerLocale:class {},customElements:{get(){return false},define(){}},window:{confirm(){throw Error('Unexpected destructive confirmation')}},console};
vm.runInNewContext(source+'\nthis.Cls=LightLayerPanel;',context);
const p=new context.Cls();p._t=(s,vars={})=>s.replace(/\{(\d+)\}/g,(_,k)=>vars[k]??'');p._html=p._t;p._render=()=>{};p.shadowRoot={getElementById:()=>null};p._load=async()=>{};
const mqtt=(id,subtype)=>({kind:'mqtt_device',device_id:id,subtype}),old=mqtt('old','double_click'),newDouble=mqtt('new','double_click'),newToggle=mqtt('new','toggle'),only=mqtt('single','toggle');
const sid=s=>p._sourceId(s);
const rule=(name,src,gesture,shared=false)=>({id:name,name,enabled:false,trigger:{type:'input',source:sid(src),gesture},when:{period:'night',light_state:'off',cooldown:22,conditions:[{type:'state',entity_id:'light.hall',compare:'is',state:'on'}]},action:{type:'off',transition:9},...(shared?{targets:['bed']}: {})});
const local=rule('Double-click behavior',old,'double_native'),shared=rule('Turn off all',old,'double',true);
const cloned=x=>JSON.parse(JSON.stringify(x));
let writes=[],calls=[],noCandidate=false;
function setup(){
 p._mode='zone';p._entryId='e';p._zoneKey='hall';p._entries=[{id:'e',revision:'rev',managed_lights:[{key:'hall',name:'Hall',sources:[old],rules:[local]},{key:'bed',name:'Bedroom',sources:[]}],shared_behaviors:[cloned(shared)]}];
 p._devices=[{id:'old',name:'Old relay'},{id:'new',name:'New relay'},{id:'single',name:'Single switch'}];p._hass={states:{}};p._draft={name:'Hall',lights:['light.hall'],relay_outputs:[],sources:[old],rules:[cloned(local)],recipe_links:[],double_press_window_ms:800,double_press_debounce_ms:75,entity_behavior:'follow'};p._dirty=false;p._busy=false;p._learning=false;p._error='';p._message='';p._bindingReplacements=null;p._inputBindingReview=null;writes=[];calls=[];noCandidate=false;
 p._deviceInfo={id:'new',sources:[newToggle,newDouble]};p._deviceId='new';
 p._ws=async(t,d)=>{
   calls.push(t);if(t==='save_zone'){writes.push(cloned(d));return {light_key:'hall'};}
   assert.equal(t,'validate_input_bindings');
   const issues=[];
   for(const [scope,rules] of [['local',d.zone.rules],['shared',p._entry.shared_behaviors]])for(const [i,r] of rules.entries()){
     const source=scope==='shared'?d.shared_input_rebindings.find(x=>x.id===r.id)?.source||r.trigger.source:r.trigger.source;
     if(!d.zone.sources.some(s=>sid(s)===source))issues.push({scope,index:i,id:r.id,name:r.name,source,gesture:r.trigger.gesture,reason:'missing_input',options:noCandidate?[]:[{source:sid(newDouble),gesture:r.trigger.gesture},...(scope==='local'?[{source:sid(newToggle),gesture:'double_software'}]:[])]});
   }
   return {issues};
 };
}
(async()=>{
 setup();const before=cloned(p._draft.rules);
 p._unlinkControl(p._inputGroupKey(old));assert.equal(p._draft.sources.length,0);assert.deepEqual(cloned(p._draft.rules),before);assert.match(p._missingInputMarkup(),/Double-click behavior/);assert.match(p._missingInputMarkup(),/Turn off all/);
 // New mapping must not reset saved light timings or behavior mode.
 p._applySwitchRecipe([newToggle,newDouble],{origin:'learned',gesture:'native',kind:'mqtt_device',window_ms:650,gap_ms:50});
 assert.equal(p._draft.double_press_window_ms,800);assert.equal(p._draft.double_press_debounce_ms,75);assert.equal(p._draft.entity_behavior,'follow');assert.deepEqual(cloned(p._draft.rules),before);
 await p._save();assert.deepEqual(calls,['validate_input_bindings']);assert.equal(writes.length,0);assert.match(p._inputBindingReviewMarkup(),/Double-click behavior/);assert.match(p._inputBindingReviewMarkup(),/Turn off all/);assert.match(p._inputBindingReviewMarkup(),/New relay/);assert.equal(p._inputBindingReview.selected[0],'0');assert.equal(p._inputBindingReview.selected[1],'0');
 await p._act('input-binding-cancel',{});assert.deepEqual(cloned(p._draft.rules),before);assert.equal(writes.length,0);
 await p._save();await p._act('input-binding-apply',{});assert.equal(writes.length,1);const saved=writes[0];assert.equal(saved.remove_shared_rules,undefined);assert.equal(saved.zone.rules.length,1);assert.deepEqual(saved.zone.rules[0],{...before[0],trigger:{...before[0].trigger,source:sid(newDouble)}});assert.deepEqual(saved.shared_input_rebindings,[{id:shared.id,source:sid(newDouble)}]);assert.deepEqual(p._entry.shared_behaviors,[shared]);
 // No candidate: cannot save or silently delete. Cancel keeps draft.
 setup();p._unlinkControl(p._inputGroupKey(old));noCandidate=true;await p._save();assert.match(p._inputBindingReviewMarkup(),/No compatible replacement is linked/);assert.match(p._inputBindingReviewMarkup(),/data-action="input-binding-apply" disabled/);await p._act('input-binding-apply',{});assert.equal(writes.length,0);assert.equal(p._draft.rules.length,1);
 // Stale review cannot modify a changed draft.
 setup();p._unlinkControl(p._inputGroupKey(old));await p._save();p._draft.rules[0].name='Changed';await p._act('input-binding-apply',{});assert.equal(writes.length,0);assert.match(p._error,/Configuration changed/);
 // Source reselection must never substitute single press for an unavailable double.
 const t={type:'input',source:sid(old),gesture:'double_native'};p._draft.sources=[only];p._setPhysicalTrigger(t,[only],false,'source',sid(only));assert.equal(t.source,sid(only));assert.equal(t.gesture,'double_native');
 // Re-link the original input: no review and no changes to the rules.
 setup();p._unlinkControl(p._inputGroupKey(old));p._draft.sources.push(old);await p._save();assert.equal(writes.length,1);assert.deepEqual(writes[0].zone.rules,[local]);assert.deepEqual(writes[0].shared_input_rebindings,[]);
 console.log('Non-destructive unlink, preserved double-click settings and timing, local/shared save review, cancellation, stale review, incompatible gesture and relink passed.');
})().catch(e=>{console.error(e);process.exitCode=1;});
