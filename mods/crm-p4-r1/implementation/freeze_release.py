"""Seal verified P4R1 files before testing its installer, then export those same bytes."""
import argparse
import json
import shutil
import zipfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

from prepare_workspace import WORK, OUT, BUNDLE, BASE_ID, R8_ID, BASE_INDEX, read, sha
from prepare_p4r1_plan import MGR_P4R1, REC9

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
    binding=data.get('actual_package',data.get('r8_actual_package',data))
    assert binding['manifest_sha256']==manifest_hash,name
    assert binding.get('patch_sha256',binding.get('module_patch_sha256',binding.get('ips_sha256')))==patches,name
    script=data.get('script_sha256',data.get('runner_sha256',binding.get('script_sha256')))
    assert script==digest(WORK/runner),(name,runner)
    if runner=='gyro-review/gyro_actual.py':
        for f,expected in data['source_hashes'].items():
            assert Path(f).name==f and digest(WORK/'gyro-review'/f)==expected,(name,f)
    if runner.startswith('aim-review/hand-') and 'fixture_sha256' in data:
        assert digest(WORK/'aim-review/hand10.py')==data['fixture_sha256'],name
        assert digest(WORK/'aim-review/serial_cases.py')==data['serial_helper_sha256'],name
    if runner in ('knife-review/knife-p4r1-check.py','view-review/framing-p4r1-check.py'):
        assert data['scope']=='full' and data['state']=='complete' and all(data['checks'].values()),name
        for source,identity in data['dependencies'].items():
            item=Path(source).resolve()
            assert item.is_relative_to(WORK.parents[2]) and digest(item)==identity,(name,source)
    if 'actual_ips' in data:
        assert data['actual_ips'] is True,name


def prepare():
    assert not (OUT/'FROZEN.json').exists()
    checks=read(WORK/'release-checks.json')
    tested=digest(OUT/'manifest.json')
    m=read(OUT/'manifest.json')
    assert tested==checks['tested_manifest_sha256'] and not m['offline_verified'] and m['id']=='RE4-CRM-P4R1'
    assert m['previous_manifest_sha256']==BASE_ID==digest(BUNDLE/'manifest.json')
    assert BASE_INDEX==digest(BUNDLE/'FROZEN.json')
    hashes={r['name']:r['patch_sha256'] for r in m['modules']}
    assert len(hashes)==4
    for row in m['modules']:
        assert digest(OUT/row['patch_file'])==row['patch_sha256']
    for name,h in m['assembly_sha256'].items():
        assert digest(WORK/name)==h,name
    assert digest(WORK/'manage-crm-p4r1.ps1')==MGR_P4R1
    for n in ('manage-crm-p4r1.ps1','prepare_p4r1_plan.py','deploy_p4r1_session.ps1'):
        assert digest(WORK/n)==digest(WORK/'operator-review'/n),n
    for name,runner in checks['actual_reports'].items():
        verify_report(name,runner,tested,hashes)
        assert runner in checks['sources'],runner
    for name in ('proof9-aim/aim-r9-actual-results.json','proof9-aim/aim-r9-boundary-actual-results.json',
                 'proof9-view/view-r9-actual.json',
                 'variant-results.json','lower-review/lower-right-actual.json','view-entry-results.json',
                 'legacy-aim/aim-r8-actual-results.json','legacy-aim/shot-r8-actual-results.json',
                 'legacy-aim/aim-guard-r8-actual-results.json'):
        assert name in checks['actual_reports'],name
    for name in ('interaction-review/action-look-results.json','aim-review/hand-actual-results.json','aim-review/hand-firing-actual-results.json','aim-review/hand-screen-actual-results.json',
                 'view-review/framing-p4r1-actual.json','knife-review/knife-p4r1-actual.json',
                 'gyro-review/gyro-p4r1-actual-results.json','gyro-review/costume-p4r1-actual-results.json'):
        assert name in checks['actual_reports'],name
    display=read(WORK/'view-entry-results.json')
    variants=read(WORK/'variant-results.json')
    previous=read(WORK/'variant-r8-baseline.json')
    assert previous['actual_package']['manifest_sha256']==R8_ID
    assert previous['script_sha256']==variants['script_sha256']==digest(WORK/'variant-full-test.py')
    assert previous['actor_runner_sha256']==variants['actor_runner_sha256']==digest(WORK/'proof9-aim/pose9.py')
    models={r['key'] for r in variants['cases']}
    assert models=={'wep01','wep02','wep04','wep05','wep06','wep07','wep08','wep33','wep48','wep11'}
    assert models=={r['key'] for r in previous['cases']}
    optical=read(WORK/'proof9-view/view-r9-actual.json')
    assert optical['state']=='complete' and optical['scope']=='full' and all(optical['checks'].values())
    assert optical['r8_reference']['manifest_sha256']==R8_ID
    assert optical['view_candidate_sha256']==digest(WORK/'changes/aim-view.S')
    assert optical['gun_source_sha256']==digest(WORK/'changes/aim-r8-main.S')
    assert optical['full_frame_runner_sha256']==digest(WORK/'proof9-aim/pose9.py')
    assert optical['paired_runner_sha256']==digest(WORK/'proof9-view/paired-view.py')
    assert {r['gun'] for r in display['cases']}=={'wep01','wep07','wep11'}
    assert {r['base'] for r in display['cases']}=={'0x7100000000','0x100000000'}
    assert {r['mode'] for r in display['cases']}=={10,17}
    manual=read(WORK/'lower-review/lower-right-actual.json')
    assert manual['state']=='complete' and all(manual['checks'].values())
    policy=read(WORK/'sprint-hud-results.json')
    assert len(policy['cases'])==6 and policy['hud_original_bl']=='cecaf797'
    assert policy['baseline'][0]['auto_trigger_seconds']==1 and all(c['auto_trigger_seconds'] is None for c in policy['cases'])
    for n in ('reticle-main.S','preview-r6-main.S','camera-r4-auto.S'):
        assert n not in m['assembly_sha256']
    assert digest(WORK/'r4-islands.json')==m['r4_islands']['map_sha256']
    assert digest(WORK/'p4r1-state-scan.json')==m['state_audit_sha256']
    for source in (WORK/'changes').glob('*.S'):
        assert sha(source.read_bytes())==m['assembly_sha256'][source.name],source
    for n in ('manage-crm-p4r1.ps1','RELEASE-NOTES.txt','TEST-CHECKLIST.txt'):
        shutil.copyfile(WORK/n,OUT/n)
    evidence=list(checks['actual_reports'])+checks['support']+['release-checks.json']
    for name in sorted(set(evidence)):
        include(name,'evidence')
    for name in sorted(set(checks['sources']) | set(m['assembly_sha256'])):
        include(name,'implementation')
    shutil.copyfile(OUT/'manifest.json',WORK/'tested-build-manifest.json')
    include('tested-build-manifest.json','evidence')
    m.update(offline_verified=True,hardware_verified=False,verified_at=now(),tested_build_manifest_sha256=tested,
             installer_sha256=MGR_P4R1,expected_prior_receipt_sha256=REC9,
             offline_evidence={name:digest(WORK/name) for name in evidence})
    write(OUT/'manifest.json',m)
    files={p.relative_to(OUT).as_posix():digest(p) for p in sorted(OUT.rglob('*')) if p.is_file()}
    allowed={'manifest.json','manage-crm-p4r1.ps1','RELEASE-NOTES.txt','TEST-CHECKLIST.txt',
             'evidence/tested-build-manifest.json'} | {r['patch_file'] for r in m['modules']}
    allowed.update('implementation/'+n for n in set(checks['sources'])|set(m['assembly_sha256']))
    allowed.update('evidence/'+n for n in evidence)
    assert set(files)==allowed,sorted(set(files)^allowed)
    frozen=dict(manifest_sha256=digest(OUT/'manifest.json'),tested_build_manifest_sha256=tested,frozen_at=now(),files=files)
    write(OUT/'FROZEN.json',frozen)
    shutil.copyfile(OUT/'manifest.json',WORK/'release-manifest.json')
    print('Frozen P4R1',frozen['manifest_sha256'],len(files),'files')


