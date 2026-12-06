"""Package a verified 1.2 test build. The final player ZIP contains the Switch layout."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

from patchdiff import MODULES


def package(build, destination, *, final_test=False):
    payload = build / 'package'
    manifest = json.loads((payload / 'manifest.json').read_text(encoding='utf-8'))
    if not all(manifest.get(k) for k in ('gyro', 'direct_pickup', 'fire_a', 'settings_menu', 'qte_support')) or manifest['telemetry']:
        raise ValueError('Expected a full player build with telemetry disabled')
    names = {f'{bid}.ips' for bid in MODULES.values()} | {'subsdk1'}
    if set(manifest['sha256']) != names:
        raise ValueError('Unexpected module list')
    files = {}
    for name in sorted(names):
        data = (payload / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != manifest['sha256'][name]:
            raise ValueError(f'Build checksum mismatch for {name}')
        switch = ('atmosphere/contents/010099A00BC1E000/exefs/' if name == 'subsdk1' else
                  'atmosphere/exefs_patches/RE4-Modern-Controls/')
        files[switch + name] = data
        if not final_test:
            files['eden/RE4-Modern-Controls/exefs/' + name] = data
    root = Path(__file__).resolve().parents[1]
    if final_test:
        if not manifest.get('stack_999'):
            raise ValueError('Final test release requires the integrated Stack 999 build')
        for name in ('安装说明.txt', '更新内容.txt', 'Eden 使用教程.txt'):
            files[name] = (root / 'switch-share' / 'v1.2-final-test' / name).read_bytes()
    else:
        files['安装和更新说明.md'] = (root / 'RELEASE-v1.2-test.md').read_bytes()
    with zipfile.ZipFile(destination, 'x', zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    with zipfile.ZipFile(destination) as archive:
        if archive.testzip() or set(archive.namelist()) != set(files):
            raise ValueError('Archive structure or CRC mismatch')
        for name, data in files.items():
            if archive.read(name) != data:
                raise ValueError(f'Packaged bytes differ for {name}')
    print(hashlib.sha256(destination.read_bytes()).hexdigest(), destination)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--final-test', action='store_true')
    args = parser.parse_args()
    package(args.build, args.destination, final_test=args.final_test)
