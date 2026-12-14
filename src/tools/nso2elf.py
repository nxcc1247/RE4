"""Turn an Eden NSO dump (0x100 header + flat image) into an ELF64 that Ghidra/REA can load.

  py nso2elf.py <dump.nso> <out.elf> [--patch <patch dir>]

Segments keep their real addresses (module base 0), permissions come from the NSO layout,
and PT_DYNAMIC points at the module's own dynamic table so exported/imported symbols load.
With --patch the IPS file for this module is applied first (to read mod code in context).
"""
import argparse, struct, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import patchdiff as pd

PT_LOAD, PT_DYNAMIC = 1, 2
PF_X, PF_W, PF_R = 1, 2, 4
FILE_BASE = 0x10000


def convert(src, dst, patch=None):
    raw = Path(src).read_bytes()
    flat = bytearray(raw[0x100:])
    if patch:
        bid = raw[0x40:0x60].hex().upper()
        name = next(m for m, s in pd.MODULES.items() if bid.startswith(s))
        for off, data in pd.records(Path(patch) / f'{pd.MODULES[name]}.ips'):
            flat[off:off + len(data)] = data
    (t, ts), (r, rs), (d, ds) = [struct.unpack_from('<III', raw, 0x10 + i * 0x10)[1:] for i in range(3)]
    bss = struct.unpack_from('<I', raw, 0x3C)[0]
    mod0 = struct.unpack_from('<I', flat, 4)[0]
    assert flat[mod0:mod0 + 4] == b'MOD0', 'no MOD0 header'
    dyn = mod0 + struct.unpack_from('<i', flat, mod0 + 4)[0]
    n = 0
    while struct.unpack_from('<Q', flat, dyn + n * 16)[0] != 0:
        n += 1
    dyn_size = (n + 1) * 16

    def ph(kind, flags, vaddr, filesz, memsz, align=0x1000):
        return struct.pack('<IIQQQQQQ', kind, flags, FILE_BASE + vaddr, vaddr, vaddr, filesz, memsz, align)

    phdrs = [ph(PT_LOAD, PF_R | PF_X, t, r - t, r - t),
             ph(PT_LOAD, PF_R, r, d - r, d - r),
             ph(PT_LOAD, PF_R | PF_W, d, ds, ds + bss),
             ph(PT_DYNAMIC, PF_R | PF_W, dyn, dyn_size, dyn_size, 8)]
    ehdr = b'\x7fELF' + bytes([2, 1, 1, 0]) + bytes(8)
    # ET_EXEC so Ghidra keeps base 0 (it rebases ET_DYN at 0 to 0x100000) and addresses match the game.
    ehdr += struct.pack('<HHIQQQIHHHHHH', 2, 183, 1, 0, 64, 0, 0, 64, 56, len(phdrs), 64, 0, 0)
    out = bytearray(ehdr + b''.join(phdrs))
    out += bytes(FILE_BASE - len(out))
    out += flat[:d + ds]
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    Path(dst).write_bytes(bytes(out))
    return {'text': (t, r - t), 'rodata': (r, d - r), 'data': (d, ds), 'bss': bss, 'dynamic': dyn, 'dyn_entries': n}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('dst'); ap.add_argument('--patch')
    a = ap.parse_args()
    info = convert(a.src, a.dst, a.patch)
    print({k: (tuple(hex(x) for x in v) if isinstance(v, tuple) else hex(v)) for k, v in info.items()})
