"""C6: redirect the special controller's 31BFD4 BL 318F50 to a module call wrapper.

The wrapper receives the original x0..x7, runs native 318F50 in full, then seeds the
real AIM_VERT/AIM_VERT2 and player yaw/relative-yaw once for a whitelisted special aim
session. This is a true CALL boundary, so caller-saved clobber is allowed; x0 return and
callee-saved registers are preserved by the C wrapper.
"""
import hashlib
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import crm_build as cb
import patchdiff as pd

MOD_DELTA = 0x23B8000
SITES = [0x31BFD4, 0x3331EC, 0x333260, 0x3336FC, 0x333958,
         0x33448C, 0x3347D4, 0x334C64, 0x334E8C]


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
    raise SystemExit(f'{name} missing')


def main():
    base, elf = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    check = '--check' in sys.argv[3:]
    image = bytearray(pd.apply('main', base))
    target = MOD_DELTA + symbol(elf, 'crm_special_318f50')
    rows = []
    for site in SITES:
        delta = target - site
        assert delta % 4 == 0 and -(1 << 27) <= delta < (1 << 27)
        new = 0x94000000 | ((delta >> 2) & 0x3FFFFFF)
        have = struct.unpack_from('<I', image, site)[0]
        if check:
            assert have == new, f'{site:#x}: {have:#010x} != {new:#010x}'
        else:
            assert have & 0xFC000000 == 0x94000000, f'{site:#x}: not BL'
            imm = have & 0x3FFFFFF
            if imm & 0x2000000:
                imm -= 0x4000000
            assert site + imm * 4 == 0x318F50, f'{site:#x}: target {site+imm*4:#x}'
            struct.pack_into('<I', image, site, new)
        rows.append({'site': hex(site), 'new': hex(new), 'target': hex(target)})
    doc = {'sites': rows, 'target': hex(target)}
    if check:
        print(json.dumps(doc, indent=2))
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
    doc['sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    (base / 'special-pose.json').write_text(json.dumps(doc, indent=2) + '\n', encoding='utf-8')
    meta = next(base.glob('p4r*-build.json'), None)
    if meta:
        m = json.loads(meta.read_text(encoding='utf-8'))
        m.setdefault('sha256', {})['main'] = doc['sha256']
        m['special_pose'] = doc
        meta.write_text(json.dumps(m, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(doc, indent=2))


if __name__ == '__main__':
    main()
