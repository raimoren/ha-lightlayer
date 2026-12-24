#!/usr/bin/env node
/* Build-time only. Export factual action capabilities from a reviewed, installed
 * zigbee-herdsman-converters package. Do not copy converter implementation or
 * execute downloaded scripts at integration runtime. */
const fs = require('node:fs');
const path = require('node:path');
const {createRequire} = require('node:module');
const packageDir = process.argv[2];
if (!packageDir) throw Error('Usage: node tools/generate_converter_catalog.cjs <npm project directory> [output]');
const load = createRequire(path.join(path.resolve(packageDir), 'package.json'));
const root = path.dirname(load.resolve('zigbee-herdsman-converters/package.json'));
const version = JSON.parse(fs.readFileSync(path.join(root,'package.json'),'utf8')).version;
const {prepareDefinition} = load('zigbee-herdsman-converters');
const definitions = load('zigbee-herdsman-converters/devices/index').default;
const clean = s => typeof s === 'string' && s.length > 0 && s.length <= 120 && !/[\x00-\x1f\x7f]/.test(s);
const sort = a => [...new Set(a)].sort();
const actionNames = exposes => {
  const values=[];
  function walk(items){
    for(const e of items||[]){
      if(e.type==='enum' && e.property==='action' && Array.isArray(e.values) && (e.access&1))
        values.push(...e.values.filter(v=>typeof v==='string' && /^[A-Za-z0-9_-]{1,48}$/.test(v)));
      if(Array.isArray(e.features))walk(e.features);
    }
  }
  walk(exposes);return sort(values);
};
// A setting must declare an actual detachment value. Ordinary rocker/pulse,
// child-lock, power-on, interlock and command/event modes are not evidence.
function relayModes(exposes, conditional=false){
  const found=[];
  const outputs=(exposes||[]).some(e=>['switch','light'].includes(e.type));
  function walk(items,parent=''){
    for(const e of items||[]){
      const property=e.property, name=String(e.name||property||'').toLowerCase();
      const prop=typeof property==='string'&&/^[A-Za-z0-9_-]{1,80}$/.test(property)?(parent?parent+'.':'')+property:'';
      if(prop&&e.access&2){
        const values=e.type==='enum'&&Array.isArray(e.values)?e.values:e.type==='binary'?[e.value_on,e.value_off]:[];
        const valid=values.length&&values.every(v=>typeof v==='boolean'||typeof v==='number'&&Number.isFinite(v)||clean(v));
        if(valid){
          const all=sort(values.map(String)),lower=all.map(v=>v.toLowerCase());
          const add=(kind,selected)=>{if(selected.length)found.push({property:prop,kind,values:all,detached_values:sort(selected),conditional});};
          const choose=predicate=>all.filter(v=>predicate(v.toLowerCase()));
          add('detach',choose(v=>v==='decoupled'||v==='detached'||(v==='wireless'&&lower.some(x=>x.startsWith('control_relay')))));
          add('partial',choose(v=>/^(?:only_(?:short|long)_press|up|down)_decoupled$/.test(v)));
          add('smart_bulb',choose(v=>v==='smart bulb mode'));
          if(e.type==='binary'&&(/^(?:detach_relay_mode|detach_relay_outlet[1-9][0-9]*)$/.test(name)||
                /^switch_mode(?:_[a-z0-9]+)?$/.test(name)&&/decoupled from the relay/i.test(e.description||'')))
            add('detach',[String(e.value_on)]);
          if(e.type==='binary'&&name==='couple_decouple')
            add('procedure',[String(e.value_on)]);
          if(outputs&&e.type==='enum'&&/^switch_mode(?:_[a-z0-9]+)?$/.test(name)&&lower.includes('switch')&&lower.includes('scene'))
            add('scene',choose(v=>v==='scene'));
        }
      }
      if(Array.isArray(e.features))walk(e.features,e.type==='composite'&&prop?prop:parent);
    }
  }
  walk(exposes);
  return found;
}
function mergeModes(previous,next){
  const map=new Map();
  for(const row of [...previous,...next]){
    const key=JSON.stringify([row.property,row.kind]),old=map.get(key);
    map.set(key,old?{...row,values:sort([...old.values,...row.values]),detached_values:sort([...old.detached_values,...row.detached_values]),conditional:old.conditional&&row.conditional}:row);
  }
  return [...map.values()].sort((a,b)=>a.property.localeCompare(b.property,'en')||a.kind.localeCompare(b.kind,'en'));
}
// Explicitly reviewed dynamic definitions: dummy exposes omit these settings.
// Probe only fabricated cached attributes/endpoints, not real devices or writes.
const conditionalBosch=new Set(['BMCT-DZ','BMCT-RZ','BMCT-SLZ']);
const conditionalShelly=new Set(['S4SW-0A1X1EUL','S4SW-001X8EU','S4SW-001P8EU','S4SW-002P16EU-COVER','S4SW-002P16EU-SWITCH']);
function conditionalExposes(d){
  const isBosch=d.vendor==='Bosch'&&conditionalBosch.has(d.model);
  const isShelly=d.vendor==='Shelly'&&conditionalShelly.has(d.model);
  if(!isBosch&&!isShelly)return [];
  const profiles=isBosch&&d.model==='BMCT-SLZ'?[[4,1],[4,3],[1,1]]:isBosch&&d.model==='BMCT-RZ'?[[4,5],[4,7]]:[[4,5]];
  const output=[];
  for(const [mode,switchType] of profiles){
    const dev={modelID:d.zigbeeModel?.[0]||d.fingerprint?.[0]?.modelID,meta:{},getEndpoint:id=>({ID:id,supportsInputCluster:()=>true,getClusterAttributeValue:(_c,a)=>a==='deviceMode'?mode:a==='switchType'?switchType:undefined})};
    output.push(...d.exposes(dev,{}));
  }
  if(!relayModes(output,true).length)throw Error('Conditional relay probe changed: '+d.model);
  return output;
}
const fields = new Map(), failures=[], lights=[];
let relayDefinitions=0, conditionalDefinitions=0;
for(const base of definitions){
  try{
    const d=prepareDefinition(base);
    const exposed=typeof d.exposes==='function'?d.exposes({isDummyDevice:true},{}):d.exposes;
    const extra=conditionalExposes(d);
    const actions=sort([...actionNames(exposed),...actionNames(extra)]);
    const modes=mergeModes(relayModes(exposed),relayModes(extra,true));
    if(modes.length)relayDefinitions++;
    if(extra.length)conditionalDefinitions++;
    const identities=[{vendor:d.vendor,model:d.model},...(d.whiteLabel||[]).map(x=>({vendor:x.vendor,model:x.model}))];
    if(process.argv[4] && exposed.some(e=>e.type==='light')){
      const fingerprints=(d.fingerprint||[]).filter(f=>clean(f.modelID)).map(f=>[
        f.modelID,clean(f.manufacturerName)?f.manufacturerName:'',clean(f.softwareBuildID)?f.softwareBuildID:'']);
      for(const model of d.zigbeeModel||[])if(clean(model))fingerprints.push([model,'','']);
      lights.push({models:identities.map(x=>[x.vendor,x.model]),fingerprints,exposes:exposed});
    }
    const unique=new Set();
    for(const id of identities){
      if(!clean(id.vendor)||!clean(id.model))continue;
      const key=JSON.stringify([id.vendor,id.model]);if(unique.has(key))continue;unique.add(key);
      const old=fields.get(key);
      fields.set(key,{...id,actions:sort([...(old?.actions||[]),...actions]),variants:(old?.variants||0)+1,
        relay_modes:mergeModes(old?.relay_modes||[],modes),relay_mode_variants:(old?.relay_mode_variants||0)+(modes.length?1:0)});
    }
  }catch(e){failures.push({vendor:base.vendor,model:base.model,error:String(e.message||e)});}
}
// Known firmware gates examined in the upstream Sonoff implementation. Confirm
// actual enum output on both sides of each documented threshold with the converter.
const firmware=[];
for(const [model,minimum,before,modelID] of [
  ['ZBMINIR2','1.1.0','1.0.99','ZBMINIR2'],
  ['MINI-ZB2GS','1.1.2','1.1.1','MINI-ZB2GS'],
  ['MINI-ZB2GS-L','1.0.5','1.0.4','MINI-ZB2GS-L'],
]){
  const d=prepareDefinition(definitions.find(b=>b.model===model&&b.vendor==='SONOFF'));
  const actions=v=>actionNames(d.exposes({modelID,softwareBuildID:v,manufacturerName:'SONOFF'},{}));
  const below=actions(before),at=actions(minimum);
  const added=at.filter(a=>!below.includes(a));
  if(!added.length || below.some(a=>!at.includes(a)))throw Error('Firmware gate changed; review '+model);
  firmware.push({vendor:'SONOFF',model,model_id:modelID,minimum,actions_before:below,actions_from:at});
}
const models=[...fields.values()].filter(m=>m.actions.length||m.relay_modes.length).sort((a,b)=>a.vendor.localeCompare(b.vendor,'en')||a.model.localeCompare(b.model,'en'));
const result={schema_version:2,converter_version:version,definitions_examined:definitions.length,definition_failures:failures.length,relay_mode_definitions:relayDefinitions,conditional_definitions:conditionalDefinitions,models,firmware_rules:firmware};
const out=process.argv[3]||path.join(__dirname,'../custom_components/lightlayer/converter_catalog.json');
fs.writeFileSync(out,JSON.stringify(result)+'\n');
console.log(JSON.stringify({version,examined:definitions.length,models:models.length,relayDefinitions,conditionalDefinitions,relayModels:models.filter(m=>m.relay_modes.length).length,failures,firmware_rules:firmware.length}));

if(process.argv[4]){
  if(failures.length)throw Error('Review converter failures before updating lights');
  const result=require('node:child_process').spawnSync('python3',[path.join(__dirname,'pack_lights.py'),process.argv[4]],
    {input:JSON.stringify({version,lights}),stdio:['pipe','inherit','inherit']});
  if(result.status!==0)throw Error('Light catalog validation failed');
}
