"""Ephemeral device-scoped switch test isolation, shared by probes and runtime."""
import time
from .const import DOMAIN

SESSIONS_KEY = '__panel_learning_sessions'
TEST_SECONDS = 90


def test_scope(device_id, info):
    """Match the selected device across its discovered transport identities."""
    return {'device_id': device_id,
            'entity_ids': frozenset(s['entity_id'] for s in info['sources']
                                    if s.get('entity_id')),
            'mqtt_topic': info.get('mqtt_topic')}


def matches_test_scope(scope, source):
    kind = source.get('kind')
    if kind in ('mqtt_device','tasmota_action'):
        return bool(source.get('device_id') and source['device_id'] == scope['device_id'])
    if kind == 'z2m_action':
        return bool(scope['mqtt_topic'] and source.get('topic') == scope['mqtt_topic'])
    if kind in ('entity', 'event'):
        entity_id = source.get('entity_id')
        return isinstance(entity_id, str) and entity_id in scope['entity_ids']
    return False


def input_test_active(hass, source):
    """No global mute; only matching input identities during live tests."""
    for session in hass.data.get(DOMAIN, {}).get(SESSIONS_KEY, {}).values():
        scope = session.get('test_scope')
        if scope and matches_test_scope(scope, source) and time.monotonic() < session['expires_at']:
            return True
    return False
