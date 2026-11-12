from pathlib import Path
import importlib.util,math,json,hashlib,sys
O=Path(__file__).parent;R4=O.parent/'crm-p3-r4';sys.path.insert(0,str(R4))
s=importlib.util.spec_from_file_location('wall_actual_r4',R4/'camera-r4-actual-test.py');a=importlib.util.module_from_spec(s);s.loader.exec_module(a);o=a.p.oracle
rows=[]
for name,planes,normal in [('open',(),(0,1,0)),('wall300',(((0,0,1),-300),),(0,1,0)),('oblique300',((o.unit((.6,0,.8)),-300),),(0,1,0)),('slope',((o.unit((.4,1,.3)),0),),o.unit((.4,1,.3)))]:
 z=a.Actual(planes);fs=[]
 for k in range(115):
  r=z.frame(rx=63 if k>=5 else 0,axes=(0,50),anchor=(0,0,0),normal=normal,init=k==0);fs.append(r)
 row={'scene':name,'frames':len(fs),'yaw_error':max(abs(f['yaw_error_deg']) for f in fs[5:]),'precollision':max(abs(f['precollision_heading_error_deg']) for f in fs[5:]),'postcollision':max(abs(f['post_x_filter_error_deg']) for f in fs[5:]),'final':max(abs(f['final_error_deg']) for f in fs[5:]),'native_hits':sum(f['hit_count'] for f in fs),'steps':[min(math.degrees(o.angle(y['rendered_yaw']-x['rendered_yaw'])) for x,y in zip(fs[5:],fs[6:])),max(math.degrees(o.angle(y['rendered_yaw']-x['rendered_yaw'])) for x,y in zip(fs[5:],fs[6:]))]};rows.append(row);print(row,flush=True)
(O/'wall-r5-turn-baseline.json').write_text(json.dumps({'rows':rows,'R4_manifest_sha':a.SHA(a.MANIFEST_BYTES),'script_sha':a.SHA(Path(__file__).read_bytes())},indent=2))
