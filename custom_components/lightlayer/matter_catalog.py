"""Offline references and live HA Matter GenericSwitch capabilities.

Catalog facts are not learned recipes. No network, Matter server subscriptions,
or device writes: use only the HA device/entity registries and state attributes.
"""
from __future__ import annotations

import re

# References describe observed or documented event layouts, not our hardware tests.
MODELS = (
    dict(id='ikea_e2490', vendor='IKEA', model='BILRESA scroll wheel (E2490)',
         aliases=('E2490', 'BILRESA scroll wheel', 'BILRESA E2490'),
         controls=9, layout='wheel', firmware=('1.8.7', '1.9.15'),
         events=('multi_press_1…8 (rotation)', 'multi_press_1…3 (press)', 'long_press', 'long_release'),
         evidence='Community endpoint reference',
         source='https://github.com/Vituhlos/ha-ikea-bilresa/blob/main/docs/DEVICE_REFERENCE.md'),
    dict(id='ikea_e2489', vendor='IKEA', model='BILRESA dual button (E2489)',
         aliases=('E2489', 'BILRESA dual button', 'BILRESA E2489'),
         controls=2, layout='buttons', firmware=(),
         events=('multi_press_1', 'multi_press_2', 'long_press', 'long_release'),
         evidence='Community device reference',
         source='https://github.com/Vituhlos/ha-ikea-bilresa'),
    dict(id='tuo_button', vendor='TUO', model='TUO Smart Button',
         aliases=('TUO Smart Button', 'Smart Button'),
         controls=1, layout='buttons', firmware=(),
         events=('multi_press_1', 'multi_press_2', 'long_press'),
         evidence='Community HA event observations',
         source='https://community.home-assistant.io/t/are-stateless-matter-thread-buttons-supported-tuo-button-only-shows-battery-state/595422?page=2'),
    dict(id='aqara_w100', vendor='Aqara', model='Climate Sensor W100',
         aliases=('W100', 'Climate Sensor W100', 'Aqara Climate Sensor W100'),
         controls=3, layout='buttons', firmware=(),
         events=('multi_press_1', 'multi_press_2', 'long_press', 'long_release'),
         evidence='Community HA observations (including bridged Matter)',
         source='https://forum.aqara.com/t/w100-as-matter-with-m3-hub-in-homey-homekit-and-ha/151497'),
    dict(id='aqara_h1', vendor='Aqara', model='Wireless Remote Switch H1 (double rocker)',
         aliases=('WRS-R02', 'WRS-RO2', 'Wireless Remote Switch H1 (Double Rocker)'),
         controls=2, layout='buttons', firmware=(),
         events=('multi_press_1', 'multi_press_2', 'long_press', 'long_release'),
         evidence='Community HA observations (bridged Matter)',
         source='https://community.home-assistant.io/t/triggering-automation-when-state-doesnt-change-aqara-wireless-switch-on-matter/766449'),
    dict(id='aqara_t1', vendor='Aqara', model='Wireless Mini Switch T1',
         aliases=('Wireless Mini Switch T1', 'WB-R02'),
         controls=1, layout='buttons', firmware=(),
         events=('multi_press_1', 'multi_press_2', 'long_press', 'long_release'),
         evidence='Community blueprint (bridged Matter)',
         source='https://community.home-assistant.io/t/configure-aqara-smart-controllers-in-an-automation/986147'),
)

# HA Matter helpers.get_entity_unique_id and event.DISCOVERY_SCHEMAS:
# <device identity>-<endpoint>-GenericSwitch-59-0 (CurrentPosition).
# Never infer endpoints from user-editable entity names or registry ordering.
_ENDPOINT = re.compile(r'^.+-([0-9]{1,5})-GenericSwitch-59-0$')
_EVENT = re.compile(r'^(?:multi_press_[1-8]|initial_press|short_release|long_press|long_release|switch_latched)$')


def model_for(dev):
    vendor = str(getattr(dev, 'manufacturer', '') or '').strip().casefold()
    identities = {str(getattr(dev, key, '') or '').strip().casefold() for key in ('model', 'model_id')}
    return next((row for row in MODELS if vendor == row['vendor'].casefold()
                 and identities.intersection(alias.casefold() for alias in row['aliases'])), None)


def event_types(state):
    values = getattr(state, 'attributes', {}).get('event_types')
    return sorted({v for v in values if isinstance(v, str) and _EVENT.fullmatch(v)}) if isinstance(values, (tuple, list)) else []


def describe(hass, dev, entities):
    """Match only exact model identity; advertised live events always win."""
    endpoints = []
    for entry in entities:
        if entry.domain != 'event' or getattr(entry, 'platform', '') != 'matter':
            continue
        match = _ENDPOINT.fullmatch(str(getattr(entry, 'unique_id', '')))
        state = hass.states.get(entry.entity_id)
        endpoints.append({'entity_id': entry.entity_id, 'endpoint': int(match[1]) if match else None,
                          'events': event_types(state),
                          'available': state is not None and getattr(state, 'state', None) != 'unavailable'})
    if not endpoints:
        return None
    model = model_for(dev)
    firmware = str(getattr(dev, 'sw_version', '') or '')
    exact = bool(model and firmware in model['firmware'])
    # E2490 documented layout applies only on documented firmware with all nine
    # native endpoint IDs present and consistent advertised event capabilities.
    wheel = bool(model and model['layout'] == 'wheel')
    layout_ok = (wheel and exact and len(endpoints) == 9
                 and {e['endpoint'] for e in endpoints} == set(range(1, 10))
                 and all('multi_press_1' in e['events'] and
                         (('long_press' in e['events'] and 'long_release' in e['events'])
                          if e['endpoint'] % 3 == 0 else
                          ('multi_press_2' in e['events'] and 'long_press' not in e['events']))
                         for e in endpoints))
    for e in endpoints:
        role = None
        if layout_ok:
            ch, part = divmod(e['endpoint'] - 1, 3)
            role = f"wheel_{ch+1}_{('up', 'down', 'press')[part]}"
        elif model and not wheel and model['controls'] == 1 and len(endpoints) == 1:
            if 'multi_press_1' in e['events']:
                role = 'button_1'
            elif e['events'] == ['initial_press']:
                role = 'button_initial'
        # No guessing physical order on multiple button devices.
        e['role'] = role if e['available'] else None
    return {'id':dev.id, 'name':dev.name_by_user or dev.name or dev.model or dev.id,
            'vendor':str(dev.manufacturer or ''), 'model':str(dev.model or ''),
            'firmware':firmware, 'profile':model,
            'layout_documented':bool(layout_ok), 'endpoints':endpoints}
