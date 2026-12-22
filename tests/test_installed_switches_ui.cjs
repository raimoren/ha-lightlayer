const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const base=path.join(__dirname,'../custom_components/lightlayer/frontend');let Panel;
const root={innerHTML:'',querySelector(){return null},querySelectorAll(){return []},getElementById(){return null}};
const context={HTMLElement:class{attachShadow(){this.shadowRoot=root;this.isConnected=true;}},customElements:{get(){return null},define(_name,cls){Panel=cls;}},window:{confirm:()=>true},setTimeout,clearTimeout};
vm.runInNewContext(fs.readFileSync(base+'/i18n.js','utf8').replace('export class','class')+'\n'+fs.readFileSync(base+'/panel-styles.js','utf8').replace('export const','const')+'\n'+fs.readFileSync(base+'/switch-catalog-view.js','utf8').replace('export function','function')+'\n'+require('./panel_test_source.cjs')(base+'/panel.js'),context);
(async()=>{
 const p=new Panel();p._render=()=>{};p._entryId='e';p._mode='switch-library';
 const single={kind:'mqtt_device',device_id:'d',subtype:'toggle'},double={...single,subtype:'double_click'};
 const recipe={id:'a',sources:[single,double],actions:['toggle','double_click'],gesture:'native'};
 const info={id:'d',name:'Hall relay',model:'ZBMINIR2',manufacturer:'SONOFF',fingerprint:{integrations:['mqtt'],firmware:'1.1.1'},sources:[single,double],relays:['switch.relay'],relay_settings:[{property:'detach_relay_mode',actual:'true',expected:['true'],status:'same',can_apply:true}],advertised_recipes:[recipe],presets:[]};
 const mystery={kind:'event',entity_id:'event.mystery',event_type:'single'};
 const unknown={id:'u',name:'Mystery button',sources:[mystery]};
 const zones=[{key:'hall',name:'Hall',sources:[single,double],rules:[]},{key:'bed',name:'Bedroom',sources:[single],rules:[],double_press_window_ms:725,double_press_debounce_ms:55},{key:'unknown',name:'Unknown light',sources:[mystery],rules:[]}];
 p._entries=[{id:'e',revision:'rev',managed_lights:zones}];
 const unused={...info,id:'unused',name:'Unused plug',sources:[],relays:[]};
 p._library={installed_switches:{devices:[info,unknown,unused]},presets:[]};
 assert.equal(p._installedDevices().length,2);
 assert.equal(p._inventoryMappings(info).map(x=>x.status).join(','),'same,update');
 assert.equal(p._inventoryMappingStatus(info,p._inventoryMappings(info)),'update');
 assert.equal(p._inventoryHardware(info),'same');
 assert.equal(p._inventoryHardware({...info,relay_settings:[{status:'different'}]}),'update');
 const hardwareDiff={...info,relay_settings:[{property:'detach_relay_mode',actual:'false',expected:['true'],status:'different',can_apply:true}]};
 const hwDecision=p._inventoryHardwareIdentity(hardwareDiff,'detach_relay_mode','false',['true']);
 p._library.inventory_declined={[hwDecision.key]:hwDecision.signature};
 assert.equal(p._inventoryHardware(hardwareDiff),'kept');
 assert.equal(p._inventoryHardware({...hardwareDiff,fingerprint:{...hardwareDiff.fingerprint,firmware:'changed'}}),'update');
 p._library.inventory_declined={};
 assert.equal(p._inventoryMappingStatus(unknown,p._inventoryMappings(unknown)),'unknown');
 let markup=p._switchLibraryView();
 assert.match(markup,/Hall relay/);assert.match(markup,/Bedroom/);assert.doesNotMatch(markup,/Unused plug/);assert.doesNotMatch(markup,/Used by lights/);assert.match(markup,/>Review<\/button>/);assert.match(markup,/class="inventory-menu"/);assert.doesNotMatch(markup,/class="catalog-link"/);
 assert.match(markup,/Inspect &amp; learn|Inspect & learn/);assert.match(markup,/Unknown mapping/);
 assert.doesNotMatch(markup,/data-action="learn-guided"/);
 p._inventoryFilter='unknown';markup=p._installedSwitchesMarkup();assert.match(markup,/Mystery button/);assert.doesNotMatch(markup,/Hall relay/);
 p._library={...p._library,installed_switches:{scope:'lightlayer',devices:[info,unknown]}};
 assert.equal(p._installedDevices().length,2);
 p._inventoryFilter='all';p._deviceId='d';p._deviceInfo=info;p._switchLibraryTab='learn';
 markup=p._deviceMappingReviewMarkup(info);
 assert.match(markup,/data-zone-key="bed"/);assert.match(markup,/Add input: double_click/);assert.doesNotMatch(markup,/data-action="apply-inventory-mapping" data-zone-key="hall"/);assert.match(markup,/Converter mapping · no recipe linked/);
 // The review applies directly with the saved configuration revision, rather
 // than abandoning the user in an unsaved draft.
 p._scan=async()=>{p._deviceInfo=info;return true};
 p._load=async()=>{};p._loadSwitchLibrary=async()=>{};
 let saves=[],decisions={};
 p._ws=async(method,args)=>{
   if(method==='save_zone'){saves.push(args);return {saved:true,light_key:args.light_key}}
   if(method==='inventory_review_decision'){if(args.decision==='decline')decisions[args.key]=args.signature;else delete decisions[args.key];return {declined:{...decisions}};}
   throw Error('Unexpected write '+method);
 };
 const dataset={zoneKey:'bed',group:p._inputGroupKey(single),recipeId:'a',mappingType:'advertised'};
 assert.match(markup,/Current mapping/);assert.match(markup,/Library mapping/);assert.match(markup,/Apply changes/);assert.match(markup,/Keep current/);
 await p._act('decline-inventory-mapping',{dataset});
 assert.equal(saves.length,0);
 assert.equal(p._inventoryMappingStatus(info,p._inventoryMappings(info)),'kept');
 assert.match(p._deviceMappingReviewMarkup(info),/Declined proposals/);
 assert.doesNotMatch(p._deviceMappingReviewMarkup(info),/data-action="apply-inventory-mapping"/);
 // A changed device fingerprint reopens the exact proposal; unrelated labels do not.
 const upgraded={...info,fingerprint:{...info.fingerprint,firmware:'1.1.2'}};
 assert.equal(p._inventoryMappingStatus(upgraded,p._inventoryMappings(upgraded)),'update');
 assert.equal(p._inventoryMappingStatus({...info,name:'Renamed'},p._inventoryMappings(info)),'kept');
 await p._act('reopen-inventory-mapping',{dataset});
 assert.equal(p._inventoryMappingStatus(info,p._inventoryMappings(info)),'update');
 await p._act('apply-inventory-mapping',{dataset});
 assert.equal(saves.length,1);assert.equal(saves[0].revision,'rev');assert.equal(saves[0].light_key,'bed');
 assert.equal(saves[0].zone.sources.length,2);assert.equal(p._mode,'switch-library');
 assert.equal(saves[0].zone.double_press_window_ms,725);assert.equal(saves[0].zone.double_press_debounce_ms,55);
 assert.equal(zones[1].sources.length,1);assert.equal(zones[0].sources.length,2);
 // A different physical input mode is explicitly reviewable, not a dead end.
 zones[1].sources=[{...single,preferred_double:'software'}];
 zones[1].rules=[{id:'r',name:'Fade',enabled:true,trigger:{type:'input',source:p._sourceId(single),gesture:'double_software'},action:{type:'slow_off',duration_seconds:300}}];
 const conflict=p._inventoryMappings(info).find(r=>r.zone.key==='bed');
 assert.equal(conflict.status,'review');
 const plan=p._inventoryPlan(info,conflict);
 assert.equal(plan.zone.sources[0].preferred_double,'native');assert.equal(plan.rules[0].from,'double_software');assert.equal(plan.rules[0].to,'double_native');assert.equal(plan.zone.rules[0].action.duration_seconds,300);
 assert.match(p._deviceMappingReviewMarkup(info),/Fade: double_software → double_native/);
 // Refuse stale proposals when the device changes during the scan.
 p._scan=async()=>{p._deviceInfo=upgraded;return true};
 await p._act('apply-inventory-mapping',{dataset});assert.equal(saves.length,1);assert.match(p._error,/changed/);
 p._deviceInfo=info;p._scan=async()=>{p._deviceInfo=info;return true};
 // A relay output on a separate light is not a missing input if the
 // same exact physical channel is already mapped to another light.
 const aq1={kind:'mqtt_device',device_id:'aq',subtype:'single_l1'},aq2={...aq1,subtype:'single_l2'};
 const aq={id:'aq',converter_device:{vendor:'Aqara',model:'LLKZMK12LM'},sources:[aq1,aq2],relays:['switch.aq_l1','switch.aq_l2'],entity_markers:{'switch.aq_l1':'l1','switch.aq_l2':'l2'},channel_count:2,advertised_recipes:[{id:'l1',gesture:'single',actions:['single_l1'],sources:[aq1]},{id:'l2',gesture:'single',actions:['single_l2'],sources:[aq2]}]};
 zones.push({key:'dining',name:'Dining',sources:[aq1]},{key:'tv',name:'TV',sources:[aq2]},{key:'ceiling',name:'Ceiling',sources:[],relay_outputs:['switch.aq_l1']});
 const aqRows=p._inventoryMappings(aq);
 assert.equal(aqRows.map(r=>r.status).join(','),'same,same,output');
 assert.equal(p._inventoryMappingStatus(aq,aqRows),'same');
 // A learned mapping uses its exact preset ID and can update in-place.
 const learned={...info,presets:[{id:'learned-id',preset:{origin:'learned',gesture:'native',kind:'mqtt_device',window_ms:650,gap_ms:50},sources:[single,double]}]};
 p._deviceInfo=learned;p._scan=async()=>{p._deviceInfo=learned;return true};
 await p._act('apply-inventory-mapping',{dataset:{...dataset,recipeId:'learned-id',mappingType:'preset'}});
 assert.equal(saves.length,2);assert.equal(saves[1].zone.sources.length,2);
 // Actual installed-converter response when HA has only discovered the ordinary toggle.
 const q=new Panel();q._render=()=>{};q._entryId='e';q._mode='switch-library';q._switchLibraryTab='learn';q._deviceId='d';q._inventoryReviewDevice='d';
 const toggleRaw={kind:'z2m_action',topic:'zigbee2mqtt/hall',subtype:'toggle'},doubleRaw={...toggleRaw,subtype:'double_click'};
 const rawRecipe={id:'raw-recipe',gesture:'native',actions:['toggle','double_click'],sources:[toggleRaw,doubleRaw]};
 const partial={...info,sources:[single],mqtt_topic:toggleRaw.topic,channel_count:3,converter_device:{vendor:'SONOFF',model:'ZBMINIR2',action_enum:true,actions:['toggle','double_click','long_press','switch_on','switch_off']},advertised_recipes:[rawRecipe]};
 const original={key:'hall',name:'Hall',sources:[{...single,expose_gestures:true,gesture_mode:'software'}],relay_outputs:['switch.relay'],rules:[{id:'fade',name:'Fade',enabled:true,trigger:{type:'input',source:q._sourceId(single),gesture:'double_auto'},action:{type:'slow_off',duration_seconds:300}}]};
 q._entries=[{id:'e',revision:'rev2',managed_lights:[original]}];q._library={installed_switches:{scope:'lightlayer',devices:[partial]}};q._deviceInfo=partial;
 const result=q._inventoryMappings(partial)[0];
 assert.equal(result.candidate?.r.id,'raw-recipe');assert.equal(result.status,'update');
 const migration=q._inventoryPlan(partial,result);assert(migration);
 assert.ok(migration.zone.sources.every(s=>s.expose_gestures&&s.gesture_mode==='software'));
 assert.deepEqual(Array.from(migration.zone.sources,s=>s.kind),'z2m_action,z2m_action'.split(','));
 assert.equal(migration.zone.rules[0].trigger.source,q._sourceId(toggleRaw));assert.equal(migration.zone.rules[0].trigger.gesture,'double_native');assert.equal(migration.zone.rules[0].action.duration_seconds,300);
 assert.equal(original.sources[0].kind,'mqtt_device');
 assert.match(q._deviceMappingReviewMarkup(partial),/Apply changes/);assert.match(q._deviceMappingReviewMarkup(partial),/Zigbee2MQTT action/);
 // Shared rule references cannot be silently changed by a light-only save.
 q._entry.shared_behaviors=[{id:'shared',trigger:{type:'input',source:q._sourceId(single),gesture:'toggle'}}];
 assert.equal(q._inventoryPlan(partial,q._inventoryMappings(partial)[0]),null);
 assert.doesNotMatch(q._deviceMappingReviewMarkup(partial),/data-action="apply-inventory-mapping"/);
 q._entry.shared_behaviors=[];
 // Never migrate a custom additional action or an ambiguous/mixed input set.
 original.sources=[single,{...single,subtype:'long_press'}];assert.equal(q._inventoryPlan(partial,q._inventoryMappings(partial)[0]),null);
 original.sources=[single,toggleRaw];assert(q._inventoryMappings(partial).every(r=>!q._inventoryPlan(partial,r)));
 original.sources=[single];
 const mismatched={...partial,mqtt_topic:'zigbee2mqtt/another'};assert.equal(q._inventoryPlan(mismatched,q._inventoryMappings(mismatched)[0]),null);
 let actualSave;q._scan=async()=>{q._deviceInfo=partial;return true};
 q._loadSwitchLibrary=async()=>{};q._load=async()=>{if(actualSave)q._entry.managed_lights=[actualSave.zone];};
 q._ws=async(method,args)=>{assert.equal(method,'save_zone');actualSave=args;return {saved:true};};
 await q._act('apply-inventory-mapping',{dataset:{zoneKey:'hall',group:q._inputGroupKey(single),recipeId:'raw-recipe',mappingType:'advertised'}});
 assert.equal(actualSave.revision,'rev2');assert.equal(actualSave.light_key,'hall');assert.equal(q._switchLibraryTab,'installed');assert.equal(q._mode,'switch-library');
 console.log('Installed switch inventory and mapping review tests passed');
})().catch(err=>{console.error(err);process.exitCode=1});
