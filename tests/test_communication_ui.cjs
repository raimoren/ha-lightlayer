const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const base=path.join(__dirname,'../custom_components/lightlayer/frontend');let Panel;
const root={innerHTML:'',querySelector(){return null},querySelectorAll(){return []},getElementById(){return null}};
const context={HTMLElement:class{attachShadow(){this.shadowRoot=root;this.isConnected=true;}},customElements:{get(){return null},define(_name,cls){Panel=cls;}},window:{confirm:()=>true},setTimeout,clearTimeout};
vm.runInNewContext(fs.readFileSync(base+'/i18n.js','utf8').replace('export class','class')+'\n'+fs.readFileSync(base+'/panel-styles.js','utf8').replace('export const','const')+'\n'+fs.readFileSync(base+'/switch-catalog-view.js','utf8').replace('export function','function')+'\n'+require('./panel_test_source.cjs')(base+'/panel.js'),context);
const p=new Panel(),z={key:'a',name:'A',lights:['light.a'],sources:[],relay_outputs:[]};
p._entries=[{id:'e',managed_lights:[z],light_entity_ids:{a:'light.virtual_a'}}];p._entryId='e';
const a={channel:'a',observed_state:'off',desired_state:'off',supported_color_modes:['brightness']};
p._hass={states:{'light.virtual_a':{state:'off',attributes:a},'light.a':{state:'off',attributes:{supported_color_modes:['brightness']}}},callService:async()=>{}};
for(const html of [p._controlMarkup(z),p._compactControl(z)]){
 assert.match(html,/data-control-communication="idle"/);
 assert.match(html,/role="status"/);
 assert(!html.includes('class="control-status"'));
}
const state=()=>p._communicationState(z,p._controlState(z));
assert.equal(state().state,'idle');
p._controlPending.add('light.virtual_a');assert.equal(state().state,'pending');assert.match(state().text,/Sending command/);p._controlPending.clear();
a.output_sequence_running=true;a.desired_state='on';a.output_verification={'light.a':{status:'pending'}};
assert.equal(state().state,'pending');
assert(!p._liveMarkup(z,'compact').includes('Sending output sequence'));
assert(!p._liveMarkup(z,'compact').includes('Requested:'));
assert(!p._liveMarkup(z,'compact').includes('Verification:'));
assert(!p._compactStatus(z).includes('Sending output sequence'));
assert.match(p._liveMarkup(z,'details'),/Verification:/);assert.match(p._liveMarkup(z,'details'),/Requested:/);
a.output_sequence_running=false;assert.equal(state().state,'pending');a.output_verification['light.a'].status='confirmed';a.desired_state='off';assert.equal(state().state,'idle');
a.pending_press_count=1;assert.match(p._liveMarkup(z,'compact'),/Waiting for second tap/);assert.match(p._compactStatus(z),/Waiting for second tap/);assert.equal(state().state,'idle');delete a.pending_press_count;
p._controlErrors.set('light.virtual_a','Command failed: <img>');assert.equal(state().state,'error');assert.match(state().text,/Command failed/);p._controlErrors.clear();
a.output_verification['light.a'].status='failed';assert.equal(state().state,'error');
console.log('Communication indicator and stable compact diagnostic markup passed.');
// Grey idle dot remains focusable; recent history is scoped, bounded and safe.
const css=fs.readFileSync(base+'/panel-styles.js','utf8');
assert(!css.includes('data-control-communication=idle]{visibility:hidden}'));
a.output_verification={};a.recent_activity=[
 {event:'desired_state',at:'2026-12-15T12:00:00Z',reason:'physical'},
 {event:'target_command_ok',at:'2026-12-15T12:00:01Z',raw:'<img data-secret>'},
 {event:'input_received',at:'2026-12-15T12:00:02Z'},
 {event:'output_retry',at:'2026-12-15T12:00:03Z'},
 {event:'output_confirmed',at:'2026-12-15T12:00:04Z'},
 {event:'target_error',at:'2026-12-15T12:00:05Z',reason:'private raw error'},
 {event:'sequence_commands_finished',at:'2026-12-15T12:00:06Z'},
];
const logs=p._communicationLogs(p._controlState(z));
assert.equal(logs.length,5);assert.equal(logs[0].event,'sequence_commands_finished');
assert(!logs.some(e=>e.event==='input_received'));
assert(!JSON.stringify(logs).includes('private raw error'));assert(!JSON.stringify(logs).includes('data-secret'));
assert.match(p._communicationPopover(p._controlState(z),state()),/Recent communication/);
assert.match(p._communicationPopover(p._controlState(z),state()),/Command sequence finished/);
a.channel='wrong';assert.equal(p._communicationLogs(p._controlState(z)).length,0);a.channel='a';
console.log('Idle indicator and scoped bounded communication history passed.');

// The history is text-only even when a service error contains markup.
assert(!p._communicationPopover(p._controlState(z),{state:'error',text:'<img data-secret>'}).includes('<img'));
const events={},clicks={};
let focused=false;
const trigger={addEventListener:(name,fn)=>clicks[name]=fn,focus:()=>{focused=true;}};
const indicator={open:false,querySelector:()=>trigger,addEventListener:(name,fn)=>events[name]=fn,contains:()=>false};
p._bindCommunication(indicator);
events.pointerenter({pointerType:'mouse'});assert(indicator.open);
events.pointerleave({pointerType:'mouse'});assert(!indicator.open);
events.pointerenter({pointerType:'mouse'});clicks.click({preventDefault(){}});assert(indicator.open);events.pointerleave({pointerType:'mouse'});assert(indicator.open);
events.keydown({key:'Escape'});assert(!indicator.open&&focused);
clicks.click({preventDefault(){}});assert(indicator.open);clicks.click({preventDefault(){}});assert(!indicator.open);
console.log('Pointer hover, touch/keyboard disclosure, pin and Escape passed.');
