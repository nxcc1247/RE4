"""Pin the frozen R8 bundle and the exact installed R7 transaction."""
import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path

ROOT=Path(r'D:\RE4');R7=ROOT/'work/codex/crm-p3-r7';R8=ROOT/'work/codex/crm-p3-r8'
MAN7='188aca52aa2d3d02678887cbb32861c459c727312667df14c72338384d069acf'
MGR7='406429fc07d2d6633c1edd4787cac10efa0f687ce469a8f37069605c59dc19d1'
FROZEN7='b17990c7d7c64c76a9e7939bd345dd23555f15c76279db4d588a856b9bcf59c9'
MGR8='6e700d57e0f17829c3f25c0f6d0a19348f0abce536d50e94182bfb300a859376'
REC7='75cf55210690b1a626547eb2c04083c8869b1e9dc758fe00702f81e20c0a43c9'
TX7='b3204944b31746c499cc21d8dac70361'

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):return json.loads(path.read_text('utf-8-sig'))

def verify_bundle(bundle,id_,manager):
    manifest=bundle/'manifest.json';frozen=bundle/'FROZEN.json';m=read(manifest);index=read(frozen)
    assert m['id']==id_ and m['offline_verified'] is True and not m.get('test_fixture_only')
    assert m['schema_version']==1 and m['title_id']=='010099A00BC1E000'
    assert m['installer_sha256']==manager==sha(bundle/'manage-crm-p3.ps1')
    assert len(m['modules'])==4 and {r['name']for r in m['modules']}=={'main','sdk','subsdk0','rtld'}
    for name in ('manifest.json','manage-crm-p3.ps1',*(r['patch_file'] for r in m['modules'])):assert name in index['files']
    for name,digest in index['files'].items():
        file=(bundle/name).resolve();assert file.is_relative_to(bundle.resolve()) and sha(file)==digest,name
    identity=sha(manifest);assert index['manifest_sha256']==identity
    return m,identity,sha(frozen)

def make_plan(bundle,operator,output):
    m,identity,freeze=verify_bundle(bundle,'RE4-CRM-P3R8',MGR8)
    prev=ROOT/'mods/crm-p3-r7';r7,old_id,old_freeze=verify_bundle(prev,'RE4-CRM-P3R7',MGR7)
    assert (old_id,old_freeze)==(MAN7,FROZEN7)
    records=R7/'deployments';receipt=records/'20261106-172116-b2a7ee94/receipt.json'
    assert Path((records/'latest-receipt.txt').read_text('utf-8-sig').strip()).resolve()==receipt.resolve()
    assert sha(receipt)==REC7
    r=read(receipt);assert r['Id']==TX7 and r['State']=='installed-and-readback-verified' and r['Bundle']==r7['id'] and r['ManifestSHA256']==MAN7
    assert len(r['Modules'])==4 and all(any(e['Name']==w['name'] and e['File']==w['patch_file'] and e['Bytes']==w['patch_size'] and e['SHA256']==w['patch_sha256']for e in r['Modules'])for w in r7['modules'])
    plan=dict(version=m['id'],bundle=str(bundle.resolve()),manifest_sha256=identity,frozen_sha256=freeze,installer_sha256=MGR8,operator_sha256=sha(operator),
              previous_bundle=str(prev.resolve()),previous_manifest_sha256=MAN7,previous_installer_sha256=MGR7,previous_frozen_sha256=FROZEN7,
              previous_records=str(records.resolve()),previous_receipt=str(receipt.resolve()),previous_receipt_sha256=REC7,previous_transaction=TX7)
    if not output.exists():
        with tempfile.TemporaryDirectory(dir=output.parent) as stage:
            ready=Path(stage)/'plan.json';ready.write_text(json.dumps(plan,indent=2)+'\n',encoding='utf-8')
            try:os.link(ready,output)
            except FileExistsError:pass
    if read(output)!=plan:raise FileExistsError('Another plan owns '+str(output))
    return plan

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--bundle',type=Path,default=ROOT/'mods/crm-p3-r8');p.add_argument('--operator',type=Path,default=R8/'deploy_r8_session.ps1');p.add_argument('--out',type=Path,default=R8/'deployment-plan.json')
    args=p.parse_args();result=make_plan(args.bundle,args.operator,args.out);print(json.dumps(dict(manifest_sha256=result['manifest_sha256'],plan_sha256=sha(args.out),device_access=False)))
