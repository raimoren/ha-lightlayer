"""Real Chromium coverage for the panel's contextual help."""
import json, os, sys, types
from pathlib import Path
from playwright.sync_api import sync_playwright
from frontend_test_helpers import frontend_script, open_light

root=Path(__file__).resolve().parents[1]
pkg=types.ModuleType('lightlayer_test');pkg.__path__=[str(root/'custom_components/lightlayer')];sys.modules[pkg.__name__]=pkg
from lightlayer_test.const import DEFAULTS

src={'kind':'mqtt_device','device_id':'d','subtype':'hold_l1'}
rule={'id':'r','name':'Long press','enabled':True,'trigger':{'type':'input','source':'mqtt_device|d|hold_l1||','gesture':'long'},'when':{'period':'any','light_state':'any','home_mode':'any','cooldown':0},'action':{'type':'brightness_step','step_pct':5,'direction':'alternate'}}
zone={**DEFAULTS,'key':'office','name':'Office','lights':['light.a'],'sources':[src],'relay_outputs':[],'rules':[rule],'behaviors':[]}
entry={'id':'demo','title':'LightLayer','managed_lights':[zone],'entity_areas':{'office':'office'},'shared_behaviors':[],'lighting_schemes':[],'revision':'x','home_mode':'home'}
data={'entries':[entry],'areas':[{'id':'office','name':'Office'}],'entity_meta':{'light.a':{'area_id':'office'}},'devices':[{'id':'d','name':'Switch','area_id':'office'}],'defaults':DEFAULTS,'version':'test'}
states={'light.a':{'state':'on','attributes':{'friendly_name':'Office light','supported_color_modes':['brightness'],'brightness':128}}}
js=frontend_script()
cs=json.loads((root/'custom_components/lightlayer/frontend/locales/cs.json').read_text())

with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get('LIGHTLAYER_CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None),args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1400,'height':930},has_touch=True)
    errors=[];page.on('pageerror',lambda e: errors.append(str(e)))
    page.set_default_timeout(6000)
    page.set_content('<html><body style="margin:0;background:#14161b"><lightlayer-panel style="height:100vh"></lightlayer-panel></body></html>')
    page.add_script_tag(content=js)
    page.evaluate('''([data,states])=>{const el=document.querySelector('lightlayer-panel');window.calls=[];el.hass={states,locale:{language:'en'},callWS:async(msg)=>{window.calls.push(structuredClone(msg));return data;}};}''',[data,states])
    open_light(page,'office')
    card=page.locator('#lightlayer-local-0')
    card.locator('summary').click()
    action=card.locator('[data-behavior-path="action.type"]')
    help_button=card.get_by_role('button',name='Help for Action',exact=True)
    assert help_button.count()==1
    assert card.get_by_role('button',name='Help for Name',exact=True).count()==0
    before=page.evaluate("JSON.stringify(document.querySelector('lightlayer-panel')._draft)")
    def tooltip():
        return page.locator('#'+help_button.get_attribute('aria-describedby'))
    help_button.hover()
    tip=tooltip();tip.wait_for(state='visible')
    assert 'Choose an adjustment mode' in tip.inner_text()
    assert 'continuous dimming changes brightness until release' in tip.inner_text()
    assert 'Choose what happens' in tip.inner_text()
    page.screenshot(path=str(root/'field_help_desktop.png'))
    # Hoverable, dismissible and no side effects on the form.
    tip.hover()
    page.wait_for_timeout(250)
    assert tip.is_visible()
    page.keyboard.press('Escape');tip.wait_for(state='hidden')
    help_button.focus();tip.wait_for(state='visible')
    page.keyboard.press('Escape');tip.wait_for(state='hidden')
    help_button.click();tip.wait_for(state='visible')
    help_button.click();tip.wait_for(state='hidden')
    assert action.input_value()=='brightness_step'
    assert page.evaluate("JSON.stringify(document.querySelector('lightlayer-panel')._draft)")==before
    direction=card.get_by_role('button',name='Help for Brightness direction',exact=True)
    direction.hover()
    direction_tip=page.locator('#'+direction.get_attribute('aria-describedby'))
    direction_tip.wait_for(state='visible')
    assert direction_tip.locator('dt').all_text_contents()==['Increase','Decrease','Alternate (dim first)']
    assert direction_tip.locator('dd').count()==3
    assert 'Off → brighten' not in direction_tip.inner_text()
    assert direction_tip.locator('p').first.inner_text()=='Choose which way brightness changes.'
    page.keyboard.press('Escape')
    direction_tip.wait_for(state='hidden')

    # Dropdown still works, and re-render recreates one help button per field.
    action.select_option('off')
    assert card.locator('[data-behavior-path="action.type"]').input_value()=='off'
    assert card.get_by_role('button',name='Help for Action',exact=True).count()==1
    page.set_viewport_size({'width':390,'height':720})
    help_button.tap()
    tip=tooltip();tip.wait_for(state='visible')
    b=tip.bounding_box()
    assert b and b['x']>=0 and b['y']>=0 and b['x']+b['width']<=391 and b['y']+b['height']<=721,b
    page.screenshot(path=str(root/'field_help_mobile.png'))
    # Touch dismissal on another form control.
    card.locator('[data-behavior-path="name"]').tap();tip.wait_for(state='hidden')
    # Localization and field discovery on actual localized labels.
    page.evaluate('''cs=>{const p=document.querySelector('lightlayer-panel');p._locale.messages=cs;p._locale.language='cs';p._render();}''',cs)
    localized=card.get_by_role('button',name=cs['Help for {0}'].replace('{0}',cs['Action']),exact=True)
    localized.tap()
    localized_tip=page.locator('#'+localized.get_attribute('aria-describedby'))
    localized_tip.wait_for(state='visible')
    assert cs['Choose what happens when the trigger matches and the IF conditions pass.'] in localized_tip.inner_text()
    assert not errors,errors
    browser.close()
print('Contextual help: real action field, selective labels, action descriptions, hover, keyboard, touch, rerender, localization and viewport bounds passed.')
