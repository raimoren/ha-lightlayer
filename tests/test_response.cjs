const assert=require('node:assert/strict');
const fs=require('node:fs');
const source=fs.readFileSync(__dirname+'/../custom_components/lightlayer/frontend/connections-view.js','utf8');
const view=Function(source.replace('export function','function')+';return connectionsView(String)')();
Object.assign(view,{_t:String,_html:String,_zones:[]});
function press(id,ms,zone='a',fade=0){
  return [
    ['input_callback_received',0],['input_received',10],
    ['power_recovery_started',15],['power_recovery_finished',45],
    ['output_spacing',50,{duration_ms:10}],['output_dispatched',75],
    ['output_state_reported',80,{state:'off'}],
    ['output_state_reported',85,{light:'light.other'}],
    ['output_state_reported',ms],['output_state_reported',ms+20]
  ].map(([event,offset_ms,extra])=>({event,offset_ms,zone,press_id:String(id),light:'light.bulb',
    operation:'turn_on',transition_ms:fade,state:'on',...extra}));
}
const events=[110,100,120,700,140,800].flatMap((ms,i)=>press(i,ms));
const samples=view._responseSamples(events);
assert.equal(samples.length,1);
assert.deepEqual(samples[0].values[0],{recognition:10,supply:30,pacing:10,dispatch:25,feedback:35,total:110,retries:0});
assert.equal(samples[0].values.length,6);
assert.equal(view._responseSamples([...events,...press(0,120,'b'),...press(7,140,'a',2000)]).length,3);
assert.deepEqual(view._responseSamples(press(1,100).slice(1)),[]);
assert.deepEqual(view._responseSamples(press(1,100).slice(0,-2)),[]);
assert.match(view._responseTrends(events,'a'),/Median 130 ms/);
assert.match(view._responseTrends(events,'a'),/Repeated slowdown/);
assert.doesNotMatch(view._responseTrends(events.slice(0,-10),'a'),/Repeated slowdown/);
assert.deepEqual(view._responseSamples([...events,...Array(500).fill({})]),[]);
console.log('Passive response matching, medians, outliers, truncated history and independent groups passed.');
