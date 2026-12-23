"""Wake-up status, draft simulation and deliberate device tests with a mocked HA session."""
import json
import os
from pathlib import Path
import sys
import types

from playwright.sync_api import sync_playwright
from frontend_test_helpers import frontend_script, open_light

component = Path(__file__).resolve().parents[1] / 'custom_components/lightlayer'
package = types.ModuleType('wake_panel_test')
package.__path__ = [str(component)]
sys.modules[package.__name__] = package
from wake_panel_test.configuration import PUBLIC_DEFAULTS
from wake_panel_test.behaviors import normalize_behaviors

zone = {**PUBLIC_DEFAULTS, 'key': 'room', 'name': 'Room', 'lights': ['light.bulb']}
zone['behaviors'] = normalize_behaviors([
    {'id': 'alarm', 'type': 'wake_up', 'name': 'Morning', 'trigger': 'timestamp',
     'entity_id': 'sensor.alarm', 'duration_minutes': 30},
    {'id': 'sun', 'type': 'wake_up', 'name': 'Solar', 'trigger': 'sunrise'},
], zone)
entry = {'id': 'demo', 'title': 'Lights', 'managed_lights': [zone],
         'light_entity_ids': {'room': 'light.room'}, 'revision': 'one'}
data = {'entries': [entry], 'defaults': PUBLIC_DEFAULTS}
alarm = {'id': 'alarm', 'name': 'Morning', 'type': 'wake_up', 'status': 'scheduled',
         'start': '2026-01-03T06:30:00+00:00', 'alarm': '2026-01-03T07:00:00+00:00',
         'last_outcome': 'skipped', 'last_reason': 'lights_already_on_or_unavailable',
         'last_at': '2026-01-02T06:30:00+00:00'}
solar = {'id': 'sun', 'name': 'Solar', 'type': 'wake_up', 'status': 'missed',
         'reason': 'start_missed', 'next_alarm': '2026-01-02T07:00:00+00:00'}
states = {
    'sensor.alarm': {'state': alarm['alarm'], 'attributes': {'friendly_name': 'Clock <img data-probe>'}},
    'light.bulb': {'state': 'off', 'attributes': {'friendly_name': 'Bulb', 'supported_color_modes': ['color_temp']}},
    'light.room': {'state': 'off', 'attributes': {'channel': 'room', 'observed_state': 'off',
                   'behaviors': [solar, alarm]}},
}
cs = json.loads((component / 'frontend/locales/cs.json').read_text())


