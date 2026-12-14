"""Build a module-based test package: the P4R4 patches (hook exit dispatches into subsdk1)
plus the current module build. Only subsdk1 differs between these packages.

Usage: build_p4r5.py <P4R3 patch dir> <module out dir> <out dir> [<version> [<module note>]]
  P4R5-Test: module v2 (spring blend, early pull-in, eased release)
  P4R6-Test: module v3 (orbit blend around the pivot, speed-capped smootherstep, ray-checked path)
"""
import json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'p4r4-test'))
import build_p4r4 as p4

if __name__ == '__main__':
    version = sys.argv[4] if len(sys.argv) > 4 else 'RE4-CRM-P4R5-Test'
    note = sys.argv[5] if len(sys.argv) > 5 else 'v2: smooth camera (spring blend of pose cuts, early pull-in, eased release)'
    p4.VERSION = version
    p4.BASE = 'RE4-CRM-P4R3-Test (+ P4R4 hook exit)'
    out = Path(sys.argv[3])
    meta = p4.build(Path(sys.argv[1]), Path(sys.argv[2]), out)
    (out / 'p4r4-build.json').unlink()
    meta['module'] = note
    tag = version.split('-')[2].lower()          # p4r5 / p4r6
    (out / f'{tag}-build.json').write_text(json.dumps(meta, indent=1), encoding='utf-8')
    print(json.dumps(meta['sha256'], indent=1))
