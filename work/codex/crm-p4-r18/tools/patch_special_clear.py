"""C7: hook the two confirmed post-init clears.

31BFE4: str xzr,[x21]   (AIM_VERT/+4)
33449C: str xzr,[x22]   (same rifle path)
The module trampoline decides pending/owner/controller, restores the one-shot
seed, and otherwise executes the original clear before resuming the real next
instruction. The adjacent +8 blend clear is left native.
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
SITES = [
    (0x31BFE4, 0xF90002BF, 'crm_c7_clear_grenade'),
    (0x33449C, 0xF90002DF, 'crm_c7_clear_rifle'),
]
NEAR = {
    0x31BFE4: (0x31BFE0, 0x97FFF410, 0x31BFE8, 0xB9000ABF, 0x31BFEC, 0xF9408668),
    0x33449C: (0x334498, 0x97FF92E2, 0x3344A0, 0xB9000ADF, 0x3344A4, 0x39551668),
}


def bl_target(word, addr):
    imm = word & 0x3FFFFFF
    if imm & 0x2000000:
        imm -= 0x4000000
    return addr + imm * 4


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
    rows = []
    for site, old, name in SITES:
        target = MOD_DELTA + symbol(elf, name)
        delta = target - site
        assert delta % 4 == 0 and -(1 << 27) <= delta < (1 << 27)
        new = 0x14000000 | ((delta >> 2) & 0x3FFFFFF)   # B, not BL: preserve original LR
        have = struct.unpack_from('<I', image, site)[0]
        call_addr, call_word, plus8_addr, plus8_word, resume_addr, resume_word = NEAR[site]
        call_have = struct.unpack_from('<I', image, call_addr)[0]
        assert call_have == call_word and bl_target(call_have, call_addr) == 0x319020, \
            f'{call_addr:#x} is not BL 319020'
        assert struct.unpack_from('<I', image, plus8_addr)[0] == plus8_word, \
            f'{plus8_addr:#x}: neighboring +8 clear changed'
        assert struct.unpack_from('<I', image, resume_addr)[0] == resume_word, \
            f'{resume_addr:#x}: resume instruction changed'
        if check:
            assert have == new, f'{site:#x}: {have:#010x} != {new:#010x}'
        else:
            assert have == old, f'{site:#x}: {have:#010x} != {old:#010x}'
            struct.pack_into('<I', image, site, new)
        rows.append({'site': hex(site), 'old': hex(old), 'new': hex(new),
                     'target': hex(target), 'symbol': name})
    doc = {'sites': rows}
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
    (base / 'special-clear.json').write_text(json.dumps(doc, indent=2) + '\n', encoding='utf-8')
    meta = next(base.glob('p4r*-build.json'), None)
    if meta:
        m = json.loads(meta.read_text(encoding='utf-8'))
        m.setdefault('sha256', {})['main'] = doc['sha256']
        m['special_clear'] = doc
        meta.write_text(json.dumps(m, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(doc, indent=2))


if __name__ == '__main__':
    main()