def live_test(page, row, translate):
    """Only an explicit Start may run the saved plan. A late start still needs a stop."""
    page.evaluate('''() => {
        const ws = panel._hass.callWS;
        window.live = {
            calls: [], state: "running",
            plan: {ready:true, duration:10, plan_id:"plan-1", targets:[
                {entity_id:"light.bulb", start_brightness:3, end_brightness:77,
                 start_kelvin:2110, end_kelvin:3800, reason:null}
            ]}
        };
        panel._hass.callWS = async msg => {
            if (msg.type !== "lightlayer/wake_test") return ws(msg);
            live.calls.push(msg);
            if (msg.action === "preview") return live.plan;
            if (msg.action === "start") {
                if (live.rejectStart) throw new Error("plan expired");
                if (live.delay) await new Promise(resolve=>{live.resolve=resolve});
                return {state:"running",test_id:"test-1"};
            }
            if (msg.action === "stop") {
                live.state="cancelled";
                return {state:"stopping",test_id:"test-1",restored:false};
            }
            return {state:live.state,test_id:"test-1",restored:live.state==="cancelled"};
        };
    }''')
    review = row.locator('[data-action=live-wake]')
    dialog = page.locator('dialog.wake-test')
    start = dialog.locator('[data-wake-start]')
    stop = dialog.locator('[data-wake-stop]')
    close = dialog.locator('[data-wake-close]')
    review.click()
    start.wait_for()
    assert translate('Start live test') == start.inner_text()
    assert all(text in dialog.inner_text() for text in ['Room', 'Morning', 'Bulb', 'light.bulb',
                                                        '3% → 77%', '2110 → 3800 K', '10'])
    assert dialog.evaluate('d=>d.scrollWidth<=d.clientWidth+1')
    assert page.evaluate('live.calls') == [dict(type='lightlayer/wake_test', entry_id='demo',
                                               light_key='room', behavior_id='alarm', action='preview')]
    page.keyboard.press('Escape')
    dialog.wait_for(state='detached')
    assert page.evaluate('live.calls.length') == 1
    review.click()
    start.click()
    stop.wait_for()
    assert not start.is_visible()
    assert page.evaluate("live.calls.some(m=>m.action==='start' && m.confirm && m.plan_id==='plan-1')")
    stop.click()
    dialog.get_by_text(translate('Test lights switched off.'), exact=False).wait_for()
    assert page.evaluate("live.calls.some(m=>m.action==='stop' && m.test_id==='test-1')")
    close.click()
    dialog.wait_for(state='detached')

    page.evaluate('live.state="interrupted"')
    review.click()
    start.click()
    dialog.get_by_text(translate('Interrupted'), exact=False).wait_for()
    assert translate('Check the lights. They may still be on.') in dialog.inner_text()
    assert not stop.is_visible()
    close.click()
    dialog.wait_for(state='detached')
    assert page.evaluate("live.calls.at(-1).action") == 'status'

    page.evaluate('live.state="running"')
    review.click()
    start.click()
    dialog.get_by_text(translate('Running now')).wait_for()
    close.click()
    dialog.wait_for(state='detached')
    assert page.evaluate("live.calls.at(-1).action") == 'stop'

    page.evaluate('live.state="running"')
    review.click()
    start.click()
    dialog.get_by_text(translate('Running now')).wait_for()
    page.evaluate('panel._render()')
    dialog.wait_for(state='detached')
    assert page.evaluate("live.calls.at(-1).action") == 'stop'

    page.evaluate('live.delay=true')
    review.click()
    start.click()
    page.wait_for_function('!!live.resolve')
    page.keyboard.press('Escape')
    dialog.wait_for(state='detached')
    page.evaluate('live.resolve()')
    page.wait_for_function("live.calls.at(-1).action==='stop'")
    assert page.evaluate("live.calls.at(-1).test_id") == "test-1"

    page.evaluate('live.rejectStart=true')
    review.click()
    start.click()
    dialog.get_by_text(translate('Could not verify the test settings. Close this dialog and try again.'),
                       exact=False).wait_for()
    assert not start.is_visible() and not stop.is_visible()
    close.click()
    dialog.wait_for(state='detached')
    page.evaluate('delete live.plan.targets[0].end_brightness')
    review.click()
    dialog.get_by_text(translate('Could not verify the test settings. Close this dialog and try again.')).wait_for()
    assert not start.is_visible()
    close.click()
    dialog.wait_for(state='detached')
    for reason, message in [('not_dimmable', 'This output cannot be dimmed.'),
                            ('unavailable', 'Output unavailable')]:
        page.evaluate('reason=>{live.plan.ready=false;live.plan.targets[0].reason=reason}', reason)
        review.click()
        dialog.get_by_text(translate(message)).wait_for()
        assert not start.is_visible() and not stop.is_visible()
        close.click()
        dialog.wait_for(state='detached')
        assert page.evaluate("live.calls.at(-1).action") == 'preview'


