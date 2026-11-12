"""Freeze the already-tested CRM-P2 bundle; never connects to a device."""
from pathlib import Path
from datetime import datetime
import hashlib
import json
import shutil
import zipfile

here = Path(__file__).resolve().parent
bundle = Path(r'D:\RE4\mods\crm-p2')
outputs = Path(r'C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs')
digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
manifest = json.loads((bundle/'manifest.json').read_text(encoding='utf-8-sig'))
integration = json.loads((here/'integration-results.json').read_text(encoding='utf-8-sig'))
installer = json.loads((here/'installer-results.json').read_text(encoding='utf-8-sig'))
assert integration['passed'] and installer['passed']
assert integration['code_sha256'] == manifest['code_sha256'] == digest(here/'crm-code.bin')
for name, expected in manifest['assembly_sha256'].items():
    assert digest(here/name) == expected == integration['assembly_sha256'][name]
assert digest(bundle/'manage-crm.ps1') == installer['installer_sha256']
assert digest(bundle/manifest['patch_file']) == manifest['patch_sha256']
manifest.update(status='offline verified; ready for one hardware test session',offline_verified=True,hardware_verified=False,
    title_id='010099A00BC1E000',module_id=manifest['build_id']+'0'*32,
    installer_sha256=installer['installer_sha256'],installer_test_scenarios=len(installer['tests']),
    integration_counts=integration['counts'],released_at=datetime.now().astimezone().isoformat())
(bundle/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')

source=bundle/'source'; evidence=bundle/'evidence'
source.mkdir(exist_ok=True);evidence.mkdir(exist_ok=True)
for name in ('input.S','camera.S','build_crm.py','test_input.py','camera-local-check.py','test_integration.py','test_installer.ps1','audit_storage.py','reproduce_wall_drift.py'):
    shutil.copy2(here/name,source/name)
for name in ('integration-results.json','installer-results.json','storage-audit.json','storage-audit.md','crm-symbols.json','crm-disassembly.txt','wall-drift-cached-bug.json','wall-drift-fixed.json'):
    shutil.copy2(here/name,evidence/name)
component_results = {'observed_passes':{'input_differential_cases':113,'camera_invocations':27},
    'assembly_sha256':manifest['assembly_sha256'],
    'test_scripts_sha256':{n:digest(here/n) for n in ('test_input.py','camera-local-check.py')},
    'note':'P2 input standalone passed 113 cases. Camera source is byte-identical to P1, whose standalone passed 27 calls; combined P2 execution is freshly verified by integration-results.json. Read consistency is not an atomic snapshot proof.'}
(evidence/'component-results.json').write_text(json.dumps(component_results,indent=2)+'\n',encoding='utf-8')
checksums='\n'.join(f'{digest(p)}  {p.relative_to(bundle).as_posix()}' for p in sorted(bundle.rglob('*')) if p.is_file() and p.name!='SHA256SUMS.txt')+'\n'
(bundle/'SHA256SUMS.txt').write_text(checksums,encoding='utf-8')
outputs.mkdir(parents=True,exist_ok=True)
archive=outputs/'RE4-CRM-P2-offline-verified.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for p in sorted(bundle.rglob('*')):
        if p.is_file():z.write(p,'RE4-CRM-P2/'+p.relative_to(bundle).as_posix())
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    for p in bundle.rglob('*'):
        if p.is_file():assert z.read('RE4-CRM-P2/'+p.relative_to(bundle).as_posix())==p.read_bytes()
for name in ('README.txt','TEST-CHECKLIST.txt'):
    shutil.copy2(bundle/name,outputs/('RE4-CRM-P2-'+name))
print(json.dumps({'archive':str(archive),'archive_sha256':digest(archive),'patch_sha256':manifest['patch_sha256'],
                  'code_bytes':manifest['code']['bytes'],'hardware_verified':False,'files':len(checksums.splitlines())+1},indent=2))
