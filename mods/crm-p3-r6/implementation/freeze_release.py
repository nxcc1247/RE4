"""Prepare R6 from verified IPS bytes, then package the formal operator evidence."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import hashlib
import json
import shutil
import sys
import zipfile

WORK = Path(__file__).resolve().parent
BUNDLE = Path(r'D:\RE4\mods\crm-p3-r6')
DELIVERY = Path(r'C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs')
BASE_ID = '9ac541bb765070344140bcbf96d6fed3fcd52cf5546e106f423130863c28b4fb'
MANAGER_ID = '92d8c3a20edc4dc96738fc2a3e09499c4f973bfa7fe108a7e9a0f1416c023a89'
now = lambda: datetime.now(timezone(timedelta(hours=8))).isoformat()
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_text(encoding='utf-8-sig'))
def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')

def report_binding(path, runner, tested, modules):
    report = read(path)
    assert report.get('passed') is True or report.get('status') == 'PASS', path
    binding = report.get('actual_package', report.get('artifacts',report.get('binding', report)))
    assert binding['manifest_sha256'] == tested, path
    hashes = binding.get('patch_sha256', binding.get('module_patch_sha256',binding.get('ips_sha256')))
    assert hashes == modules, (path,hashes)
    runner_hash = report.get('script_sha256', report.get('runner_sha256',binding.get('script_sha256',report.get('sha256'))))
    assert runner_hash == sha(runner), (path,runner)

def prepare():
    assert not (BUNDLE/'FROZEN.json').exists()
    plan = read(WORK/'release-checks.json')
    tested = sha(BUNDLE/'manifest.json')
    manifest = read(BUNDLE/'manifest.json')
    assert tested == plan['tested_manifest_sha256'] and not manifest['offline_verified']
    assert manifest['id']=='RE4-CRM-P3R6' and manifest['previous_manifest_sha256']==BASE_ID
    assert sha(WORK.parent/'crm-p3-r5'/'release-manifest.json') == BASE_ID
    modules = {m['name']:m['patch_sha256'] for m in manifest['modules']}
    assert set(modules)=={'main','rtld','sdk','subsdk0'}
    for row in manifest['modules']:
        artifact = BUNDLE/row['patch_file']
        assert sha(artifact)==row['patch_sha256'] and artifact.stat().st_size==row['patch_size']
    for filename, identity in manifest['assembly_sha256'].items():
        assert sha(WORK/filename) == identity, filename
    for name,runner in plan['actual_reports'].items():
        assert runner in plan['sources'], runner
        report_binding(WORK/name,WORK/runner,tested,modules)
    dependencies = {
        'preview-review/preview-r6-actual-results.json':{
            'asset_report_sha256':'preview-review/preview-r6-equipped-results.json',
            'additional_weapon_report_sha256':'weapons-review/preview-support/weapon-beam-results.json',
            'walking_report_sha256':'preview-review/preview-r6-walk-results.json',
            'candidate_source_sha256':'preview-r6-main.S'},
        'radial-review/right-r6-camera-actual-results.json':{'math_oracle_sha256':'radial-review/right-r6-radial-test.py'},
        'radial-review/right-r6-radial-actual-results.json':{'reference_source_sha256':'right-radial.S'},
        'native-review/native-right-actual-results.json':{'fixture_sha256':'input-r6-actual-test.py'},
        'clutter-r6-results.json':{'fixture_sha256':'radial-review/right-r6-camera-actual-test.py'},
        'y-review/vault-room-race-final.json':{'fixture_sha256':'y-review/camera-actions-audit.py'},
    }
    for report_name,inputs in dependencies.items():
        evidence = read(WORK/report_name)
        for key,source in inputs.items():
            assert evidence[key]==sha(WORK/source),(report_name,source)
    for name in plan['extra_files'] + plan['sources']:
        assert (WORK/name).is_file() and (WORK/name).resolve().is_relative_to(WORK), name
    for name in ('manage-crm-p3.ps1','deploy_r6_session.ps1','prepare_r6_plan.py'):
        assert sha(WORK/name)==sha(WORK/'operator-review'/name),name
    assert sha(WORK/'manage-crm-p3.ps1') == MANAGER_ID
    assert sha(WORK/'r4-islands-audit.json')==manifest['r4_islands']['audit_sha256']
    assert sha(WORK/'r4-islands.json')==manifest['r4_islands']['map_sha256']
    assert sha(WORK/'r6-state-scan.json')==manifest['state_audit_sha256']
    artifacts = list(plan['actual_reports']) + plan['extra_files'] + ['release-checks.json']
    manifest.update(offline_verified=True,hardware_verified=False,verified_at=now(),
                    installer_sha256=MANAGER_ID,tested_build_manifest_sha256=tested,
                    offline_evidence={name:sha(WORK/name) for name in artifacts},
                    status='Integrated four-module release; physical installation and gameplay tests pending')
    shutil.copyfile(BUNDLE/'manifest.json',WORK/'tested-build-manifest.json')
    for name in ('manage-crm-p3.ps1','RELEASE-NOTES.txt','TEST-CHECKLIST.txt'):
        shutil.copyfile(WORK/name,BUNDLE/name)
    for directory,names in [('evidence',artifacts+['tested-build-manifest.json']),
                            ('implementation',list(manifest['assembly_sha256'])+plan['sources'])]:
        for name in set(names):
            target = BUNDLE/directory/name
            target.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(WORK/name,target)
    write(BUNDLE/'manifest.json',manifest)
    frozen = dict(frozen_at=now(),manifest_sha256=sha(BUNDLE/'manifest.json'),
                  tested_build_manifest_sha256=tested,
                  files={p.relative_to(BUNDLE).as_posix():sha(p) for p in sorted(BUNDLE.rglob('*')) if p.is_file()})
    write(BUNDLE/'FROZEN.json',frozen)
    shutil.copyfile(BUNDLE/'manifest.json',WORK/'release-manifest.json')
    print('Frozen R6:',frozen['manifest_sha256'],'files:',len(frozen['files']))

def package():
    frozen = read(BUNDLE/'FROZEN.json')
    manifest = read(BUNDLE/'manifest.json')
    assert sha(BUNDLE/'manifest.json') == frozen['manifest_sha256']
    assert manifest['offline_verified'] and not manifest['hardware_verified']
    for name,identity in frozen['files'].items():
        assert sha(BUNDLE/name)==identity, name
    files = read(WORK/'release-checks.json')['formal_reports']
    for name in files:
        evidence = read(WORK/name)
        assert evidence.get('Passed',evidence.get('passed')) is True, name
    preflight = read(WORK/'operator-review/installer-r6-preflight-results.json')
    assert preflight['ManifestSHA256']==frozen['manifest_sha256'] and preflight['InstallerSHA256']==MANAGER_ID
    formal = read(WORK/'operator-review/operator-final-verification.json')
    assert formal['manifest_sha256']==frozen['manifest_sha256'] and formal['frozen_sha256']==sha(BUNDLE/'FROZEN.json')
    assert formal['historical_sentinel_readbacks']==0 and not formal['actual_device_access']
    for name,identity in formal['evidence_sha256'].items():
        assert sha(WORK/'operator-review'/name)==identity
    verification = {n:sha(WORK/n) for n in files}
    DELIVERY.mkdir(parents=True,exist_ok=True)
    archive = DELIVERY/'RE4-CRM-P3R6-offline-verified.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as out:
        for file in sorted(BUNDLE.rglob('*')):
            if file.is_file():
                out.write(file,'RE4-CRM-P3R6/'+file.relative_to(BUNDLE).as_posix())
        for name in files:
            out.write(WORK/name,'RE4-CRM-P3R6/formal-validation/'+Path(name).name)
    with zipfile.ZipFile(archive) as saved:
        assert saved.testzip() is None
        for name,identity in frozen['files'].items():
            assert hashlib.sha256(saved.read('RE4-CRM-P3R6/'+name)).hexdigest()==identity,name
        for name,identity in verification.items():
            assert hashlib.sha256(saved.read('RE4-CRM-P3R6/formal-validation/'+Path(name).name)).hexdigest()==identity
    info = dict(version='RE4-CRM-P3R6',offline_verified=True,hardware_verified=False,
                installed=False,archive=str(archive),zip_sha256=sha(archive),zip_bytes=archive.stat().st_size,
                manifest_sha256=frozen['manifest_sha256'],installer_sha256=MANAGER_ID,
                previous_manifest_sha256=BASE_ID,formal_validation=verification,
                modules=[{k:m[k] for k in ('name','patch_file','patch_sha256','patch_size')} for m in manifest['modules']])
    write(WORK/'release.json',info)
    print('R6 archive:',str(archive),'SHA256:',info['zip_sha256'])

if __name__ == '__main__':
    (package if '--package' in sys.argv else prepare)()
