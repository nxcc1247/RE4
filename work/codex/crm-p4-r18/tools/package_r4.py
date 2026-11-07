"""Bundle an R4 build for the tester. Usage: package_r4.py <project dir>"""
import json, shutil, sys, zipfile
from pathlib import Path

root = Path(sys.argv[1])
build, name = root / 'build-r4', 'RE4-CRM-P3R4'
stage = root / 'dist' / name
if stage.exists():
    shutil.rmtree(stage)
stage.mkdir(parents=True)

report = json.loads((build / 'build-report.json').read_text(encoding='utf-8'))
lines = []
for mod, info in report.items():
    shutil.copy2(build / info['patch_file'], stage / info['patch_file'])
    lines.append(f"{mod:8} {info['patch_file']}\n         {info['patch_sha256']}")
readme = (root / 'README-template.txt').read_text(encoding='utf-8').replace('{HASHES}', '\n'.join(lines))
(stage / 'README-测试说明.txt').write_text(readme, encoding='utf-8-sig', newline='\r\n')
shutil.copytree(root / 'src', stage / 'src')
(stage / 'tools').mkdir()
for script in ('crm_build.py', 'make_r4_sources.py', 'verify_r4.py'):
    shutil.copy2(root / 'tools' / script, stage / 'tools' / script)
for extra in ('R3-to-R4.diff', 'offline-check-results.txt'):
    shutil.copy2(root / extra, stage / extra)

out = root / 'dist' / f'{name}-test1.zip'
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
    for path in sorted(stage.rglob('*')):
        if path.is_file():
            z.write(path, Path(name) / path.relative_to(stage))
with zipfile.ZipFile(out) as z:
    assert z.testzip() is None
    print(out, out.stat().st_size, 'bytes,', len(z.namelist()), 'files')
    for n in z.namelist():
        if n.endswith('.ips') or n.count('/') == 1:
            print(' ', n)
