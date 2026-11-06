"""Pin the frozen P4R1 bundle and the exact installed R9 transaction."""
import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path

ROOT=Path(r'D:\RE4');R9=ROOT/'work/codex/crm-p3-r9';P4R1=ROOT/'work/codex/crm-p4-r1'
MAN9='81b70fe8ef4d3aa8378e2053b07a1e6beba321eabc9ac690b0fed940ad68319b'
MGR9='909cea8af72741a3bfd079a24295d040588caaae8584beb40627033ef0c90e21'
FROZEN9='37c25a3e841ec25300145f4c98f0b1b72762fb934a4e9b890eb729e29651a11c'
MGR_P4R1='1c06fde49f345dd9685ba6ae0aa85282650f0c58d021690bc2990fda526df288'
REC9='55b4604bb67f9fec5ec335d72b0e380b15a6ef29360fda98965d557aacaad1b5'
TX9='86ae520b91a042cea003b95fbf4551b8'

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):return json.loads(path.read_text('utf-8-sig'))

def verify_bundle(bundle,id_,manager):
    manifest=bundle/'manifest.json';frozen=bundle/'FROZEN.json';m=read(manifest);index=read(frozen)
    assert m['id']==id_ and m['offline_verified'] is True and not m.get('test_fixture_only')
    assert m['schema_version']==1 and m['title_id']=='010099A00BC1E000'
    manager_name='manage-crm-p4r1.ps1' if id_=='RE4-CRM-P4R1' else 'manage-crm-p3.ps1'
    assert m['installer_sha256']==manager==sha(bundle/manager_name)
    assert len(m['modules'])==4 and {r['name']for r in m['modules']}=={'main','sdk','subsdk0','rtld'}
    for name in ('manifest.json',manager_name,*(r['patch_file'] for r in m['modules'])):assert name in index['files']
    for name,digest in index['files'].items():
        file=(bundle/name).resolve();assert file.is_relative_to(bundle.resolve()) and sha(file)==digest,name
    identity=sha(manifest);assert index['manifest_sha256']==identity
    return m,identity,sha(frozen)

def make_plan(bundle,operator,output):
    m,identity,freeze=verify_bundle(bundle,'RE4-CRM-P4R1',MGR_P4R1)
    prev=ROOT/'mods/crm-p3-r9';r9,old_id,old_freeze=verify_bundle(prev,'RE4-CRM-P3R9',MGR9)
    assert (old_id,old_freeze)==(MAN9,FROZEN9)
    records=R9/'deployments';receipt=records/'20261106-205844-4b4d14c9/receipt.json'
    assert Path((records/'latest-receipt.txt').read_text('utf-8-sig').strip()).resolve()==receipt.resolve()
    assert sha(receipt)==REC9
    r=read(receipt);assert r['Id']==TX9 and r['State']=='installed-and-readback-verified' and r['Bundle']==r9['id'] and r['ManifestSHA256']==MAN9
    assert len(r['Modules'])==4 and all(any(e['Name']==w['name'] and e['File']==w['patch_file'] and e['Bytes']==w['patch_size'] and e['SHA256']==w['patch_sha256']for e in r['Modules'])for w in r9['modules'])
    plan=dict(version=m['id'],bundle=str(bundle.resolve()),manifest_sha256=identity,frozen_sha256=freeze,installer_sha256=MGR_P4R1,operator_sha256=sha(operator),
              previous_bundle=str(prev.resolve()),previous_manifest_sha256=MAN9,previous_installer_sha256=MGR9,previous_frozen_sha256=FROZEN9,
              previous_records=str(records.resolve()),previous_receipt=str(receipt.resolve()),previous_receipt_sha256=REC9,previous_transaction=TX9)
    if not output.exists():
        with tempfile.TemporaryDirectory(dir=output.parent) as stage:
            ready=Path(stage)/'plan.json';ready.write_text(json.dumps(plan,indent=2)+'\n',encoding='utf-8')
            try:os.link(ready,output)
            except FileExistsError:pass
    if read(output)!=plan:raise FileExistsError('Another plan owns '+str(output))
    return plan

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--bundle',type=Path,default=ROOT/'mods/crm-p4-r1');p.add_argument('--operator',type=Path,default=P4R1/'deploy_p4r1_session.ps1');p.add_argument('--out',type=Path,default=P4R1/'deployment-plan.json')
    args=p.parse_args();result=make_plan(args.bundle,args.operator,args.out);print(json.dumps(dict(manifest_sha256=result['manifest_sha256'],plan_sha256=sha(args.out),device_access=False)))
