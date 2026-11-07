"""Apply IPS patch sets to the real RE4 1.0.2 modules (Eden NSO dumps) and compare them.

  py patchdiff.py diff <patch dir A> <patch dir B> [--module main] [--show 40]
  py patchdiff.py dis  <patch dir|orig> <module> <addr> [count]

Eden dumps the NSO before patching: 0x100 header + flat image, so flat = file[0x100:].
IPS offsets are flat + 0x100.
"""
import argparse, hashlib, os, struct, sys
from pathlib import Path

DUMP = Path(os.environ.get('CRM_NSO_DIR', 'E:/NS1-GAMES/dump/010099A00BC1E000/nso'))
MODULES = {
    'main': '82C2A04A21D3E0B850F273D4149C9003',
    'sdk': 'F7C7B7A90ECDC2D41C97508CC7236B8AF973B76C',
    'subsdk0': '2E8D3A967B3539EB77F50D1647380378CD481ACF',
    'rtld': 'E701850BDB94823AFB3C0F133137832BF0E8D666',
}
TEXT_END = {'main': 0x655850, 'sdk': 0x4E7960, 'subsdk0': 0x3418C8, 'rtld': 0x19A0}


def flat(module, dump=DUMP):
    # Accept the user's original compressed ExeFS as well as Eden's flat dumps.
    original = Path(dump) / module
    if original.is_file():
        b = original.read_bytes()
        if b[:4] != b'NSO0' or b[0x40:0x60].hex().upper() != MODULES[module].ljust(64, '0'):
            raise ValueError(f'{module}: expected RE4 1.0.2 NSO build ID')
        flags = struct.unpack_from('<I', b, 12)[0]
        segments = []
        for k in range(3):
            off, va, size = struct.unpack_from('<III', b, 0x10 + k * 16)
            stored = struct.unpack_from('<I', b, 0x60 + k * 4)[0]
            data = b[off:off + stored]
            if flags & (1 << k):
                import lz4.block
                data = lz4.block.decompress(data, uncompressed_size=size)
            if len(data) != size or hashlib.sha256(data).digest() != b[0xa0 + k * 32:0xc0 + k * 32]:
                raise ValueError(f'{module}: invalid segment {k}')
            segments.append((va, data))
        result = bytearray(max(va + len(data) for va, data in segments))
        for va, data in segments:
            result[va:va + len(data)] = data
        return result
    p = next(Path(dump).glob(f'{module}-*.nso'))
    return bytearray(p.read_bytes()[0x100:])


def records(path):
    b = Path(path).read_bytes()
    if b[:5] != b'IPS32':
        raise ValueError(f'{path}: not IPS32')
    i, out = 5, []
    while b[i:i + 4] != b'EEOF':
        off = int.from_bytes(b[i:i + 4], 'big')
        n = int.from_bytes(b[i + 4:i + 6], 'big')
        i += 6
        if n == 0:
            n = int.from_bytes(b[i:i + 2], 'big')
            data = bytes([b[i + 2]]) * n
            i += 3
        else:
            data = b[i:i + n]
            i += n
        out.append((off - 0x100, bytes(data)))
    return out


def apply(module, patch_dir, dump=DUMP):
    img = flat(module, dump)
    if str(patch_dir) == 'orig':
        return img
    for off, data in records(Path(patch_dir) / f'{MODULES[module]}.ips'):
        if off < 0 or off + len(data) > len(img):
            raise ValueError(f'{module}: IPS record outside module image')
        img[off:off + len(data)] = data
    return img


def diff_ranges(a, b, gap=8):
    """Ranges of differing bytes; up to `gap` equal bytes inside one range are tolerated."""
    n = min(len(a), len(b))
    out, start, last = [], None, None
    for i in range(n):
        if a[i] != b[i]:
            if start is None:
                start = i
            elif i - last - 1 > gap:
                out.append((start, last + 1))
                start = i
            last = i
    if start is not None:
        out.append((start, last + 1))
    return out


_cs = None


def dis(img, addr, count):
    global _cs
    if _cs is None:
        from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
        _cs = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    code = bytes(img[addr:addr + count * 4])
    lines = []
    for k in range(0, len(code), 4):
        ins = list(_cs.disasm(code[k:k + 4], addr + k))
        lines.append(f'{addr + k:#08x}: ' + (f'{ins[0].mnemonic} {ins[0].op_str}' if ins else f'.word {int.from_bytes(code[k:k+4], "little"):#010x}'))
    return lines


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    d = sub.add_parser('diff')
    d.add_argument('a'); d.add_argument('b')
    d.add_argument('--module', choices=list(MODULES))
    d.add_argument('--show', type=int, default=40)
    d.add_argument('--dump', default=str(DUMP))
    s = sub.add_parser('dis')
    s.add_argument('patch'); s.add_argument('module'); s.add_argument('addr'); s.add_argument('count', nargs='?', default='12')
    s.add_argument('--dump', default=str(DUMP))
    a = ap.parse_args()
    if a.cmd == 'dis':
        img = apply(a.module, a.patch, a.dump)
        print('\n'.join(dis(img, int(a.addr, 0) & ~3, int(a.count, 0))))
        return
    for m in ([a.module] if a.module else MODULES):
        A, B = apply(m, a.a, a.dump), apply(m, a.b, a.dump)
        rs = diff_ranges(A, B)
        nbytes = sum(e - s for s, e in rs)
        print(f'== {m}: {len(rs)} ranges, {nbytes} bytes differ')
        for s, e in rs[:a.show]:
            where = 'tail' if s >= TEXT_END[m] else 'code'
            print(f'  [{where}] {s:#08x}..{e:#08x} ({e - s} B)')
            if e - s <= 32:
                s4, n4 = s & ~3, ((e + 3) & ~3) - (s & ~3)
                for x, y in zip(dis(A, s4, n4 // 4), dis(B, s4, n4 // 4)):
                    print(f'      A {x:48} | B {y.split(": ", 1)[1]}')
        if len(rs) > a.show:
            print(f'  ... {len(rs) - a.show} more')


if __name__ == '__main__':
    main()
