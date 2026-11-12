"""Freeze the tested R4 bytes; metadata-only prepare, then formal-package checks.

Never rebuild payloads, open a device, or copy original game assets into delivery.
"""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import hashlib, json, shutil, struct, sys, zipfile
from release_metadata_r4 import FEATURES, LIMITS, CONTROLS

O = Path(__file__).resolve().parent
OUT = Path(r'D:\RE4\mods\crm-p3-r4')
DELIVERY = Path(r'C:\Users\Administrator\Documents\Codex\2026-11-05\new-chat\outputs')
TESTED = '957f2629f5d61eed6a565473652e8a5972050d2f9d5fb927b0ec4da0f58d301c'
INSTALLER = 'a80cc3fc6a7331e27026090e6ab24faf601b15e2ba1507f59e180ac6dd10581d'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda n: json.loads((O/n).read_text(encoding='utf-8-sig'))
write = lambda p, v: p.write_text(json.dumps(v, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
now = lambda: datetime.now(timezone(timedelta(hours=8))).isoformat()

ACTUAL = [
    'input-r4-actual-results.json', 'islands-r4-actual-results.json', 'loader-r4-actual-results.json',
    'camera-r4-actual-results.json', 'camera-r4-actual-auto-angle-results.json',
    'hud-r4-native-actual-results.json', 'hud-r4-gate-actual-results.json', 'hud-r4-frame-actual-results.json',
    'hud-r4-islands-review-results.json', 'reload-r4-dispatch-actual-results.json',
    'reload-r4-auto-actual-results.json', 'reload-r4-entry-ips-results.json',
    'reload-r4-layer-ips-results.json', 'reload-r4-rate-ips-results.json',
]
CHECKS = ACTUAL + [
    'omni-r4-native-results.json', 'r4-state-scan.json', 'retained-r3-evidence.json',
    'installer-r4-results.json', 'installer-r4-unverified-results.json',
    'artifact-r4-review.json', 'tested-build-manifest.json',
]
SCRIPTS = [
    'asm_util.py', 'build_layout.py', 'build_layout_r4.py', 'build_patch.py', 'build_ground_islands.py',
    'build_r4_islands.py', 'integrate_r4_sources.py', 'r4-islands-audit.py', 'audit_r4_state.py',
    'release_metadata_r4.py', 'freeze_r4_release.py', 'omni-r4-native-test.py',
    'input-r4-actual-test.py', 'islands-r4-actual-test.py', 'loader-r4-actual-test.py',
    'camera-r4-actual-test.py', 'camera-r4-actual-auto-angle-test.py', 'camera-r4-oracle-loader.py',
    'camera-r4-publish-test.py', 'camera-r4-publish-contract-test.py', 'camera-r4-auto-test.py',
    'hud-r4-native-test.py', 'hud-r4-gate-test.py', 'hud-r4-frame-test.py', 'hud-r4-islands-review.py',
    'reload-r4-release-loader.py', 'reload-r4-dispatch-actual-test.py', 'reload-r4-dispatch-test.py',
    'reload-r4-auto-actual-test.py', 'reload-r4-auto-combo-test.py', 'reload-r4-entry-ips-test.py',
    'reload-r4-entry-test.py', 'reload-r4-layer-ips-test.py', 'reload-r4-rate-ips-test.py',
    'reload-r4-motion-rate-test.py', 'reload-r4-speed-probe.py', 'reload-r4-native-test.py',
    'reload-r4-movement-test.py', 'installer-r4-tests.ps1', 'installer-r4-preflight.ps1',
    'installer-r4-upgrade-test.ps1', 'installer-r4-unverified-test.ps1',
]
SUPPORT = [
    'camera-r4-actual-review.txt', 'camera-r4-design.txt', 'reload-r4-design.txt',
    'reload-r4-latest-regression.txt', 'reticle-r4-handoff.txt', 'installer-r4-commands.txt',
    'r4-islands.json', 'r4-islands-audit.json', 'ground-islands.json', 'modules-r3.json',
    'moving-r3-compact-islands-audit.json', 'moving-r3-compact-islands-whitelist.json',
    'r4-state-original-symbols.json', 'reload-r4-speed-resource.json',
    'integrated-main-symbols.json', 'integrated-sdk-symbols.json',
    'integrated-subsdk0-symbols.json', 'integrated-rtld-symbols.json', 'layout.json',
]
CANDIDATES = [
    'reload-r4-gate-candidate.S', 'reload-r4-aim-candidate.S', 'reload-r4-movement-speed-candidate.S',
    'reload-r4-gyro-candidate.S', 'reload-r4-layer-candidate.S', 'reload-r4-entry-candidate.S',
    'camera-r4-final-publish.S', 'camera-r4-follow.S',
]

def copy(source, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, dest)

def check_evidence(m):
    patches = {x['name']:x['patch_sha256'] for x in m['modules']}
    codes = {x['name']:x['code_sha256'] for x in m['modules']}
    for name in ACTUAL:
        d = read(name)
        assert d.get('passed') is True or d.get('status') == 'PASS', name
        binding = d.get('actual_package', d.get('artifacts', d))
        assert binding['manifest_sha256'] == TESTED, name
        if 'modules' in binding:
            bound_patches = {k:v['patch_sha256'] for k,v in binding['modules'].items()}
        else:
            bound_patches = binding.get('patch_sha256', binding.get('module_patch_sha256'))
        if bound_patches is not None:
            assert bound_patches == patches, name
        else:
            assert name == 'hud-r4-islands-review-results.json'
            assert d['main_patch_sha256'] == patches['main']
        bound_codes = binding.get('code_sha256', binding.get('module_code_sha256'))
        if isinstance(bound_codes, dict): assert bound_codes == codes, name
        for key in ('source_sha256','source_hashes'):
            hashes = binding.get(key, {})
            if isinstance(hashes, dict):
                for n,h in hashes.items(): assert sha(O/n) == h, (name,n)
        for key in ('islands_sha256','island_map_sha256'):
            if key in binding: assert binding[key] == sha(O/'r4-islands.json'), name
    camera = read('camera-r4-actual-results.json')
    assert (camera['manual_frames'],camera['auto_frames'],camera['head_yaw_cases']) == (6860,3240,1008)
    assert len(camera['snapshot_race_cases']) == 8
    assert camera['script_sha256'] == sha(O/'camera-r4-actual-test.py')
    assert read('camera-r4-actual-auto-angle-results.json')['cases'] == 168
    assert read('input-r4-actual-results.json')['counts']['continuous_directions'] == 1296
    assert read('islands-r4-actual-results.json')['fragmented_vs_contiguous_input_pairs'] == 576
    assert read('loader-r4-actual-results.json')['cases'] == 32
    assert len(read('hud-r4-native-actual-results.json')['projection_cases']) == 27
    assert read('hud-r4-gate-actual-results.json')['cases'] == 47
    assert read('hud-r4-frame-actual-results.json')['frames'] == 6
    island_review = read('hud-r4-islands-review-results.json')
    assert not island_review['blocking_findings']
    assert island_review['builder_sha256'] == sha(O/'build_r4_islands.py')
    assert read('reload-r4-dispatch-actual-results.json')['counts']['predicate'] == 269056
    assert read('reload-r4-auto-actual-results.json')['counts']['combo_frames'] == 720
    assert read('reload-r4-entry-ips-results.json')['entry_cases'] == 512
    assert read('reload-r4-layer-ips-results.json')['native_frames'] == 960
    assert read('reload-r4-rate-ips-results.json')['series'] == 6
    omni = read('omni-r4-native-results.json')
    assert omni['passed'] and omni['unique_fullscale_directions_0p1_degree'] == 3600
    assert omni['source_sha256'] == sha(O/'omni-r4-main.S')
    state = read('r4-state-scan.json')
    assert state['passed'] and state['script_sha256'] == sha(O/'audit_r4_state.py')
    retained = read('retained-r3-evidence.json')
    assert retained['passed'] and retained['ground_source_byte_equal'] and retained['sensor_prefix_516_equal']
    for n,h in retained['retained_reports'].items():
        assert sha(O/'retained-r3-evidence'/n) == h
        assert sha(O.parent/'crm-p3-r3'/n) == h
    assert sha(O/'ground-main-islands.S') == sha(O.parent/'crm-p3-r3/ground-main-islands.S')
    assert sha(O/'ground-islands.json') == sha(O.parent/'crm-p3-r3/ground-islands.json')
    assert (O/'integrated-sdk.bin').read_bytes()[:516] == (O.parent/'crm-p3-r3/integrated-sdk.bin').read_bytes()[:516]
    installer = read('installer-r4-results.json')
    assert installer['passed'] and installer['count'] == 91 and installer['production_payload_bytes_tested']
    assert installer['source_manifest_sha256'] == TESTED
    assert installer['installer_sha256'] == INSTALLER == sha(O/'manage-crm-p3.ps1')
    assert not installer['real_device_access'] and installer['real_com_calls'] == 0
    rejected = read('installer-r4-unverified-results.json')
    assert rejected['Passed'] and rejected['TransportCalls'] == 0 and rejected['ManifestSHA256'] == TESTED
    assert sha(Path(r'D:\RE4\mods\crm-p3-r3\manifest.json')) == '8e4462f91bc89950f0f69f3a942cb75bfba1cea226d625547a6cc8bbbf1f1544'
    assert sha(Path(r'D:\RE4\mods\crm-p3-r3\manage-crm-p3.ps1')) == '42a82287466c5cd09ff1bcdc1d4d453bf3d9d8ece0b276807e7925e7bc4284e1'

def audit_payloads(m):
    originals = {'main':Path(r'D:\RE4\game\main_102_flat.bin'),
        'sdk':O.parent/'crm-p3/gyro-sdk-flat.bin', 'subsdk0':O.parent/'crm-p3/gyro-subsdk0-flat.bin',
        'rtld':O/'rtld-r3-flat.bin'}
    results, flat_hashes = [], {}
    for mod in m['modules']:
        name = mod['name']; original = originals[name].read_bytes()
        assert sha(originals[name]) == mod['source_flat_sha256']
        nso = Path(r'D:\RE4\game\upd_exefs')/name
        assert sha(nso) == mod['source_nso_sha256']
        assert nso.read_bytes()[0x40:0x60].hex().upper() == mod['module_id']
        patch_path = OUT/mod['patch_file']; patch = patch_path.read_bytes()
        assert len(patch) == mod['patch_size'] and sha(patch_path) == mod['patch_sha256']
        assert patch[:5] == b'IPS32' and patch[-4:] == b'EEOF'
        pos = 5; applied = bytearray(original); spans = []
        while pos < len(patch)-4:
            offset,size = struct.unpack_from('>IH',patch,pos); pos += 6
            if size:
                data = patch[pos:pos+size]; assert len(data) == size; pos += size
            else:
                count,value = struct.unpack_from('>HB',patch,pos); pos += 3
                assert count; data = bytes([value])*count
            address = offset-0x100
            assert 0 <= address and address+len(data) <= len(original)
            assert all(address+len(data) <= a or b <= address for a,b in spans)
            spans.append((address,address+len(data)))
            applied[address:address+len(data)] = data
        assert pos == len(patch)-4
        covered = bytearray(len(original)); changes = []
        for c in mod['changes']:
            a = int(c['flat'],16); b = a+c['bytes']
            assert all(b <= lo or hi <= a for lo,hi in changes)
            changes.append((a,b)); covered[a:b] = bytes([1])*(b-a)
            assert hashlib.sha256(original[a:b]).hexdigest() == c['original_sha256']
            assert hashlib.sha256(applied[a:b]).hexdigest() == c['new_sha256']
        assert all(any(a <= lo and hi <= b for a,b in changes) for lo,hi in spans)
        assert all(x == y or covered[i] for i,(x,y) in enumerate(zip(original,applied)))
        a,b = int(mod['code_start'],16),int(mod['code_end'],16)
        assert applied[a:b] == (O/f'integrated-{name}.bin').read_bytes()
        assert sha(O/f'integrated-{name}.bin') == mod['code_sha256']
        if name == 'main':
            for filename,field in [('ground-islands.json','ground_islands'),('r4-islands.json','r4_islands')]:
                assert sha(O/filename) == m[field]['map_sha256']
                mapping = read(filename)
                for c in mapping['chunks']:
                    start = c['offset']; old = bytes.fromhex(c['original_hex']); new = bytes.fromhex(c['new_hex'])
                    assert original[start:start+len(old)] == old
                    assert applied[start:start+len(new)] == new
        flat_hashes[name] = hashlib.sha256(applied).hexdigest()
        results.append(dict(name=name, records=len(spans), declared_changes=len(changes),
            patch_sha256=mod['patch_sha256'], code_sha256=mod['code_sha256']))
    assert set(flat_hashes) == {'main','sdk','subsdk0','rtld'}
    for name,digest in m['assembly_sha256'].items(): assert sha(O/name) == digest, name
    for name in ('reload-r4-dispatch-actual-results.json','reload-r4-layer-ips-results.json','reload-r4-rate-ips-results.json'):
        assert read(name)['actual_package']['patched_flat_sha256'] == flat_hashes
    hud = read('hud-r4-native-actual-results.json')['artifacts']['modules']
    assert {k:v['patched_flat_sha256'] for k,v in hud.items()} == flat_hashes
    assert int(m['state']['end_exclusive'],16) == 0xB2CCB0 < 0xB2D000
    assert all(row['remaining'] >= 0 for row in m['code_budget'].values() if 'remaining' in row)
    return dict(passed=True, checked_at=now(), tested_manifest_sha256=TESTED,
        original_module_identities_verified=True, original_bytes_outside_changes_preserved=True,
        overlapping_records=False, source_hashes_verified=True, modules=results,
        patched_flat_sha256=flat_hashes, both_island_maps_verified=True,
        limitations=['Offline identity and bounded execution evidence; real MTP and gameplay acceptance are pending'])

def prepare():
    assert not (OUT/'FROZEN.json').exists() and not (OUT/'PREPARED.json').exists()
    assert sha(OUT/'manifest.json') == TESTED
    m = json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))
    assert m['id'] == 'RE4-CRM-P3R4' and not m['offline_verified'] and not m['hardware_verified']
    check_evidence(m)
    write(O/'artifact-r4-review.json',audit_payloads(m))
    copy(OUT/'manifest.json',O/'tested-build-manifest.json')
    retained = ['retained-r3-evidence/'+n for n in read('retained-r3-evidence.json')['retained_reports']]
    fixture = ['installer-fixture/'+p.name for p in sorted((O/'installer-fixture').iterdir()) if p.is_file()]
    m.update(features=FEATURES, limits=LIMITS, controls=CONTROLS,
        offline_verified=True, hardware_verified=False,
        status='Integrated R4 offline verified; device installation and hardware acceptance pending',
        verified_at=now(), tested_build_manifest_sha256=TESTED,
        offline_evidence={n:sha(O/n) for n in CHECKS+retained},
        installer_sha256=INSTALLER, verification_scripts={n:sha(O/n) for n in SCRIPTS},
        package_scope='IPS32 patches, own implementation and evidence only; no game binary, animation resource or credential')
    write(OUT/'manifest.json',m)
    for n in ('manage-crm-p3.ps1','RELEASE-NOTES.txt','TEST-CHECKLIST.txt'): copy(O/n,OUT/n)
    for n in set(m['assembly_sha256']) | set(SCRIPTS) | set(CANDIDATES): copy(O/n,OUT/'implementation'/n)
    for n in CHECKS+SUPPORT+retained+fixture: copy(O/n,OUT/'evidence'/n)
    write(OUT/'PREPARED.json',dict(manifest_sha256=sha(OUT/'manifest.json'),
        tested_build_manifest_sha256=TESTED, payloads_unchanged=True, metadata_only=True,
        files={p.relative_to(OUT).as_posix():sha(p) for p in sorted(OUT.rglob('*')) if p.is_file()}))
    print(json.dumps(dict(prepared=True,manifest_sha256=sha(OUT/'manifest.json'),modules=4,
        offline_verified=True,hardware_verified=False,device_access=False)))

