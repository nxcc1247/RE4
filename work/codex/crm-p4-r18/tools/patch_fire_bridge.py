"""Candidate fire fix: route the P4R1 fire trampoline through the module bridge.

The original trampoline at main+0x655FB0 calls r8_fire_pose and its fallback. The bridge
stamps R8+0xAC with the current input epoch on the real fire caller path, then calls the
same functions. r8_fire_pose / r9_recoil_world keep all owner, gun, capture-phase, room and
w8-w9<=2 freshness checks; the bridge only supplies the missing epoch.

Usage: patch_fire_bridge.py <base dir> <subsdk1.elf> [--check]
"""
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import crm_build as cb
import patchdiff as pd

SITE = 0x655FB0
OLD = 0xF81F0FFE          # str x30,[sp,#-0x10]!
MODULE_DELTA = 0x23B8000


def symbol(elf, name):
    b = Path(elf).read_bytes()
    shoff, = struct.unpack_from('<Q', b, 0x28)
    shentsize, shnum = struct.unpack_from('<HH', b, 0x3A)
    secs = [struct.unpack_from('<IIQQQQIIQQ', b, shoff + i * shentsize) for i in range(shnum)]
    for s in secs:
        if s[1] == 2:
            strs = secs[s[6]]
            for k in range(s[5] // 24):
                n, info, oth, shn, val, sz = struct.unpack_from('<IBBHQQ', b, s[4] + k * 24)
                nm = b[strs[4] + n:b.index(b'\0', strs[4] + n)].decode()
                if nm == name:
                    return val
    raise SystemExit(f'{name} not in module symbol table')


def main():
    base = Path(sys.argv[1]).resolve()
    elf = Path(sys.argv[2]).resolve()
    check = '--check' in sys.argv[3:]
    sym = symbol(elf, 'crm_fire_pose_bridge')
    target = MODULE_DELTA + sym
    delta = target - SITE
    assert delta % 4 == 0 and -(1 << 27) <= delta < (1 << 27), hex(delta)
    new = 0x14000000 | ((delta >> 2) & 0x3FFFFFF)
    image = bytearray(pd.apply('main', base))
    have = struct.unpack_from('<I', image, SITE)[0]
    if check:
        assert have == new, f'main+{SITE:#x}: expected {new:#010x}, have {have:#010x}'
        print(json.dumps({'site': hex(SITE), 'word': hex(new), 'target': hex(target)}, indent=2))
        return
    assert have == OLD, f'main+{SITE:#x}: expected original {OLD:#010x}, have {have:#010x}'
    struct.pack_into('<I', image, SITE, new)
    orig = pd.flat('main')
    recs = []
    for s, e in pd.diff_ranges(orig, image, gap=0):
        while s < e:
            n = min(e - s, 0xFFFF)
            recs.append((s + 0x100, bytes(image[s:s + n])))
            s += n
    path = base / f'{pd.MODULES["main"]}.ips'
    cb.write_ips(path, recs)
    assert pd.apply('main', base) == image
    doc = {'site': hex(SITE), 'old': hex(OLD), 'new': hex(new), 'target': hex(target),
           'symbol_offset': hex(sym), 'sha256': __import__('hashlib').sha256(path.read_bytes()).hexdigest()}
    (base / 'fire-bridge.json').write_text(json.dumps(doc, indent=2) + '\n', encoding='utf-8')
    meta = next(base.glob('p4r*-build.json'), None)
    if meta:
        m = json.loads(meta.read_text(encoding='utf-8'))
        m.setdefault('sha256', {})['main'] = doc['sha256']
        m['fire_bridge'] = doc
        meta.write_text(json.dumps(m, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(doc, indent=2))


if __name__ == '__main__':
    main()