def exercise(browser, lang, width):
    page = browser.new_page(viewport={'width': width, 'height': 820}, timezone_id='UTC')
    page.set_default_timeout(5000)
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.set_content('<body style="margin:0"><lightlayer-panel style="height:100vh"></lightlayer-panel></body>')
    page.evaluate('cs=>{window.fetch=async()=>({ok:true,json:async()=>cs})}', cs)
    page.add_script_tag(content=frontend_script())
    page.evaluate('''([lang, data, states])=>{
        window.panel=document.querySelector('lightlayer-panel');
        window.calls=[];
        panel.hass={user:{is_admin:true},locale:{language:lang},config:{time_zone:'Europe/Prague'},states,
            callWS:async msg=>{calls.push(msg.type); return data},
            callService:async()=>calls.push("service")};
    }''', [lang, data, states])
    page.wait_for_function('lang=>panel._loaded&&!panel._busy&&panel._locale.language===lang', arg=lang)
    translate = lambda s: cs[s] if lang == 'cs' else s
    overview = page.locator('[data-live-zone=room] .wake-status')
    assert overview.count() == 2
    assert translate('Fade start already passed') in overview.first.inner_text()
    morning = overview.last.inner_text()
    assert translate('Scheduled') in morning and 'Clock <img data-probe>' in morning
    assert translate('Light already on or unavailable') in morning
    assert '7:30' in morning and '8:00' in morning, morning
    assert not page.locator('[data-probe]').count()
    open_light(page, 'room')
    row = page.locator('#lightlayer-behavior-0')
    row.locator('summary').first.click()
    status = row.locator('[data-behavior-runtime]')
    assert translate('Scheduled') in status.inner_text()
    assert translate('Fade start already passed') not in status.inner_text()
    live_test(page, row, translate)
    row.locator('[data-behavior-path=end_brightness]').fill('81')
    row.locator('[data-behavior-path=end_brightness]').blur()
    before = page.evaluate('JSON.stringify(panel._draft)')
    assert page.evaluate('panel._dirty')
    page.evaluate('live.calls.length=0')
    row.locator('[data-action=live-wake]').click()
    live = page.locator('dialog.wake-test')
    assert translate('Enable the wake-up and save the light before testing it.') in live.inner_text()
    assert not live.locator('[data-wake-start]').is_visible()
    live.locator('[data-wake-close]').click()
    live.wait_for(state='detached')
    page.evaluate('''()=>{
        const b=panel._hass.states['light.room'].attributes.behaviors[1];
        Object.assign(b,{status:'cancelled',reason:'physical',next_alarm:b.alarm});
        panel.hass={...panel._hass};
        calls.length=0;
    }''')
    assert translate('Physical switch') in status.inner_text()
    assert translate('Saved behavior') in status.inner_text()
    test = row.locator('[data-action=test-wake]')
    test.click()
    dialog = page.locator('dialog.wake-preview')
    assert translate('Wake-up simulation') in dialog.inner_text() and 'Bulb' in dialog.inner_text()
    assert dialog.evaluate('d=>d.scrollWidth<=d.clientWidth+1')
    slider = dialog.locator('input[type=range]')
    seek = "(s,t)=>{s.value=t;s.dispatchEvent(new Event('input'))}"
    slider.evaluate(seek, 450)  # 25% of 30 minutes at ease-in yields 12.5% progress.
    assert dialog.locator('[data-wake-values]').inner_text() == '11% · 2075 K'
    assert dialog.locator('[data-wake-time]').inner_text() == '7:30 / 30:00'
    slider.evaluate(seek, 1800)
    assert dialog.locator('[data-wake-values]').inner_text() == '81% · 4000 K'
    dialog.locator('[data-wake-play]').click()
    page.keyboard.press('Escape')
    dialog.wait_for(state='detached')
    test.click()
    dialog.locator('[data-wake-close]').click()
    dialog.wait_for(state='detached')
    assert before == page.evaluate('JSON.stringify(panel._draft)')
    assert page.evaluate('panel._dirty && calls.every(c=>c==="lightlayer/area_assignments")')
    assert not page.evaluate('live.calls.length')
    mode = row.locator('[data-behavior-path=wake_target]')
    hold = row.locator('[data-behavior-path=hold_mode]')
    expiry = row.locator('[data-behavior-path=after_hold]')
    assert mode.input_value() == 'fixed' and not expiry.count()
    hold.select_option('timed')
    expiry.select_option('off')
    assert row.locator('[data-behavior-path=hold_minutes]').input_value() == '20'
    mode.select_option('profile')
    assert not hold.count() and not expiry.count()
    assert not row.locator('[data-behavior-path=end_brightness]').count()
    assert not row.locator('[data-behavior-path=end_kelvin]').count()
    assert row.locator('[data-behavior-path=start_brightness]').count()
    page.evaluate('''()=>{
      const old=panel._hass.callWS;
      panel._hass.callWS=async m=>m.type==='lightlayer/wake_target'?
        {end_brightness:65,end_kelvin:3100,change_color_temp:true}:old(m);
    }''')
    test.click()
    dialog.wait_for(state='visible')
    slider.evaluate(seek, 1800)
    assert dialog.locator('[data-wake-values]').inner_text() == '65% · 3100 K'
    dialog.locator('[data-wake-close]').click()
    dialog.wait_for(state='detached')
    mode.select_option('fixed')
    assert expiry.input_value() == 'off'
    hold.select_option('until_action')
    assert not expiry.count()
    page.evaluate('panel._hass.user.is_admin=false;panel._render()')
    assert not row.locator('[data-action=live-wake]').count()
    assert not errors, errors
    page.close()


with sync_playwright() as pw:
    executable = os.environ.get('LIGHTLAYER_CHROMIUM_PATH') or (
        '/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None)
    browser = pw.chromium.launch(executable_path=executable, args=['--no-sandbox'])
    exercise(browser, 'en', 1320)
    exercise(browser, 'cs', 390)
    browser.close()
print('Wake-up status, isolated draft simulation and explicit live test flow passed in English and Czech.')
