"""Verify the actual four IPS files, their changed bytes and retained R5 features."""
from pathlib import Path
import hashlib
import importlib.util
import json
import struct

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / 'crm-p3-r5'
SPEC = importlib.util.spec_from_file_location('r6_release', HERE / 'release-loader.py')
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)

digest = lambda data: hashlib.sha256(data).hexdigest()
read = lambda p: json.loads(p.read_text(encoding='utf-8-sig'))

def verify_module(row):
    name = row['name']
    original = release.paths[name].read_bytes()
    final = release.patched[name]
    nso = Path(r'D:\RE4\game\upd_exefs') / name
    assert digest(nso.read_bytes()) == row['source_nso_sha256']
    assert nso.read_bytes()[0x40:0x60].hex().upper() == row['module_id']
    cursor = 0
    for change in sorted(row['changes'], key=lambda item: int(item['flat'], 16)):
        start = int(change['flat'], 16)
        end = start + change['bytes']
        assert cursor <= start < end <= len(original)
        assert original[cursor:start] == final[cursor:start]
        assert digest(original[start:end]) == change['original_sha256']
        assert digest(final[start:end]) == change['new_sha256']
        cursor = end
    assert original[cursor:] == final[cursor:]

def run():
    m = release.manifest
    assert m['id'] == 'RE4-CRM-P3R6' and len(m['modules']) == 4
    for row in m['modules']:
        verify_module(row)
    for filename, expected in m['assembly_sha256'].items():
        assert digest((HERE / filename).read_bytes()) == expected, filename
    previous = read(BASE / 'release-manifest.json')
    kept = {n for n,h in previous['assembly_sha256'].items() if m['assembly_sha256'].get(n) == h}
    for n in ('ground-main-islands.S','sprint-r4-owner-candidate.S','moving-aim.S',
              'layer-rtld.S','orbit-rtld.S','follow-subsdk.S',
              'follow-rtld-bridge.S'):
        assert n in kept, n
    assert (HERE / 'ground-islands.json').read_bytes() == (BASE / 'ground-islands.json').read_bytes()
    assert release.bins['rtld'][4:] == (BASE / 'integrated-rtld.bin').read_bytes()[4:]
    assert release.bins['sdk'][:516] == (BASE / 'integrated-sdk.bin').read_bytes()[:516]
    assert struct.unpack_from('<I',release.bins['rtld'])[0] == 0x36525443
    assert struct.unpack_from('<I',release.bins['subsdk0'])[0] == 0x364d5243
    assert struct.unpack_from('<I',release.bins['sdk'],516)[0] == 0x364d5243
    islands = read(HERE / 'r4-islands.json')
    preview = islands['symbols']['preview_r6_update']
    dispatch = [r for r in islands['listing'] if r.get('file')=='reticle-main.S' and r['source']=='bl preview_r6_update']
    assert len(dispatch)==1
    pc = dispatch[0]['pc']
    expected = 0x94000000 | (((preview-pc)//4) & 0x03ffffff)
    assert struct.unpack_from('<I',release.patched['main'],pc)[0]==expected
    assert release.patched['main'][0x2e89f0:0x2e89f4] == bytes.fromhex('00430091')
    state = read(HERE / 'r6-state-scan.json')
    assert state['passed'] and state['main']['ranges']['r6_right_inputs']['size'] == 96
    release.assert_unchanged()
    report = dict(passed=True,**release.meta,retained_sources=sorted(kept),
                  script_sha256=digest(Path(__file__).read_bytes()),
                  assembly_sha256=m['assembly_sha256'],map_sha256=m['r4_islands']['map_sha256'],
                  original_bytes_outside_declared_changes_unchanged=True,
                  unchanged_ground_islands=True,retained_rtld_body=True,retained_sensor_sampler=True)
    (HERE / 'package-check.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('All four IPS, headers, original images, state and retained features verified.')

if __name__ == '__main__':
    run()
