"""Keep Marketplace installations on the published release asset."""
import json
import unittest

from tools.check_release import ROOT, check_marketplace_download


class MarketplaceDownloadTests(unittest.TestCase):
    def test_manifest_uses_published_zip(self):
        manifest = json.loads((ROOT / 'hacs.json').read_text())
        self.assertIs(manifest.get('zip_release'), True)
        self.assertEqual(manifest.get('filename'), 'lightlayer.zip')
        check_marketplace_download(manifest)

    def test_branch_archive_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'zip_release'):
            check_marketplace_download({})

    def test_incomplete_or_invalid_zip_settings_are_rejected(self):
        for config in ({'zip_release': True}, {'filename': 'lightlayer.zip'},
                       {'zip_release': False, 'filename': 'lightlayer.zip'},
                       {'zip_release': 1, 'filename': 'lightlayer.zip'},
                       {'zip_release': True, 'filename': 'wrong.zip'}):
            with self.subTest(config=config), self.assertRaises(ValueError):
                check_marketplace_download(config)
