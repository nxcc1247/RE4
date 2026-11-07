"""Pack a 3-segment AArch64 ELF shared object into an uncompressed NSO.

  py elf2nso.py <in.elf> <out nso> [--build-id <hex>]

Segments must be text RX at 0, then rodata R, then data RW (+bss), all page aligned.
No compression and no hash-check flags, so loaders take the bytes as they are; the
segment hashes are still filled in.
"""
import argparse, hashlib, struct
from pathlib import Path

PT_LOAD, PT_DYNAMIC = 1, 2
DT_HASH, DT_STRTAB, DT_SYMTAB, DT_STRSZ = 4, 5, 6, 10


def load_segments(b):
    assert b[:4] == b'\x7fELF' and b[4] == 2 and b[5] == 1, 'need ELF64 little endian'
    assert struct.unpack_from('<H', b, 18)[0] == 183, 'need AArch64'
    phoff, = struct.unpack_from('<Q', b, 32)
    phentsize, phnum = struct.unpack_from('<HH', b, 54)
    loads, dyn = [], None
    for k in range(phnum):
        p_type, p_flags, p_off, p_vaddr, _, p_filesz, p_memsz, _ = struct.unpack_from('<IIQQQQQQ', b, phoff + k * phentsize)
        if p_type == PT_LOAD:
            loads.append((p_vaddr, p_flags, b[p_off:p_off + p_filesz], p_memsz))
        elif p_type == PT_DYNAMIC:
            dyn = (p_vaddr, b[p_off:p_off + p_filesz])
    loads.sort()
    assert [f for _, f, _, _ in loads] == [5, 4, 6], f'segment flags {[f for _, f, _, _ in loads]}'
    assert loads[0][0] == 0 and all(v % 0x1000 == 0 for v, _, _, _ in loads)
    return loads, dyn


def dyn_tags(dyn):
    tags, i = {}, 0
    while i + 16 <= len(dyn[1]):
        t, v = struct.unpack_from('<QQ', dyn[1], i)
        if t == 0:
            break
        tags.setdefault(t, v)
        i += 16
    return tags


def pack(elf, build_id=b''):
    b = Path(elf).read_bytes()
    loads, dyn = load_segments(b)
    (tv, _, tb, tm), (rv, _, rb, rm), (dv, _, db, dm) = loads
    tags = dyn_tags(dyn)
    nsyms = struct.unpack_from('<I', b'' + _vread(loads, tags[DT_HASH], 8), 4)[0]
    hdr = bytearray(0x100)
    hdr[0:4] = b'NSO0'
    off = 0x100
    segs = []
    for vaddr, data in ((tv, tb), (rv, rb), (dv, db)):
        segs.append((off, vaddr, len(data)))
        off += len(data)
    struct.pack_into('<III', hdr, 0x10, *segs[0])
    struct.pack_into('<III', hdr, 0x20, *segs[1])
    struct.pack_into('<III', hdr, 0x30, *segs[2])
    struct.pack_into('<I', hdr, 0x3C, dm - len(db))                    # bss size
    hdr[0x40:0x60] = build_id.ljust(0x20, b'\0')[:0x20]
    struct.pack_into('<III', hdr, 0x60, len(tb), len(rb), len(db))    # stored sizes (uncompressed)
    struct.pack_into('<II', hdr, 0x90, tags[DT_STRTAB] - rv, tags[DT_STRSZ])
    struct.pack_into('<II', hdr, 0x98, tags[DT_SYMTAB] - rv, nsyms * 24)
    for k, data in enumerate((tb, rb, db)):
        hdr[0xA0 + k * 0x20:0xC0 + k * 0x20] = hashlib.sha256(data).digest()
    return bytes(hdr) + tb + rb + db


def _vread(loads, vaddr, n):
    for v, _, data, _ in loads:
        if v <= vaddr < v + len(data):
            return data[vaddr - v:vaddr - v + n]
    raise ValueError(f'{vaddr:#x} not in a loaded segment')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('elf'); ap.add_argument('out'); ap.add_argument('--build-id', default='')
    a = ap.parse_args()
    data = pack(a.elf, bytes.fromhex(a.build_id))
    Path(a.out).write_bytes(data)
    print(a.out, len(data), 'bytes')
