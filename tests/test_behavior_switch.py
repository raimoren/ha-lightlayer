"""Opt-in behavior switch lifecycle."""
import sys
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock, patch

from test_runtime import FakeHA, DOMAIN, double_rule
from lightlayer_runtime_test.rules import normalize_rules
from lightlayer_runtime_test.behavior_runtime import BehaviorEngine

with patch.dict(sys.modules, {'homeassistant.components.switch': SimpleNamespace(
        SwitchEntity=type('SwitchEntity', (), {'unique_id': property(lambda x:x._attr_unique_id)}))}):
    from lightlayer_runtime_test import switch


class SwitchTests(IsolatedAsyncioTestCase):
    async def test_lifecycle(self):
        h = FakeHA()
        source = dict(kind='entity', entity_id='binary_sensor.tap')
        rule = double_rule(source)
        zone = dict(key='one', name='Hall', rules=[rule])
        h.entry.data = dict(managed_lights=[zone])
        registry = Mock()
        rows = []
        entities = []
        with patch.object(switch, 'er', SimpleNamespace(async_get=lambda _:registry,
                async_entries_for_config_entry=lambda *_:rows)):
            async def setup():
                entities.clear()
                await switch.async_setup_entry(h, h.entry, entities.extend)
            await setup()
            self.assertFalse(entities)
            rule['expose_switch'] = True
            self.assertTrue(normalize_rules([rule],[source],[])[0]['expose_switch'])
            await setup()
            entity = entities[0]
            entity.hass = h
            rows.append(SimpleNamespace(domain='switch', platform=DOMAIN,
                unique_id=entity.unique_id, entity_id='switch.hall'))
            rule['name'] = 'Renamed'
            async def save(hass, entry, updates, *, behavior_toggle):
                self.assertTrue(behavior_toggle)
                entry.options.update(updates)
            with patch('lightlayer_runtime_test.panel_api._normalized_zone'), patch(
                    'lightlayer_runtime_test.panel_api._apply_options', side_effect=save):
                await entity.async_turn_off()
            await setup()
            self.assertEqual(entity.unique_id, entities[0].unique_id)
            self.assertIn('Renamed',entities[0]._attr_name)
            self.assertFalse(entities[0]._attr_is_on)
            registry.async_remove.assert_not_called()
            h.entry.options['managed_lights'][0]['rules'].clear()
            await setup()
            registry.async_remove.assert_called_once_with('switch.hall')
            with self.assertRaises(ValueError):
                await entity.async_turn_on()
            h.services.async_call.assert_not_called()

    def test_reload_does_not_repeat_while(self):
        h = FakeHA()
        h.data[DOMAIN]['behavior_switch_reloads'] = {'demo'}
        zone = SimpleNamespace(hass=h, _entry_id='demo')
        engine = BehaviorEngine(zone, [dict(id='alarm',type='while',enabled=True)])
        self.assertIn('alarm', engine.dismissed)
