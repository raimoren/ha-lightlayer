#!/usr/bin/env python3
"""Validate frontend/HA translation catalogs or scaffold a new language."""
import argparse
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / 'custom_components/lightlayer'
FRONTEND = COMPONENT / 'frontend/locales'
NATIVE = COMPONENT / 'translations'
CODE = re.compile(r'[a-z]{2,3}(?:-[a-z0-9]{2,8}){0,3}\Z')
TOKEN = re.compile(r'\{[^{}]+\}')


def _pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f'Duplicate translation key: {key}')
        out[key] = value
    return out


def read(path):
    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=_pairs)


def flatten(value, prefix=''):
    if isinstance(value, dict):
        for k, v in value.items():
            yield from flatten(v, f'{prefix}.{k}' if prefix else k)
    else:
        yield prefix, value


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


def validate():
    english = read(FRONTEND/'en.json')
    assert all(k == v for k, v in english.items()), 'English frontend keys must match the source messages'
    # Detect untranslated new static lookup keys. Dynamic enum lookups are documented
    # in the English catalog and validated by browser tests.
    for file in ('panel.js','household-card.js','switch-catalog-view.js','panel-actions.js','light-wizard.js','entity-manager-view.js','panel-help.js', 'guided-view.js', 'connections-view.js', 'schedule-chart.js'):
        source = (FRONTEND.parent/file).read_text()
        for match in re.finditer(r'\._(?:t|html)\(\s*("(?:[^"\\]|\\.)*")',source):
            key = json.loads(match[1])
            assert key in english, f'{file}: missing English message {key!r}'
    native = dict(flatten(read(NATIVE/'en.json')))
    assert read(NATIVE/'en.json') == read(COMPONENT/'strings.json'), 'HA English translations and strings.json differ'
    for folder, baseline in ((FRONTEND, english), (NATIVE, native)):
        for path in sorted(folder.glob('*.json')):
            assert CODE.fullmatch(path.stem), f'Invalid locale filename: {path.name}'
            values = read(path)
            if folder == NATIVE: values = dict(flatten(values))
            for k, v in values.items():
                assert k in baseline, f'{path.name}: unknown key {k!r}'
                assert isinstance(v,str) and v.strip(), f'{path.name}: empty/non-text translation {k!r}'
                assert sorted(TOKEN.findall(v)) == sorted(TOKEN.findall(baseline[k])), f'{path.name}: incorrect placeholders: {k!r}'
                if folder == FRONTEND and path.stem != 'en':
                    assert not re.search(r'[<>]',v), f'{path.name}: HTML is not supported in catalog messages: {k!r}'
            missing = len(set(baseline)-set(values))
            unchanged = sum(v == baseline[k] for k,v in values.items()) if path.stem != 'en' else 0
            print(f'{folder.name}/{path.name}: {len(values)}/{len(baseline)} messages; {missing} missing (English fallback); {unchanged} unchanged from English')
    return len(english)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--init',metavar='LANG',help='Create new locale catalogs from English, e.g. sk or de')
    args=parser.parse_args()
    if args.init:
        code=args.init.lower().replace('_','-')
        if not CODE.fullmatch(code) or code=='en': parser.error('Use a new locale code such as sk, de or pt-br')
        for folder in (FRONTEND,NATIVE):
            dest=folder/f'{code}.json'
            if not dest.exists():
                write(dest,read(folder/'en.json'))
                print(f'Created {dest.relative_to(ROOT)}')
            else: print(f'Keeping existing {dest.relative_to(ROOT)}')
    validate()

if __name__=='__main__':
    main()
