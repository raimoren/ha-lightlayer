"""Verify the temporary RC3 archive fallback and stable package requirements."""
import unittest

from tools.check_release import check_marketplace_download


class MarketplaceDownloadTests(unittest.TestCase):
    def test_rc3_accepts_branch_archive_and_published_zip(self):
        check_marketplace_download({}, '1.0.0rc3')
        for version in ('1.0.0rc3', '1.0.0'):
            check_marketplace_download({'zip_release': True, 'filename': 'lightlayer.zip'}, version)

    def test_no_archive_exception_for_another_release(self):
        for version in ('1.0.0rc4', '1.0.0', '1.1.0'):
            with self.subTest(version=version), self.assertRaisesRegex(ValueError, 'zip_release'):
                check_marketplace_download({}, version)

    def test_incomplete_or_invalid_zip_settings_are_rejected(self):
        for config in ({'zip_release': True}, {'filename': 'lightlayer.zip'},
                       {'zip_release': 1, 'filename': 'lightlayer.zip'},
                       {'zip_release': True, 'filename': 'wrong.zip'}):
            with self.subTest(config=config), self.assertRaises(ValueError):
                check_marketplace_download(config, '1.0.0rc3')
