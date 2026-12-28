"""First-run, empty and configured controller checks against mocked HA."""
from frontend_test_helpers import frontend_script
import json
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
    page.evaluate('''data=>{window.calls=[];window.confirm=()=>true;document.querySelector('lightlayer-panel').hass={states:{},callWS:async msg=>{window.calls.push(msg);return structuredClone(data)}}}''', {'entries':[entry],'entity_meta':{},'areas':[],'devices':[],'defaults':{'lighting_type':'auto','default_when_enabled':True,'entity_behavior':'toggle','day_start':'07:00:00','evening_start':'18:00:00','night_start':'22:00:00'},'version':'1.0.0b53'})
    page.get_by_role('heading',name='Create your first light').wait_for()
    page.screenshot(path=str(root/'first_run.png'))
    page.set_viewport_size({'width':390,'height':844})
    assert page.locator('.editor').evaluate('(e)=>e.scrollWidth<=e.clientWidth+2')
    page.get_by_role('button',name='+ Add first light',exact=True).click()
    assert page.locator('[data-field="name"]').is_visible()
    assert not page.evaluate("window.calls.some(c=>c.type.endsWith('/save_zone'))")
    # Both editors share the same passive power and control diagram.
    page.evaluate('''() => {
        const panel=document.querySelector('lightlayer-panel');
        panel._wizardStep=1;
        panel._draft.lighting_type='auto';
        panel._render();
    }''')
    diagram=page.locator('.wiring-preview')
    picker=page.locator('[data-field=lighting_type]')
    assert diagram.count()==0
    for kind,label in [('SMART_RELAY_NORMAL_LIGHT','Ordinary bulb'),
                       ('SMART_LIGHT_WITH_NORMAL_SWITCH','Wall switch'),
                       ('DIRECT_CONNECT_SMART_LIGHT','stays powered'),
                       ('SMART_RELAY_SMART_LIGHT','detached mode')]:
        picker.select_option(kind)
        assert diagram.get_attribute('data-wiring')==kind and label in diagram.inner_text()
        expected={
            'SMART_RELAY_NORMAL_LIGHT':['Smart relay'],
            'SMART_RELAY_SMART_LIGHT':['Smart relay','Smart bulb']
        }.get(kind,['Smart bulb'])
        assert diagram.locator('.wire-sequence li b').all_text_contents()==expected
    page.set_viewport_size({'width':320,'height':844})
    assert diagram.evaluate('e=>e.scrollWidth<=e.clientWidth && e.getBoundingClientRect().right<=320')
    page.evaluate('''() => {
        const p=document.querySelector('lightlayer-panel');
        p._draft.relay_outputs=['switch.supply'];
        p._draft.lights=['light.white'];
        p._render();
    }''')
    keep=page.locator('[data-field=keep_relay_power]')
    keep.check()
    assert diagram.locator('.wire-number').all_text_contents()==['1','2']
    assert 'relay stays on' in diagram.inner_text()
    keep.uncheck()
    assert 'cuts power' in diagram.inner_text()
    page.evaluate("document.querySelector('lightlayer-panel')._draft.lights=[]")
    picker.select_option('auto')
    assert diagram.get_attribute('data-wiring')=='SMART_RELAY_NORMAL_LIGHT'
    assert 'Suggested setup' in diagram.inner_text()
    page.evaluate("document.querySelector('lightlayer-panel')._draft.relay_outputs=[]")
    page.set_viewport_size({'width':390,'height':844})
    # Live discovery in the wizard and editor must not mutate the draft.
    prior_requests=page.evaluate("calls.filter(c=>c.type.endsWith('/light_capabilities')).length")
    page.evaluate("""() => {
      const p=window.panel=document.querySelector('lightlayer-panel');
      const original=p._hass.callWS;
      window.online=true;
      window.refreshBulbs=()=>{
        p.hass={...p._hass,states:{
          'light.white':{state:online?'off':'unavailable',attributes:{supported_color_modes:['color_temp']}},
          'light.rgb':{state:'on',attributes:{supported_color_modes:['rgb']}}
        },callWS:async msg=>{
          if(msg.type!=='lightlayer/light_capabilities')return original(msg);
          calls.push(msg);
          return {lights:{
            'light.white':{available:online,on_off:true,brightness:true,color_modes:['color_temp'],
              color_temperature:online?true:null,min_color_temp_kelvin:2200,max_color_temp_kelvin:6000},
            'light.rgb':{available:true,on_off:true,brightness:true,color_modes:['rgb'],rgb_color:true,color_temperature:false}
          }};
        }};
      };
      refreshBulbs();
      p._draft.lights=['light.white','light.rgb'];
      p._draft.per_light={'light.rgb':{kelvin_offset:100}};
      p._wizardStep=1;
      p._render();
    }""")
    assert diagram.get_attribute('data-wiring')=='DIRECT_CONNECT_SMART_LIGHT'
    box=page.locator('[data-output-capabilities]')
    box.filter(has_text='2200–6000 K').wait_for()
    assert 'White temperature 1/2' in box.inner_text()
    assert 'RGB' in box.inner_text()
    page.evaluate("refreshBulbs()")
    assert page.evaluate("calls.filter(c=>c.type.endsWith('/light_capabilities')).length")==prior_requests+1
    page.locator('[data-action="wizard-full-editor"]').click()
    page.wait_for_function("""()=>document.querySelector('lightlayer-panel').shadowRoot
        .querySelector('[data-tuning="light.rgb"][data-tune-key="kelvin_offset"]')?.disabled""")
    assert page.evaluate("calls.filter(c=>c.type.endsWith('/light_capabilities')).length")==prior_requests+1
    assert page.locator('[data-tuning="light.white"][data-tune-key="kelvin_offset"]').is_enabled()
    assert diagram.get_attribute('data-wiring')=='DIRECT_CONNECT_SMART_LIGHT'
    page.locator('#output-roles summary').click()
    page.locator('#role-select-0').select_option('ambient')
    page.locator('#role-select-1').select_option('ambient')
    page.evaluate("()=>{panel._draft.day_brightness=90;panel._draft.day_kelvin=6200;panel._draft.set_color_temperature=true}")
    page.locator('[data-role-key="brightness_scale"]').fill('50')
    page.locator('[data-role-key="kelvin_offset"]').fill('300')
    page.locator('[data-role-preview]').filter(has_text='45% · 6000 K').wait_for()
    assert page.locator('[data-role-preview]').inner_text().count('6000 K')==1
    assert page.evaluate("panel._draft.per_light['light.rgb'].kelvin_offset")==100
    assert not page.evaluate("calls.some(c=>c.type.endsWith('/save_zone'))")
    page.evaluate("online=false;refreshBulbs()")
    page.wait_for_function("()=>panel.shadowRoot.querySelector('[data-output-capabilities]').textContent.includes('Unavailable')")
    assert page.locator('[data-tuning="light.white"][data-tune-key="kelvin_offset"]').is_enabled()
    page.evaluate("online=true;refreshBulbs()")
    page.wait_for_function("()=>panel.shadowRoot.querySelector('[data-output-capabilities]').textContent.includes('2200–6000 K')")
    assert page.evaluate("panel._draft.per_light['light.rgb'].kelvin_offset")==100
    cap=page.locator('[data-cap-id="light.rgb"][data-cap-key="cap_temperature"]')
    edit=page.locator('[data-device-row]').filter(has=cap).locator('[data-edit-device]')
    edit.evaluate("e=>{for(let p=e;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true}")
    before=page.evaluate('[panel._draft,panel._dirty]')
    edit.click()
    cap.evaluate("e=>e.closest('details').open=true")
    cap.select_option('yes')
    assert page.locator('[data-device-dialog][open]').is_visible()
    page.keyboard.press('Escape')
    assert page.evaluate('[panel._draft,panel._dirty]')==before
    assert edit.evaluate('e=>e.getRootNode().activeElement===e')
    edit.click()
    cap.evaluate("e=>{for(let p=e;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true}")
    assert 'Unsupported' in cap.locator('option').first.inner_text()
    cap.select_option('yes')
    assert page.evaluate("panel._draft.per_light['light.rgb'].cap_temperature") is True
    assert page.locator('[data-tuning="light.rgb"][data-tune-key="kelvin_offset"]').is_enabled()
    page.locator('[data-action="reset-capabilities"]').click()
    assert page.evaluate("panel._draft.per_light['light.rgb']")=={'kelvin_offset':100,'role':'ambient'}
    page.locator('[data-device-dialog][open] [data-apply-device]').click()
    assert not page.locator('[data-action="guided-profiles"]').count()
    page.evaluate("""()=>{
      const ws=panel._hass.callWS;
      panel._hass={...panel._hass,user:{is_admin:true},callWS:async msg=>{
        if(msg.type==='lightlayer/probe'){
          calls.push(msg);
          if(msg.action==='read')return {options:{min_3:{}},advertised:{state:'off'},records:{},reference:{},suggest:{}};
          if(msg.action==='preview')return {plan_id:'p',desired:{brightness_pct:3},seconds:5};
          if(msg.action==='start'||msg.action==='status')return {state:'running',test_id:'x'};
          return {};
        }
        if(msg.type!=='lightlayer/guided_profiles')return ws(msg);
        calls.push(msg);
        return {dry_run:true,steps:['day','evening','night','off'].map(period=>({period,commands:[
          {entity:'light.white',comparison:'different',action:period==='off'?'off':'on',available:true,brightness:50,kelvin:3000}]}))};
      }};
      panel._zoneKey='room';panel._dirty=false;panel._render();
    }""")
    launch=page.locator('[data-action="guided-profiles"]')
    launch.evaluate("e=>{for(let p=e;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true}")
    launch.click()
    dialog=page.locator('[data-guided-dialog]')
    for i,verdict in enumerate(['As expected','Unexpected','Skip','As expected']):
        dialog.get_by_role('heading',name=f'{i+1}/4').wait_for()
        assert 'Would change' in dialog.inner_text()
        dialog.get_by_role('button',name=verdict,exact=True).click()
    assert 'Evening — Unexpected' in dialog.locator('textarea').input_value()
    dialog.get_by_role('button',name='Close').click()
    assert page.evaluate("calls.filter(c=>c.type.endsWith('/guided_profiles')).length")==1
    page.locator('[data-action=probe-bulb]').click()
    probe=page.locator('[data-probe-dialog]')
    probe.get_by_role('button',name='Preview').click()
    start=probe.get_by_role('button',name='Start live test')
    assert start.is_disabled()
    assert not page.evaluate("calls.some(c=>c.action==='start')")
    probe.locator('input[type=checkbox]').check()
    start.click()
    probe.get_by_role('button',name='Stop',exact=True).wait_for()
    probe.get_by_role('button',name='Close').click()
    page.wait_for_function("calls.some(c=>c.action==='stop'&&c.test_id==='x')")
    assert page.evaluate("calls.filter(c=>c.action==='start'&&c.confirm&&c.plan_id==='p').length")==1
    # Scenario suite keeps the selected output and sends only a reviewed plan ID.
    page.evaluate("""()=>{
      const ws=panel._hass.callWS;
      panel._hass.callWS=async m=>{
        if(m.type!=='lightlayer/probe')return ws(m);
        calls.push(m);
        const plan={seconds:25,initial:'off',steps:[{desired:{brightness_pct:35},seconds:10}]};
        if(m.action==='suite')return {version:'1.1.0',cases:[
          {id:'wake_off',issue:27,mode:'live',title:'Wake up and turn off',action:'Watch',expected:'OFF'},
          {id:'external',issue:42,mode:'simulation',title:'External',action:'Compare',expected:'Accept'},
          {id:'group',issue:46,mode:'manual',title:'Group',action:'Inspect',expected:'Match'},
          {id:'timing',issue:100,mode:'live',title:'Light diagnostics',action:'Measure',expected:'Compare'}],
          examples:{external:{decision:'adopt',commands:[]}}};
        if(m.action==='preview')return {...plan,plan_id:'reviewed'};
        if(m.action==='start')return {test_id:'private-run'};
        if(m.action==='status')return {...plan,state:'completed',restore:'restored',
          observations:[{label:'direct',acknowledged:150,desired:{brightness_pct:35},sent:{brightness_pct:35},reported:{brightness:89},matched:true}]};
      };
    }""")
    page.locator('[data-action=suite-open]').click()
    suite=page.locator('dialog[data-suite]')
    assert suite.get_by_role('button',name='As expected').is_disabled()
    suite.get_by_role('button',name='Preview').click()
    start=suite.get_by_role('button',name='Start live test')
    assert start.is_disabled()
    assert '35%' in suite.inner_text()
    suite.locator('input[type=checkbox]').check()
    start.click()
    suite.locator('textarea').fill('Ready')
    suite.get_by_role('button',name='As expected').click()
    assert 'Accept OFF' in suite.inner_text()
    suite.get_by_role('button',name='Skip').click()
    assert 'Manual check' in suite.inner_text()
    assert suite.evaluate('e=>e.scrollWidth<=e.clientWidth+2')
    with page.expect_download() as downloaded:
        suite.locator('#suite-export').click()
    report=downloaded.value.path().read_text()
    assert 'Ready' in report and 'private-run' not in report and 'light.' not in report
    assert page.evaluate("calls.filter(c=>c.action==='start'&&c.confirm&&c.plan_id==='reviewed').length")==1
    suite.locator('#suite-close').click()
    assert not page.evaluate("calls.some(c=>c.type.endsWith('/save_zone'))")
    assert not page.evaluate("calls.some(c=>c.type.endsWith('/save_zone'))")
    page.locator('[data-action=timing-open]').click()
    assert suite.locator('#suite-case').input_value()=='timing'
    suite.get_by_role('button',name='Preview').click()
    suite.locator('input[type=checkbox]').check()
    start.click()
    suite.get_by_text('HA ON ≤ 150 ms',exact=False).wait_for()
    suite.locator('#suite-close').click()
    page.evaluate('''()=>{
      window.editorBefore=panel._draft;window.previousStep=panel._wizardStep;
      panel._wizardStep=null;
      panel._entry.managed_lights=[{key:'office',name:'Office',lights:['light.white'],relay_outputs:[],behaviors:[],rules:[]}];
      panel._render();
    }''')
    page.locator('#settings-nav').evaluate('e=>e.open=true')
    page.locator('.sidebar [data-action=diagnose]').click()
    hub=page.locator('[data-diagnostics]')
    assert 'Read-only checks' in hub.inner_text()
    starts=page.evaluate("calls.filter(c=>c.action==='start').length")
    hub.locator('[data-tool=timing]').click()
    assert suite.locator('#suite-case').input_value()=='timing'
    assert page.evaluate("calls.filter(c=>c.action==='suite').at(-1).light_key")== "office"
    suite.locator('#suite-close').click()
    assert hub.locator('select').input_value()=='office'
    hub.locator('[data-close]').click()
    assert page.evaluate("panel._draft===editorBefore&&panel._zoneKey==='room'")
    assert page.evaluate("calls.filter(c=>c.action==='start').length")==starts
    page.evaluate("()=>{panel._entry.managed_lights=[];panel._wizardStep=previousStep;panel._render()}")
    # Editor feedback. Preview the policy separately from current registry state.
    page.evaluate("""()=>{
      panel._entry.light_entity_ids={room:'light.virtual'};
      panel._entry.visibility_policy={default:'hide',overrides:{r:'visible'}};
      panel._entry.visibility_entities=[{entity_id:'switch.power',registry_id:'r',eligible:true}];
      Object.assign(panel._draft,{lighting_type:'SMART_RELAY_SMART_LIGHT',relay_outputs:['switch.power'],
        keep_relay_power:true,day_kelvin:6200,fade_in:2,set_color_temperature:true});
      panel.addEventListener('hass-more-info',e=>window.opened=e.detail.entityId);
      panel._render();
      panel.shadowRoot.querySelectorAll('details').forEach(e=>e.open=true);
    }""")
    visibility=page.locator('[data-visibility-summary]').inner_text()
    assert 'Hide in HA' in visibility and 'Leave visible in HA' in visibility and 'Exception' in visibility
    assert page.locator('[data-power-policy] [data-field=keep_relay_power]').is_checked()
    assert page.locator('[data-scroll=relay-power-settings]').is_visible()
    for eid in ['light.virtual','light.rgb','switch.power']:
        page.locator(f'[data-more-info="{eid}"]').first.click()
        assert page.evaluate('window.opened')==eid
    assert 'No adjustable white temperature' in page.locator('[data-bulb-info="light.rgb"]').text_content()
    support=page.locator('[data-scheme-support] summary')
    assert 'White temperature — Unsupported' in support.get_attribute('title')
    assert 'White temperature — Applied' in support.get_attribute('title')
    support.evaluate("s=>s.parentElement.open=false")
    support.click()
    assert 'light.rgb' in page.locator('[data-scheme-support]').inner_text()
    summary=page.locator('[data-profile-support]')
    assert 'White temperature' in summary.inner_text()
    assert '6000 K' in summary.inner_text()
    assert page.locator('[data-field=day_kelvin]').is_enabled()
    page.evaluate("""()=>{
      const d=panel._draft;
      d.lights=['light.rgb'];
      d.per_light={'light.rgb':{cap_brightness:false,cap_transition:false}};
      panel._render();
    }""")
    page.wait_for_function("""()=>panel.shadowRoot.querySelector('[data-field=day_kelvin]').disabled""")
    for field in ('day_brightness','set_color_temperature','fade_in','fade_strategy'):
        assert page.locator('[data-field="'+field+'"]').is_disabled(),field
    assert page.locator('[data-tune-key="fade_out"]').is_disabled()
    assert 'Fades will be instant' in summary.text_content()
    assert page.evaluate('panel._draft.day_kelvin')==6200
    page.evaluate("""()=>{
      panel._draft.per_light['light.rgb'].cap_brightness=true;
      panel._render();
    }""")
    assert page.locator('[data-field=fade_strategy] option[value=native]').is_disabled()
    assert page.locator('[data-field=fade_strategy] option[value=software]').is_enabled()
    assert page.locator('[data-field=day_brightness]').is_enabled()
    assert not page.evaluate("calls.some(c=>c.type.endsWith('/save_zone'))")
    page.evaluate("""()=>{
      panel._draft.scheme_id='shared';
      panel._sharedProfiles=[{id:'shared',name:'Shared',settings:{set_color_temperature:true,fade_in:3}}];
      panel._render();
    }""")
    page.wait_for_function("""()=>panel.shadowRoot.querySelector('[data-profile-support]').textContent.includes('White temperature')""")
    assert 'Fades will be instant' in summary.text_content()
    assert page.locator('[data-field=day_brightness]').count()==0
    assert not page.evaluate("calls.some(c=>c.type.endsWith('/save_zone'))")
    # Compare rendered rows, including optional admin links, power tips and
    # translated text. Subgrid clamps surplus children into its last row.
    cs=json.loads((root/'custom_components/lightlayer/frontend/locales/cs.json').read_text())
    page.evaluate("""()=>{
      const d=panel._draft;
      d.lighting_type='SMART_RELAY_SMART_LIGHT';
      d.relay_outputs=['switch.supply'];
      d.lights=['light.rgb'];
      panel._hass.states['light.rgb'].attributes.friendly_name='Kitchen_'.repeat(12);
    }""")
    for lang,admin,step in [('en',True,1),('cs',True,None),('cs',False,1),('en',False,None),
                            ('en',True,None),('cs',True,1)]:
        page.evaluate("""([lang,admin,step,messages])=>{
          panel._hass.user={is_admin:admin};
          Object.assign(panel._locale,{language:lang,messages});
          panel._wizardStep=step;
          panel._render();
        }""",[lang,admin,step,cs if lang=='cs' else {}])
        for width in (320,768,1360):
            page.set_viewport_size({'width':width,'height':844})
            for expanded in (False,True):
                issues=page.evaluate("""expanded=>{
                  const root=panel.shadowRoot,fail=[];
                  const cards=root.querySelectorAll('.output-card');
                  if(cards.length!==2)return ['missing cards'];
                  for(const filter of root.querySelectorAll('.picker-filters'))filter.open=expanded;
                  for(const parent of root.querySelectorAll('.output-card,.list-add,.field')){
                    if(!parent.getClientRects().length)continue;
                    const rows=[...parent.children].flatMap(e=>e.matches('.picker')?[...e.children]:[e])
                      .filter(e=>e.offsetWidth&&e.offsetHeight&&getComputedStyle(e).position!=='absolute');
                    for(const [i,e] of rows.entries()){
                      const a=e.getBoundingClientRect();
                      for(const other of rows.slice(i+1)){
                        const b=other.getBoundingClientRect();
                        if(Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>1 &&
                           Math.min(a.right,b.right)-Math.max(a.left,b.left)>1)
                          fail.push([parent.className,e.className,other.className]);
                      }
                    }
                  }
                  return fail;
                }""",expanded)
                assert not issues,(lang,admin,step,width,expanded,issues)
    page.evaluate("""()=>{
      Object.assign(panel._locale,{language:'en',messages:{}});
      panel._hass.user={is_admin:false};
    }""")
    # Switch/relay pairing is draft-only and must fail closed on ambiguity.
    page.set_viewport_size({'width':320,'height':844})
    page.evaluate("""()=>{
      const p=panel,d=p._draft;
      d.name='Kitchen';
      p._zoneKey='';d.key='';
      d.lighting_type='SMART_RELAY_SMART_LIGHT';
      d.relay_outputs=[];
      d.keep_relay_power=false;
      d.sources=[];
      p._wizardStep=1;
      p._wizardGo(2);
    }""")
    assert page.evaluate('panel._wizardStep')==2
    page.evaluate("""()=>{
      const p=panel,d=p._draft;
      window.addSwitch=(id,extra={})=>{
        p._entityMeta[id]={device_id:'k',platform:'mqtt',...extra};
        p._hass.states[id]={state:'off',attributes:{}};
      };
      addSwitch('switch.kitchen');
      addSwitch('switch.kitchen_detach_relay_mode');
      addSwitch('switch.setting',{category:'config'});
      p._devices.push({id:'k',name:'Kitchen',mqtt_topic:'zigbee2mqtt/k'});
      d.sources=[{kind:'z2m_action',topic:'zigbee2mqtt/k',subtype:'toggle'}];
      p._render();
    }""")
    offer=page.locator('[data-supply-review]')
    assert 'switch.kitchen' in offer.inner_text(timeout=3000)
    assert offer.evaluate('e=>e.scrollWidth<=e.clientWidth+1 && e.getBoundingClientRect().right<=320')
    assert page.evaluate('panel._draft.relay_outputs')==[]
    page.locator('[data-action=dismiss-supply]').click()
    assert offer.count()==0
    page.evaluate('panel._wizardGo(3)')
    assert page.evaluate('panel._wizardStep')==1
    page.evaluate("""()=>{
      const p=panel,d=p._draft;
      d.lighting_type='auto';
      addSwitch('switch.kitchen_l2');
      p._hass.states['switch.kitchen_l2'].state='unavailable';
      p._wizardGo(2);
    }""")
    assert offer.count()==0
    page.evaluate("""()=>{
      const p=panel,d=p._draft;
      p._entityMeta['switch.kitchen'].name='L1';
      p._hass.states['switch.kitchen_l2'].state='off';
      d.sources[0].subtype='single_l2';
      p._render();
    }""")
    assert 'switch.kitchen_l2' in offer.inner_text(timeout=3000)
    page.evaluate("panel._hass.states['switch.kitchen_l2'].state='unavailable'")
    page.locator('[data-action=confirm-supply]').click()
    assert page.evaluate('panel._draft.relay_outputs')==[]
    page.evaluate("""()=>{
      const p=panel,d=p._draft;
      p._hass.states['switch.kitchen_l2'].state='off';
      p._entries.push({managed_lights:[{relay_outputs:['switch.kitchen_l2']}]});
      if(p._supplyCandidate())throw Error('owned');
      p._entries.pop();
      d.sources.push({...d.sources[0],subtype:'single_l1'});
      if(p._supplyCandidate())throw Error('conflicting channels');
      d.sources.pop();
      p._render();
    }""")
    page.locator('[data-supply-keep]').check()
    page.locator('[data-action=confirm-supply]').click()
    assert page.evaluate('panel._draft.relay_outputs')==['switch.kitchen_l2']
    assert page.evaluate('panel._draft.keep_relay_power')
    assert page.evaluate('panel._draft.lighting_type')=='SMART_RELAY_SMART_LIGHT'
    page.locator('[data-action=wizard-full-editor]').click()
    page.evaluate("""()=>{
      panel._draft.relay_outputs=[];
      panel._render();
    }""")
    assert offer.count()==0
    page.evaluate("""()=>{
      panel._draft.sources[0].subtype='single_l1';
      panel._render();
    }""")
    assert 'switch.kitchen' in offer.text_content(timeout=3000)
    assert not page.evaluate("calls.some(c=>c.type.endsWith('/save_zone'))")
    assert not errors, errors
    browser.close()
    print('First-run UI: checklist, mobile, new light editor, no unintended save passed.')
