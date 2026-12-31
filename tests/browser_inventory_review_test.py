"""Review a linked switch with an incompletely discovered HA MQTT action set."""
import os
from pathlib import Path
import sys
import types
from playwright.sync_api import sync_playwright
from frontend_test_helpers import frontend_script, open_light, open_settings

root=Path(__file__).resolve().parents[1]
pkg=types.ModuleType('lightlayer_test');pkg.__path__=[str(root/'custom_components/lightlayer')];sys.modules['lightlayer_test']=pkg
from lightlayer_test.const import DEFAULTS
from lightlayer_test.behaviors import migrate_behaviors

single={'kind':'mqtt_device','device_id':'d','subtype':'toggle'}
raw={'kind':'z2m_action','topic':'zigbee2mqtt/hall','subtype':'toggle'}
double={**raw,'subtype':'double_click'}
recipe={'id':'direct','gesture':'native','actions':['toggle','double_click'],'sources':[raw,double]}
device={'id':'d','name':'Hall relay','manufacturer':'SONOFF','model':'ZBMINIR2',
        'fingerprint':{'integrations':['mqtt'],'firmware':'1.1.1'},'sources':[single],
        'relays':['switch.hall'], 'mqtt_topic':raw['topic'],'channel_count':3,
        'converter_device':{'vendor':'SONOFF','model':'ZBMINIR2','firmware':'1.1.1','action_enum':True,'actions':['toggle','double_click','long_press','switch_on','switch_off']},
        'relay_settings':[{'property':'detach_relay_mode','actual':'true','expected':['true'],'status':'same','can_apply':True}], 'advertised_recipes':[recipe]}
zone=migrate_behaviors({**DEFAULTS,'key':'hall','name':'Hall','sources':[single],
                       'lights':['light.hall'],'relay_outputs':['switch.hall'],
                       'rules':[{'id':'fade','name':'Fade','enabled':True,'trigger':{'type':'input','source':'mqtt_device|d|toggle||','gesture':'double_auto'},'action':{'type':'slow_off','duration_seconds':300}}]})
