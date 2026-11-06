"""Pin the frozen R9 bundle and the exact installed R8 transaction."""
import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path

ROOT=Path(r'D:\RE4');R8=ROOT/'work/codex/crm-p3-r8';R9=ROOT/'work/codex/crm-p3-r9'
MAN8='d9b6b7ac0488c753e76721f4881929a01fa77c10bf9adbc51339cd139482885b'
MGR8='6e700d57e0f17829c3f25c0f6d0a19348f0abce536d50e94182bfb300a859376'
FROZEN8='c3e1ea18c6c6530e21c3adf6be575166547ba32ee3c3884088abc793b49d3518'
MGR9='909cea8af72741a3bfd079a24295d040588caaae8584beb40627033ef0c90e21'
REC8='445c90a8186cd170c5f453fe5480b5804f15e058954cb270c309dfe609b655f0'
TX8='f14598bd08c6454faae99177566eabbe'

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
    m,identity,freeze=verify_bundle(bundle,'RE4-CRM-P3R9',MGR9)
    prev=ROOT/'mods/crm-p3-r8';r8,old_id,old_freeze=verify_bundle(prev,'RE4-CRM-P3R8',MGR8)
    assert (old_id,old_freeze)==(MAN8,FROZEN8)
    records=R8/'deployments';receipt=records/'20261106-193047-2bda1f0f/receipt.json'
    assert Path((records/'latest-receipt.txt').read_text('utf-8-sig').strip()).resolve()==receipt.resolve()
    assert sha(receipt)==REC8
    r=read(receipt);assert r['Id']==TX8 and r['State']=='installed-and-readback-verified' and r['Bundle']==r8['id'] and r['ManifestSHA256']==MAN8
    assert len(r['Modules'])==4 and all(any(e['Name']==w['name'] and e['File']==w['patch_file'] and e['Bytes']==w['patch_size'] and e['SHA256']==w['patch_sha256']for e in r['Modules'])for w in r8['modules'])
    plan=dict(version=m['id'],bundle=str(bundle.resolve()),manifest_sha256=identity,frozen_sha256=freeze,installer_sha256=MGR9,operator_sha256=sha(operator),
              previous_bundle=str(prev.resolve()),previous_manifest_sha256=MAN8,previous_installer_sha256=MGR8,previous_frozen_sha256=FROZEN8,
              previous_records=str(records.resolve()),previous_receipt=str(receipt.resolve()),previous_receipt_sha256=REC8,previous_transaction=TX8)
    if not output.exists():
        with tempfile.TemporaryDirectory(dir=output.parent) as stage:
            ready=Path(stage)/'plan.json';ready.write_text(json.dumps(plan,indent=2)+'\n',encoding='utf-8')
            try:os.link(ready,output)
            except FileExistsError:pass
    if read(output)!=plan:raise FileExistsError('Another plan owns '+str(output))
    return plan

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--bundle',type=Path,default=ROOT/'mods/crm-p3-r9');p.add_argument('--operator',type=Path,default=R9/'deploy_r9_session.ps1');p.add_argument('--out',type=Path,default=R9/'deployment-plan.json')
    args=p.parse_args();result=make_plan(args.bundle,args.operator,args.out);print(json.dumps(dict(manifest_sha256=result['manifest_sha256'],plan_sha256=sha(args.out),device_access=False)))
