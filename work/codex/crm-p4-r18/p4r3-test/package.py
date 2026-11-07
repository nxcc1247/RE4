"""Bundle RE4-CRM-P4R3-Test. Usage: package.py <project dir>"""
import json, shutil, sys, zipfile
from pathlib import Path

root = Path(sys.argv[1])
here = root / 'p4r3-test'
NAME = 'RE4-CRM-P4R3-Test'
stage = root / 'dist' / NAME
if stage.exists():
    shutil.rmtree(stage)
patch_dir = stage / 'atmosphere' / 'exefs_patches' / NAME
patch_dir.mkdir(parents=True)
meta = json.loads((here / 'out' / 'p4r3-build.json').read_text(encoding='utf-8'))
assert meta['id'] == NAME
for f in sorted((here / 'out').glob('*.ips')):
    shutil.copy2(f, patch_dir / f.name)
lines = [f'{mod:8} {digest}' for mod, digest in meta['sha256'].items()]
text = (here / 'README-template.txt').read_text(encoding='utf-8').replace('{HASHES}', '\n'.join(lines))
(stage / 'P4R3-Test-说明.txt').write_text(text, encoding='utf-8-sig', newline='\r\n')
source = stage / 'source'
source.mkdir()
for f in [here / 'build_p4r3.py', here / 'test_p4r3.py', here / 'a64sim.py', here / 'test-results.txt',
          here / 'out' / 'p4r3-build.json', root / 'p4r2-test' / 'build_p4r2.py',
          root / 'tools' / 'patchdiff.py', root / 'tools' / 'crm_build.py', root / 'tools' / 'ips_lift.py']:
    shutil.copy2(f, source / f.name)
out = root / 'dist' / f'{NAME}.zip'
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
    for path in sorted(stage.rglob('*')):
        if path.is_file():
            z.write(path, path.relative_to(stage))
with zipfile.ZipFile(out) as z:
    assert z.testzip() is None
    print(out.name, out.stat().st_size, 'bytes')
    for n in z.namelist():
        print(' ', n)
