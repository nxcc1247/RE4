"""Minimal Fire-A selftest; no ROM, logs, saves, or private files.

Run: py -3.12 selftest_fire_a.py
"""
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fire_fix_a as A


def main():
    assert A.ANCHOR == 0x5597A4
    assert A.OLD == 0xB9006E88
    assert A.NEW == 0xD503201F
    # Synthetic IPS32 record: parser must return image-relative offset and exact bytes.
    rec = (A.ANCHOR + 0x100).to_bytes(4, 'big') + (4).to_bytes(2, 'big') + struct.pack('<I', A.NEW)
    p = HERE / '_selftest.ips'
    try:
        p.write_bytes(b'IPS32' + rec + b'EEOF')
        raw, rows = A.parse_ips(p)
        assert rows == [(A.ANCHOR, struct.pack('<I', A.NEW))]
        assert raw[:5] == b'IPS32'
    finally:
        p.unlink(missing_ok=True)
    print('PASS Fire-A constants/IPS32 parser (offline only; behavior untested)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
