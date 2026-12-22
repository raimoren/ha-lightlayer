"""Saved wake-up status and isolated draft simulation with a mocked HA session."""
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
        panel.hass={locale:{language:lang},config:{time_zone:'Europe/Prague'},states,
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
    row.locator('[data-behavior-path=end_brightness]').fill('81')
    row.locator('[data-behavior-path=end_brightness]').blur()
    before = page.evaluate('JSON.stringify(panel._draft)')
    assert page.evaluate('panel._dirty')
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
    assert not errors, errors
    page.close()


with sync_playwright() as pw:
    executable = os.environ.get('LIGHTLAYER_CHROMIUM_PATH') or (
        '/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None)
    browser = pw.chromium.launch(executable_path=executable, args=['--no-sandbox'])
    exercise(browser, 'en', 1320)
    exercise(browser, 'cs', 390)
    browser.close()
print('Wake-up status, HA local time and draft-only simulation passed in English and Czech.')
