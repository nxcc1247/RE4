"""Bind actual candidate bytes to completed local evidence before deployment."""
from pathlib import Path
import hashlib
import json

WORK = Path(__file__).resolve().parent
CANDIDATE = Path(r'D:\CodexWork\RE4DS\candidate-camera-01')
def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
manifest = read(CANDIDATE/'manifest.json')
hashes = {m['name']:sha(CANDIDATE/m['patch_file']) for m in manifest['modules']}
assert hashes == {m['name']:m['patch_sha256'] for m in manifest['modules']}
wall = read(WORK/'evidence/wall-fire.json')
floor = read(WORK/'evidence/floor-candidate.json')
pipeline = read(WORK/'evidence/input-pipeline.json')
cold = read(WORK/'evidence/cold-start.json')
installer = read(WORK/'evidence/installer.json')
assert wall['modules'] == hashes and not wall['failures']
assert len(wall['fire']) == 3 and all(not row['differences'] for row in wall['fire_vs_test'])
assert floor['modules'] == hashes and len(floor['fire']) == 2
assert all(not row['differences'] for row in floor['vs_test'])
assert all(row['floor_contacts'] and row['actual_damage_queries'] for row in floor['fire'])
comparisons = pipeline['comparisons']
assert len(comparisons) == 18
assert all(r['equal_inputs'] and r['max_yaw_delta']==r['max_player_delta']==0 for r in comparisons.values())
assert len(cold['summary']) == 12
for scene in cold['summary'].values():
    row = scene[CANDIDATE.name]
    assert row['equal_inputs'] and row['all_locks_released']
    assert row['max_yaw_vs_R9'] == row['max_neutral_motion_after_init'] == row['max_player_vs_R9'] == 0
assert installer['passed'] and not installer['real_device_accessed']
assert installer['manager_sha256'] == sha(WORK/'manage-ds1.ps1')
assert len(installer['cases'])==6 and all(r['passed'] for r in installer['cases'])
layout=read(CANDIDATE/'layout.json')
assert layout['verification']['input_hooks_untouched'] and layout['verification']['fix2_sites_untouched']
evidence={p.relative_to(WORK).as_posix():sha(p) for p in (WORK/'evidence').glob('*.json')}
report={'passed':True,'hardware_tested':False,'manifest_sha256':sha(CANDIDATE/'manifest.json'),
        'modules':hashes,'evidence':evidence,'counts':{'ordinary_frames':sum(r['frames'] for r in comparisons.values()),
        'cold_sequences':len(cold['summary']),'wall_cases':sum(len(x) for x in wall['wall_cases'].values()),
        'weapon_sequences':len(wall['fire'])+len(floor['fire']),'installer_cases':len(installer['cases'])},
        'limits':'Game code executes locally; SDK inputs and room/floor geometry use controlled fixtures. Switch gameplay still pending.'}
(WORK/'acceptance.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report['counts']))
