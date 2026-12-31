#!/usr/bin/env python3
"""Run independent mocked Chromium workflows with bounded timeouts."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = ['module_loading','branches','switch_probe','field_help','picker','inventory_review','first_run','onboarding','connections','media','builder','backups','entity_manager','schemes','momentary','import_profiles','beta2','security','i18n','dashboard','lights','light_library','wakeup']
if __name__ == '__main__':
    failed=[]
    for name in NAMES:
        print(f'Running {name}',flush=True)
        try:
            subprocess.run([sys.executable,str(ROOT/'tests'/f'browser_{name}_test.py')],cwd=ROOT,check=True,timeout=120)
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
            failed.append(name)
    print('Running broad regression',flush=True)
    try:
        subprocess.run([sys.executable,str(ROOT/'tests/browser_test.py')],cwd=ROOT,check=True,timeout=120)
    except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
        failed.append('broad regression')
    if failed:
        sys.exit('Failed workflows: '+', '.join(failed))
    print(f'Passed {len(NAMES)} focused workflows and broad regression')
