"""FireA: exactly one four-byte NOP in the final main IPS.

The held/ready calibration stays active during fire by replacing the
`state+0x6C=1` publish in r8_fire_pose:

    main+0x5597A4  B9006E88  str w8,[x20,#0x6c]  ->  D503201F  nop

The patch is appended to the existing main IPS, so every earlier record and
every other payload byte stays untouched.  It is intentionally fail-closed:
patch mode accepts only the exact original word, check mode accepts only the
exact patched word, and both verify the whole applied image has no other
difference from the pre-patch image.  F45BC must remain BD052A60.

Usage:
  patch_fire_a.py <package dir>          apply exactly one appended record
  patch_fire_a.py <package dir> --check  verify the applied image only
"""
import hashlib
import json
import os
import struct
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import patchdiff as pd

SITE = 0x5597A4
OLD = 0xB9006E88          # str w8,[x20,#0x6c]
NEW = 0xD503201F          # nop
F45BC = 0xF45BC
F45BC_WORD = 0xBD052A60   # must remain the original instruction
MAIN_IPS = pd.MODULES['main'] + '.ips'


def fail(message):
    raise SystemExit(f'fire-a: {message}')


def word(image, address):
    return struct.unpack_from('<I', image, address)[0]


def check_ips_framing(raw, path):
    if raw[:5] != b'IPS32' or raw[-4:] != b'EEOF':
        fail(f'{path.name}: not an IPS32/EEOF file')


def apply_records(flat, records):
    image = bytearray(flat)
    for offset, data in records:
        if offset < 0 or offset + len(data) > len(image):
            fail(f'IPS record outside main image: {offset:#x}+{len(data)}')
        image[offset:offset + len(data)] = data
    return image


def write_atomic(path, data):
    fd, name = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=path.parent)
    os.close(fd)
    tmp = Path(name)
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def update_metadata(base, report):
    """Keep generated metadata consistent without making it authoritative."""
    candidates = [base / 'nogyro-build.json']
    candidates.extend(base.glob('p4r*-build.json'))
    for path in candidates:
        if not path.is_file():
            continue
        try:
            doc = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError) as exc:
            fail(f'cannot update {path.name}: {exc}')
        sha = doc.get('sha256')
        if isinstance(sha, dict):
            for key in list(sha):
                if key == 'main' or key == MAIN_IPS:
                    sha[key] = report['main_ips_sha256']
        doc['fire_a'] = report
        path.write_text(json.dumps(doc, indent=1) + '\n', encoding='utf-8')


def verify_f45bc(image):
    got = word(image, F45BC)
    if got != F45BC_WORD:
        fail(f'F45BC is {got:#010x}, expected unchanged {F45BC_WORD:#010x}')


def main():
    if len(sys.argv) < 2:
        fail('usage: patch_fire_a.py <package dir> [--check]')
    base = Path(sys.argv[1]).resolve()
    check = '--check' in sys.argv[2:]
    ips = base / MAIN_IPS
    if not base.is_dir() or not ips.is_file():
        fail(f'missing package/main IPS: {ips}')

    raw = ips.read_bytes()
    check_ips_framing(raw, ips)
    try:
        records = pd.records(ips)
        before = bytearray(pd.apply('main', base))
    except (OSError, ValueError, StopIteration) as exc:
        fail(f'cannot read real main baseline: {exc}')

    have = word(before, SITE)
    verify_f45bc(before)
    if check:
        if have != NEW:
            fail(f'main+{SITE:#x} is {have:#010x}, expected patched {NEW:#010x}')
        after = before
    else:
        if have == NEW:
            fail(f'main+{SITE:#x} is already patched; refusing a duplicate record')
        if have != OLD:
            fail(f'main+{SITE:#x} is {have:#010x}, expected original {OLD:#010x}')

        after = bytearray(before)
        struct.pack_into('<I', after, SITE, NEW)
        changed = [i for i in range(len(before)) if before[i] != after[i]]
        if changed != list(range(SITE, SITE + 4)):
            fail(f'instruction edit changes unexpected bytes: {[hex(i) for i in changed[:16]]}')
        verify_f45bc(after)

        record = (SITE + 0x100).to_bytes(4, 'big') + (4).to_bytes(2, 'big') + NEW.to_bytes(4, 'little')
        out = raw[:-4] + record + b'EEOF'
        # Prove the new record set reproduces exactly the one-word image before writing.
        try:
            round_trip = apply_records(pd.flat('main'), records + [(SITE, NEW.to_bytes(4, 'little'))])
        except (OSError, ValueError, StopIteration) as exc:
            fail(f'cannot validate new IPS records: {exc}')
        if round_trip != after:
            fail('new IPS record set does not reproduce the exact one-word image')
        write_atomic(ips, out)
        try:
            after = bytearray(pd.apply('main', base))
        except (OSError, ValueError, StopIteration) as exc:
            fail(f'cannot re-read patched main IPS: {exc}')
        changed = [i for i in range(len(before)) if before[i] != after[i]]
        if changed != list(range(SITE, SITE + 4)):
            fail(f'patched image changes unexpected bytes: {[hex(i) for i in changed[:16]]}')
        verify_f45bc(after)

    if word(after, SITE) != NEW:
        fail(f'final main+{SITE:#x} is not patched')
    verify_f45bc(after)
    report = {
        'status': 'verified_patched' if check else 'patched',
        'module': 'main',
        'site': hex(SITE),
        'ips_offset': hex(SITE + 0x100),
        'old': hex(OLD),
        'new': hex(NEW),
        'f45bc': hex(F45BC_WORD),
        'main_diff_bytes': 4,
        'main_image_sha256': hashlib.sha256(after).hexdigest(),
        'main_ips_sha256': hashlib.sha256(ips.read_bytes()).hexdigest(),
    }
    if not check:
        (base / 'fire-a.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        update_metadata(base, report)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