def package():
    frozen=read(OUT/'FROZEN.json')
    formal=read(WORK/'operator-review/operator-final-verification.json')
    assert formal['passed'] and not formal['actual_device_access'] and not formal['installed']
    assert frozen['manifest_sha256']==digest(OUT/'manifest.json')==formal['manifest_sha256']
    assert digest(OUT/'FROZEN.json')==formal['frozen_sha256'] and formal['manager_sha256']==MGR_P4R1
    assert digest(WORK/'operator-review/installer-p4r1-operator-results.json')==formal['formal_operator_report_sha256']
    assert formal['source_receipt_sha256']==REC9 and formal['formal_cases']==14 and not formal['historical_reads']
    assert formal['direct_rollback_files']==4 and formal['earlier_chain_restores_r8_r7_r6_and_five_original']
    extras=['operator-review/installer-p4r1-operator-results.json','operator-review/operator-final-verification.json']
    paths={n:OUT/n for n in frozen['files']}
    paths['FROZEN.json']=OUT/'FROZEN.json'
    paths.update({'formal-validation/'+Path(n).name:WORK/n for n in extras})
    identities={n:digest(p) for n,p in paths.items()}
    assert all(identities[n]==v for n,v in frozen['files'].items())
    assert sum(Path(n).suffix.lower()=='.ips' for n in paths)==4
    DEST.mkdir(exist_ok=True,parents=True)
    archive=DEST/'RE4-CRM-P4R1-offline-verified.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for n,p in sorted(paths.items()):
            z.write(p,'RE4-CRM-P4R1/'+n)
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for n,identity in identities.items():
            assert sha(z.read('RE4-CRM-P4R1/'+n))==identity,n
    result=dict(id='RE4-CRM-P4R1',manifest_sha256=frozen['manifest_sha256'],archive=str(archive),zip_sha256=digest(archive),
                bytes=archive.stat().st_size,installed=False,hardware_verified=False,offline_verified=True,
                previous_receipt_sha256=REC9,formal_verification_sha256=digest(WORK/extras[-1]))
    write(WORK/'release.json',result)
    print(result)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--package',action='store_true')
    (package if p.parse_args().package else prepare)()
