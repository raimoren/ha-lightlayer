"""Opt-in gesture capabilities and ownership across shared physical inputs."""
from __future__ import annotations

from dataclasses import dataclass
import logging

from .const import DOMAIN
from .discovery import gesture_source_key, source_identity
from .logic import action_intent

_LOGGER = logging.getLogger(__name__)
ENTITIES = '__gesture_entities'
_INPUTS = '__gesture_inputs'
EVENT_TYPES = {
    'toggle': 'single_press', 'on': 'single_press', 'off': 'single_press',
    'double': 'double_press', 'triple': 'triple_press',
    'long': 'long_press', 'release': 'release', 'rotate': 'rotate',
}


@dataclass(frozen=True)
class GestureEndpoint:
    signatures: frozenset[str]
    event_types: frozenset[str]
    mode: str
    software: bool


def exposed_gestures(settings: dict) -> dict[str, GestureEndpoint]:
    """Collect all verified siblings when one member of a control opts in."""
    groups = {}
    shared = set(settings.get('_rule_only_sources', []))
    for source in settings.get('sources', []):
        if source_identity(source) not in shared:
            groups.setdefault(gesture_source_key(source), []).append(source)
    controls = {}
    for family, members in groups.items():
        enabled = next((s for s in members if s.get('expose_gestures') is True), None)
        if enabled is None:
            continue
        mode = enabled.get('gesture_mode', 'auto')
        native_only = enabled.get('kind') == 'tasmota_action' or bool(enabled.get('remote_role'))
        if native_only:
            mode = 'native'
        types = set()
        native = False
        for source in members:
            role = source.get('remote_role', '')
            label = source.get('subtype') or source.get('event_type')
            if role.endswith(('_up', '_down')):
                types.add('rotate')
            elif role == 'button_initial' or source['kind'] == 'entity':
                types.add('single_press')
                if (source.get('long_press_ms') and source.get('press_edge') in ('on','off')
                        and settings.get('entity_behavior') != 'follow'):
                    types.add('long_press')
            elif source['kind'] == 'event' and not label:
                # Wildcard subscriptions can also report firmware gestures.
                types.update(('single_press', 'double_press', 'triple_press', 'long_press', 'release'))
            elif label:
                intent = action_intent(label)
                types.add(EVENT_TYPES[intent])
                native |= intent == 'double'
            native |= source.get('preferred_double') == 'native'
        signatures = frozenset(map(source_identity, members))
        if mode == 'auto':
            # Preserve an explicitly configured method when migrating an
            # existing light. Legacy double/auto rules still accept either.
            overrides = {trigger.get('gesture') for rule in settings.get('rules', [])
                         if rule.get('enabled', True) and (trigger := rule.get('trigger', {}))
                         and trigger.get('type') == 'input' and trigger.get('source') in signatures
                         and trigger.get('gesture') in ('double', 'double_auto', 'double_software', 'double_native')}
            if overrides == {'double_native'}:
                mode = 'native'
            elif overrides == {'double_software'}:
                mode = 'software'
            elif 'double_software' in overrides:
                native = False
        software = 'single_press' in types and (mode == 'software' or mode == 'auto' and not native)
        if software:
            types.add('double_press')
        controls[family] = GestureEndpoint(signatures, frozenset(types), mode, software)
    return controls


def register_gesture_inputs(zone, attached=None):
    """Choose one publisher for each shared signal without timing heuristics."""
    inputs = zone.hass.data.setdefault(DOMAIN, {}).setdefault(_INPUTS, {})
    keys = [(zone._entry_id, signature)
            for control in zone._gesture_endpoints.values() for signature in control.signatures
            if attached is None or signature in attached]
    for key in keys:
        inputs.setdefault(key, []).append(zone)

    def remove():
        for key in keys:
            owners = inputs.get(key, [])
            if zone in owners:
                owners.remove(zone)
            if not owners:
                inputs.pop(key, None)

    return remove


def publish_gesture(zone, source, intent, *, synthetic=False, count=1):
    """Publish before evaluating action conditions. Failures must not block lights."""
    if not source or not zone._gesture_endpoints:
        return
    family = gesture_source_key(source)
    control = zone._gesture_endpoints.get(family)
    signature = source_identity(source)
    if not control or signature not in control.signatures:
        return
    if intent == 'double' and (synthetic and control.mode == 'native'
                               or not synthetic and control.mode == 'software' and control.software):
        return
    data = zone.hass.data.get(DOMAIN, {})
    key = (zone._entry_id, family)
    entity = data.get(ENTITIES, {}).get(key)
    if entity is None:
        return
    subscribers = data.get(_INPUTS, {}).get((zone._entry_id, signature), ())
    owner = next((item for item in subscribers if item.management_enabled), None)
    if owner is not zone:
        return
    try:
        entity.publish(EVENT_TYPES[intent], 'software' if synthetic else 'native', count)
    except Exception:
        _LOGGER.exception('Unable to publish LightLayer gesture')
