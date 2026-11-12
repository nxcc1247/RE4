"""Direct final-filter contract checks, without changing frozen files or layout."""
from pathlib import Path
import importlib.util,json,hashlib,math,struct
O=Path(__file__).parent
sp=importlib.util.spec_from_file_location('publish_fixture',O/'camera-r4-publish-test.py')
p=importlib.util.module_from_spec(sp);sp.loader.exec_module(p)
R=p.R

def fixture(variant,base):
 s=p.Rendered(variant,base=base,rtld_base=0x7000000000 if base==0x7100000000 else 0x180000000)
 for k in range(4):s.frame(init=k==0)
 return s

def call(s,point,*,direct=True,force_copy=False):
 s.u.mem_write(s.ctrl+(0x280 if direct else 0x58),struct.pack('<8f',*point))
 if force_copy:s.put(s.filter+0xF8,'I',s.get(s.filter+0xF8,'I')|1)
 s.seed_registers()
 if direct:
  s.u.reg_write(R.UC_ARM64_REG_X0,s.filter);s.u.reg_write(R.UC_ARM64_REG_X1,s.ctrl+0x280)
  s.u.reg_write(R.UC_ARM64_REG_LR,s.b+0x12044)
  start=p.PUBLISH if s.render_variant=='r4' else 0x138B0;stop=0x12044
 else:
  s.u.reg_write(R.UC_ARM64_REG_X19,s.ctrl);start=0x12000;stop=0x1207C
 gprs={i:s.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in range(18,30)}
 fp={i:s.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')) for i in range(8,16)}
 private=bytes(s.u.mem_read(s.state,0x140))
 s.stop_pc=s.b+stop;s.u.emu_start(s.b+start,s.b+stop,count=100000)
 assert s.u.reg_read(R.UC_ARM64_REG_PC)==s.b+stop
 assert s.u.reg_read(R.UC_ARM64_REG_SP)==s.stack
 if direct:
  assert {i:s.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in gprs}==gprs
  assert {i:s.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')) for i in fp}==fp
  assert s.u.reg_read(R.UC_ARM64_REG_LR)==s.b+stop
 assert bytes(s.u.mem_read(s.state,0x140))==private
 return bytes(s.u.mem_read(s.filter+0xF8,0x58))

def reject(s,name):
 if name=='missing-pin':s.put(s.state+4,'I',0)
 elif name=='foreign-owner':s.put(s.state+8,'Q',s.p+0x100)
 elif name=='missing-rtld':s.put(s.b+0xB2C7E8,'Q',0)
 elif name=='aim':s.put(s.pad+0x18,'Q',16)
 elif name=='menu':s.put(s.g+0x1A8,'I',1<<31)
 elif name=='stop':s.put(s.g+0x1A8,'I',1<<28)
 elif name=='move6':s.put(s.p+0x114,'H',0x600)
 elif name=='main-state':s.put(s.p+0x114,'H',1)
 elif name=='nonchase':s.put(s.ctrl+0x54,'B',0x11)
 elif name=='player-stop':s.put(s.p+0x544,'I',2)

def run():
 rows=[];head=[];transitions=[]
 point=(500.,1850.,-2200.,-200.,1450.,500.,.125,45.)
 for base in (0x7100000000,0x100000000):
  for gate in ('accepted','missing-pin','foreign-owner','missing-rtld','aim','menu','stop','move6','main-state','nonchase','player-stop'):
   a=fixture('r3',base);b=fixture('r4',base)
   for s in (a,b):reject(s,gate)
   native=call(a,point,force_copy=gate=='accepted');modified=call(b,point)
   assert native==modified,(hex(base),gate)
   expected=struct.pack('<8f',*point)
   if gate=='accepted':assert bytes(b.u.mem_read(b.filter+0x100,32))==expected
   else:assert bytes(b.u.mem_read(b.filter+0x100,32))!=expected
   rows.append({'base':hex(base),'gate':gate,'filter_output_and_history_bit_identical':True,'private_state_unchanged':True,'AAPCS64_gpr18_29_d8_15_sp_lr':True})
  # Existing native transition interpolator remains active even when its output
  # is copied immediately by final138B0. Check both timer and interpolated data.
  for timer in (1.,4.,17.):
   a=fixture('r3',base);b=fixture('r4',base)
   for s in (a,b):s.put(s.ctrl+0x2A0,'f',timer)
   call(a,point,direct=False);call(b,point,direct=False)
   assert bytes(a.u.mem_read(a.ctrl+0x280,40))==bytes(b.u.mem_read(b.ctrl+0x280,40))
   assert b.get(b.ctrl+0x2A0,'f')==timer-1
   assert bytes(b.u.mem_read(b.filter+0x100,32))==bytes(b.u.mem_read(b.ctrl+0x280,32))
   transitions.append({'base':hex(base),'initial_timer':timer,'remaining_timer':timer-1,'native13770_transition_preserved':True})
  # Force the original head-clearance branch. This is a rest-bone proxy, not a
  # gameplay camera configuration, and demonstrates a remaining native rule.
  a=fixture('r3',base);b=fixture('r4',base)
  m=p.oracle.vec(b.u.mem_read(b.bones+4*0x1F0+0x18,48))
  h=p.oracle.transform(m,(0,85,30))
  close=(*h,h[0],h[1],h[2]+1000,.125,45.)
  native=call(a,close,force_copy=True);modified=call(b,close)
  assert native==modified
  assert b.get(b.filter+0x12C,'B')==1
  out=p.oracle.vec(b.u.mem_read(b.filter+0x100,32))
  rounded=p.oracle.vec(struct.pack('<8f',*close))
  assert out[:3]!=rounded[:3] and out[3:]==rounded[3:]
  head.append({'base':hex(base),'input':close,'output':out,'native_head_branch_preserved':True,'yaw_change_deg':math.degrees(p.oracle.angle(p.oracle.yaw(out[:3],out[3:6])-p.oracle.yaw(close[:3],close[3:6])))})
 result={'passed':True,'direct_cases':rows,'transition_cases':transitions,'forced_head_clearance_cases':head,
  'source_sha256':{n:hashlib.sha256((O/n).read_bytes()).hexdigest() for n in ('camera-r4-publish-contract-test.py','camera-r4-publish-test.py','camera-r4-final-publish.S','camera-r4-follow.S','camera-r4-oracle-loader.py')},
  'baseline_module_sha256':p.full.HASHES,'limits':['Tests bind current frozen R3 gate; root expanded R4 reload gate must be rechecked during final integration.',
  'Retained head-clearance rule can move eye while leaving target fixed when eye is within twice character radius of head. No promise of arbitrary manual yaw inside that tiny sphere.',
  'No real room mesh, animated head pose, OS renderer, scheduler or device is modeled.']}
 (O/'camera-r4-publish-contract-results.json').write_text(json.dumps(result,indent=2)+'\n')
 print(json.dumps({'passed':True,'direct_cases':len(rows),'transition_cases':len(transitions),'head_cases':head},indent=2))
if __name__=='__main__':run()
