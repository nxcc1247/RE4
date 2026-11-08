"""Fire-A patch builder (fail-closed) — fire-review only.

The patch keeps the ready (held) calibration during fire by turning the
`+0x6C=1` publish in r8_fire_pose into a NOP:

    flat 0x5597A4 : 88 6e 00 b9 (str w8,[x20,#0x6c])  ->  1f 20 03 d5 (nop)

Every check runs before anything is written; any mismatch exits non-zero and
leaves no artifact.

Usage:
  py fire_fix_a.py patch <src.ips> <dst.ips> --orig <flat.bin> [--force]
  py fire_fix_a.py selftest <src.ips> <flat.bin> [--workdir <dir>]
  py fire_fix_a.py sim <c5-fire.log>
"""
import hashlib
import struct
import sys
import tempfile
from pathlib import Path

ANCHOR = 0x5597A4
OLD = 0xB9006E88          # str w8,[x20,#0x6c]
NEW = 0xD503201F          # nop
# r8_fire_pose neighbourhood (0x5596E8 ldr w8,[x20,#0x6c] ; 0x5597A8 r8_fire_done)
NEAR = (0x5596E8, 0xB9406E88), (0x5597A8, 0xF9407BE8)
FLAT_LEN = 0xB2C738        # original main flat image length


class Reject(Exception):
    pass


def parse_ips(path):
    b = Path(path).read_bytes()
    if b[:5] != b'IPS32' or b[-4:] != b'EEOF':
        raise Reject('source is not IPS32/EEOF')
    i, out = 5, []
    while b[i:i + 4] != b'EEOF':
        if i + 6 > len(b):
            raise Reject('truncated IPS header')
        off = int.from_bytes(b[i:i + 4], 'big')
        n = int.from_bytes(b[i + 4:i + 6], 'big')
        i += 6
        if n == 0:
            if i + 3 > len(b):
                raise Reject('truncated IPS RLE record')
            n = int.from_bytes(b[i:i + 2], 'big')
            data = bytes([b[i + 2]]) * n
            i += 3
        else:
            if i + n > len(b):
                raise Reject('truncated IPS record body')
            data = b[i:i + n]
            i += n
        out.append((off - 0x100, bytes(data)))
    return b, out


def apply_records(flat, recs):
    img = bytearray(flat)
    for off, data in recs:
        if off < 0 or off + len(data) > len(img):
            raise Reject(f'IPS record outside image: {off:#x}+{len(data)}')
        img[off:off + len(data)] = data
    return img


def build(src, flat_path, dst_path, force=False):
    src, dst, flat_path = Path(src), Path(dst_path), Path(flat_path)
    if not src.is_file():
        raise Reject(f'source IPS missing: {src}')
    if not flat_path.is_file():
        raise Reject(f'baseline flat missing: {flat_path}')
    if dst.exists() and not force:
        raise Reject(f'destination exists (refusing to overwrite): {dst}')
    if not dst.parent.is_dir():
        raise Reject(f'destination directory missing: {dst.parent}')
    if dst.resolve() == src.resolve():
        raise Reject('destination equals source')
    flat = flat_path.read_bytes()
    if len(flat) != FLAT_LEN:
        raise Reject(f'baseline flat length {len(flat):#x} != expected {FLAT_LEN:#x}')
    raw, recs = parse_ips(src)
    img = apply_records(flat, recs)
    word = struct.unpack_from('<I', img, ANCHOR)[0]
    if word != OLD:
        raise Reject(f'anchor {ANCHOR:#x} = {word:#010x}, expected {OLD:#010x}')
    for addr, want in NEAR:
        got = struct.unpack_from('<I', img, addr)[0]
        if got != want:
            raise Reject(f'near anchor {addr:#x} = {got:#010x}, expected {want:#010x}')
    rec = struct.pack('>I', ANCHOR + 0x100) + struct.pack('>H', 4) + struct.pack('<I', NEW)
    out = raw[:-4] + rec + b'EEOF'
    _, recs_out = parse_ips_bytes(out)
    new_img = apply_records(flat, recs_out)
    diff = [i for i in range(len(img)) if img[i] != new_img[i]]
    if len(diff) != 4 or diff[0] != ANCHOR:
        raise Reject(f'patched image changes {len(diff)} bytes at {[hex(i) for i in diff[:8]]}')
    return out, img, new_img, diff


def parse_ips_bytes(b):
    import io
    with tempfile.NamedTemporaryFile(delete=False, suffix='.ips') as fh:
        fh.write(b)
        tmp = fh.name
    try:
        return parse_ips(tmp)
    finally:
        Path(tmp).unlink(missing_ok=True)


