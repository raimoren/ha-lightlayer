const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const base=path.join(__dirname,'../custom_components/lightlayer/frontend');let Panel;
const root={innerHTML:'',querySelector(){return null},querySelectorAll(){return []},getElementById(){return null}};
const context={HTMLElement:class{attachShadow(){this.shadowRoot=root;this.isConnected=true;}},customElements:{get(){return null},define(_name,cls){Panel=cls;}},window:{confirm:()=>true},setTimeout,clearTimeout};
vm.runInNewContext(fs.readFileSync(base+'/i18n.js','utf8').replace('export class','class')+'\n'+fs.readFileSync(base+'/panel-styles.js','utf8').replace('export const','const')+'\n'+fs.readFileSync(base+'/switch-catalog-view.js','utf8').replace('export function','function')+'\n'+require('./panel_test_source.cjs')(base+'/panel.js'),context);
(async()=>{
 const p=new Panel();p._render=()=>{};p._entryId='e';p._mode='switch-library';
 const fp={manufacturer:'SONOFF',model:'ZBMINIR2',firmware:'1.1.1',integrations:['mqtt']};
 const local={id:'a'.repeat(20),device:fp,kind:'mqtt_device',actions:['toggle','double_click'],gesture:'native',window_ms:650,gap_ms:50,modes:{},origin:'learned'};
 const official={...local,id:'b'.repeat(20),origin:'community'};
 const src={kind:'mqtt_device',device_id:'d',subtype:'toggle',preferred_double:'native'},dbl={...src,subtype:'double_click'};
 const resolved={id:local.id,revision:'c'.repeat(64),preset:local,sources:[src,dbl]};
 const bundled={...resolved,id:official.id,preset:official};
 const info={id:'d',name:'Hall relay',fingerprint:fp,sources:[src,dbl],presets:[resolved],library_presets:[resolved,bundled]};
 const zone={key:'hall',name:'Hall',sources:[src,dbl],rules:[{name:'Keep this rule'}],double_press_window_ms:725,double_press_debounce_ms:55};
 const match={id:'match',local_id:local.id,official_id:official.id,local,official};
 p._entries=[{id:'e',revision:'rev',managed_lights:[zone]}];
 p._library={installed_switches:{scope:'lightlayer',devices:[info]},presets:[local,official],duplicate_matches:[match]};
 const row=p._inventoryMappings(info)[0],group=row.group;
 const list=p._installedSwitchesMarkup();assert.match(list,/Choose profile/);assert.match(list,/Profile available to link/);assert.doesNotMatch(list,/data-action="link-matching-recipe"/);assert.doesNotMatch(list,/>Review<\/button>/);p._deviceId='d';p._inventoryReviewDevice='d';p._switchLibraryTab='learn';const review=p._deviceMappingReviewMarkup(info);assert.match(review,/Link matching recipe/);assert.match(review,/Apply bundled recipe/);assert.match(review,/Available profiles/);
 p._library.converter_reviews=[{preset_id:local.id,preset:local,status:'covered',decision:'adopted',stale:false}];
 assert.match(p._catalogInstalledDetail(info,row),/Use library settings/);
 const model=p._catalogModels().find(m=>m.recipes.some(x=>x.id===local.id));
 assert.match(p._catalogPresetDetail(local,model),/data-action="recipe-updates-review"[^>]*>Use library settings/);

 assert.match(p._catalogInstalledDetail(info,row),/<details class="catalog-use" id="use-[^"]+"><summary>/);
 const button={dataset:{deviceId:'d',zoneKey:'hall',group,presetId:local.id}};
 let calls=[],prompts=[];
 p._load=async()=>{};p._loadSwitchLibrary=async()=>{};
 p._ws=async(method,args)=>{calls.push([method,args]);if(method==='device_info')return info;if(method==='save_zone'){p._entries[0].managed_lights[0]=args.zone;return {saved:true};}return {};};
 context.window.confirm=msg=>{prompts.push(msg);return false;};
 await p._act('link-matching-recipe',button);assert.equal(calls.length,0);
 context.window.confirm=msg=>{prompts.push(msg);return true;};
 await p._act('link-matching-recipe',button);assert.equal(calls[1][0],'save_zone');
 const saved=calls[1][1].zone;assert.equal(JSON.stringify(saved.sources),JSON.stringify(zone.sources));assert.equal(JSON.stringify(saved.rules),JSON.stringify(zone.rules));assert.equal(saved.double_press_window_ms,725);assert.equal(saved.recipe_links[0].preset_id,local.id);assert.equal(saved.recipe_links[0].policy,'review');
 assert.doesNotMatch(p._matchingRecipeButtons(info,p._inventoryMappings(info)[0]),/Link matching recipe/);assert.doesNotMatch(p._catalogPresetDetail(local,model),/data-action="recipe-updates-review"/);
 // Explicit adoption of the hidden bundled duplicate saves first and only then
 // asks whether to delete the local recipe.
 await p._act('link-matching-recipe',{dataset:{...button.dataset,presetId:official.id}});
 assert.equal(calls[3][0],'save_zone');assert.equal(calls[3][1].zone.recipe_links[0].preset_id,official.id);assert.equal(calls[4][0],'switch_preset_duplicate_resolve');assert.equal(calls[4][1].decision,'use_official');
 assert.match(prompts.at(-1),/Remove the identical local recipe/);
 // A saved learned Tasmota configuration is not an expired-warning state.
 const t={manufacturer:'Tasmota',fingerprint:{integrations:['tasmota']},presets:[{}],tasmota_configuration:{SwitchMode1:12},tasmota_live:false};
 assert.equal(p._inventoryHardware(t),'saved');assert.equal(p._inventoryHardware({...t,tasmota_live:true}),'same');assert.equal(p._inventoryHardware({...t,presets:[]}),'check');
 console.log('Matching recipe confirmation, link-only save, bundled choice before cleanup, and Tasmota snapshot status passed.');
})().catch(err=>{console.error(err);process.exitCode=1;});
