"""Bind the tested R3 payloads to evidence, then package after production upgrade checks.

Never rebuild, access a device, or copy game binaries/resources into the release.
"""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import hashlib, json, shutil, struct, sys, zipfile

O = Path(__file__).parent
OUT = Path(r'D:\RE4\mods\crm-p3-r3')
DELIVERY = Path(r'C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda n: json.loads((O/n).read_text(encoding='utf-8-sig'))
write = lambda p, v: p.write_text(json.dumps(v, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
now = lambda: datetime.now(timezone(timedelta(hours=8))).isoformat()
CHECKS = [
 'input-r3-integrated-results.json', 'camera-r3-fourmodule-results.json', 'integrated-layer-r3-results.json',
 'aim-dispatch-results.json', 'native-aim-core-results.json', 'gyro-integrated-main-results.json',
 'gyro-sdk-results.json', 'islands-r3-review-results.json', 'ground-islands-native/ground-r3-heel-results.json',
 'ground-r3-review-results.json', 'anim-r3-asm-results.json', 'anim-r3-assets-verification.json',
 'moving-r3-compact-results.json', 'moving-r3-compact-anchor-results.json', 'moving-r3-compact-gate-proof.json',
 'rtld-r3-native-results.json', 'rtld-r3-audit.json', 'layer-state-scan.json', 'installer-r3-results.json',
 'orbit-r3-standalone-results.json', 'camera-r3-evidence.json', 'artifact-r3-review.json',
 'tested-build-manifest.json']
SCRIPTS = [
 'asm_util.py','build_layout.py','build_patch.py','build_ground_islands.py','freeze_r3_release.py','freeze_release.py',
 'input-r3-integrated-test.py','camera-r3-fourmodule-test.py','camera-r3-simulation.py',
 'camera-r3-fourmodule-report.py','integrated-layer-r3-test.py','anim-r3-native-fixture.py','anim-r3-asm-test.py',
 'anim-r3-layer.S','aim-dispatch-test.py','native-aim-core-test.py','gyro-main-test.py','gyro-sdk-test.py',
 'islands-r3-review-test.py','ground-r3-heel-test.py','ground-r3-review-test.py','ground-r3-native-test.py',
 'ground-r3-heel-candidate.S','moving-r3-compact-test.py','moving-r3-compact.S','moving-r3-compact-anchor-test.py',
 'moving-r3-compact-gate-proof.py','moving-r3-compact-gate-candidate.S','moving-r3-compact-islands-audit.py',
 'moving-r3-compact-islands-whitelist.py','rtld-r3-audit.py','rtld-r3-native-test.py','audit_layer_state_r3.py',
 'orbit-r3-standalone-test.py','orbit-r3-standalone.S','camera-r3-upright.S','camera-r3-postcollision.S',
 'camera-r3-follow.S','installer-r3-tests.ps1','installer-r3-upgrade-test.ps1','installer-r3-preflight.ps1']
SUPPORT = [
 'input-r3-integrated-report.txt','camera-r3-fourmodule-review.txt','camera-r3-design.txt','anim-r3-design.txt',
 'ground-r3-review.txt','ground-r3-review.json','islands-r3-review-report.txt','moving-r3-compact-report.txt',
 'rtld-r3-design.txt','installer-r3-review.txt','installer-r3-review.json',
 'ground-islands.json','moving-r3-compact-islands-audit.json','moving-r3-compact-islands-whitelist.json',
 'modules-r3.json','gyro-modules.json','camera-state-scan.json','gyro-storage-scan.json']

def copy(source, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, dest)

def audit_payloads(m):
    """Parse IPS32 independently and compare original bytes, every change and caves."""
    originals = {'main': Path(r'D:\RE4\game\main_102_flat.bin'),
                 'sdk': O.parent/'crm-p3/gyro-sdk-flat.bin',
                 'subsdk0': O.parent/'crm-p3/gyro-subsdk0-flat.bin', 'rtld': O/'rtld-r3-flat.bin'}
    results = []
    for mod in m['modules']:
        name = mod['name']; original = originals[name].read_bytes()
        assert sha(originals[name]) == mod['source_flat_sha256'], name
        nso = Path(r'D:\RE4\game\upd_exefs')/name
        assert sha(nso) == mod['source_nso_sha256']
        assert nso.read_bytes()[0x40:0x60].hex().upper() == mod['module_id']
        patch_path = OUT/mod['patch_file']; patch = patch_path.read_bytes()
        assert len(patch) == mod['patch_size'] and sha(patch_path) == mod['patch_sha256']
        assert patch[:5] == b'IPS32' and patch[-4:] == b'EEOF'
        pos = 5; applied = bytearray(original); spans = []
        while pos < len(patch)-4:
            offset, size = struct.unpack_from('>IH', patch, pos); pos += 6
            if size:
                data = patch[pos:pos+size]; assert len(data) == size; pos += size
            else:
                count, value = struct.unpack_from('>HB', patch, pos); pos += 3
                assert count; data = bytes([value])*count
            address = offset-0x100
            assert 0 <= address and address+len(data) <= len(original)
            assert all(address+len(data) <= a or b <= address for a,b in spans), 'overlap'
            spans.append((address,address+len(data)))
            applied[address:address+len(data)] = data
        assert pos == len(patch)-4
        covered = bytearray(len(original)); change_spans = []
        for change in mod['changes']:
            a = int(change['flat'],16); b = a+change['bytes']
            assert all(b <= lo or hi <= a for lo,hi in change_spans), 'change overlap'
            change_spans.append((a,b)); covered[a:b] = bytes([1])*(b-a)
            assert hashlib.sha256(original[a:b]).hexdigest() == change['original_sha256']
            assert hashlib.sha256(applied[a:b]).hexdigest() == change['new_sha256']
        assert all(any(a <= lo and hi <= b for a,b in change_spans) for lo,hi in spans)
        assert all(x == y or covered[i] for i,(x,y) in enumerate(zip(original,applied)))
        a,b = int(mod['code_start'],16),int(mod['code_end'],16)
        assert bytes(applied[a:b]) == (O/f'integrated-{name}.bin').read_bytes()
        assert sha(O/f'integrated-{name}.bin') == mod['code_sha256']
        results.append(dict(name=name, records=len(spans), declared_changes=len(change_spans),
                            patch_sha256=mod['patch_sha256'], code_sha256=mod['code_sha256']))
    assert {x['name'] for x in results} == {'main','sdk','subsdk0','rtld'}
    for name,digest in m['assembly_sha256'].items(): assert sha(O/name) == digest, name
    islands = read('ground-islands.json')
    assert sha(O/'ground-islands.json') == m['ground_islands']['map_sha256']
    ground = read('ground-islands-native/ground-r3-heel-results.json')
    joined = b''.join(bytes.fromhex(x['new_hex']) for x in islands['chunks'])
    assert len(joined) == 524 and hashlib.sha256(joined).hexdigest() == ground['code_sha256']
    return dict(passed=True, checked_at=now(), original_bytes_outside_changes_preserved=True,
                original_module_identities_verified=True, overlapping_records=False,
                source_hashes_verified=True, modules=results, ground_islands_verified=True,
                tested_manifest_sha256=sha(OUT/'manifest.json'))

def check_evidence(m):
    expected = {x['name']:x['code_sha256'] for x in m['modules']}
    patches = {x['name']:x['patch_sha256'] for x in m['modules']}
    inp = read('input-r3-integrated-results.json')
    assert inp['status'] == 'PASS' and inp['actual_IPS_applied'] and not inp['rebuilt']
    assert inp['module_code_sha256'] == expected and inp['module_patch_sha256'] == patches
    assert inp['counts']['input'] == 2470 and inp['counts']['entry'] == 512
    camera = read('camera-r3-fourmodule-results.json')
    assert camera['passed'] and camera['module_sha256'] == expected and camera['paired_frames'] == 2432
    assert camera['script_sha256'] == sha(O/'camera-r3-fourmodule-test.py')
    for n,h in camera['source_sha256'].items(): assert sha(O/n) == h, n
    layer = read('integrated-layer-r3-results.json')
    assert layer['passed'] and layer['trajectory_cases'] == 72 and len(layer['gates']) == 16
    assert layer['test_sha256'] == sha(O/'integrated-layer-r3-test.py')
    assert layer['fixture_sha256'] == sha(O/'anim-r3-native-fixture.py')
    for path,h in layer['production_sha256'].items(): assert sha(Path(path)) == h, path
    core = read('native-aim-core-results.json')
    assert core['passed'] and core['native_core_calls'] == 648
    assert core['module_sha256'] == {k:v for k,v in expected.items() if k!='rtld'}
    aim = read('aim-dispatch-results.json')
    assert aim['total'] == 264970 and not aim['source_changed_during_run']
    for n,h in aim['source_hashes'].items():
        assert hashlib.sha256((O/n).read_text(encoding='utf-8').encode()).hexdigest() == h, n
    gyro = read('gyro-integrated-main-results.json')
    assert gyro['passed'] and gyro['cases'] == 258 and gyro['code_sha256'] == expected['main']
    for n,h in gyro['source_hashes'].items():
        if n in m['assembly_sha256']: assert sha(O/n) == h, n
    assert read('gyro-sdk-results.json')['cases'] == 68 and read('gyro-sdk-results.json')['passed']
    islands = read('islands-r3-review-results.json')
    assert islands['status'] == 'PASS' and not islands['blockers'] and islands['paired_native_cases'] == 1810
    for n,h in islands['source_and_artifact_hashes'].items(): assert sha(O/n) == h, n
    ground = read('ground-islands-native/ground-r3-heel-results.json')
    assert ground['passed'] and ground['cases'] == 85 and not ground['regressions']
    anim = read('anim-r3-asm-results.json')
    assert anim['passed'] and anim['cases'] == 227 and anim['source_sha256'] == sha(O/'layer-rtld.S')
    assert read('layer-state-scan.json')['passed']
    assert read('rtld-r3-native-results.json')['passed']
    installer = read('installer-r3-results.json')
    assert installer['passed'] and installer['count'] == 91
    assert installer['installer_sha256'] == sha(O/'manage-crm-p3.ps1')
    assert sha(Path(r'D:\RE4\mods\crm-p3-r2\manifest.json')) == '773aa4b0a5a0f0cee8e5af4c447b9978c0f43cdb459657ad66a2bc14b1c2f8f6'
    assert sha(Path(r'D:\RE4\mods\crm-p3-r2\manage-crm-p3.ps1')) == 'f8c41d02238b9ed786945ef8e65bbf36a15f896b934df882164387ff3900c2bf'

def prepare():
    assert not (OUT/'FROZEN.json').exists() and not (OUT/'PREPARED.json').exists(), 'Already prepared; never rewrite tested release'
    m = json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))
    assert m['id'] == 'RE4-CRM-P3R3' and not m['offline_verified'] and not m['hardware_verified']
    check_evidence(m)
    audit = audit_payloads(m)
    write(O/'artifact-r3-review.json',audit)
    copy(OUT/'manifest.json',O/'tested-build-manifest.json')
    m['limits'] = [s for s in m['limits'] if not s.startswith(('Full-body calculation','Nominal no-lag','Native reload timing'))]
    m['limits'] += [
      'Higher framing keeps a body-relative orbit pivot; feet and extreme pitch can leave frame. No full-body visibility guarantee.',
      'Heel support is a mirrored-toe proxy, not the shoe mesh; some flat poses receive small lifts. Real stairs require hardware confirmation.',
      'Native reload timing/ammunition/upper-body motion are retained; lower-body locomotion is blended.',
      'Animation resource coverage is PL00/WEP04 primary context; other weapon/costume combinations and secondary upper-body blends need hardware tests.',
      'B cancels the sprint latch even when native reload is unavailable; press L3 again while moving to restart sprint.'
    ]
    m.update(offline_verified=True, hardware_verified=False,
      status='Integrated R3 offline verified; device installation and hardware acceptance pending',
      verified_at=now(), tested_build_manifest_sha256=sha(O/'tested-build-manifest.json'),
      offline_evidence={n:sha(O/n) for n in CHECKS},
      installer_sha256=sha(O/'manage-crm-p3.ps1'),
      verification_scripts={n:sha(O/n) for n in SCRIPTS},
      controls={'reload':'B, including walking without held aim', 'sprint':'Press L3 while moving; center left stick to end',
                'sprint_reset':'Aim, B, menu/event gate invalidation; press L3 again to resume', 'menu_B':'Native back/cancel retained'})
    write(OUT/'manifest.json',m)
    for n in ('manage-crm-p3.ps1','RELEASE-NOTES.txt','TEST-CHECKLIST.txt'): copy(O/n,OUT/n)
    for n in list(m['assembly_sha256'])+SCRIPTS: copy(O/n,OUT/'implementation'/n)
    for n in CHECKS+SUPPORT: copy(O/n,OUT/'evidence'/n)
    write(OUT/'PREPARED.json',dict(manifest_sha256=sha(OUT/'manifest.json'),
        tested_build_manifest_sha256=sha(O/'tested-build-manifest.json'),
        payloads_unchanged=True, metadata_only=True,
        files={p.relative_to(OUT).as_posix():sha(p) for p in sorted(OUT.rglob('*')) if p.is_file()}))
    print(json.dumps({'prepared':True,'offline_verified':True,'hardware_verified':False,
                     'manifest_sha256':sha(OUT/'manifest.json'),'module_count':4}))

def package():
    assert not (OUT/'FROZEN.json').exists(), 'Already frozen'
    m = json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))
    prepared = json.loads((OUT/'PREPARED.json').read_text(encoding='utf-8'))
    for n,h in prepared['files'].items(): assert sha(OUT/n) == h, n
    for n,h in m['assembly_sha256'].items(): assert sha(O/n) == h, n
    for n,h in m['verification_scripts'].items(): assert sha(O/n) == h, n
    for n,h in m['offline_evidence'].items(): assert sha(O/n) == h, n
    upgrade = read('installer-r3-upgrade-results.json'); preflight = read('installer-r3-preflight-results.json')
    assert upgrade['Passed'] and upgrade['R3ProductionBytesTested'] and not upgrade['TestFixtureOnly']
    assert upgrade['RealCOMCalls'] == 0 and not upgrade['RealDeviceAccess']
    assert len(upgrade['Cases']) == 2 and all(x['Passed'] for x in upgrade['Cases'])
    assert any(x['SHA256'] == sha(OUT/'manifest.json') for x in upgrade['SourceIdentities'])
    assert any(x['SHA256'] == m['installer_sha256'] for x in upgrade['SourceIdentities'])
    assert preflight['Passed'] and preflight['ProductionBytesTested'] and not preflight['TestFixtureOnly']
    assert preflight['ManifestSHA256'] == sha(OUT/'manifest.json') and preflight['InstallerSHA256'] == m['installer_sha256']
    for n in ('installer-r3-upgrade-results.json','installer-r3-preflight-results.json'): copy(O/n,OUT/'evidence'/n)
    frozen = dict(frozen_at=now(), manifest_sha256=sha(OUT/'manifest.json'),
      files={p.relative_to(OUT).as_posix():sha(p) for p in sorted(OUT.rglob('*')) if p.is_file()})
    write(OUT/'FROZEN.json',frozen)
    DELIVERY.mkdir(exist_ok=True)
    archive = DELIVERY/'RE4-CRM-P3R3-offline-verified.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(OUT.rglob('*')):
            if p.is_file(): z.write(p,'RE4-CRM-P3R3/'+p.relative_to(OUT).as_posix())
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for n,h in frozen['files'].items():
            assert hashlib.sha256(z.read('RE4-CRM-P3R3/'+n)).hexdigest() == h, n
    result = dict(status=m['status'], archive=str(archive), zip_bytes=archive.stat().st_size,
      zip_sha256=sha(archive), manifest_sha256=sha(OUT/'manifest.json'), installer_sha256=m['installer_sha256'],
      modules=[{k:x[k] for k in ('name','patch_file','patch_size','patch_sha256')} for x in m['modules']],
      offline_verified=True, hardware_verified=False, installed=False,
      upgrade_report_sha256=sha(O/'installer-r3-upgrade-results.json'))
    write(O/'release.json',result)
    (DELIVERY/'RE4-CRM-P3R3-STATUS.txt').write_text('CRM-P3R3：离线检查及正式包升级/回滚模拟通过，尚未装机或实机确认。\n'+json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='modules'},indent=2))

if __name__ == '__main__':
    (package if '--package' in sys.argv else prepare)()
