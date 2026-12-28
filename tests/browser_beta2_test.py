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
zones=[{**DEFAULTS,'key':'hall','name':'Předsíň','lights':['light.hall_1','light.hall_2'],'sources':[{'kind':'mqtt_device','device_id':'d1','subtype':'toggle'}],'relay_outputs':['switch.hall'],'delay_ms':400,'per_light':{'light.hall_2':{'extra_delay_ms':200,'fade_in':4}}}, {**DEFAULTS,'key':'bed','name':'Ložnice','lights':['light.bed'],'sources':[{'kind':'mqtt_device','device_id':'d2','subtype':'single_l1'}],'wakeup_alarm_entity':'sensor.next_alarm'}, {**DEFAULTS,'key':'kitchen','name':'Kuchyně','lights':['light.counter'],'motion_entity':'binary_sensor.presence','motion_mode':'presence','fade_out':15}]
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
# Exercise actual panel and a separate household control with mock HA calls.
entry['managed_lights'][1]['scheme_resume']='manual'
states['light.virtual_bed']['attributes'].update(observed_state='on',scheme_resume_policy='manual',scheme_override_active=True,scheme_override_attributes=['brightness'],scheme_period='Quiet evening',scheme_brightness=35,scheme_kelvin=2700,output_verification={'light.bed':{'status':'confirmed'}})
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path=__import__('os').environ.get('LIGHTLAYER_CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None),args=['--no-sandbox']);page=browser.new_page(viewport={'width':1500,'height':1000});errors=[];page.set_default_timeout(6000);page.on('pageerror',lambda e: errors.append(str(e)));page.set_content('<html><body style="margin:0;background:#14161b"><lightlayer-panel style="height:100vh"></lightlayer-panel></body></html>');page.add_script_tag(content=js)
 page.evaluate('''([data,states])=>{let el=document.querySelector('lightlayer-panel');window.calls=[];window.confirm=()=>true;el.hass={states,callWS:async(msg)=>{window.calls.push(structuredClone(msg));const e=data.entries[0];if(msg.type.endsWith('/effective_day'))return {today:false,reference:'2026-12-26T00:00:00+01:00',seconds:86400,points:[[0,10],[86400,80]],ticks:[],active:{name:'Night',brightness:10,kelvin:2200},upcoming:{name:'Morning',at:'2026-12-26T07:21:00+01:00'},omitted:[{name:'Weekend',reason:'weekday'}],rows:[{name:'<b>Morning</b>',at:'2026-12-26T07:21:00+01:00',brightness:80,kelvin:4000,shadowed:true}]};if(msg.type.endsWith('/save_shared')){e.lighting_schemes=msg.profiles.map((p,i)=>({...p,id:p.id||'p_'+i}));return {saved:true,rules:msg.rules.length,profiles:e.lighting_schemes.length};}if(msg.type.endsWith('/resume_scheme'))return {resumed:true};if(msg.type.endsWith('/replace_output'))return {old:msg.old,new:msg.new,before:{state:'on',color_modes:['color_temp'],transition:true},after:{state:'off',color_modes:['brightness'],transition:false},changed_lights:1,changed_shared_behaviors:0,applied:!!msg.apply};return data;}};}''',[data,states]);page.wait_for_timeout(200)
 page.locator('[data-live-action="resume-scheme"][data-key="bed"]').click();assert page.evaluate("window.calls.some(x=>x.type.endsWith('/resume_scheme')&&x.light_key==='bed')")
 page.locator('[data-global="profiles"]').first.click();page.locator('[data-action="new-preset"]').click();page.locator('[data-action="named-schedule"]').click();assert page.locator('[data-period-field="name"]').count()==3
 days=page.locator('[data-multi=days-shared-0]')
 page.locator('#advanced-days-shared-0 summary').click()
 days.get_by_role('combobox').click()
 days.locator('[data-ms-clear]').click()
 assert not days.locator('[data-remove]').count()
 days.locator('[data-ms-all]').click()
 assert days.locator('[data-remove]').count()==7
 days.get_by_role('combobox').press('Escape')
 page.locator('[data-period-field="name"]').first.fill('Morning');page.locator('[data-period-field="name"]').first.press('Tab');page.locator('[data-period-field="anchor"]').first.select_option('sunrise');page.locator('[data-period-field="offset"]').first.fill('-30');page.locator('[data-period-field="offset"]').first.press('Tab');page.locator('[data-period-interpolation]').select_option('linear');page.locator('[data-action="add-period"]').click();assert page.locator('[data-period-field="name"]').count()==4
 page.locator('[data-period-field="name"]').last.fill('Lunch');page.locator('[data-period-field="name"]').last.press('Tab');page.locator('[data-week-day="5"]').click();assert 'Smooth transitions' in page.locator('.named-schedule').last.inner_text();page.locator('.named-schedule').last.scroll_into_view_if_needed();page.screenshot(path=str(root/'beta2_schedule.png'))
 page.locator('[data-action=effective-day]').last.click()
 preview=page.locator('[data-effective-preview]').last
 assert '07:21' in preview.inner_text() and '<b>Morning</b>' in preview.inner_text()
 assert 'Skipped' in preview.inner_text() and preview.locator('polyline').count()==1
 preview.locator('summary').click()
 assert 'Weekend' in preview.inner_text() and 'Not scheduled' in preview.inner_text()
 assert page.evaluate("calls.filter(c=>c.type.endsWith('/effective_day')).at(-1).weekday")==5
 page.locator('[data-chart=shared] [data-track=brightness] [data-node="0"]').click()
 page.locator('.ll-point-editor [name=brightness]').fill('49')
 page.locator('.ll-point-editor [type=submit]').click()
 page.locator('[data-action="save-shared"]').click();page.wait_for_timeout(150);saved=page.evaluate("window.calls.filter(x=>x.type.endsWith('/save_shared')).at(-1).profiles.at(-1).settings");assert saved['schedule_interpolation']=='linear' and saved['schedule_periods'][0]['offset']==-30 and len(saved['schedule_periods'])==5,saved
 assert saved['schedule_periods'][0]['weekdays']==[0,1,2,3,4,6]
 assert saved['schedule_periods'][1]['weekdays']==[5] and saved['schedule_periods'][1]['brightness']==49
 page.locator('[data-global=rules]').first.click()
 page.locator('[data-action=edit-rule]').first.click()
 scope=page.locator('[data-rule-all]')
 assert not scope.is_checked()
 rule=page.locator('[data-multi=rule]')
 rule.get_by_role('combobox').click()
 rule.locator('[data-ms-all]').click()
 assert rule.locator('[data-remove]').count()==len(entry['managed_lights']),rule.inner_text()
 rule.get_by_role('combobox').press('Escape')
 scope.check()
 assert not page.locator('[data-multi=rule]').count()
 assert 'including future lights' in page.locator('[data-rule-graph]').inner_text()
 page.locator('[data-action=save-shared]').click()
 page.wait_for_timeout(150)
 dynamic=page.evaluate("window.calls.filter(x=>x.type.endsWith('/save_shared')).at(-1).rules[0]")
 assert dynamic['all_lights'] and dynamic['targets']==[],dynamic
 open_light(page, 'hall')
 page.locator('#lightlayer-advanced > summary').click()
 assert not page.locator('[data-field=external_policy]').is_visible()
 assert not page.locator('[data-field=verify_outputs]').is_visible()
 page.locator('#lightlayer-feedback > summary').click()
 spacing=page.locator('[data-field=adaptive_profile_spacing]')
 native=page.locator('[data-field=native_group_commands]')
 assert not native.is_checked()
 native.check()
 assert not spacing.is_checked()
 spacing.check()
 verify=page.locator('[data-field=verify_outputs]')
 verify.evaluate('n=>{window.originalVerification=n;window.originalGraph=n.getRootNode().querySelector("[data-draft-graph]").firstElementChild}')
 verify.check()
 assert verify.evaluate('n=>n===window.originalVerification && n.getRootNode().activeElement===n')
 retries=page.locator('[data-field=verify_attempts]')
 retries.fill('3')
 retries.press('Tab')
 verify.uncheck()
 assert retries.is_hidden()
 verify.check()
 assert retries.input_value()=='3'
 assert verify.evaluate('n=>n.getRootNode().querySelector("[data-draft-graph]").firstElementChild===window.originalGraph')
 assert page.locator('[data-action=discard]').is_enabled()
 assert spacing.is_checked() and native.is_checked()
 assert page.locator('[data-field=verify_attempts]').is_visible()
 page.locator('#lightlayer-feedback > summary').click()
 page.locator('#external-policies > summary').click()
 assert not page.locator('[data-field=external_off]').is_visible()
 assert not page.locator('[data-field=external_limit]').count()
 page.locator('#external-overrides > summary').click()
 page.locator('[data-field=external_off]').select_option('enforce')
 assert page.locator('[data-field=external_limit]').is_visible()
 assert page.locator('[data-field=external_brightness]').input_value()=='inherit'
 page.locator('#lightlayer-feedback > summary').click()
 verify.uncheck()
 assert not page.locator('[data-verification-fields]').evaluate('n=>n.hidden')
 page.locator('#lightlayer-feedback > summary').click()
 page.locator('[data-field=external_off]').select_option('inherit')
 assert page.locator('[data-verification-fields]').evaluate('n=>n.hidden')
 assert not page.locator('[data-field=external_limit]').count()
 page.locator('#lightlayer-manual > summary').click()
 resume=page.locator('[data-field=scheme_resume]')
 resume.evaluate('n=>window.resumeField=n')
 resume.select_option('timed')
 assert resume.evaluate('n=>n===window.resumeField')
 resume.select_option('manual')
 assert page.locator('[data-field=scheme_hold_minutes]').is_hidden()
 resume.select_option('timed')
 assert page.locator('[data-field=scheme_hold_minutes]').is_visible()
 page.evaluate("()=>{const p=document.querySelector('lightlayer-panel');p._draft.lights=['light.hall_1'];p._render()}")
 assert not native.count()
 assert not page.locator('[data-field=adaptive_profile_spacing]').count()
 page.set_viewport_size({'width':360,'height':750})
 assert page.locator('.editor').evaluate('e=>e.scrollWidth<=e.clientWidth+2')
 assert not errors,errors
 # Household dashboard works only through normal HA service calls, not editor WS.
 page.close();page=browser.new_page(viewport={'width':850,'height':650});page.set_default_timeout(6000);page.on('pageerror',lambda e: errors.append(str(e)));page.set_content('<html><body style="margin:0;background:#14161b;color:white;--primary-text-color:white;--secondary-text-color:#ccc;--primary-color:#5ba7cf"><lightlayer-household-card></lightlayer-household-card></body></html>');page.add_script_tag(content=frontend_script('household-card.js'));page.evaluate('''()=>{const el=document.querySelector('lightlayer-household-card');window.services=[];el.setConfig({title:'Home lighting',entities:[{entity:'light.virtual_bed',name:'Bedroom',group:'Upstairs'},'light.virtual_hall','light.external']});el.hass={states:{'light.virtual_bed':{state:'on',attributes:{channel:'bed',scheme_resume_policy:'manual',observed_state:'on',scheme_override_active:true,scheme_override_attributes:['brightness'],brightness:120,supported_color_modes:['brightness']}},'light.virtual_hall':{state:'on',attributes:{channel:'hall',scheme_resume_policy:'next_on',observed_state:'on',sleep_fade_active:true,sleep_fade_remaining_seconds:42,supported_color_modes:['onoff']}},'light.external':{state:'on',attributes:{}}},callService:async(...a)=>window.services.push(a)};}''')
 page.locator('button[data-action="resume"]').click();page.locator('button[data-action="cancel"]').click();assert page.locator('button.power[data-id="light.external"]').is_disabled();assert page.evaluate("window.services.map(x=>x.slice(0,2))")==[['lightlayer','resume_scheme'],['lightlayer','cancel_timed_off']]
 page.locator('button[data-action="off"][data-id="light.virtual_bed"]').click();assert page.evaluate("window.services.at(-1).slice(0,2)")==['light','turn_off'];page.screenshot(path=str(root/'beta2_household.png'));page.set_viewport_size({'width':390,'height':844});assert page.locator('lightlayer-household-card').evaluate('(e)=>e.scrollWidth<=e.clientWidth+1');assert not errors,errors;browser.close()
 print('Beta 2 UI passed: named schedule editing/save, live resume, verification controls, household services, external entity rejection, mobile.')
