"""Browser regression for grouped input search, accessible keyboard and state pickers."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
from frontend_test_helpers import frontend_script

with sync_playwright() as pw:
    executable = os.environ.get('LIGHTLAYER_CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/lib/chromium/chromium').exists() else None)
    browser = pw.chromium.launch(executable_path=executable, args=['--no-sandbox'])
    try:
        page = browser.new_page(viewport={'width':950,'height':780})
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.set_content('<div id="mount"></div><button id="outside">Outside</button>')
        page.add_script_tag(content=frontend_script()+'\nwindow.Cls=LightLayerPanel;')
        page.evaluate(r"""()=>{
 const p=window.p=new window.Cls();p.connectedCallback=()=>{};p.disconnectedCallback=()=>{};p._t=(s,vars={})=>s.replace(/\{(\d+)\}/g,(_,k)=>vars[k]??'');p._html=p._t;
 const src=(subtype,device_id='d')=>({kind:'mqtt_device',device_id,subtype});
 const sources=window.sources=[src('toggle_l1'),src('double_l1'),src('toggle_l2'),src('double_l2'),src('toggle','e'),src('double_click','e')];
 p._devices=[{id:'d',name:'FIXTURE_DESK_LIGHT'},{id:'e',name:'FIXTURE_GUEST_LIGHT'}];p._entryId='e';p._entries=[{id:'e',managed_lights:[{name:'Office',sources:sources.slice(0,4)},{name:'Bedroom',sources:sources.slice(4)}]}];
 p._draft={sources,entity_behavior:'toggle'};p._areas=[{id:'office',name:'Office'}];
 p._hass={states:{'switch.test':{state:'on',attributes:{}},'select.test':{state:'a',attributes:{options:['a','b','c']}}}};
 p._render=()=>{};p._loaded=true;
 const group=p._physicalInputGroups(sources);if(group.length!==3)throw new Error(JSON.stringify(group));
 if(group.some(g=>g.title.includes('toggle_l')||g.title.includes('double_l')))throw new Error('raw event title');
 const t=window.trigger={type:'input',source:p._sourceId(sources[0]),gesture:'toggle'};
 p._setPhysicalTrigger(t,sources,true,'gesture','double');if(t.source!==p._sourceId(sources[1]))throw new Error('double did not resolve');
 p._setPhysicalTrigger(t,sources,true,'source',p._sourceId(sources[2]));if(t.source!==p._sourceId(sources[3])||t.gesture!=='double')throw new Error('channel change did not retain gesture');
 p._setPhysicalTrigger(t,sources,true,'gesture','toggle');if(t.source!==p._sourceId(sources[2]))throw new Error('toggle did not resolve');
 const local=p._newPhysicalTrigger(sources,false);p._setPhysicalTrigger(local,sources,false,'gesture','double_native');if(local.source!==p._sourceId(sources[1]))throw new Error('local native double did not resolve');
 p._setPhysicalTrigger(local,sources,false,'gesture','double_software');if(local.source!==p._sourceId(sources[0]))throw new Error('software double did not resolve');
 const old={type:'input',source:p._sourceId(sources[1]),gesture:'toggle'};const before=JSON.stringify(old);if(!p._physicalInputWarning(p._physicalGroup(sources,old.source),old,true))throw new Error('missing mismatch warning');
 p._physicalInputField('legacy','Physical input',old,sources,'');if(JSON.stringify(old)!==before)throw new Error('render mutated existing rule');
 p.shadowRoot.innerHTML='<style>'+STYLES+'</style><div class="shell"><div class="editor"><div class="grid cols2">'+p._physicalInputField('rule-source','Physical input',t,sources,'')+'<div class="field"><label>Gesture</label><select><option>Single press</option></select></div></div><div class="list-add">'+p._picker('add-light',[{value:'light.office',title:'Office light',area:'office',state:'on'},{value:'light.kitchen',title:'Kitchen light',state:'off'}],'','',true,true)+'<button class="btn" id="add">Add</button></div>'+p._stateInput('Change to','', 'select.test','')+p._stateInput('Change to','on','','')+'</div></div>';
 document.getElementById('mount').append(p);
 p.shadowRoot.querySelectorAll('[data-picker]').forEach(w=>p._bindPicker(w));p._bindStateCombos();
 p.shadowRoot.getElementById('rule-source').addEventListener('change',()=>window.changeCount=(window.changeCount||0)+1);
}""")
        pick=page.locator('[data-picker="rule-source"]')
        field=pick.locator('[data-combo-input]')
        assert not pick.locator('select[id]').is_visible()
        field.click()
        assert pick.locator('[role=option]').count()==4
        field.fill('bedroom')
        assert pick.locator('[role=option]').count()==1
        assert page.evaluate('window.changeCount||0')==0
        field.press('Enter')
        assert 'FIXTURE_GUEST_LIGHT' in field.input_value()
        assert page.evaluate('window.changeCount')==1
        pick.locator('[data-combo-toggle]').click()
        assert pick.locator('[role=option]').count()==4
        field.fill('nonsense')
        assert pick.locator('.combo-empty').is_visible()
        field.press('Escape')
        assert 'FIXTURE_GUEST_LIGHT' in field.input_value()
        bulk=page.locator('[data-picker="add-light"]')
        bulk_input=bulk.locator('[data-combo-input]')
        bulk_input.fill('kitchen')
        page.locator('#outside').click()
        assert bulk_input.input_value()=='kitchen'
        assert page.evaluate("p._pickerFilters['add-light'].query")=='kitchen'
        assert bulk.locator('select[id] option[data-matches=yes]').count()==1
        state=page.locator('.state-combo').first
        state.locator('input').click()
        assert state.locator('button[data-state-choice]:visible').count()==3
        state.locator('input').fill('b')
        assert state.locator('button[data-state-choice]:visible').count()==1
        state.locator('button[data-state-choice]:visible').click()
        assert state.locator('input').input_value()=='b'
        disabled=page.locator('.state-combo').last.locator('input')
        assert disabled.is_disabled() and disabled.input_value()==''
        page.set_viewport_size({'width':420,'height':720})
        field.click()
        assert not errors, errors
    finally:
        browser.close()
print('Grouped input, search, state and mobile picker regression passed.')
