const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const path=require('node:path');
const base=path.join(__dirname,'../custom_components/lightlayer/frontend');
const script=fs.readFileSync(base+'/panel-help.js','utf8').replace(/export function /g,'function ');
const en=JSON.parse(fs.readFileSync(base+'/locales/en.json')),cs=JSON.parse(fs.readFileSync(base+'/locales/cs.json'));
const context={};
vm.runInNewContext(script+'\nthis.api={bindFieldHelp,clearFieldHelp,HELP_FIELDS,HELP_ACTIONS,HELP_BRIGHTNESS_MODES,HELP_SELECTS,helpParagraphs};',context);
const api=context.api;
for (const [labels,body] of api.HELP_FIELDS) {
  assert(labels.every(k=>en[k]&&cs[k]));
  assert.equal(en[body],body);assert(cs[body]&&cs[body]!==body);
}
for (const body of [...Object.values(api.HELP_ACTIONS), ...Object.values(api.HELP_BRIGHTNESS_MODES)]) assert(cs[body]&&cs[body]!==body);

for (const [labels,intro,options] of api.HELP_SELECTS) {
  assert(labels.every(k=>en[k]&&cs[k]));
  for (const body of [intro,...Object.values(options)]) {
    assert.equal(en[body],body);
    assert(cs[body]&&cs[body]!==body);
  }
}
assert(api.helpParagraphs('A short explanation.').length===1);
assert(api.helpParagraphs('Start at 1.5% and brighten until the requested brightness is reached. The configured fade time applies to compatible bulbs. Release stops the change.').length===3);

