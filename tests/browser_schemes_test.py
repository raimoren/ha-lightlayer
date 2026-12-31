"""Mock HA frontend regression test, requires playwright and Chromium."""
from frontend_test_helpers import frontend_script, open_light
import json,sys,types
from pathlib import Path
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
js=frontend_script()
pkg=types.ModuleType('lightlayer_test');pkg.__path__=[str(root/'custom_components/lightlayer')];sys.modules['lightlayer_test']=pkg
from lightlayer_test.const import DEFAULTS
from lightlayer_test.behaviors import migrate_behaviors
zones=[{**DEFAULTS,'key':'hall','name':'Předsíň','lights':['light.hall_1','light.hall_2'],'sources':[{'kind':'mqtt_device','device_id':'d1','subtype':'toggle'}],'relay_outputs':['switch.hall'],'delay_ms':400,'per_light':{'light.hall_2':{'extra_delay_ms':200,'fade_in':4}}}, {**DEFAULTS,'key':'bed','name':'Ložnice','lights':['light.bed'],'sources':[{'kind':'mqtt_device','device_id':'d2','subtype':'single_l1'}],'wakeup_alarm_entity':'sensor.next_alarm'}, {**DEFAULTS,'key':'kitchen','name':'Kuchyně','lighting_type':'DIRECT_CONNECT_SMART_LIGHT','lights':['light.counter'],'motion_entity':'binary_sensor.presence','motion_mode':'presence','fade_out':15}]
rules=[{'id':'r1','name':'Night mode','enabled':True,'trigger':{'type':'home_mode','mode':'sleep'},'when':{'period':'any','light_state':'any','home_mode':'sleep','cooldown':0},'action':{'type':'off'},'targets':['hall','kitchen']}, {'id':'r2','name':'Presence when home','enabled':True,'trigger':{'type':'entity','entity_id':'binary_sensor.presence','to':'on'},'when':{'home_mode':'home','period':'any','light_state':'any','cooldown':0},'action':{'type':'on','brightness_pct':85},'targets':['kitchen']}]
areas=[{'id':i,'name':n} for i,n in [('hall','Předsíň'),('bed','Ložnice'),('kitchen','Kuchyně')]]
states={};meta={}
for z in zones:
 for eid in [*z['lights'],*z['relay_outputs'],z['motion_entity'],z['wakeup_alarm_entity']]:
  if eid:states[eid]={'state':'off','attributes':{'friendly_name':eid.split('.')[1].replace('_',' ').title(),'supported_features':32,'supported_color_modes':['color_temp']}};meta[eid]={'area_id':z['key']}
