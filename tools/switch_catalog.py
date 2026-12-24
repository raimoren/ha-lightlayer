#!/usr/bin/env python3
"""Review and curate local LightLayer switch-library exports; never upload data."""
import argparse
import importlib
import types
import sys
import json
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[1]
package = types.ModuleType('lightlayer_catalog_tools')
package.__path__ = [str(ROOT/'custom_components/lightlayer')]
sys.modules[package.__name__] = package
catalog = importlib.import_module('lightlayer_catalog_tools.switch_catalog')


def save_catalog(path,result):
    encoded = (json.dumps(result, ensure_ascii=False, indent=2) + '\n').encode()
    if len(encoded) > catalog.MAX_BYTES:
        raise ValueError('Catalog exceeds size limit')
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(encoded)
    tmp_path = Path(tmp.name)
    try:
        tmp_path.chmod(0o644)
        tmp_path.replace(path)
    finally:
        tmp_path.unlink(missing_ok=True)
    print(f"Updated {path}; review the Git diff before committing.")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalog', type=Path, default=catalog.CATALOG_PATH)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('validate', help='Validate the bundled catalog')
    inspect = sub.add_parser('inspect', help='List fingerprints and test counts from an export')
    inspect.add_argument('export', type=Path)
    add = sub.add_parser('add', help='Add one manually reviewed export profile')
    add.add_argument('export', type=Path)
    add.add_argument('--profile', required=True, type=int, help='Zero-based profile number from inspect')
    add.add_argument('--source', required=True, help='Stable issue-N, lab-N or review-N evidence identifier')
    add.add_argument('--reviewed', required=True, action='store_true',
                     help='Confirm the product metadata and test observations were reviewed for sharing')
    add.add_argument('--replace', action='store_true', help='Replace earlier snapshot for this review source')
    recipe = sub.add_parser('add-recipe', help='Add a reviewed learned recipe to an existing reviewed fingerprint')
    recipe.add_argument('export', type=Path)
    recipe.add_argument('--profile', required=True, type=int, help='Zero-based recipe number in learned recipe export')
    recipe.add_argument('--source', required=True)
    recipe.add_argument('--reviewed', required=True, action='store_true')
    recipe.add_argument('--replace', action='store_true')
    args = parser.parse_args()
    try:
        if args.command == 'validate':
            print(f"Validated {len(catalog.read_catalog(args.catalog)['profiles'])} reviewed switch profiles.")
            from lightlayer_catalog_tools.converter_catalog import read_converter_catalog
            from lightlayer_catalog_tools.light_library import read_catalog as read_lights
            converted=read_converter_catalog()
            lights=read_lights()
            if lights['converter_version'] != converted['converter_version']:
                raise ValueError('Regenerate both converter catalogs with the pinned package')
            print(f"Validated {len(lights['models'])} light profiles.")
            print(f"Validated {len(converted['models'])} converter model entries ({converted['converter_version']}).")
            return
        exported = catalog.read_json(args.export, max_bytes=catalog.MAX_EXPORT_BYTES)
        if args.command == 'add-recipe':
            if not isinstance(exported,dict) or exported.get('schema_version') != 1 or not isinstance(exported.get('presets'),list):
                raise ValueError('Expected a learned recipes export.')
            if not 0 <= args.profile < len(exported['presets']):
                raise ValueError('Recipe number out of range')
            result = catalog.add_reviewed_recipe(catalog.read_catalog(args.catalog), exported['presets'][args.profile],
                                                 args.source, replace=args.replace)
            save_catalog(args.catalog,result)
            return
        if not isinstance(exported, dict) or exported.get('schema_version') != 1 or exported.get('available') is not True:
            raise ValueError('Expected an available local switch library export, not a full debug report.')
        profiles = exported['profiles']
        if not isinstance(profiles, list) or len(profiles) > 200:
            raise ValueError('Invalid export profiles')
        if args.command == 'inspect':
            for n, profile in enumerate(profiles):
                print(json.dumps({'profile': n, 'device': profile['device'],
                                  'test_count': profile['test_count']}, ensure_ascii=False))
            return
        if not 0 <= args.profile < len(profiles):
            raise ValueError('Profile number is out of range')
        result = catalog.add_reviewed_profile(catalog.read_catalog(args.catalog), profiles[args.profile],
                                              args.source, replace=args.replace)
        save_catalog(args.catalog,result)
    except (ValueError, KeyError, TypeError, OSError, RecursionError) as exc:
        parser.exit(1, f'Switch catalog: {exc}\n')


if __name__ == '__main__':
    main()
