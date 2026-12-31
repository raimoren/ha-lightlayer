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
        if(type==='panel_data')return {version:'1.1.4rc6',devices:[{id:'secret',name:'Private room'},{id:'second',name:'Other'}],entries:[{id:'test',title:'LL',managed_lights:[]}],defaults:{}};
        if(type==='device_info')return {model:'Model X',fingerprint:{firmware:'2'}};
        if(type==='learn_status')return {running:true,trace:{behavior:'toggle',events:window.events??[{ms:0,channel:2,kind:'entity',action:'on',gesture:'edge'},{ms:800,channel:2,kind:'entity',action:'off',gesture:'edge'},{ms:0,channel:1,kind:'event',action:'multi_press_2',gesture:'double'}],pairs:[]}};
        return {};
      }};
    }""")
    open_settings(page)
    page.locator('#switch-probe').click()
    dialog=page.locator('dialog[open]')
    dialog.locator('#device').select_option('secret')
    assert dialog.locator('#mode').input_value()=='free'
    assert not dialog.locator('#attempt').is_visible()
    dialog.locator('#listen').click()
    dialog.locator('#signals').get_by_text('multi_press_2',exact=False).wait_for()
    assert dialog.locator('#mode').is_disabled()
    assert dialog.locator('#download').is_disabled()
    # Arrive between the last poll and Stop.
    page.evaluate("""()=>{window.events=[
        {ms:0,channel:1,kind:'event',action:'single',gesture:'single'},
        {ms:800,channel:1,kind:'event',action:'double',gesture:'double'},
        {ms:1800,channel:1,kind:'event',action:'long',gesture:'hold'},
        {ms:2500,channel:1,kind:'event',action:'release',gesture:'release'},
        {ms:3500,channel:1,kind:'event',action:'triple',gesture:'triple'},
        {ms:3600,channel:1,kind:'event',action:'rotate_left',gesture:'rotate'}]}""")
    dialog.locator('#stop').click()
    dialog.get_by_text('rotate_left',exact=False).first.wait_for()
    page.evaluate("delete window.events")
    dialog.locator('#mode').select_option('guided')
    assert '1/5' in dialog.locator('#prompt').inner_text()
    dialog.locator('#next-gesture').click()
    assert dialog.locator('#attempt').input_value()=='double'
    dialog.locator('#listen').click()
    dialog.get_by_text('multi_press_2',exact=False).first.wait_for()
    dialog.locator('#stop').click()
    dialog.locator('#comparison').get_by_text('Possible match',exact=False).wait_for()
    dialog.locator('#next-gesture').click()
    page.evaluate("window.events=[]")
    dialog.locator('#listen').click()
    dialog.locator('#comparison').get_by_text('No signal observed',exact=False).wait_for()
    dialog.locator('#stop').click()
    page.evaluate("window.events=[{ms:0,channel:1,kind:'event',action:'single',gesture:'single'}]")
    dialog.locator('#listen').click()
    dialog.locator('#comparison').get_by_text('Gesture not confirmed',exact=False).wait_for()
    dialog.locator('#stop').click()
    dialog.locator('#report summary').click()
    with page.expect_download() as downloaded:
        dialog.locator('#download').click()
    raw=downloaded.value.path().read_text()
    assert "secret" not in raw and "Private room" not in raw
    attempts=json.loads(raw)["attempts"]
    assert [a["mode"] for a in attempts]==["free","guided","guided","guided"]
    assert [o["gesture"] for o in attempts[0]["observations"]]==["single","double","hold","release","triple","rotate"]
    assert attempts[1]["gesture"]=="double" and attempts[1]["result"]=="possible"
    assert attempts[2]["result"]=="missing" and attempts[3]["result"]=="unconfirmed"
    assert "Model X" not in raw and attempts[1]["pulses"][0]["hold"]
    dialog.locator("#identify").check()
    assert "Model X" in dialog.locator("pre").inner_text()
    assert dialog.evaluate("d=>d.scrollWidth<=d.clientWidth+1")
    dialog.locator('#attempt').select_option('single')
    dialog.locator('#listen').click()
    dialog.locator('#stop').click()
    assert json.loads(dialog.locator('pre').text_content())['attempts'][-1]['result']=='matched'
    dialog.locator('#device').select_option('second')
    assert not dialog.locator('#report').is_visible()
    assert not dialog.locator('pre').text_content()
    assert not dialog.locator('#identify').is_checked()
    dialog.locator('#listen').click()
    page.keyboard.press('Escape')
    page.wait_for_function("calls.filter(c=>c.type.endsWith('/learn_cancel')).length===6")
    assert page.evaluate("calls.filter(c=>c.type.endsWith('/learn_start')).every(c=>c.test_only && c.probe_id.length===32)")
    assert not errors,errors
    browser.close()
