"""Generate a Household view preview without accessing dashboard storage."""
import re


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
