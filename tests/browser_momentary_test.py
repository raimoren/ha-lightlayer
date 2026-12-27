"""Mock HA frontend regression test, requires playwright and Chromium."""
from frontend_test_helpers import frontend_script, open_settings, open_light, choose_value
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
activity={'events':[{'at':'2026-11-27T01:00:00+00:00','event':'input_received','zone':'hall','zone_name':'Předsíň','generation':1,'intent':'toggle'},{'at':'2026-11-27T01:00:01+00:00','event':'rule_condition_skipped','zone':'kitchen','zone_name':'Kuchyně','condition':'home_mode','rule':'Presence when home','generation':2},{'at':'2026-11-27T01:00:02+00:00','event':'target_command_ok','zone':'hall','zone_name':'Předsíň','light':'light.hall_1','generation':1}]}
conflicts={'status':'available','automations':[{'name':'Old hallway switch','automation':'automation.hallway','targets':[{'entity':'light.hall_1','via':['explicit action target'],'zones':[{'name':'Předsíň'}]}]}],'collisions':[],'unavailable':[]}
simulation={'mode':'sleep','rule':'Night mode','dry_run':True,'zones':[{'zone':'hall','name':'Předsíň','state':'on','profile':'night','rule':'Night mode','blocked':None,'commands':[{'entity':'light.hall_1','action':'off','start':0,'duration':.6}]}]}
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path=__import__('os').environ.get('LIGHTLAYER_CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None),args=['--no-sandbox']);page=browser.new_page(viewport={'width':1500,'height':1000},device_scale_factor=1);errors=[];page.set_default_timeout(6000);page.on('pageerror',lambda e: errors.append(str(e)));page.set_content('<html><body style="margin:0;background:#14161b"><lightlayer-panel style="height:100vh"></lightlayer-panel></body></html>');page.add_script_tag(content=js)
 page.evaluate('''([data,states,activity,conflicts,simulation])=>{let el=document.querySelector('lightlayer-panel');window.calls=[];el.hass={states,callWS:async(msg)=>{window.calls.push(msg);if(msg.type.endsWith('/save_visibility')){data.entries[0].visibility_policy=msg.policy;for(const r of data.entries[0].visibility_entities){const o=msg.policy.overrides[r.registry_id]||'inherit';const hide=o==='hide'||(o==='inherit'&&(msg.policy.default==='hide'||(msg.policy.default==='zone'&&r.legacy_hide)));r.hidden_by=hide?'integration':null;data.entity_meta[r.entity_id].hidden_by=r.hidden_by;}return {saved:true,errors:[]};}if(msg.type.endsWith('/cancel_sleep_fade')){states['light.virtual_bed'].attributes={sleep_fade_active:false,sleep_fade_status:'cancelled',sleep_fade_cancel_reason:'user_cancel'};el.hass={...el._hass,states};return {cancelled:true};}if(msg.type.endsWith('/debug_report'))return {report_type:'lightlayer_debug',journal:{events:activity.events},controller:{entry_id:msg.entry_id}};if(msg.type.endsWith('/activity'))return activity;if(msg.type.endsWith('/conflicts'))return conflicts;if(msg.type.endsWith('/simulate'))return simulation;if(msg.type.endsWith('/home_mode')){states['select.lightlayer_mode'].state=msg.mode;return {mode:msg.mode,changed:true};}return data;}};window.confirm=()=>true;}''',[data,states,activity,conflicts,simulation]);page.wait_for_timeout(200)
 # Focused momentary editor check with a simulated linked state input.
 open_light(page, 'bed')
 page.evaluate('''()=>{
   const p=document.querySelector('lightlayer-panel'),ws=p._hass.callWS;
   p._hass.user={is_admin:true};p._render();
   p._hass.callWS=async m=>m.type==='lightlayer/activity'?{events:['bed','hall'].map(zone=>({zone,zone_name:zone,press_id:zone,event:'output_dispatched',offset_ms:123}))}:ws(m);
   const graph=extra_actions=>p._behaviorGraph({rules:[{trigger:{type:'time',at:'09:00'},action:{type:'automation',automation_entity:'automation.demo'},extra_actions}]},true,'test-light');
   if(!graph([]).includes('automation.demo')||graph([]).includes('test-light')||!graph([{type:'on'}]).includes('test-light'))throw Error('Incorrect action target');
 }''')
 page.locator('#lightlayer-inputs').evaluate('el=>el.open=true')
 page.locator('[data-action=press-history]').click()
 trace=page.locator('dialog[open] [data-press-timing]')
 assert '123 ms' in trace.inner_text() and 'hall' not in trace.inner_text()
 page.keyboard.press('Escape')
 page.evaluate("""()=>{const el=document.querySelector('lightlayer-panel');delete el._hass.user;el._draft.sources.push({kind:'entity',entity_id:'binary_sensor.press'});el._render();}""")
 page.locator('#lightlayer-inputs').evaluate('el=>el.open=true')
 page.locator('.input-group').filter(has=page.locator('[data-press-edge="1"]')).locator('[data-edit-device]').click()
 choose_value(page.locator('[data-press-edge="1"]'), 'on')
 assert page.evaluate("document.querySelector('lightlayer-panel')._draft.sources[1].press_edge==='on'")
 assert page.locator('[data-action="save-zone"]').is_enabled()
 threshold=page.locator('[data-long-ms="1"]')
 threshold.fill('650')
 threshold.press('Tab')
 assert page.evaluate("document.querySelector('lightlayer-panel')._draft.sources[1].long_press_ms===650")
 page.locator('[data-device-dialog][open] [data-apply-device]').click()
 choose_value(page.locator('[data-field="entity_behavior"]'), 'follow')
 assert page.locator('[data-press-edge="1"]').is_disabled()
 choose_value(page.locator('[data-field="entity_behavior"]'), 'toggle')
 assert page.locator('[data-press-edge="1"]').input_value()=='on'
 assert page.locator('#lightlayer-inputs .picker-filters').count()>=1
 picker=page.locator('[data-picker="manual-source"]')
 page.locator('#lightlayer-inputs details.minor-details').filter(has_text='Link an HA entity directly').first.evaluate('el=>el.open=true')
 picker.locator('.picker-filters').evaluate('el=>el.open=true')
 picker.locator('[data-pick-filter="state"]').select_option('available')
 assert '1 active' in picker.locator('summary').inner_text()
 picker.locator('[data-pick-filter="state"]').select_option('')
 assert 'active' not in picker.locator('summary').inner_text()
 # The dedicated learning test must never change draft input links or dirty state.
 page.evaluate("""async()=>{const el=document.querySelector('lightlayer-panel');const ws=el._hass.callWS;const src={kind:'mqtt_device',device_id:'d1',subtype:'toggle'};const identity={manufacturer:'SONOFF',model:'ZBMINIR2',model_id:'MINIR2',firmware:'1.0',hardware:'A',integrations:['mqtt']};const profile={device:identity,test_count:3,no_event_tests:0,native_observed_tests:0,software_candidate_tests:2};const community={device:identity,report_count:2,native_observed_reports:1,software_candidate_reports:2,timing_settings:[{window_ms:650,gap_ms:50}],timing_settings_count:1,pair_gap_range_ms:[150,250],possible_momentary_edges:['on'],standard_action_patterns:['double_l1'],source_ids:['lab-1','lab-2']};Object.assign(el._devices.find(d=>d.id==='d1'),{fingerprint:identity,switch_profile:profile,community_switch_profile:community,community_catalog_available:true});const report={window_ms:650,gap_ms:50,rows:[{input:src,edge:null,edge_known:false,native_count:0,native_actions:[],software_count:1,gaps_ms:[180],ordinary_count:2,ignored_count:0,actions:['toggle','toggle']}]};window.beforeDouble=JSON.stringify(el._draft);window.dirtyBefore=el._dirty;el._hass.callWS=async(msg)=>{if(msg.type.endsWith('/device_info'))return {id:'d1',name:'SONOFF Hallway',model:'ZBMINIR2',sources:[src],channel_count:1,relays:[],recommendation:'',settings:{},fingerprint:identity,switch_profile:profile,community_switch_profile:community,community_catalog_available:true};if(msg.type.endsWith('/learn_start')){window.learnStart=msg;return {started:true};}if(msg.type.endsWith('/learn_status'))return {running:true,count:2,samples:[src,src],calibration:[],double_test:report};if(msg.type.endsWith('/learn_finish'))return {result:'test_only',sources:[],sample_count:2,calibration:[],double_test:report,switch_profile:{...profile,test_count:4,software_candidate_tests:3}};return ws(msg);};el._deviceId='d1';await el._scan();}""")
 page.locator('#lightlayer-inputs').evaluate('el=>el.open=true')
 discovery=page.locator('#lightlayer-switch-discovery')
 if not discovery.evaluate('el=>el.open'):
  discovery.locator('summary').first.click()
 page.locator('#switch-technical-details summary').click()
 page.get_by_text('3 completed tests · 0 without events',exact=True).wait_for()
 page.get_by_text('2 reviewed reports · Native double observed in 1 · Software pair candidates in 2',exact=True).wait_for()
 page.get_by_text('Candidate test settings (window / minimum gap): 650/50 ms',exact=True).wait_for()
 page.locator('[data-action="open-input-learning"]').click()
 page.locator('#input-learning-methods summary').click()
 page.locator('[data-kind="double"][data-action="select-input-learning"]').click()
 page.locator('[data-action="start-input-learning"]').click()
 page.wait_for_function("document.querySelector('lightlayer-panel')._doubleTest?.rows?.length===1")
 assert page.evaluate("window.learnStart.test_only && window.learnStart.press_edges['binary_sensor.press']==='on'")
 assert 'Finish double-tap test' in page.locator('[data-action="learn-stop"]').inner_text()
 page.locator('[data-action="learn-stop"]').click()
 page.get_by_text('Double-tap test finished. No input linked or settings changed.',exact=True).wait_for()
 assert '180' in page.locator('#input-learning-dialog').inner_text()
 page.locator('[data-action="close-input-learning"]').click()
 if not page.locator('#switch-technical-details').evaluate('el=>el.open'):
  page.locator('#switch-technical-details summary').click()
 page.get_by_text('4 completed tests · 0 without events',exact=True).wait_for()
 page.get_by_text('2 reviewed reports · Native double observed in 1 · Software pair candidates in 2',exact=True).wait_for()
 assert page.evaluate("JSON.stringify(document.querySelector('lightlayer-panel')._draft)===window.beforeDouble && document.querySelector('lightlayer-panel')._dirty===window.dirtyBefore")
 # Matching recipe can be used without a learning session; library learning does not link a light.
 page.evaluate("""()=>{const el=document.querySelector('lightlayer-panel');const ws=el._hass.callWS;const identity={manufacturer:'SONOFF',model:'ZBMINIR2',model_id:'MINIR2',firmware:'1.0',hardware:'A',integrations:['mqtt']};const preset={device:identity,kind:'mqtt_device',actions:['toggle'],button:'',domain:'',entity_marker:'',edge:null,gesture:'software',window_ms:650,gap_ms:50,modes:{},origin:'learned'};const src={kind:'mqtt_device',device_id:'d1',subtype:'toggle'};const resolved={id:'recipe-1',preset,sources:[src]};window.guidedPhase='single';window.manualSaved=null;el._hass.callWS=async(msg)=>{if(msg.type.endsWith('/switch_presets'))return {presets:[{id:'recipe-1',...preset}],local:{profiles:[]},community_profiles:[],community_available:true,installed_switches:{devices:[{id:'d1',name:'SONOFF Hallway',model:'ZBMINIR2',fingerprint:identity,sources:[src],presets:[resolved],relay_settings:[],relays:[]}],truncated:false}};if(msg.type.endsWith('/switch_preset_save')){window.manualSaved=msg.preset;return {saved:true};}if(msg.type.endsWith('/recipe_updates_preview'))return {revision:'x',plan_hash:'preview',candidates:[{key:'hall',name:'Hall',devices:['Relay Hall'],status:'update',added:['double_click'],input_updates:1,rules:[{name:'Fade',from:'double_auto',to:'double_native',enabled:true}],pending:[]},{key:'kitchen',name:'Kitchen',devices:['Relay Kitchen'],status:'unchanged',added:[],input_updates:0,rules:[],pending:[]}]};if(msg.type.endsWith('/device_info'))return {id:'d1',name:'SONOFF Hallway',model:'ZBMINIR2',sources:[src],channel_count:1,relays:[],recommendation:'',settings:{},fingerprint:identity,presets:[resolved]};if(msg.type.endsWith('/learn_start')){window.guidedPhase='single';return {started:true,inputs_muted:true};}if(msg.type.endsWith('/learn_phase')){window.guidedPhase='double';return {phase:'double'};}if(msg.type.endsWith('/learn_status'))return {running:true,count:3,phase:window.guidedPhase,phase_count:3,inputs_muted:true,guided_progress:{single_count:3,double_count:window.guidedPhase==='double'?2:0,native_count:0,software_count:window.guidedPhase==='double'?2:0,double_verified:window.guidedPhase==='double'},samples:[src],calibration:[]};if(msg.type.endsWith('/learn_finish'))return {result:'verified',guided:true,preset,sources:[src],sample_count:7,calibration:[]};return ws(msg);};el._deviceInfo={...el._deviceInfo,presets:[resolved]};el._render();}""")
 page.locator('#lightlayer-inputs').evaluate('el=>el.open=true')
 page.locator('[data-action="link-setup-choice"]').click()
 assert not discovery.evaluate('el=>el.open')
 assert page.locator('[data-action="link-setup-choice"]').is_hidden()
 review=page.locator('.recipe-update-review')
 review.wait_for()
 assert review.locator('[data-recipe-update-key=hall]').is_checked()
 assert review.locator('[data-recipe-update-key=kitchen]').count()==0
 assert review.locator('#already-current-switch-lights').count()==1
 assert review.locator('#already-current-switch-lights').get_attribute('open') is None
 assert 'Fade: Double tap (automatic) → Double tap (device event)' in review.inner_text()
 review.locator('[data-action=recipe-updates-dismiss]').click()
 discovery.locator('summary').first.click()
 assert page.get_by_text('This control is already linked. Review its mapping or refresh events under Linked controls.',exact=True).is_visible()
 assert page.evaluate("document.querySelector('lightlayer-panel')._draft.sources.some(s=>s.device_id==='d1'&&s.preferred_double==='software')")
 page.locator('.input-group').filter(has=page.locator('[data-action="assign-input-behavior"][data-gesture="double_software"]')).first.locator('[data-edit-device]').click()
 page.locator('[data-action="assign-input-behavior"][data-gesture="double_software"]').first.click()
 assert page.evaluate("document.querySelector('lightlayer-panel')._draft.rules.at(-1).enabled===false && document.querySelector('lightlayer-panel')._draft.rules.at(-1).trigger.gesture==='double_software'")
 page.evaluate("()=>{const p=document.querySelector('lightlayer-panel');p._hass.user={is_admin:true};p._render()}")
 open_settings(page);page.locator('[data-global=device-library]').click();page.locator('[data-action=devices-tab][data-kind=switch]').click();page.locator('[data-device-browser] [data-device-search]').wait_for();page.locator('[data-global="switch-library"]').click()
 page.locator('#inventory-search').wait_for()
 page.locator('.inventory-row').filter(has_text='SONOFF Hallway').locator('.inventory-menu summary').wait_for()
 assert not page.locator('[data-action="learn-guided"]').is_visible()
 page.locator('[data-action="switch-library-tab"][data-tab="local"]').click()
 page.get_by_role('heading',name='My recipes',exact=False).wait_for()
 page.locator('.catalog-row').filter(has_text='ZBMINIR2').get_by_role('button',name='View details').click()
 page.get_by_text('Learned recipe',exact=False).first.wait_for()
 page.locator('[data-action="switch-library-tab"][data-tab="installed"]').first.click()
 row=page.locator('.inventory-row').filter(has_text='SONOFF Hallway')
 if row.get_by_role('button',name='Review',exact=True).count():
  row.get_by_role('button',name='Review',exact=True).click()
 else:
  row.locator('.inventory-menu summary').click()
  row.get_by_role('button',name='Inspect switch',exact=True).click()
 # Explicit review and decline operate in place. A matching existing input
 # with a different gesture preference is a real review, not a dead end.
 page.wait_for_function("document.querySelector('lightlayer-panel')._deviceInfo?.id==='d1'")
 page.evaluate("""()=>{const p=document.querySelector('lightlayer-panel'),ws=p._hass.callWS;const src=p._zones.find(z=>z.key==='hall').sources[0];window.previousPreference=src.preferred_double;src.preferred_double='native';window.reviewDeclines={};p._hass.callWS=async(msg)=>{if(msg.type.endsWith('/inventory_review_decision')){if(msg.decision==='decline')window.reviewDeclines[msg.key]=msg.signature;else delete window.reviewDeclines[msg.key];return {declined:{...window.reviewDeclines}};}return ws(msg);};p._render();}""")
 review_apply=page.locator('[data-action="apply-inventory-mapping"][data-zone-key="hall"]')
 review_apply.wait_for()
 assert page.get_by_text('Current mapping',exact=True).is_visible()
 assert page.get_by_text('Library mapping',exact=True).is_visible()
 page.locator('[data-action="decline-inventory-mapping"][data-zone-key="hall"]').click()
 page.wait_for_function("Object.keys(window.reviewDeclines).length===1")
 assert review_apply.count()==0
 page.get_by_text('Declined proposals (1)',exact=True).click()
 page.locator('details.minor-details > summary').filter(has_text='Kept current configuration').click()
 page.locator('[data-action="reopen-inventory-mapping"][data-zone-key="hall"]').click()
 review_apply.wait_for()
 page.evaluate("""()=>{const p=document.querySelector('lightlayer-panel'),src=p._zones.find(z=>z.key==='hall').sources[0];if(window.previousPreference===undefined)delete src.preferred_double;else src.preferred_double=window.previousPreference;p._render();}""")
 # Matched learned recipes do not require learning, but the explicit fallback works.
 page.locator('[data-action="learn-guided"]').wait_for(state='attached')
 optional=page.locator('details[id^="optional-switch-learning-"]')
 if optional.count():
  assert not page.locator('[data-action="learn-guided"]').is_visible()
  optional.locator('summary').click()
 page.locator('[data-action="learn-guided"]').click()
 page.get_by_text('Step 1 of 2 — Single presses',exact=True).wait_for()
 page.get_by_text('Test isolation active — LightLayer ignores this device’s input actions.',exact=True).wait_for()
 page.get_by_text('Single presses: 3 / 3',exact=True).wait_for()
 page.locator('[data-action="learn-next"]').click()
 page.get_by_text('Step 2 of 2 — Double taps',exact=True).wait_for()
 page.get_by_text('Double taps: 2 / 2',exact=True).wait_for()
 page.locator('[data-action="learn-stop"]').click()
 page.get_by_text('Recipe learned and stored locally.',exact=True).first.wait_for()
 assert page.locator('[data-action="use-guided-result"]').count()==0
 page.locator('#switch-device-details > summary').click()
 page.locator('[data-action="manual-from-device"]').click()
 page.locator('[data-manual-preset="actions"]').fill('toggle')
 page.locator('[data-action="save-manual-preset"]').click()
 page.wait_for_function("window.manualSaved!==null")
 assert page.evaluate("window.manualSaved.origin==='manual' && window.manualSaved.device.model==='ZBMINIR2'")
 # Installed Aqara T2: review exact per-channel differences, confirm a single
 # channel write, then use an already compatible input on a selected light.
 page.get_by_role('heading',name='My recipes',exact=False).wait_for()
 page.wait_for_function("document.querySelector('lightlayer-panel')._manualPreset===null")
 page.evaluate("""()=>{const el=document.querySelector('lightlayer-panel'),ws=el._hass.callWS;const id='aq-test',identity={manufacturer:'Aqara',model:'LLKZMK12LM',integrations:['mqtt']},modes=['l1','l2'].map(c=>({property:'operation_mode_'+c,kind:'detach',values:['control_relay','decoupled'],detached_values:['decoupled'],conditional:false})),local={vendor:'Aqara',model:'LLKZMK12LM',action_enum:true,actions:['single_l1','single_l2'],relay_modes:modes,t2_settings:true};window.aqSettings={mode:'power',switch_type:'momentary',operation_mode_l1:'decoupled',operation_mode_l2:'control_relay'};window.aqApplied=null;const recipes=['l1','l2'].map(c=>({id:'aq-'+c,gesture:'single',actions:['single_'+c],sources:[{kind:'mqtt_device',device_id:id,subtype:'single_'+c}]}));const library={...el._library,converter_catalog:{available:true,models:[],converter_version:'26.143.0'},converter_devices:[{id,name:'Aqara relay',...local}],converter_bridge_available:true,installed_switches:{devices:[{id,name:'Aqara relay',model:'LLKZMK12LM',fingerprint:identity,converter_device:local,advertised_recipes:recipes,presets:[],sources:recipes.flatMap(r=>r.sources),relays:['switch.aq_test_l2'],entity_markers:{'switch.aq_test_l2':'l2'},channel_count:2,relay_settings:[]}],truncated:false}};el._library=library;el._converterFilter='relay';el._converterQuery='';el._converterInstalledPage=0;el._devices.push({id,name:'Aqara relay',model:'LLKZMK12LM'});el._hass.callWS=async(msg)=>{if(msg.type.endsWith('/switch_presets'))return library;if(msg.type.endsWith('/device_info')&&msg.device_id===id)return {id,name:'Aqara relay',fingerprint:identity,converter_device:local,advertised_recipes:recipes,presets:[],sources:recipes.flatMap(r=>r.sources),relays:['switch.aq_test_l2'],entity_markers:{'switch.aq_test_l2':'l2'},settings:{},channel_count:2,recommendation:'Decouple only the selected relay channel in Zigbee2MQTT before learning.',aqara_t2:{settings:{...window.aqSettings}}};if(msg.type.endsWith('/aqara_t2_apply')){window.aqApplied=msg;window.aqSettings.operation_mode_l2='decoupled';return {settings:{...window.aqSettings}};}return ws(msg);};el._render();}""")
 page.locator('[data-action="switch-library-tab"][data-tab="installed"]').first.click()
 page.locator('#inventory-search').fill('Aqara')
 assert page.locator('[data-action="inspect-installed-switch"][data-device-id="aq-test"]').count()==0
 page.get_by_role('button',name='Find another device',exact=True).click()
 choose_value(page.locator('#learn-device'), 'aq-test')
 page.get_by_text('Aqara T2 switch setup',exact=True).wait_for()
 optional=page.locator('#optional-switch-learning-aq-test')
 optional.wait_for()
 assert page.get_by_text('Library mapping available',exact=True).is_visible()
 assert not page.get_by_text('No reusable recipe matched this device. Learn the physical switch to create one.',exact=True).is_visible()
 assert not page.locator('[data-action="learn-guided"]').is_visible()
 assert page.get_by_text('Review the switch settings above before using the advertised inputs.',exact=True).is_visible()
 optional.locator('summary').click()
 assert page.locator('[data-action="learn-guided"]').is_visible()
 optional.locator('summary').click()
 assert not page.locator('[data-action="learn-guided"]').is_visible()

 # An unused input still supports a manual destination, including across redraws.
 assert page.locator('[data-action="aqara-t2-use"][data-channel="l1"]').is_enabled()
 choose_value(page.locator('#aqara-t2-light-l1'), 'kitchen')
 page.evaluate("document.querySelector('lightlayer-panel')._render()")
 assert page.locator('#aqara-t2-light-l1').input_value()=='kitchen'
 # Existing associations supersede a prior manual selection, independently by channel.
 page.evaluate("""()=>{const p=document.querySelector('lightlayer-panel');p._zones.find(z=>z.key==='bed').sources=[{kind:'mqtt_device',device_id:'aq-test',subtype:'single_l1'}];p._zones.find(z=>z.key==='kitchen').relay_outputs=['switch.aq_test_l2'];p._render();}""")
 assert page.locator('#aqara-t2-light-l1').count()==0
 assert page.locator('[data-action="aqara-t2-use"][data-channel="l1"]').count()==0
 assert page.get_by_text('Already linked',exact=True).count()>0
 assert page.get_by_text('Device settings: No change',exact=True).count()==1
 assert page.get_by_text('Device settings: Update',exact=True).count()==1
 assert page.get_by_text('Light input mapping: No change',exact=True).count()==1
 assert page.get_by_text('Light input mapping: New',exact=True).count()==1
 assert page.locator('[data-zone="bed"]').count()>0
 assert page.locator('[data-action="aqara-t2-apply"][data-channel="l2"]').is_enabled()
 page.locator('[data-action="aqara-t2-apply"][data-channel="l2"]').click()
 page.wait_for_function("window.aqApplied?.channel==='l2' && window.aqApplied.confirmed")
 page.locator('[data-action="aqara-t2-use"][data-channel="l2"][data-zone-key="kitchen"]').wait_for()
 assert page.get_by_text('Learning is not required for the advertised gestures. Physically test the switch after linking.',exact=True).is_visible()
 assert not page.locator('[data-action="learn-guided"]').is_visible()
 assert page.locator('#aqara-t2-light-l2').count()==0
 assert page.get_by_text('Device settings: No change',exact=True).count()==2
 assert page.locator('[data-action="aqara-t2-use"][data-channel="l2"][data-zone-key="kitchen"]').inner_text()=='Apply mapping'
 # A pre-existing local gesture on L2 requires an additive input update, not
 # a device setting change or removal of the local gesture.
 page.evaluate("""()=>{const p=document.querySelector('lightlayer-panel');p._zones.find(z=>z.key==='kitchen').sources=[{kind:'mqtt_device',device_id:'aq-test',subtype:'double_l2',preferred_double:'native'}];p._render();}""")
 assert page.get_by_text('Light input mapping: Update',exact=True).count()==1
 assert page.get_by_text('Add input: single_l2',exact=True).is_visible()
 assert page.get_by_text('Local gestures retained',exact=True).is_visible()
 target=page.locator('[data-action="aqara-t2-use"][data-channel="l2"][data-zone-key="kitchen"]')
 assert target.inner_text()=='Review & apply mapping'
 target.click()
 try:
  page.wait_for_function("document.querySelector('lightlayer-panel')._draft?.sources?.some(s=>s.device_id==='aq-test'&&s.subtype==='single_l2')")
 except Exception:
  print('Aqara linking state:',page.evaluate("()=>{const p=document.querySelector('lightlayer-panel');return {mode:p._mode,zone:p._zoneKey,device:p._deviceId,error:p._error,message:p._message,targets:p._aqaraTargets,sources:p._draft?.sources}}"),'JS errors:',errors)
  raise
 assert page.evaluate("document.querySelector('lightlayer-panel')._zoneKey==='kitchen' && document.querySelector('lightlayer-panel')._dirty")
 assert page.evaluate("document.querySelector('lightlayer-panel')._draft.sources.some(s=>s.subtype==='double_l2'&&s.preferred_double==='native')")
 assert not errors,errors
 print('Momentary, presets, guided learning, manual library and Aqara T2 setup passed')
 browser.close()
