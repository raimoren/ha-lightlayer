const fs=require('fs'),assert=require('node:assert/strict'),vm=require('vm');
const source=require('./panel_test_source.cjs')('custom_components/lightlayer/frontend/panel.js');
let confirms=[];
const context={catalogView:()=>({}),entityManagerView:()=>({}),HTMLElement:class{attachShadow(){}},LightLayerLocale:class {},customElements:{get(){return false},define(){}},window:{confirm(s){confirms.push(s);return true}},console,setInterval,clearInterval};
vm.runInNewContext(source+'\nthis.Cls=LightLayerPanel;',context);
const p=new context.Cls();p._t=(s,vars={})=>s.replace(/\{(\d+)\}/g,(_,k)=>vars[k]??'');p._html=p._t;p._render=()=>{};p.shadowRoot={getElementById:()=>null};
const a={kind:'mqtt_device',device_id:'d',subtype:'toggle'},b={...a,subtype:'double_click'},l2={...a,subtype:'toggle_l2'};
const preset={origin:'learned',gesture:'native',kind:'mqtt_device',device:{firmware:'1.1.1'},window_ms:650,gap_ms:50};
const learned={id:'known',preset,sources:[a,b]};
const advertised={id:'advertised',actions:['toggle','double_click'],sources:[a,b],gesture:'native'};
const info={id:'d',name:'Bathroom relay',sources:[a,b],mqtt_topic:'zigbee2mqtt/bathroom',converter_device:{action_enum:true,actions:['toggle','double_click']},presets:[learned],advertised_recipes:[advertised],settings:{external_trigger_mode:'pulse'},relays:[]};
p._devices=[{id:'d',name:'Bathroom relay',mqtt_topic:info.mqtt_topic}];p._entryId='e';p._zoneKey='bathroom';p._deviceId='d';p._deviceInfo=info;p._mode='zone';p._entries=[{id:'e',managed_lights:[],shared_behaviors:[]}];p._hass={states:{}};p._draft={sources:[],rules:[],recipe_links:[],lights:['light.bathroom'],relay_outputs:[],name:'Bathroom'};
p._checkRecipeUpdates=async()=>{};
let calls=[];let finishResult={result:'verified',sources:[a,b],preset,preset_id:'known'};
p._ws=async(t,d)=>{calls.push(t);switch(t){case 'device_info':return p._testInfo||info;case 'learn_start':assert.equal(d.guided,true);return {inputs_muted:true};case 'learn_phase':return {phase:'double'};case 'learn_finish':return finishResult;case 'learn_cancel':return {};default:throw Error(t)}};
assert.equal(p._setupSelection().id,'preset:known');
let html=p._deviceSetupMarkup();assert.equal((html.match(/data-action="link-setup-choice"/g)||[]).length,1);assert.doesNotMatch(html,/data-action="use-(switch-preset|advertised-recipe)"/);assert.match(html,/Recommended/);assert.match(html,/Locally verified mapping/);assert.match(html,/Converter mapping — not tested/);assert.match(html,/Device information and diagnostics/);assert.doesNotMatch(html,/Capture input events/);
p._setupChoice={draft:p._draft,device:'d',id:'advertised:advertised'};assert.equal(p._setupSelection().type,'advertised');p._setupChoice=null;
p._deviceInfo={...info,advertised_recipes:[advertised,{id:'second',sources:[l2],actions:['toggle_l2'],gesture:'single'}]};assert.equal(p._setupSelection(),null);assert.match(p._setupMappingMarkup(),/data-choice-id="" disabled/);
p._deviceInfo={...info,presets:[learned,{...learned,id:'other'}]};assert.equal(p._setupSelection(),null);
p._deviceInfo={...info,presets:[]};assert.equal(p._setupSelection().id,'advertised:advertised');
p._deviceInfo=info;p._draft.sources=[a];assert.equal(p._setupSelection(),null);assert.match(p._setupMappingMarkup(),/already linked/);
p._draft.sources=[];p._draft.rules=[{id:'keep',name:'Keep existing rule'}];
(async()=>{
  await p._act('link-setup-choice',{dataset:{choiceId:'preset:known'}});assert.equal(p._draft.sources.length,2);assert.equal(p._draft.rules.length,1);assert.equal(p._dirty,true);assert.ok(!calls.includes('save_zone'));
  p._draft.sources=[];p._deviceInfo=info;
  // A stale selection must be checked again after fresh inspection.
  p._testInfo={...info,presets:[]};await p._act('link-setup-choice',{dataset:{choiceId:'preset:known'}});assert.equal(p._draft.sources.length,0);assert.match(p._error,/no longer matches/i);p._testInfo=null;p._deviceInfo=info;
  // Learning opens modal but never starts capture until the user clicks Start.
  calls=[];await p._act('open-input-learning',{});assert.ok(p._inputLearningCurrent());assert.match(p._inputLearningDialogMarkup(),/Start test/);assert.equal(calls.length,0);
  await p._act('start-input-learning',{});assert.equal(p._learning,true);assert.equal(p._inputTestMuted,true);assert.match(p._inputLearningDialogMarkup(),/Step 1 of 2/);
  await p._act('learn-next',{});assert.match(p._inputLearningDialogMarkup(),/Step 2 of 2/);
  await p._act('learn-stop',{});assert.equal(p._learning,false);assert.equal(p._draft.sources.length,0);assert.match(p._inputLearningDialogMarkup(),/Mapping ready/);assert.match(p._inputLearningDialogMarkup(),/Link and return/);
  await p._act('use-guided-result',{});assert.equal(p._draft.sources.length,2);assert.equal(p._inputLearningCurrent(),false);assert.equal(p._draft.rules.length,1);assert.ok(!calls.includes('save_zone'));
  // Cancel an active learning session without changing the existing draft.
  p._deviceInfo=info;await p._act('open-input-learning',{});await p._act('start-input-learning',{});await p._act('close-input-learning',{});assert.equal(p._learning,false);assert.equal(p._inputLearningCurrent(),false);assert.ok(calls.includes('learn_cancel'));assert.equal(p._draft.sources.length,2);
  // A learned different ordinary event on the same endpoint cannot create a duplicate mapping.
  p._draft.sources=[a];p._openInputLearning();p._guidedResult={result:'verified',sources:[{...a,subtype:'single'}]};
  assert.doesNotMatch(p._inputLearningDialogMarkup(),/Link and return/);await p._act('use-guided-result',{});assert.equal(p._draft.sources.length,1);
  await p._act('close-input-learning',{});
  // Closing an unstarted or completed popup performs no hardware action.
  p._openInputLearning();let n=calls.length;await p._act('close-input-learning',{});assert.equal(calls.length,n);
  console.log('Unified switch setup, priority, multi-channel ambiguity, already-linked, stale mapping, guided popup, review, link, cancel and conflict passed.');
})().catch(e=>{console.error(e);p._stopPolling();process.exitCode=1;});
