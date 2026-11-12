"""Reuse frozen R4 test support in R5 without writing any prior revision."""
from pathlib import Path

O = Path(__file__).resolve().parent
OLD = O.parent/'crm-p3-r4'
SUPPORT = [
    'reload-r4-dispatch-test.py', 'reload-r4-aim-candidate.S',
    'reload-r4-movement-speed-candidate.S', 'reload-r4-gyro-candidate.S',
    'reload-r4-entry-test.py', 'reload-r4-entry-candidate.S',
    'reload-r4-gate-candidate.S',
    'reload-r4-layer-test.py', 'reload-r4-motion-rate-test.py',
    'reload-r4-speed-probe.py', 'reload-r4-speed-resource.json',
    'reload-r4-layer-candidate.S',
]
for n in SUPPORT:
    (O/n).write_bytes((OLD/n).read_bytes())
for kind in ('dispatch-actual', 'entry-ips', 'layer-ips', 'rate-ips'):
    s = (OLD/f'reload-r4-{kind}-test.py').read_text(encoding='utf-8')
    s = s.replace("O/'reload-r4-release-loader.py'", "O/'release-r5-loader.py'")
    s = s.replace(f'reload-r4-{kind}-results.json', f'reload-r5-{kind}-results.json')
    marker = ';s.loader.exec_module(rel)'
    assert marker in s
    s = s.replace(marker, marker+"\nrel.meta['script_sha256']=rel.sha(Path(__file__).read_bytes())")
    (O/f'reload-r5-{kind}-test.py').write_text(s, encoding='utf-8')
print('Prepared R5 actual-IPS reload/gate/gyro/entry/layer/rate regression sources; no tests or device calls performed.')
