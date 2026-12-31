"""Mock HA frontend regression test, requires playwright and Chromium."""
from frontend_test_helpers import frontend_script, open_settings, open_lights, open_light, choose_value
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
states['binary_sensor.second']={'state':'off','attributes':{}}
states['select.lightlayer_mode']={'state':'home','attributes':{}}
states['automation.chime']={'state':'on','attributes':{'friendly_name':'Chime'}}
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
activity={'events':[{'at':'2026-11-27T01:00:00+00:00','event':'input_received','zone':'hall','zone_name':'Předsíň','generation':1,'intent':'toggle'},{'at':'2026-11-27T01:00:01+00:00','event':'rule_condition_skipped','zone':'kitchen','zone_name':'Kuchyně','condition':'home_mode','rule':'Presence when home','generation':2},{'at':'2026-11-27T01:00:02+00:00','event':'target_command_ok','zone':'hall','zone_name':'Předsíň','light':'light.hall_1','generation':1}]}
conflicts={'status':'available','paths':[dict(path=['script.desk','scene.film'],reason='outside',target='light.hall_1')],'automations':[{'name':'Old hallway switch','automation':'automation.hallway','targets':[{'entity':'light.hall_1','via':['explicit action target'],'zones':[{'name':'Předsíň'}]}]}],'collisions':[],'unavailable':[]}
simulation={'mode':'sleep','rule':'Night mode','dry_run':True,'zones':[{'zone':'hall','name':'Předsíň','state':'on','profile':'night','rule':'Night mode','blocked':None,'commands':[{'entity':'light.hall_1','action':'off','start':0,'duration':.6}]}]}
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path=__import__('os').environ.get('LIGHTLAYER_CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None),args=['--no-sandbox']);page=browser.new_page(viewport={'width':1500,'height':1000},device_scale_factor=1);errors=[];page.set_default_timeout(6000);page.on('pageerror',lambda e: errors.append(str(e)));page.set_content('<html><body style="margin:0;background:#14161b"><lightlayer-panel style="height:100vh"></lightlayer-panel></body></html>');page.add_script_tag(content=js)
 page.evaluate('''([data,states,activity,conflicts,simulation])=>{let el=document.querySelector('lightlayer-panel');window.calls=[];el.hass={states,callWS:async(msg)=>{window.calls.push(msg);if(msg.type==='lightlayer/light_capabilities')return {lights:Object.fromEntries(msg.entity_ids.map(id=>[id,{available:['on','off'].includes(states[id]?.state),color_modes:states[id]?.attributes?.supported_color_modes||[]}]))};if(msg.type==='lightlayer/area_assignments')return {areas:data.areas,entries:data.entries.map(e=>({id:e.id,entity_areas:e.entity_areas}))};if(msg.type==='lightlayer/recipe_updates_available')return {offers:[],alternatives:[],automatic_offers:[],missing_links:[],update_count:0,needs_event_count:0,firmware_review_count:0,duplicate_count:0,firmware_retest_count:0};if(msg.type.endsWith('/save_visibility')){data.entries[0].visibility_policy=msg.policy;for(const r of data.entries[0].visibility_entities){const o=msg.policy.overrides[r.registry_id]||'inherit';const hide=o==='hide'||(o==='inherit'&&(msg.policy.default==='hide'||(msg.policy.default==='zone'&&r.legacy_hide)));r.hidden_by=hide?'integration':null;data.entity_meta[r.entity_id].hidden_by=r.hidden_by;}return {saved:true,errors:[]};}if(msg.type.endsWith('/cancel_sleep_fade')){states['light.virtual_bed'].attributes={sleep_fade_active:false,sleep_fade_status:'cancelled',sleep_fade_cancel_reason:'user_cancel'};el.hass={...el._hass,states};return {cancelled:true};}if(msg.type.endsWith('/debug_report'))return {report_type:'lightlayer_debug',journal:{events:activity.events},controller:{entry_id:msg.entry_id}};if(msg.type.endsWith('/activity'))return activity;if(msg.type.endsWith('/conflicts'))return conflicts;if(msg.type.endsWith('/simulate'))return simulation;if(msg.type.endsWith('/home_mode')){states['select.lightlayer_mode'].state=msg.mode;return {mode:msg.mode,changed:true};}return data;}};window.confirm=()=>true;}''',[data,states,activity,conflicts,simulation]);page.wait_for_timeout(200)
 open_lights(page, cards=True)
 assert page.locator('.zone-card').count()==3
 assert '5:00 remaining' in page.locator('[data-sleep-zone="bed"]').inner_text()
 # Alpha 26: live state changes without re-render or losing details/filter state.
 page.evaluate("""()=>{const el=document.querySelector('lightlayer-panel');el._entry.light_entity_ids.hall='light.virtual_hall';el._entry.light_entity_ids.kitchen='light.virtual_kitchen';const states={...el._hass.states,'light.virtual_hall':{state:'on',attributes:{active_profile:'evening',recent_activity:[{event:'desired_state',reason:'physical',at:new Date().toISOString()},{event:'target_command_ok',at:new Date().toISOString()}]}},'light.virtual_kitchen':{state:'off',attributes:{pending_press_count:1,recent_activity:[{event:'double_press_waiting',at:new Date().toISOString()}]}},'light.hall_1':{state:'on',attributes:{friendly_name:'Hall 1'}}};el.hass={...el._hass,states};}""")
 assert page.locator('[data-live-count="on"]').inner_text()=='2'
 assert page.locator('[data-live-count="active"]').inner_text()=='2'
 assert page.locator('[data-live-detail-zone="hall"]').is_hidden()
 assert 'Physical switch' in page.locator('[data-live-detail-zone="hall"]').text_content()
 assert 'Waiting for second tap' in page.locator('[data-live-zone="kitchen"]').inner_text()
 page.locator('[data-live-filter="active"]').click();assert page.locator('.zone-card:visible').count()==2
 page.locator('[data-live-filter="all"]').click();assert page.locator('.zone-card:visible').count()==3
 page.locator('#overview-connections-hall summary').click()
 page.evaluate("""()=>{const el=document.querySelector('lightlayer-panel');el.hass={...el._hass,states:{...el._hass.states,'light.hall_1':{state:'unavailable',attributes:{friendly_name:'Hall 1'}}}};}""")
 assert page.locator('#overview-connections-hall').evaluate('el=>el.open')
 assert page.locator('[data-live-count="problem"]').inner_text()=='1'
 assert 'unavailable' in page.locator('[data-live-zone="hall"]').inner_text()
 assert 'Physical switch' in page.locator('[data-live-detail-zone="hall"]').inner_text()
 page.locator('[data-live-filter="problem"]').click();assert page.locator('.zone-card:visible').count()==1
 page.locator('[data-live-filter="all"]').click();page.locator('#overview-connections-hall summary').click()
 # Beta 8: align widths and footers in each row; no global tallest-card height.
 def card_boxes(): return page.locator('.zone-card:visible').evaluate_all("els=>els.map(e=>{const b=e.getBoundingClientRect(),f=e.querySelector('.live-connections>summary').getBoundingClientRect();return {w:b.width,h:b.height,y:b.y,footer:f.bottom-b.bottom}})")
 def assert_uniform():
  boxes=card_boxes();assert max(b['w'] for b in boxes)-min(b['w'] for b in boxes)<1,boxes
  for y in {round(b['y']) for b in boxes}:
   row=[b for b in boxes if round(b['y'])==y]
   assert max(b['h'] for b in row)-min(b['h'] for b in row)<1,row
   assert max(b['footer'] for b in row)-min(b['footer'] for b in row)<1,row
 assert_uniform(); width=card_boxes()[0]['w']
 page.locator('[data-live-filter="problem"]').click();assert abs(card_boxes()[0]['w']-width)<1
 page.locator('[data-live-filter="all"]').click()
 page.set_viewport_size({'width':1100,'height':1000});assert_uniform();assert len({round(b['y']) for b in card_boxes()})>1
 page.set_viewport_size({'width':390,'height':844});assert_uniform();assert len({round(b['h']) for b in card_boxes()})>1,card_boxes()
 page.set_viewport_size({'width':1500,'height':1000});assert_uniform()
 page.screenshot(path=str(root/'live_overview.png'))
 page.set_viewport_size({'width':390,'height':844});assert page.evaluate("""()=>{let e=document.querySelector('lightlayer-panel').shadowRoot.querySelector('.editor');return e.scrollWidth<=e.clientWidth+2}""");page.screenshot(path=str(root/'live_overview_mobile.png'));page.set_viewport_size({'width':1500,'height':1000})
 open_light(page, 'bed')
 draft_field=page.locator('[data-field="day_brightness"]');original_value=draft_field.input_value();draft_field.fill('73')
 page.evaluate("""()=>{const el=document.querySelector('lightlayer-panel');el.hass={...el._hass,states:{...el._hass.states,'light.virtual_bed':{state:'on',attributes:{...el._hass.states['light.virtual_bed'].attributes,active_profile:'night'}}}};}""")
 assert draft_field.input_value()=='73'
 draft_field.fill(original_value);draft_field.press('Tab')
 assert page.locator('[data-action="cancel-sleep"]').is_visible()
 page.locator('[data-action="cancel-sleep"]').click()
 assert 'Cancelled' in page.locator('[data-sleep-zone="bed"]').inner_text()
 assert not page.locator('[data-action="cancel-sleep"]').is_visible()
 assert page.evaluate("window.calls.some(c=>c.type.endsWith('/cancel_sleep_fade')&&c.light_key==='bed')")
 page.locator('[data-graph-jump="lightlayer-behavior-0"]').last.click()
 assert page.locator('#lightlayer-behavior-0').evaluate('el=>el.open')
 assert 'WAKE UP' in page.locator('#lightlayer-behavior-0 > summary').inner_text()
 assert page.locator('#add-behavior-type').count()==0
 assert not page.locator('#behavior-menu').is_visible()
 page.locator('#behavior-add-toggle').click();assert page.locator('#behavior-menu').is_visible()
 assert page.locator('#behavior-menu [role=menuitem]').count()==4
 page.locator('#behavior-menu').evaluate("el=>el.scrollIntoView({block:'center'})");page.screenshot(path=str(root/'add_behavior_menu.png'))
 page.keyboard.press('Escape');assert not page.locator('#behavior-menu').is_visible()
 page.locator('#behavior-add-toggle').click();page.get_by_role('heading',name='Behaviors',exact=True).click();assert not page.locator('#behavior-menu').is_visible()
 page.locator('#behavior-add-toggle').click();page.keyboard.press('End');page.keyboard.press('Enter')
 assert page.locator('#lightlayer-behavior-1').evaluate('el=>el.open')
 assert 'MOTION & PRESENCE' in page.locator('#lightlayer-behavior-1 > summary').inner_text()
 picker=page.locator('[data-multi="presence-1"]')
 picker.locator('input').click()
 for sensor in ['presence','second']:
  picker.locator(f'[data-value="binary_sensor.{sensor}"]').click()
 page.keyboard.press('Escape')
 page.locator('[data-behavior-path="motion_match"]').select_option('minimum')
 page.locator('[data-behavior-path="motion_minimum"]').fill('2')
 page.locator('[data-behavior-path="motion_minimum"]').press('Tab')
 assert page.evaluate("document.querySelector('lightlayer-panel')._draft.behaviors[1].motion_minimum===2")
 picker.locator('[data-remove="binary_sensor.second"]').click()
 assert not page.locator('[data-behavior-path="motion_match"]').count()
 page.locator('#lightlayer-behavior-1 [data-behavior-path="enabled"]').check()
 page.locator('#lightlayer-behavior-1 [data-behavior-path="motion_timeout"]').fill('45');page.locator('#lightlayer-behavior-1 [data-behavior-path="motion_timeout"]').press('Tab')
 assert '45s' in page.locator('[data-draft-graph]').inner_text()
 assert page.locator('#lightlayer-motion').count()==0
 page.locator('#behavior-add-toggle').click();assert page.locator('[data-kind="motion"]').is_disabled();page.keyboard.press('Escape')
 page.locator('[data-graph-jump="lightlayer-behavior-1"]').first.click();assert page.locator('#lightlayer-behavior-1').evaluate('el=>el.open')
 page.locator('#lightlayer-behavior-1').scroll_into_view_if_needed();page.screenshot(path=str(root/'motion_behavior.png'))
 page.locator('#lightlayer-behavior-1 [data-action="remove-behavior"]').click();assert page.locator('#lightlayer-behavior-1').count()==0
 page.locator('#behavior-add-toggle').click();assert page.locator('[data-kind="motion"]').is_enabled();page.keyboard.press('Escape')
 page.locator('#behavior-add-toggle').click();page.locator('[data-kind="wake_up"]').click()
 choose_value(page.locator('#lightlayer-behavior-1 [data-behavior-path="trigger"]'), 'sunrise')
 page.locator('#lightlayer-behavior-1 [data-behavior-path="enabled"]').check()
 page.locator('#behavior-add-toggle').click();page.locator('[data-kind="while"]').click()
 choose_value(page.locator('#lightlayer-behavior-2 [data-behavior-path="entity_id"]'), 'binary_sensor.presence')
 choose_value(page.locator('#lightlayer-behavior-2 [data-behavior-path="effect"]'), 'breathe')
 choose_value(page.locator('#lightlayer-behavior-2 [data-behavior-path="color_mode"]'), 'rgb')
 page.locator('#lightlayer-behavior-2 [data-behavior-path="rgb_color"]').fill('#ff0000')
 page.locator('#lightlayer-behavior-2 [data-action="add-condition"]').click()
 choose_value(page.locator('#lightlayer-behavior-2 [data-behavior-path="conditions.0.entity_id"]'), 'binary_sensor.presence')
 choose_value(page.locator('#lightlayer-behavior-2 [data-behavior-path="condition_mode"]'), 'any')
 page.locator('#lightlayer-behavior-2 [data-behavior-path="enabled"]').check()
 page.locator('#behavior-add-toggle').click();page.locator('[data-kind="when"]').click()
 choose_value(page.locator('#lightlayer-local-0 [data-behavior-path="trigger.type"]'), 'time')
 page.locator('#lightlayer-local-0 [data-behavior-path="trigger.at"]').fill('21:00');page.locator('#lightlayer-local-0 [data-behavior-path="trigger.at"]').press('Tab')
 page.locator('#lightlayer-local-0 [data-behavior-path="enabled"]').check()
 assert page.evaluate("document.querySelector('lightlayer-panel')._draft.behaviors[2].conditions[0].entity_id==='binary_sensor.presence'")
 assert page.evaluate("document.querySelector('lightlayer-panel')._draft.behaviors[2].rgb_color==='#ff0000'")
 assert page.evaluate("document.querySelector('lightlayer-panel')._draft.rules[0].trigger.at==='21:00'")
 choose_value(page.locator('#lightlayer-local-0 [data-behavior-path="trigger.type"]'), 'input')
 choose_value(page.locator('#lightlayer-local-0 [data-behavior-path="trigger.gesture"]'), 'double_software')
 choose_value(page.locator('#lightlayer-local-0 [data-behavior-path="action.type"]'), 'delayed_off')
 assert page.locator('#lightlayer-local-0 [data-behavior-path="action.duration_seconds"]').input_value()=='300'
 page.locator('#lightlayer-local-0 [data-behavior-path="action.duration_seconds"]').fill('600');page.locator('#lightlayer-local-0 [data-behavior-path="action.duration_seconds"]').press('Tab')
 assert '600 s' in page.locator('[data-draft-graph]').inner_text()
 assert page.evaluate("document.querySelector('lightlayer-panel')._draft.rules[0].action.duration_seconds===600")
 assert 'Default switch behavior' in page.locator('[data-draft-graph]').inner_text()
 choose_value(page.locator('#lightlayer-local-0 [data-behavior-path="trigger.gesture"]'), 'double_auto')
 assert 'Native double or two ordinary presses' in page.locator('[data-auto-gesture="0"]').text_content()
 assert 'No runtime selection recorded yet' in page.locator('[data-auto-gesture="0"]').text_content()
 choose_value(page.locator('#lightlayer-local-0 [data-behavior-path="action.type"]'), 'slow_off')
 assert page.locator('#lightlayer-local-0 [data-behavior-path="action.duration_seconds"]').input_value()=='300'
 assert 'Gradual switch-off' in page.locator('[data-draft-graph]').inner_text()
 page.locator('#lightlayer-local-0').scroll_into_view_if_needed();page.screenshot(path=str(root/'timed_when.png'))
 # Select an automation before a timed action and verify the actual editor draft.
 card = page.locator('#lightlayer-local-0')
 def action_field(path):
  return card.locator(f'[data-behavior-path="{path}"]')
 choose_value(action_field('action.type'), 'automation')
 choose_value(action_field('action.automation_entity'), 'automation.chime')
 card.locator('[data-action="add-extra"]').click()
 choose_value(action_field('execution_mode'), 'sequential')
 choose_value(action_field('extra_actions.0.type'), 'delayed_off')
 assert 'completed' in card.inner_text()
 assert not action_field('action.type').locator('option[value="slow_off"]').count()
 duration = action_field('extra_actions.0.duration_seconds')
 duration.fill('90')
 duration.press('Tab')
 assert '90 s' in page.locator('[data-draft-graph]').inner_text()
 assert 'Trigger automation → Delayed OFF' in card.locator(':scope > summary').inner_text()
 assert page.evaluate("""() => {
  const rule = document.querySelector('lightlayer-panel')._draft.rules[0];
  return rule.action.automation_entity === 'automation.chime' && rule.execution_mode === 'sequential'
      && rule.extra_actions[0].duration_seconds === 90;
 }""")
 choose_value(action_field('extra_actions.0.type'), 'slow_off')
 assert duration.input_value() == '300'
 assert 'Fade-out duration (seconds)' in card.inner_text()
 card.locator('[data-action="remove-extra"]').click()
 assert action_field('execution_mode').count() == 0
 choose_value(action_field('action.type'), 'slow_off')
 page.locator('#behavior-add-toggle').click();page.locator('[data-kind="when"]').click()
 choose_value(page.locator('#lightlayer-local-1 [data-behavior-path="trigger.gesture"]'), 'toggle')
 choose_value(page.locator('#lightlayer-local-1 [data-behavior-path="action.type"]'), 'toggle')
 page.locator('#lightlayer-local-1 [data-behavior-path="enabled"]').check()
 assert page.evaluate("(()=>{let r=document.querySelector('lightlayer-panel')._draft.rules;return r.length===2&&r.every(x=>x.enabled)&&r[0].trigger.source===r[1].trigger.source&&r[0].trigger.gesture==='double_auto'&&r[1].trigger.gesture==='toggle'&&r[1].action.type==='toggle'})()")
 assert 'Single press (toggle / ON / OFF)' in page.locator('#lightlayer-local-1 [data-behavior-path="trigger.gesture"] option:checked').inner_text()
 page.locator('#lightlayer-local-1 [data-action="remove-behavior"]').click()
 choose_value(page.locator('#lightlayer-local-0 [data-behavior-path="trigger.type"]'), 'time')
 choose_value(page.locator('#lightlayer-local-0 [data-behavior-path="action.type"]'), 'on')
 page.locator('#lightlayer-behavior-2').evaluate('el=>el.open=false')
 page.locator('[data-graph-jump="lightlayer-behavior-2"]').first.click();assert page.locator('#lightlayer-behavior-2').evaluate('el=>el.open')
 page.locator('#lightlayer-behaviors').scroll_into_view_if_needed();page.screenshot(path=str(root/'behaviors_preview.png'))
 page.locator('#lightlayer-behavior-1 [data-action="remove-behavior"]').click();assert page.locator('#lightlayer-behavior-2').count()==0
 page.locator('[data-graph-jump="lightlayer-outputs"]').first.click()
 assert page.locator('[data-field="double_action"]').count()==0
 assert page.locator('[data-field="long_action"]').count()==0
 assert page.locator('[data-field="detect_double_press"]').count()==0
 open_light(page, 'kitchen')
 assert 'MOTION & PRESENCE' in page.locator('#lightlayer-behavior-0 > summary').inner_text()
 page.locator('[data-graph-jump="lightlayer-behavior-0"]').first.click()
 assert page.locator('[data-multi="presence-0"] [data-remove="binary_sensor.presence"]').count()==1
 assert page.locator('#lightlayer-behavior-0 [data-behavior-path="motion_mode"]').input_value()=='presence'
 assert page.locator('#lightlayer-behavior-0 [data-behavior-path="motion_on_limit"]').input_value()=='0'
 page.locator('[data-global="dashboard"]').click()

 open_settings(page);page.locator('[data-global="map"]').click();assert page.locator('.map-route').count()>=7
 page.screenshot(path=str(root/'connections_map.png'));page.locator('#map-search').fill('aqara');assert page.locator('.map-route').count()==1;page.locator('[data-action="map-clear"]').click();page.locator('[data-map-focus="light.hall_1"]').first.click();assert page.locator('.map-route').count()>=1;assert page.locator('.map-route').count()<7
 open_settings(page);page.locator('[data-global="activity"]').click();page.wait_for_timeout(100);assert page.locator('.activity-row').count()==3;choose_value(page.locator('#history-kind'), 'problem');assert page.locator('.activity-row:visible').count()==1;page.locator('[data-action="fetch-activity"]').click();assert page.locator('.activity-row:visible').count()==1;
 with page.expect_download() as downloaded: page.locator('[data-action="download-debug"]').click()
 report=json.loads(Path(downloaded.value.path()).read_text());assert len(report['journal']['events'])==3;assert report['controller']['entry_id']=='demo';assert downloaded.value.suggested_filename.startswith('lightlayer-debug-demo-')
 choose_value(page.locator('#history-kind'), '');page.screenshot(path=str(root/'activity.png'))
 open_settings(page);page.locator('[data-global="conflicts"]').click();page.wait_for_timeout(100);assert 'Old hallway switch' in page.locator('.editor').inner_text();page.get_by_text('Related actions and possible conflicts',exact=False).click()
 assert page.locator('[data-more-info="script.desk"]').is_visible()
 assert 'Scene also affects a different room' in page.locator('.editor').inner_text()
 page.screenshot(path=str(root/'conflicts.png'))
 page.locator('[data-global="rules"]').click();page.locator('[data-action="edit-rule"]').first.click();assert page.locator('[data-rule-field="home_mode"]').input_value()=='sleep';assert page.locator('[data-rule-field="mode"]').input_value()=='sleep';page.locator('[data-action="simulate-rule"]').click();assert 'Would execute' in page.locator('.simulation').inner_text();page.locator('.simulation').scroll_into_view_if_needed();page.screenshot(path=str(root/'simulation.png'));choose_value(page.locator('[data-rule-field="home_mode"]'), 'away');assert page.locator('.simulation-results').count()==0
 open_light(page, 'hall');page.locator('[data-original-wiring]').click()
 for key in ['day_start','day_brightness','power_ready_timeout']:
  field=page.locator(f'[data-field="{key}"]').first
  assert field.evaluate('(n)=>n.labels.length>0 && n.labels[0].control===n')
 assert page.locator('[data-field="power_ready_timeout"]').input_value()=='20'
 assert not page.locator('[data-field="keep_relay_power"]').is_checked()
 page.locator('[data-field="keep_relay_power"]').check()
 assert page.evaluate("document.querySelector('lightlayer-panel')._draft.keep_relay_power===true")
 assert page.locator('.timeline-row').count()==5
 page.locator('[data-field="keep_relay_power"]').uncheck()
 assert page.locator('.timeline-row').count()==6
 page.locator('[data-field="keep_relay_power"]').scroll_into_view_if_needed();page.screenshot(path=str(root/'power_supply_preview.png'))
 assert page.locator('[data-auto-fade=""]').count()==1
 assert 'Native fade' in page.locator('[data-auto-fade=""]').text_content()
 assert 'Dim then OFF' in page.locator('[data-auto-fade=""]').text_content()
 page.evaluate("""()=>{const el=document.querySelector('lightlayer-panel');window.savedStates=el._hass.states;el.hass={...el._hass,states:{...el._hass.states,'light.hall_1':{state:'unavailable',attributes:{}}}};}""")
 assert 'capabilities unknown' in page.locator('[data-auto-fade=""]').text_content()
 page.evaluate("()=>{const el=document.querySelector('lightlayer-panel');el.hass={...el._hass,states:window.savedStates};}")
 page.locator('[data-auto-fade=""]').evaluate("el=>{for(let p=el.parentElement;p;p=p.parentElement){if(p.tagName==='DETAILS')p.open=true;}}")
 page.locator('[data-auto-fade=""]').scroll_into_view_if_needed();page.screenshot(path=str(root/'automatic_preview.png'))
 assert page.locator('.timeline-row').count()==6
 edit=page.locator('[data-edit-device="bulb-1"]')
 edit.evaluate("e=>{for(let p=e;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true}")
 edit.click()
 page.locator('[data-tuning="light.hall_2"][data-tune-key="fade_in"]').evaluate("el=>{el.closest('details').open=true;}");page.locator('[data-tuning="light.hall_2"][data-tune-key="fade_in"]').fill('6');page.locator('[data-tuning="light.hall_2"][data-tune-key="fade_in"]').press('Tab')
 page.locator('[data-device-dialog][open] [data-apply-device]').click()
 page.locator('#lightlayer-timeline').evaluate('el=>el.open=true');assert '6.00s' in page.locator('[data-timeline]').inner_text();page.locator('[data-timeline]').scroll_into_view_if_needed();page.screenshot(path=str(root/'timeline.png'))
 assert page.locator('[data-field="hide_managed_lights"]').is_checked()
 assert not page.locator('[data-field="hide_managed_relays"]').is_checked()
 assert page.locator('#add-light option[value="light.bed"]').count()==0
 assert page.locator('#add-light option[value="light.free"]').count()==1
 assert 'Hidden in HA' in page.locator('#lightlayer-outputs').inner_text()
 page.locator('[data-field="hide_managed_relays"]').check();assert page.evaluate("document.querySelector('lightlayer-panel')._draft.hide_managed_relays === true")
 page.locator('[data-field="hide_managed_lights"]').scroll_into_view_if_needed();page.screenshot(path=str(root/'visibility_preview.png'))
 choose_value(page.locator('#home-mode'), 'sleep');assert page.locator('#home-mode').input_value()=='sleep';assert page.evaluate("window.calls.some(c=>c.type.endsWith('/home_mode')&&c.mode==='sleep')")
 open_settings(page);page.locator('[data-global="visibility"]').click();assert page.locator('[data-vis-row]').count()==7
 assert page.locator('[data-action="vis-save"]').inner_text()=='Reapply visibility'
 assert 'Policy not applied' in page.locator('[data-vis-row]').filter(has=page.locator('[data-vis-override="light.hall_2"]')).inner_text()
 page.locator('[data-action="vis-save"]').click();page.wait_for_timeout(200)
 assert page.evaluate("window.calls.some(c=>c.type.endsWith('/save_visibility')&&c.policy.default==='zone')")
 assert 'Hidden in HA' in page.locator('[data-vis-row]').filter(has=page.locator('[data-vis-override="light.hall_2"]')).inner_text()
 choose_value(page.locator('#vis-default'), 'hide');choose_value(page.locator('[data-vis-override="light.hall_1"]'), 'visible')
 page.locator('#vis-search').fill('presence');assert page.locator('[data-vis-row]:visible').count()==1
 page.locator('#vis-search').fill('');choose_value(page.locator('#vis-zone'), 'hall');assert page.locator('[data-vis-row]:visible').count()==3
 choose_value(page.locator('#vis-zone'), '');page.locator('[data-action="vis-save"]').click();page.wait_for_timeout(200)
 assert page.evaluate("window.calls.some(c=>c.type.endsWith('/save_visibility')&&c.policy.default==='hide'&&c.policy.overrides['light.hall_1']==='visible')")
 assert page.locator('#vis-default').input_value()=='hide'
 assert page.locator('[data-vis-override="light.hall_1"]').input_value()=='visible'
 assert 'Visible in HA' in page.locator('[data-vis-row]').filter(has=page.locator('[data-vis-override="light.hall_1"]')).inner_text()
 page.screenshot(path=str(root/'entity_visibility.png'))
 open_light(page, 'kitchen');assert page.locator('#lightlayer-behavior-0 [data-multi="presence-0"] [data-value="binary_sensor.presence"]').count()==1
 page.set_viewport_size({'width':390,'height':844});page.locator('#behavior-add-toggle').click();assert page.locator('#behavior-menu').is_visible();box=page.locator('#behavior-menu').bounding_box();assert box['x']>=0 and box['x']+box['width']<=391;assert page.locator('[data-kind="motion"]').is_disabled();page.keyboard.press('Escape')
 open_settings(page);page.locator('[data-global="map"]').click();page.wait_for_timeout(100);assert page.evaluate('''()=>{let e=document.querySelector('lightlayer-panel').shadowRoot.querySelector('.editor');return e.scrollWidth<=e.clientWidth+2}''');page.screenshot(path=str(root/'mobile_map.png'));assert not errors,errors
 # Only expected API calls, including the read-only overview/area refreshes.
 # No recipe apply, learning or physical commands are permitted by this test.
 expected={'panel_data','light_capabilities','area_assignments','recipe_updates_available','activity','debug_report','conflicts','simulate','home_mode','save_visibility','cancel_sleep_fade'}
 unexpected=page.evaluate("allowed=>window.calls.filter(c=>!allowed.includes(c.type)).map(c=>c.type)", ['lightlayer/'+name for name in sorted(expected)])
 assert not unexpected, unexpected
 assert page.evaluate("window.calls.some(c=>c.type==='lightlayer/recipe_updates_available')"), 'Overview did not check recipe updates'
 print('Browser checks passed: map search and focus, filtered persistent activity, conflict display, mode conditions, dry-run display/invalidation, per-bulb timeline editing, mode update, mobile layout. No page errors.')
 browser.close()