def patch(src, dst, orig, force=False):
    out, before, after, diff = build(src, orig, dst, force)
    Path(dst).write_bytes(out)
    print(f'patch: {src} -> {dst} ({len(out)} bytes)')
    print(f'  anchor {ANCHOR:#x}: {OLD:#010x} -> {NEW:#010x}')
    print(f'  bytes changed over the whole image: {len(diff)} at {[hex(i) for i in diff]}')
    print(f'  sha256: {hashlib.sha256(out).hexdigest()}')
    return 0


def selftest(src, flat, workdir=None):
    work = Path(workdir or tempfile.mkdtemp(prefix='fire-a-selftest-'))
    work.mkdir(parents=True, exist_ok=True)
    flat_bytes = Path(flat).read_bytes()
    fails = 0

    def expect_reject(name, fn):
        nonlocal fails
        try:
            fn()
        except Reject as exc:
            print(f'PASS {name}: rejected ({exc})')
            return
        print(f'FAIL {name}: not rejected')
        fails += 1

    good = work / 'good.ips'
    print(f'PASS happy path' if patch(src, good, flat) == 0 else 'FAIL happy')
    expect_reject('existing destination', lambda: patch(src, good, flat))
    raw = Path(src).read_bytes()
    bad = work / 'bad-anchor.ips'
    bad.write_bytes(raw[:-4] + struct.pack('>I', ANCHOR + 0x100) + struct.pack('>H', 4)
                    + struct.pack('<I', OLD ^ 1) + b'EEOF')
    expect_reject('wrong anchor IPS', lambda: patch(bad, work / 'wrong.ips', flat))
    bad2 = work / 'bad-near.ips'
    bad2.write_bytes(raw[:-4] + struct.pack('>I', NEAR[0][0] + 0x100) + struct.pack('>H', 4)
                     + struct.pack('<I', NEAR[0][1] ^ 1) + b'EEOF')
    expect_reject('wrong near anchor IPS', lambda: patch(bad2, work / 'wrong2.ips', flat))
    expect_reject('short flat', lambda: patch(src, work / 'short.ips', _short(flat_bytes, work)))
    leaked = [p.name for p in work.iterdir() if p.name.startswith('wrong') or p.name == 'short.ips']
    if leaked:
        print(f'FAIL artifacts written on rejection: {leaked}')
        fails += 1
    else:
        print('PASS no artifact on rejection')
    print(f'RESULT {"ALL PASS" if not fails else f"FAIL ({fails})"}')
    return 1 if fails else 0


def _short(flat_bytes, work):
    p = work / 'short.flat'
    p.write_bytes(flat_bytes[:-16])
    return p


def sim(log):
    import c5_analyze as A
    recs = A.parse(log)
    by = {r['cam']: r for r in recs}
    fires, prev = [], None
    for c in sorted(by):
        r = by[c]
        if r['f6c'] == 2 and (prev is None or prev['f6c'] != 2):
            fires.append(c)
        prev = r
    print('simulation only (no identity claims, not a fix verification)')
    for c in fires:
        a, b = by.get(c - 1), by.get(c)
        if not (a and b):
            continue
        H = A.m3(a['R'])
        Nf = A.mul(A.tr(A.m3(b['R'])), A.m3(b['C']))
        Na = A.mul(A.tr(A.m3(a['R'])), A.m3(a['C']))
        Cf, Ca = A.mul(H, Nf), A.mul(H, Na)
        print(f'  cam {c} pitch {b["pitch"]:6.1f}: entry step {A.rot_angle(b["C"], a["C"]):5.2f}'
              f' -> {A.rot_angle(Cf, Ca):5.2f} deg; arc '
              f'{max(A.rot_angle(by[k]["C"], b["C"]) for k in range(c, c + 24) if k in by):5.2f}'
              f' -> {max(A.rot_angle(A.mul(H, A.mul(A.tr(A.m3(by[k]["R"])), A.m3(by[k]["C"]))), Cf) for k in range(c, c + 24) if k in by):5.2f} deg')
    return 0


if __name__ == '__main__':
    args = [a for a in sys.argv[1:]]
    if not args:
        print(__doc__)
        sys.exit(2)
    mode = args.pop(0)
    if mode == 'patch':
        if len(args) < 3 or '--orig' not in args:
            print(__doc__)
            sys.exit(2)
        src, dst = args[0], args[1]
        orig = args[args.index('--orig') + 1]
        try:
            sys.exit(patch(src, dst, orig, '--force' in args))
        except Reject as exc:
            print(f'REJECT: {exc}')
            sys.exit(1)
    if mode == 'selftest':
        if len(args) < 2:
            print(__doc__)
            sys.exit(2)
        wd = args[args.index('--workdir') + 1] if '--workdir' in args else None
        sys.exit(selftest(args[0], args[1], wd))
    if mode == 'sim':
        sys.exit(sim(args[0]))
    print(__doc__)
    sys.exit(2)
