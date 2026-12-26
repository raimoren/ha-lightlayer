"""Browse the real catalog and save a draft reference without touching tuning."""
import json
import os
from pathlib import Path
import sys
import types
from playwright.sync_api import sync_playwright
from frontend_test_helpers import frontend_script, open_light

root = Path(__file__).resolve().parents[1] / 'custom_components/lightlayer'
pkg = types.ModuleType('library_test')
pkg.__path__ = [str(root)]
sys.modules[pkg.__name__] = pkg
from library_test.configuration import PUBLIC_DEFAULTS
from library_test.light_library import read_catalog, digest, match

catalog = read_catalog()
ha = {'color_modes':['onoff'], 'brightness':False, 'color_temperature':False}
item = match(catalog, ha, 'IKEA', 'LED1545G12', '1.0', '')
item['firmware'] = '<img data-injected>'
library = dict(version=catalog['converter_version'], groups=catalog['groups'],
               digests=[digest(group) for group in catalog['groups']],
               installed={'light.bulb': item}, models=[r[:4] for r in catalog['models']])
zone = {**PUBLIC_DEFAULTS,'key':'room','name':'Room','lights':['light.bulb'],
        'per_light':{'light.bulb':{'cap_transition':False,'kelvin_offset':125}}}
entry = dict(id='demo',title='Lights',managed_lights=[zone],light_entity_ids={'room':'light.room'},revision='one')
data = dict(entries=[entry],defaults=PUBLIC_DEFAULTS)
cs = json.loads((root/'frontend/locales/cs.json').read_text())


def exercise(browser, lang, width):
    page = browser.new_page(viewport={'width': width, 'height': 820})
    page.set_default_timeout(6000)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.set_content('<lightlayer-panel style="height:100vh"></lightlayer-panel>')
    page.evaluate('cs=>{window.fetch=async()=>({ok:true,json:async()=>cs})}', cs)
    page.add_script_tag(content=frontend_script())
    page.evaluate("""([data,lib,lang])=>{
      window.panel=document.querySelector('lightlayer-panel');window.writes=[];window.confirm=()=>false;
      panel.hass={user:{is_admin:true},config:{time_zone:'UTC'},locale:{language:lang},
        states:{'light.bulb':{state:'on',attributes:{supported_color_modes:['onoff']}}},
        callService:async()=>writes.push('service'),callWS:async m=>{
          if(m.type==='lightlayer/light_library')return lib;
          if(m.type.includes('save'))writes.push(m.type);return data;
        }};
    }""", [data,library,lang])
    page.wait_for_function('lang=>panel._loaded&&!panel._busy&&panel._locale.language===lang',arg=lang)
    page.locator('#settings-nav').evaluate('e=>e.open=true')
    page.locator('[data-action=catalog-open]').click()
    catalog_dialog=page.locator('[data-light-library]')
    catalog_dialog.locator('[data-lib-search]').fill('LED1836G9')
    assert 'LED1836G9' in catalog_dialog.locator('[data-lib-model]').inner_text()
    assert catalog_dialog.locator('[data-lib-output]').is_hidden()
    assert not catalog_dialog.locator('[data-lib-detail] button').count()
    catalog_dialog.locator('footer button').click()
    open_light(page, 'room')
    button = page.locator('[data-action=light-library]')
    def show():
        if not button.is_visible():
            page.locator('#lightlayer-outputs > summary').click()
        button.click()
        page.locator('[data-lib-model]').wait_for(state='visible')
    show()
    dialog = page.locator('[data-light-library]')
    assert ('Knihovna světel' if lang=='cs' else 'Light Library') in dialog.inner_text()
    assert not dialog.locator('[data-injected]').count()
    assert 'LED1545G12' in dialog.locator('[data-lib-detail]').evaluate(
        "e=>e.parentNode.querySelector('[data-lib-model]').selectedOptions[0].textContent")
    assert '2203–4000 K' in dialog.inner_text()
    assert dialog.evaluate('e=>e.scrollWidth<=e.clientWidth+1')
    query = dialog.locator('[data-lib-search]')
    query.fill('unknown-xyz')
    assert dialog.locator('[data-lib-model]').is_disabled()
    query.fill('AVATTO ZDMS16-US-W2')
    assert dialog.locator('[data-lib-model] option').count()==3
    dialog.locator('[data-lib-model]').select_option(index=2)
    assert 'brightness_l2' in dialog.inner_text()
    dialog.locator('[data-lib-detail] button').click()
    snapshot = page.evaluate("panel._draft.per_light['light.bulb']")
    assert snapshot['library_reference']['endpoint']=='l2'
    assert snapshot['cap_transition'] is False and snapshot['kelvin_offset']==125
    show()
    dialog.locator('[data-lib-detail] button').click()
    assert snapshot == page.evaluate("panel._draft.per_light['light.bulb']")
    assert not page.evaluate('writes') and not errors, errors
    page.close()


with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get('LIGHTLAYER_CHROMIUM_PATH') or None,
                               args=['--no-sandbox'])
    exercise(browser, 'en', 1320)
    exercise(browser, 'cs', 390)
    browser.close()
print('Light Library desktop and mobile passed.')
