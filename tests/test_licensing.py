"""Guard the selected license and attribution in distributed archives."""
from pathlib import Path
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / 'custom_components/lightlayer'


class LicensingTests(unittest.TestCase):
    def test_license_and_notice_copies(self):
        license_text = (ROOT / 'LICENSE').read_text()
        self.assertIn('Version 2.0, January 2004', license_text)
        self.assertIn('END OF TERMS AND CONDITIONS', license_text)
        self.assertIn('Copyright 2026 raimoren', (ROOT / 'NOTICE').read_text())
        for name in ('LICENSE', 'NOTICE'):
            self.assertEqual((ROOT / name).read_bytes(), (COMPONENT / name).read_bytes())

    def test_install_archive_preserves_notices(self):
        import sys
        sys.path.insert(0, str(ROOT / 'tools'))
        try:
            from check_release import archive
            with tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / 'install.zip'
                archive(target)
                with zipfile.ZipFile(target) as package:
                    for name in ('LICENSE', 'NOTICE'):
                        expected = (ROOT / name).read_bytes()
                        self.assertEqual(package.read(name), expected)
                        self.assertEqual(package.read(f'custom_components/lightlayer/{name}'), expected)
        finally:
            sys.path.pop(0)
