const fs=require('fs'), assert=require('node:assert/strict'), vm=require('vm');
const source=require('./panel_test_source.cjs')('custom_components/lightlayer/frontend/panel.js');
let prompts=[];
const context={catalogView:()=>({}),entityManagerView:()=>({}),HTMLElement:class{attachShadow(){}},LightLayerLocale:class {},customElements:{get(){return false},define(){}},window:{confirm(s){prompts.push(s);return true}},console};
vm.runInNewContext(source+'\nthis.Cls=LightLayerPanel;',context);
const p=new context.Cls();p._t=(s,vars={})=>s.replace(/\{(\d+)\}/g,(_,k)=>vars[k]??'');p._html=p._t;p._render=()=>{};p.shadowRoot={getElementById:()=>null};
const mqtt=(subtype,device_id='d')=>({kind:'mqtt_device',device_id,subtype}),raw=subtype=>({kind:'z2m_action',topic:'zigbee2mqtt/switch',subtype});
const a=mqtt('toggle_l1'),double=mqtt('double_l1'),triple=mqtt('triple_l1'),hold=mqtt('hold_l1'),release=mqtt('release_l1'),other=mqtt('double_l2'),alias=mqtt('single_l1');
const info={id:'d',sources:[a,double,triple,hold,release,other,alias,mqtt('double_l1','other'),mqtt('mystery_l1')],mqtt_topic:'zigbee2mqtt/switch',converter_device:{action_enum:true,actions:['toggle_l1','double_l1','triple_l1','hold_l1','release_l1','double_l2','mystery_l1']}};
p._devices=[{id:'d',name:'Office relay',mqtt_topic:info.mqtt_topic}];p._entryId='e';p._zoneKey='hall';p._deviceId='d';p._deviceInfo=info;p._mode='zone';p._entryId='e';p._entries=[{id:'e',managed_lights:[{key:'hall',name:'Hall',sources:[a]}],shared_behaviors:[]}];p._sharedRules=[];p._hass={states:{}};p._draft={sources:[],rules:[],recipe_links:[],lights:['light.hall'],relay_outputs:[],name:'Hall'};
const ids=items=>Array.from(items,x=>x.subtype).sort().join(',');
assert.equal(ids(p._knownControlBindings([a],info)), 'double_l1,hold_l1,release_l1,triple_l1');
assert.equal(ids(p._knownControlBindings([raw('toggle_l1')],info)), 'double_l1,hold_l1,release_l1,triple_l1');
assert.equal(p._knownControlBindings([a,other],info).length,0);
const ambiguous={...info,sources:[...info.sources,mqtt('double_click_l1')]};assert.equal(ids(p._knownControlBindings([a],ambiguous)),'hold_l1,release_l1,triple_l1');
p._controlProfiles=[{source:a,bindings:{double},capabilities:{double:'detected'}}];assert.equal(ids(p._knownControlBindings([a],ambiguous)),'double_l1,hold_l1,release_l1,triple_l1');
p._controlProfiles=[];
// One explicit link adds the whole exact control family without other devices / channels.
assert.equal(p._applySwitchRecipe([a],null),true);assert.equal(ids(p._draft.sources),'double_l1,hold_l1,release_l1,toggle_l1,triple_l1');assert.equal(p._inputGroups(p._draft.sources).length,1);
const group=p._physicalInputGroups(p._draft.sources)[0];assert.match(group.title,/Channel 1/);
const gestures=Array.from(p._physicalGestureChoices(group,'toggle',true),x=>x[0]);for(const g of ['toggle','double','triple','long','release'])assert.ok(gestures.includes(g),g);
const trigger={type:'input',source:p._sourceId(a),gesture:'toggle'};p._setPhysicalTrigger(trigger,p._draft.sources,true,'gesture','triple');assert.equal(trigger.source,p._sourceId(triple));
assert.equal(p._knownControlBindings([a],info).length,0);
// One unlink per card, with no unlink per gesture.
p._linkedSwitchReviewMarkup=()=>'';p._switchCapabilitiesMarkup=()=>'';p._recipeLinkMarkup=()=>'';const html=p._linkedControlsMarkup(p._inputGroups(p._draft.sources));assert.equal((html.match(/data-action="remove-control"/g)||[]).length,1);assert.doesNotMatch(html,/data-action="remove-source"/);assert.match(html,/Triple press/);
// HA event entity is one subscription; choice list follows reported types and does not invent hold.
const evt={kind:'event',entity_id:'event.remote'};p._hass.states['event.remote']={attributes:{event_types:['single','double','triple']}};const eg=p._physicalGroup([evt],p._sourceId(evt));assert.equal(p._knownControlBindings([evt],info).length,0);const egs=Array.from(p._physicalGestureChoices(eg,'toggle',true),x=>x[0]);assert.ok(egs.includes('double')&&egs.includes('triple')&&!egs.includes('long')&&!egs.includes('release'));
// Existing transport is retained. For new advertised control, prefer complete raw stream only if needed.
const recipe={id:'r',actions:['toggle_l1','double_l1'],sources:[a,double],gesture:'native'};const partial={...info,sources:[a,double]};p._draft.sources=[];p._entries[0].managed_lights[0].sources=[];assert.equal(p._advertisedSelection(recipe,p._draft,partial).sources[0].kind,'z2m_action');p._entries[0].managed_lights[0].sources=[a];assert.equal(p._advertisedSelection(recipe,p._draft,partial).sources[0].kind,'mqtt_device');p._draft.sources=[a];assert.equal(p._advertisedSelection(recipe,p._draft,partial).sources[0].kind,'mqtt_device');
// Refresh an old single-event link in one step and keep its existing rule.
p._draft.sources=[a,other];p._draft.rules=[{id:'r',name:'Existing',trigger:{type:'input',source:p._sourceId(a),gesture:'toggle'},action:{type:'toggle'}}];p._ws=async(t,d)=>{assert.equal(t,'device_info');assert.equal(d.device_id,'d');return info};
(async()=>{await p._refreshControlEvents(p._inputGroupKey(a));assert.equal(p._draft.sources.length,6);assert.equal(p._draft.rules.length,1);assert.equal(p._draft.rules[0].trigger.source,p._sourceId(a));p._unlinkControl(p._inputGroupKey(a));assert.match(p._missingInputMarkup(),/Existing/);assert.equal(p._draft.sources.length,1);assert.equal(p._sourceId(p._draft.sources[0]),p._sourceId(other));assert.equal(p._draft.rules.length,1);assert.equal(prompts.length,0);console.log('Physical control grouping: link, gesture choice, exact family, alias ambiguity, wildcard HA event, transport, refresh and group unlink passed.');})().catch(e=>{console.error(e);process.exitCode=1;});
