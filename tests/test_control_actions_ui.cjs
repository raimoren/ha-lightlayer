// Exercise the real panel bindings, including changed action types and revisioned saves.
const assert=require('node:assert/strict');
const vm=require('node:vm');
const context={
  HTMLElement:class{attachShadow(){}},LightLayerLocale:class{},customElements:{get(){},define(){}},
  setInterval:()=>1,clearInterval(){},catalogView:()=>({}),window:{confirm:()=>true},console
};
vm.runInNewContext(require('./panel_test_source.cjs')()+'\nthis.Panel=LightLayerPanel;',context);
const p=new context.Panel();
p._t=(s,vars={})=>s.replace(/\{(\d+)\}/g,(_,k)=>vars[k]??'');
p._html=p._t;
p._hass={states:{'automation.office':{state:'on'},'script.office':{state:'off'}}};
const entry={id:'controller',title:'Hallway',revision:'abc',managed_lights:[{key:'living',name:'Room',lights:['light.room']}],standalone_controls:[]};
p._entries=[entry];p._entryId=entry.id;
p._defaults={double_press_window_ms:650,double_press_debounce_ms:50,entity_behavior:'toggle'};
p._render=()=>{};
p._refreshRecipeAvailability=()=>{};
p._controlProfiles=[];
const requests=[];
p._ws=async(method,data)=>{
  requests.push({method,data});
  if(method==='learn_start')return {inputs_muted:true};
  if(method==='learn_finish')return {result:'verified',sources:[mqtt('toggle_l1')]};
  if(method==='save_zone'){
    entry.standalone_controls=[{...data.zone,key:'button'}];
    return {light_key:'button'};
  }
  if(method==='delete_zone')entry.standalone_controls=[];
  if(method==='panel_data')return {entries:[entry],defaults:p._defaults};
  if(method==='import_preview')return {lights:[],existing_keys:['living'],revision:entry.revision};
  if(method==='import_backup')return {created:0,updated:0,total:1};
  return {};
};
const fields={};
p.shadowRoot={
  getElementById:()=>null,querySelector:()=>null,querySelectorAll:s=>fields[s]||[],addEventListener(){}
};
function change(selector,dataset,value,type='select-one'){
  let listener;
  fields[selector]=[{dataset,type,value,checked:value===true,addEventListener(event,fn){if(event==='change')listener=fn;}}];
  p._bind();
  delete fields[selector];
  assert.ok(listener,selector);listener();
}
const setRule=(path,value,type)=>change('[data-behavior-path]',{behaviorScope:'rules',behaviorIndex:'0',behaviorPath:path},value,type);
const extra=(action,index,direction)=>p._act(action,{dataset:{index:0,extra:index,direction}});
const mqtt=subtype=>({kind:'mqtt_device',device_id:'d',subtype});
(async()=>{
  await p._act('edit-standalone',{dataset:{}});
  assert.equal(p._draft.standalone,true);
  assert.equal(p._draft.default_when_enabled,false);
  assert.match(p._zoneEditor(),/data-action="save-zone"/);
  assert.doesNotMatch(p._zoneEditor(),/data-action="add-light"|id="lightlayer-outputs"/);
  await p._save();
  assert.match(p._error,/name/);
  change('[data-field]',{field:'name'},'Office');
  p._deviceId='d';p._deviceInfo={id:'d',sources:[mqtt('toggle_l1')]};
  await p._act('open-input-learning');
  assert.match(p._inputLearningDialogMarkup(),/learn the mapping/);
  await p._act('select-input-learning',{dataset:{kind:'basic'}});
  await p._act('start-input-learning');
  assert.equal(p._learning,true);
  await p._act('learn-stop');
  assert.equal(p._learning,false);
  assert.equal(p._error,'');
  const sources=p._draft.sources;
  assert.equal(sources[0].subtype,'toggle_l1');
  assert.equal(p._draft.rules.length,0);
  sources.push(mqtt('double_l1'),mqtt('toggle_l2'));
  const key=p._inputGroupKey(sources[0]);
  change('[data-expose-gestures]',{exposeGestures:key},true,'checkbox');
  assert.equal(sources[0].gesture_mode,'auto');
  change('[data-gesture-mode]',{gestureMode:key},'software');
  assert.ok(sources.slice(0,2).every(s=>s.expose_gestures&&s.gesture_mode==='software'));
  assert.equal(sources[2].expose_gestures,undefined);
  assert.match(p._zoneEditor(),/double_press/);
  const remote={kind:'event',entity_id:'event.remote',remote_role:'button_1'};
  p._linkControlBindings([mqtt('hold_l1')]);
  assert.equal(sources.at(-1).gesture_mode,'software');
  assert.equal(p._linkRemote(remote),true);
  assert.equal(p._draft.rules.length,0);
  p._setGestureExposure(p._inputGroupKey(remote),true,'software');
  assert.equal(sources.at(-1).gesture_mode,'native');
  assert.match(p._gestureExposure(p._inputGroups([sources.at(-1)])[0]),/data-gesture-mode=[^>]+disabled/);
  await p._act('assign-input-behavior',{dataset:{index:0,gesture:'toggle'}});
  const rule=p._draft.rules[0];
  assert.equal(rule.action.type,'automation');
  assert.equal(rule.action.skip_condition,false);
  assert.doesNotMatch(p._behaviorEditor(),/data-behavior-path="trigger.type"|data-behavior-path="when.period"|value="activate_behavior"|value="relay_on"|value="scene"/);
  setRule('action.automation_entity','automation.office');
  setRule('enabled',true,'checkbox');
  await extra('add-extra');
  setRule('extra_actions.0.type','script');
  setRule('extra_actions.0.script_entity','script.office');
  setRule('execution_mode','sequential');
  assert.equal(rule.extra_actions[0].script_entity,'script.office');
  assert.equal(rule.extra_actions[0].skip_condition,undefined);
  assert.equal(p._assignedAction(rule),'Trigger automation → Run script');
  assert.match(p._behaviorEditor(),/extra_actions\.0\.script_entity/);
  assert.match(p._behaviorEditor(),/class="behavior-description" title="[^"]*Trigger automation → Run script"/);
  requests.length=0;
  await p._save();
  assert.equal(p._error,'');
  assert.equal(requests[0].method,'save_zone');
  assert.equal(requests[0].data.standalone,true);
  assert.equal(requests[0].data.revision,'abc');
  assert.equal(requests[0].data.zone.lights.length,0);
  assert.equal(p._zoneKey,'button');
  assert.equal(p._draft.standalone,true);
  assert.equal(p._zones.length,1);
  assert.match(p._standalonePage(),/Office/);
  await p._act('edit-standalone',{dataset:{key:'button'}});
  change('[data-field]',{field:'name'},'Office B');
  change('[data-field]',{field:'management_enabled'},false,'checkbox');
  await p._save();
  assert.equal(entry.standalone_controls[0].name,'Office B');
  assert.equal(entry.standalone_controls[0].management_enabled,false);
  const backup={schema_version:4,name:'Office',managed_lights:[],standalone_controls:entry.standalone_controls};
  await p._delete();
  assert.equal(requests.find(x=>x.method==='delete_zone').data.standalone,true);
  assert.equal(p._mode,'standalone');
  assert.equal(entry.standalone_controls.length,0);
  await p._importBackup({files:[{size:1024,text:async()=>JSON.stringify(backup)}],dataset:{importController:entry.id}});
  assert.equal(p._error,'');
  assert.match(p._importDialogMarkup(),/data-import-option="standalone_controls"/);
  await p._applyImportPreview();
  assert.ok(!requests.some(r=>r.method==='import_backup'));
  p._importPreview.options.standalone_controls=true;
  await p._applyImportPreview();
  const restore=requests.find(x=>x.method==='import_backup').data;
  assert.equal(restore.restore_standalone,true);
  assert.equal(restore.backup.standalone_controls[0].key,'button');
  assert.equal(restore.backup.managed_lights.length,0);

  p._chooseZone('living');
  p._draft.sources=[mqtt('toggle_l1')];
  p._newBehavior('when');
  const lightRule=p._draft.rules[0];
  assert.equal(lightRule.action.type,'on');
  p._newBehavior('motion');p._newBehavior('wake_up');p._newBehavior('while');
  const editor=p._behaviorEditor();
  for(const [index,priority] of [20,50,80].entries()){
    assert.match(editor,new RegExp(`data-behavior-index="${index}" data-behavior-path="priority" type="number" value="${priority}"`));
  }
  assert.match(p._zoneEditor(),/data-field="expose_runtime"/);
  await extra('add-extra');await extra('add-extra');
  setRule('extra_actions.0.automation_entity','automation.office');
  setRule('extra_actions.1.type','script');
  setRule('extra_actions.1.script_entity','script.office');
  await extra('move-extra',1,-1);
  assert.equal(lightRule.extra_actions[0].type,'script');
  assert.equal(lightRule.action.type,'on');
  assert.equal(lightRule.execution_mode,'parallel');
  assert.ok(!p._localActionChoices(lightRule,lightRule.extra_actions[0],[]).some(([kind])=>kind==='apply_scheme'));
  await extra('remove-extra',0);await extra('remove-extra',0);
  assert.equal(lightRule.extra_actions,undefined);
  assert.equal(lightRule.execution_mode,undefined);
  Object.assign(p._draft.behaviors[1],{enabled:true,id:'alarm'});
  p._sharedProfiles=[{id:'home',name:'Home'}];
  for(const [kind,id] of [['apply_scheme','home'],['activate_behavior','alarm'],['cancel_behavior','__timed_off__'],['set_home_mode','guest']]){
    setRule('action.type',kind);
    assert.ok(p._behaviorEditor().includes(`value="${id}"`),kind);
  }
  for(let n=0;n<10;n++)await extra('add-extra');
  assert.equal(lightRule.extra_actions.length,8);
  console.log('Standalone controls, backup opt-in, grouped gestures, priorities and local action bindings passed.');
})().catch(err=>{console.error(err.stack);process.exitCode=1;});
