"""Knife-only phase-0 aim_gate trampoline.

Patch subsdk0+0x34191c/0x341920:
  cmp w0,#2   -> nop
  b.ne fail   -> b module crm_phase0_bridge

The module trampoline preserves x17, allows only P+0x115==0x0B in phase 0 (sub<=4),
keeps the original pointer mode w0==2 sub<=3, then branches back to the real
phase_ok (subsdk0+0x3419bc) or fail (subsdk0+0x341aac). All common checks still run.

Usage: patch_knife_phase0.py <base dir> <subsdk1.elf> [--check]
"""
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import crm_build as cb
import patchdiff as pd

SUB_BASE = 0x1CC0000
MOD_DELTA = 0x23B8000
SITE = 0x341920
CMP_SITE = 0x34191C
OLD_CMP = 0x7100081F
OLD_BNE = 0x54000C61
NOP = 0xD503201F
PHASE_OK = 0x3419BC


def symbol(elf, name):
    b = Path(elf).read_bytes()
    shoff, = struct.unpack_from('<Q', b, 0x28)
    shentsize, shnum = struct.unpack_from('<HH', b, 0x3A)
    secs = [struct.unpack_from('<IIQQQQIIQQ', b, shoff + i * shentsize) for i in range(shnum)]
    for s in secs:
        if s[1] == 2:
            st = secs[s[6]]
            for k in range(s[5] // 24):
                n, _, _, _, v, _ = struct.unpack_from('<IBBHQQ', b, s[4] + k * 24)
                nm = b[st[4] + n:b.index(b'\0', st[4] + n)].decode()
                if nm == name:
                    return v
    raise SystemExit(f'{name} not in module symbol table')


def main():
    base = Path(sys.argv[1]).resolve()
    elf = Path(sys.argv[2]).resolve()
    check = '--check' in sys.argv[3:]
    sym = symbol(elf, 'crm_phase0_bridge')
    target = MOD_DELTA + sym
    branch = target - (SUB_BASE + SITE)
    assert branch % 4 == 0 and -(1 << 27) <= branch < (1 << 27), hex(branch)
    new_b = 0x14000000 | ((branch >> 2) & 0x3FFFFFF)
    image = bytearray(pd.apply('subsdk0', base))
    cmp_have = struct.unpack_from('<I', image, CMP_SITE)[0]
    b_have = struct.unpack_from('<I', image, SITE)[0]
    if check:
        assert cmp_have == NOP and b_have == new_b, hex(cmp_have) + ' ' + hex(b_have)
        print(json.dumps({'cmp_site': hex(CMP_SITE), 'cmp': hex(NOP),
                          'b_site': hex(SITE), 'b': hex(new_b), 'target': hex(target)}, indent=2))
        return
    assert cmp_have == OLD_CMP, f'{CMP_SITE:#x}: {cmp_have:#010x}'
    assert b_have == OLD_BNE, f'{SITE:#x}: {b_have:#010x}'
    struct.pack_into('<I', image, CMP_SITE, NOP)
    struct.pack_into('<I', image, SITE, new_b)
    orig = pd.flat('subsdk0')
    recs = []
    for s, e in pd.diff_ranges(orig, image, gap=0):
        while s < e:
            n = min(e - s, 0xFFFF)
            recs.append((s + 0x100, bytes(image[s:s + n])))
            s += n
    path = base / f'{pd.MODULES["subsdk0"]}.ips'
    cb.write_ips(path, recs)
    assert pd.apply('subsdk0', base) == image
    doc = {'cmp_site': hex(CMP_SITE), 'cmp': hex(NOP), 'b_site': hex(SITE),
           'b': hex(new_b), 'target': hex(target), 'phase_ok': hex(SUB_BASE + PHASE_OK),
           'symbol_offset': hex(sym),
           'sha256': __import__('hashlib').sha256(path.read_bytes()).hexdigest()}
    (base / 'knife-phase0.json').write_text(json.dumps(doc, indent=2) + '\n', encoding='utf-8')
    meta = next(base.glob('p4r*-build.json'), None)
    if meta:
        m = json.loads(meta.read_text(encoding='utf-8'))
        m.setdefault('sha256', {})['subsdk0'] = doc['sha256']
        m['knife_phase0'] = doc
        meta.write_text(json.dumps(m, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(doc, indent=2))


if __name__ == '__main__':
    main()
