"""Representative untrusted labels must remain text in admin and household UI."""
from frontend_test_helpers import frontend_script, open_lights
import os
import sys
import types
from pathlib import Path
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]
component=root/'custom_components/lightlayer'
pkg=types.ModuleType('lightlayer_test');pkg.__path__=[str(component)];sys.modules[pkg.__name__]=pkg
from lightlayer_test.const import DEFAULTS
from lightlayer_test.configuration import PUBLIC_DEFAULTS

probe='"><img data-lightlayer-probe src=x onerror="window.__slcProbe=1">'
zone={**PUBLIC_DEFAULTS,'key':'room','name':probe,'lights':['light.physical'],'rules':[],'behaviors':[],'sources':[]}
entry={'id':'demo','title':'LightLayer','managed_lights':[zone], 'shared_behaviors':[],'lighting_schemes':[],'revision':'x','home_mode':'home','entity_areas':{'room':'area'},'light_entity_ids':{'room':'light.virtual_room'},'visibility_policy':{'default':'visible','overrides':{}}}
states={'light.physical':{'state':'on','attributes':{'friendly_name':probe,'supported_color_modes':['brightness'],'brightness':128}},'light.virtual_room':{'state':'on','attributes':{'friendly_name':probe,'channel':'room','observed_state':'on','scheme_resume_policy':'manual','scheme_period':probe,'brightness':128,'supported_color_modes':['brightness'],'recent_activity':[{'event':'rule_triggered','rule':probe,'at':'2026-12-14T12:00:00+00:00'}]}}}
data={'entries':[entry],'areas':[{'id':'area','name':probe}],'entity_meta':{'light.physical':{'name':probe,'area_id':'area','platform':'mqtt'}},'devices':[],'defaults':PUBLIC_DEFAULTS,'version':'1.0.0b53'}
activity={'events':[{'event':'input_processing_failed','zone':'room','zone_name':probe,'error':probe,'at':'2026-12-14T12:00:00+00:00'}],'zones':[]}
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get('LIGHTLAYER_CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None),args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1360,'height':900});page.set_default_timeout(6000)
    errors=[];page.on('pageerror',lambda e: errors.append(str(e)))
    page.set_content('<html><body><lightlayer-panel style="height:100vh"></lightlayer-panel></body></html>')
    page.add_script_tag(content=frontend_script())
    page.evaluate('''([data,states,activity])=>{window.__slcProbe=0;window.calls=[];document.querySelector('lightlayer-panel').hass={states,callWS:async msg=>{window.calls.push(msg);return msg.type.endsWith('/activity')?activity:data;}}}''',[data,states,activity])
    open_lights(page, cards=True)
    page.locator('.zone-card').wait_for()
    assert probe in page.locator('.zone-card').inner_text()
    assert page.locator('img[data-lightlayer-probe]').count()==0
    page.locator('[data-action="all-history"]').click()
    page.get_by_role('heading',name='Activity history').wait_for()
    page.wait_for_timeout(200)
    assert page.locator('img[data-lightlayer-probe]').count()==0
    assert page.evaluate('window.__slcProbe')==0
    assert not errors,errors
    page.goto("about:blank")
    page.evaluate("window.__slcProbe=0")
    page.set_content('<html><body><lightlayer-household-card></lightlayer-household-card></body></html>')
    page.add_script_tag(content=frontend_script('household-card.js'))
    page.evaluate('''([states,probe])=>{const el=document.querySelector('lightlayer-household-card');el.setConfig({title:probe,entities:[{entity:'light.virtual_room',name:probe,group:probe}]});el.hass={states,callService:async()=>{throw Error(probe)}};}''',[states,probe])
    page.locator('lightlayer-household-card article').wait_for()
    assert probe == page.locator('lightlayer-household-card h2').inner_text()
    assert page.locator('img[data-lightlayer-probe]').count()==0
    page.locator('lightlayer-household-card button.power').click()
    page.locator('lightlayer-household-card [role="alert"]').wait_for()
    assert page.locator('img[data-lightlayer-probe]').count()==0
    assert page.evaluate('window.__slcProbe')==0
    assert not errors,errors
    browser.close()
    print('Security UI: untrusted labels and errors escaped in overview, history and household card.')
