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
    assert not errors, errors
    browser.close()
    print('First-run UI: checklist, mobile, new light editor, no unintended save passed.')
