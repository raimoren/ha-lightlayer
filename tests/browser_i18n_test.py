"""Exercise language fallback and Czech UI with mocked HA and locale fetches."""
from frontend_test_helpers import frontend_script, open_lights, open_light
import json
import os
import types
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]
component=root/'custom_components/lightlayer'
frontend=component/'frontend'
pkg=types.ModuleType('lightlayer_test');pkg.__path__=[str(component)];sys.modules[pkg.__name__]=pkg
from lightlayer_test.configuration import PUBLIC_DEFAULTS

probe='Overview <img data-probe src=x onerror=alert(1)>'
zone={**PUBLIC_DEFAULTS,'key':'room','name':probe,'lights':['light.physical'],'rules':[],'behaviors':[],'sources':[]}
entry={'id':'demo','title':'LightLayer','managed_lights':[zone], 'shared_behaviors':[],'lighting_schemes':[],'revision':'x','home_mode':'home','entity_areas':{'room':'area'},'light_entity_ids':{'room':'light.virtual_room'},'visibility_policy':{'default':'visible','overrides':{}}}
states={'light.physical':{'state':'on','attributes':{'friendly_name':probe,'supported_color_modes':['brightness'],'brightness':128}},'light.virtual_room':{'state':'on','attributes':{'friendly_name':probe,'channel':'room','observed_state':'on','scheme_resume_policy':'manual','scheme_period':'Evening','brightness':128,'supported_color_modes':['brightness']}}}
data={'entries':[entry],'areas':[{'id':'area','name':'Living room'}],'entity_meta':{'light.physical':{'name':probe,'area_id':'area','platform':'mqtt'}},'devices':[],'defaults':PUBLIC_DEFAULTS,'version':'1.0.0b53'}
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get('LIGHTLAYER_CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None),args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1400,'height':1000});page.set_default_timeout(10000)
    errors=[];page.on('pageerror',lambda e: errors.append(str(e)))
    catalogs={'cs':json.loads((frontend/'locales/cs.json').read_text()),'de':{'Lighting overview':'Beleuchtungsübersicht','Live light state, active behavior and recent activity.':'<img data-probe src=x>'}}
    def inject(tag,script):
        page.set_content(f'<html><body style="margin:0"><{tag} style="height:100vh"></{tag}></body></html>')
        page.evaluate(r"""catalogs=>{window.fetch=async url=>{const code=String(url).match(/locales\/([^.?]+)\.json/)?.[1];return {ok:Object.hasOwn(catalogs,code),json:async()=>catalogs[code]}}}""",catalogs)
        page.add_script_tag(content=frontend_script(script))
    inject('lightlayer-panel','panel.js')
    page.evaluate('''([data,states])=>{window.calls=[];window.confirm=()=>true;document.querySelector('lightlayer-panel').hass={locale:{language:'cs-CZ'},states,callWS:async msg=>{window.calls.push(structuredClone(msg));return data}}}''',[data,states])
    page.get_by_role('heading',name='Přehled osvětlení').wait_for()
    open_lights(page, cards=True)
    assert probe in page.locator('.zone-card').inner_text()
    assert page.locator('img[data-probe]').count()==0
    assert 'Večer' in page.locator('.zone-card').inner_text() or 'Evening' in page.locator('.zone-card').inner_text()
    page.screenshot(path=str(root/'czech_overview.png'))
    open_light(page, 'room');page.locator('[data-original-wiring]').click()
    assert "Chytrá žárovka" in page.locator(".wiring-preview").inner_text()
    page.locator('#saved-light-name').wait_for()
    assert page.locator('#saved-light-name').input_value()==probe
    assert 'Typ zapojení' in page.locator('.editor').inner_text()
    assert page.locator('[data-field="lighting_type"] option[value="SMART_RELAY_NORMAL_LIGHT"]').inner_text()=='Chytré relé + běžné světlo'
    page.locator('#behavior-add-toggle').click()
    page.get_by_role('menuitem',name='Když Událost → akce').click()
    assert 'Nové chování Když' in page.locator('.behavior-card').last.inner_text()
    assert page.locator('[data-behavior-path="trigger.type"]').last.input_value()=='input'
    # No automatic config writes occur merely from loading or changing language.
    page.evaluate('''()=>{let el=document.querySelector('lightlayer-panel');el.hass={...el._hass,locale:{language:'en'}}}''')
    page.get_by_role('button',name='Save light',exact=True).wait_for()
    assert page.locator('#saved-light-name').input_value()==probe
    assert not page.evaluate("window.calls.some(c=>c.type.endsWith('/save_zone'))")
    page.locator('[data-global="dashboard"]').first.click()
    page.evaluate('''()=>{let el=document.querySelector('lightlayer-panel');el.hass={...el._hass,locale:{language:'de'}}}''')
    page.get_by_role('heading',name='Beleuchtungsübersicht').wait_for()
    assert 'Live light state, active behavior and recent activity.' in page.locator('.editor').inner_text()
    assert page.locator('img[data-probe]').count()==0
    page.evaluate('''()=>{let el=document.querySelector('lightlayer-panel');el.hass={...el._hass,locale:{language:'zz-ZZ'}}}''')
    page.get_by_role('heading',name='Lighting overview').wait_for()
    page.goto('about:blank');inject('lightlayer-household-card','household-card.js')
    page.evaluate('''states=>{let el=document.querySelector('lightlayer-household-card');window.services=[];el.setConfig({entities:['light.virtual_room']});el.hass={locale:{language:'cs'},states,callService:async(...a)=>window.services.push(a)}}''',states)
    page.get_by_role('heading',name='Osvětlení domácnosti').wait_for()
    assert probe in page.locator('article').inner_text()
    assert page.locator('img[data-probe]').count()==0
    page.locator('button.power').click()
    assert page.evaluate('window.services[0]')[:2]==['light','turn_off']
    assert not errors,errors
    browser.close()
    print('Localization: Czech panel/card, locale fallback, partial catalog, safe text, unchanged API values passed.')
