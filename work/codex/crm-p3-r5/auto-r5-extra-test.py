"""Alternate ASLR, camera wall collision and actual one-press sprint recovery."""
from pathlib import Path
import importlib.util,json,math
O=Path(__file__).parent
s=importlib.util.spec_from_file_location('r5extra',O/'auto-r5-loop-test.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
seed=m.a.Actual();m.a.prime(seed);yaw=seed.get(seed.p+0xb4,'f')
planes=(((math.cos(yaw),0,-math.sin(yaw)),-700),)
rows=[]
for scenario,dt in [('busy',.5),('pin',3.),('steer',1.)]:
 row=m.sequence(True,scenario,dt,planes,0x100000000)
 assert sum(v['hit_count'] for v in row['rows'])>0,'wall collision was not exercised'
 if scenario!='steer':assert abs(row['final_camera_relative_body_degrees'])<.002
 rows.append(row);print('completed alternate',scenario,dt,flush=True)
resets=[]
for reason in ('aim','menu','interaction-stop','owner-change'):
 obj=m.Loop(True);m.prime(obj);obj.sprint_started=True;obj.previous_held=64;obj.put(obj.b+0xb2c768,'Q',obj.p)
 obj.put(obj.autostate,'I',2);obj.put(obj.autostate+8,'Q',obj.p);obj.put(obj.autostate+0x18,'I',1)
 obj.put(obj.autostate+0x14,'f',.4);obj.put(obj.autostate+0x28,'f',math.pi);obj.put(obj.autostate+0x2c,'I',5)
 held=16 if reason=='aim' else 0
 if reason=='menu':obj.put(obj.g+0x1a8,'I',1<<31)
 if reason=='interaction-stop':obj.put(obj.p+0x544,'I',2)
 if reason=='owner-change':obj.put(obj.b+0x113b398,'Q',0)
 obj.input(axes=(0,-63),held=held)
 assert obj.get(obj.autostate,'I')==obj.get(obj.autostate+0x18,'I')==obj.get(obj.autostate+0x28,'Q')==0
 assert not obj.previous_held&64
 obj.put(obj.g+0x1a8,'I',0);obj.put(obj.p+0x544,'I',0);obj.put(obj.b+0x113b398,'Q',obj.p)
 # Explicitly emulate transition worker restoring held pose only. It must not
 # restore this independent auto state and does not press L3 for the user.
 obj.put(obj.state+4,'I',1);obj.put(obj.state+8,'Q',obj.p)
 for k in range(3):
  obj.input(axes=(0,-63))
  assert obj.get(obj.autostate,'I')==0 and not obj.previous_held&64 and obj.get(obj.autostate+0x28,'Q')==0
 resets.append(dict(reason=reason,hard_reset_clears_entry_and_gap=True,no_old_auto_after_pose_restore=True,no_new_l3_edge=True))
out=dict(passed=True,wall_cases=rows,hard_restore=resets,baseline_manifest_sha256=m.a.SHA(m.a.MANIFEST_BYTES),source_sha256={n:m.sha(O/n) for n in ('auto-r5-candidate.S','movement-r5-input-candidate.S','auto-r5-loop-test.py','auto-r5-extra-test.py')},limits=['Analytic wall planes execute original camera collision; no player capsule-world collision or real device concurrency.','Held-pose restoration is represented by its published valid/owner fields, not transition worker candidate assembly.'])
(O/'auto-r5-extra-results.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps({**{k:v for k,v in out.items() if k!='wall_cases'},'wall_cases':[{k:v for k,v in x.items() if k!='rows'} for x in rows]},indent=2))
