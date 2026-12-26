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
      entry.managed_lights=[{name:'Desk',key:'desk',lights:['light.desk']}];
      p.hass={states:{},callWS:async()=>structuredClone({entries:[entry]})};
    }""",entry)
    page.locator('.zone-button[data-global=rules]').click()
    page.locator('[data-action=new-rule]').click()
    def field(name):
        return page.locator('[data-rule-field="'+name+'"]')
    page.evaluate("panel._hass.states['input_number.limit']={state:'25',attributes:{}}")
    field('type').select_option('numeric')
    page.locator('[data-threshold-mode]').select_option('entity')
    field('threshold').select_option('input_number.limit')
    assert page.evaluate('panel._sharedRules[0].trigger.threshold') == 'input_number.limit'
    page.locator('[data-threshold-mode]').select_option('fixed')
    assert page.evaluate('panel._sharedRules[0].trigger.threshold') == 10
    page.evaluate("""() => {
        panel._hass.states['sensor.garden']={state:'10', attributes:{}};
        panel._sharedRules[0].when.conditions=[{type:'numeric',entity_id:'sensor.garden',compare:'above',threshold:5}];
        panel._render();
    }""")
    page.locator('[data-threshold-mode="0"]').select_option('entity')
    page.locator('[data-if-key="threshold"]').select_option('input_number.limit')
    assert page.evaluate('panel._sharedRules[0].when.conditions[0].threshold') == 'input_number.limit'
    field('type').select_option('media')
    page.get_by_text('Playback options',exact=True).click()
    field('restore').select_option('true')
    field('debounce').fill('2')
    field('debounce').press('Tab')
    field('media_source').fill('TV')
    field('media_source').press('Tab')
    assert page.evaluate('panel._sharedRules[0].trigger')==dict(type='media',playback='playing',restore=True,debounce=2,media_source='TV',entity_id='')
    field('playback').select_option('off')
    assert not field('restore').count()
    assert not errors,errors
    browser.close()
