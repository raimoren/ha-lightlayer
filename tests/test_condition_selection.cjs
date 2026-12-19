const fs=require('fs'), assert=require('node:assert/strict'), vm=require('vm');
const source=require('./panel_test_source.cjs')('custom_components/lightlayer/frontend/panel.js');
const context={catalogView:()=>({}),entityManagerView:()=>({}),HTMLElement:class{attachShadow(){}},LightLayerLocale:class {constructor(){this.language='en'}},customElements:{get(){return false},define(){}},console};
vm.runInNewContext(source+'\nthis.Cls=LightLayerPanel;',context);
const p=new context.Cls();p._t=(s,vars={})=>s.replace(/\{(\d+)\}/g,(_,k)=>vars[k]??'');p._html=p._t;
const managed='light.fixture_corridor_light',other='light.fixture_guest_light',pending='light.registry_only',physical='light.hallway_bulb',ordinary='light.standalone',sensor='sensor.temperature',mode='select.home_mode';
p._hass={states:Object.fromEntries([managed,other,pending,physical,ordinary,sensor,mode].map(id=>[id,{state:id===sensor?'19':'on',attributes:{friendly_name:id}}]))};
p._entries=[{id:'e',managed_lights:[{key:'hall',name:'FIXTURE_CORRIDOR_LIGHT',lights:[physical]}],light_entity_ids:{hall:managed},entity_areas:{hall:'area'}},{id:'other',managed_lights:[{key:'bed',name:'FIXTURE_GUEST_LIGHT'}],light_entity_ids:{bed:other}}];
p._entityMeta={[pending]:{platform:'lightlayer'},[mode]:{platform:'lightlayer'},[managed]:{platform:'lightlayer',area_id:'area'}};
p._areas=[{id:'area',name:'HALLWAY'}];p._entryId='e';p._draft={rules:[]};p._sharedRules=[{when:{conditions:[]}}];
function html(c,scope='shared'){return p._ruleConditions({conditions:[c]},scope,0);}
function options(markup,scope='shared'){
 const select=markup.match(new RegExp('<select id="if-'+scope+'-0-0"[^>]*>(.*?)</select>'))?.[1];
 assert.ok(select);
 return [...select.matchAll(/<option value="([^"]*)"/g)].map(x=>x[1]).filter(Boolean);
}
const old={type:'state',entity_id:managed,compare:'is',state:'on'};
const saved=JSON.stringify(old);
let markup=html(old);
assert.match(markup,/value="lightlayer_state" selected/);
assert.match(markup,/LightLayer light to check/);
assert.equal(JSON.stringify(old),saved);
assert.deepEqual(new Set(options(markup)),new Set([managed,other,pending]));
assert.match(markup,/FIXTURE_CORRIDOR_LIGHT · HALLWAY · on/);
assert.match(markup,/data-state-choice="on"/);assert.match(markup,/data-state-choice="off"/);
assert.match(html(old,'local'),/value="lightlayer_state" selected/);
const ext={type:'state',entity_id:physical,compare:'is',state:'on'};
markup=html(ext);
assert.match(markup,/value="state" selected/);
assert.match(markup,/Home Assistant entity state/);
assert.deepEqual(new Set(options(markup)),new Set([ordinary,physical,sensor,mode]));
assert.ok(!options(markup).includes(managed));
assert.match(html({type:'state',entity_id:'light.missing',compare:'is',state:'off'}),/value="light.missing"[^>]*selected/);
assert.match(html({type:'numeric',entity_id:sensor,compare:'above',threshold:20}),/value="numeric" selected/);
assert.deepEqual(options(html({type:'numeric',entity_id:sensor,compare:'above',threshold:20})),[sensor]);
assert.match(html(p._newRuleCondition()),/value="lightlayer_state" selected/);
assert.match(html(p._newRuleCondition('state')),/value="state" selected/);
assert.match(html(p._newRuleCondition('state')),/data-if-key="state" data-state-combo[^>]*value=""[^>]*disabled/);
let nodes=[];
p.shadowRoot={querySelectorAll(q){return q.includes('[data-if-add]')?[]:nodes;}};
p._markSharedDirty=()=>{};p._render=()=>{};
function change(key,value){
 let n={dataset:{ifScope:'shared',ifRule:'0',ifIndex:'0',ifKey:key},value,type:'select',addEventListener(k,f){this.f=f;}};
 nodes=[n];p._bindRuleConditions();n.f();
}
p._sharedRules[0].when.conditions=[{...old}];
change('type','state');let c=p._sharedRules[0].when.conditions[0];
assert.equal(c.type,'state');assert.equal(c.entity_id,'');assert.equal(c.state,'');assert.equal(c.selection,'ha');
assert.match(html(c),/value="state" selected/);
change('entity_id',ordinary);assert.equal(c.entity_id,ordinary);change('state','off');assert.equal(c.state,'off');
change('type','lightlayer_state');c=p._sharedRules[0].when.conditions[0];assert.equal(c.entity_id,'');assert.equal(c.state,'');assert.equal(c.selection,'lightlayer');
assert.match(html(c),/value="lightlayer_state" selected/);
change('entity_id',managed);assert.equal(c.entity_id,managed);
change('state','on');assert.equal(c.state,'on');change('entity_id','');assert.equal(c.state,'');assert.equal(c.selection,'lightlayer');
console.log('Separate LightLayer/HA selectors: saved-state classification, disjoint options, category changes, disabled state fields and local/shared rendering passed.');
