"""Build and verify the fixed-right-shoulder package; gyro is always disabled.

Requires zig on PATH, CRM_NSO_DIR pointing at the user's RE4 1.0.2 ExeFS,
and lz4/capstone/unicorn. Set Zig caches and TEMP to the desired work drive.
Usage: python tools/build_right.py <output directory> [--telemetry]
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--telemetry', action='store_true')
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    zig = shutil.which('zig')
    if not zig or not os.environ.get('CRM_NSO_DIR'):
        raise SystemExit('Set zig on PATH and CRM_NSO_DIR before building.')

    def run(name, command):
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        (out / (name + '.txt')).write_text(result.stdout + result.stderr, encoding='utf-8')
        if result.returncode:
            raise SystemExit(f'{name} failed; see {out / (name + ".txt")}')
        print(name + ': PASS')

    exe = out / 'test_camera.exe'
    run('compile-tests', [zig, 'cc', '-O2', '-std=c11', '-Wall', '-Wextra', '-Werror',
                         '-o', str(exe), 'module/test/test_camera.c', 'module/src/camera.c', '-lm'])
    run('camera-tests', [str(exe)])
    safety = out / 'test_camera_safety.exe'
    run('compile-safety-tests', [zig, 'cc', '-O2', '-std=c11', '-Wall', '-Wextra', '-Werror',
                                '-o', str(safety), 'module/test/test_camera_safety.c', 'module/src/camera.c', '-lm'])
    run('camera-safety-tests', [str(safety)])
    os.environ['CRM_DEFINES'] = f'-DCRM_TELEMETRY={int(args.telemetry)}'
    module, base, package = out / 'module', out / 'base', out / 'package'
    run('module-build', [sys.executable, 'module/build_module.py', str(module)])
    run('package-base', [sys.executable, 'p4r5-test/build_p4r5.py', 'p4r3-test/out', str(module),
                         str(base), 'RE4-CRM-P4R18', 'Fixed right shoulder; compressed side clearance'])
    run('module-path-tests', [sys.executable, 'p4r4-test/test_p4r4.py', 'p4r3-test/out', str(base),
                              str(module / 'subsdk1.elf'), 'CRM-P4R18-RIGHT-V3'])
    run('remove-gyro', [sys.executable, 'tools/nogyro.py', str(base), str(package), 'RE4-CRM-P4R18-NoGyro'])
    import patchdiff as pd
    before, after = pd.apply('main', base), pd.apply('main', package)
    expected = bytearray(before)
    for address, words in ((0x655D6C, [0xD503201F]),
                           (0x655E70, [0x2A1F03F0, 0xD61F0220]),
                           (0x655E88, [0x2A1F03F0, 0xD61F0220])):
        struct.pack_into('<' + 'I' * len(words), expected, address, *words)
    assert after == expected, 'NoGyro changed unexpected instructions'
    for f in package.iterdir():
        if f.suffix == '.ips' and f.stem != pd.MODULES['main'] or f.name == 'subsdk1':
            assert f.read_bytes() == (base / f.name).read_bytes()
    module_bytes = (package / 'subsdk1').read_bytes()
    if not args.telemetry:
        start, _, size = struct.unpack_from('<III', module_bytes, 0x10)
        assert all((word[0] & 0xffe0001f) != 0xd4000001 for word in
                   struct.iter_unpack('<I', module_bytes[start:start + size])), 'Release contains SVC'
    manifest = {'version': 'P4R18', 'shoulder': 'right', 'gyro': False,
                'telemetry': args.telemetry, 'runtime_status': 'requires emulator testing',
                'sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                           for p in package.iterdir() if p.suffix == '.ips' or p.name == 'subsdk1'}}
    (package / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print('NoGyro exact edits and module payload: PASS')


if __name__ == '__main__':
    main()
