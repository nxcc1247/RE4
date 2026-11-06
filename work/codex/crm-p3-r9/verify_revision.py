"""Run release regressions from the four IPS and collect their exact identities."""
import argparse
import json
import os
import shlex
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from freeze_release import verify_report
from prepare_workspace import WORK, OUT, read, sha

# Report, runner and optional arguments. Tests without a report produced from
# the current four patches and the exact runner bytes fail the release gate.
CASES=(
    ('package-check.json','check_package.py',''),
    ('input-r6-actual-results.json','input-r6-actual-test.py',''),
    ('loader-r6-actual-results.json','loader-r6-actual-test.py',''),
    ('islands-r6-actual-results.json','islands-r6-actual-test.py',''),
    ('transition-r6-actual-results.json','transition-r6-actual-test.py',''),
    ('camera-actions-results.json','camera-actions-test.py',''),
    ('clutter-r6-results.json','clutter-r6-test.py',''),
    ('sprint-hud-results.json','sprint-hud-test.py',''),
    ('radial-review/right-r6-camera-actual-results.json','radial-review/right-r6-camera-actual-test.py',''),
    ('y-review/y-camera-actual-results.json','y-review/y-camera-proof.py','--actual'),
    ('y-review/r-route-actual-results.json','y-review/r-route-proof.py','--actual'),
    ('y-review/camera-actions-audit-final.json','y-review/camera-actions-audit.py','--check --out camera-actions-audit-final.json'),
    ('y-review/vault-room-race-final.json','y-review/vault-room-race-proof.py','--out vault-room-race-final.json'),
    ('weapons-review/weapon-actual-results.json','weapons-review/test_weapon_candidate.py','--actual'),
    ('weapons-review/weapon-ammo-actual-results.json','weapons-review/test_weapon_ammo.py','--actual'),
    ('weapons-review/weapon-layer-actual-results.json','weapons-review/test_weapon_layer.py',''),
    ('lower-review/lower-right-actual.json','lower-review/lower-right-proof.py','--actual'),
    ('legacy-aim/aim-r8-actual-results.json','legacy-aim/aim-r8-test.py','--actual'),
    ('legacy-aim/shot-r8-actual-results.json','legacy-aim/aim-r8-shot-test.py','--actual'),
    ('legacy-aim/aim-guard-r8-actual-results.json','legacy-aim/aim-r8-guards-test.py','--actual'),
    ('view-entry-results.json','view-entry-test.py',''),
    ('variant-results.json','variant-full-test.py',''),
    ('aim-review/aim-r9-actual-results.json','aim-review/aim-r9-test.py','--actual'),
    ('aim-review/aim-r9-boundary-actual-results.json','aim-review/aim-r9-boundary-test.py','--actual'),
    ('view-review/view-r9-actual.json','view-review/view-r9-check.py','--actual'),
)
SOURCES=(
    'asm_util.py','build_ground_islands.py','build_layout.py','build_patch.py',
    'build_r4_islands.py','integration.py','release-loader.py','release_metadata_r9.py',
    'manage-crm-p3.ps1','deploy_r9_session.ps1','prepare_r9_plan.py','prepare_workspace.py',
    'freeze_release.py','verify_revision.py','read_variant_assets.py','aim-review/pose9.py','view-review/paired-view.py',
    'radial-review/right-r6-radial-test.py','radial-review/right-r6-radial.S',
    'weapons-review/inspect_weapons.py','y-review/camera-y-classifier.S','y-review/route-r-buttons.S',
    'lower-review/lower-motion-probe.py','legacy-aim/first-pitch-probe.py','legacy-aim/integrate-aim.py',
    'legacy-aim/aim-r8-main.S','operator-review/manage-crm-p3.ps1','operator-review/deploy_r9_session.ps1',
    'operator-review/prepare_r9_plan.py','operator-review/test_r9_operator.ps1','operator-review/test_chain_r9.ps1','operator-review/verify_r9_release.py',
)
SUPPORT=(
    'VIDEO-FINDINGS.md','r8-state-scan.json','layout.json','ground-islands.json','r4-islands.json',
    'integrated-main-symbols.json','integrated-sdk-symbols.json','integrated-subsdk0-symbols.json',
    'integrated-rtld-symbols.json','operator-review/R9-OPERATOR.txt','variant-r8-baseline.json',
    'variant-review/assets/weapon-resource-verification.json',
)
def run_case(case):
    report,runner,args=case
    logs=WORK/'regression-logs'
    logs.mkdir(exist_ok=True)
    logfile=logs/(runner.replace('/','_')+'.log')
    env={**os.environ,'PYTHONUTF8':'1','PYTHONIOENCODING':'utf-8'}
    with logfile.open('w',encoding='utf-8') as stream:
        rc=subprocess.run([sys.executable,str(WORK/runner),*shlex.split(args)],cwd=WORK,env=env,
                          stdout=stream,stderr=subprocess.STDOUT).returncode
    if rc:
        raise RuntimeError(f'{runner} failed ({rc}).\n'+logfile.read_text(encoding='utf-8')[-1800:])
    verify_report(report,runner,identity,hashes)
    print('PASS',runner,flush=True)

def collect():
    for name,runner,_ in CASES:
        verify_report(name,runner,identity,hashes)
    assert sha((OUT/'manifest.json').read_bytes())==identity
    assert (WORK/'changes/aim-r8-main.S').read_bytes()==(WORK/'legacy-aim/aim-r8-main.S').read_bytes()
    assert (WORK/'changes/aim-r8-main.S').read_bytes()==(WORK/'aim-review/aim-r8-main.S').read_bytes()
    assert (WORK/'changes/aim-view.S').read_bytes()==(WORK/'view-review/aim-view.S').read_bytes()
    names={s for s in SOURCES} | {case[1] for case in CASES}
    names.update('changes/'+path.name for path in (WORK/'changes').glob('*.S'))
    names.update(('view-review/aim-view.S','aim-review/aim-r8-main.S'))
    checks=dict(tested_manifest_sha256=identity,actual_reports={n:r for n,r,_ in CASES},
                sources=sorted(names),support=sorted(SUPPORT))
    (WORK/'release-checks.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8')
    print('Verified',len(CASES),'package-bound reports',identity)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--collect',action='store_true',help='Validate existing completed results only')
    p.add_argument('--jobs',type=int,default=3)
    args=p.parse_args()
    assert 1<=args.jobs<=6
    manifest=read(OUT/'manifest.json')
    assert not manifest['offline_verified'] and not (OUT/'FROZEN.json').exists()
    identity=sha((OUT/'manifest.json').read_bytes())
    hashes={row['name']:row['patch_sha256'] for row in manifest['modules']}
    if not args.collect:
        with ThreadPoolExecutor(max_workers=args.jobs) as executor:
            list(executor.map(run_case,CASES))
    collect()
