"""Inline the shared ES module into standalone mocked browser scripts."""
from pathlib import Path
import re

FRONTEND=Path(__file__).resolve().parents[1]/'custom_components/lightlayer/frontend'

def frontend_script(name='panel.js'):
    runtime=(FRONTEND/'i18n.js').read_text().replace('export class LightLayerLocale','class LightLayerLocale')
    source=(FRONTEND/name).read_text()
    source=re.sub(r"^import .*;\n",'',source,flags=re.MULTILINE)
    modules = []
    if name == 'panel.js':
        for filename in ('panel-styles.js', 'switch-catalog-view.js', 'light-wizard.js', 'entity-manager-view.js', 'panel-actions.js', 'panel-help.js', 'guided-view.js', 'connections-view.js', 'schedule-chart.js'):
            modules.append((FRONTEND/filename).read_text().replace('export const ','const ').replace('export function ','function '))
    return runtime+'\n'+'\n'.join(modules)+'\n'+source

def open_settings(page):
    """Expand the Settings navigation when a maintenance view is needed."""
    settings = page.locator('#settings-nav')
    if settings.get_attribute('open') is None:
        settings.locator('summary').click()


def open_lights(page, cards=False):
    """Use fixed navigation; optional detailed cards remain under Lights."""
    page.wait_for_function("document.querySelector('lightlayer-panel')._loaded && !document.querySelector('lightlayer-panel')._busy")
    page.locator('.sidebar [data-global="lights"]').click()
    page.locator('[data-lights-layout="cards"]' if cards else '[data-lights-layout="list"]').click()


def open_light(page, key):
    """Navigate to a light without relying on the removed sidebar duplicates."""
    page.wait_for_function("document.querySelector('lightlayer-panel')._loaded && !document.querySelector('lightlayer-panel')._busy")
    page.locator('.sidebar [data-global="lights"]').click()
    page.locator(f'button[data-zone="{key}"]:visible').first.click()

def choose_value(locator, value):
    """Use a native select or operate the visible searchable picker."""
    if locator.is_visible():
        locator.select_option(value)
        return
    picker = locator.locator('xpath=ancestor::*[@data-picker][1]')
    if not picker.count():
        # A regular select inside a collapsed panel is still a native control.
        locator.select_option(value)
        return
    title = locator.evaluate('(el, value) => [...el.options].find(o => o.value === value)?.textContent', value)
    assert title is not None, (value, 'missing picker option')
    field = picker.locator('[data-combo-input]')
    field.click()
    if value:
        field.fill(value)
    picker.get_by_role('option', name=title, exact=True).click()
