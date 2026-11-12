"""Build C1 with Atmosphere's 0x100 NSO-header offset correction."""
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(r'D:\RE4')
sys.path.insert(0, str(ROOT / 'tools'))
import ips_patch

spec_path = ROOT / 'work/codex/C1-forward-turn-sign.json'
spec = json.loads(spec_path.read_text(encoding='utf-8'))
flat = Path(spec['source']).read_bytes()
digest = lambda b: hashlib.sha256(b).hexdigest()
assert digest(flat) == spec['source_sha256']
nso = (ROOT / 'game/upd_exefs/main').read_bytes()
assert nso[:4] == b'NSO0'
assert nso[0x40:0x50].hex().upper() == spec['build_id']
assert nso[0x50:0x60] == bytes(16)
changed = bytearray(flat)
for r in spec['records']:
    off = int(r['offset'], 16)
    old, new = bytes.fromhex(r['expected_hex']), bytes.fromhex(r['replacement_hex'])
    assert flat[off:off+len(old)] == old
    changed[off:off+len(new)] = new
assert digest(changed) == spec['standalone_patched_flat_sha256']

bias = 0x100
patch, records = ips_patch.make_ips(bytes(bias) + flat, bytes(bias) + changed, ips32=True)
assert patch.startswith(b'IPS32') and patch.endswith(b'EEOF')
kind, parsed = ips_patch.parse_ips(patch)
assert kind == 'IPS32' and parsed == records
assert [(o, p.hex()) for o, p in records] == [(0x30d975, '28'), (0x30d9f5, '38')]
# Independently emulate the loader's record-address subtraction.
loaded = bytearray(flat)
for offset, payload in parsed:
    assert offset >= bias and offset-bias+len(payload) <= len(flat)
    loaded[offset-bias:offset-bias+len(payload)] = payload
assert loaded == changed
assert [i for i, (a, b) in enumerate(zip(flat, loaded)) if a != b] == [0x30d875, 0x30d8f5]
roundtrip, _ = ips_patch.apply_ips(bytes(bias) + flat, patch)
assert roundtrip[bias:] == loaded

out = ROOT / 'mods/c1-forward-turn-sign'
out.mkdir(parents=True, exist_ok=True)
dest = out / (spec['build_id'] + '.ips')
if dest.exists():
    assert dest.read_bytes() == patch, 'Refusing to overwrite a different patch'
else:
    dest.write_bytes(patch)
manifest = {
    'id': 'C1-forward-turn-sign', 'built_at': datetime.now().astimezone().isoformat(),
    'patch_path': str(dest), 'patch_sha256': digest(patch), 'patch_size': len(patch),
    'build_id': spec['build_id'], 'source_sha256': digest(flat),
    'patched_flat_sha256': digest(loaded), 'format': 'IPS32/EEOF',
    'loader_subtracts': '0x100',
    'records': [{'ips_offset': hex(o), 'flat_offset': hex(o-bias), 'hex': p.hex()} for o, p in records],
    'verified': ['source hash', 'NSO build id', 'original instructions', 'exact two changed bytes',
                 'IPS32 parse/apply roundtrip', 'loader offset subtraction simulation'],
    'hardware_test': 'pending',
}
(out / 'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n', encoding='utf-8')
print(json.dumps(manifest, indent=2))
