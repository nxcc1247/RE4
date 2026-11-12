from pathlib import Path
from datetime import datetime
import hashlib,json,shutil,zipfile,sys
from build_patch import build,O,OUT
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda n:json.loads((O/n).read_text(encoding='utf-8-sig'))
CHECKS=['input-continuation-results.json','p2-preservation-results.json','camera-r1-integration-results.json',
        'pitch-local-check.json','framing-results.json','follow-results.json','r1-integration-review.json',
        'aim-dispatch-results.json','gyro-sdk-results.json','gyro-integrated-main-results.json',
        'installer-p3-results.json','camera-state-scan.json','inherited-evidence.json']

def prepare():
    m=build();r={n:read(n) for n in CHECKS}
    expected={x['name']:x['code_sha256'] for x in m['modules']}
    assert r['input-continuation-results.json']['passed']==162
    for n in ('p2-preservation-results.json','camera-r1-integration-results.json'):
        assert r[n]['passed'] is True and r[n]['module_sha256']==expected,n
    for n,h in r['p2-preservation-results.json']['assembly_sha256'].items():assert sha(O/n)==h,n
    assert r['pitch-local-check.json']['case_count']==32 and r['pitch-local-check.json']['game_calls']==1048
    for n,h in r['pitch-local-check.json']['source_sha256'].items():assert sha(O/n)==h,n
    assert r['r1-integration-review.json']['passed'] and not r['r1-integration-review.json']['blocking_findings']
    for n,e in r['r1-integration-review.json']['modules'].items():assert e['sha256']==expected[n] and e['source_binary_exact']
    assert r['framing-results.json']['passed'] is True and r['framing-results.json']['executed_cases']==1713
    assert r['framing-results.json']['source_sha256']==sha(O/'framing-main.S')
    assert r['follow-results.json']['cases_passed']==3586
    assert r['aim-dispatch-results.json']['total']==264714 and not r['aim-dispatch-results.json']['source_changed_during_run']
    for n,h in r['aim-dispatch-results.json']['source_hashes'].items():
        assert hashlib.sha256((O/n).read_text().encode()).hexdigest()==h,n
    assert r['gyro-integrated-main-results.json']['passed'] is True and r['gyro-integrated-main-results.json']['cases']==258
    assert r['gyro-integrated-main-results.json']['code_sha256']==expected['main']
    for n,h in r['gyro-integrated-main-results.json']['source_hashes'].items():assert sha(O/n)==h,n
    assert r['installer-p3-results.json']['passed'] is True and r['installer-p3-results.json']['count']==67
    assert r['installer-p3-results.json']['installer_sha256']==sha(O/'manage-crm-p3.ps1')
    for name,ran in r['camera-state-scan.json']['main']['ranges'].items():
        assert ran['all_zero'] and not any(ran[k] for k in ('symbol_hits','relocation_hits','pointer_hits','pc_relative_hits','bounded_adrp_hits')),name
    for n,h in r['inherited-evidence.json']['sources'].items():assert sha(O/n)==h,n
    assert sha(Path(r'D:\RE4\mods\crm-p2\82C2A04A21D3E0B850F273D4149C9003.ips'))=='46bba21a66d8de6331751fbfeab9d20b79461a7a0952d6276a35e7339f75433e'
    m.update(offline_verified=True,hardware_verified=False,status='Camera revision candidate; offline verified; hardware pending',
             verified_at=datetime.now().astimezone().isoformat(),offline_evidence={n:sha(O/n) for n in CHECKS},
             installer_sha256=sha(O/'manage-crm-p3.ps1'))
    (OUT/'manifest.json').write_text(json.dumps(m,indent=2)+'\n',encoding='utf-8')
    for n in ('manage-crm-p3.ps1','RELEASE-NOTES.txt','TEST-CHECKLIST.txt'):shutil.copyfile(O/n,OUT/n)
    for sub in ('implementation','evidence'):(OUT/sub).mkdir(exist_ok=True)
    for n in m['assembly_sha256']:shutil.copyfile(O/n,OUT/'implementation'/n)
    for n in ['asm_util.py','build_layout.py','build_patch.py','freeze_release.py','test_input_continuation.py',
              'test_p2_preservation.py','camera-r1-integration-test.py','pitch-local-check.py','framing-test.py',
              'follow-test.py','aim-dispatch-test.py','gyro-sdk-test.py','gyro-main-test.py','test_installer_p3.ps1']:
        shutil.copyfile(O/n,OUT/'implementation'/n)
    for n in CHECKS+['pitch-design.txt','framing-design.txt','follow-design.txt','gyro-modules.json']:
        shutil.copyfile(O/n,OUT/'evidence'/n)
    for n,e in r['inherited-evidence.json']['evidence'].items():
        assert sha(Path(e['path']))==e['sha256']
        shutil.copyfile(e['path'],OUT/'evidence'/('p3-inherited-'+n))
    print(json.dumps({'status':m['status'],'manifest':str(OUT/'manifest.json'),'manifest_sha256':sha(OUT/'manifest.json'),
                      'modules':[{k:x[k] for k in ('name','patch_size','patch_sha256')} for x in m['modules']]},indent=2))

