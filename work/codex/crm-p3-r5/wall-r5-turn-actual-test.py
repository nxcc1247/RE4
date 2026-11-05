"""Production R5 four-IPS wall/slope direction regression, no instruction injection."""
from pathlib import Path
import importlib.util,math,json,struct
O=Path(__file__).parent

def load(name,path):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
release=load('wall_release_r5',O/'release-r5-loader.py')
t=load('wall_owned_baseline',O/'wall-r5-turn-test.py');a=t.a;o=t.o;R=t.R
island_bytes=(O/'r4-islands.json').read_bytes();islands=json.loads(island_bytes)
assert release.sha(island_bytes)==release.manifest['r4_islands']['map_sha256']
a.M={r['name']:r for r in release.manifest['modules']};a.S={n:dict(v)for n,v in release.symbols.items()};a.S['islands']=islands['symbols'];a.S['main'].update(islands['symbols'])
a.RECORDS=release.patches
# a.Actual initializes original fixtures, then overwrites ALL original modules
# with actual supplied records. It invokes no builder and no candidate hook.
class Actual(a.Actual):
 def __init__(self,planes=(),base=0x7100000000):
  super().__init__(planes,base)
  # R5 transition identity: actual normal-loop and packed room/part/jump.
  self.put(self.g+0x28,'I',3);self.put(self.g+0x5020,'I',0x010001)
  assert bytes(self.u.mem_read(base+0x19CE0,4))==release.patched['main'][0x19CE0:0x19CE4]
  self.actual_post=[]
 def memory_write(self,uc,access,address,size,value,data):
  if address==self.q+0x222 and size==1:return # R5 scoped init-token override/restore
  return super().memory_write(uc,access,address,size,value,data)
 def resolve_actual(self):
  # The inherited constructor executed R3 bootstrap instructions before replacing
  # them with release bytes; Unicorn host writes require a translated-cache flush.
  self.u.ctl_flush_tb()
  return super().resolve_actual()
 def execute(self,start,stop):
  try:return super().execute(start,stop)
  except Exception:
   print({'fault_start':hex(start),'PC':hex(self.u.reg_read(R.UC_ARM64_REG_PC)),'LR':hex(self.u.reg_read(R.UC_ARM64_REG_LR)),'words':bytes(self.u.mem_read(self.u.reg_read(R.UC_ARM64_REG_PC),16)).hex()},flush=True)
   raise
 def import_call(self,u,pc,size,data):
  if getattr(self,'actual_post',None) is not None and pc==self.b+a.S['main']['camera_r3_postcollision']:
   self.actual_post.append(pc)
  return super().import_call(u,pc,size,data)
pitch=lambda e,x:math.atan2(x[1]-e[1],math.hypot(x[0]-e[0],x[2]-e[2]))

def run():
 scenes=[('open',(),(0,1,0)),('wall300',(((0,0,1),-300),),(0,1,0)),('corner300',(((0,0,1),-300),((1,0,0),-300)),(0,1,0)),('slope50',((o.unit((0,1,1.2)),0),),o.unit((0,1,1.2))),('raised_slope',((o.unit((.4,1,.8)),900),),o.unit((.4,1,.8)))]
 rows=[]
 for base in (0x7100000000,0x100000000):
  for name,planes,normal in scenes:
   for rx in (-63,63):
    z=Actual(planes,base);worst=[0.,0.];raw_bad=0;steps=[];prev=None
    for k in range(115):
     r=z.frame(rx=rx if k>=5 else 0,normal=normal,init=k==0)
     # z.resolved is sampled before the patched19CE0 call executes. Transform
     # it with the unchanged base to assert native collision Eye preservation.
     native_eye=o.transform(r['matrix'],z.resolved[:3]);assert max(abs(x-y)for x,y in zip(native_eye,r['published_eye']))<.002
     if k<5:continue
     dy=o.yaw(r['desired_eye'],r['desired_target']);dp=pitch(r['desired_eye'],r['desired_target'])
     errs=[abs(math.degrees(o.angle(r['rendered_yaw']-dy))),abs(math.degrees(pitch(r['rendered_eye'],r['rendered_target'])-dp))]
     worst=[max(x,y)for x,y in zip(worst,errs)];assert max(errs)<.001,(base,name,rx,k,errs)
     raw_bad+=abs(math.degrees(o.angle(r['resolved_yaw']-dy)))>1
     if prev is not None:steps.append(math.degrees(o.angle(r['rendered_yaw']-prev)))
     prev=r['rendered_yaw']
    assert len(z.actual_post)==115
    row={'base':hex(base),'scene':name,'rx':rx,'frames':115,'raw_native_direction_defect_frames':raw_bad,'max_final_yaw_vs_desired_deg':worst[0],'max_final_pitch_vs_desired_deg':worst[1],'step_min':min(steps),'step_max':max(steps),'posthook_entries':len(z.actual_post)};rows.append(row);print(row,flush=True)
 # Direct exact-byte proof of Eye/roll/FOV, ABI, private state and negative gates.
 direct=[]
 for g in (None,'pin','owner','rtld','menu','aim','mode','player'):
  z=Actual();b,c=t.direct(z,g)
  if g:assert b==c,g
  else:assert b!=c
  direct.append({'gate':g,'target_changed':b!=c,'Eye_roll_FOV_ABI_state_preserved':True})
 release.assert_unchanged()
 out={'passed':True,'actual_ips':True,'artifacts':{**release.meta,'islands_sha256':release.sha(island_bytes),'source_sha256':release.manifest['assembly_sha256'],'script_sha256':release.sha(Path(__file__).read_bytes()),'candidate_source_sha256':release.sha((O/'wall-r5-turn-postcollision.S').read_bytes()),'fixture_sha256':release.sha((O/'wall-r5-turn-test.py').read_bytes())},'frames':sum(r['frames']for r in rows),'cases':rows,'direct':direct,'limits':['Actual four IPS + scattered islands; no replacement candidate bytes injected.','Same analytic native-geometry fixture limitations as candidate report; no true room or device proof.','Whole-frame head clearance may use a camera matrix corrected on prior frames; exact native18990 Eye preservation established independently of final head adjustment.','Full19B20 prefix, actual game scheduling and11F80 preheight are outside these sweeps.']}
 (O/'wall-r5-turn-actual-results.json').write_text(json.dumps(out,indent=2)+'\n');print({'passed':True,'frames':out['frames']})
if __name__=='__main__':run()
