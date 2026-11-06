"""Bind the frozen R6 package and current R5 receipt into a local deployment plan."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(r'D:\RE4')
R5 = ROOT/'work/codex/crm-p3-r5'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_text(encoding='utf-8-sig'))


def make_plan(bundle, operator, output):
    manager = bundle/'manage-crm-p3.ps1'
    manifest = bundle/'manifest.json'
    frozen = bundle/'FROZEN.json'
    old_manifest = ROOT/'mods/crm-p3-r5/manifest.json'
    old_manager = R5/'manage-r5-active-files.ps1'
    old_records = R5/'deployments'
    receipt = Path((old_records/'latest-receipt.txt').read_text(encoding='utf-8-sig').strip())
    old = read(receipt)
    m = read(manifest)
    index = read(frozen)
    assert receipt.resolve().is_relative_to(old_records.resolve())
    assert sha(receipt)=='af5b333fc9e6e45f7b98ac658316d763c33e02e5f031c27992f075e496ab7f38'
    assert old['Id']=='83e088d3c04543108a859cb696b1b772' and old['State']=='installed-and-readback-verified'
    assert sha(old_manifest)==old['ManifestSHA256']=='9ac541bb765070344140bcbf96d6fed3fcd52cf5546e106f423130863c28b4fb'
    assert sha(old_manager)=='c1e40aa5af085125592f10e89f5ddb59ee6d28b22c09e0d925ec97e621419134'
    assert len(old['Baseline'])==5 and len(old['Modules'])==4
    assert m['id']=='RE4-CRM-P3R6' and m['offline_verified'] is True and not m.get('test_fixture_only')
    assert m['installer_sha256']==sha(manager)=='92d8c3a20edc4dc96738fc2a3e09499c4f973bfa7fe108a7e9a0f1416c023a89'
    assert {x['name'] for x in m['modules']}=={'rtld','main','sdk','subsdk0'}
    for n in ('manifest.json','manage-crm-p3.ps1',*(x['patch_file'] for x in m['modules'])):
        assert index['files'][n]==sha(bundle/n),n
    assert index['manifest_sha256']==sha(manifest)
    for n,h in index['files'].items():
        p=(bundle/n).resolve()
        assert p.is_relative_to(bundle.resolve()) and sha(p)==h,n
    plan=dict(version=m['id'],bundle=str(bundle.resolve()),manifest_sha256=sha(manifest),frozen_sha256=sha(frozen),
              installer_sha256=sha(manager),operator_sha256=sha(operator),previous_manifest=str(old_manifest),
              previous_active_manager=str(old_manager),previous_records=str(old_records),previous_receipt=str(receipt),
              previous_receipt_sha256=sha(receipt),previous_transaction=old['Id'])
    if output.exists() and read(output)!=plan:
        raise FileExistsError('Another plan already exists at '+str(output))
    output.write_text(json.dumps(plan,indent=2)+'\n',encoding='utf-8')
    return plan


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle',type=Path,default=ROOT/'mods/crm-p3-r6')
    parser.add_argument('--operator',type=Path,default=ROOT/'work/codex/crm-p3-r6/deploy_r6_session.ps1')
    parser.add_argument('--out',type=Path,default=ROOT/'work/codex/crm-p3-r6/deployment-plan.json')
    args=parser.parse_args()
    result=make_plan(args.bundle,args.operator,args.out)
    print(json.dumps({'plan':str(args.out),'plan_sha256':sha(args.out),'manifest_sha256':result['manifest_sha256'],'device_access':False}))
