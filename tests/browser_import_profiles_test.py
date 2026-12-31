"""In-panel backup review: selective merge/create, warnings, optional sections."""
from frontend_test_helpers import frontend_script, open_settings
import json, tempfile, os
from pathlib import Path
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]
js=frontend_script()
existing={'key':'office','name':'Office','lights':['light.physical'],'relay_outputs':[],'sources':[],'behaviors':[],'rules':[]}
updated={**existing,'name':'Office renamed'}
unchanged={**existing,'key':'bedroom','name':'Bedroom','lights':['light.bedroom']}
new={'key':'hall','name':'Hallway','lights':['light.missing'],'relay_outputs':[],'sources':[],'behaviors':[],'rules':[]}
data={'entries':[{'id':'demo','title':'LightLayer','managed_lights':[existing,unchanged],'shared_behaviors':[],'lighting_schemes':[],'revision':'x','home_mode':'home','light_entity_ids':{'office':'light.virtual_office'}}], 'entity_meta':{},'areas':[],'devices':[],'defaults':{},'version':'1.0.0b53'}
backup={'schema_version':4,'managed_lights':[updated,unchanged,new], 'lighting_schemes':[{'id':'p_main','name':'Standard','targets':['office','hall'],'settings':{}}], 'shared_behaviors':[{'id':'r_one','name':'When ceiling off','targets':['office','hall'],'trigger':{'type':'entity','entity_id':'switch.gone','to':'off'},'action':{'type':'off'},'when':{}}], 'visibility_policy':{'default':'hide','overrides':{}}}
preview={'existing_keys':['office','bedroom'],'revision':'reviewed-revision','lights':[{'key':'office','existing_name':'Office','status':'update','warnings':[]},{'key':'bedroom','existing_name':'Bedroom','status':'unchanged','warnings':[]},{'key':'hall','existing_name':None,'status':'new','warnings':[{'id':'light.missing','kind':'missing_entity'}]}],'shared_warnings':[[{'id':'switch.gone','kind':'missing_entity'}]]}
with tempfile.TemporaryDirectory() as d, sync_playwright() as pw:
    path=Path(d)/'backup.json';path.write_text(json.dumps(backup))
    browser=pw.chromium.launch(executable_path=os.environ.get('LIGHTLAYER_CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None),args=['--no-sandbox']);page=browser.new_page(viewport={'width':1360,'height':850});page.set_default_timeout(6000);errors=[];page.on('pageerror',lambda e: errors.append(str(e))); page.on('console',lambda msg:errors.append(msg.text) if msg.type=='error' else None)
    page.set_content('<lightlayer-panel style="height:100vh"></lightlayer-panel>');page.add_script_tag(content=js)
    preview['lights'][-1]['warnings'].append({'kind':'missing_entity','id':'switch.old'})
    preview['full_revision']='full-v1'
    page.evaluate('''({data,preview})=>{window.calls=[];window.prompts=[];window.failImport=false;window.confirm=msg=>{window.prompts.push(msg);return false;};document.querySelector('lightlayer-panel').hass={states:{'switch.wall':{state:'on',attributes:{}},'switch.wall_delayed_power_on_state':{state:'off',attributes:{}},'light.replacement':{state:'on',attributes:{}}},callWS:async msg=>{window.calls.push(structuredClone(msg));if(msg.type.endsWith('/import_preview'))return structuredClone(preview);if(msg.type.endsWith('/import_backup')){if(window.failImport)throw Error('Configuration changed in another session. Reload and retry.');const created=msg.backup.managed_lights.filter(z=>z.key==='hall').length;const unchanged=msg.backup.managed_lights.filter(z=>z.key==='bedroom').length;return {updated:msg.backup.managed_lights.length-created-unchanged,created,unchanged,total:2+created,profiles_imported:msg.import_profiles,rules_imported:msg.import_rules,visibility_imported:msg.import_visibility};}return structuredClone(data);}}}''',{'data':data,'preview':preview})
    open_settings(page);page.locator('[data-global="controllers"]').click()
    chooser=page.locator('[data-import-controller="demo"]')
    modal=page.get_by_role('dialog',name='Review configuration import')
    def open_preview():
        chooser.set_input_files(str(path));modal.wait_for();assert modal.get_by_text('Update',exact=True).is_visible();assert modal.get_by_text('New',exact=True).is_visible();assert modal.get_by_text('No change',exact=True).is_visible();assert modal.locator('[data-import-summary]').inner_text()=='3 selected · 1 new · 1 update · 1 no change'
    def imports(): return page.evaluate("window.calls.filter(x=>x.type.endsWith('/import_backup'))")
    open_preview();assert not imports();assert modal.locator('[data-import-light="hall"]').is_checked()
    assert modal.locator('.import-warning').first.get_attribute('title')=='Missing HA entity: light.missing\nMissing HA entity: switch.old'
    assert modal.locator('[data-import-submit]').is_enabled()
    assert not modal.locator('[data-import-option="lighting_schemes"]').is_checked()
    if os.environ.get('LIGHTLAYER_IMPORT_SCREENSHOT_DIR'):page.screenshot(path=str(Path(os.environ['LIGHTLAYER_IMPORT_SCREENSHOT_DIR'])/'import-preview-desktop.png'))
    # Escape cancels without a write. Same file can be selected again.
    page.keyboard.press('Escape');modal.wait_for(state='hidden');assert not imports()
    open_preview();modal.locator('[data-import-all]').uncheck();assert modal.locator('[data-import-submit]').is_disabled()
    modal.locator('[data-import-light="hall"]').check();assert modal.locator('[data-import-option="visibility_policy"]').is_disabled()
    modal.locator('[data-import-option="lighting_schemes"]').check();modal.locator('[data-import-option="shared_behaviors"]').check()
    page.set_viewport_size({'width':390,'height':844});assert modal.evaluate('(d)=>d.scrollWidth<=d.clientWidth+1');assert modal.locator('[data-import-submit]').is_visible()
    if os.environ.get('LIGHTLAYER_IMPORT_SCREENSHOT_DIR'):page.screenshot(path=str(Path(os.environ['LIGHTLAYER_IMPORT_SCREENSHOT_DIR'])/'import-preview-mobile.png'))
    modal.locator('[data-import-submit]').click();modal.wait_for(state='hidden');page.get_by_text('Imported 1 new · Updated 0 · Unchanged 0',exact=False).wait_for()
    payload=imports()[-1];assert [z['key'] for z in payload['backup']['managed_lights']]==['hall'];assert payload['backup']['lighting_schemes'][0]['targets']==['hall'];assert payload['backup']['shared_behaviors'][0]['targets']==['hall'];assert payload['import_profiles'] and payload['import_rules'] and not payload['import_visibility'];assert payload['revision']=='reviewed-revision'
    # Full restore with explicit optional sections.
    page.set_viewport_size({'width':1360,'height':850});open_preview()
    for key in ['lighting_schemes','shared_behaviors','visibility_policy']:modal.locator(f'[data-import-option="{key}"]').check()
    modal.locator('[data-import-submit]').click();modal.wait_for(state='hidden');assert imports()[-1]['import_visibility'];page.get_by_text('Imported 1 new · Updated 1 · Unchanged 1',exact=False).wait_for()
    # Failure remains inside the modal and leaves the selection editable.
    open_preview();page.evaluate('window.failImport=true');modal.locator('[data-import-submit]').click();modal.locator('[data-import-error]').wait_for(state='visible');assert 'Configuration changed' in modal.locator('[data-import-error]').inner_text();assert modal.locator('[data-import-submit]').is_enabled();modal.locator('[data-import-cancel]').click();modal.wait_for(state='hidden')
    assert page.evaluate('window.prompts.length')==0
    backup.update(controller_backup=1, initial_setup=None, room_scenes=[], home_mode='home',
                  switch_presets=[], standalone_controls=[], overview={})
    bad='switch.wall_delayed_power_on_state'
    zone=backup['managed_lights'][-1]
    zone.update(relay_outputs=['switch.old'],branches=[dict(id='0123456789abcdef',name='Hall',relay='switch.old',lights=['light.missing'],keep=False,expose=False)])
    backup['managed_lights'][0]['relay_outputs']=[bad]
    path.write_text(json.dumps(backup))
    page.evaluate("window.failImport=false")
    open_preview()
    assert 'device setting' in modal.locator('[data-import-relays]').inner_text()
    modal.locator('[data-import-light="office"]').uncheck()
    assert not modal.locator('[data-import-relays] [data-relay-warning]').count()
    modal.get_by_text('Full restore',exact=True).click()
    modal.locator('[data-full-restore]').click()
    assert modal.is_visible() and len(imports())==3
    relay=modal.locator('[data-restore-entity="switch.old"]')
    warnings=modal.locator('[data-restore-relays] [data-relay-warning]')
    assert warnings.count()==1
    relay.select_option(bad)
    assert warnings.count()==2
    relay.select_option('switch.wall')
    assert warnings.count()==1
    zone['relay_outputs']=['switch.wall']
    zone['branches'][0].update(relay='switch.wall',lights=['light.replacement'])
    modal.locator('[data-restore-entity="light.missing"]').select_option('light.replacement')
    backup['managed_lights'][-1]['lights']=['light.replacement']
    page.evaluate("window.confirm=()=>true")
    modal.locator('[data-full-restore]').click()
    modal.wait_for(state='hidden')
    assert imports()[-1]['full_revision']=='full-v1' and imports()[-1]['backup']==backup
    assert not errors,errors;browser.close()
    print('Browser import preview: merge/create, advisory warnings, selected subset, scoped sections, full restore, cancel, error, and mobile passed.')
