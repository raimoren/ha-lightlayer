"""Catalog normalization, device attribution, read-only WS and backup safety."""
import json
from pathlib import Path
from types import SimpleNamespace as NS
from tempfile import TemporaryDirectory
from unittest import TestCase, IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

from test_runtime import FakeHA
from test_lighting_schemes import zone
from lightlayer_runtime_test.light_capabilities import runtime_capabilities
from lightlayer_runtime_test.light_library import (
    extract, conflicts, match, read_catalog, reference, validate_reference)
from lightlayer_runtime_test.panel_api import ws_light_library, _normalized_zone
from lightlayer_runtime_test.configuration import clean_light


def bulb(**kw):
    return {'type':'light', 'features':[
        dict(name='color_temp', property='color_temp', access=7, unit='mired', value_min=250, value_max=454),
        dict(name='brightness', property='brightness', access=1, value_min=0, value_max=254),
        dict(name='color_xy', property='color', access=2),
        dict(name='min_brightness', property='min_brightness', access=3, value_min=1, value_max=255)
    ], **kw}


class LibraryTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = read_catalog()

    def test_pinned_catalog_real_models(self):
        d = self.catalog
        self.assertEqual(d['converter_version'], '26.143.0')
        self.assertEqual(len(d['models']), 2187)
        for vendor, model, expected in [('IKEA','LED1545G12','color_temp'), ('Philips','9290022166','color_xy')]:
            r = match(d, {}, vendor, model, '', '')
            self.assertEqual(r['source'], 'suggestion')
            self.assertIn(expected, [f['name'] for f in r['features']])
        for port in ['l1','l2']:
            r = match(d, {}, 'AVATTO','ZDMS16-US-W2','',port)
            self.assertIn('brightness_'+port,[f['property'] for f in r['features']])
        self.assertIsNone(match(d, {}, 'AVATTO','ZDMS16-US-W2','',None)['index'])

    def test_access_units_and_config_do_not_promote_commands(self):
        rows = extract([bulb(), dict(name='power_on_behavior', property='power_on_behavior',
                                      access=7, values=['on','off'])])['']
        by_name = {r['name']: r for r in rows}
        self.assertEqual(by_name['color_temp']['kelvin'], [2203,4000])
        self.assertTrue(by_name['min_brightness']['config'])
        self.assertTrue(by_name['power_on_behavior']['config'])
        self.assertEqual(conflicts({'brightness':False, 'rgb_color':False, 'min_color_temp_kelvin':2700}, rows),
                         ['kelvin','rgb_color'])
        self.assertFalse(conflicts({},rows))

    def test_invalid_inputs_and_ambiguity(self):
        for items in (None, {}, [None], [bulb(),bulb()], [bulb(features=None)],
                      [bulb(endpoint=3)], [bulb(features=[dict(property='brightness', access=True)])]):
            self.assertEqual(extract(items), {})
        bad = bulb()
        bad['features'][0].update(value_min=0)
        self.assertNotIn('kelvin',next(f for f in extract([bad])[''] if f['name']=='color_temp'))
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'broken.json'
            for data in (None, {}, dict(self.catalog, models=[['Brand','Model','',-1,[]]]),
                         dict(self.catalog, groups=[[{'name':'fake'}]])):
                path.write_text(json.dumps(data))
                with self.assertRaises(ValueError):
                    read_catalog(path)

    def test_firmware_and_device_fingerprint(self):
        row = ['Brand','Model','',0,[['ABC','Maker','v2']]]
        d = dict(models=[row], groups=[extract([bulb()])['']])
        live = dict(supported=True, definition=dict(vendor='Brand', model='Model', exposes=[bulb()]),
                    manufacturer='Maker', model_id='ABC', software_build_id='v2')
        result = match(d, {}, '', '', 'v2', '', live)
        self.assertEqual((result['source'],result['index']), ('bridge',0))
        for key in ('model_id','manufacturer','software_build_id'):
            result = match(d, {}, '', '', '', '', {**live,key:'other'})
            self.assertIsNone(result['index'])
            self.assertEqual(result['source'],'bridge')
        d['models'].append(row)
        self.assertIn('ambiguous',match(d, {}, 'Brand','Model','','')['conflicts'])

    def test_reference_survives_backup_and_never_grants_a_capability(self):
        d = self.catalog
        row = next(r for r in d['models'] if r[1]=='LED1545G12')
        ref = reference(row, d['groups'][row[3]], '1.0.0')
        tuning = {'library_reference':ref,'cap_brightness':False,'kelvin_offset':300}
        raw = zone(per_light={'light.room':tuning})
        saved = _normalized_zone(json.loads(json.dumps(clean_light(raw))), 'room')
        self.assertEqual(saved['per_light']['light.room'], tuning)
        self.assertEqual(runtime_capabilities(None,tuning), (False,False,False))
        for changed in ({'digest':'x'}, {'device_id':'private'}, {'features':None}):
            with self.assertRaises(ValueError):
                validate_reference({**ref,**changed})


class LibraryAPI(IsolatedAsyncioTestCase):
    async def test_only_exact_bridge_identity_and_safe_no_bridge(self):
        h, conn = FakeHA(), Mock()
        addr = '0x0011223344556677'
        registry = self.enterContext(patch('homeassistant.helpers.entity_registry.async_get')).return_value
        registry.async_get.return_value = NS(platform='mqtt', device_id='device', unique_id=addr+'_light_zigbee2mqtt')
        devices = self.enterContext(patch('homeassistant.helpers.device_registry.async_get')).return_value
        devices.async_get.return_value = NS(identifiers={('mqtt','zigbee2mqtt_'+addr)}, manufacturer='IKEA',
                                           model='LED1545G12', sw_version='abc')
        h.states['light.a'] = NS(state='on',attributes={'supported_color_modes':['brightness']})
        item = dict(ieee_address=addr, supported=True, definition=dict(vendor='IKEA',model='LED1545G12',exposes=[bulb()]))
        read = self.enterContext(patch('lightlayer_runtime_test.panel_api.read_bridge_devices', new_callable=AsyncMock))
        for payload,source in (([item],'bridge'),([item,item],'suggestion'),(None,'suggestion')):
            read.return_value = payload
            await ws_light_library(h,conn,{'id':2,'entity_ids':['light.a']})
            data = conn.send_result.call_args.args[1]
            self.assertNotIn(addr,json.dumps(data))
            r = data['installed']['light.a']
            self.assertEqual(r['source'], source)
            self.assertFalse(r['ha']['color_temperature'])
            self.assertIn('color_temperature',r['conflicts'])
        registry.async_get.return_value.platform='lightlayer'
        await ws_light_library(h,conn,{'id':2,'entity_ids':['light.a']})
        conn.send_error.assert_called_once()
        h.services.async_call.assert_not_called()
