"""Review a learned action subset against the bundled converter catalog.

An adoption is a provenance choice, not a new physical test or a recipe rewrite.
The exact learned selectors are retained as a pinned fallback: firmware, modes,
timings, source transport, IDs, revisions and linked automation behavior stay
unchanged. Catalog updates can invalidate coverage but cannot alter those values.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json

from .converter_catalog import VERSION, catalog_for_device
from .switch_catalog import preset_key, validate_preset


def converter_reviews(presets, catalog, choices=None):
    """Return one deterministic status for each learned mapping.

    Full coverage is action-subset coverage only. No additional actions are
    selected and no detached relay or trigger mode setting is applied.
    """
    from .switch_presets import recipe_content_key

    choices = choices or {}
    rows = []
    for p in presets:
        try:
            validate_preset(p)
            if p['origin'] != 'learned':
                continue
            key = preset_key(p)
            model = None
            missing = []
            status = 'not_applicable'
            allowed = []
            if p['kind'] in ('mqtt_device', 'z2m_action') and 'mqtt' in p['device']['integrations']:
                status = 'unavailable'
                if catalog.get('available'):
                    model = catalog_for_device(catalog, p['device'])
                    status = 'no_model'
                    if model:
                        allowed = model['actions']
                        status = 'covered'
                        if not p['device']['firmware']:
                            status = 'unknown_firmware'
                        elif model['variants'] != 1:
                            status = 'ambiguous'
                        else:
                            for gate in model['firmware_rules']:
                                fw = p['device']['firmware']
                                if not VERSION.fullmatch(fw):
                                    status = 'unknown_firmware'
                                    break
                                actual = tuple(map(int, fw.split('.')))
                                minimum = tuple(map(int, gate['minimum'].split('.')))
                                # Gates apply to the established exact converter
                                # model. A conflicting reported model ID is not a
                                # safe alias for firmware-specific declarations.
                                model_id = p['device']['model_id']
                                if model_id and model_id.casefold() != gate['model_id'].casefold():
                                    status = 'ambiguous'
                                    break
                                allowed = sorted(set(allowed).intersection(
                                    gate['actions_before'] if actual < minimum else gate['actions_from']))
                            missing = sorted(set(p['actions']) - set(allowed))
                            if status == 'covered' and missing:
                                status = 'partial'
            # Deliberately exclude catalog version and unrelated advertised
            # actions: equivalent coverage remains valid across releases.
            match_id = sha256(json.dumps([key, recipe_content_key(p),
                model['vendor'] if model else '', model['model'] if model else ''],
                sort_keys=True).encode()).hexdigest()
            choice = choices.get(key, {})
            valid = status == 'covered' and choice.get('id') == match_id
            decision = choice.get('decision') if valid else None
            rows.append({'id':match_id, 'preset_id':key, 'preset':deepcopy(p),
                         'status':status, 'decision':decision,
                         'stale':choice.get('decision') == 'adopted' and not valid,
                         'model': {'vendor':model['vendor'], 'model':model['model'],
                                   'converter_version':model['converter_version']} if model else None,
                         'missing_actions':missing})
        except (ValueError, KeyError, TypeError):
            continue
    return rows
