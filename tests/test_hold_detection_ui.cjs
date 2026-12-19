const assert=require('node:assert/strict'),vm=require('node:vm');
const source=require('./panel_test_source.cjs')('custom_components/lightlayer/frontend/panel.js');
const context={catalogView:()=>({}),entityManagerView:()=>({}),HTMLElement:class{attachShadow(){}},LightLayerLocale:class {},customElements:{get(){return false},define(){}},console};
vm.runInNewContext(source+'\nthis.Cls=LightLayerPanel;',context);
const p=new context.Cls();p._t=s=>s;p._html=s=>s;p._render=()=>{};
const src={kind:'mqtt_device',device_id:'d',subtype:'long_press_l1'},release={...src,subtype:'long_release_l1'};
p._hass={states:{'light.a':{state:'on',attributes:{supported_color_modes:['brightness']}}}};p._devices=[{id:'d',name:'Switch'}];p._entryId='e';p._entries=[{id:'e',managed_lights:[{key:'a',name:'A',sources:[src],lights:['light.a'],relay_outputs:[]}]}];p._entityMeta={};p._areas=[];
const r={id:'r',name:'Long press',enabled:true,trigger:{type:'input',source:p._sourceId(src),gesture:'long'},action:{type:'brightness_step',step_pct:5,direction:'alternate'},when:{}};
p._draft={sources:[src],rules:[r],lights:['light.a'],relay_outputs:[],behaviors:[]};p._mode='zone';p._deviceId='d';
p._deviceInfo={id:'d',sources:[src,release]};p._rememberSwitchProfile=()=>{};p._stopPolling=()=>{};p._inputLearningCurrent=()=>false;
const old={source:src,smart_hold:false,capabilities:{hold:'detected',release:'detected'}};
p._controlProfiles=[old];
assert.equal(p._smartHoldProfile(r.trigger),null);
assert.match(p._smartHoldHint(src),/not verified as one hold/);
const verified={...old,smart_hold:true,hold_source:src,release_source:release,bindings:{hold:src,release}};
p._ws=async()=>({result:'capabilities',sources:[],saved:true,control_profile:verified});
(async()=>{
 await p._finishLearn();
 assert.equal(p._draft.sources.length,2);
 assert.equal(p._draft.sources[1].subtype,'long_release_l1');
 assert.equal(p._dirty,true);
 assert.equal(r.action.type,'brightness_step');
 assert.equal(p._smartHoldProfile(r.trigger),verified);
 assert.equal(p._inputActionTitle(release),'Release');
 assert(p._configureSmartHold(r));
 assert.equal(r.action.release_source,p._sourceId(release));
 assert.equal(r.id,'r');
 // A more recent invalid test supersedes a stale positive alias.
 p._controlProfiles=[verified,old];
 assert.equal(p._smartHoldProfile(r.trigger),null);
 // Other channel cannot enable it.
 const other={...src,subtype:'long_press_l2'};
 const otherRelease={...release,subtype:'long_release_l2'};
 p._controlProfiles=[{...verified,source:other,hold_source:other,release_source:otherRelease,bindings:{hold:other,release:otherRelease}}];
 assert.equal(p._smartHoldProfile(r.trigger),null);
 console.log('Verified pair is linked to the saved draft; stale results, channel isolation, and disabled explanations passed.');
})().catch(err=>{console.error(err);process.exitCode=1;});
