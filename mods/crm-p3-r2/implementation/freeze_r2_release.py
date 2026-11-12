"""Freeze verified R2 bytes; package only after production upgrade preflight. No device access."""
from pathlib import Path
from datetime import datetime,timezone,timedelta
import hashlib,json,shutil,zipfile,sys
from build_patch import build,O,OUT
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda n:json.loads((O/n).read_text(encoding='utf-8-sig'))
CHECKS=['input-continuation-results.json','p2-preservation-results.json','camera-r2-integration-results.json',
 'orbit-framing-results.json','r2-integration-review.json','aim-dispatch-results.json','gyro-sdk-results.json',
 'gyro-integrated-main-results.json','native-aim-core-results.json','reload-native-results.json',
 'reload-integrated-results.json','space-differential-results.json','installer-p3-results.json',
 'camera-state-scan.json','inherited-evidence.json']
SCRIPTS=['asm_util.py','build_layout.py','build_patch.py','freeze_r2_release.py','test_input_continuation.py',
 'test_p2_preservation.py','camera-r2-integration-test.py','orbit-framing-test.py','orbit-framing-evidence.py',
 'orbit-framing.S','aim-dispatch-test.py','gyro-sdk-test.py','gyro-main-test.py','native-aim-core-test.py',
 'reload-native-test.py','reload-native-evidence.py','reload-integrated-test.py','reload-gate-candidate.S',
 'input-reset-review-test.py','space-differential.py','space-prepare.py','space-shared-main.S','space-gyro-main.S',
 'space-aim-subsdk.S','space-asm_util.py','test_installer_p3.ps1','test_upgrade_r1_r2.ps1','test_installer_preflight.ps1']
SUPPORT=['orbit-framing-design.txt','orbit-framing-evidence.json','reload-state-design.txt',
 'reload-native-evidence.json','reload-gate-diff.txt','r2-integration-review.txt','space-plan.json',
 'space-plan.txt','space-candidates.json','pitch-design.txt','follow-design.txt','gyro-modules.json',
 'baseline-source.json','gyro-storage-scan.json']

def inherited():
    specs=[
      ('r1-pitch-local-check.json','crm-p3-r1','pitch-local-check.json',['pitch-sdk.S','pitch-mainbridge.S'],
       'Unchanged pitch helpers only; compact gate and bridges freshly tested in R2'),
      ('r1-follow-results.json','crm-p3-r1','follow-results.json',['follow-subsdk.S','follow-sdk-bridge.S'],
       'Unchanged follow helper; R2 orbit composition separately tested'),
      ('p3-aim-movement-test-results.json','crm-p3','aim-movement-test-results.json',['moving-aim.S'],
       'Unchanged displacement math; revised gate freshly tested in R2'),
      ('p3-aim-anchor-results.json','crm-p3','aim-anchor-results.json',['moving-aim.S'],
       'Original hook placement and native accumulation analysis; no old gate acceptance inherited')]
    evidence={}
    for target,folder,name,files,scope in specs:
        prior=O.parent/folder;sources={}
        for file in files:
            assert sha(O/file)==sha(prior/file),file
            sources[file]=sha(O/file)
        p=prior/name
        evidence[target]=dict(path=str(p),sha256=sha(p),sources=sources,scope=scope)
    pitch=json.loads(Path(evidence['r1-pitch-local-check.json']['path']).read_text(encoding='utf-8'))
    assert pitch['case_count']==32 and pitch['game_calls']==1048
    for n,h in pitch['source_sha256'].items():assert sha(O/n)==h,n
    follow=json.loads(Path(evidence['r1-follow-results.json']['path']).read_text(encoding='utf-8'))
    assert follow['cases_passed']==3586
    result=dict(kind='Explicitly inherited unchanged helpers; R2 composition freshly tested',evidence=evidence,
      not_inherited=['R1 framing','Prior gate acceptance','Any hardware acceptance'])
    (O/'inherited-evidence.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')