entry={'id':'demo','title':'LightLayer','managed_lights':[zone],'revision':'rev','shared_behaviors':[],'lighting_schemes':[],'entity_areas':{}}
data={'entries':[entry],'devices':[device],'entity_meta':{},'areas':[],'defaults':DEFAULTS,'version':'1.0.0b53'}
library={'installed_switches':{'scope':'lightlayer','devices':[device]},'presets':[],
         'converter_catalog':{'converter_version':'26.143.0','models':[{'vendor':'SONOFF','model':'ZBMINIR2','actions':['toggle','double_click'],'variants':1},{'vendor':'IKEA','model':'E2490','actions':['on'],'variants':1}],
                              'firmware_rules':[{'vendor':'SONOFF','model':'ZBMINIR2','minimum':'1.1.0','actions_before':['toggle'],'actions_from':['toggle','double_click']}]},
         'matter_catalog':[{'vendor':'IKEA','model':'BILRESA scroll wheel (E2490)','aliases':['E2490'],'firmware':['1.8.7','1.9.15'],'layout':'wheel','controls':9,'events':['long_press'],'source':'https://example.com','evidence':'Reference'}]}
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get('LIGHTLAYER_CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None),args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1400,'height':1000});errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.set_default_timeout(10000)
    page.set_content('<lightlayer-panel style="height:100vh"></lightlayer-panel>')
    page.add_script_tag(content=frontend_script())
    page.evaluate('''([data,lib,device])=>{
      const panel=document.querySelector('lightlayer-panel');window.confirm=()=>true;window.saves=[];
      const original=JSON.stringify(data.entries[0].managed_lights[0]);
      window.resetReview=()=>{data.entries[0].managed_lights[0]=JSON.parse(original);data.entries[0].revision='rev';};
      panel.hass={user:{is_admin:true},states:{'light.hall':{state:'off',attributes:{friendly_name:'Hall',supported_color_modes:['brightness']}},'switch.hall':{state:'on',attributes:{}}},callWS:async(msg)=>{
        if(msg.type.endsWith('/switch_presets')&&msg.catalog_only){
          const local={origin:'learned',kind:'z2m_action',gesture:'native',actions:['toggle','double_click'],
            device:{manufacturer:'SONOFF',model:'ZBMINIR2'},modes:{detach_relay:['on']}};
          return {...lib,presets:[local,{...local,device:{manufacturer:'Local',model:'Remote'},modes:{}}],
            converter_devices:[{vendor:'Live',model:'Unmapped',actions:['hold']}],
            converter_catalog:{models:[...lib.converter_catalog.models,
              {vendor:'Power',model:'Relay',relay_modes:[{kind:'detach',property:'detach_relay'}]}]}};
        }
        if(msg.type.endsWith('/switch_presets'))return lib;
        if(msg.type.endsWith('/device_info'))return device;
        if(msg.type.endsWith('/save_zone')){window.saves.push(JSON.parse(JSON.stringify(msg)));data.entries[0].managed_lights[0]=msg.zone;data.entries[0].revision='next';return {saved:true,light_key:'hall'};}
        if(msg.type.endsWith('/recipe_updates_available'))return {offers:[],alternatives:[],automatic_offers:[]};
        return data;
      }};
    }''',[data,library,device])
    open_light(page,'hall')
    page.locator('#lightlayer-inputs').evaluate('el=>el.open=true')
    page.evaluate("document.querySelector('lightlayer-panel')._devices=[{id:'d',name:'Hall relay'}]")
    page.locator('.input-group').filter(has=page.locator('[data-action="review-linked-switch"]')).locator('[data-edit-device]').click()
    selector=page.locator('dialog[open] [data-input-source]')
    draft="document.querySelector('lightlayer-panel')._draft"
    assert selector.input_value()=='mqtt_device'
    selector.select_option('auto')
    assert page.evaluate(f"{draft}.sources[0].kind==='z2m_action' && {draft}.sources[0].auto_source")
    assert page.evaluate(f"{draft}.rules[0].trigger.source==='z2m_action|zigbee2mqtt/hall|toggle'")
    selector.select_option('mqtt_device')
    assert page.evaluate(f"{draft}.rules[0].trigger.source==='mqtt_device|d|toggle||'")
    selector.select_option('z2m_action')
    assert page.evaluate(f"!{draft}.sources[0].auto_source && {draft}.sources.length===1")
    page.locator('dialog[open] [data-cancel-device]').click()
    assert page.evaluate(f"{draft}.sources[0].kind==='mqtt_device' && !('auto_source' in {draft}.sources[0])")
    page.locator('.input-group [data-edit-device]').first.click()
    page.locator('[data-action="review-linked-switch"]').click()
    apply=page.locator('[data-action="apply-inventory-mapping"][data-zone-key="hall"]')
    apply.wait_for()
    assert page.get_by_text('Back to light',exact=True).is_visible()
    assert 'old trigger is removed, not duplicated' in page.locator('#learn-device-card').inner_text()
    assert 'Add input: double_click' in page.locator('#learn-device-card').inner_text()
    apply.click()
    page.wait_for_function("document.querySelector('lightlayer-panel')._mode==='zone' && !document.querySelector('lightlayer-panel')._busy")
    page.get_by_text('Reviewed mapping saved. Physically test this switch.',exact=True).wait_for()
    assert page.evaluate("window.saves.length===1 && window.saves[0].revision==='rev' && window.saves[0].zone.sources.every(s=>s.kind==='z2m_action')")
    assert page.evaluate("window.saves[0].zone.rules[0].trigger.source==='z2m_action|zigbee2mqtt/hall|toggle' && window.saves[0].zone.rules[0].action.duration_seconds===300")
    # Start with exactly the original saved configuration again and enter
    # via Installed switches, not the editor. Applying returns to the list.
    page.evaluate("async()=>{window.resetReview();await document.querySelector('lightlayer-panel')._load();}")
    open_settings(page)
    page.locator('[data-global=device-library]').click()
    page.locator('[data-action=devices-tab][data-kind=switch]').click()
    scope=page.locator('[data-scope]')
    listing=page.locator('[data-device-list]')
    assert 'Hall relay' not in listing.inner_text()
    assert 'Unmapped' not in listing.inner_text()
    assert 'Power' not in listing.inner_text()
    assert listing.inner_text().count('ZBMINIR2')==1
    scope.select_option('local')
    assert page.locator('[data-details]').count()==2
    assert 'Remote' in listing.inner_text() and 'IKEA' not in listing.inner_text()
    page.locator('[data-device-browser] [data-device-search]').fill('sonoff')
    page.locator('[data-details]').click()
    assert 'Learned recipe' in page.locator('dialog').inner_text()
    assert 'double_click' in page.locator('dialog').inner_text()
    page.keyboard.press('Escape')
    scope.select_option('catalog')
    assert page.locator('[data-details]').count()==1
    page.locator('[data-action=devices-tab][data-kind=relay]').click()
    assert 'Power' in listing.inner_text()
    scope.select_option('local')
    assert 'ZBMINIR2' in listing.inner_text() and 'Remote' not in listing.inner_text()
    assert page.locator('[data-details]').count()==1
    page.locator('[data-action=devices-tab][data-kind=switch]').click()
    page.locator('[data-global="switch-library"]').click()
    if not page.locator('#inventory-search').is_visible():
        page.locator('.tab[data-action="switch-library-tab"][data-tab="installed"]').click()
    page.get_by_role('button',name='Review',exact=True).click()
    apply.wait_for();apply.click()
    page.locator('#inventory-search').wait_for()
    assert page.evaluate("window.saves.length===2 && document.querySelector('lightlayer-panel')._switchLibraryTab==='installed'")
    assert page.get_by_role('button',name='Review',exact=True).count()==0
    assert page.locator('.inventory-row .catalog-link').count()==0
    assert page.get_by_text('Converter mapping · no recipe linked',exact=False).is_visible()
    # The installed row exposes its actual mapped actions and opens the exact
    # device configuration within the single provider-agnostic model catalog.
    page.locator('.inventory-menu summary').click()
    page.get_by_role('button',name='View configuration',exact=True).click()
    page.get_by_role('heading',name='SONOFF · ZBMINIR2',exact=True).wait_for()
    assert page.get_by_text('Configurations in use',exact=True).is_visible()
    config=page.locator('details.catalog-use')
    assert config.count()==1, config.count()
    assert not config.evaluate('el=>el.open'), 'Configuration expanded on entry'
    assert not page.get_by_text('Converter mapping · no recipe linked',exact=True).is_visible()
    config.locator('summary').click()
    assert page.get_by_text('Converter mapping · no recipe linked',exact=True).is_visible()
    page.evaluate("document.querySelector('lightlayer-panel')._render()")
    assert config.evaluate('el=>el.open'), 'Configuration lost its expanded state on redraw'
    assert page.locator('h3').filter(has_text='Configurations in use').evaluate("el=>el.compareDocumentPosition(el.parentElement.querySelector('.catalog-variant')) & Node.DOCUMENT_POSITION_PRECEDING")
    config.locator('summary').click()
    comparison=page.locator('.catalog-capability-table')
    assert comparison.count()==1
    assert comparison.get_by_text('Native double press',exact=True).is_visible()
    assert comparison.get_by_text('Long press',exact=True).is_visible()
    firmware=page.locator('details.catalog-disclosure').filter(has_text='Firmware compatibility')
    sources=page.locator('details.catalog-disclosure').filter(has_text='Technical details and converter sources')
    assert not firmware.evaluate('el=>el.open') and not sources.evaluate('el=>el.open')
    assert not page.get_by_text('Firmware before 1.1.0',exact=True).is_visible()
    firmware.locator('summary').click()
    assert page.get_by_text('Firmware before 1.1.0',exact=True).is_visible()
    page.evaluate("document.querySelector('lightlayer-panel')._render()")
    assert firmware.evaluate('el=>el.open') and not sources.evaluate('el=>el.open')
    sources.locator('summary').click()
    assert page.get_by_text('Zigbee2MQTT · Advertised by installed converter',exact=True).is_visible()
    assert page.evaluate("window.saves.length===2")
    # Compact comparison does not overflow a mobile panel.
    page.set_viewport_size({'width':650,'height':900})
    assert comparison.evaluate('el=>el.scrollWidth<=el.clientWidth+1')
    page.set_viewport_size({'width':1400,'height':1000})
    page.get_by_role('button',name='Back to installed switches',exact=True).click()
    page.locator('#inventory-search').wait_for()
    page.locator('[data-action="switch-library-tab"][data-tab="catalog"]').click()
    page.locator('#catalog-provider').select_option('Matter')
    assert page.get_by_text('IKEA · E2490',exact=True).is_visible()
    assert not page.get_by_text('SONOFF · ZBMINIR2',exact=True).is_visible()
    row=page.locator('.catalog-row').filter(has_text='IKEA · E2490')
    assert 'Zigbee2MQTT' in row.inner_text() and 'Matter' in row.inner_text()
    row.get_by_role('button',name='View details').click()
    page.get_by_role('heading',name='IKEA · E2490',exact=True).wait_for()
    assert page.locator('.catalog-capability-table').count()==2
    assert not page.locator('details.catalog-disclosure').filter(has_text='Technical details and converter sources').get_by_text('1.8.7, 1.9.15',exact=True).is_visible()
    page.locator('details.catalog-disclosure').filter(has_text='Technical details and converter sources').locator('summary').click()
    assert page.locator('details.catalog-disclosure').filter(has_text='Technical details and converter sources').get_by_text('1.8.7, 1.9.15',exact=True).is_visible()
    assert page.get_by_text('Zigbee2MQTT · Bundled model capabilities',exact=True).is_visible()
    assert page.get_by_text('Matter · Documented model reference',exact=True).is_visible()
    assert page.evaluate("window.saves.length===2")
    # Add an independently supplied equivalent recipe alongside a learned one.
    # The explicit matching choice records provenance without touching behavior.
    page.evaluate("""()=>{const p=document.querySelector('lightlayer-panel'),ws=p._hass.callWS,zone=p._zones[0],info=p._library.installed_switches.devices.find(d=>d.id==='d');
        const local={id:'a'.repeat(20),device:{manufacturer:'SONOFF',model:'ZBMINIR2',firmware:'1.1.1',integrations:['mqtt']},origin:'learned',kind:'z2m_action',gesture:'native',actions:['toggle','double_click'],window_ms:650,gap_ms:50,modes:{}};
        const official={...local,id:'b'.repeat(20),origin:'community'};
        const resolved={id:local.id,preset:local,revision:'c'.repeat(64),sources:zone.sources};
        const bundled={...resolved,id:official.id,preset:official};
        info.presets=[resolved];info.library_presets=[resolved,bundled];
        const library={...p._library,presets:[local,official],duplicate_matches:[{id:'identical',local_id:local.id,official_id:official.id,local,official}]};
        window.removals=[];p._hass.callWS=async(msg)=>{
          if(msg.type.endsWith('/switch_presets'))return library;
          if(msg.type.endsWith('/device_info')&&msg.device_id==='d')return info;
          if(msg.type.endsWith('/switch_preset_duplicate_resolve')){window.removals.push(msg);library.duplicate_matches=[];library.presets=[official];info.presets=[bundled];info.library_presets=[bundled];return {decision:msg.decision};}
          return ws(msg);
        };
        window.previousInputs=JSON.stringify(zone.sources);window.previousRules=JSON.stringify(zone.rules);
      }""")
    page.locator('.tab[data-action="switch-library-tab"][data-tab="installed"]').click()
    page.locator('.inventory-menu summary').click()
    page.get_by_role('button',name='Choose profile',exact=True).click()
    match=page.get_by_role('button',name='Apply bundled recipe',exact=True)
    match.wait_for();match.click()
    page.wait_for_function("window.saves.length===3 && window.removals.length===1")
    assert page.evaluate("window.saves[2].zone.recipe_links[0].preset_id==='b'.repeat(20) && JSON.stringify(window.saves[2].zone.sources)===window.previousInputs && JSON.stringify(window.saves[2].zone.rules)===window.previousRules")
    assert page.evaluate("window.removals[0].decision==='use_official'")
    # Extend the actual selected bundled profile from its catalog detail.
    page.evaluate("""()=>{const p=document.querySelector('lightlayer-panel'),ws=p._hass.callWS,library=p._library,info=library.installed_switches.devices.find(d=>d.id==='d');
        p._hass.callWS=async(msg)=>{
          if(msg.type.endsWith('/switch_preset_save')){
            window.extended=msg;
            const variant={...msg.preset,id:'e'.repeat(20),variant:{base_id:msg.base_preset_id,id:'f'.repeat(20),name:msg.variant_name}};
            const resolved={id:variant.id,preset:variant,revision:'1'.repeat(64),sources:p._zones[0].sources};
            library.presets.push(variant);info.presets.push(resolved);info.library_presets.push(resolved);
            return {saved:true,id:variant.id};
          }
          if(msg.type.endsWith('/switch_presets'))return library;
          if(msg.type.endsWith('/device_info')&&msg.device_id==='d')return info;
          return ws(msg);
        };
      }""")
    page.locator('.tab[data-action="switch-library-tab"][data-tab="installed"]').click()
    page.locator('.inventory-menu summary').click()
    page.get_by_role('button',name='View configuration',exact=True).click()
    assert page.get_by_text('Configuration profiles',exact=True).is_visible()
    profile=page.locator('details[id^="profile-tech-"]')
    assert profile.count()==1 and not profile.evaluate('el=>el.open')
    assert page.get_by_text('Profile inputs',exact=True).is_visible()
    assert not profile.get_by_text('Native event debounce',exact=True).is_visible()
    profile.locator('summary').click()
    assert profile.get_by_text('Native event debounce',exact=True).is_visible()
    profile.locator('summary').click()
    page.get_by_role('button',name='Extend profile',exact=True).click()
    page.locator('[data-manual-preset="variant_name"]').fill('Hall custom timing')
    page.locator('[data-manual-preset="window_ms"]').fill('825')
    page.get_by_role('button',name='Save extended profile',exact=True).click()
    page.wait_for_function("window.extended?.variant_name==='Hall custom timing' && document.querySelector('lightlayer-panel')._manualPreset===null")
    page.locator('.tab[data-action="switch-library-tab"][data-tab="installed"]').click()
    page.locator('.inventory-menu summary').click()
    page.get_by_role('button',name='Choose profile',exact=True).click()
    page.get_by_role('button',name='Use Hall custom timing',exact=True).click()
    page.wait_for_function("window.saves.length===4")
    assert page.evaluate("window.saves[3].zone.double_press_window_ms===825 && window.saves[3].zone.recipe_links[0].policy==='custom' && JSON.stringify(window.saves[3].zone.sources)===window.previousInputs")
    assert not errors,errors
    browser.close()
print('Installed and light-origin switch mapping review applies exact transport migration and returns to origin.')
