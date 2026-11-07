"""Replay native multi-ID polls using SDK samples, never real controller capture."""
import hashlib
import json
import sys
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [r'D:\RE4\work\codex\pydeps', r'D:\RE4\work\codex\crm-p4-r2-fix\tests']
from actual_npad_poll import RealPoll, release, W, run_set

build = Path(sys.argv[1])
build_report = json.loads((build / 'build-report.json').read_bytes())
candidate = ROOT / 'fixture-package'
candidate.mkdir(exist_ok=True)
modules = []
for row in build_report['modules']:
    matches = list((build / 'atmosphere').rglob(row['filename']))
    assert len(matches) == 1
    data = matches[0].read_bytes()
    assert hashlib.sha256(data).hexdigest() == row['sha256']
    (candidate / row['filename']).write_bytes(data)
    modules.append({'name': row['name'], 'patch_file': row['filename'], 'patch_sha256': row['sha256']})
(candidate / 'manifest.json').write_text(json.dumps({'kind': 'test-fixture-only', 'modules': modules}), encoding='utf-8')
results = {}
for name, package in [('baseline', Path(r'D:\RE4\mods\crm-p4-r1')), ('candidate', candidate)]:
    cases = {}
    for address, rtld in [(0x7100000000, 0x7000000000), (0x100000000, 0x180000000)]:
        model = RealPoll(release, W, address=address, rtld=rtld)
        model.setup(False, package)
        for first in range(3):
            for second in range(3):
                rows = run_set(model, name == 'candidate', first, second)
                cases[f'{address:x}-{first}-{second}'] = rows
    manifest = json.loads((package / 'manifest.json').read_bytes())
    results[name] = {'patches': {r['name']: r['patch_sha256'] for r in manifest['modules']}, 'cases': cases}
    print(name, len(cases), 'style/address combinations completed', flush=True)
key = '7100000000-0-1'
witness = {name: results[name]['cases'][key]['two_right_cancel_left_moving'] for name in results}
assert witness['baseline']['right_published'] != witness['baseline']['native'][2:]
assert witness['candidate']['right_published'] == witness['candidate']['native'][2:]
report = {'passed': True, 'limits': 'Native game poll and hooks execute, SDK reads are synthetic. No real Switch inputs captured.', 'witness': witness, 'runs': results}
(ROOT / 'native-poll-results.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps(witness), flush=True)
