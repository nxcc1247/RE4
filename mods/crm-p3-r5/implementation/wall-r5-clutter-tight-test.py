"""Additional tight multi-wall crossing test; no change to camera candidate."""
from pathlib import Path
import importlib.util,math,json
O=Path(__file__).parent
s=importlib.util.spec_from_file_location('clutter_owned',O/'wall-r5-clutter-test.py');c=importlib.util.module_from_spec(s);s.loader.exec_module(c)
o=c.o
rows=[]
for n in (3,5):
 planes=[(o.unit((math.cos(j*2*math.pi/n),0,math.sin(j*2*math.pi/n))),-360)for j in range(n)]
 for sign in (-1,1):
  z=c.Clutter(planes,0x7100000000);bad=0;maxerr=0.;selected=[];edge=0
  for k in range(232):
   rx,ry,axes=c.profiles(k,sign);j=max(0,k-8);anchor=(90*math.sin(j*.033),0,90*math.sin(j*.023))
   r=z.tick(rx=rx,ry=ry,axes=axes,anchor=anchor,init=k==0)
   if k<8:continue
   err=max(abs(math.degrees(o.angle(r['rendered_yaw']-r['desired_yaw']))),abs(math.degrees(c.pitch(r['rendered_eye'],r['rendered_target'])-c.pitch(r['desired_eye'],r['desired_target']))));assert err<.002;maxerr=max(maxerr,err)
   bad+=abs(math.degrees(o.angle(r['resolved_yaw']-r['desired_yaw'])))>1;selected.append(z.choice)
   edge+=any(o.dot(n,r['desired_target'])<d for n,d in planes)
  row={'planes':n,'distance':360,'right_first_sign':sign,'frames':232,'raw_native_direction_defect_frames':bad,'max_final_yaw_pitch_error_deg':maxerr,'selected_colliders':sorted(set(v for v in selected if v is not None)),'selected_switches':sum(x!=y and x is not None and y is not None for x,y in zip(selected,selected[1:])),'native_camera_pivot_inside_halfspace_frames':edge,'native_Eye_roll_FOV_exact':True};rows.append(row);print(row,flush=True)
assert sum(r['raw_native_direction_defect_frames']for r in rows)>0
if c.ACTUAL:c.source.release.assert_unchanged()
result={'passed':True,'actual_ips':c.ACTUAL,'frames':sum(r['frames']for r in rows),'rows':rows,'source_sha256':c.sha(O/'wall-r5-turn-postcollision.S'),'script_sha256':c.sha(Path(__file__)),'fixture_sha256':c.sha(O/'wall-r5-clutter-test.py'),'limits':['Character root remains inside all halfspaces, but native camera shoulder pivot can cross a face in this intentionally narrower-than-shoulder enclosure.','One-sided collision-family fixtures preserve the native no-hit result when the ray starts inside a represented solid. No claim of wall-penetration repair.','Exact native safe-eye output preservation and requested-direction invariants hold; no real scene/hardware evidence.']}
if c.ACTUAL:result['artifacts']=c.source.release.meta
else:result['R4_manifest_sha256']=c.a.SHA(c.a.MANIFEST_BYTES)
(O/('wall-r5-clutter-tight-actual-results.json'if c.ACTUAL else'wall-r5-clutter-tight-candidate-results.json')).write_text(json.dumps(result,indent=2)+'\n')
