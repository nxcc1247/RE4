"""Archive completed hardware feedback and exact final deployment, without device I/O."""
from pathlib import Path
from datetime import datetime,timezone,timedelta
import hashlib,json,shutil,zipfile

here=Path(__file__).resolve().parent
bundle=Path(r'D:\RE4\mods\crm-p2')
outputs=Path(r'C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs')
verified=here/'deployments/20261105-195437-6c0c4223'
final=here/'deployments/20261105-201348-68b78aaa'
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
m=read(bundle/'manifest.json'); progress=read(verified/'hardware-test-progress.json')
receipt=read(final/'receipt.json'); status=read(final/'post-install-status.json')
expected='46bba21a66d8de6331751fbfeab9d20b79461a7a0952d6276a35e7339f75433e'
assert expected==m['patch_sha256']==progress['patch_sha256']==receipt['PatchSHA256']==sha(bundle/m['patch_file'])
assert progress['overall_hardware_verification_complete'] and len(progress['steps'])==5
assert all(s['status']=='passed_user_report' for s in progress['steps'])
assert receipt['State']=='installed-and-readback-verified'
active=[s for s in status if s['Active']]
assert len(active)==1 and active[0]['Kind']=='CRM-P2' and active[0]['SHA256']==expected
assert sha(bundle/'manage-crm.ps1')==m['installer_sha256']
for name,digest in m['assembly_sha256'].items():
    assert sha(here/name)==digest==sha(bundle/'source'/name)
assert read(here/'integration-results.json')['code_sha256']==m['code_sha256']
m.update(hardware_verified=True,status='planned gameplay and rollback checks passed; identical P2 reinstalled and readback verified',
         hardware_verification_scope=progress['verification_scope'],
         hardware_evidence='evidence/hardware-test-progress.json',
         final_deployment_id=receipt['Id'],final_installed_at=receipt['InstalledAt'],
         released_at=datetime.now(timezone(timedelta(hours=8))).isoformat())
(bundle/'manifest.json').write_text(json.dumps(m,indent=2)+'\n',encoding='utf-8')
evidence=bundle/'evidence'
for origin,name in ((verified/'hardware-test-progress.json','hardware-test-progress.json'),
                    (verified/'post-rollback-status.json','rollback-status.json'),
                    (verified/'receipt.json','verification-transaction-receipt.json'),
                    (final/'post-install-status.json','final-install-status.json'),
                    (final/'receipt.json','final-install-receipt.json')):
    shutil.copy2(origin,evidence/name)
checksums='\n'.join(f'{sha(p)}  {p.relative_to(bundle).as_posix()}' for p in sorted(bundle.rglob('*')) if p.is_file() and p.name!='SHA256SUMS.txt')+'\n'
(bundle/'SHA256SUMS.txt').write_text(checksums,encoding='utf-8')
archive=outputs/'RE4-CRM-P2-verified.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for p in sorted(bundle.rglob('*')):
        if p.is_file():z.write(p,'RE4-CRM-P2/'+p.relative_to(bundle).as_posix())
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    for p in bundle.rglob('*'):
        if p.is_file():assert z.read('RE4-CRM-P2/'+p.relative_to(bundle).as_posix())==p.read_bytes()
shutil.copy2(bundle/'VERIFICATION.txt',outputs/'RE4-CRM-P2-VERIFICATION.txt')
shutil.copy2(bundle/'README.txt',outputs/'RE4-CRM-P2-README.txt')
result={'archive':str(archive),'archive_sha256':sha(archive),'patch_sha256':expected,
        'hardware_verified':True,'scope':m['hardware_verification_scope'],'final_deployment_id':receipt['Id']}
(here/'final-release.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2))
