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
    page.evaluate('''data=>{window.calls=[];window.confirm=()=>true;document.querySelector('lightlayer-panel').hass={states:{},callWS:async msg=>{window.calls.push(msg);return structuredClone(data)}}}''', {'entries':[entry],'entity_meta':{},'areas':[],'devices':[],'defaults':{'lighting_type':'auto','default_when_enabled':True,'entity_behavior':'toggle','day_start':'07:00:00','evening_start':'18:00:00','night_start':'22:00:00'},'version':'1.0.0b53'})
    page.get_by_role('heading',name='Create your first light').wait_for()
    page.screenshot(path=str(root/'first_run.png'))
    page.set_viewport_size({'width':390,'height':844})
    assert page.locator('.editor').evaluate('(e)=>e.scrollWidth<=e.clientWidth+2')
    page.get_by_role('button',name='+ Add first light',exact=True).click()
    assert page.locator('[data-field="name"]').is_visible()
    assert not page.evaluate("window.calls.some(c=>c.type.endsWith('/save_zone'))")
    # Live discovery in the wizard and editor must not mutate the draft.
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
    box=page.locator('[data-output-capabilities]')
    box.filter(has_text='2200–6000 K').wait_for()
    assert 'White temperature 1/2' in box.inner_text()
    assert 'RGB' in box.inner_text()
    page.evaluate("refreshBulbs()")
    assert page.evaluate("calls.filter(c=>c.type.endsWith('/light_capabilities')).length")==1
    page.locator('[data-action="wizard-full-editor"]').click()
    page.wait_for_function("""()=>document.querySelector('lightlayer-panel').shadowRoot
        .querySelector('[data-tuning="light.rgb"][data-tune-key="kelvin_offset"]')?.disabled""")
    assert page.evaluate("calls.filter(c=>c.type.endsWith('/light_capabilities')).length")==1
    assert page.locator('[data-tuning="light.white"][data-tune-key="kelvin_offset"]').is_enabled()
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
    cap.evaluate("e=>{for(let p=e;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true}")
    assert 'Unsupported' in cap.locator('option').first.inner_text()
    cap.select_option('yes')
    assert page.evaluate("panel._draft.per_light['light.rgb'].cap_temperature") is True
    assert page.locator('[data-tuning="light.rgb"][data-tune-key="kelvin_offset"]').is_enabled()
    page.locator('[data-action="reset-capabilities"]').click()
    assert page.evaluate("panel._draft.per_light['light.rgb']")=={'kelvin_offset':100,'role':'ambient'}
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
    assert not page.evaluate("calls.some(c=>c.type.endsWith('/save_zone'))")
    assert not page.evaluate("calls.some(c=>c.type.endsWith('/save_zone'))")
    assert not errors, errors
    browser.close()
    print('First-run UI: checklist, mobile, new light editor, no unintended save passed.')
