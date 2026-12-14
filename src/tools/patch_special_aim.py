"""C5: integrate specials into the native raise initializer.

The main instruction is replaced with an unconditional B into the module wrapper:
  0xF45BC  str s0,[x19,#0x528] -> special_aim_s0 (native raise initializer)

A B (not BL) preserves the original x30. The wrapper saves every caller-saved GPR/SIMD/FP
register and flags, calls the C helper, restores everything, then branches to main+0xF45C0.
The helper seeds P+0x528 with the captured pre-entry view pitch only once per aim session
for the explicit grenade/rifle controllers. Later frames fall back to native pitch, so
native interpolation/right-stick up-down remains authoritative; P+0x524/52C are not touched.
Every other weapon gets the original store.

Usage: patch_special_aim.py <base dir> <subsdk1.elf> [--check]
"""
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import crm_build as cb
import patchdiff as pd

MOD_DELTA = 0x23B8000
SITES = [
    (0xF45BC, 0xBD052A60, 'crm_special_aim_s0'),
]


def symbol(elf, name):
    b = Path(elf).read_bytes()
    shoff, = struct.unpack_from('<Q', b, 0x28)
    es, n = struct.unpack_from('<HH', b, 0x3A)
    secs = [struct.unpack_from('<IIQQQQIIQQ', b, shoff + i * es) for i in range(n)]
    for s in secs:
        if s[1] == 2:
            st = secs[s[6]]
            for k in range(s[5] // 24):
                nn, _, _, _, v, _ = struct.unpack_from('<IBBHQQ', b, s[4] + k * 24)
                nm = b[st[4] + nn:b.index(b'\0', st[4] + nn)].decode()
                if nm == name:
                    return v
    raise SystemExit(f'{name} not in module symbol table')


def main():
    base = Path(sys.argv[1]).resolve()
    elf = Path(sys.argv[2]).resolve()
    check = '--check' in sys.argv[3:]
    image = bytearray(pd.apply('main', base))
    docs = []
    for site, old, sym in SITES:
        target = MOD_DELTA + symbol(elf, sym)
        delta = target - site
        assert delta % 4 == 0 and -(1 << 27) <= delta < (1 << 27), hex(delta)
        new = 0x14000000 | ((delta >> 2) & 0x3FFFFFF)
        have = struct.unpack_from('<I', image, site)[0]
        if check:
            assert have == new, f'{site:#x}: {have:#010x} != {new:#010x}'
        else:
            assert have == old, f'{site:#x}: {have:#010x} != {old:#010x}'
            struct.pack_into('<I', image, site, new)
        docs.append({'site': hex(site), 'old': hex(old), 'new': hex(new), 'target': hex(target)})
    if check:
        print(json.dumps(docs, indent=2))
        return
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
    doc = {'sites': docs, 'sha256': __import__('hashlib').sha256(path.read_bytes()).hexdigest()}
    (base / 'special-aim.json').write_text(json.dumps(doc, indent=2) + '\n', encoding='utf-8')
    meta = next(base.glob('p4r*-build.json'), None)
    if meta:
        m = json.loads(meta.read_text(encoding='utf-8'))
        m.setdefault('sha256', {})['main'] = doc['sha256']
        m['special_aim'] = doc
        meta.write_text(json.dumps(m, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(doc, indent=2))


if __name__ == '__main__':
    main()
