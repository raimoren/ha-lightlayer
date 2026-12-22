const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const base = path.join(__dirname, '../custom_components/lightlayer/frontend');
const elements = {input: {setAttribute() {}}, progress: {}, '[data-wake-play]': {},
  '[data-wake-close]': {}, '[data-wake-values]': {}, '[data-wake-time]': {}};
const dialog = {
  setAttribute() {}, querySelector: key=>elements[key],
  showModal() { this.open=true; }, close() {this.open=false;this.onclose();},
  remove() {this.isConnected=false;},
};
let Panel, tick, now = 0;
const context = {
  HTMLElement: class { attachShadow() {this.shadowRoot={querySelector(){},append(node){node.isConnected=true;}};} },
  customElements: { get(){}, define(_name,cls){Panel=cls;} },
  catalogView: ()=>({}), document:{createElement(tag){assert.equal(tag,'dialog');elements.input.value='0';return dialog;}},
  performance:{now:()=>now}, setInterval(fn){tick=fn;return 1;},clearInterval(){tick=null;}
};
vm.runInNewContext(fs.readFileSync(base+'/i18n.js','utf8').replace('export class','class')+'\n'+require('./panel_test_source.cjs')(),context);
const panel = new Panel();
panel._hass = {config:{time_zone:'Europe/Prague'}, states:{
  'sensor.clock':{attributes:{friendly_name:'Clock <img src=bad>'}},
  'light.test':{attributes:{friendly_name:'Bulb <img src=bad>'}}
}};
const rule = {id:'wake', type:'wake_up', trigger:'timestamp', entity_id:'sensor.clock', name:'<img>',
  duration_minutes:30, step_seconds:10, start_brightness:1, end_brightness:81, start_kelvin:1800,
  end_kelvin:4000, change_color_temp:true, curve:'ease_in'};
panel._draft = {key:'room', behaviors:[rule], lights:['light.test']};
const snapshot = {id:'wake', type:'wake_up', name:'<img>', status:'scheduled',
  start:'2027-01-03T06:30:00Z', alarm:'2027-01-03T07:00:00Z', last_outcome:'skipped',
  last_reason:'lights_already_on_or_unavailable', last_at:'2027-01-02T06:30:00Z'};
const attrs = {channel:'room',behaviors:[snapshot]};
const markup = panel._wakeOverview(panel._draft,attrs);
assert.match(markup,/Scheduled · Clock &lt;img/);
assert.match(markup,/Fade start .*7:30.*Target .*8:00/);
assert.match(markup,/Last result: Skipped · Light already on or unavailable/);
assert(!markup.includes('<img'));
assert.equal(panel._wakeOverview(panel._draft,{...attrs,channel:'other'}),'');
const missed = {...snapshot,status:'missed',reason:'start_missed',last_reason:'start_missed'};
assert.equal(panel._wakeStatus(missed,rule).split('Fade start already passed').length,2);
assert.equal(panel._wakeTime('invalid'),'');
panel._locale.language='cs';
panel._locale.messages = JSON.parse(fs.readFileSync(base+'/locales/cs.json','utf8'));
assert.match(panel._wakeStatus({...snapshot,status:'unavailable',reason:'invalid_alarm'},rule),/Neplatný čas budíku/);

// Synthetic time lets us exercise playback through completion, replay, seek, manual close and removal.
const button = {dataset:{index:'0'},closest:()=>({querySelectorAll:()=>[]})};
const before = JSON.stringify(panel._draft);
panel._previewWake(button);
assert(dialog.open && !dialog.innerHTML.includes('<img'));
assert.equal(elements.progress.value,1);
now=2500; tick();
assert.equal(elements['[data-wake-values]'].textContent,'11% · 2075 K');
now=10000; tick();
assert.equal(elements.progress.value,81);
assert.equal(tick,null);
elements['[data-wake-play]'].onclick();
assert.equal(elements.progress.value,1);
elements.input.value=459;
elements.input.oninput();
assert.equal(elements.progress.value,11);
assert.equal(tick,null);
elements['[data-wake-play]'].onclick();
elements['[data-wake-close]'].onclick();
assert.equal(tick,null);
assert.equal(dialog.isConnected,false);
assert.equal(JSON.stringify(panel._draft),before);
rule.change_color_temp=false;
rule.curve='linear';
rule.end_brightness=100;
panel._previewWake(button);
now+=5000;tick();
assert.equal(elements['[data-wake-values]'].textContent,'50%'); // Ties-to-even, as in Python.
dialog.remove();tick();
assert.equal(tick,null);
console.log('Wake-up status and isolated browser simulation passed.');
