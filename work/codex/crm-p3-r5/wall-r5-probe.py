"""Bounded native collision/publication probe; no production/source edits.
Outward easing is a test-only arithmetic intervention BEFORE18990, not a patch.
"""
from pathlib import Path
import importlib.util,sys,struct,json,math,hashlib
O=Path(__file__).parent;R4=O.parent/'crm-p3-r4';sys.path.insert(0,str(R4))
s=importlib.util.spec_from_file_location('wall_read_only_publish',R4/'camera-r4-publish-test.py');p=importlib.util.module_from_spec(s);s.loader.exec_module(p)
source=(R4/'camera-r4-final-publish-clearance.S').read_text()
p.PUBCODE,p.PUBSYMS=p.assemble([source],p.PUBLISH,{'crm_gate':p.full.SYMS['main']['crm_gate']})
R=p.R;o=p.oracle
class Probe(p.Rendered):
 def __init__(self,ease=False):
  self.ease=ease;self.previous_radius=None;self.eased=0;self.native18990=0;self.previous_final=None
  super().__init__('r4')
 def import_call(self,u,pc,size,data):
  if pc==self.b+0x18990:
   self.native18990+=1
   if self.ease and self.previous_radius is not None:
    ptr=u.reg_read(R.UC_ARM64_REG_X2);v=list(o.vec(u.mem_read(ptr,44)));delta=o.sub(v[:3],v[6:9]);radius=o.norm(delta)
    if radius>self.previous_radius and radius>1:
     # Illustrative tau3 frame units, not a tuned or deployed choice.
     dt=self.get(self.g+0xa4,'f');new=self.previous_radius+(radius-self.previous_radius)*dt/(3+dt)
     v[:3]=[v[6+j]+delta[j]*new/radius for j in range(3)];u.mem_write(ptr,struct.pack('<11f',*v));self.eased+=1
  return super().import_call(u,pc,size,data)
 def tick(self,wall=None,rx=0,init=False):
  self.planes=()if wall is None else (((0,0,1),-wall),)
  r=self.frame(rx=rx,init=init);self.previous_radius=o.norm(o.sub(self.resolved[:3],self.resolved[3:6]))
  final=r['rendered_eye'];step=0 if self.previous_final is None else o.norm(o.sub(final,self.previous_final));self.previous_final=final
  return {'wall':wall,'rx':rx,'eye':final,'target':r['rendered_target'],'boom':self.previous_radius,'eye_step':step,'native_hits':r['hit_count'],'native_casts':r['cast_count'],'yaw_error_deg':r['final_error_deg'],'head_clearance':self.get(self.filter+0x12c,'B')}
rows=[]
for yaw_input in (0,63):
 a=Probe(False);b=Probe(True);frames=[]
 for k in range(35):
  wall=700 if k<10 else None if k<25 else 500
  rx=yaw_input if 10<=k<18 else 0
  x=a.tick(wall,rx,k==0);y=b.tick(wall,rx,k==0)
  assert x['native_casts']>0 and y['native_casts']>0
  assert abs(y['yaw_error_deg'])<.001
  frames.append({'frame':k,'baseline':x,'test_only_outward_ease':y})
 rows.append({'right_input':yaw_input,'baseline_18990_calls':a.native18990,'eased_18990_calls':b.native18990,'test_only_pre18990_adjustments':b.eased,'frames':frames})
assert all(r['baseline_18990_calls']==r['eased_18990_calls']==35 for r in rows)
summary=[]
for r in rows:
 f=r['frames'];summary.append({'right_input':r['right_input'],'release_baseline_step':f[10]['baseline']['eye_step'],'release_eased_step':f[10]['test_only_outward_ease']['eye_step'],'release_baseline_boom':f[10]['baseline']['boom'],'release_eased_boom':f[10]['test_only_outward_ease']['boom'],'reentry_baseline_boom':f[25]['baseline']['boom'],'reentry_eased_boom':f[25]['test_only_outward_ease']['boom']})
out={'passed':True,'summary':summary,'rows':rows,'source_binding':{str(x):hashlib.sha256(x.read_bytes()).hexdigest()for x in (Path(__file__),R4/'camera-r4-final-publish-clearance.S',R4/'camera-r4-publish-test.py',R4/'camera-r4-oracle-loader.py')},
 'limits':['Read-only frozen R3 camera fixture plus R4 final-publication/follow; not production R5 transitions/autoyaw','Lower collision queries use analytic halfspaces; actual18990/10940 and138B0/head-clearance execute','Before-collision radial easing is Python test intervention without candidate ASM/state/lifetime guards; not deployable','Native11F80 height-clearance path and input identities in user video are unknown; no full scene or runtime scheduling reproduction','No claim that outward smoothing solves disappearance of Leon or equals the recorded video']}
(O/'wall-r5-probe-results.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps({'passed':True,'summary':summary,'limits':out['limits']},indent=2))
