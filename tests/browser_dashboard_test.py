"""Direct overview control, physical-state feedback, Czech rule routing and theme layouts."""
from frontend_test_helpers import frontend_script, open_lights, choose_value
import json, os, sys, types
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

root=Path(__file__).resolve().parents[1]
component=root/'custom_components/lightlayer'
pkg=types.ModuleType('lightlayer_test');pkg.__path__=[str(component)];sys.modules[pkg.__name__]=pkg
from lightlayer_test.configuration import PUBLIC_DEFAULTS

zones=[{**PUBLIC_DEFAULTS,'key':key,'name':name,'lights':bulbs,'relay_outputs':relays,'sources':[],'rules':[],'behaviors':[]} for key,name,bulbs,relays in [
    ('bed','Ložnice',['light.bulb'],[]),('relay','Kuchyně',[],['switch.relay']),('missing','Chodba',['light.missing_bulb'],[]),('stale','Neplatná mapa',['light.other'],[]),('binary','Předsíň',['light.onoff'],[]),('supply','Napájení',['light.unpowered'],['switch.supply'])]]
entry={'id':'demo','title':'LightLayer','managed_lights':zones,'shared_behaviors':[],'lighting_schemes':[],'revision':'x','home_mode':'home','entity_areas':{},'light_entity_ids':{z['key']:'light.virtual_'+z['key'] for z in zones},'visibility_policy':{'default':'visible','overrides':{}}}
def virtual(key,state,observed,modes,**attrs):
    return {'state':state,'attributes':{'channel':key,'observed_state':observed,'desired_state':observed,'scheme_resume_policy':'next_on','supported_color_modes':modes,**attrs}}
states={'light.virtual_bed':virtual('bed','on','on',['brightness'],brightness=128),'light.virtual_relay':virtual('relay','off','off',['onoff']),'light.virtual_missing':virtual('missing','unavailable','unknown',['brightness']),'light.virtual_stale':virtual('another_key','on','on',['brightness'],brightness=100),'light.virtual_binary':virtual('binary','off','off',['brightness']),'light.virtual_supply':virtual('supply','off','off',['brightness']),
 'light.bulb':{'state':'on','attributes':{'brightness':128,'supported_color_modes':['brightness']}},'light.onoff':{'state':'off','attributes':{'supported_color_modes':['onoff']}},'light.unpowered':{'state':'unavailable','attributes':{}},'switch.supply':{'state':'off','attributes':{}},'switch.relay':{'state':'off','attributes':{}},'binary_sensor.presence':{'state':'off','attributes':{}},'scene.evening':{'state':'scening','attributes':{}}}
meta={eid:{'platform':'lightlayer' if eid.startswith('light.virtual_') else 'mqtt','name':eid} for eid in states}
data={'entries':[entry],'areas':[],'devices':[],'entity_meta':meta,'defaults':PUBLIC_DEFAULTS,'version':json.loads((component/'manifest.json').read_text())['version']}
cs=json.loads((component/'frontend/locales/cs.json').read_text())

