"""Configuration backups: clear naming, download, import chooser, and advanced instance controls."""
from frontend_test_helpers import frontend_script
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
js = frontend_script()
entry = {'id': 'demo123456', 'title': 'LightLayer', 'managed_lights': [{'key': 'office', 'name': 'Office', 'lights': ['light.physical'], 'relay_outputs': [], 'sources': [], 'behaviors': [], 'rules': []}], 'lighting_schemes': [], 'shared_behaviors': [], 'revision': 'x', 'home_mode': 'home', 'light_entity_ids': {'office':'light.virtual_office'}, 'visibility_policy': {'default':'hide','overrides':{}}}
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=__import__('os').environ.get('LIGHTLAYER_CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None), args=['--no-sandbox'])
    page = browser.new_page(viewport={'width': 1360, 'height': 850}, accept_downloads=True)
    page.set_default_timeout(6000)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    def setup(entries):
        page.set_content('<lightlayer-panel style="height:100vh"></lightlayer-panel>')
        page.add_script_tag(content=js)
        page.evaluate('''data=>{window.calls=[];window.confirm=()=>true;document.querySelector('lightlayer-panel').hass={user:{is_admin:true},states:{},callWS:async msg=>{window.calls.push(structuredClone(msg));return structuredClone(data);}}}''', {'entries':entries, 'entity_meta':{}, 'areas':[], 'devices':[], 'defaults':{}, 'version':'1.0.0b53'})
        settings = page.locator('#settings-nav')
        assert settings.count() == 1
        assert settings.locator('summary').inner_text() == 'Settings'
        assert settings.locator('[data-global]').count() == 7
        assert settings.locator('[data-global="controllers"]').is_hidden()
        assert page.locator('.sidebar [data-global="dashboard"]').is_visible()
        settings.locator('summary').click()
        assert settings.locator('[data-global="controllers"]').is_visible()
        settings.locator('[data-global="controllers"]').click()
        assert settings.locator('[data-global="controllers"]').is_visible()
        page.get_by_role('heading', name='Configuration backups', exact=True).wait_for()
    setup([entry])
    assert page.locator('.sidebar [data-global="controllers"]').inner_text().startswith('⇅ Configuration backups')
    assert page.locator('[data-action="remove-controller"]').is_hidden()
    assert page.locator('[data-action="select-controller"]').count() == 0
    with page.expect_download() as downloaded:
        page.get_by_role('button', name='Download JSON').click()
    download = downloaded.value
    payload = json.loads(download.path().read_text())
    assert download.suggested_filename == 'lightlayer-backup-demo1234.json'
    assert payload['controller_backup']==1 and payload['room_scenes']==[]
    assert 'initial_setup' in payload and 'overview' in payload and 'switch_presets' in payload
    assert payload['schema_version'] == 4 and payload['managed_lights'] == entry['managed_lights']
    assert payload['visibility_policy'] == entry['visibility_policy']
    with page.expect_file_chooser() as chooser:
        page.get_by_role('button', name='Choose JSON file').press('Enter')
    assert chooser.value.element.get_attribute('data-import-controller') == entry['id']
    page.screenshot(path=str(root/'backups_preview.png'))
    page.get_by_text('Controller management', exact=True).click()
    assert page.locator('[data-action="remove-controller"]').is_visible()
    page.get_by_text('Controller management', exact=True).click()
    page.set_viewport_size({'width':390,'height':844})
    assert page.locator('.backup-action').count() == 2
    assert page.locator('.backup-actions').evaluate('(e)=>e.scrollWidth<=e.clientWidth+1')
    page.set_viewport_size({'width':1360,'height':850})
    # Separate pages avoid re-registering the custom element.
    page.goto('about:blank')
    setup([entry,{**entry,'id':'other123456','title':'Other controller'}])
    assert page.locator('[data-action="export-controller"]').count() == 2
    assert page.locator('[data-action="remove-controller"]').first.is_hidden()
    page.get_by_text('Controller management', exact=True).click()
    assert page.locator('[data-action="select-controller"]').count() == 2
    page.goto('about:blank')
    setup([])
    assert page.get_by_role('heading',name='No controller configured').is_visible()
    assert page.locator('[data-action="export-controller"]').count() == 0
    assert page.locator('[data-action="remove-controller"]').count() == 0
    assert not errors, errors
    browser.close()
    print('Configuration backup UI: download, keyboard chooser, mobile, single/multiple/no controller passed.')
