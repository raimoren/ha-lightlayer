"""Generate one Household view. Only remove exact, recorded copies."""
from copy import deepcopy
import re
from uuid import uuid4


def make_view(controller, options, lights):
    title = options.get('title', '')
    floor = options.get('floor', '')
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 80:
        raise ValueError('Enter a dashboard view title')
    if not isinstance(floor, str) or (floor and not re.fullmatch(r'/[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*', floor)):
        raise ValueError('Use a local FloorLayer path such as /floor-layer/home')
    dynamic = options.get('dynamic', False)
    compact = options.get('compact', False)
    if type(dynamic) is not bool or type(compact) is not bool:
        raise ValueError('Invalid card options')
    card = dict(type='custom:lightlayer-household-card', title=title.strip(), compact=compact)
    if dynamic:
        card['controller'] = controller
    else:
        keys = options.get('keys')
        if (not isinstance(keys, list) or not 1 <= len(keys) <= 40
                or not all(isinstance(k, str) and lights.get(k) for k in keys)
                or len(set(keys)) != len(keys)):
            raise ValueError('Select 1–40 registered managed lights')
        card['entities'] = [lights[k] for k in keys]
    cards = [card]
    if floor:
        cards.append(dict(type='button', name='FloorLayer', icon='mdi:floor-plan',
                          tap_action=dict(action='navigate', navigation_path=floor)))
    return dict(title=title.strip(), cards=cards)


def dashboards(hass):
    try:
        from homeassistant.components.lovelace.const import LOVELACE_DATA
    except ImportError:
        return {}
    data = hass.data.get(LOVELACE_DATA)
    return {path or 'lovelace': board for path, board in getattr(data, 'dashboards', {}).items()
            if board.mode == 'storage'}


async def change_view(board, view, remove=False):
    """Use HA's cached storage config so no await separates the check and save."""
    config = await board.async_load(False)
    if not isinstance(config, dict) or not isinstance(config.get('views'), list):
        raise ValueError('Select an existing, editable dashboard')
    views = list(config['views'])
    if remove:
        matches = [v for v in views if v.get('path') == view['path']]
        if matches != [view]:
            raise ValueError('View was edited or removed. No changes made.')
        views.remove(view)
    else:
        view = {**view, 'path': 'lightlayer-'+uuid4().hex}
        views.append(deepcopy(view))
    await board.async_save({**config, 'views': views})
    return view


async def registered_resource(hass):
    """The sidebar can open before Lovelace has loaded its registered resources."""
    try:
        from homeassistant.components.lovelace.const import LOVELACE_DATA
        resources = hass.data[LOVELACE_DATA].resources
        if not resources.loaded:
            await resources.async_load()
        return any(item.get('type') == 'module' and
                   item.get('url', '').partition('?')[0] == '/lightlayer_frontend/household-card.js'
                   for item in resources.async_items())
    except (ImportError, KeyError, AttributeError):
        return False
