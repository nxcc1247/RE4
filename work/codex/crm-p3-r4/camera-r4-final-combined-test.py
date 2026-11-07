"""Combine final clearance publication, faster follow and auto-orbit candidates."""
from pathlib import Path
import importlib.util,math,json,hashlib
O=Path(__file__).parent
sp=importlib.util.spec_from_file_location('automatic',O/'camera-r4-auto-test.py')
a=importlib.util.module_from_spec(sp);sp.loader.exec_module(a);p=a.p
p.PUBCODE,_=p.assemble([(O/'camera-r4-final-publish-clearance.S').read_text()],p.PUBLISH,{'crm_gate':p.full.SYMS['main']['crm_gate']})

def run():
 scenes=[('open',(),(0,1,0)),('wall700',(((0,0,1),-700),),(0,1,0)),('wall300',(((0,0,1),-300),),(0,1,0)),
  ('oblique700',((p.oracle.unit((.6,0,.8)),-700),),(0,1,0)),('corner800',(((0,0,1),-800),((1,0,0),-800)),(0,1,0)),
  ('corner300',(((0,0,1),-300),((1,0,0),-300)),(0,1,0)),('slope_wall',(((0,0,1),-700),(p.oracle.unit((0,1,.4)),0)),p.oracle.unit((0,1,.4)))]
 rows=[];autos=[]
 for name,planes,normal in scenes:
  for rx in (-63,63):
   s=p.Rendered('r4',planes);frames=[]
   for k in range(245):frames.append(s.frame(rx=rx if k>=5 else 0,normal=normal,init=k==0))
   err=max(abs(v['final_error_deg']) for v in frames[20:]);assert err<.001,(name,rx,err)
   ratios=[p.oracle.angle(v['rendered_yaw']-u['rendered_yaw'])/p.oracle.angle(v['published_yaw']-u['published_yaw']) for u,v in zip(frames[20:],frames[21:])]
   assert min(ratios)>.9999 and max(ratios)<1.0001
   rows.append({'scenario':name,'rx':rx,'frames':245,'max_yaw_error_deg':err,'minimum_speed_ratio':min(ratios),'maximum_speed_ratio':max(ratios)})
 for dt in (1.,.5):
  for name,planes,normal in (scenes[0],scenes[1],scenes[4]):
   s=a.Auto(planes);a.prime(s,dt);s.want_sprint=True;first=None;direction=None;anchor=[0.,0.,0.]
   for k in range(int(180/dt)):
    r=s.frame(axes=(0,-63),anchor=anchor)
    if s.get(s.autostate,'I')==2:
     if first is None:first=k+1;direction=r['player_yaw']
     assert abs(p.oracle.angle(r['player_yaw']-direction))<2e-5
    anchor[0]+=math.sin(r['player_yaw'])*60*dt;anchor[2]+=math.cos(r['player_yaw'])*60*dt
   assert first*dt==75
   err=abs(p.oracle.angle(s.rendered_history[-1]['rendered_yaw']-direction));assert err<.002
   # Immediate manual priority after the settled auto turn, both axes separately.
   s.frame(axes=(0,-63),rx=40);assert s.get(s.autostate,'I')==0
   autos.append({'scenario':name,'dt':dt,'frames':int(180/dt),'activation_seconds':first*dt/30,'world_heading_stable':True,'final_behind_error_deg':math.degrees(err),'manual_override_clears':True})
 result={'passed':True,'manual_frames':sum(v['frames'] for v in rows),'auto_frames':sum(v['frames'] for v in autos),'manual_cases':rows,'auto_cases':autos,
  'candidate_bytes':{'publish':len(p.PUBCODE),'auto':len(a.AUTO),'follow':len(p.FOLLOW)},'baseline_module_sha256':p.full.HASHES,
  'source_sha256':{n:hashlib.sha256((O/n).read_bytes()).hexdigest() for n in ('camera-r4-final-combined-test.py','camera-r4-final-publish-clearance.S','camera-r4-auto.S','camera-r4-follow.S','camera-r4-auto-test.py','camera-r4-publish-test.py')},
  'limits':['Analytic room planes and rest-head fixture; actual native camera/collision/final filter execute, not real room meshes or device.',
  'Private trampolines on frozen R3 four modules, not final relocated R4 payload. Root4096 raw axes and new reload moving-vector consumer are external integrations.',
  'The300-unit wall/corner can put a shoulder pivot inside a synthetic halfspace; this is a numerical stress input, not a physical room-clearance claim.']}
 (O/'camera-r4-final-combined-results.json').write_text(json.dumps(result,indent=2)+'\n')
 print(json.dumps({k:v for k,v in result.items() if k not in ('source_sha256','manual_cases','auto_cases')},indent=2))
if __name__=='__main__':run()
