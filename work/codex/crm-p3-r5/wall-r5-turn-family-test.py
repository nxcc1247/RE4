"""Additional native collision-family and yaw/pitch stage evidence for R5."""
from pathlib import Path
import importlib.util,math,struct,json
O=Path(__file__).parent
s=importlib.util.spec_from_file_location('wall_candidate_owned',O/'wall-r5-turn-test.py');t=importlib.util.module_from_spec(s);s.loader.exec_module(t);a=t.a;R=t.R;o=t.o
pitch=lambda e,x:math.atan2(x[1]-e[1],math.hypot(x[0]-e[0],x[2]-e[2]))
class Family(t.Candidate):
 def __init__(self,family,base=0x7100000000):
  self.family=family;self.query_counts={};super().__init__((((0,0,1),-300),),base)
 def import_call(self,u,pc,size,data):
  off=pc-self.b
  if off in (0xC4A0,0xC870,0x8330):
   self.query_counts[hex(off)]=self.query_counts.get(hex(off),0)+1
   if self.family=='all':active=True
   else:active=off==int(self.family,16)
   if active:
    if off!=0x8330:hp,np,ap,bp=[u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}'))for i in range(4)]
    else:ap,bp,hp,np=[u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}'))for i in range(1,5)]
    p,q=o.vec(u.mem_read(ap,12)),o.vec(u.mem_read(bp,12));hits=[]
    # Distinct per-family planes exercise nearest-hit arbitration as well.
    planes=self.planes if self.family!='all' else [((0,0,1),-{0xC4A0:400,0xC870:300,0x8330:200}[off])]
    for n,d in planes:
     da=o.dot(n,p)-d;db=o.dot(n,q)-d
     if da>=0 and db<0:hits.append((da/(da-db),n))
    hit=min(hits,key=lambda v:v[0])if hits else None
    if hit:
     k,n=hit;u.mem_write(hp,struct.pack('<3f',*[p[i]+k*(q[i]-p[i])for i in range(3)]));u.mem_write(np,struct.pack('<3f',*n))
    self.api_return(integer=int(bool(hit)));return
   self.api_return(integer=0);return
  return super().import_call(u,pc,size,data)

def run():
 rows=[]
 for family in ('0xc4a0','0xc870','0x8330','all'):
  for ry in (0,-63,63):
   z=Family(family);worst=[0.,0.,0.];flips=0;head=0
   for k in range(115):
    r=z.frame(rx=63 if k>=5 else 0,ry=ry if k<40 else 0,init=k==0)
    if k<5:continue
    m=r['matrix'];resolved=o.transform(m,z.resolved[:3]);rt=o.transform(m,z.resolved[3:6]);dp=pitch(r['desired_eye'],r['desired_target']);rp=pitch(resolved,rt);pp=pitch(r['published_eye'],r['published_target']);fp=pitch(r['rendered_eye'],r['rendered_target'])
    errs=[abs(math.degrees(pp-dp)),abs(math.degrees(fp-dp)),abs(math.degrees(o.angle(r['rendered_yaw']-r['desired_yaw'])))]
    worst=[max(x,y)for x,y in zip(worst,errs)];assert max(errs)<.001,(family,ry,k,errs)
    flips+=abs(math.degrees(o.angle(r['resolved_yaw']-r['desired_yaw'])))>1
    head+=z.get(z.filter+0x12c,'B')!=0
   row={'family':family,'vertical_input':ry,'frames':115,'native_resolved_direction_defect_frames':flips,'max_published_pitch_vs_desired_deg':worst[0],'max_final_pitch_vs_desired_deg':worst[1],'max_final_yaw_vs_desired_deg':worst[2],'native_head_clearance_frames':head,'native_lower_calls':z.query_counts};rows.append(row);print(row,flush=True)
 # Direct original rejection contrasts, using identical source stack bytes.
 gates=[]
 for gate in ('pin','owner','rtld','menu','aim','mode','player'):
  old=a.Actual();new=t.Candidate();before,x=t.direct(old,gate);before2,y=t.direct(new,gate);assert before==before2 and x==y
  gates.append({'gate':gate,'bit_identical_original_posthook':True})
 out={'passed':True,'candidate_bytes':len(t.code),'candidate_sha256':a.SHA((O/'wall-r5-turn-postcollision.S').read_bytes()),'script_sha256':a.SHA(Path(__file__).read_bytes()),'R4_manifest_sha256':a.SHA(a.MANIFEST_BYTES),'frames':sum(r['frames']for r in rows),'cases':rows,'gate_contrasts':gates,'limitations':['Native10940 arbitrates all three lower families; each family is an analytic hit-point/normal fixture, not native SAT room geometry execution.','Optional native10940 companion-cylinder 10AD4..10CBC is not enabled; no arbitrary camera safety weakening.','Full19B20/preheight and true room slope metadata remain separate from these direction invariants.']}
 (O/'wall-r5-turn-family-results.json').write_text(json.dumps(out,indent=2)+'\n');print({'passed':True,'frames':out['frames']})
if __name__=='__main__':run()
