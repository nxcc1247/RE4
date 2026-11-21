"""Package a verified 1.2 test build for Atmosphère and Eden. Usage: build_dir output.zip"""
import hashlib
import json
from pathlib import Path
import sys
import zipfile

from patchdiff import MODULES


def package(build, destination):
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
        files[switch + name] = files['eden/RE4-Modern-Controls/exefs/' + name] = data
    notes = Path(__file__).resolve().parents[1] / 'RELEASE-v1.2-test.md'
    files['安装和更新说明.md'] = notes.read_bytes()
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
    package(*(Path(arg).resolve() for arg in sys.argv[1:]))