def package():
    assert not (OUT/'FROZEN.json').exists()
    m = json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))
    prepared = json.loads((OUT/'PREPARED.json').read_text(encoding='utf-8'))
    for n,h in prepared['files'].items(): assert sha(OUT/n) == h, n
    for field in ('assembly_sha256','verification_scripts','offline_evidence'):
        for n,h in m[field].items(): assert sha(O/n) == h, n
    upgrade = read('installer-r4-upgrade-results.json'); preflight = read('installer-r4-preflight-results.json')
    assert upgrade['Passed'] and upgrade['R4ProductionBytesTested'] and not upgrade['TestFixtureOnly']
    assert upgrade['ExactProductionManifestTested'] and upgrade['InstalledReceiptCloned']
    assert upgrade['RealCOMCalls'] == 0 and not upgrade['RealDeviceAccess']
    assert len(upgrade['Cases']) == 2 and all(x['Passed'] for x in upgrade['Cases'])
    assert any(x['SHA256'] == sha(OUT/'manifest.json') for x in upgrade['SourceIdentities'])
    assert any(x['SHA256'] == INSTALLER for x in upgrade['SourceIdentities'])
    assert preflight['Passed'] and preflight['ProductionBytesTested'] and not preflight['TestFixtureOnly']
    assert preflight['ManifestSHA256'] == sha(OUT/'manifest.json') and preflight['InstallerSHA256'] == INSTALLER
    for n in ('installer-r4-upgrade-results.json','installer-r4-preflight-results.json'): copy(O/n,OUT/'evidence'/n)
    frozen = dict(frozen_at=now(),manifest_sha256=sha(OUT/'manifest.json'),
        files={p.relative_to(OUT).as_posix():sha(p) for p in sorted(OUT.rglob('*')) if p.is_file()})
    write(OUT/'FROZEN.json',frozen)
    DELIVERY.mkdir(exist_ok=True)
    archive = DELIVERY/'RE4-CRM-P3R4-offline-verified.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(OUT.rglob('*')):
            if p.is_file(): z.write(p,'RE4-CRM-P3R4/'+p.relative_to(OUT).as_posix())
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for n,h in frozen['files'].items(): assert hashlib.sha256(z.read('RE4-CRM-P3R4/'+n)).hexdigest() == h
    result = dict(status=m['status'],archive=str(archive),zip_bytes=archive.stat().st_size,
        zip_sha256=sha(archive),manifest_sha256=sha(OUT/'manifest.json'),installer_sha256=INSTALLER,
        modules=[{k:x[k] for k in ('name','patch_file','patch_size','patch_sha256')} for x in m['modules']],
        offline_verified=True,hardware_verified=False,installed=False,
        upgrade_report_sha256=sha(O/'installer-r4-upgrade-results.json'))
    write(O/'release.json',result)
    (DELIVERY/'RE4-CRM-P3R4-STATUS.txt').write_text('CRM-P3R4：离线检查和正式包升级/回滚模拟通过，尚未安装或实机验收。\n'+json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='modules'},indent=2))

if __name__ == '__main__':
    (package if '--package' in sys.argv else prepare)()
