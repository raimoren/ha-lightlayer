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
    entry['initial_setup']={'version':1,'state':'new','step':'welcome'}
    page.evaluate("""entry=>{
      window.calls=[];window.confirm=()=>true;
      const p=window.panel=document.querySelector('lightlayer-panel');
      p.hass={states:{},callWS:async msg=>{
        calls.push(msg);
        if(msg.type.endsWith('/initial_setup'))entry.initial_setup=msg.progress;
        return structuredClone({entries:[entry],defaults:{lighting_type:'auto'}});
      }};
    }""",entry)
    def action(name):
        page.locator('[data-action="setup-'+name+'"]').press('Enter')
    page.set_viewport_size({'width':390,'height':844})
    action('next')
    action('skip')
    page.get_by_role('heading',name='Create your first light').wait_for()
    page.evaluate("()=>{panel._loaded=false;return panel._load()}")
    assert not page.locator('#setup-guide').count()
    page.locator('#settings-nav summary').click()
    action('open')
    page.locator('[data-action="choose-backup"]').wait_for()
    action('next')
    assert page.locator('#vis-default').input_value()=='visible'
    page.locator('#starter-preset').select_option('1')
    page.locator('#starter-policy').select_option('custom')
    action('next')
    assert page.locator('[data-start-key=evening_brightness]').input_value()=='65'
    before=page.locator('#starter-curve').get_attribute('d')
    page.locator('[data-start-key=fade_in]').press('ArrowRight')
    assert page.locator('#starter-curve').get_attribute('d')!=before
    assert page.locator('#setup-guide').evaluate('e=>e.scrollWidth<=e.clientWidth+2')
    action('guided')
    assert page.evaluate("panel._draft.fade_in===2.1&&panel._starterPolicy==='custom'&&panel._draft.evening_brightness===65")
    page.locator('[data-field=name]').fill('Desk')
    action('tour')
    action('tour')
    assert page.locator('[data-field=name]').input_value()=='Desk'
    page.evaluate("()=>{panel._draft.lights=['light.desk'];panel._wizardStep=3;panel._render()}")
    page.locator('#scheme-help summary').first.click()
    page.locator('[data-example="1"]').click()
    assert page.evaluate('panel._draft.evening_brightness')==65
    assert page.evaluate("panel._entry.initial_setup.state==='completed'")
    assert not page.evaluate("calls.some(c=>/save_|turn_on|turn_off/.test(c.type))")
    assert not errors,errors
    browser.close()