states['select.lightlayer_mode']={'state':'home','attributes':{}}
states['light.free']={'state':'off','attributes':{'friendly_name':'Free bulb'}};meta['light.free']={'area_id':'hall'}
meta['light.hall_1']['hidden_by']='integration'
meta['binary_sensor.presence']['hidden_by']='integration'
meta['binary_sensor.presence']['platform']='mqtt'
meta['binary_sensor.presence']['name']='Presence sensor'
zones[0]['hide_managed_lights']=True
zones=[migrate_behaviors(z) for z in zones]
entry={'id':'demo','title':'LightLayer','managed_lights':zones,'entity_areas':{z['key']:z['key'] for z in zones},'shared_behaviors':rules,'lighting_schemes':[],'revision':'x','home_mode':'home','mode_entity_id':'select.lightlayer_mode'}
entry['light_entity_ids']={'bed':'light.virtual_bed'}
states['light.virtual_bed']={'state':'on','attributes':{'sleep_fade_active':True,'sleep_fade_status':'running','sleep_fade_remaining_seconds':300}}
entry['visibility_policy']={'default':'zone','overrides':{}}
entry['visibility_entities']=[{'entity_id':eid,'registry_id':eid,'roles':['Presence' if eid.startswith('binary_sensor.') else 'Alarm' if eid.startswith('sensor.') else 'Relay output' if eid.startswith('switch.') else 'Light output'],'zones':[m['area_id']],'eligible':True,'legacy_hide':eid.startswith('light.hall_'),'override':'inherit','requested_hide':eid.startswith('light.hall_'),'hidden_by':m.get('hidden_by')} for eid,m in meta.items() if eid!='light.free']
data={'entries':[entry],'areas':areas,'entity_meta':meta,'devices':[{'id':'d1','name':'SONOFF Hallway','model':'ZBMINIR2','area_id':'hall'},{'id':'d2','name':'Aqara T2','model':'LLKZMK12LM','area_id':'bed'}],'defaults':DEFAULTS,'version':'1.0.0b53'}
from copy import deepcopy
entry['lighting_schemes']=[{'id':'p_main','name':'Everyday','targets':['hall'],'settings':{**{k:DEFAULTS[k] for k in ('day_start','day_brightness','day_kelvin','evening_start','evening_brightness','evening_kelvin','night_start','night_brightness','night_kelvin','schedule_mode','profile_apply_mode','fade_in','fade_out','delay_ms','fade_strategy','reverse_off')},'day_brightness':66,'night_brightness':8,'set_color_temperature':True}}]
entry['managed_lights'].append({**deepcopy(DEFAULTS),'key':'relay','name':'Conventional relay','lights':[],'relay_outputs':['switch.normal'],'sources':[],'lighting_type':'SMART_RELAY_NORMAL_LIGHT'})
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path=__import__('os').environ.get('LIGHTLAYER_CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None),args=['--no-sandbox']);page=browser.new_page(viewport={'width':1500,'height':1000});errors=[];page.set_default_timeout(6000);page.on('pageerror',lambda e: errors.append(str(e)));page.set_content('<html><body style="margin:0;background:#14161b"><lightlayer-panel style="height:100vh"></lightlayer-panel></body></html>');page.add_script_tag(content=js)
 page.evaluate('''([data,states])=>{let el=document.querySelector('lightlayer-panel');window.calls=[];window.confirm=()=>true;el.hass={states,callWS:async(msg)=>{window.calls.push(structuredClone(msg));const e=data.entries[0];if(msg.type.endsWith('/validate_input_bindings'))return {issues:[]};if(msg.type.endsWith('/save_zone')){const i=e.managed_lights.findIndex(z=>z.key===msg.light_key);e.managed_lights[i]=structuredClone(msg.zone);delete e.managed_lights[i].scheme_id;for(const p of e.lighting_schemes){p.targets=p.targets.filter(k=>k!==msg.light_key);if(p.id===msg.profile_id)p.targets.push(msg.light_key);}return {saved:true,light_key:msg.light_key};}if(msg.type.endsWith('/save_shared')){e.lighting_schemes=msg.profiles.map((p,i)=>({...p,id:p.id||'p_'+i}));return {saved:true,rules:msg.rules.length,profiles:e.lighting_schemes.length};}return data;}};}''',[data,states]);page.wait_for_timeout(200)
 open_light(page, 'hall');assert page.locator('[data-field="scheme_id"]').input_value()=='p_main';assert page.locator('[data-field="day_brightness"]').count()==0;assert '66%' in page.locator('[data-scheme-preview]').inner_text();assert '07:00 – 18:00' in page.locator('[data-scheme-preview]').inner_text();page.locator('[data-field="scheme_id"]').scroll_into_view_if_needed();page.screenshot(path=str(root/'scheme_inherited.png'))
 page.locator('[data-field="scheme_id"]').select_option('');assert page.locator('[data-field="day_brightness"]').input_value()=='85';
 page.locator('[data-chart=local] [data-track=brightness] [data-node="0"]').click()
 page.locator('.ll-point-editor [name=brightness]').fill('73')
 page.locator('.ll-point-editor [type=submit]').click()
 assert page.locator('[data-field=day_brightness]').input_value()=='73'
 night=page.locator('[data-field=night_start]')
 previous=night.input_value()
 night.fill('01:00')
 assert page.locator('[data-field$="_start"][type=time]').first.input_value()=='01:00'
 night.fill(previous)
 page.locator('[data-field="scheme_id"]').select_option('p_main');assert page.locator('[data-field="day_brightness"]').count()==0;page.locator('[data-action="save-zone"]').click();page.wait_for_timeout(100);assert page.evaluate("window.calls.filter(x=>x.type.endsWith('/save_zone')).at(-1).zone.day_brightness") ==73
 page.locator('[data-field="scheme_id"]').select_option('');assert page.locator('[data-field="day_brightness"]').input_value()=='73';page.locator('[data-action="save-zone"]').click();page.wait_for_timeout(100);assert page.evaluate("window.calls.filter(x=>x.type.endsWith('/save_zone')).at(-1).profile_id")==''
 page.locator('[data-chart=local] [data-interpolation=linear]').click()
 assert page.locator('[data-field=day_brightness]').input_value()=='73'
 page.locator('[data-chart=local] [data-schedule-op=new]').click()
 assert page.locator('[data-chart=local] [data-interpolation=linear]').get_attribute('aria-pressed')=='true'
 page.locator('.ll-point-editor [name=dest][value="2"]').check()
 page.locator('.ll-point-editor [type=submit]').click()
 plot=page.locator('[data-chart=local] [data-track=brightness]')
 handle=plot.locator('[data-node="3"]')
 handle.scroll_into_view_if_needed()
 box=handle.bounding_box()
 x,y=box['x']+box['width']/2,box['y']+box['height']/2
 page.mouse.move(x,y)
 page.mouse.down()
 page.mouse.move(x+plot.bounding_box()['width']/24,y,steps=5)
 page.mouse.up()
 assert page.locator('[data-period-field=time]').first.input_value()=='08:00'
 page.locator('[data-schedule-tab="0"]').click()
 assert page.locator('[data-period-field=time]').first.input_value()=='07:00'
 page.locator('[data-action="save-zone"]').click()
 page.wait_for_function("calls.some(c=>c.type.endsWith('/save_zone')&&JSON.stringify(c).includes('08:00'))")
 open_light(page, 'relay');page.locator('[data-original-wiring]').click();assert page.locator('#add-light').count()==0;assert page.locator('#add-relay').count()==1;assert page.locator('[data-field="day_brightness"]').count()==0;assert page.locator('[data-field="fade_in"]').count()==0;assert page.locator('[data-field="power_ready_timeout"]').count()==0;page.locator('#behavior-add-toggle').click();assert page.locator('[data-kind="wake_up"]').is_disabled();page.keyboard.press('Escape');page.locator('[data-field="lighting_type"]').scroll_into_view_if_needed();page.screenshot(path=str(root/'scheme_relay.png'))
 page.locator('[data-field="lighting_type"]').select_option('SMART_RELAY_SMART_LIGHT');assert page.locator('#add-light').count()==1;assert page.locator('#add-relay').count()==1;assert 'Output selection does not yet match' in page.locator('.editor').inner_text();open_light(page, 'kitchen');page.locator('[data-original-wiring]').click();assert page.locator('[data-field="lighting_type"]').input_value()=='DIRECT_CONNECT_SMART_LIGHT';assert page.locator('#add-relay').count()==0;assert page.locator('[data-action="enable-power-relay"]').is_visible();assert page.locator('#lightlayer-gestures').count()==0
 page.evaluate('''()=>{
   const p=document.querySelector('lightlayer-panel'),original=p._hass.callWS;
   p._hass.user={is_admin:true};
   p._hass.callWS=async m=>m.type==='lightlayer/light_capabilities'?{lights:Object.fromEntries(m.entity_ids.map(id=>[id,{available:true,brightness:true,color_temperature:false}]))}:original(m);
 }''')
 page.locator('[data-global="profiles"]').click()
 page.locator('[data-action="edit-preset"]').first.click()
 page.locator('[data-chart=shared] [data-track=brightness] [data-node="0"]').click()
 page.locator('.ll-point-editor [name=brightness]').fill('62')
 page.locator('.ll-point-editor [type=submit]').click()
 assert page.locator('[data-preset-field=day_brightness]').input_value()=='62'
 chart=page.locator('[data-chart=shared]')
 profile_mode=page.locator('[data-preset-field=profile_apply_mode]')
 profile_mode.select_option('continuous')
 assert chart.locator('#lux-feedback').is_visible()
 profile_mode.select_option('on_turn_on')
 assert not chart.locator('#lux-feedback').count()
 smooth=chart.locator('[data-interpolation=linear]')
 assert smooth.count()==1
 smooth.click()
 assert page.locator('.scheme-edit-period').count()==3
 assert ' L' in chart.locator('[data-track=brightness] path').get_attribute('d')
 assert 'Smooth transitions' in page.locator('[data-preset-schedule]').inner_text()
 toggle=chart.locator('[data-enable-colors]')
 band=chart.locator('[data-track=rgb]')
 assert not toggle.is_checked() and not band.count()
 assert chart.locator('.ll-fill').count()==2
 assert chart.locator('.ll-fill').evaluate_all("els=>els.every(e=>getComputedStyle(e).clipPath.startsWith('polygon'))")
 toggle.check()
 band.locator('[data-node="0"]').click()
 picker=page.locator('.ll-point-editor [name=rgb]')
 picker.evaluate("(e)=>{e.value='#ec4974';e.dispatchEvent(new Event('input'))}")
 page.locator('.ll-point-editor [type=submit]').click()
 assert '#ec4974' in band.locator('[data-node="0"]').get_attribute('title')
 toggle.uncheck()
 assert not band.count()
 toggle.check()
 assert '#ec4974' in band.locator('[data-node="0"]').get_attribute('title')
 night=page.locator('[data-preset-field=night_start]')
 previous=night.input_value()
 night.fill('01:00')
 assert page.locator('[data-preset-field$="_start"][type=time]').first.input_value()=='01:00'
 night.fill(previous)
 page.locator('[data-action=named-schedule]').click()
 assert smooth.get_attribute('aria-pressed')=='true'
 chart.locator('[data-interpolation=step]').click()
 basis=page.locator('[data-basis=shared]')
 basis.select_option('sun')
 assert '#ec4974' in band.locator('[data-node="0"]').get_attribute('title')
 toggle.uncheck()
 assert page.locator('[data-period-field=anchor]').evaluate_all('xs=>xs.map(x=>x.value)')==['sunrise','sunset','clock']
 basis.select_option('fixed')
 assert page.locator('[data-period-field=anchor]').evaluate_all('xs=>xs.every(x=>x.value==="clock")')
 page.locator('[data-action=basic-schedule]').click()
 target=page.locator('[data-multi=preset]')
 target.get_by_role('combobox').click()
 target.locator('[data-value=hall]').click()
 status=page.locator('[data-shared-support] summary')
 status.wait_for()
 assert 'Unsupported' in status.get_attribute('title') and '⚠' in status.inner_text()
 target.locator('[data-remove=hall]').click()
 target.get_by_role("combobox").press("Escape")
 assert status.is_hidden()
 page.locator('[data-action="close-preset"]').click()
 page.locator('[data-action="new-preset"]').click();assert page.locator('.scheme-edit-period').count()==3;assert page.locator('[data-preset-name]').input_value()=='New lighting scheme';page.evaluate("""document.querySelector('lightlayer-panel')._hass.states['sensor.garden']={state:'40',attributes:{device_class:'illuminance'}}""")
 page.locator('[data-preset-field="schedule_mode"]').select_option('illuminance')
 page.locator('[data-lux-field="schedule_sensor"]').select_option('sensor.garden')
 page.locator('[data-lux-field="schedule_high"]').fill('250')
 page.locator('[data-lux-field="schedule_high"]').press('Tab')
 assert '250 lx' in page.locator('[data-preset-schedule]').inner_text()
 page.evaluate("document.querySelector('lightlayer-panel')._hass.states['number.low']={state:'20',attributes:{}}")
 page.locator('[data-threshold-mode="20"]').select_option('entity')
 page.locator('[data-lux-field="schedule_low"]').select_option('number.low')
 assert 'number.low' in page.locator('[data-preset-schedule]').inner_text()
 page.locator('[data-preset-name]').fill('Quiet evening');page.locator('[data-preset-name]').press('Tab');page.locator('[data-preset-field="set_color_temperature"]').uncheck();assert page.locator('[data-preset-field="day_kelvin"]').count()==0;page.locator('[data-preset-field="night_brightness"]').fill('5');page.locator('[data-preset-field="night_brightness"]').press('Tab');assert '5%' in page.locator('[data-preset-schedule]').inner_text();page.locator('[data-preset-name]').scroll_into_view_if_needed();page.screenshot(path=str(root/'scheme_central.png'));page.locator('[data-action="save-shared"]').click();page.wait_for_timeout(100);assert page.evaluate("window.calls.filter(x=>x.type.endsWith('/save_shared')).at(-1).profiles.at(-1).targets.length")==0
 open_light(page, 'bed');assert page.locator('[data-field="scheme_id"] option').count()==3;page.set_viewport_size({'width':390,'height':844});page.locator('[data-field="scheme_id"]').scroll_into_view_if_needed();page.screenshot(path=str(root/'scheme_mobile.png'));assert not errors,errors;browser.close()
 print('Lighting scheme UI passed: central unassigned scheme, save, inheritance, custom restoration, adaptive types, mobile, no JS errors.')
