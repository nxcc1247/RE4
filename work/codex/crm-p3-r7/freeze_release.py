"""Seal verified R7 files before testing its installer, then export those same bytes."""
import argparse
import json
import shutil
import zipfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

from prepare_workspace import WORK, OUT, BUNDLE, BASE_ID, BASE_INDEX, read, sha
from prepare_r7_plan import MGR7, REC6

DEST=Path(r'C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs')
digest=lambda p:sha(p.read_bytes())
now=lambda:datetime.now(timezone(timedelta(hours=8))).isoformat()
def write(path,data):
    path.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')


def include(relative, target):
    source=(WORK/relative).resolve()
    assert source.is_relative_to(WORK) and source.is_file(),relative
    assert source.suffix.lower() in {'.s','.py','.ps1','.txt','.md','.json'},relative
    assert not any(x in relative.lower() for x in ('private-','/candidate/','/private','deployment','keyfile')),relative
    dest=OUT/target/relative
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(source,dest)


def verify_report(name, runner, manifest_hash, patches):
    data=read(WORK/name)
    assert data.get('passed') is True or data.get('status')=='PASS',name
    binding=data.get('actual_package',data.get('r7_actual_package',data))
    assert binding['manifest_sha256']==manifest_hash,name
    assert binding.get('patch_sha256',binding.get('module_patch_sha256',binding.get('ips_sha256')))==patches,name
    script=data.get('script_sha256',data.get('runner_sha256',binding.get('script_sha256')))
    assert script==digest(WORK/runner),(name,runner)
    if 'actual_ips' in data:
        assert data['actual_ips'] is True,name


def prepare():
    assert not (OUT/'FROZEN.json').exists()
    checks=read(WORK/'release-checks.json')
    tested=digest(OUT/'manifest.json')
    m=read(OUT/'manifest.json')
    assert tested==checks['tested_manifest_sha256'] and not m['offline_verified'] and m['id']=='RE4-CRM-P3R7'
    assert m['previous_manifest_sha256']==BASE_ID==digest(BUNDLE/'manifest.json')
    assert BASE_INDEX==digest(BUNDLE/'FROZEN.json')
    hashes={r['name']:r['patch_sha256'] for r in m['modules']}
    assert len(hashes)==4
    for row in m['modules']:
        assert digest(OUT/row['patch_file'])==row['patch_sha256']
    for name,h in m['assembly_sha256'].items():
        assert digest(WORK/name)==h,name
    assert digest(WORK/'manage-crm-p3.ps1')==MGR7
    for n in ('manage-crm-p3.ps1','prepare_r7_plan.py','deploy_r7_session.ps1'):
        assert digest(WORK/n)==digest(WORK/'operator-review'/n),n
    for name,runner in checks['actual_reports'].items():
        verify_report(name,runner,tested,hashes)
        assert runner in checks['sources'],runner
    gun=read(WORK/'camera-review/punisher-actual.json')
    hud=read(WORK/'hud-review/hud-r7-actual-results.json')
    assert gun['results']['R6']['manifest_sha256']==BASE_ID==hud['r6_actual_package']['manifest_sha256']
    assert gun['fixture_sha256']==digest(WORK/'camera-review/aim-release-proof.py')
    assert gun['weapon_fixture_sha256']==digest(WORK/'camera-review/punisher-sequence.py')
    for reviewed,assembled in (('reticle-r7-main.S','reticle-main.S'),('preview-r7-main.S','preview-r6-main.S')):
        assert digest(WORK/'hud-review'/reviewed)==m['assembly_sha256'][assembled]==hud['sources'][reviewed]
    assert hud['island_map_sha256']==m['r4_islands']['map_sha256']
    assert all(gun['checks'].values()) and len(hud['cases'])>=33
    assert digest(WORK/'r4-islands.json')==m['r4_islands']['map_sha256']
    assert digest(WORK/'r7-state-scan.json')==m['state_audit_sha256']
    for source in (WORK/'changes').glob('*.S'):
        assert sha(source.read_bytes().replace(b'0x364d5243',b'0x374d5243'))==m['assembly_sha256'][source.name],source
    for n in ('manage-crm-p3.ps1','RELEASE-NOTES.txt','TEST-CHECKLIST.txt'):
        shutil.copyfile(WORK/n,OUT/n)
    evidence=list(checks['actual_reports'])+checks['support']+['release-checks.json']
    for name in sorted(set(evidence)):
        include(name,'evidence')
    for name in sorted(set(checks['sources']) | set(m['assembly_sha256'])):
        include(name,'implementation')
    shutil.copyfile(OUT/'manifest.json',WORK/'tested-build-manifest.json')
    include('tested-build-manifest.json','evidence')
    m.update(offline_verified=True,hardware_verified=False,verified_at=now(),tested_build_manifest_sha256=tested,
             installer_sha256=MGR7,expected_prior_receipt_sha256=REC6,
             offline_evidence={name:digest(WORK/name) for name in evidence})
    write(OUT/'manifest.json',m)
    files={p.relative_to(OUT).as_posix():digest(p) for p in sorted(OUT.rglob('*')) if p.is_file()}
    frozen=dict(manifest_sha256=digest(OUT/'manifest.json'),tested_build_manifest_sha256=tested,frozen_at=now(),files=files)
    write(OUT/'FROZEN.json',frozen)
    shutil.copyfile(OUT/'manifest.json',WORK/'release-manifest.json')
    print('Frozen R7',frozen['manifest_sha256'],len(files),'files')


def package():
    frozen=read(OUT/'FROZEN.json')
    formal=read(WORK/'operator-review/operator-final-verification.json')
    assert formal['passed'] and not formal['actual_device_access'] and not formal['installed']
    assert frozen['manifest_sha256']==digest(OUT/'manifest.json')==formal['manifest_sha256']
    assert digest(OUT/'FROZEN.json')==formal['frozen_sha256'] and formal['manager_sha256']==MGR7
    assert digest(WORK/'operator-review/installer-r7-operator-results.json')==formal['operator_report_sha256']
    assert formal['source_receipt_sha256']==REC6 and formal['operator_cases']==13 and not formal['historical_reads']
    extras=['operator-review/installer-r7-operator-results.json','operator-review/operator-final-verification.json']
    paths={n:OUT/n for n in frozen['files']}
    paths['FROZEN.json']=OUT/'FROZEN.json'
    paths.update({'formal-validation/'+Path(n).name:WORK/n for n in extras})
    identities={n:digest(p) for n,p in paths.items()}
    assert all(identities[n]==v for n,v in frozen['files'].items())
    assert sum(Path(n).suffix.lower()=='.ips' for n in paths)==4
    DEST.mkdir(exist_ok=True,parents=True)
    archive=DEST/'RE4-CRM-P3R7-offline-verified.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for n,p in sorted(paths.items()):
            z.write(p,'RE4-CRM-P3R7/'+n)
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for n,identity in identities.items():
            assert sha(z.read('RE4-CRM-P3R7/'+n))==identity,n
    result=dict(id='RE4-CRM-P3R7',manifest_sha256=frozen['manifest_sha256'],archive=str(archive),zip_sha256=digest(archive),
                bytes=archive.stat().st_size,installed=False,hardware_verified=False,offline_verified=True,
                previous_receipt_sha256=REC6,formal_verification_sha256=digest(WORK/extras[-1]))
    write(WORK/'release.json',result)
    print(result)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--package',action='store_true')
    (package if p.parse_args().package else prepare)()
