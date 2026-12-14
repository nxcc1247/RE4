"""Make a copy of a P4R-series package with gyro aiming switched off completely.

  py nogyro.py <package dir> <out dir> [<version>]

Main patches (addresses as in DS4/P4R3+, checked before writing):
  0x655D6C  blr x8 (gyro_poll -> SDK sampler)        -> nop       sampler never starts, state stays 0
  0x655E70  gyro_load_pitch: adrp x16 / ldr w16      -> mov w16, wzr ; br x17   consumers see "inactive"
  0x655E88  gyro_load_yaw:   adrp x16 / ldr w16      -> mov w16, wzr ; br x17
Everything else (other IPS files, subsdk1) is copied unchanged.
"""
import hashlib, json, shutil, struct, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import crm_build as cb
import patchdiff as pd

NOP, MOV_W16_WZR, BR_X17 = 0xD503201F, 0x2A1F03F0, 0xD61F0220
EDITS = [  # (address, expected words, new words)
    (0x655D6C, [0xD63F0100], [NOP]),                                   # blr x8
    (0x655E70, [0xF0006E70 & 0, 0], [MOV_W16_WZR, BR_X17]),             # expected filled in below
    (0x655E88, [0, 0], [MOV_W16_WZR, BR_X17]),
]


def words(img, a, n):
    return [struct.unpack_from('<I', img, a + 4 * i)[0] for i in range(n)]


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    version = sys.argv[3] if len(sys.argv) > 3 else src.name + '-NoGyro'
    out.mkdir(parents=True, exist_ok=True)
    orig = pd.flat('main')
    img = pd.apply('main', src)
    # the two gate entries must be the DS4 gyro_load code: adrp x16, 0xb2c000 ; ldr w16, [x16, #0x794]
    gate = words(img, 0x655E70, 2)
    assert gate == words(img, 0x655E88, 2), 'gyro gates differ'
    assert (gate[0] & 0x9F00001F) == 0x90000010 and gate[1] == 0xB9479610, 'not the DS4 gyro gate: %s' % [hex(w) for w in gate]
    assert words(img, 0x655D6C, 1) == [0xD63F0100], 'not blr x8 at the sampler call'
    for a, _, new in EDITS:
        for i, w in enumerate(new):
            struct.pack_into('<I', img, a + 4 * i, w)
    recs = []
    for s, e in pd.diff_ranges(orig, img, gap=0):
        while s < e:
            n = min(e - s, 0xFFFF)
            recs.append((s + 0x100, bytes(img[s:s + n])))
            s += n
    stem = pd.MODULES['main']
    cb.write_ips(out / f'{stem}.ips', recs)
    assert pd.apply('main', out) == img, 'IPS round trip failed'
    for f in src.iterdir():
        if f.is_file() and f.name != f'{stem}.ips' and not f.name.endswith('.json'):
            shutil.copy2(f, out / f.name)
    meta = {'id': version, 'base': src.name, 'gyro': 'off (sampler call nopped, gyro gates return inactive)',
            'sha256': {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(out.iterdir()) if f.is_file() and not f.name.endswith('.json')}}
    (out / 'nogyro-build.json').write_text(json.dumps(meta, indent=1), encoding='utf-8')
    print(json.dumps(meta, indent=1))


if __name__ == '__main__':
    main()
