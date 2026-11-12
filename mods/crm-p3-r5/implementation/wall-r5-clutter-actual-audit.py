"""Bind completed actual suites to one unchanged R5 package; no emulator/build."""
from pathlib import Path
import json,hashlib
O=Path(__file__).parent;MOD=Path(r'D:\RE4\mods\crm-p3-r5');sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
expected_manifest='43dee0006dd9bae294b6436452cbae5a3c178930358934a134da30b8f51b6df8'
expected_map='ff785adf3fc246ff2ce1fe41afd87bbaba5a60b1c9a613c1a9cceac9f559b8ac'
assert sha(MOD/'manifest.json')==expected_manifest
m=json.loads((MOD/'manifest.json').read_bytes());assert sha(O/'r4-islands.json')==expected_map==m['r4_islands']['map_sha256']
patches={r['name']:sha(MOD/r['patch_file'])for r in m['modules']};assert patches=={r['name']:r['patch_sha256']for r in m['modules']}
for n,h in m['assembly_sha256'].items():assert sha(O/n)==h,n
names=[('hud-r5-actual-results.json','hud-r5-actual-test.py'),('wall-r5-turn-actual-results.json','wall-r5-turn-actual-test.py'),('wall-r5-clutter-actual-results.json','wall-r5-clutter-test.py'),('wall-r5-clutter-tight-actual-results.json','wall-r5-clutter-tight-test.py')]
rows=[];total=0
for result,runner in names:
 r=json.loads((O/result).read_text());assert r['passed'] and r['actual_ips'],result
 b=r.get('artifacts',r.get('binding'));assert b['manifest_sha256']==expected_manifest and b['patch_sha256']==patches,result
 if 'islands_sha256'in b:assert b['islands_sha256']==expected_map
 rh=r.get('script_sha256',b.get('script_sha256',b.get('actual_runner_sha256')));assert rh==sha(O/runner),(runner,rh,sha(O/runner))
 rows.append({'report':result,'report_sha256':sha(O/result),'executed_runner':runner,'executed_runner_sha256':rh,'frames':r.get('frames',0),'passed':True});total+=r.get('frames',0)
assert total==6940,total
files=['release-r5-loader.py','wall-r5-turn-actual-test.py','wall-r5-turn-test.py','wall-r5-clutter-test.py','hud-r5-test.py','wall-r5-turn-postcollision.S','reticle-r5-main.S']
assert sha(MOD/'manifest.json')==expected_manifest
for row in m['modules']:assert sha(MOD/row['patch_file'])==row['patch_sha256']
out={'passed':True,'actual_ips':True,'hardware_verified':False,'manifest_sha256':expected_manifest,'islands_sha256':expected_map,'patch_sha256':patches,'source_sha256':m['assembly_sha256'],'reports':rows,'actual_camera_frames':total,'dependencies_sha256':{n:sha(O/n)for n in files},'binding_script_sha256':sha(Path(__file__)),'limits':['Four suites share this exact four-module payload and island map; no build or device operation was performed.','Camera regressions execute original native camera math and actual scattered code but use analytic collision/root/head fixtures, not the user room or live scheduling.','HUD verifies native allocation, OT traversal and GPU command construction; no actual GPU pixels or physical display visibility proof.','Safe Eye means preservation of original engine result. Existing starts-inside-solid behavior and extreme avatar crop are not fixed by direction correction.']}
(O/'wall-r5-clutter-actual-delivery.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps({'passed':True,'manifest_sha256':expected_manifest,'islands_sha256':expected_map,'actual_camera_frames':total,'reports':rows},indent=2))
