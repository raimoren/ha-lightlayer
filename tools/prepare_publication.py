#!/usr/bin/env python3
"""Finalize maintainer-supplied publication metadata; no network or account access."""
import argparse
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'custom_components/lightlayer/manifest.json'


def slug(value):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,99}', value) or value in {'.', '..'} or value.upper().startswith(('YOUR_', 'YOUR-', 'REPLACE_')):
        raise argparse.ArgumentTypeError('Enter an actual account or repository name, not a placeholder')
    return value


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--owner', required=True, type=slug)
    p.add_argument('--repo', required=True, type=slug)
    p.add_argument('--maintainer', required=True, type=slug)
    p.add_argument('--copyright-holder', required=True)
    p.add_argument('--license', choices=['apache-2.0'], required=True, help='Confirm the already selected Apache-2.0 license.')
    p.add_argument('--github-sponsors', type=slug)
    p.add_argument('--buy-me-a-coffee', type=slug)
    args = p.parse_args()
    holder = args.copyright_holder.strip()
    if not holder or '\n' in holder or '\r' in holder or 'YOUR NAME' in holder.upper():
        p.error('Provide the actual copyright holder')
    base = f'https://github.com/{args.owner}/{args.repo}'
    manifest = json.loads(MANIFEST.read_text())
    manifest.update(documentation=base, issue_tracker=base+'/issues', codeowners=['@'+args.maintainer])
    license_file = ROOT/'LICENSE'
    notice_file = ROOT/'NOTICE'
    if not license_file.is_file() or 'Version 2.0, January 2004' not in license_file.read_text():
        p.error('The selected Apache-2.0 LICENSE is missing or invalid; review manually.')
    if not notice_file.is_file() or f'Copyright 2026 {holder}' not in notice_file.read_text().splitlines():
        p.error('Copyright holder does not match NOTICE; review attribution manually.')
    for path in (license_file, notice_file):
        component_copy = MANIFEST.parent/path.name
        if not component_copy.is_file() or component_copy.read_bytes() != path.read_bytes():
            p.error(f'{path.name} differs between root and component; review manually.')
    MANIFEST.write_text(json.dumps(manifest, indent=2)+'\n')
    funding = {}
    if args.github_sponsors:
        funding['github'] = args.github_sponsors
    if args.buy_me_a_coffee:
        funding['buy_me_a_coffee'] = args.buy_me_a_coffee
    if funding:
        path = ROOT/'.github/FUNDING.yml'
        path.parent.mkdir(exist_ok=True)
        path.write_text(''.join(f'{k}: {json.dumps(v)}\n' for k,v in funding.items()))
    readme = ROOT/'README.md'
    text = readme.read_text()
    if funding:
        links=[]
        if 'github' in funding: links.append(f"[GitHub Sponsors](https://github.com/sponsors/{funding['github']})")
        if 'buy_me_a_coffee' in funding: links.append(f"[Buy Me a Coffee](https://www.buymeacoffee.com/{funding['buy_me_a_coffee']})")
        text = text.replace('No funding account is configured in this candidate.', 'Optional support: '+ ' · '.join(links)+'.')
    readme.write_text(text)
    print(f'Metadata finalized locally for {base}. No repository or account was created. Run tools/check_release.py --public.')


if __name__ == '__main__':
    main()
