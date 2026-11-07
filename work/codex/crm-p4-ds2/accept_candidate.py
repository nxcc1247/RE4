"""Verify final DS2 evidence and bind release bytes; all gameplay fixtures remain local."""
from pathlib import Path
import argparse,hashlib,json,math
W=Path(__file__).resolve().parent;C=Path('D:/RE4/mods/crm-p4-ds2')
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
a=argparse.ArgumentParser();a.add_argument('--before-installer',action='store_true');args=a.parse_args()
m=read(C/'manifest.json');hashes={r['name']:sha(C/r['patch_file'])for r in m['modules']}
assert hashes=={r['name']:r['patch_sha256']for r in m['modules']}
selected=['wall-native.json','handgun-scope.json','floor-final.json','input-final.json','camera-sequence.json']
for n in selected[:2]:
 d=read(W/'evidence'/n);assert d['passed'] and d['modules']['patch_sha256']==hashes
floor=read(W/'evidence/floor-final.json');assert floor['modules']==hashes and len(floor['fire'])==2
assert all(not r['differences']for r in floor['vs_test'])
assert all(r['floor_contacts'] and r['actual_damage_queries']for r in floor['fire'])
inp=read(W/'evidence/input-final.json');assert 'candidate-ds2-02'in inp['bundles'] and len(inp['comparisons'])==18
assert all(r['equal_inputs']and r['max_yaw_delta']==r['max_player_delta']==0 for r in inp['comparisons'].values())
cam=read(W/'evidence/camera-sequence.json');assert len(cam['cases'])==4
assert all(r['hook_visits']==28 and len(r['rows'])==28 for r in cam['cases'])
assert all(r['modules']['patch_sha256']==hashes for r in cam['cases']if r['bundle']=='candidate-ds2-02')
J=['right_hand','left_hand','right_elbow','left_elbow'];pairs=[]
def accel(rows,j):
 p=[r['joints'][j]for r in rows];v=[tuple(b-a for a,b in zip(x,y))for x,y in zip(p,p[1:])]
 return [dict(frame=i+3,value=math.dist(x,y))for i,(x,y)in enumerate(zip(v,v[1:]))]
for old,new in [('raise-ds1-up.json','raise-final-up.json'),('raise-ds1-down.json','raise-final-down.json'),('raise-ds1-f2.json','raise-final-right.json')]:
 selected.extend([old,new]);before=read(W/'evidence'/old);after=read(W/'evidence'/new)
 assert after['meta']['pkg_meta']['patch_sha256']==hashes and after['experiment']=='none'
 b=next(iter(before['cases'].values()));n=next(iter(after['cases'].values()))
 assert b['first']==n['first']==6
 assert all(q['owner']and q['phase']in(2,3,4)for q in n['rows'])
 assert all(x['state']==y['state'] and x['p_yaw']==y['p_yaw'] and x['control_seed']==y['control_seed']for x,y in zip(b['rows'],n['rows']))
 joint=[]
 for j in J:
  peak=lambda rows:max(x['value']for x in accel(rows,j)if 14<=x['frame']<=23)
  v0,v1=peak(b['rows']),peak(n['rows']);assert v1<v0,(new,j,v0,v1)
  joint.append(dict(joint=j,ds1_peak=v0,ds2_peak=v1))
 pairs.append(dict(before=old,after=new,window=[14,23],metrics=joint,native_scalar_sequence_equal=True))
summary=dict(passed=True,pairs=pairs,units='world units per frame squared; vector acceleration, not speed difference',scope='Controlled mapped input, original ARM64 firearm/pose execution; not hardware feedback.')
(W/'evidence/raise-comparison.json').write_text(json.dumps(summary,indent=2)+'\n');selected+=['raise-comparison.json']
layout=read(C/'layout.json');assert layout['verification']['input_hooks_untouched'] and layout['verification']['fix2_sites_untouched']
assert len(layout['manual_raise_edits'])==2
if not args.before_installer:
 inst=read(W/'evidence/installer.json');assert inst['passed'] and not inst['real_device_accessed']
 assert inst['manager_sha256']==sha(W/'manage-ds2.ps1') and inst['operator_sha256']==sha(W/'deploy-ds2.ps1')
 assert len(inst['cases'])==6 and all(r['passed']for r in inst['cases']);selected+=['installer.json']
selected=sorted(set(selected));evidence={'evidence/'+n:sha(W/'evidence'/n)for n in selected}
for n in ['build_candidate.py','manual-handgun.S','wall-native.S','probe_raise.py','probe_camera.py','test_handgun_scope.py','test_wall_native.py','prepare_deployment.py']:evidence[n]=sha(W/n)
report=dict(passed=True,installer_verified=not args.before_installer,hardware_tested=False,manifest_sha256=sha(C/'manifest.json'),modules=hashes,evidence=evidence,counts=dict(input_frames=450,wall_cases=62,scope_abi_cases=60,controlled_camera_frames=112,paired_raise_cases=3,floor_fire_sequences=2),limits='Native ARM64 executes with controlled input/room geometry. Handgun vertical improvement and near-wall behavior still require Switch testing. No real device accessed in this turn.')
(W/'acceptance.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report['counts']))