// Minimal DOM substitute, covering the real bind/show/hide code without
// pretending to validate CSS geometry in a browser.
class El {
  constructor(tag='div',text=''){this.tagName=tag.toUpperCase();this._text=text;this.children=[];this.attrs={};this.handlers={};this.style={};this.hidden=false;this.open=false;this.className='';}
  get textContent(){return this._text+this.children.map(c=>c.textContent).join('');}
  set textContent(t){this._text=String(t);this.children=[];}
  get nextElementSibling(){if(!this.parentElement)return null;return this.parentElement.children[this.parentElement.children.indexOf(this)+1]||null;}
  setAttribute(k,v){this.attrs[k]=String(v)}
  getAttribute(k){return this.attrs[k]??null;}
  removeAttribute(k){delete this.attrs[k]}
  remove(){if(this.parentElement)this.parentElement.children=this.parentElement.children.filter(x=>x!==this);this.parentElement=null;}
  append(...els){for(const e of els){e.remove();e.parentElement=this;this.children.push(e)}}
  before(el){const p=this.parentElement,i=p.children.indexOf(this);el.remove();p.children.splice(i,0,el);el.parentElement=p;}
  contains(el){return el===this||this.children.some(c=>c.contains(el))}
  matches(sel){
    if(sel===':popover-open')return this.open;
    if(sel===':hover')return false;
    return sel.split(',').some(s=>s.trim().toUpperCase()===this.tagName||s.trim().startsWith('.')&&this.className.split(' ').includes(s.trim().slice(1)));
  }
  closest(sel){return this.matches(sel)?this:this.parentElement?.closest(sel)||null;}
  getElementById(id){return this.id===id?this:this.children.map(child=>child.getElementById(id)).find(Boolean)||null;}
  querySelectorAll(sel){return this.children.flatMap(e=>[...(e.matches(sel)?[e]:[]),...e.querySelectorAll(sel)])}
  querySelector(sel){return this.querySelectorAll(sel)[0]||null;}
  cloneNode(deep){const copy=new El(this.tagName,this._text);copy.className=this.className;if(deep)copy.append(...this.children.map(c=>c.cloneNode(true)));return copy;}
  addEventListener(name,fn,{signal}={}){(this.handlers[name]??=[]).push(fn);if(signal)signal.addEventListener('abort',()=>{this.handlers[name]=this.handlers[name].filter(x=>x!==fn)},{once:true})}
  fire(name,other={}){for(const fn of [...(this.handlers[name]||[])])fn({key:'',pointerType:'mouse',target:this,composedPath:()=>[this],preventDefault(){},stopPropagation(){},...other});}
  showPopover(){this.open=true;}
  hidePopover(){this.open=false;}
  getBoundingClientRect(){return this.className==='field-help-tip'?{width:320,height:240}: {left:300,right:324,top:600,bottom:624,width:24,height:24};}
}
const win=new El('window');win.innerWidth=390;win.innerHeight=720;win.AbortController=AbortController;win.setTimeout=setTimeout;win.clearTimeout=clearTimeout;
const doc=new El('document');doc.defaultView=win;doc.documentElement={clientWidth:390,clientHeight:720};doc.createElement=tag=>new El(tag);
function make(language,hold=false){
 const root=new El('shadow');root.ownerDocument=doc;
 const t=(key,vars={})=>String(language[key]||key).replace(/\{(\d+)\}/g,(_,n)=>vars[n]??'');
 const select=new El('select');select.options=[{value:'off',textContent:'Turn off'},{value:'brightness_step',textContent:'Adjust brightness'}];
 const actionLabel=new El('label',t('Action'));
 const action=new El('div');action.append(actionLabel,select);
 const simple=new El('div');simple.append(new El('label',t('Name')),new El('input'));
 const wrapped=new El('label',t('Brightness direction'));wrapped.append(new El('select'));wrapped.control=wrapped.children[0];
 wrapped.control.options=(hold?[['state_full_range','Off → brighten, on → dim to off'],['state','Dim when on, brighten when off'],['alternate','Alternate (dim first)']]:[['increase','Increase'],['decrease','Decrease'],['alternate','Alternate (dim first)']]).map(([value,label])=>({value,textContent:t(label)}));
 const fade=new El('div'),fadeSelect=new El('select');
 fadeSelect.options=[{value:'native',textContent:t('Native bulb fade')},{value:'instant',textContent:t('Instant')}];
 fade.append(new El('label',t('Default fade method')),fadeSelect);
 const speed=new El('div');speed.append(new El('label',t('Brightness step (%)')),new El('input'));
 const mode=new El('div'), modeSelect=new El('select');
 modeSelect.options=[{value:'brightness_step',textContent:t('Step per event')},{value:'smart_hold',textContent:t('Continuous while held')}];
 mode.append(new El('label',t('Brightness adjustment mode')),modeSelect);
 root.append(action,simple,wrapped,mode,fade,speed);
 const p={shadowRoot:root,_t:t};
 return {p,root,action,actionLabel,simple,wrapped,fade,speed};
}
const tFor=(language,key)=>language[key]||key;
for(const language of [en,cs]){
 const {p,root,action,actionLabel,simple,wrapped}=make(language);
 api.bindFieldHelp(p);
 const buttons=root.querySelectorAll('.field-help-button'),tips=root.querySelectorAll('.field-help-tip');
 assert.equal(buttons.length,5,'Only technical fields receive help');
 assert.equal(simple.querySelectorAll('.field-help-button').length,0);
 assert.ok(actionLabel.htmlFor);
 assert.equal(root.getElementById(actionLabel.htmlFor),action.querySelector('select'));
 assert.equal(actionLabel.parentElement.className,'field-help-label');
 assert.equal(wrapped.parentElement.className,'field-help-label field-help-wrapped');
 assert.equal(action.querySelector('select').tagName,'SELECT');
 const [button]=buttons,[tip]=tips;
 assert.match(button.getAttribute('aria-label'),new RegExp(language.Action));
 assert.equal(button.getAttribute('aria-describedby'),tip.id);
 assert(tip.textContent.includes(language[api.HELP_ACTIONS.brightness_step]));
 assert(!tip.textContent.includes(language[api.HELP_ACTIONS.smart_hold]));
 assert(tips[2].textContent.includes(language[api.HELP_BRIGHTNESS_MODES.brightness_step]));
 assert(tips[2].textContent.includes(language[api.HELP_BRIGHTNESS_MODES.smart_hold]));
 const directionHelp=api.HELP_SELECTS.find(([labels])=>labels.includes('Brightness direction'))[2];
 assert.deepEqual(tips[1].querySelectorAll('dt').map(n=>n.textContent),[tFor(language,'Increase'),tFor(language,'Decrease'),tFor(language,'Alternate (dim first)')]);
 assert(tips[1].querySelectorAll('dd').every(n=>n.textContent.length));
 assert(!tips[1].textContent.includes(language[directionHelp.state_full_range]));
 assert.deepEqual(tips[3].querySelectorAll('dt').map(n=>n.textContent),[tFor(language,'Native bulb fade'),tFor(language,'Instant')]);
 assert(tips[4].querySelectorAll('p').length>1);
 const hold=make(language,true);api.bindFieldHelp(hold.p);
 const holdTip=hold.root.querySelectorAll('.field-help-tip')[1];
 assert.deepEqual(holdTip.querySelectorAll('dt').map(n=>n.textContent),[tFor(language,'Off → brighten, on → dim to off'),tFor(language,'Dim when on, brighten when off'),tFor(language,'Alternate (dim first)')]);
 assert(holdTip.textContent.includes(language[directionHelp.state_full_range]));
 assert(!holdTip.textContent.includes(language[directionHelp.increase]));
 api.clearFieldHelp(hold.p);

 assert(tip.hidden);
 button.fire('pointerenter');assert(!tip.hidden&&tip.open);
 assert.equal(button.getAttribute('aria-expanded'),'true');
 assert.equal(tip.style.left,'62px');
 doc.fire('keydown',{key:'Escape'});assert(tip.hidden&&!tip.open);
 button.fire('focus');assert(!tip.hidden);
 button.fire('click');button.fire('click');assert(tip.hidden);
 button.fire('pointerenter',{pointerType:'touch'});assert(tip.hidden);
 button.fire('click');assert(!tip.hidden);
 doc.fire('pointerdown');assert(tip.hidden);
 button.fire('focus');api.clearFieldHelp(p);assert(tip.hidden);
 button.fire('focus');assert(tip.hidden,'Listeners removed by cleanup');
}
console.log('Localized help catalog, selective field binding, available action descriptions, hover/focus/touch, Escape/outside dismissal, placement calculation and cleanup passed.');
