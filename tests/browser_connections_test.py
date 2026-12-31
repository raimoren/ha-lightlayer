"""First-run, empty and configured controller checks against mocked HA."""
from frontend_test_helpers import frontend_script
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
root = Path(__file__).resolve().parents[1]
js = frontend_script()
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.environ.get('LIGHTLAYER_CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None), args=['--no-sandbox'])
    page = browser.new_page(viewport={'width':1360,'height':900})
    page.set_default_timeout(6000)
    errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.set_content('<html><body style="margin:0"><lightlayer-panel style="height:100vh"></lightlayer-panel></body></html>')
    page.add_script_tag(content=js)
    entry={'id':'demo','title':'LightLayer','managed_lights':[],'shared_behaviors':[],'lighting_schemes':[],'home_mode':'home','revision':'x','visibility_policy':{'default':'visible','overrides':{}}}
    page.evaluate("""entry=>{
      const p=window.panel=document.querySelector('lightlayer-panel');
      const s={kind:'entity',entity_id:'switch.desk',expose_gestures:true};
      const trigger={type:'input',source:p._sourceId(s),gesture:'double_software'};
      const rule={name:'Desk press',trigger,action:{type:'toggle'},extra_actions:[
        {type:'automation',automation_entity:'automation.read'}]};
      entry.managed_lights=['desk','hall','bed'].map((key,i)=>({name:key,key,lights:['light.'+key],
        sources:i?[]:[s],rules:i?[]:[rule]}));
      Object.assign(entry.managed_lights[0],{
        relay_outputs:['switch.supply','switch.ceiling'],lights:['light.desk','light.two','light.strip'],
        branches:[
          {name:'Reading pair',relay:'switch.supply',lights:['light.desk','light.two'],keep:true},
          {name:'Ceiling',relay:'switch.ceiling',lights:[]},
          {name:'Accent',relay:'',lights:['light.strip']}]
      });
      entry.managed_lights[0].rules.push({name:'Relay only',trigger:{type:'time',at:'09:00'},action:{type:'relay_off',relay_entity:'switch.ceiling'}});
      entry.standalone_controls=[{key:'remote',name:'Remote',sources:[s],
        rules:[{trigger,name:'Run',action:{type:'script',script_entity:'script.play'}}]}];
      entry.shared_behaviors=[{name:'Everywhere',all_lights:true,trigger:{type:'time',at:'07:00'},action:{type:'on'}}];
      entry.entity_areas={desk:'office',hall:'hallway'};
      window.calls=[];
      p.hass={states:{},callWS:async msg=>{
        calls.push(msg);return structuredClone({entries:[entry],areas:[{id:'office',name:'Office'},{id:'hallway',name:'Hallway'}]});
      }};
    }""",entry)
    page.locator('#settings-nav summary').click()
    page.locator('[data-global=map]').click()
    page.set_viewport_size({'width':390,'height':844})
    group=page.locator('#map-group')
    rows=page.locator('.map-route')
    assert not errors,errors
    assert rows.filter(has_text='Everywhere').count()==3
    mixed=rows.filter(has_text='Desk press')
    branches=mixed.locator('.wire-branch')
    assert branches.count()==3
    assert branches.first.locator('[data-map-focus]').evaluate_all('els=>els.map(e=>e.dataset.mapFocus)')==['switch.supply','light.desk','light.two']
    assert branches.first.locator('.wire-fed .wire-load').count()==2
    for width in (1280,390):
        page.set_viewport_size({'width':width,'height':844})
        assert branches.first.evaluate('''branch=>{
          const [relay,first,second]=Array.from(branch.querySelectorAll('[data-map-focus]'),e=>e.getBoundingClientRect());
          return relay.right<first.left && Math.abs(relay.top-first.top)<1 &&
            first.left===second.left && first.bottom<=second.top && branch.scrollWidth<=branch.clientWidth+1;
        }'''),width
    assert 'kept on' in branches.first.inner_text()
    assert 'Switches the light' in branches.nth(1).inner_text()
    assert 'Direct smart light' in branches.last.inner_text()
    assert mixed.locator('[data-map-focus="automation.read"]').count()==1
    assert not mixed.locator('.wire-branch [data-map-focus="automation.read"]').count()
    assert not rows.filter(has_text='Relay only').locator('.wire-branch').count()
    assert not rows.filter(has_text='script.play').locator('.wire-branch').count()
    assert page.evaluate('''()=>{
      const z=panel._zones[0],box=document.createElement('div');
      box.innerHTML=panel._zoneGraph(z,true);
      const branch=box.querySelector('.wire-branch');
      if(!branch||branch.querySelector('[data-live-entity]').dataset.liveEntity!=='switch.supply'||branch.querySelectorAll('.wire-fed [data-live-entity]').length!==2)return false;
      box.innerHTML=panel._ruleGraph(panel._sharedRules[0]);
      if(!box.querySelector('.wire-fed'))return false;
      box.innerHTML=panel._wiringTargets({...z,branches:[]});
      return !box.querySelector('.wire-fed') && box.textContent.includes('Supply connections unknown');
    }''')
    page.locator('#map-search').fill('Reading pair')
    rows.filter(has_text='script.play').wait_for(state='detached')
    assert mixed.count()==1 and not rows.filter(has_text='Relay only').count()
    page.locator('[data-action=map-clear]').click()
    for key in ['light','control','type','area','gesture']:
        group.select_option(key)
        assert page.locator('.path-group').count()>=2
    page.locator('#map-filters summary').press('Enter')
    def pick(key,value):
        field=page.locator(f'[data-multi=map-{key}]')
        field.get_by_role('combobox').click()
        field.locator(f'[data-value="{value}"]').click()
        field.get_by_role('combobox').press('Escape')
    pick('area','office')
    pick('area','hallway')
    assert rows.filter(has_text='Everywhere').count()==2
    pick('gesture','double')
    pick('target','automation')
    assert rows.count()==1
    assert all(t in rows.inner_text() for t in ['automation.read','light.desk','Gesture event'])
    pick('area','office')
    assert rows.count()==0
    page.locator('[data-action=map-clear]').click()
    assert rows.filter(has_text='script.play').count()==1
    assert group.input_value()==''
    assert not page.evaluate("calls.some(c=>/save_|turn_on|turn_off/.test(c.type))")
    assert not errors,errors
    browser.close()
