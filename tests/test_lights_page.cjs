const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const base=path.join(__dirname,'../custom_components/lightlayer/frontend');let Panel;
const root={innerHTML:'',querySelector(){return null},querySelectorAll(){return []},getElementById(){return null}};
const context={HTMLElement:class{attachShadow(){this.shadowRoot=root;this.isConnected=true;}},customElements:{get(){return null},define(_name,cls){Panel=cls;}},window:{confirm:()=>true},setTimeout,clearTimeout};
vm.runInNewContext(fs.readFileSync(base+'/i18n.js','utf8').replace('export class','class')+'\n'+fs.readFileSync(base+'/panel-styles.js','utf8').replace('export const','const')+'\n'+fs.readFileSync(base+'/switch-catalog-view.js','utf8').replace('export function','function')+'\n'+require('./panel_test_source.cjs')(base+'/panel.js'),context);
const p=new Panel();p._bind=p._bindImportPreview=p._updateSleepStatus=p._updateLive=()=>{};
p._entries=[{id:'e',managed_lights:[{key:'a',name:'Kitchen A',lights:['light.a'],sources:[],relay_outputs:[],management_enabled:true},{key:'b',name:'Kitchen B',lights:[],relay_outputs:['switch.b'],management_enabled:false}],entity_areas:{a:'k',b:'k'},light_entity_ids:{a:'light.virtual_a',b:'light.virtual_b'},revision:'rev'}];p._entryId='e';p._areas=[{id:'k',name:'Kitchen'}];p._hass={states:{}};
{
 const effect=p._newLocalAction('color_effect');
 const fields={};
 p._draft={lights:['light.a','light.b']};
 p._hass.states={'light.a':{attributes:{supported_color_modes:['xy']}},'light.b':{attributes:{supported_color_modes:['color_temp']}}};
 p._linkedActionFields({action:effect},effect,'action',(k,label,value,options)=>{fields[k]=options;return ''});
 assert.deepEqual(Array.from(fields['action.effect_target'],x=>x[0]),['','light.a']);
 assert.deepEqual(Array.from(fields['action.palette'],x=>x[0]),['rainbow','aurora']);
 assert.equal(effect.start_mode,'turn_on');
 assert.equal(effect.finish_mode,'restore');
 assert.deepEqual(Array.from(fields['action.start_mode'],x=>x[0]),['turn_on','only_on']);
 assert.deepEqual(Array.from(fields['action.finish_mode'],x=>x[0]),['restore','profile','off','keep']);
 p._hass.states={};
}
p._mode='lights';p._render();let html=root.innerHTML;assert.match(html,/data-global="lights"/);assert.match(html,/data-light-row="a"/);assert.match(html,/data-light-row="b"/);assert.match(html,/data-bulk-toolbar[^>]*hidden/);assert(!html.match(/<aside[^>]*>[\s\S]*?data-zone="a"[\s\S]*?<\/aside>/));
p._selectedLights.add('a');p._render();html=root.innerHTML;assert.match(html,/data-bulk-toolbar(?![^>]*hidden)[^>]*>/);const order=['on','off','enable','disable','remove'].map(k=>html.indexOf(`data-bulk-operation="${k}"`));assert(order.every((x,i)=>x>=0&&(i===0||x>order[i-1])));assert(!html.includes('data-bulk-operation="toggle"'));
p._mode='dashboard';p._render();assert(!root.innerHTML.includes('data-light-row="a"'));html=root.innerHTML;assert.match(html,/data-live-key="a"/);assert.match(html,/data-live-key="b"/);assert.match(html,/data-live-control="a"/);assert.match(html,/data-live-detail-zone="b"/);assert.match(html,/data-view-filter="zones"/);assert.match(html,/data-live-filter="on"/);assert(!/<[a-z][^>]*\sdata-bulk-toolbar(?:\s|>)/i.test(html));assert.equal((html.match(/data-live-key="a"/g)||[]).length,1);assert(!html.match(/<aside[^>]*>[\s\S]*?data-zone="a"[\s\S]*?<\/aside>/));console.log('Lights list, navigation and conditional ordered toolbar passed.');
// Real panel service dispatch and configuration bulk payload: only owned generated lights.
(async()=>{
 const calls=[];p._hass={states:{'light.virtual_a':{state:'on',attributes:{channel:'a',observed_state:'on',desired_state:'on',supported_color_modes:['brightness'],brightness:128}},'light.virtual_b':{state:'off',attributes:{channel:'b',observed_state:'off',desired_state:'off',supported_color_modes:['onoff']}},'light.a':{state:'on',attributes:{supported_color_modes:['brightness']}},'switch.b':{state:'off',attributes:{}}},callService:async(...args)=>calls.push(JSON.parse(JSON.stringify(args)))};
 p._updateControls=()=>{};p._mode='lights';p._lightsQuery='kitchen';p._lightsState='disabled';assert.equal(p._matchesLight(p._zones[0]),false);assert.equal(p._matchesLight(p._zones[1]),true);p._lightsState='';
 await p._controlLight('a','power');assert.deepEqual(calls.at(-1),['light','turn_off',{entity_id:'light.virtual_a'}]);
 await p._controlLight('a','brightness',75);assert.deepEqual(calls.at(-1),['light','turn_on',{entity_id:'light.virtual_a',brightness_pct:75}]);
 await p._controlLight('b','brightness',75);assert.equal(calls.length,2);
 p._hass.states['light.virtual_a'].attributes.channel='stale';await p._controlLight('a','power');assert.equal(calls.length,2);p._hass.states['light.virtual_a'].attributes.channel='a';
 await p._manageLights('on',['a','b']);assert.deepEqual(calls.at(-1),['light','turn_on',{entity_id:'light.virtual_b'}]);assert.equal(calls.length,3);assert.match(p._message,/1 command\(s\) sent · 1 skipped · 0 failed/);
 const writes=[];p._ws=async(...args)=>{writes.push(JSON.parse(JSON.stringify(args)));return {changed:1}};p._load=async()=>{};
 await p._manageLights('disable',['a']);assert.deepEqual(writes.at(-1),['manage_lights',{entry_id:'e',light_keys:['a'],operation:'disable',revision:'rev'}]);
 context.window.confirm=()=>false;await p._manageLights('remove',['a']);assert.equal(writes.length,1);
 context.window.confirm=()=>true;await p._manageLights('remove',['a']);assert.equal(writes.length,2);assert.equal(writes[1][1].operation,'remove');
 console.log('Compact controls: state-based switch, range capability, stale mapping, scoped bulk service, revision and removal confirmation passed.');
})().catch(err=>{console.error(err);process.exitCode=1;});
