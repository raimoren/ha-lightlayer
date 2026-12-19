const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const base=path.join(__dirname,'../custom_components/lightlayer/frontend');let Panel;
const root={innerHTML:'',querySelector(){return null},querySelectorAll(){return []},getElementById(){return null}};
const context={HTMLElement:class{attachShadow(){this.shadowRoot=root;this.isConnected=true;}},customElements:{get(){return null},define(_name,cls){Panel=cls;}},window:{confirm:()=>true},setTimeout,clearTimeout};
vm.runInNewContext(fs.readFileSync(base+'/i18n.js','utf8').replace('export class','class')+'\n'+fs.readFileSync(base+'/panel-styles.js','utf8').replace('export const','const')+'\n'+fs.readFileSync(base+'/switch-catalog-view.js','utf8').replace('export function','function')+'\n'+require('./panel_test_source.cjs')(base+'/panel.js'),context);
(async()=>{
 const p=new Panel();p._render=()=>{};p._entryId='e';p._mode='zone';p._zoneKey='current';p._dirty=true;p._draft={name:'Current draft',sources:[]};
 const calls=[];const preview={revision:'r',plan_hash:'h',candidates:[
 {key:'a',name:'A',devices:['Relay A'],status:'update',added:['double_click'],input_updates:1,rules:[{name:'60 s fade',from:'double_auto',to:'double_native',enabled:true}]},
 {key:'b',name:'B',devices:['Relay B'],status:'unchanged',added:[],input_updates:0,rules:[]},
 {key:'c',name:'C',devices:['Relay C'],status:'update',added:['double_click'],input_updates:1,rules:[]}
 ]};
 p._ws=async(name,args)=>{calls.push([name,JSON.parse(JSON.stringify(args))]);return name==='recipe_updates_preview'?preview:{changed:1};};
 p._load=async(preserve)=>{assert(preserve);};
 await p._checkRecipeUpdates('preset');
 assert.equal(calls[0][1].exclude_light_key,'current');
 assert.deepEqual(Array.from(p._recipeUpdateReview.selected),['a','c']);
 assert.match(p._recipeUpdatesMarkup(),/60 s fade: Double tap \(automatic\) → Double tap \(device event\)/);
 assert.doesNotMatch(p._recipeUpdatesMarkup(),/data-recipe-update-key="b"/);
 assert.match(p._recipeUpdatesMarkup(),/<details[^>]*id="already-current-switch-lights"><summary>Already up to date \(1\)<\/summary>/);
 p._recipeUpdateReview.selected.delete('c');
 context.window.confirm=()=>false;
 await p._applyRecipeUpdates();assert.equal(calls.length,1);
 context.window.confirm=()=>true;
 await p._applyRecipeUpdates();assert.deepEqual(calls.at(-1),['recipe_updates_apply',{entry_id:'e',preset_id:'preset',exclude_light_key:'current',revision:'r',plan_hash:'h',light_keys:['a']}]);
 assert(p._dirty);assert.equal(p._draft.name,'Current draft');assert.equal(p._recipeUpdateReview,null);
 p._hass={};p._mode='dashboard';
 const offer={id:'community',device:{manufacturer:'SONOFF',model:'ZBMINIR2',firmware:'1.1.1'},kind:'mqtt_device',actions:['toggle','double_click'],origin:'community',gesture:'native',update_count:2,needs_event_count:0};
 p._ws=async(name,args)=>{calls.push([name,args]);if(name==='recipe_updates_available')return {offers:[offer],alternatives:[],update_count:2,needs_event_count:0,community_available:true};throw Error(name)};
 await p._refreshRecipeAvailability();
 assert.match(p._availableRecipeMarkup(),/2 light\(s\) can be updated/);
 assert.match(p._availableRecipeMarkup(),/data-global="switch-library"/);
 assert.match(p._availableRecipeMarkup(true),/Community recipe/);
 p._entryId='another';assert.equal(p._availableRecipeMarkup(),'');p._entryId='e';
 p._mode='switch-library';p._dirty=false;
 p._ws=async(name,args)=>{calls.push([name,JSON.parse(JSON.stringify(args))]);return name==='recipe_updates_preview'?{...preview,candidates:[preview.candidates[0],{...preview.candidates[2],firmware_exceptions:[{device:'Relay C',actual:'1.2.0',expected:'1.1.1'}]}]}:{changed:1};};
 await p._checkRecipeUpdates('community',true,true);
 assert.equal(calls.at(-1)[1].allow_firmware_mismatch,true);
 assert.deepEqual(Array.from(p._recipeUpdateReview.selected),['a']);
 assert.match(p._recipeUpdatesMarkup(),/Device firmware: 1.2.0 · Recipe firmware: 1.1.1/);
 p._recipeUpdateReview.selected.delete('a');p._recipeUpdateReview.selected.add('c');
 let warning='';context.window.confirm=(s)=>{warning=s;return true};
 await p._applyRecipeUpdates();
 assert.match(warning,/different firmware/);
 assert.equal(calls.at(-1)[1].allow_firmware_mismatch,true);
 assert.deepEqual(calls.at(-1)[1].light_keys,['c']);
 p._recipeAvailabilityResult={entryId:'e',offers:[],alternatives:[],update_count:0,needs_event_count:0};assert.equal(p._availableRecipeMarkup(),'');
 console.log('Recipe rollout preview, no-change rows, selected apply confirmation and draft preservation passed.');
})().catch(err=>{console.error(err);process.exitCode=1;});

// Verified recipes remember a revision, but unverified converter declarations do not.
{
 const p=new Panel();p._mode='zone';p._draft={sources:[],rules:[]};p._render=()=>{};p._closeSwitchDiscovery=()=>{};
 const src={kind:'mqtt_device',device_id:'d',subtype:'toggle'},ref={id:'a'.repeat(20),revision:'b'.repeat(64)};
 const preset={kind:'mqtt_device',origin:'learned',gesture:'single',device:{firmware:'1.1.1'},window_ms:650,gap_ms:50};
 context.window.confirm=()=>true;
 assert(p._applySwitchRecipe([src],preset,ref));
 assert.equal(p._draft.recipe_links[0].policy,'review');
 assert.equal(p._draft.recipe_links[0].revision,ref.revision);
 const group=p._inputGroups(p._draft.sources)[0];
 assert.match(p._recipeLinkMarkup(group),/Ask before updating/);
 p._draft.sources[0].preferred_double='software';
 assert.match(p._recipeLinkMarkup(group),/Locally modified/);
 p._applySwitchRecipe([src],{...preset,origin:'manual'});
 assert.equal(p._draft.recipe_links.length,0);
 assert.match(p._converterAlias({vendor:'IKEA',model:'E2489'}),/BILRESA/);
 assert.equal(p._converterFilterMatch({vendor:'IKEA',model:'E2490'},'remotes'),true);
 assert.equal(p._converterFilterMatch({vendor:'SONOFF',model:'ZBMINIR2'},'remotes'),false);
}
