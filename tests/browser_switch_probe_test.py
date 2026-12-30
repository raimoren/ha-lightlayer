"""A switch support report must omit household identifiers and require a user action."""
import json
import os
from playwright.sync_api import sync_playwright
from frontend_test_helpers import frontend_script, open_settings


with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.getenv("LIGHTLAYER_CHROMIUM_PATH"),args=['--no-sandbox'])
    page=browser.new_page(viewport={"width":375,"height":780})
    page.set_default_timeout(5000)
    errors=[]
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.set_content('<lightlayer-panel style="height:100vh"></lightlayer-panel>')
    page.add_script_tag(content=frontend_script())
    page.evaluate("""()=>{
      window.calls=[];
      document.querySelector("lightlayer-panel").hass={user:{is_admin:true},states:{},callWS:async m=>{
        const type=m.type.split('/').pop(); calls.push(m);
        if(type==='panel_data')return {version:'1.1.4rc4',devices:[{id:'secret',name:'Private room'}],entries:[{id:'test',title:'LL',managed_lights:[]}],defaults:{}};
        if(type==='device_info')return {model:'Model X',fingerprint:{firmware:'2'}};
        if(type==='learn_status')return {running:true,trace:{behavior:'toggle',events:[{ms:0,channel:2,kind:'entity',action:'on',gesture:'edge'},{ms:800,channel:2,kind:'entity',action:'off',gesture:'edge'},{ms:0,channel:1,kind:'event',action:'multi_press_2',gesture:'double'}],pairs:[]}};
        return {};
      }};
    }""")
    open_settings(page)
    page.locator('#switch-probe').click()
    dialog=page.locator('dialog[open]')
    dialog.locator('#device').select_option('secret')
    dialog.locator('#attempt').select_option('double')
    dialog.locator('#listen').click()
    dialog.get_by_text('multi_press_2',exact=False).first.wait_for()
    dialog.locator('#stop').click()
    dialog.locator('summary').click()
    with page.expect_download() as downloaded:
        dialog.locator('#download').click()
    raw=downloaded.value.path().read_text()
    assert "secret" not in raw and "Private room" not in raw
    assert json.loads(raw)["attempts"][0]["gesture"]=="double"
    assert "Model X" not in raw and json.loads(raw)["attempts"][0]["pulses"][0]["hold"]
    dialog.locator("#identify").check()
    assert "Model X" in dialog.locator("pre").inner_text()
    assert dialog.evaluate("d=>d.scrollWidth<=d.clientWidth+1")
    dialog.locator('#listen').click()
    page.keyboard.press('Escape')
    page.wait_for_function("calls.filter(c=>c.type.endsWith('/learn_cancel')).length===2")
    assert page.evaluate("calls.filter(c=>c.type.endsWith('/learn_start')).every(c=>c.test_only && c.probe_id.length===32)")
    assert not errors,errors
    browser.close()