def launch(pw):
    return pw.chromium.launch(executable_path=os.environ.get('LIGHTLAYER_CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None),args=['--no-sandbox'])

with sync_playwright() as pw:
    browser=launch(pw); page=browser.new_page(viewport={'width':1400,'height':1000});page.set_default_timeout(10000);errors=[];page.on('pageerror',lambda e: errors.append(str(e)))
    page.route('http://panel.test/',lambda route:route.fulfill(content_type='text/html',body='<html><body style="margin:0"><lightlayer-panel style="height:100vh"></lightlayer-panel></body></html>'))
    page.goto('http://panel.test/')
    def load_panel():
        page.evaluate('''cs=>{window.fetch=async()=>({ok:true,json:async()=>cs});window.confirm=()=>true;}''',cs)
        page.add_script_tag(content=frontend_script())
        page.evaluate('''([data,states])=>{const el=document.querySelector('lightlayer-panel'); window.fixtureData=data;window.el=el;window.services=[];window.calls=[];window.more=[];el.addEventListener('hass-more-info',e=>more.push(e.detail.entityId));el.hass={locale:{language:'cs'},states,callWS:async msg=>{calls.push(msg);return data},callService:async(...a)=>{services.push(a);if(window.fail)throw Error('Rejected <img data-test-probe src=x>');if(window.hold)await new Promise(r=>window.release=r);}};window.state=(id,value,attrs)=>{const prev=el._hass.states[id];el.hass={...el._hass,states:{...el._hass.states,[id]:{state:value,attributes:{...prev.attributes,...attrs}}}}};}''',[data,states])
        page.get_by_role('heading',name='Přehled osvětlení').wait_for()
    load_panel()
    why=page.locator('[data-live-detail-zone=bed] [data-why-state]')
    page.locator('#overview-connections-bed summary').first.click()
    assert 'Neznámý zdroj' in why.inner_text()
    page.evaluate('''()=>{
      el._zones[0].behaviors=[{type:'motion',lux_entity:'sensor.desk'}];
      el._entry.room_scenes=[{name:'Cinema',id:'cinema'}];
      state('light.virtual_bed','on',{desired_state:'off',observed_state:'on',winning_scene:'cinema',
        last_light_request:{event:'desired_state',reason:'physical'},manual_hold_seconds:48,
        last_blocked_request:{event:'motion_ignored_bright_room'}});
      el._updateLive();
    }''')
    assert 'Cinema' in why.inner_text() and '48 s' in why.inner_text() and 'příliš světla' in why.inner_text()
    why.locator('[data-live-action=why-sensor]').click()
    assert page.evaluate('more.pop()')=='sensor.desk'
    page.set_viewport_size({'width':320,'height':800})
    assert why.evaluate('e=>e.scrollWidth<=e.clientWidth+1')
    page.set_viewport_size({'width':1400,'height':1000})
    page.evaluate('''()=>{
      el._zones[0].behaviors=[];el._entry.room_scenes=[];
      state('light.virtual_bed','on',{desired_state:'on',winning_scene:null,last_light_request:null,
        last_blocked_request:null,manual_hold_seconds:0});el._updateLive();
    }''')
    assert 'Cinema' not in why.inner_text()
    page.locator('#overview-connections-bed summary').first.click()
    group=page.locator('[data-overview-grouping]')
    assert group.input_value()=='room'
    page.evaluate('''()=>{fixtureData.entries[0].entity_areas=el._entry.entity_areas={bed:"a",relay:"b",binary:"b"};fixtureData.areas=el._areas=[{id:"b",name:"Kitchen"},{id:"a",name:"Bedroom"}];el._render()}''')
    headings=page.locator('[data-overview-group]:visible h3')
    assert headings.all_text_contents()[:2]==['Bedroom','Kitchen'] and headings.count()==3
    bedroom=page.locator('[data-overview-toggle="a"]')
    kitchen=page.locator('[data-overview-toggle="b"]')
    section=page.locator('[data-overview-group]').filter(has=kitchen)
    order=section.locator('[data-move=light]')
    def keys():
        return section.locator('.zone-card').evaluate_all('cards=>cards.map(c=>c.dataset.liveKey)')
    original=keys()
    assert sorted(original)==['binary','relay']
    configured=page.evaluate('el._zones.map(z=>z.key)')
    grips=order
    grips.last.drag_to(grips.first)
    assert keys()==original[::-1]
    assert page.evaluate('el._zones.map(z=>z.key)')==configured
    bedroom.click()
    assert bedroom.get_attribute('aria-expanded')=='false'
    assert page.locator('[data-live-control="bed"]').is_hidden()
    assert page.locator('[data-live-control="relay"]').is_visible()
    editor=page.locator('[data-move=section]')
    handles=editor
    assert handles.count()==3
    page.set_viewport_size({'width':320,'height':800})
    assert page.locator('.editor').evaluate('(e)=>e.scrollWidth<=e.clientWidth+2')
    handles.first.evaluate("e=>e.scrollIntoView({block:'center'})")
    start,end=handles.nth(1).bounding_box(),handles.first.bounding_box()
    page.mouse.move(start['x']+16,start['y']+16)
    page.mouse.down()
    page.mouse.move(end['x']+16,end['y']+16,steps=6)
    page.mouse.up()
    assert headings.all_text_contents()[:2]==['Kitchen','Bedroom']
    assert bedroom.get_attribute('aria-expanded')=='false'
    handles.first.press('ArrowDown')
    assert headings.first.inner_text()=='Bedroom'
    handles.nth(1).click();page.locator('.move-options [data-step="-1"]').click()
    assert headings.first.inner_text()=='Kitchen'
    page.set_viewport_size({'width':1400,'height':1000})
    kitchen.press('Space')
    page.locator('[data-view-query]').fill('Ložnice')
    assert bedroom.get_attribute('aria-expanded')=='false'
    expect(headings).to_have_text(['Bedroom'])
    assert handles.count()==3
    assert page.evaluate('services.length')==0
    group.select_option('none')
    assert editor.count()==0
    assert headings.count()==0 and page.locator('.zone-card:visible').count()==1
    page.locator('[data-view-query]').fill('')
    expect(page.locator('.zone-card:visible')).to_have_count(len(zones))
    group.select_option('type')
    assert headings.count()>=2
    page.evaluate('''()=>{el._sharedProfiles=[{id:'a',name:'Morning',targets:['bed','binary']}] }''')
    group.select_option('scheme')
    assert headings.count()==2 and headings.first.inner_text()=='Morning'
    assert page.locator('[data-live-control="bed"]').is_visible()
    page.reload()
    load_panel()
    assert group.input_value()=='scheme'
    page.evaluate('()=>{fixtureData.entries[0].entity_areas=el._entry.entity_areas={bed:"a",relay:"b",binary:"b"}}')
    group.select_option('room')
    assert order.first.is_hidden()
    kitchen.click()
    assert keys()==original[::-1]
    order.first.click()
    page.locator('.move-options [data-order-reset]').click()
    assert keys()==original
    kitchen.click()
    group.select_option('scheme')
    page.evaluate('''()=>{fixtureData.entries[0].entity_areas=el._entry.entity_areas={bed:"a",relay:"b",binary:"c"};fixtureData.areas=el._areas=[{id:"b",name:"Kitchen"},{id:"a",name:"Renamed"},{id:"c",name:"New"}]}''')
    group.select_option('room')
    assert bedroom.get_attribute('aria-expanded')==kitchen.get_attribute('aria-expanded')=='false'
    assert headings.all_text_contents()[:2]==['Kitchen','Renamed']
    assert headings.last.inner_text()=='New'
    handles.first.click();page.locator('.move-options [data-order-reset]').click()
    assert headings.all_text_contents()[:3]==['Kitchen','New','Renamed']
    assert kitchen.get_attribute('aria-expanded')=='false'
    assert page.locator('[data-live-control="binary"]').is_visible()
    bedroom.press('Enter')
    assert page.locator('[data-live-control="bed"]').is_visible()
    assert kitchen.get_attribute('aria-expanded')=='false'
    group.select_option('none')
    group.select_option('room')
    assert bedroom.get_attribute('aria-expanded')=='true'
    page.set_viewport_size({'width':320,'height':800})
    assert page.locator('.editor').evaluate('(e)=>e.scrollWidth<=e.clientWidth+2')
    page.set_viewport_size({'width':1400,'height':1000})
    open_lights(page, cards=True)
    bed=page.locator('[data-live-control="bed"]');relay=page.locator('[data-live-control="relay"]');missing=page.locator('[data-live-control="missing"]');stale=page.locator('[data-live-control="stale"]');binary=page.locator('[data-live-control="binary"]');supply=page.locator('[data-live-control="supply"]')
    on=lambda card:card.locator('[data-control-command="on"]')
    off=lambda card:card.locator('[data-control-command="off"]')
    assert on(bed).is_disabled() and off(bed).is_enabled()
    assert bed.locator('[data-control-state]').inner_text()=='ZAP'
    assert bed.locator('[data-control-state]').is_visible()
    assert stale.locator('[data-control-observed]').get_attribute('data-control-observed')=='unknown'
    assert stale.locator('[data-control-state]').inner_text()=='Není dostupné'
    assert stale.locator('[data-control-value]').inner_text()=='—'
    assert relay.locator('.control-brightness').is_hidden() and binary.locator('.control-brightness').is_hidden()
    assert on(missing).is_disabled() and off(missing).is_disabled() and on(stale).is_disabled()
    assert on(supply).is_enabled(), 'Recoverable relay power must not disable generated light'
    # Hold a call to check duplicate suppression; no optimistic display on success.
    page.evaluate('window.hold=true');off(bed).click();assert on(bed).is_disabled() and off(bed).is_disabled()
    assert page.evaluate('services')==[['light','turn_off',{'entity_id':'light.virtual_bed'}]]
    assert on(bed).get_attribute('aria-pressed')=='true'
    assert bed.locator('[data-control-state]').inner_text()=='ZAP'
    page.evaluate('''()=>{window.hold=false;window.release()}''');off(bed).wait_for();page.wait_for_function("!el.shadowRoot.querySelector('[data-live-control=bed] [data-control-command=off]').disabled")
    assert on(bed).get_attribute('aria-pressed')=='true'
    assert bed.locator('[data-control-state]').inner_text()=='ZAP'
    # Report actual off despite enforce-mode desired HA state on.
    page.evaluate("state('light.virtual_bed','on',{observed_state:'off',desired_state:'on',output_sequence_running:true})")
    assert off(bed).is_enabled() and off(bed).get_attribute('aria-pressed')=='true'
    assert bed.locator('[data-control-state]').inner_text()=='VYP'
    assert bed.locator('[data-control-observed]').get_attribute('data-control-observed')=='off'
    assert bed.locator('[data-control-value]').inner_text()=='—'
    assert page.locator('[data-live-zone=bed] .live-state-line strong').count()==0
    # Real feedback + editing across frequent updates.
    page.evaluate("state('light.virtual_bed','on',{observed_state:'on',desired_state:'on',output_sequence_running:false,brightness:128})")
    slider=bed.locator('[data-control-brightness]');assert slider.input_value()=='50'
    slider.evaluate("x=>{x.value='77';x.dispatchEvent(new Event('input',{bubbles:true}))}")
    page.evaluate("state('light.virtual_bed','on',{brightness:130})")
    assert slider.input_value()=='77'
    slider.evaluate("x=>x.dispatchEvent(new Event('change',{bubbles:true}))")
    page.wait_for_function("services.length===2")
    assert page.evaluate('services.at(-1)')==['light','turn_on',{'entity_id':'light.virtual_bed','brightness_pct':77}]
    relay.locator('[data-control-command=on]').click();assert page.evaluate('services.at(-1)')==['light','turn_on',{'entity_id':'light.virtual_relay'}]
    # Native more-info, and errors rendered as text.
    bed.locator('[data-control-command=more]').click();assert page.evaluate('more')==['light.virtual_bed']
    page.evaluate('window.fail=true');off(bed).click();indicator=bed.locator('[data-control-communication=error]');indicator.wait_for();indicator.locator('summary').click();assert 'Příkaz se nezdařil' in indicator.locator('.communication-popover').inner_text();indicator.locator('summary').click();assert page.locator('img[data-test-probe]').count()==0
    page.evaluate('window.fail=false')
    # A stale input event after the device became unavailable cannot issue a command.
    page.evaluate("state('light.virtual_bed','unavailable',{observed_state:'unknown'})")
    before=page.evaluate('services.length');slider.evaluate("x=>{x.value='90';x.dispatchEvent(new Event('change',{bubbles:true}))}");assert page.evaluate('services.length')==before
    page.evaluate("state('light.virtual_bed','on',{observed_state:'on',desired_state:'on',brightness:179})")
    page.locator('[data-view-query]').fill('loznice');expect(page.locator('.zone-card:visible')).to_have_count(1)
    page.locator('[data-view-query]').fill('light.virtual_relay');expect(page.locator('.zone-card:visible')).to_have_count(1)
    page.locator('[data-view-query]').fill('VYP');expect(page.locator('.zone-card:visible')).to_have_count(0)
    page.locator('[data-view-query]').fill('')
    # Compact cards preserve live exceptions and controls; technical details are disclosed.
    page.evaluate("""()=>{el._zones.find(z=>z.key==='bed').behaviors=[{id:'motion',type:'motion',enabled:true,motion_entity:'binary_sensor.presence'}];el._render()}""")
    page.evaluate("""state('light.virtual_bed','on',{scheme_period:'Evening',scheme_brightness:45,scheme_kelvin:3000,scheme_override_active:true,scheme_override_attributes:['brightness'],occupancy_suspended_seconds:120,output_verification:{'light.bulb':{status:'failed'}},last_error:'Output mismatch',desired_state:'off',sleep_fade_active:true,sleep_fade_status:'running',sleep_fade_remaining_seconds:42,last_fade_decisions:{'light.bulb':{direction:'off',method:'hybrid'}},last_gesture_decisions:{input:{at:new Date().toISOString(),method:'software'}},recent_activity:[{event:'desired_state',reason:'physical',at:new Date().toISOString()},{event:'target_command_ok',at:new Date().toISOString()}]})""")
    summary=page.locator('[data-live-zone=bed]');disclosure=page.locator('#overview-connections-bed');diagnostics=page.locator('[data-live-detail-zone=bed]')
    assert not disclosure.evaluate('e=>e.open') and diagnostics.is_hidden()
    assert bed.locator('[data-control-state]').inner_text()=='ZAP'
    assert '45%' in summary.inner_text() and 'Output mismatch' in summary.inner_text() and 'failed' not in summary.inner_text()
    assert summary.locator('[data-live-action=resume-scheme]').is_visible()
    assert summary.locator('[data-live-action=occupancy-resume]').is_visible()
    assert page.locator('[data-sleep-zone=bed] [data-action=cancel-sleep]').is_visible()
    assert page.locator('[data-live-key=bed] [data-action=zone-history]').is_visible()
    assert summary.locator('.compact-activity').is_visible()
    assert on(bed).is_enabled(), 'ON can still interrupt pending OFF/fade'
    summary.locator('[data-live-action=resume-scheme]').click();assert page.evaluate("calls.at(-1).type.endsWith('/resume_scheme')")
    summary.locator('[data-live-action=occupancy-resume]').click();assert page.evaluate("calls.at(-1).type.endsWith('/suspend_occupancy')&&calls.at(-1).minutes===0")
    page.locator('[data-sleep-zone=bed] [data-action=cancel-sleep]').click();assert page.evaluate("calls.at(-1).type.endsWith('/cancel_sleep_fade')")
    disclosure.locator('summary').click();assert diagnostics.is_visible()
    assert 'light.bulb' in diagnostics.inner_text() and 'software' in diagnostics.inner_text() and 'failed' in diagnostics.inner_text()
    page.evaluate("state('light.bulb','unavailable',{})");assert disclosure.evaluate('e=>e.open')
    assert diagnostics.locator('.live-output .state-dot.unavailable').is_visible()
    assert disclosure.locator('.connection').count()>0 and disclosure.locator('.live-connection-count').is_visible()
    disclosure.locator('summary').click();assert diagnostics.is_hidden()
    page.evaluate("""state('light.bulb','on',{});state('light.virtual_bed','on',{desired_state:'on',scheme_override_active:false,scheme_override_attributes:[],occupancy_suspended_seconds:0,output_verification:{},last_error:null,sleep_fade_active:false,sleep_fade_status:'idle',sleep_fade_remaining_seconds:0,active_profile:'evening',occupancy_current_timeout:30,scheme_period:'Evening',scheme_brightness:45,scheme_kelvin:3000})""")
    # Clear the deliberately injected error for representative preview images.
    page.evaluate("el._controlErrors.clear();el._updateControls()")
    # Themes with real HA-like variables; test widths and status contrast of new controls.
    for theme,vars in [('light',{'--primary-text-color':'#212121','--secondary-text-color':'#616161','--primary-background-color':'#fafafa','--secondary-background-color':'#f0f0f0','--card-background-color':'#ffffff','--divider-color':'#dadada','--primary-color':'#0277bd','--error-color':'#b00020'}),('dark',{'--primary-text-color':'#e6e6e6','--secondary-text-color':'#b0b0b0','--primary-background-color':'#151719','--secondary-background-color':'#292c31','--card-background-color':'#222529','--divider-color':'#494c50','--primary-color':'#80c9f8','--error-color':'#ff8484'})]:
        page.evaluate('''vars=>{for(const [k,v] of Object.entries(vars))document.body.style.setProperty(k,v);}''',vars)
        page.set_viewport_size({'width':1400,'height':1100});page.locator('.editor').evaluate('(e)=>{e.scrollTop=0}');assert page.locator('.zone-card').first.evaluate('(e)=>e.getBoundingClientRect().height<400');page.screenshot(path=str(root/f'dashboard_regression_cs_{theme}.png'))
        page.set_viewport_size({'width':390,'height':844});assert page.locator('.editor').evaluate('(e)=>e.scrollWidth<=e.clientWidth+2');assert on(bed).evaluate('(e)=>e.getBoundingClientRect().width>=44 && e.getBoundingClientRect().height>=44');page.locator('.editor').evaluate('(e)=>{e.scrollTop=0}');page.screenshot(path=str(root/f'dashboard_regression_cs_{theme}_mobile.png'))
        page.set_viewport_size({'width':320,'height':800});assert page.locator('.editor').evaluate('(e)=>e.scrollWidth<=e.clientWidth+2')
    page.set_viewport_size({'width':1400,'height':1000})
    # Czech shared-rule editor: stable field key, not translated text.
    page.locator('[data-global=rules]').first.click();page.locator('[data-action=new-rule]').click();choose_value(page.locator('[data-rule-field=type]'), 'entity');choose_value(page.locator('[data-rule-field=entity_id]'), 'binary_sensor.presence');choose_value(page.locator('[data-rule-field=action]'), 'scene');choose_value(page.locator('[data-rule-field=scene_entity]'), 'scene.evening');rule=page.evaluate('el._sharedRules[el._editRule]');assert rule['trigger']['entity_id']=='binary_sensor.presence' and rule['action']['scene_entity']=='scene.evening',rule
    assert not errors,errors
    page.evaluate("""()=>{
        const panel=document.querySelector('lightlayer-panel');
        panel._mode='activity';
        panel._activityEntry=panel._entryId;
        panel._activity={events:[],zones:[{name:'<b>Hall</b>',output_feedback:{
            'light.test':{median_ms:250,samples:2,sequences:3,retries:1,failed:1,
                          unavailable:0,cancelled:0,already_matched:0,untimed:0}
        }}]};
        panel._render();
    }""")
    feedback = page.locator('[data-output-feedback]')
    feedback.locator('summary').click()
    assert '250 ms' in feedback.inner_text() and '2/3' in feedback.inner_text()
    assert '<b>Hall</b>' in feedback.inner_text()
    # Drag across more rows than fit in the mobile list.
    page.reload()
    load_panel()
    page.set_viewport_size(dict(width=360,height=800))
    page.evaluate('''()=>{
      el._hass.user={id:'mobile'};
      el._entry.managed_lights=Array.from({length:14},(_,i)=>({...el._zones[0],key:'zone'+i}));
      el._entry.entity_areas=Object.fromEntries(el._zones.map(z=>[z.key,z.key]));
      el._render();
    }''')
    handles.first.evaluate("e=>e.scrollIntoView({block:'center'})");box=page.locator('.editor').bounding_box()
    grip=handles.first.bounding_box()
    page.mouse.move(grip['x']+16,grip['y']+16)
    page.mouse.down()
    page.mouse.move(grip['x']+16,box['y']+box['height']-6,steps=6)
    page.wait_for_function("el.shadowRoot.querySelector('.editor').scrollTop>350||window.scrollY>350")
    page.mouse.up()
    assert headings.first.inner_text()!='zone0'

    page.evaluate('localStorage.clear()')
    page.reload()
    load_panel()
    assert not page.locator('[data-action=diagnose]').count()
    page.evaluate('''()=>{
      window.oldHass=el._hass;
      el._hass={...oldHass,user:{is_admin:true},callWS:async m=>{
        if(m.type==='lightlayer/conflicts')return {status:'available',automations:[
          {automation:'automation.desk',targets:[{entity:'light.bulb'}]},
          {automation:'automation.other',targets:[{entity:'switch.relay'}]}]};
        if(m.type==='lightlayer/activity')return {events:[{zone:'bed',rule:'Desk',event:'rule_triggered'},
          ...['input_callback_received','input_received','output_dispatched','output_state_reported'].map((event,i)=>({
            event,zone:'bed',press_id:'example',offset_ms:i*50,operation:'turn_on',state:'on',light:'light.bulb'})),
          {zone:'relay',rule:'OtherZone',event:'rule_triggered'}],zones:[]};
        return oldHass.callWS(m);
      }};
      el._render();
    }''')
    page.set_viewport_size({'width':320,'height':800})
    page.locator('[data-action=diagnose][data-key=bed]').first.click()
    diagnostic=page.locator('[data-diagnostics]')
    assert diagnostic.locator('select').input_value()=='bed'
    assert diagnostic.evaluate('e=>e.scrollWidth<=e.clientWidth+2')
    assert 'Desk' in diagnostic.text_content() and 'OtherZone' not in diagnostic.text_content()
    trends=diagnostic.locator('[data-response-trends]')
    trends.locator('summary').first.click()
    assert '150 ms' in trends.inner_text()
    trends.locator('[data-trend] summary').click()
    assert 'Odezva HA' in trends.inner_text()
    assert diagnostic.evaluate('e=>e.scrollWidth<=e.clientWidth+2')
    diagnostic.locator('[data-scan]').click()
    assert 'automation.desk' in diagnostic.inner_text() and 'automation.other' not in diagnostic.inner_text()
    diagnostic.locator('select').select_option('relay')
    assert 'OtherZone' in diagnostic.text_content()
    assert not diagnostic.locator('[data-tool=suite]').count()
    diagnostic.locator('[data-close]').click()
    page.evaluate("()=>{el._dirty=true;window.lastDraft=el._draft;el._diagnose()}")
    assert diagnostic.locator('select').input_value()=='relay'
    assert diagnostic.locator('[data-tool=inputs]').is_disabled()
    diagnostic.locator('[data-close]').click()
    assert page.evaluate('el._draft===lastDraft&&el._dirty&&!services.length')
    page.evaluate("()=>{el._dirty=false;el._diagnose('bed')}")
    diagnostic.locator('[data-tool=inputs]').click()
    assert page.evaluate("el._zoneKey==='bed'&&el._mode==='zone'&&!el._learning&&!services.length")
    page.locator('#lightlayer-inputs').wait_for()
    page.evaluate('()=>{el._hass=oldHass;el._render()}')
    page.set_viewport_size({'width':1400,'height':1000})
    page.set_viewport_size({'width':1400,'height':1000})
    page.locator('.editor').evaluate('e=>e.scrollTop=0')
    # Household slider survives a fresh HA state while being adjusted, and a
    # deferred commit is rejected if the entity becomes unavailable.
    page.close();page=browser.new_page(viewport={'width':700,'height':650});page.set_default_timeout(10000);page.on('pageerror',lambda e: errors.append(str(e)))
    page.set_content('<lightlayer-household-card></lightlayer-household-card>');page.add_script_tag(content=frontend_script('household-card.js'))
    page.evaluate("""states=>{window.card=document.querySelector('lightlayer-household-card');window.services=[];card.setConfig({entities:['light.virtual_bed','light.virtual_relay','light.bulb']});card.hass={states,callService:async(...a)=>services.push(a)};window.state=(id,value,attrs)=>{const prev=card._hass.states[id];card.hass={...card._hass,states:{...card._hass.states,[id]:{state:value,attributes:{...prev.attributes,...attrs}}}}};}""",states)
    slider=page.locator('input[data-id="light.virtual_bed"]');slider.wait_for();slider.evaluate("x=>{x.value='64';x.dispatchEvent(new Event('input',{bubbles:true}))}")
    page.evaluate("state('light.virtual_bed','on',{brightness:140})");assert slider.input_value()=='64'
    slider.evaluate("x=>x.dispatchEvent(new Event('change',{bubbles:true}))");page.wait_for_function("services.length===1");assert page.evaluate('services[0]')==['light','turn_on',{'entity_id':'light.virtual_bed','brightness_pct':64}]
    slider.evaluate("x=>{x.value='95';x.dispatchEvent(new Event('input',{bubbles:true}))}");page.evaluate("state('light.virtual_bed','unavailable',{observed_state:'unknown'})");slider.evaluate("x=>x.dispatchEvent(new Event('change',{bubbles:true}))");assert page.evaluate('services.length')==1;assert slider.is_disabled()
    assert page.locator('button.power[data-id="light.bulb"]').is_disabled();assert page.locator('button.more[data-id="light.bulb"]').is_disabled()
    assert not errors,errors
    page.close()
    # Documentation images use the same clean sample fixture, rendered in the
    # actual UI language with localized example room names (not translated IDs).
    names={'en':['Bedroom','Kitchen','Hallway','Living room','Entryway','Office'],
           'cs':['Ložnice','Kuchyně','Chodba','Obývací pokoj','Předsíň','Pracovna']}
    # Keep the error cases in the tests above, but show working lights in the guide.
    demo_states = dict(states)
    for key, bulb, brightness in [('missing', 'light.missing_bulb', 64), ('stale', 'light.other', 200)]:
        demo_states['light.virtual_'+key] = virtual(key, 'on', 'on', ['brightness'], brightness=brightness)
        demo_states[bulb] = {'state':'on','attributes':{'brightness':brightness,'supported_color_modes':['brightness']}}
    for locale,heading,first in [('en','Lighting overview','Bedroom'),('cs','Přehled osvětlení','Ložnice')]:
        sample=json.loads(json.dumps(data))
        for bulb in ('light.missing_bulb', 'light.other'):
            sample['entity_meta'][bulb] = {'platform':'mqtt','name':bulb}
        for zone,name in zip(sample['entries'][0]['managed_lights'],names[locale]):
            zone['name']=name
        shot=browser.new_page(viewport={'width':1400,'height':1100})
        shot.set_default_timeout(10000);shot.on('pageerror',lambda e: errors.append(str(e)))
        shot.set_content('<html><body style="margin:0"><lightlayer-panel style="height:100vh"></lightlayer-panel></body></html>')
        shot.evaluate('cs=>{window.fetch=async()=>({ok:true,json:async()=>cs})}',cs)
        shot.add_script_tag(content=frontend_script())
        shot.evaluate("""([sample,states,locale])=>{const el=document.querySelector('lightlayer-panel');el.hass={locale:{language:locale},states,callWS:async()=>sample,callService:async()=>{}}}""",[sample,demo_states,locale])
        shot.get_by_role('heading',name=heading,exact=True).wait_for()
        open_lights(shot, cards=True)
        shot.locator('.zone-card').first.wait_for()
        assert first in shot.locator('.zone-card').first.inner_text()
        assert shot.locator('[data-live-control="bed"] [data-control-state]').inner_text()==('ON' if locale=='en' else 'ZAP')
        for theme,vars in [('light',{'--primary-text-color':'#212121','--secondary-text-color':'#616161','--primary-background-color':'#fafafa','--secondary-background-color':'#f0f0f0','--card-background-color':'#ffffff','--divider-color':'#dadada','--primary-color':'#0277bd','--error-color':'#b00020'}),('dark',{'--primary-text-color':'#e6e6e6','--secondary-text-color':'#b0b0b0','--primary-background-color':'#151719','--secondary-background-color':'#292c31','--card-background-color':'#222529','--divider-color':'#494c50','--primary-color':'#80c9f8','--error-color':'#ff8484'})]:
            shot.evaluate('vars=>{for(const [k,v] of Object.entries(vars))document.body.style.setProperty(k,v)}',vars)
            shot.set_viewport_size({'width':1400,'height':1100})
            shot.locator('.editor').evaluate('e=>{e.scrollTop=0}')
            shot.screenshot(path=str(root/f'dashboard_{locale}_{theme}.png'))
            shot.set_viewport_size({'width':390,'height':844})
            assert shot.locator('.editor').evaluate('e=>e.scrollWidth<=e.clientWidth+2')
            shot.locator('.editor').evaluate('e=>{e.scrollTop=0}')
            shot.screenshot(path=str(root/f'dashboard_{locale}_{theme}_mobile.png'))
        shot.close()
    assert not errors,errors
    browser.close()
    print('Overview: compact controls, reported state, live diagnostics disclosure, pending/error handling, brightness drag, relay-only, Czech rule keys and light/dark mobile passed.')
