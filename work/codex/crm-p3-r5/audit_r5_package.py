"""Audit actual R5 IPS identities, ranges, state allocation and retained code."""
from pathlib import Path
import hashlib
import json
import struct

O = Path(__file__).resolve().parent
OLD = O.parent/'crm-p3-r4'
BUNDLE = Path(r'D:\RE4\mods\crm-p3-r5')
sha = lambda b: hashlib.sha256(b).hexdigest()
read = lambda p: json.loads(p.read_text(encoding='utf-8-sig'))

def run():
    manifest_bytes = (BUNDLE/'manifest.json').read_bytes()
    m = json.loads(manifest_bytes)
    assert m['id'] == 'RE4-CRM-P3R5' and not m['hardware_verified']
    original_paths = {'main':Path(r'D:\RE4\game\main_102_flat.bin'),
        'sdk':O.parent/'crm-p3/gyro-sdk-flat.bin',
        'subsdk0':O.parent/'crm-p3/gyro-subsdk0-flat.bin', 'rtld':O/'rtld-r3-flat.bin'}
    flats = {}
    for mod in m['modules']:
        n = mod['name']
        raw = original_paths[n].read_bytes()
        nso = (Path(r'D:\RE4\game\upd_exefs')/n).read_bytes()
        assert sha(raw) == mod['source_flat_sha256'] and sha(nso) == mod['source_nso_sha256']
        assert nso[0x40:0x60].hex().upper() == mod['module_id']
        patch = (BUNDLE/mod['patch_file']).read_bytes()
        assert sha(patch) == mod['patch_sha256'] and len(patch) == mod['patch_size']
        assert patch[:5] == b'IPS32' and patch[-4:] == b'EEOF'
        cursor = 5
        spans = []
        applied = bytearray(raw)
        while cursor < len(patch)-4:
            off,size = struct.unpack_from('>IH',patch,cursor); cursor += 6
            if size:
                payload = patch[cursor:cursor+size]; cursor += size
                assert len(payload) == size
            else:
                count,value = struct.unpack_from('>HB',patch,cursor); cursor += 3
                assert count
                payload = bytes([value])*count
            a = off-0x100; b = a+len(payload)
            assert 0 <= a < b <= len(raw)
            assert all(b <= lo or hi <= a for lo,hi in spans)
            spans.append((a,b)); applied[a:b] = payload
        assert cursor == len(patch)-4
        intervals = []
        for c in mod['changes']:
            a = int(c['flat'],16); b = a+c['bytes']
            assert all(b <= lo or hi <= a for lo,hi in intervals)
            intervals.append((a,b))
            assert sha(raw[a:b]) == c['original_sha256']
            assert sha(applied[a:b]) == c['new_sha256']
        assert all(any(lo <= a and b <= hi for lo,hi in intervals) for a,b in spans)
        cursor = 0
        for a,b in sorted(intervals):
            assert applied[cursor:a] == raw[cursor:a]
            cursor = b
        assert applied[cursor:] == raw[cursor:]
        a,b = int(mod['code_start'],16),int(mod['code_end'],16)
        assert applied[a:b] == (O/f'integrated-{n}.bin').read_bytes()
        assert sha(applied[a:b]) == mod['code_sha256']
        flats[n] = sha(applied)
        if n == 'main':
            for field,name in [('ground_islands','ground-islands.json'),('r4_islands','r4-islands.json')]:
                assert sha((O/name).read_bytes()) == m[field]['map_sha256']
                for c in read(O/name)['chunks']:
                    a = c['offset']; old,new = bytes.fromhex(c['original_hex']),bytes.fromhex(c['new_hex'])
                    assert raw[a:a+len(old)] == old and applied[a:a+len(new)] == new
            assert applied[0x2e89f0:0x2e89f4] == raw[0x2e89f0:0x2e89f4], 'Aim laser publisher must be restored'
    assert set(flats) == {'main','sdk','subsdk0','rtld'}
    for name,digest in m['assembly_sha256'].items():
        assert sha((O/name).read_bytes()) == digest, name
    assert all(v['remaining'] >= 0 for v in m['code_budget'].values() if 'remaining' in v)

    # Existing state footprint is retained; the deleted HUD state is reassigned.
    assert int(m['state']['start'],16) == 0xb2c740
    assert int(m['state']['camera_transition'],16) == 0xb2cc40 and m['state']['camera_transition_bytes'] == 64
    assert int(m['state']['auto_recenter'],16) == 0xb2cc80 and m['state']['auto_recenter_bytes'] == 48
    assert int(m['state']['end_exclusive'],16) == 0xb2ccb0 < 0xb2d000
    retained_scan = read(OLD/'r4-state-scan.json')
    assert retained_scan['passed'] and retained_scan['main']['source_sha256'] == sha(original_paths['main'].read_bytes())
    for v in retained_scan['main']['ranges'].values():
        for key in ('symbol_hits','relocation_hits','pointer_hits','pc_relative_hits','bounded_adrp_hits'):
            assert not v[key]

    retained = ['gyro-sdk.S','moving-aim.S','follow-subsdk.S','orbit-rtld.S','layer-rtld.S',
        'ground-main-islands.S','ground-islands.json','sprint-r4-owner-candidate.S','omni-r4-main.S',
        'reload-main.S','reload-r4-camera-candidate.S','pitch-sdk.S','pitch-mainbridge.S','follow-rtld-bridge.S']
    for name in retained:
        assert (O/name).read_bytes() == (OLD/name).read_bytes(), name
    assert (O/'integrated-sdk.bin').read_bytes()[:516] == (OLD/'integrated-sdk.bin').read_bytes()[:516]
    assert (O/'integrated-rtld.bin').read_bytes()[4:] == (OLD/'integrated-rtld.bin').read_bytes()[4:]
    result = dict(passed=True,manifest_sha256=sha(manifest_bytes),
        patch_sha256={x['name']:x['patch_sha256'] for x in m['modules']},patched_flat_sha256=flats,
        source_sha256=m['assembly_sha256'],island_map_sha256=sha((O/'r4-islands.json').read_bytes()),
        original_module_identities_verified=True,original_bytes_outside_changes_preserved=True,
        source_hashes_verified=True,overlapping_records=False,aim_laser_hook_removed=True,
        retained_r4_source_sha256={n:sha((O/n).read_bytes()) for n in retained},
        retained_original_state_audit_sha256=sha((OLD/'r4-state-scan.json').read_bytes()),
        retained_sdk_sensor_prefix_bytes=516,rtld_body_identical_except_revision_header=True,
        script_sha256=sha(Path(__file__).read_bytes()),
        limits=retained_scan['limits']+['Actual room geometry, hardware thread scheduling and subjective feel require device tests.'])
    (O/'artifact-r5-review.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('source_sha256','retained_r4_source_sha256')},indent=2))

if __name__ == '__main__':
    run()
