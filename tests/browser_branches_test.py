"""Configure the two independent circuits in the real panel on a phone."""
import os
from playwright.sync_api import sync_playwright
from frontend_test_helpers import frontend_script

with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.getenv('LIGHTLAYER_CHROMIUM_PATH'),args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':390,'height':844})
    errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.set_default_timeout(3200)
    page.set_content('<lightlayer-panel style="height:100vh"></lightlayer-panel>')
    page.add_script_tag(content=frontend_script())
    page.evaluate("""()=>{
      window.el=document.querySelector('lightlayer-panel');
      const states=Object.fromEntries(['switch.ceiling','switch.supply','light.mirror','light.two'].map(id=>[id,{state:'off',attributes:{friendly_name:id}}]));
      el.hass={states,user:{is_admin:true},callWS:async()=>({version:'1.1.4rc5',entries:[{id:'demo',title:'LL',managed_lights:[
        {key:'bath',name:'Bathroom',lights:[],relay_outputs:['switch.ceiling'],sources:[]}]}],defaults:{}})};
    }""")
    page.get_by_role('heading',name='Lighting overview').wait_for()
    page.evaluate("el._chooseZone('bath')")
    page.locator('[data-branch-enable]').click()
    page.locator('[data-branch-add]').click()
    page.locator('#branch-name').fill('Mirror')
    page.locator('#branch-type').select_option('1')
    page.locator('#branch-supply input[data-combo-input]').fill('supply')
    page.locator('#branch-supply [role=option]').filter(has_text='supply').first.click()
    for eid in ['light.mirror','light.two']:
        page.locator('#multi-branch-bulbs').fill(eid)
        page.locator('[data-value="'+eid+'"][role=option]').click()
    page.locator('#multi-branch-bulbs').press('Escape')
    assert page.locator('dialog[open]').evaluate('n=>n.scrollWidth<=n.clientWidth+1')
    page.locator('#branch-apply').click()
    assert page.locator('[data-branch-row]').count()==2,errors
    assert not page.locator('[data-expose-branch]').last.is_checked()
    page.locator('[data-expose-branch]').last.check()
    page.locator('[data-branch-toggle]').select_option('first')
    page.locator('[data-branch-row]').last.locator('[data-shift="-1"]').click()
    d=page.evaluate('el._draft')
    assert d['relay_outputs']==['switch.supply','switch.ceiling'] and d['branch_toggle']=='first'
    assert d['branches'][0]['lights']==['light.mirror','light.two'] and d['branches'][0]['expose']
    assert d['branches'][1]['lights']==[] and not d['branches'][1]['expose']
    assert page.locator('.editor').evaluate('n=>n.scrollWidth<=n.clientWidth+1')
    assert not errors,errors
    browser.close()