def package():
    m=json.loads((OUT/'manifest.json').read_text())
    for x in m['modules']:assert sha(OUT/x['patch_file'])==x['patch_sha256']
    for n,h in m['assembly_sha256'].items():assert sha(O/n)==h
    for n,h in m['offline_evidence'].items():assert sha(OUT/'evidence'/n)==h
    # Review script gained reporting metadata after the immutable evidence copy;
    # retain the original and supply its final replay report with the script.
    review=read('r1-integration-review.json')
    frozen_review=json.loads((OUT/'evidence/r1-integration-review.json').read_text())
    assert {k:v for k,v in review.items() if k!='script_sha256'}=={k:v for k,v in frozen_review.items() if k!='script_sha256'}
    assert review['script_sha256']==sha(O/'input-reset-review-test.py')
    shutil.copyfile(O/'r1-integration-review.json',OUT/'evidence/r1-integration-review-final.json')
    assert sha(OUT/'manage-crm-p3.ps1')==m['installer_sha256']
    upgrade=read('upgrade-p3-r1-results.json');preflight=read('installer-r1-preflight-results.json')
    assert upgrade['Passed'] and upgrade['R1ProductionBytesTested'] and not upgrade['TestFixtureOnly']
    assert upgrade['RealCOMCalls']==0 and not upgrade['RealDeviceAccess']
    assert len(upgrade['Cases'])==2 and all(x['Passed'] for x in upgrade['Cases'])
    identities=upgrade['SourceIdentities']
    assert any(x['SHA256']==sha(OUT/'manifest.json') for x in identities)
    assert any(x['SHA256']==m['installer_sha256'] for x in identities)
    assert preflight['Passed'] and preflight['ManifestSHA256']==sha(OUT/'manifest.json') and preflight['InstallerSHA256']==m['installer_sha256']
    # Production manifest remains frozen while upgrade/PS5 preflight are tested.
    for n in ('upgrade-p3-r1-results.json','installer-r1-preflight-results.json'):
        assert (O/n).exists(),n
        shutil.copyfile(O/n,OUT/'evidence'/n)
    for n in ('test_upgrade_p3_r1.ps1','test_installer_preflight.ps1','input-reset-review-test.py','r1-integration-review.txt','freeze_release.py'):
        if (O/n).exists():shutil.copyfile(O/n,OUT/'implementation'/n)
    delivery=Path(r'C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs');delivery.mkdir(exist_ok=True)
    archive=delivery/'RE4-CRM-P3R1-offline-verified.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(OUT.rglob('*')):
            if p.is_file():z.write(p,'RE4-CRM-P3R1/'+p.relative_to(OUT).as_posix())
    with zipfile.ZipFile(archive) as z:assert z.testzip() is None
    result={'status':m['status'],'archive':str(archive),'zip_bytes':archive.stat().st_size,'zip_sha256':sha(archive),
            'manifest_sha256':sha(OUT/'manifest.json'),'installer_sha256':m['installer_sha256'],
            'modules':m['modules'],'offline_verified':True,'hardware_verified':False,
            'upgrade_report_sha256':sha(O/'upgrade-p3-r1-results.json')}
    (O/'release.json').write_text(json.dumps(result,indent=2)+'\n')
    (delivery/'RE4-CRM-P3R1-STATUS.txt').write_text('CRM-P3R1 追随视角修订候选：离线通过，尚未部署或实机确认。\n'+json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='modules'},indent=2))

if __name__=='__main__':
    (package if '--package' in sys.argv else prepare)()
