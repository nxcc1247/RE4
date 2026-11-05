"""Carry the frozen four-module installer forward by identity only.

Creates local sources and fake-transport suites, never accesses a device.
"""
from pathlib import Path
import difflib
import hashlib
import json
import re

O = Path(__file__).resolve().parent
OLD = O.parent / 'crm-p3-r4'
BUNDLE = Path(r'D:\RE4\mods\crm-p3-r4')
sha = lambda b: hashlib.sha256(b).hexdigest()
original = (BUNDLE / 'manage-crm-p3.ps1').read_bytes()
assert sha(original) == 'a80cc3fc6a7331e27026090e6ab24faf601b15e2ba1507f59e180ac6dd10581d'
assert sha((BUNDLE / 'manifest.json').read_bytes()) == '3b02e1d552a6cf73d2885fbb38b0ba76d5d7010bdd696e210733ff23052c4622'

updated = original.replace(b'crm-p3-r4', b'crm-p3-r5').replace(b'P3R4', b'P3R5').replace(b'CRM3R4', b'CRM3R5')
assert updated != original and updated.startswith(b'\xef\xbb\xbf')
for name in ('manage-crm-p3.ps1', 'installer-r5-manage-candidate.ps1'):
    (O/name).write_bytes(updated)
(O/'installer-r5-identity.diff').write_text(''.join(difflib.unified_diff(
    original.decode('utf-8-sig').splitlines(True), updated.decode('utf-8-sig').splitlines(True),
    fromfile='frozen-R4/manage-crm-p3.ps1', tofile='R5/manage-crm-p3.ps1')), encoding='utf-8')

for suffix in ('tests', 'preflight', 'unverified-test', 'upgrade-test'):
    src = OLD/f'installer-r4-{suffix}.ps1'
    text = src.read_text(encoding='utf-8-sig')
    # Simultaneous substitution keeps the previous/current version identities distinct.
    mapping = {'P3R4':'P3R5', 'P3R3':'P3R4', 'CRM3R4':'CRM3R5',
        'crm-p3-r4':'crm-p3-r5', 'crm-p3-r3':'crm-p3-r4',
        'installer-r4':'installer-r5', 'R4ProductionBytesTested':'R5ProductionBytesTested',
        'ir4-':'ir5-', 'i4u-':'i5u-'}
    pattern = re.compile('|'.join(re.escape(k) for k in sorted(mapping, key=len, reverse=True)))
    text = pattern.sub(lambda m: mapping[m.group(0)], text)
    if suffix == 'upgrade-test':
        text = text.replace('346ca588b8554bafa1d45dfdd17ac059', 'af4cc0a3a6114a899bf7f1071e759244')
        text = text.replace('real-installed-R3', 'real-installed-R4').replace('installed R3 transaction', 'installed R4 transaction')
        text = text.replace('real R3 manifest', 'real R5 manifest').replace('R3 direct install', 'R5 direct install')
    (O/f'installer-r5-{suffix}.ps1').write_text(text, encoding='utf-8-sig', newline='\r\n')

report = dict(source_installer_sha256=sha(original), installer_sha256=sha(updated),
    identity_only_installer_change=True, device_access=False,
    previous_installed_transaction='af4cc0a3a6114a899bf7f1071e759244')
(O/'installer-r5-preparation.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
print(json.dumps(report, indent=2))
