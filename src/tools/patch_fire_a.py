"""FireA: exactly one four-byte NOP appended to the final main IPS.

The held/ready calibration stays active during fire by replacing the
`state+0x6C=1` publish in r8_fire_pose:

    main+0x5597A4  B9006E88  str w8,[x20,#0x6c]  ->  D503201F  nop

Patch mode appends one record to the existing main IPS, so every earlier record
and every other payload byte stays untouched.  It is fail-closed: it accepts
only the exact original word and proves the new record set reproduces exactly
the one-word image before writing.

Check mode parses the IPS32 file strictly and verifies the appended record
only, relative to the IPS prefix:

  - the last record is the canonical literal record at main+0x5597A4+0x100,
    length 4, payload D503201F, and it is the only such appended record;
  - applying only the preceding records to the real module image restores
    B9006E88 at main+0x5597A4;
  - prefix-applied and fully applied images differ in exactly those four
    bytes, and F45BC stays BD052A60 in both.

Check mode does not authenticate the prefix: its earlier records, their origin
and the module dump are trusted as the baseline.  Missing, duplicate,
malformed, non-canonical or trailing data is rejected.

Usage:
  patch_fire_a.py <package dir>          apply exactly one appended record
  patch_fire_a.py <package dir> --check  verify the append relative to the prefix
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
NEW_BYTES = NEW.to_bytes(4, 'little')
IPS_SITE = SITE + 0x100   # IPS32 offsets carry Eden's 0x100 NSO header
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


def parse_ips32(raw, path):
    """Parse IPS32 strictly: complete records, EEOF exactly at end of file.

    Returns (raw offset, flat offset, payload, is rle, record start) tuples.
    """
    if raw[:5] != b'IPS32':
        fail(f'{path.name}: not an IPS32 file')
    records, i = [], 5
    while raw[i:i + 4] != b'EEOF':
        if i + 6 > len(raw):
            fail(f'{path.name}: truncated or missing EEOF at {i:#x}')
        offset = int.from_bytes(raw[i:i + 4], 'big')
        n = int.from_bytes(raw[i + 4:i + 6], 'big')
        rle = n == 0
        start, i = i, i + 6
        if rle:
            if i + 3 > len(raw):
                fail(f'{path.name}: truncated RLE record at {start:#x}')
            n = int.from_bytes(raw[i:i + 2], 'big')
            if n == 0:
                fail(f'{path.name}: empty RLE record at {start:#x}')
            data = bytes([raw[i + 2]]) * n
            i += 3
        else:
            if i + n > len(raw):
                fail(f'{path.name}: record at {start:#x} length {n} runs past EOF')
            data = raw[i:i + n]
            i += n
        flat = offset - 0x100
        if flat < 0:
            fail(f'{path.name}: record offset {offset:#x} is below the image header')
        records.append((offset, flat, bytes(data), rle, start))
    i += 4
    if i != len(raw):
        fail(f'{path.name}: {len(raw) - i} trailing byte(s) after EEOF at {i:#x}')
    return records


def check_appended_record(records, path):
    """Verify the appended record relative to the IPS prefix.

    The prefix is applied to the real module image; its provenance and its
    other records are not authenticated.
    """
    if not records:
        fail(f'{path.name}: no IPS records; the appended fire-a record is missing')
    prefix, last = records[:-1], records[-1]
    offset, flat, data, rle, start = last
    if offset != IPS_SITE:
        fail(f'{path.name}: last IPS record at {start:#x} targets {offset:#x}, '
             f'expected {IPS_SITE:#x} (main+{SITE:#x} + 0x100)')
    if rle or len(data) != 4:
        fail(f'{path.name}: last IPS record is not a canonical literal 4-byte '
             f'record (rle={rle}, len={len(data)})')
    if data != NEW_BYTES:
        fail(f'{path.name}: last IPS record writes {data.hex()}, '
             f'expected {NEW_BYTES.hex()}')
    appended = [r for r in records
                if r[0] == IPS_SITE and not r[3] and r[2] == NEW_BYTES]
    if len(appended) != 1:
        fail(f'{path.name}: expected exactly one appended fire-a record, '
             f'found {len(appended)}')
    try:
        original = pd.flat('main')
    except (OSError, ValueError) as exc:
        fail(f'cannot read real main baseline: {exc}')
    image = apply_records(original, [(r[1], r[2]) for r in prefix])
    have = word(image, SITE)
    if have != OLD:
        fail(f'{path.name}: IPS prefix restores {have:#010x} at main+{SITE:#x}, '
             f'expected original {OLD:#010x}')
    verify_f45bc(image)
    full = apply_records(image, [(flat, data)])
    changed = [i for i in range(len(image)) if image[i] != full[i]]
    if changed != list(range(SITE, SITE + 4)):
        fail(f'{path.name}: IPS prefix to full image changes {len(changed)} byte(s), '
             f'expected exactly main+{SITE:#x}..+4; got '
             f'{[hex(i) for i in changed[:16]]}')
    verify_f45bc(full)
    return full, changed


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
    records = parse_ips32(raw, ips)

    if check:
        after, changed = check_appended_record(records, ips)
        nprefix = len(records) - 1
    else:
        try:
            before = bytearray(pd.apply('main', base))
        except (OSError, ValueError, StopIteration) as exc:
            fail(f'cannot read real main baseline: {exc}')

        have = word(before, SITE)
        verify_f45bc(before)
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

        record = IPS_SITE.to_bytes(4, 'big') + (4).to_bytes(2, 'big') + NEW_BYTES
        out = raw[:-4] + record + b'EEOF'
        # Prove the new record set reproduces exactly the one-word image before writing.
        try:
            round_trip = apply_records(pd.flat('main'),
                                       [(r[1], r[2]) for r in records] + [(SITE, NEW_BYTES)])
        except (OSError, ValueError, StopIteration) as exc:
            fail(f'cannot validate new IPS records: {exc}')
        if round_trip != after:
            fail('new IPS record set does not reproduce the exact one-word image')
        nprefix = len(records)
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
        'ips_offset': hex(IPS_SITE),
        'old': hex(OLD),
        'new': hex(NEW),
        'f45bc': hex(F45BC_WORD),
        'diff_scope': 'ips_prefix_to_full_image',
        'prefix_source_authenticated': False,
        'prefix_records': nprefix,
        'prefix_diff_bytes': len(changed),
        'main_image_sha256': hashlib.sha256(after).hexdigest(),
        'main_ips_sha256': hashlib.sha256(ips.read_bytes()).hexdigest(),
    }
    if not check:
        (base / 'fire-a.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        update_metadata(base, report)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
