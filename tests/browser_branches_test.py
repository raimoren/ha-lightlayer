"""Configure the two independent circuits in the real panel on a phone."""
import os
from playwright.sync_api import sync_playwright
from frontend_test_helpers import frontend_script

with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.getenv('LIGHTLAYER_CHROMIUM_PATH'),args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':390,'height':844})
    errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.set_default_timeout(3200)
    page.set_content('<lightlayer-panel style="height:100vh"></lightlayer-panel>')
    page.add_script_tag(content=frontend_script())
    page.evaluate("""()=>{
      window.el=document.querySelector('lightlayer-panel');
      const states=Object.fromEntries(['switch.ceiling','switch.supply','light.mirror','light.two'].map(id=>[id,{state:'off',attributes:{friendly_name:id}}]));
      el.hass={states,user:{is_admin:true},callWS:async()=>({version:'1.1.4rc8',entries:[{id:'demo',title:'LL',managed_lights:[
        {key:'bath',name:'Bathroom',lights:[],relay_outputs:['switch.ceiling'],sources:[]}]}],defaults:{}})};
    }""")
    page.get_by_role('heading',name='Lighting overview').wait_for()
    page.evaluate("el._chooseZone('bath')")
    assert page.locator('[data-branch-row]').count()==1
    assert not page.locator('[data-branch-enable], [data-action="add-relay"]').count()
    assert not page.evaluate('el._dirty')
    assert page.locator('[data-action="save-zone"]').is_enabled()
    assert not page.locator('[data-field=lighting_type]').count()
    assert page.locator('[data-branch-row]').first.get_by_text('Switches the light',exact=False).count()==1
    page.evaluate('''()=>{
      for(const id of ['switch.lock_setting','switch.detached_mode','switch.wall','switch.wall_child_lock','switch.status_led','switch.wall_2']){
        el._hass.states[id]={state:'off',attributes:{}};
        el._entityMeta[id]={device_id:'wall',platform:'mqtt'};
      }
      el._entityMeta['switch.lock_setting'].category='config';
      el._draft.sources=[{kind:'mqtt_device',device_id:'wall',subtype:'toggle'}];
      el._render();
    }''')
    assert page.evaluate('el._draft.relay_outputs')==['switch.ceiling']
    assert not page.locator('[data-supply-review]').count()
    page.locator('[data-branch-add]').click()
    page.locator('#branch-type').select_option('1')
    relay=page.locator('#branch-relay')
    def choices():
        return relay.evaluate("e=>[...e.options].filter(o=>o.value&&!o.disabled).map(o=>o.value)")
    assert set(choices())=={'switch.supply','switch.wall','switch.wall_2'},choices()
    page.locator('#branch-supply [data-all-switches]').check()
    assert len(choices())==7,choices()
    page.locator('#branch-supply [data-all-switches]').uncheck()
    assert len(choices())==3
    page.locator('#branch-name').fill('Mirror')
    page.locator('#branch-supply input[data-combo-input]').fill('supply')
    page.locator('#branch-supply [role=option]').filter(has_text='supply').first.click()
    for eid in ['light.mirror','light.two']:
        page.locator('#multi-branch-bulbs').fill(eid)
        page.locator('[data-value="'+eid+'"][role=option]').click()
    page.locator('#multi-branch-bulbs').press('Escape')
    assert page.locator('dialog[open]').evaluate('n=>n.scrollWidth<=n.clientWidth+1')
    page.locator('#branch-apply').click()
    assert page.locator('[data-branch-row]').count()==2,errors
    assert not page.locator('[data-expose-branch]').last.is_checked()
    page.locator('[data-expose-branch]').last.check()
    page.locator('[data-branch-toggle]').select_option('first')
    page.locator('[data-branch-row]').last.locator('[data-shift="-1"]').click()
    d=page.evaluate('el._draft')
    assert d['relay_outputs']==['switch.supply','switch.ceiling'] and d['branch_toggle']=='first'
    assert d['branches'][0]['lights']==['light.mirror','light.two'] and d['branches'][0]['expose']
    assert d['branches'][1]['lights']==[] and not d['branches'][1]['expose']
    assert page.locator('.editor').evaluate('n=>n.scrollWidth<=n.clientWidth+1')
    page.evaluate('''()=>{
      el._dirty=false;
      const zone=el._zones[0];
      Object.assign(zone,{lights:['light.mirror','light.two'],relay_outputs:['switch.ceiling','switch.supply'],keep_relay_power:true,per_light:{'light.two':{brightness_scale:80}}});
      el._chooseZone('bath');
    }''')
    picks=page.locator('[data-supply-choice]')
    assert picks.count()==2
    picks.first.select_option('switch.supply')
    assert page.locator('[data-assign-supplies]').is_disabled()
    page.evaluate('el._render()')
    assert picks.first.input_value()=='switch.supply'
    picks.last.select_option('direct')
    page.locator('[data-assign-supplies]').click()
    d=page.evaluate('el._draft')
    assert [(r['relay'],r['lights'],r['keep']) for r in d['branches']]==[('switch.ceiling',[],False),('switch.supply',['light.mirror'],True),('', ['light.two'],False)]
    assert d['per_light']['light.two']['brightness_scale']==80
    assert not page.evaluate('el._zones[0].branches')
    page.evaluate('''()=>{
      el._dirty=false;
      const zone=el._zones[0];
      zone.relay_outputs=['switch.supply'];
      el._chooseZone('bath');
    }''')
    before=page.evaluate('el._draft.branches')
    assert len(before)==1 and before[0]['keep'] and before[0]['lights']==['light.mirror','light.two']
    page.evaluate('el._render()')
    assert page.evaluate('el._draft.branches')==before
    page.locator('[data-original-wiring]').click()
    assert page.evaluate('el._draft.keep_relay_power && !el._draft.branches?.length')
    # A legacy output can be a writable device setting even without HA category metadata.
    page.evaluate('''()=>{
      el._dirty=false;
      el._areas=[{id:'a',name:'Hall'},{id:'b',name:'Office'}];
      el._entityMeta['switch.wall'].area_id='b';
      el._hass.states['switch.wall'].attributes.friendly_name='Office wall';
      const bad='switch.wall_delayed_power_on_state';
      el._hass.states[bad]={state:'off',attributes:{}};
      Object.assign(el._zones[0],{lights:[],branches:[],area_id:'a',relay_outputs:[bad]});
      el._chooseZone('bath');
    }''')
    warning=page.locator('[data-relay-warning]')
    assert 'device setting' in warning.inner_text()
    assert page.evaluate("el._conflictsView().includes('switch.wall_delayed_power_on_state')")
    assert page.evaluate('!el._dirty && el._draft.branches[0].relay===el._zones[0].relay_outputs[0]')
    page.locator('[data-edit-branch]').first.click()
    assert not page.locator('[data-use-relay-name]').is_visible()
    page.locator('#branch-name').fill('My own name')
    page.locator('#branch-supply input[data-combo-input]').fill('Office wall')
    page.locator('#branch-supply [role=option]').filter(has_text='Office wall').first.click()
    advice=page.locator('[data-branch-advice]').inner_text()
    assert 'Office' in advice and 'Hall' in advice and 'device setting' not in advice,advice
    assert page.locator('#branch-name').input_value()=='My own name'
    page.locator('[data-use-relay-name]').click()
    assert page.locator('#branch-name').input_value()=='Office wall'
    page.locator('#branch-apply').click()
    assert page.evaluate("el._draft.branches[0].relay==='switch.wall' && el._draft.branches[0].name==='Office wall'")
    assert 'Office' in warning.inner_text()
    page.evaluate("el._draft.area_id='b';el._render()")
    assert not warning.count()
    assert page.evaluate("el._relayWarnings([{relay_outputs:['switch.lock_setting']}]).includes('device setting')")
    assert not errors,errors
    browser.close()