def prepare():
    assert not (OUT/'FROZEN.json').exists(),'Already frozen; do not rewrite a tested production manifest'
    inherited();m=build();r={n:read(n) for n in CHECKS}
    expected={x['name']:x['code_sha256'] for x in m['modules']}
    assert r['input-continuation-results.json']['passed']==162
    for n in ('p2-preservation-results.json','camera-r2-integration-results.json',
              'native-aim-core-results.json','reload-integrated-results.json'):
        assert r[n]['passed'] is True and r[n]['module_sha256']==expected,n
    assert r['camera-r2-integration-results.json']['composed_frames']==626
    assert r['native-aim-core-results.json']['native_core_calls']==648
    for n,h in r['p2-preservation-results.json']['assembly_sha256'].items():assert sha(O/n)==h,n
    review=r['r2-integration-review.json']
    assert review['passed'] and not review['blocking_findings']
    assert review['script_sha256']==sha(O/'input-reset-review-test.py')
    for n,h in review['source_sha256'].items():assert sha(O/n)==h,n
    for n,e in review['modules'].items():assert e['sha256']==expected[n] and e['source_binary_exact'],n
    orbit=r['orbit-framing-results.json']
    assert orbit['passed'] and orbit['executed_cases']==39192
    assert orbit['source_sha256']==sha(O/'orbit-framing.S')
    assert (O/'framing-main.S').read_text()==(O/'orbit-framing.S').read_text()
    aim=r['aim-dispatch-results.json']
    assert aim['total']==264970 and not aim['source_changed_during_run']
    for n,h in aim['source_hashes'].items():assert hashlib.sha256((O/n).read_text().encode()).hexdigest()==h,n
    gyro=r['gyro-integrated-main-results.json']
    assert gyro['passed'] and gyro['cases']==258 and gyro['code_sha256']==expected['main']
    for n,h in gyro['source_hashes'].items():assert sha(O/n)==h,n
    assert r['gyro-sdk-results.json']['passed'] and r['gyro-sdk-results.json']['cases']==68
    assert r['reload-native-results.json']['gate_instruction_cases']==525464
    assert r['reload-native-results.json']['native_reload_transition_cases']==128
    assert r['reload-integrated-results.json']['paired_predicate_cases']==2359296
    assert r['reload-integrated-results.json']['native_reload_producer_move_cases']==144
    assert r['reload-integrated-results.json']['native_completion_producer_move_cases']==16
    assert r['space-differential-results.json']['passed'] and r['space-differential-results.json']['total']==19700
    for actual in ('shared-main.S','gyro-main.S','asm_util.py'):assert sha(O/actual)==sha(O/('space-'+actual)),actual
    installer=r['installer-p3-results.json']
    assert installer['passed'] and installer['count']==67 and installer['installer_sha256']==sha(O/'manage-crm-p3.ps1')
    for name,ran in r['camera-state-scan.json']['main']['ranges'].items():
        assert ran['all_zero'] and not any(ran[k] for k in ('symbol_hits','relocation_hits','pointer_hits','pc_relative_hits','bounded_adrp_hits')),name
    assert sha(Path(r'D:\RE4\mods\crm-p2\82C2A04A21D3E0B850F273D4149C9003.ips'))=='46bba21a66d8de6331751fbfeab9d20b79461a7a0952d6276a35e7339f75433e'
    m.update(offline_verified=True,hardware_verified=False,
      status='Integrated camera, aim and reload revision; offline verified; hardware pending',
      verified_at=datetime.now(timezone(timedelta(hours=8))).isoformat(),
      offline_evidence={n:sha(O/n) for n in CHECKS},installer_sha256=sha(O/'manage-crm-p3.ps1'),
      verification_scripts={n:sha(O/n) for n in SCRIPTS})
    (OUT/'manifest.json').write_text(json.dumps(m,indent=2)+'\n',encoding='utf-8')
    for n in ('manage-crm-p3.ps1','RELEASE-NOTES.txt','TEST-CHECKLIST.txt'):shutil.copyfile(O/n,OUT/n)
    for sub in ('implementation','evidence'):(OUT/sub).mkdir(exist_ok=True)
    for n in list(m['assembly_sha256'])+SCRIPTS:shutil.copyfile(O/n,OUT/'implementation'/n)
    for n in CHECKS+SUPPORT:shutil.copyfile(O/n,OUT/'evidence'/n)
    for n,e in r['inherited-evidence.json']['evidence'].items():
        assert sha(Path(e['path']))==e['sha256']
        shutil.copyfile(e['path'],OUT/'evidence'/n)
    frozen={'manifest_sha256':sha(OUT/'manifest.json'),
      'files':{p.relative_to(OUT).as_posix():sha(p) for p in sorted(OUT.rglob('*')) if p.is_file()}}
    (OUT/'FROZEN.json').write_text(json.dumps(frozen,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'status':m['status'],'manifest':str(OUT/'manifest.json'),'manifest_sha256':frozen['manifest_sha256'],
      'modules':[{k:x[k] for k in ('name','patch_size','patch_sha256')} for x in m['modules']]},indent=2))

def package():
    m=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))
    frozen=json.loads((OUT/'FROZEN.json').read_text(encoding='utf-8'))
    for n,h in frozen['files'].items():assert sha(OUT/n)==h,n
    for n,h in m['assembly_sha256'].items():assert sha(O/n)==h,n
    for n,h in m['verification_scripts'].items():assert sha(O/n)==h,n
    for n,h in m['offline_evidence'].items():assert sha(O/n)==h,n
    upgrade=read('upgrade-r1-r2-results.json');preflight=read('installer-r2-preflight-results.json')
    assert upgrade['Passed'] and upgrade['R2ProductionBytesTested'] and not upgrade['TestFixtureOnly']
    assert upgrade['RealCOMCalls']==0 and not upgrade['RealDeviceAccess']
    assert len(upgrade['Cases'])==2 and all(x['Passed'] for x in upgrade['Cases'])
    identities=upgrade['SourceIdentities']
    assert any(x['SHA256']==sha(OUT/'manifest.json') for x in identities)
    assert any(x['SHA256']==m['installer_sha256'] for x in identities)
    assert preflight['Passed'] and preflight['ManifestSHA256']==sha(OUT/'manifest.json')
    assert preflight['InstallerSHA256']==m['installer_sha256']
    for n in ('upgrade-r1-r2-results.json','installer-r2-preflight-results.json'):shutil.copyfile(O/n,OUT/'evidence'/n)
    delivery=Path(r'C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs');delivery.mkdir(exist_ok=True)
    archive=delivery/'RE4-CRM-P3R2-offline-verified.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(OUT.rglob('*')):
            if p.is_file():z.write(p,'RE4-CRM-P3R2/'+p.relative_to(OUT).as_posix())
    with zipfile.ZipFile(archive) as z:assert z.testzip() is None
    result=dict(status=m['status'],archive=str(archive),zip_bytes=archive.stat().st_size,zip_sha256=sha(archive),
      manifest_sha256=sha(OUT/'manifest.json'),installer_sha256=m['installer_sha256'],modules=m['modules'],
      offline_verified=True,hardware_verified=False,upgrade_report_sha256=sha(O/'upgrade-r1-r2-results.json'))
    (O/'release.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    (delivery/'RE4-CRM-P3R2-STATUS.txt').write_text('CRM-P3R2 相机、移动瞄准与移动换弹整合候选：离线通过，尚未部署或实机确认。\n'+json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='modules'},indent=2))

if __name__=='__main__':(package if '--package' in sys.argv else prepare)()
