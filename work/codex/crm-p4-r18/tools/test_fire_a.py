"""FireA --check contract tests.

Positive and negative cases for the appended-record contract:

  - the real patched package passes and reports a prefix-scoped four-byte diff;
  - the real control package without the append is rejected;
  - a temp copy of the patched package passes and nothing is written into it;
  - a prefix edit away from the site still passes, proving check does not
    authenticate prefix provenance;
  - missing, duplicate, non-last, non-canonical, truncated and trailing-data
    IPS records, a wrong payload/offset and a prefix that no longer restores
    the original word are all rejected.

The two real packages are only read.  Every tampered variant is written to a
fresh temporary directory on the D: drive and removed afterwards.

Usage:
  test_fire_a.py <patched package> <control package>

Run with CRM_NSO_DIR pointing at the real module dump (main) and PYTHONPATH
including the pydeps directory.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE / 'patch_fire_a.py'
MAIN_IPS = '82C2A04A21D3E0B850F273D4149C9003.ips'
SITE = 0x5597A4
IPS_SITE = SITE + 0x100
OLD = 0xB9006E88
NEW = 0xD503201F
NEW_BYTES = NEW.to_bytes(4, 'little')
F45BC = 0xF45BC
F45BC_WORD = 0xBD052A60
TMP_ROOT = Path(os.environ.get('FIRE_A_TMP', r'D:\CodexWork\RE4-v1.1\tmp'))

FAILS = []


def check(label, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + label + ('' if ok or not detail else ': ' + detail))
    if not ok:
        FAILS.append(label)


def run_check(pkg):
    proc = subprocess.run([sys.executable, str(TOOL), str(pkg), '--check'],
                          capture_output=True, text=True,
                          encoding='utf-8', errors='replace')
    return proc.returncode, proc.stdout, proc.stderr


def snapshot(pkg):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(pkg.iterdir()) if p.is_file()}


def parse_ips(raw):
    """Independent minimal IPS32 reader, used only to build tampered vectors."""
    recs, i = [], 5
    while raw[i:i + 4] != b'EEOF':
        off = int.from_bytes(raw[i:i + 4], 'big')
        n = int.from_bytes(raw[i + 4:i + 6], 'big')
        start, i = i, i + 6
        if n == 0:
            n = int.from_bytes(raw[i:i + 2], 'big')
            data = bytes([raw[i + 2]]) * n
            i += 3
        else:
            data = raw[i:i + n]
            i += n
        recs.append((off, data, start, i))
    return recs


def literal(off, data):
    return off.to_bytes(4, 'big') + len(data).to_bytes(2, 'big') + data


def rle(off, count, fill):
    return off.to_bytes(4, 'big') + b'\x00\x00' + count.to_bytes(2, 'big') + bytes([fill])


def flip_record_byte(raw, index, byte=0):
    recs = parse_ips(raw)
    _, _, start, _ = recs[index]
    body = bytearray(raw)
    body[start + 6 + byte] ^= 0x01
    return bytes(body)


def make_package(root, name, raw):
    d = root / name
    d.mkdir()
    (d / MAIN_IPS).write_bytes(raw)
    return d


def main():
    if len(sys.argv) != 3:
        print('usage: test_fire_a.py <patched package> <control package>')
        return 2
    patched = Path(sys.argv[1]).resolve()
    control = Path(sys.argv[2]).resolve()
    if not (patched / MAIN_IPS).is_file() or not (control / MAIN_IPS).is_file():
        print('FAIL missing main IPS in one of the real packages')
        return 1
    nso = Path(os.environ.get('CRM_NSO_DIR', ''))
    check('CRM_NSO_DIR points at the real module dump', (nso / 'main').is_file(), str(nso))

    real_before = {p: snapshot(p) for p in (patched, control)}

    rc, out, err = run_check(patched)
    check('real patched package passes --check', rc == 0, err.strip())
    try:
        report = json.loads(out) if rc == 0 else {}
    except ValueError as exc:
        report = {}
        check('check report is valid JSON', False, str(exc))
    recs = parse_ips((patched / MAIN_IPS).read_bytes())
    check('check report states the prefix-scoped contract',
          report.get('status') == 'verified_patched' and
          report.get('diff_scope') == 'ips_prefix_to_full_image' and
          report.get('prefix_source_authenticated') is False and
          report.get('prefix_diff_bytes') == 4 and
          report.get('prefix_records') == len(recs) - 1 and
          report.get('ips_offset') == hex(IPS_SITE) and
          report.get('old') == hex(OLD) and
          report.get('new') == hex(NEW) and
          report.get('f45bc') == hex(F45BC_WORD), json.dumps(report)[:400])

    rc, out, err = run_check(control)
    check('control package without the append is rejected',
          rc != 0 and 'last IPS record' in err, (err or out).strip())

    check('check mode leaves both real packages byte-identical',
          {p: snapshot(p) for p in (patched, control)} == real_before)

    TMP_ROOT.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix='fire-a-', dir=str(TMP_ROOT)))
    try:
        raw = (patched / MAIN_IPS).read_bytes()
        recs = parse_ips(raw)
        last = recs[-1]
        prefix = raw[:last[2]]
        record = raw[last[2]:last[3]]
        eof = b'EEOF'
        check('fixture last record is the canonical appended record',
              last[0] == IPS_SITE and last[1] == NEW_BYTES and len(record) == 10)

        cases = [
            ('missing appended record', prefix + eof, 'last IPS record'),
            ('duplicate appended record', prefix + record + record + eof, 'exactly one'),
            ('appended record not last',
             prefix + record + literal(0x100, b'\x00') + eof, 'last IPS record'),
            ('wrong payload word',
             prefix + literal(IPS_SITE, OLD.to_bytes(4, 'little')) + eof, 'writes'),
            ('wrong record offset',
             prefix + literal(IPS_SITE + 4, NEW_BYTES) + eof, 'last IPS record'),
            ('RLE instead of a literal four bytes',
             prefix + rle(IPS_SITE, 4, 0x1F) + eof, 'canonical literal 4-byte'),
            ('three-byte payload',
             prefix + literal(IPS_SITE, NEW_BYTES[:3]) + eof, 'canonical literal 4-byte'),
            ('declared length runs past EOF',
             prefix + IPS_SITE.to_bytes(4, 'big') + (8).to_bytes(2, 'big') +
             NEW_BYTES + eof, 'EEOF'),
            ('truncated EEOF', raw[:-2], 'EEOF'),
            ('junk between two EEOF markers', raw[:-4] + eof + b'\x00' * 4 + eof,
             'trailing byte'),
            ('data after EEOF', raw + b'\x00' * 4, 'IPS32/EEOF'),
        ]
        site_rec = next(k for k, (off, data, _, _) in enumerate(recs)
                        if off == IPS_SITE and len(data) == 2)
        cases.append(('prefix no longer restores the original word',
                      flip_record_byte(raw, site_rec, 1), 'expected original'))

        for k, (label, data, needle) in enumerate(cases):
            pkg = make_package(root, f'case-{k:02d}', data)
            rc, out, err = run_check(pkg)
            check(f'{label} is rejected', rc != 0 and needle in err,
                  (err or out).strip())

        # Check only validates the append relative to the prefix.  An edit far
        # from the site must still pass; the report must not claim otherwise.
        scope_rec = next(k for k, (off, data, _, _) in enumerate(recs[:-1])
                         if off - 0x100 + len(data) < SITE and
                         not (off <= F45BC < off + len(data)))
        pkg = make_package(root, 'scope-prefix-edit', flip_record_byte(raw, scope_rec))
        rc, out, err = run_check(pkg)
        check('prefix edit away from the site still passes',
              rc == 0, err.strip())
        scope = json.loads(out) if rc == 0 else {}
        check('scope report still declares four prefix-relative bytes and no provenance',
              scope.get('prefix_diff_bytes') == 4 and
              scope.get('prefix_source_authenticated') is False, json.dumps(scope)[:300])

        copy = make_package(root, 'copy-positive', raw)
        names = sorted(p.name for p in copy.iterdir())
        rc, out, err = run_check(copy)
        check('temp copy of the patched package passes', rc == 0, err.strip())
        check('check mode writes nothing into the package',
              sorted(p.name for p in copy.iterdir()) == names == [MAIN_IPS])
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print('RESULT', 'FAIL ' + str(len(FAILS)) if FAILS else 'ALL PASS')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())