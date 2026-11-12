from pathlib import Path
from datetime import datetime,timezone,timedelta
import hashlib,json,shutil,zipfile
from build_patch import build,OUT,O
sha=lambda b:hashlib.sha256(b).hexdigest()
def read(n):return json.loads((O/n).read_text(encoding='utf-8-sig'))
m=build()
checks=['input-continuation-results.json','p2-preservation-results.json','camera-p3-local-check.json',
        'aim-dispatch-results.json','aim-movement-test-results.json','aim-anchor-results.json',
        'gyro-sdk-results.json','gyro-integrated-main-results.json','gyro-liveness-review.json','installer-p3-results.json','installer-p3-ps51-results.json']
r={n:read(n) for n in checks}
assert r['input-continuation-results.json']['passed']==162
assert r['p2-preservation-results.json']['passed'] is True
assert r['p2-preservation-results.json']['code_sha256']==m['modules'][0]['code_sha256']
for name,h in r['p2-preservation-results.json']['assembly_sha256'].items():assert sha((O/name).read_bytes())==h
assert len(r['camera-p3-local-check.json']['cases'])==16
assert r['aim-dispatch-results.json']['total']==264714
assert not r['aim-dispatch-results.json']['source_changed_during_run']
for name,h in r['aim-dispatch-results.json']['source_hashes'].items():assert sha((O/name).read_text().encode())==h
assert r['aim-movement-test-results.json']['passed']==584
assert r['aim-anchor-results.json']['paired_frame_cases']==6480
assert r['aim-anchor-results.json']['moving_code_sha256']==sha((O/'aim-movement-code.bin').read_bytes())
assert r['gyro-integrated-main-results.json']['passed'] is True and r['gyro-integrated-main-results.json']['cases']==258
assert r['gyro-integrated-main-results.json']['code_sha256']==m['modules'][0]['code_sha256']
for name,h in r['gyro-integrated-main-results.json']['source_hashes'].items():assert sha((O/name).read_bytes())==h
assert r['installer-p3-results.json']['passed'] is True and r['installer-p3-results.json']['count']>=40
assert r['installer-p3-results.json']['installer_sha256']==sha((O/'manage-crm-p3.ps1').read_bytes())
# Preserve the byte-identical, hardware-verified fallback.
p2=Path(r'D:\RE4\mods\crm-p2\82C2A04A21D3E0B850F273D4149C9003.ips')
assert sha(p2.read_bytes())=='46bba21a66d8de6331751fbfeab9d20b79461a7a0952d6276a35e7339f75433e'
m['offline_verified']=True;m['status']='integrated candidate; offline checks passed; not deployed or hardware verified'
m['verified_at']=datetime.now(timezone(timedelta(hours=8))).isoformat()
m['offline_evidence']={n:sha((O/n).read_bytes()) for n in checks}
m['installer_sha256']=sha((O/'manage-crm-p3.ps1').read_bytes())
(OUT/'manifest.json').write_text(json.dumps(m,indent=2)+'\n',encoding='utf-8')
for n in ('manage-crm-p3.ps1','RELEASE-NOTES.txt','TEST-CHECKLIST.txt'):shutil.copyfile(O/n,OUT/n)
implementation=OUT/'implementation';evidence=OUT/'evidence'
implementation.mkdir(exist_ok=True);evidence.mkdir(exist_ok=True)
for n in m['assembly_sha256']:shutil.copyfile(O/n,implementation/n)
for n in ('asm_util.py','build_layout.py','build_patch.py','generate_input_sdk.py','compact_input.py',
          'test_input_continuation.py','test_p2_preservation.py','aim-dispatch-test.py','aim-movement-test.py','aim-anchor-test.py',
          'gyro-sdk-test.py','gyro-main-test.py','camera-p3-local-check.py','test_installer_p3.ps1'):
    shutil.copyfile(O/n,implementation/n)
for n in checks+['gyro-storage-audit.txt','gyro-storage-scan.json','gyro-modules.json','camera-pose-design.txt',
                 'moving-aim-design.txt','installer-p3-review.txt','input-live-audit.json',
                 'aim-dispatch-review.txt','aim-review-evidence.asm.txt']:
    shutil.copyfile(O/n,evidence/n)
delivery=Path(r'C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs')
delivery.mkdir(exist_ok=True,parents=True)
archive=delivery/'RE4-CRM-P3-offline-verified.zip'
with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
    for f in sorted(OUT.rglob('*')):
        if f.is_file():z.write(f,'RE4-CRM-P3/'+str(f.relative_to(OUT)).replace('\\','/'))
with zipfile.ZipFile(archive) as z:assert z.testzip() is None
summary={'status':m['status'],'archive':str(archive),'zip_sha256':sha(archive.read_bytes()),'zip_bytes':archive.stat().st_size,
         'modules':[{k:x[k] for k in ('name','patch_file','patch_size','patch_sha256')} for x in m['modules']],
         'installer_sha256':m['installer_sha256'],'offline_verified':True,'hardware_verified':False}
(O/'release.json').write_text(json.dumps(summary,indent=2)+'\n')
(delivery/'RE4-CRM-P3-STATUS.txt').write_text('CRM-P3集成候选：离线检查通过，尚未部署或实机验证。\n'+json.dumps(summary,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
print(json.dumps(summary,indent=2))
