"""Pin the frozen R7 package, installed R6 transaction and five-file fallback."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT=Path(r'D:\RE4'); R6=ROOT/'work/codex/crm-p3-r6'; R7=ROOT/'work/codex/crm-p3-r7'
MAN6='7ae7cc5c46e33e281b60107b9581e0f386c7839acbe835d05dbf02625b931f3d'
MGR6='92d8c3a20edc4dc96738fc2a3e09499c4f973bfa7fe108a7e9a0f1416c023a89'
MGR7='406429fc07d2d6633c1edd4787cac10efa0f687ce469a8f37069605c59dc19d1'
REC6='dd4c7f4c666302c0163e224ab51cd57223766e501ea16068534879dd2e679287'
REC5='af5b333fc9e6e45f7b98ac658316d763c33e02e5f031c27992f075e496ab7f38'
TX6='352405ead43542b1965e39a708dfd8a2'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_text('utf-8-sig'))

def verify_bundle(bundle,version,managerhash):
    manifest=bundle/'manifest.json';m=read(manifest);frozen=bundle/'FROZEN.json';index=read(frozen)
    assert m['id']==version and m['offline_verified'] is True and not m.get('test_fixture_only')
    assert m['installer_sha256']==managerhash==sha(bundle/'manage-crm-p3.ps1')
    assert {mod['name'] for mod in m['modules']}=={'main','rtld','sdk','subsdk0'} and len(m['modules'])==4
    for name in ('manifest.json','manage-crm-p3.ps1',*(r['patch_file'] for r in m['modules'])):
        assert name in index['files']
    for name,digest in index['files'].items():
        path=(bundle/name).resolve();assert path.is_relative_to(bundle.resolve()) and sha(path)==digest,name
    assert index['manifest_sha256']==sha(manifest)
    return m,sha(manifest),sha(frozen)

def make_plan(bundle,operator,output):
    m,identity,freeze=verify_bundle(bundle,'RE4-CRM-P3R7',MGR7)
    previous=ROOT/'mods/crm-p3-r6';old,oldid,freeze6=verify_bundle(previous,'RE4-CRM-P3R6',MGR6)
    assert oldid==MAN6
    records=R6/'deployments';receipt=records/'20261106-152056-f7ba10a0/receipt.json'
    saved=output.parent/'upgrades/from-r6/r6-original-receipt.json'
    ref=saved if saved.is_file() else receipt
    assert sha(ref)==REC6
    if not saved.exists():assert Path((records/'latest-receipt.txt').read_text('utf-8-sig').strip()).resolve()==receipt.resolve()
    original=read(ref);assert original['Id']==TX6 and original['ManifestSHA256']==MAN6 and original['State']=='installed-and-readback-verified'
    assert len(original['Baseline'])==5 and len(original['Modules'])==4
    baseline=R6/'upgrades/from-r5/r5-original-receipt.json';assert sha(baseline)==REC5
    plan=dict(version=m['id'],bundle=str(bundle.resolve()),manifest_sha256=identity,frozen_sha256=freeze,installer_sha256=MGR7,
              operator_sha256=sha(operator),previous_bundle=str(previous.resolve()),previous_frozen_sha256=freeze6,
              previous_manifest_sha256=oldid,previous_installer_sha256=MGR6,previous_records=str(records.resolve()),
              previous_receipt=str(receipt.resolve()),previous_receipt_sha256=REC6,previous_transaction=TX6,
              five_baseline_receipt=str(baseline.resolve()),five_baseline_receipt_sha256=REC5)
    if output.exists():
        if read(output)!=plan:raise FileExistsError('Different plan already exists at '+str(output))
    else:
        with output.open('x',encoding='utf-8') as out:out.write(json.dumps(plan,indent=2)+'\n')
    return plan

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--bundle',type=Path,default=ROOT/'mods/crm-p3-r7');p.add_argument('--operator',type=Path,default=R7/'deploy_r7_session.ps1');p.add_argument('--out',type=Path,default=R7/'deployment-plan.json')
    a=p.parse_args();result=make_plan(a.bundle,a.operator,a.out);print(json.dumps(dict(manifest_sha256=result['manifest_sha256'],plan_sha256=sha(a.out),device_access=False)))
