#!/usr/bin/env python3
"""Validate package structure and optionally create an installation archive."""
import argparse
import ast
import json
import subprocess
import sys
from pathlib import Path
import re
import struct
import zipfile

ROOT = Path(__file__).resolve().parents[1]
C = ROOT/'custom_components/lightlayer'


def check_marketplace_download(marketplace):
    """Require the component-only ZIP for every Marketplace release."""
    if marketplace.get('zip_release') is not True or marketplace.get('filename') != 'lightlayer.zip':
        raise ValueError('Set zip_release=true and filename=lightlayer.zip in hacs.json')


def check(public=False):
    result = subprocess.run([sys.executable, str(ROOT/'tools/switch_catalog.py'), 'validate'],
                            capture_output=True, text=True)
    if result.returncode:
        raise ValueError(result.stderr.strip() or 'Invalid bundled switch catalog')
    license_file = ROOT/'LICENSE'
    notice_file = ROOT/'NOTICE'
    assert license_file.is_file() and 'Version 2.0, January 2004' in license_file.read_text() and 'END OF TERMS AND CONDITIONS' in license_file.read_text(), 'Missing or invalid Apache-2.0 LICENSE'
    assert notice_file.is_file() and notice_file.stat().st_size > 0, 'Missing NOTICE'
    for name in ('LICENSE', 'NOTICE'):
        assert (C/name).is_file() and (C/name).read_bytes() == (ROOT/name).read_bytes(), f'Component {name} must match the repository root'
    manifest = json.loads((C/'manifest.json').read_text())
    constants = {n.targets[0].id: ast.literal_eval(n.value) for n in ast.parse((C/'const.py').read_text()).body if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id in ('DOMAIN','VERSION')}
    assert manifest['domain'] == constants['DOMAIN'] == C.name
    assert manifest['version'] == constants['VERSION']
    marketplace = json.loads((ROOT/'hacs.json').read_text())
    assert marketplace['name'] == manifest['name']
    check_marketplace_download(marketplace)
    frontend = C/'frontend'
    panel = frontend/'panel.js'
    assert panel.is_file()
    # Keep the entry file below the size of the known-working b43 panel.
    assert panel.stat().st_size < 490_014, 'Panel entry module exceeds the b43 compatibility budget; separate independent assets'
    source = panel.read_text()
    for dependency in ('i18n.js', 'panel-styles.js', 'switch-catalog-view.js', 'light-wizard.js', 'entity-manager-view.js', 'panel-actions.js', 'panel-help.js', 'guided-view.js', 'connections-view.js', 'schedule-chart.js'):
        assert (frontend/dependency).is_file()
        assert f"./{dependency}?v={manifest['version']}" in source, f'Unversioned or missing panel dependency: {dependency}'
    assert f"./i18n.js?v={manifest['version']}" in (frontend/'household-card.js').read_text(), 'Household card imports an outdated locale module'
    assert f"const VERSION = '{manifest['version']}'" in (frontend/'i18n.js').read_text(), 'Locale catalog version mismatch'
    for name,size in [('icon.png',256),('icon@2x.png',512)]:
        data=(C/'brand'/name).read_bytes()
        assert data[:8] == b'\x89PNG\r\n\x1a\n' and struct.unpack('>II',data[16:24])==(size,size), name
    for p in C.rglob('*.py'):
        compile(p.read_text(), str(p), 'exec')
    for p in C.rglob('*.json'):
        json.loads(p.read_text())
    from check_translations import validate
    validate()
    if public:
        assert 'lighting.lighting_systems' in manifest.get('categories', []), 'Declare the lighting systems integration category'
        assert re.fullmatch(r'https://github\.com/[\w.-]+/[\w.-]+', manifest.get('documentation','')), 'Set the real project documentation URL'
        assert manifest.get('issue_tracker') == manifest['documentation']+'/issues', 'Set issue tracker'
        assert manifest.get('codeowners') and all(x.startswith('@') for x in manifest['codeowners']), 'Set maintainer(s)'
    return manifest


def archive(path, *, component_only=False):
    files = [p for p in C.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc']
    root = C if component_only else ROOT
    if not component_only:
        files += [ROOT/name for name in ('README.md','CHANGELOG.md','SECURITY.md','CONTRIBUTING.md')]
        files += [p for p in (ROOT/'docs').rglob('*') if p.is_file()]
        files += [ROOT/name for name in ('LICENSE', 'NOTICE')]
    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(files): z.write(p,p.relative_to(root).as_posix())
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        prefix = '' if component_only else 'custom_components/lightlayer/'
        for name in ('__init__.py', 'manifest.json', 'frontend/panel.js', 'LICENSE', 'NOTICE'):
            assert z.read(prefix + name) == (C/name).read_bytes()
        if component_only:
            assert not any(name.startswith(('custom_components/', 'docs/')) for name in z.namelist())
    print(f'Created {path}')


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--public',action='store_true',help='Require finalized repository identity and license')
    p.add_argument('--zip',type=Path)
    p.add_argument('--marketplace-zip', type=Path, help='Build the ZIP extracted into custom_components/lightlayer')
    a=p.parse_args()
    try:
        m=check(a.public)
    except (AssertionError, KeyError, OSError, ValueError) as e:
        p.exit(1,f'Release check failed: {e}\n')
    print(f"Validated {m['name']} {m['version']} ({'publication metadata' if a.public else 'local candidate structure'}).")
    if a.zip: archive(a.zip)
    if a.marketplace_zip: archive(a.marketplace_zip, component_only=True)
