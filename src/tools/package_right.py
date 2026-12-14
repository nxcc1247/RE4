"""Package RE4 Modern Controls without game files or emulator credentials.
Usage: python tools/package_right.py <build directory> <new destination directory>
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

root = Path(__file__).resolve().parents[1]
build, destination = (Path(p).resolve() for p in sys.argv[1:])
source = build / 'package'
manifest = json.loads((source / 'manifest.json').read_text(encoding='utf-8'))
assert manifest['shoulder'] == 'right' and not manifest['gyro'] and not manifest['telemetry']
assert len(manifest['sha256']) == 5
release = json.loads((root / 'release-info.json').read_text(encoding='utf-8'))
assert manifest['sha256']['subsdk1'] == release['module_sha256'], 'Unexpected release module'
name = release['package_name']
stage = destination / name
stage.mkdir(parents=True, exist_ok=False)
eden = stage / 'eden' / name / 'exefs'
ips = stage / 'atmosphere' / 'exefs_patches' / name
module = stage / 'atmosphere' / 'contents' / '010099A00BC1E000' / 'exefs'
for folder in (eden, ips, module):
    folder.mkdir(parents=True)
for filename, expected in manifest['sha256'].items():
    assert filename == 'subsdk1' or (Path(filename).name == filename and filename.endswith('.ips'))
    data = (source / filename).read_bytes()
    assert hashlib.sha256(data).hexdigest() == expected, filename
    for folder in (eden, module if filename == 'subsdk1' else ips):
        (folder / filename).write_bytes(data)
        assert hashlib.sha256((folder / filename).read_bytes()).hexdigest() == expected
manifest['source_commit'] = subprocess.check_output(
    ['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip()
manifest['internal_version'] = manifest['version']
manifest.update({key: release[key] for key in (
    'display_name', 'english_name', 'version', 'channel', 'release_date',
    'package_name', 'internal_build', 'payload_source_commit')})
manifest['runtime_status'] = 'See VALIDATION.md for measured coverage and limitations'
(stage / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
for source_name, output_name in (
        ('INSTALL-P4R18.txt', 'INSTALL.txt'),
        ('VALIDATION.md', 'VALIDATION.md'),
        ('RELEASE-NOTES.txt', 'RELEASE-NOTES.txt')):
    shutil.copy2(root / source_name, stage / output_name)
archive = destination / (name + '.zip')
with zipfile.ZipFile(archive, 'x', zipfile.ZIP_DEFLATED) as z:
    for path in sorted(stage.rglob('*')):
        if path.is_file():
            z.write(path, Path(name) / path.relative_to(stage))
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    for entry in z.infolist():
        filename = Path(entry.filename).name
        if filename in manifest['sha256']:
            assert hashlib.sha256(z.read(entry)).hexdigest() == manifest['sha256'][filename]
digest = hashlib.sha256(archive.read_bytes()).hexdigest()
archive.with_suffix('.zip.sha256.txt').write_text(f'{digest}  {archive.name}\n', encoding='ascii')
print(archive)
print('All 10 deployed payload copies, archive CRC and SHA-256: PASS')
