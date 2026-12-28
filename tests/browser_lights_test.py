"""Compact managed Lights list: real DOM, live updates and scoped actions."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
from frontend_test_helpers import frontend_script, open_lights

root=Path(__file__).resolve().parents[1]
lights=[{'key':'a','name':'Ceiling','lights':['light.a'],'sources':[],'relay_outputs':[],'management_enabled':True},
        {'key':'b','name':'Counter','lights':[],'sources':[],'relay_outputs':['switch.b'],'management_enabled':True},
        {'key':'c','name':'Lamp','lights':['light.c'],'sources':[],'relay_outputs':[],'management_enabled':False}]
entry={'id':'demo','title':'LightLayer','managed_lights':lights,'shared_behaviors':[],'lighting_schemes':[],'revision':'r1','entity_areas':{'a':'k','b':'k','c':'r'},'light_entity_ids':{k:f'light.virtual_{k}' for k in 'abc'}}
def state(key,on,dim):return {'state':on,'attributes':{'channel':key,'observed_state':on,'desired_state':on,'supported_color_modes':['brightness' if dim else 'onoff'],**({'brightness':128} if dim and on=='on' else {})}}
states={'light.virtual_a':state('a','on',True),'light.virtual_b':state('b','off',False),'light.virtual_c':state('c','off',True),'light.a':state('a','on',True),'switch.b':state('b','off',False),'light.c':state('c','off',True)}
data={'entries':[entry],'areas':[{'id':'k','name':'Kitchen'},{'id':'r','name':'Living room'}],'devices':[],'entity_meta':{k:{'platform':'lightlayer' if k.startswith('light.virtual') else 'mqtt'} for k in states},'defaults':{},'version':'1.0.0b53'}
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get('LIGHTLAYER_CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None),args=['--no-sandbox']);page=browser.new_page(viewport={'width':1440,'height':900});page.set_default_timeout(10000);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.set_content('<lightlayer-panel style="height:100vh"></lightlayer-panel>');page.add_script_tag(content=frontend_script())
    page.evaluate('''([data,states])=>{window.el=document.querySelector('lightlayer-panel');window.calls=[];window.services=[];window.allowRemove=false;window.confirm=()=>window.allowRemove;el.hass={states,callService:async(...a)=>services.push(a),callWS:async m=>{calls.push(structuredClone(m));if(m.type.endsWith('/room_scene')){if(m.operation==='save')return {room_scenes:[{...m.scene,id:'one'}],scene_version:'1'};return {rows:[],missing:['accent'],skipped:[]};}if(m.type.endsWith('/manage_lights')){const e=data.entries[0];if(m.preview)return {changed:m.light_keys.length,rows:e.managed_lights.filter(z=>m.light_keys.includes(z.key)).map(z=>({name:z.name,status:m.operation}))};if(m.operation==='remove')e.managed_lights=e.managed_lights.filter(z=>!m.light_keys.includes(z.key));else for(const z of e.managed_lights)if(m.light_keys.includes(z.key))z.management_enabled=m.operation==='enable';e.revision='r2';return {changed:m.light_keys.length,token:"batch",keys:m.light_keys};}return structuredClone(data);}};}''',[data,states])
    page.get_by_role('heading',name='Lighting overview').wait_for();assert page.locator('.sidebar [data-zone]').count()==0;assert page.locator('[data-light-row]').count()==0
    assert page.locator('.zone-card').count()==3;assert page.locator('[data-live-control]').count()==3;assert page.locator('[data-bulk-toolbar]').count()==0
    for width in [320,390,768]:
        page.set_viewport_size(dict(width=width,height=880))
        assert page.locator('[data-view-area]').first.evaluate('(n)=>n.offsetWidth>=120')
        assert page.locator('.editor').evaluate('(n)=>n.scrollWidth<=n.clientWidth+1')
    page.set_viewport_size(dict(width=1400,height=1000))
    # Hold the HA service promise, then emulate the asynchronous hardware sequence.
    # Neither indicators nor verification text may move the card/row/power control.
    def bounds(locator, command):
        return locator.evaluate("""(e,command)=>[e,e.querySelector('[data-live-control]'),e.querySelector('[data-control-command='+command+']')].map(n=>{const r=n.getBoundingClientRect();return [r.x,r.y,r.width,r.height]})""",command)
    def stable_control(locator,command):
        before=bounds(locator,command)
        indicator=locator.locator('[data-control-communication]')
        assert indicator.get_attribute('data-control-communication')=='idle'
        page.evaluate("""()=>{window.savedService=el._hass.callService;el._hass.callService=async()=>await new Promise(r=>window.finishCommand=r)}""")
        locator.locator('[data-control-command='+command+']').click()
        assert indicator.get_attribute('data-control-communication')=='pending'
        assert bounds(locator,command)==before
        page.evaluate("""()=>{const v=el._hass.states['light.virtual_a'];el.hass={...el._hass,states:{...el._hass.states,'light.virtual_a':{...v,attributes:{...v.attributes,desired_state:'off',output_sequence_running:true,output_verification:{'light.a':{status:'pending'}},recent_activity:[{event:'power_waiting_for_lights',at:new Date().toISOString()}]}}}};window.finishCommand()}""")
        page.wait_for_function("!el._controlPending.size")
        assert indicator.get_attribute('data-control-communication')=='pending'
        assert bounds(locator,command)==before
        page.evaluate("""()=>{const v=el._hass.states['light.virtual_a'];el.hass={...el._hass,callService:window.savedService,states:{...el._hass.states,'light.virtual_a':{...v,attributes:{...v.attributes,desired_state:'on',output_sequence_running:false,output_verification:{'light.a':{status:'confirmed'}}}}}}}""")
        assert indicator.get_attribute('data-control-communication')=='idle'
        assert bounds(locator,command)==before
        assert indicator.is_visible()
        indicator.locator('summary').hover()
        assert indicator.locator('.communication-popover').is_visible()
        assert 'Recent communication' in indicator.locator('.communication-popover').inner_text()
        assert 'Waiting for bulbs to reconnect' in indicator.locator('.communication-popover').inner_text()
        assert bounds(locator,command)==before
        locator.locator('[data-control-command='+command+']').hover()
        assert indicator.locator('.communication-popover').is_hidden()
    stable_control(page.locator('[data-live-key=a]'),'off')
    page.locator('[data-live-filter=on]').click();assert page.locator('[data-live-key=a]').is_visible();assert page.locator('[data-live-key=b]').is_hidden();assert page.locator('[data-live-key=c]').is_hidden()
    page.locator('[data-live-filter=all]').click();assert page.locator('[data-live-key=b]').is_visible()
    open_lights(page);assert page.locator('[data-light-row]').count()==3
    assert page.locator('[data-lights-layout=list]').evaluate('(b)=>b===b.getRootNode().activeElement')
    for width in [360,768]:
        page.set_viewport_size(dict(width=width,height=880))
        assert page.locator('.lights-tools select').first.evaluate('(n)=>n.offsetHeight>=40')
        page.locator('#settings-nav summary').press('Enter')
        page.locator('.sidebar [data-global=controllers]').press('Enter')
        active=page.locator('.sidebar [aria-current=page]')
        assert active.get_attribute('data-global')=='controllers'
        assert active.evaluate('(n)=>n===n.getRootNode().activeElement')
        assert page.locator('.sidebar').evaluate('(n)=>n.offsetHeight<=72')
        assert page.locator('.editor').evaluate('(n)=>n.clientHeight>650')
        open_lights(page)
    page.set_viewport_size(dict(width=1400,height=1000))
    toolbar=page.locator('[data-bulk-toolbar]');assert toolbar.is_hidden()
    page.locator('.sidebar [data-global=scenes]').click()
    page.locator('[data-scene-op=new]').click()
    page.locator('[data-scene-name]').fill('Film')
    page.locator('[data-scene-favorite]').check()
    page.locator('[data-scene-op=preview]').click()
    assert 'accent' in page.locator('[data-scene-result]').inner_text()
    page.locator('[data-scene-op=save]').click()
    page.get_by_text('★ Film',exact=True).click()
    page.wait_for_function("calls.some(c=>c.type.endsWith('/room_scene')&&c.operation==='apply'&&c.scene_id==='one')")
    page.evaluate('''()=>{el._hass.states['light.a'].attributes={supported_color_modes:['rgb','color_temp'],rgb_color:[12,34,56],color_mode:'rgb',brightness:51,effect_list:['Fire']};
        el._hass.states['switch.projector']={state:'off',attributes:{}}}''')
    page.evaluate('''()=>{
      el._hass.states['scene.hue']={state:'unknown',attributes:{friendly_name:'Hue scene',entities:{'light.a':{state:'on',brightness:51,rgb_color:[32,64,128]}}}};
      el._hass.states['scene.local']={state:'unknown',attributes:{controller_id:'demo',scene_id:'one'}};
      el._render();
    }''')
    page.locator('#external-scenes summary').click()
    assert page.locator('[data-scene-op=copy-ha]').count()==1
    page.locator('[data-scene-op=star]').click()
    assert page.evaluate("el._sceneStars().ids.has('scene.hue')")
    before=page.evaluate('services.length')
    page.locator('[data-scene-op=copy-ha]').click()
    assert page.evaluate("el._sceneEdit.targets.a.outputs['light.a'].rgb")=='#204080'
    assert page.evaluate("Object.keys(el._sceneEdit.targets)")==['a']
    page.locator('[data-scene-op=cancel]').click()
    assert page.evaluate('services.length')==before
    page.evaluate("window.allowRemove=true")
    page.locator('[data-scene-op=activate-ha]').click()
    assert page.evaluate("services.at(-1)")==['scene','turn_on',{'entity_id':'scene.hue'}]
    page.evaluate("window.allowRemove=false;services.pop()")
    page.locator('[data-scene-op=targeted]').click()
    page.locator('[data-scene-name]').fill('Cinema')
    field=page.locator('[data-multi=scene]')
    search=field.get_by_role('combobox')
    search.click()
    scope=lambda value:field.locator(f'[data-value="{value}"]')
    scope('area:k').click()
    assert page.locator('[data-plan-zone]').count()==2
    assert scope('area:k').get_attribute('aria-selected')=='true'
    scope('light:a').click()
    assert page.locator('[data-plan-zone]').count()==2
    search.fill('Lamp')
    search.press('Enter')
    assert page.locator('[data-plan-zone]').count()==3
    assert field.locator('.ms-chip').count()==3
    assert search.input_value()=='Lamp'
    original_size=page.viewport_size
    search.fill('')
    page.set_viewport_size({'width':390,'height':780})
    # The viewport changes before Chromium delivers the resize event to the popup.
    page.wait_for_function('''() => {
        const menu=el.shadowRoot.querySelector('[data-multi="scene"] .ms-menu');
        return innerWidth===390 && menu.getBoundingClientRect().width<=innerWidth;
    }''',timeout=2500)
    menu_bounds=field.locator('.ms-menu').bounding_box()
    assert 0<=menu_bounds['x'] and menu_bounds['x']+menu_bounds['width']<=390
    assert 0<=menu_bounds['y'] and menu_bounds['y']+menu_bounds['height']<=780
    page.set_viewport_size(original_size)
    search.press('Escape')
    assert search.get_attribute('aria-expanded')=='false'
    search.click()
    scope('all').click()
    assert scope('light:c').get_attribute('aria-selected')=='false'
    assert field.locator('.ms-chip').count()==1
    assert page.locator('[data-plan-zone]').count()==3
    page.locator('[data-scene-name]').click()
    assert not field.get_by_role('listbox').is_visible()
    field.locator('[data-remove=all]').click()
    assert not page.locator('[data-plan-field=priority]').count()
    page.locator('[data-plan-zone=a] [data-plan-target]').check()
    page.locator('[data-plan-zone=b] [data-plan-target]').check()
    page.locator('[data-plan-field=preset]').select_option('party')
    assert page.evaluate("el._sceneEdit.targets.a.outputs['light.a'].rgb")=='#da42ff'
    assert page.evaluate("el._sceneEdit.targets.b.mode")=='on'
    assert page.evaluate('services.length')==before
    page.locator('[data-plan-zone=b] [data-plan-field=mode]').select_option('off')
    page.locator('[data-scene-op=capture-one][data-id=a]').click()
    assert page.evaluate("el._sceneEdit.targets.b.mode")=='off'
    page.locator('[data-scene-op=capture]').click()
    assert page.evaluate("el._sceneEdit.targets.a.outputs['light.a'].rgb")=='#0c2238'
    page.locator('#scene-bulbs-a summary').click()
    page.locator('[data-plan-bulb] [data-plan-field=rgb]').first.fill('#2244ff')
    page.locator('#scene-automation summary').click()
    page.locator('[data-plan-field=expose_switch]').check()
    source=page.locator('[data-plan-field=source]')
    source.fill('switch.projector')
    source.press('Tab')
    page.locator('[data-plan-field=on_start]').fill('automation.cinema_start')
    page.locator('[data-plan-field=on_end]').fill('automation.cinema_end')
    page.locator('[data-scene-op=save]').click()
    page.wait_for_function("calls.some(c=>c.operation==='save'&&c.scene?.name==='Cinema')")
    draft=page.evaluate("calls.filter(c=>c.operation==='save').at(-1).scene")
    assert draft['expose_switch'] is True
    assert draft['targets']['a']['outputs']['light.a']['rgb']=='#2244ff'
    assert draft['targets']['b']['mode']=='off'
    assert 'priority' not in draft and draft['scope']=='custom'
    page.evaluate('''()=>{const old=el._hass.callWS;el._hass.callWS=async m=>{
      if(m.operation==='apply'&&!m.conflict_choice)return {conflicts:{'1:a':{scene:'Quiet',light:'Ceiling',priority:90}},scene_id:'one',available:1};
      return old(m)}}''')
    for action in ['dismiss','override']:
        page.locator('[data-scene-op=apply]').click()
        dialog=page.locator('[data-scene-warning]')
        dialog.wait_for()
        assert 'Quiet' in dialog.inner_text() and 'Ceiling' in dialog.inner_text()
        assert dialog.locator('[data-scene-op=available]').is_visible()
        dialog.locator(f'[data-scene-op={action}]').click()
        dialog.wait_for(state='hidden')
    assert page.evaluate("calls.filter(c=>c.conflict_choice).map(c=>c.blockers)")==[['1:a']]
    assert draft['source']=='switch.projector' and draft['on_end']=='automation.cinema_end'
    page.locator('[data-scene-op=edit]').click()
    page.set_viewport_size({'width':360,'height':800})
    assert page.locator('.editor').evaluate('(e)=>e.scrollWidth<=e.clientWidth+2')
    page.locator('[data-scene-op=cancel]').click()
    page.evaluate('''()=>{
      el._entry.room_scenes.push({id:'two',name:'Quiet',priority:90,scope:['area:k','light:c'],targets:{},default:{mode:'white'}});
      const old=el._hass.callWS;
      el._hass.callWS=async m=>{
        if(m.operation!=='reorder')return old(m);
        calls.push(m);
        return {room_scenes:el._entry.room_scenes.map(s=>({...s,priority:100-m.order.indexOf(s.id)})),scene_version:'2'};
      };
      el._render();
    }''')
    order=page.locator('[data-scene-op=order]')
    order.click()
    grips=page.locator('[data-grip]')
    assert page.locator('.yielded').count()==2
    assert page.locator('.editor').evaluate('(e)=>e.scrollWidth<=e.clientWidth+2')
    grips.last.press('ArrowUp')
    assert 'Cinema' in page.locator('[data-rank]').first.inner_text()
    assert '→ Cinema' in page.locator('.yielded').first.inner_text()
    page.locator('[data-cancel-order]').click()
    order.click()
    assert 'Quiet' in page.locator('[data-rank]').first.inner_text()
    grips.first.scroll_into_view_if_needed()
    a,b=grips.first.bounding_box(),grips.last.bounding_box()
    page.mouse.move(a['x']+12,a['y']+12)
    page.mouse.down()
    page.mouse.move(b['x']+12,b['y']+12,steps=10)
    page.mouse.up()
    assert 'Cinema' in page.locator('[data-rank]').first.inner_text()
    assert not page.evaluate("calls.some(c=>c.operation==='reorder')")
    page.locator('[data-save-order]').click()
    assert page.evaluate("calls.filter(c=>c.operation==='reorder').map(c=>c.order)")==[['one','two']]
    page.set_viewport_size({'width':1400,'height':1000})
    open_lights(page)
    row=lambda k:page.locator(f'[data-light-row="{k}"]')
    assert row('b').locator('.control-brightness').is_hidden();assert row('a').locator('[data-control-brightness]').is_visible();assert row('a').locator('[role=switch]').get_attribute('aria-checked')=='true';assert row('c').locator('[role=switch]').is_enabled()
    def meter(key):
        return row(key).locator('.bulb-meter:visible').evaluate('svg=>[getComputedStyle(svg).color,getComputedStyle(svg.querySelector(".bulb-fill")).clipPath]')
    assert meter('c')[1]=='inset(100% 0px 0px)',meter('c')
    assert meter('b')[1]==meter('c')[1]
    page.evaluate("()=>{Object.assign(el._hass.states['light.a'].attributes,{rgb_color:[12,34,56],color_mode:'rgb'});el._updateControls()}")
    assert meter('a')==['rgb(55, 155, 255)','inset(50% 0px 0px)'],meter('a')
    page.evaluate("()=>{el._hass.states['light.a'].attributes.color_mode='color_temp';el._updateControls()}")
    assert meter('a')[0]=='rgb(255, 196, 64)'
    control=row('a').locator('[data-control-brightness]')
    control.evaluate("x=>{x.value='75';x.dispatchEvent(new Event('input',{bubbles:true}))}")
    assert meter('a')[1]=='inset(25% 0px 0px)'
    assert page.evaluate('services.length')==0
    control.evaluate("x=>x.dispatchEvent(new Event('blur'))")
    stable_control(row('a'),'power')
    row('a').locator('[role=switch]').click();assert page.evaluate('services.at(-1)')==['light','turn_off',{'entity_id':'light.virtual_a'}];assert row('a').locator('[role=switch]').get_attribute('aria-checked')=='true'
    slider=row('a').locator('[data-control-brightness]');slider.evaluate("x=>{x.value='77';x.dispatchEvent(new Event('input',{bubbles:true}));x.dispatchEvent(new Event('change',{bubbles:true}))}");page.wait_for_function("services.length===2");assert page.evaluate('services.at(-1)')==['light','turn_on',{'entity_id':'light.virtual_a','brightness_pct':77}]
    page.locator('[data-select-area=k]').check();assert toolbar.is_visible();assert '2 selected' in toolbar.inner_text();assert toolbar.locator('[data-bulk-operation]').evaluate_all('xs=>xs.map(x=>x.dataset.bulkOperation)')==['on','off','enable','disable','remove']
    page.locator('[data-bulk-operation=disable]').click()
    assert 'Enabled → paused' in page.locator('[data-batch-summary]').inner_text()
    assert page.evaluate("!calls.some(x=>x.type.endsWith('/manage_lights')&&!x.preview)")
    page.locator('[data-batch-apply]').click();page.wait_for_function("calls.some(x=>x.type.endsWith('/manage_lights')&&x.operation==='disable')");page.wait_for_function("el._zones.filter(z=>z.management_enabled===false).length===3");assert row('a').locator('[role=switch]').is_enabled();assert page.evaluate("calls.find(x=>x.operation==='disable').light_keys.sort()") == ['a','b']
    assert page.locator('[data-batch-undo]').is_visible()
    page.locator('[data-bulk-operation=remove]').click();page.locator('[data-batch-cancel]').click()
    assert page.evaluate("!calls.some(x=>x.operation==='remove'&&!x.preview)")
    page.locator('[data-clear-selection]').click();assert toolbar.is_hidden()
    page.locator('[data-lights-query]').fill('Lamp');assert page.locator('[data-light-row]:visible').count()==1;page.locator('[data-select-matching]').check();assert '1 selected' in toolbar.inner_text()
    page.locator('[data-lights-query]').fill('');assert row('c').locator('[data-select-light]').is_checked();assert not row('a').locator('[data-select-light]').is_checked()
    page.set_viewport_size({'width':390,'height':844});assert page.locator('.editor').evaluate('e=>e.scrollWidth<=e.clientWidth+2');page.screenshot(path=str(root/'lights_list_mobile.png'))
    page.set_viewport_size({'width':1440,'height':900});page.screenshot(path=str(root/'lights_list.png'))
    page.evaluate('window.allowRemove=true');page.locator('[data-bulk-operation=remove]').click();page.locator('[data-batch-apply]').click();page.wait_for_function("el._zones.length===2");assert toolbar.is_hidden();assert row('c').count()==0;assert not errors,errors
    page.set_default_timeout(3000)
    page.evaluate('''()=>{
      const old=el._hass.callWS;
      el._hass.callWS=async m=>m.type.endsWith('/room_defaults')?
        {room_defaults:[{area_id:m.area_id,...m.settings}]}:old(m);
    }''')
    page.evaluate('''()=>{
      const old=el._hass.callWS;
      el._entry.preset_revision='version';
      el._hass.callWS=async m=>{
        if(!m.type.endsWith('/light_preset'))return old(m);
        window.lastProposal=m;
        return {review:'token',changes:[{name:'Desk <x>',details:[
          {field:'fade_in',before:2,after:4,override:false},
          {field:'fade_out',before:5,after:5,override:true}]}]};
      };
    }''')
    page.set_viewport_size({'width':350,'height':800})
    page.locator('[data-action=manage-presets]').click()
    preset=page.locator('[data-preset-editor]')
    preset.locator('[data-title]').fill('Soft')
    preset.locator('details').nth(1).locator('summary').click()
    preset.locator('[data-prop=fade_in]').fill('4')
    preset.locator('[data-next]').click()
    assert page.evaluate('lastProposal.edit.settings.fade_in===4&&!lastProposal.review&&!Object.keys(lastProposal.edit.motion).length')
    assert 'Individual setting kept' in preset.inner_text() and not preset.locator('x').count()
    assert preset.evaluate('e=>e.scrollWidth<=e.clientWidth+2')
    preset.locator('[data-prop=fade_in]').fill('3')
    assert not preset.locator('[data-review]').inner_text()
    preset.locator('[data-close]').click()
    page.set_viewport_size({'width':1440,'height':900})
    page.locator('[data-action=room-defaults]').click()
    rooms=page.locator('[data-room-editor]')
    rooms.locator('[data-choice=area]').select_option('k')
    rooms.locator('[data-choice=motion_timeout]').fill('48')
    rooms.locator('[data-store]').click()
    assert page.evaluate("el._entry.room_defaults[0].motion.motion_timeout===48")
    page.evaluate("""()=>{
        el._hass.states['light.spare']=el._hass.states['light.a'];
        Object.assign(el._zones[0],{fade_in:3,per_light:{'light.a':{cap_temperature:false,kelvin_offset:100}},sources:[{kind:'entity',entity_id:'switch.old'}]});
        el._entry.light_presets=[{id:'p',name:'Standard',scheme_id:'',settings:{fade_in:1},motion:{}}];
        el._dirty=false;el._newZone();
    }""")
    start=page.locator('[data-create-from]')
    start.select_option('copy:a')
    mapping=page.locator('[data-map-id]')
    assert mapping.count()==1 and mapping.locator('option[value="light.a"]').count()==0
    use=page.locator('[data-action=light-preset-use]')
    use.click()
    assert page.evaluate('!!el._error&&!el._draft.lights.length')
    mapping.select_option('light.spare')
    use.click()
    assert page.evaluate("""el._draft.fade_in===3&&!el._draft.key&&!el._draft.name&&!el._draft.sources.length&&
        el._draft.lights[0]==='light.spare'&&el._draft.per_light['light.spare'].kelvin_offset===100&&
        !('cap_temperature' in el._draft.per_light['light.spare'])&&el._zones[0].lights[0]==='light.a'""")
    start.select_option('preset:p')
    use.click()
    assert page.evaluate("el._draft.fade_in===1&&el._draft.light_preset_id==='p'&&!el._draft.lights.length")
    page.evaluate("()=>{el._draft.fade_in=6;return el._presetAction('reset')}")
    page.evaluate("()=>el._presetAction('unlink')")
    assert page.evaluate("el._draft.fade_in===1&&!el._draft.light_preset_id")
    assert not errors,errors
    page.set_viewport_size({'width':350,'height':800})
    page.evaluate('''()=>{
      el._dirty=false;
      el._entry.lighting_schemes=[{id:'p1',name:'Evening',targets:['a'],settings:{}}];
      for(const [id,device_class] of Object.entries({'light.spare':'light','light.sibling':'light',
        'binary_sensor.motion':'motion','binary_sensor.occupied':'occupancy','binary_sensor.door':'door',
        'event.key':'button','event.bound':'button','switch.relay':'switch'})){
        el._entityMeta[id]={area_id:'k',platform:'mqtt'};
        el._hass.states[id]={state:'off',attributes:{device_class,friendly_name:id}};
      }
      el._zones[0].sources=[{kind:'event',entity_id:'event.bound'}];
      const old=el._hass.callWS;
      el._hass.callWS=async m=>m.type.endsWith('/light_capabilities')?
        {lights:{[m.entity_ids[0]]:{available:true,brightness:true,color_temperature:false}}}:old(m);
      el._newZone();
      window.serviceCount=services.length;
    }''')
    discover=page.locator('[data-action=discover-lights]')
    dialog=page.locator('[data-discover]')
    discover.click()
    assert not dialog.locator('[data-output] option[value="light.a"],[data-output] option[value="light.virtual_b"]').count()
    dialog.locator('[data-output]').select_option('light.spare')
    assert dialog.locator('[data-room]').input_value()=='k'
    assert dialog.locator('[data-scheme]').input_value()=='p1'
    assert 'Dimming' in dialog.locator('[data-caps]').inner_text()
    assert dialog.locator('[value="event.bound"]').is_disabled()
    assert not dialog.locator('[value="binary_sensor.door"]').count()
    assert dialog.evaluate('e=>e.scrollWidth<=e.clientWidth+2')
    dialog.locator('[data-room]').select_option('r')
    assert not dialog.locator('[data-pick=sensor]').count()
    dialog.locator('[data-cancel]').click()
    assert page.evaluate('!el._draft.lights.length&&!el._draft.name')
    discover.click()
    dialog.locator('[data-output]').select_option('light.spare')
    dialog.locator('[data-name]').fill('Ceiling')
    for eid in ['binary_sensor.motion','binary_sensor.occupied','event.key']:
        dialog.locator(f'[data-pick][value="{eid}"]').check()
    page.evaluate("el._hass.states['light.spare'].state='unavailable'")
    dialog.locator('[data-accept]').click()
    assert dialog.is_visible() and page.evaluate('!el._draft.lights.length')
    page.evaluate("el._hass.states['light.spare'].state='off'")
    dialog.locator('[data-accept]').click()
    assert page.evaluate('''()=>{const d=el._draft;return d.name==='Ceiling'&&d.lights.join()==='light.spare'&&
      d.area_id==='k'&&d.scheme_id==='p1'&&d.sources[0].entity_id==='event.key'&&!d.relay_outputs.length&&
      d.behaviors[0].motion_timeout===48&&d.behaviors[0].motion_additional[0]==='binary_sensor.occupied'&&services.length===serviceCount;}''')
    assert not errors,errors
    browser.close();print('Lights: collapsed navigation, capability-based controls, selection, scoped bulk actions, confirmation, filter and mobile passed.')
