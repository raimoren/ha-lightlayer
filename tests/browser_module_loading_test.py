"""Load shipped ES modules through HTTP rather than replacing their imports.

This exercises the ZIP layout, JavaScript MIME type, versioned relative
imports, browser registration and a mocked HA session. It does not replace
a real Home Assistant or reverse-proxy integration test.
"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import sys
import tempfile
from threading import Thread
from zipfile import ZipFile

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from check_release import archive

class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

with tempfile.TemporaryDirectory() as tmp:
    temp = Path(tmp)
    package = temp / 'install.zip'
    archive(package)
    www = temp / 'www'
    www.mkdir()
    with ZipFile(package) as zipped:
        version = json.loads(zipped.read('custom_components/lightlayer/manifest.json'))['version']
        prefix = 'custom_components/lightlayer/frontend/'
        for name in zipped.namelist():
            if name.startswith(prefix) and not name.endswith('/'):
                dest = www / 'lightlayer_frontend' / name[len(prefix):]
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(zipped.read(name))
    (www / 'index.html').write_text('<!doctype html><meta charset="utf-8"><lightlayer-panel></lightlayer-panel>')
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=www))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f'http://127.0.0.1:{server.server_port}'
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ.get('LIGHTLAYER_CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None), args=['--no-sandbox'])
            page = browser.new_page()
            errors, failed, responses = [], [], {}
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.on('requestfailed', lambda request: failed.append((request.url, request.failure)))
            page.on('response', lambda response: responses.update({response.url: (response.status, response.headers.get('content-type', ''))}))
            page.goto(base)
            module = f'/lightlayer_frontend/panel.js?build={version}'
            page.evaluate('(url) => import(url)', module)
            page.wait_for_function("customElements.get('lightlayer-panel') && document.querySelector('lightlayer-panel').shadowRoot")
            page.evaluate('''version => {
                const panel = document.querySelector('lightlayer-panel');
                panel.hass = {states:{}, locale:{language:'en'}, callWS:async () => ({entries:[],devices:[],areas:[],defaults:{},version})};
            }''', version)
            page.wait_for_function("document.querySelector('lightlayer-panel')._loaded")
            assert page.evaluate("document.querySelector('lightlayer-panel').shadowRoot.querySelector('style').textContent.includes('.inventory-grid')")
            for fname, query in [('panel.js', 'build'), ('i18n.js', 'v'), ('panel-styles.js', 'v'), ('switch-catalog-view.js', 'v'), ('light-wizard.js', 'v'), ('entity-manager-view.js', 'v'), ('panel-actions.js', 'v'), ('panel-help.js', 'v'), ('guided-view.js', 'v'), ('connections-view.js', 'v'), ('schedule-chart.js', 'v')]:
                url = f'{base}/lightlayer_frontend/{fname}?{query}={version}'
                status, mime = responses[url]
                assert status == 200 and 'javascript' in mime, (url, status, mime)
            assert not errors and not failed, (errors, failed)
            browser.close()
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
print('Packaged, versioned panel module and dependencies loaded over HTTP.')
