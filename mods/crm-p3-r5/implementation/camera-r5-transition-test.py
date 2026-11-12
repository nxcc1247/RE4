"""Independent candidate assembly/native-path tests; no shared/frozen writes."""
from pathlib import Path
import importlib.util,sys,struct,math,json,hashlib
O=Path(__file__).parent;R4=O.parent/'crm-p3-r4'
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from unicorn import arm64_const as R
def load(name,path):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
a=load('r5_read_actual_r4',R4/'camera-r4-actual-test.py')
bits=lambda f:struct.unpack('<I',struct.pack('<f',f))[0]
sf=lambda u,r:struct.unpack('<f',struct.pack('<I',u.reg_read(r)))[0]
ORIGIN=0x1C20000
def assemble(source,aliases=None):
 aliases=aliases or {};syms=dict(aliases);lines=[f'.equ {k},{v}' for k,v in aliases.items()];pc=ORIGIN
 for raw in source.splitlines():
  line=raw.split('//')[0].strip()
  if not line:continue
  if ':' in line:
   label,line=line.split(':',1);syms[label]=pc;lines.append(label+':');line=line.strip()
  if not line:continue
  lines.append(line);pc+=4*(len(line[6:].split(',')) if line.startswith('.word ') else 1)
 code=bytes(Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN).asm('\n'.join(lines),addr=ORIGIN)[0]);assert len(code)==pc-ORIGIN
 return code,syms
CODE,S=assemble((O/'camera-r5-transition-core.S').read_text()+'\n'+(O/'camera-r5-transition-wrappers.S').read_text(),{'crm_gate':a.S['islands']['crm_gate'],'crm_atan2f':0x654090,'crm_cosf':0x654050,'crm_sinf':0x654060,'crm_wrap':a.S['islands']['crm_wrap']})
class Sim(a.Actual):
 def __init__(self,planes=(),base=0x7100000000,rtld_base=0x7000000000):
  super().__init__(planes,base,rtld_base);self.u.mem_write(base+ORIGIN,CODE);self.transition=base+0xB2CC40
  self.trace=[];self.nativeprefix=False;self.fullstack=None
  self.put(self.g+0x28,'B',3);self.put(self.g+0x5020,'I',0x101)
 def import_call(self,u,pc,size,data):
  off=pc-self.b
  if hasattr(self,'trace'):
   if off in (0x19870,0x19A80,0x18360,0x19B20,0x317630,0x33CB00,0x13770,0x138B0):self.trace.append(hex(off))
   if self.nativeprefix:
    if off in (0x331A30,0x338A50):self.api_return(integer=0);return
    if off==0x317630:return # execute real predicate, bypass old zero stub
  return super().import_call(u,pc,size,data)
 def call(self,label,args=(),fp=None):
  self.seed_registers()
  for i,v in enumerate(args):self.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),v)
  if fp is not None:self.u.reg_write(R.UC_ARM64_REG_S0,bits(fp))
  self.u.reg_write(R.UC_ARM64_REG_LR,self.b+0x1C1FFF0);self.stop_pc=self.b+0x1C1FFF0
  regs={i:self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in range(18,30)}
  ds={i:self.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')) for i in range(8,16)}
  self.u.emu_start(self.b+S[label],self.stop_pc,count=100000)
  assert self.u.reg_read(R.UC_ARM64_REG_SP)==self.stack
  assert {i:self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in regs}==regs
  assert {i:self.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')) for i in ds}==ds
  return self.u.reg_read(R.UC_ARM64_REG_X0)
 def observe(self,action,token=0x12345678,p=None):
  return self.call('camera_r5_observe',(action,self.p if p is None else p,token,self.transition))
 def snapshot(self,action=0,point=None):
  if point is not None:self.u.mem_write(self.ctrl+0x12C,struct.pack('<8f',*point))
  self.call('camera_r5_snapshot',(self.transition,self.ctrl+0x12C,self.state,self.pitch_state,action))
 def restore(self,force=0):
  return self.call('camera_r5_restore',(self.transition,self.state,self.pitch_state,self.get(self.state+0x1C,'I'),force))
 def classify(self,free=False):
  result=self.call('camera_r5_classify',(self.p if free else 0,self.g,self.p))
  assert self.u.reg_read(R.UC_ARM64_REG_X1)==self.p
  return result
 def native_init(self):
  self.nativeprefix=True
  self.put(self.b+0xB25F08,'Q',self.b+0xAE2AB0);self.put(self.b+0xB25F10,'Q',self.b+0xAE3C38)
  self.put(self.p+0x140,'Q',self.save+0x200)
  self.u.mem_write(self.p+0x18,struct.pack('<12f',1,0,0,0,0,1,0,0,0,0,1,0))
  for addr in (0x19870,0x19A80):
   self.seed_registers();self.u.reg_write(R.UC_ARM64_REG_X0,self.q);self.u.reg_write(R.UC_ARM64_REG_LR,self.b+0x1C1FFF0)
   self.stop_pc=self.b+0x1C1FFF0
   try:self.u.emu_start(self.b+addr,self.stop_pc,count=100000)
   except Exception as e:raise AssertionError(('nativeinit',hex(self.u.reg_read(R.UC_ARM64_REG_PC)),hex(self.u.reg_read(R.UC_ARM64_REG_LR)))) from e
  self.nativeprefix=False
 def native_prefix(self):
  self.nativeprefix=True;self.seed_registers();self.u.reg_write(R.UC_ARM64_REG_X0,self.q)
  self.stop_pc=self.b+0x19CCC
  try:self.u.emu_start(self.b+0x19B20,self.stop_pc,count=100000)
  except Exception as e:raise AssertionError(('nativeprefix',hex(self.u.reg_read(R.UC_ARM64_REG_PC)),hex(self.u.reg_read(R.UC_ARM64_REG_LR)))) from e
  self.fullstack=self.u.reg_read(R.UC_ARM64_REG_SP)
  matrix=bytes(self.u.mem_read(self.fullstack+0x58,48))
  self.u.reg_write(R.UC_ARM64_REG_SP,self.stack);self.u.mem_write(self.stack+0x58,matrix)
  self.nativeprefix=False
  return self.get(self.q+0x270,'f'),self.get(self.q+0x274,'f')
def matrix(yaw,anchor=(0,0,0)):
 c,s=math.cos(yaw),math.sin(yaw);return (c,0,s,anchor[0],0,1,0,anchor[1],-s,0,c,anchor[2])
def point(yaw,pitch=0,eye=(100,1700,-1400),length=2200):
 return (*eye,eye[0]+math.sin(yaw)*math.cos(pitch)*length,eye[1]+math.sin(pitch)*length,eye[2]+math.cos(yaw)*math.cos(pitch)*length,0,45)
def prime(s):
 for k in range(4):s.frame(init=k==0)
 s.observe(0);s.snapshot()
def run():
 cases=[];native=[]
 for base,rtld in ((0x7100000000,0x7000000000),(0x100000000,0x180000000)):
  s=Sim(base=base,rtld_base=rtld);prime(s)
  # Native initialization is executed, not imitated with field writes.
  s.put(s.q+0x270,'f',.6);s.put(s.q+0x274,'f',-.8);s.native_init()
  assert (s.get(s.q+0x270,'f'),s.get(s.q+0x274,'f'),s.get(s.q+0x222,'B'))==(0,0,1)
  s.native_prefix();native.append({'base':hex(base),'real_init_zeroes_both':True,'real_prefix':True,'trace':s.trace})
  for action in (1,2):
   for yaw in (-3.1,-1.8,-.2,0,1.7,3.1):
    for pitch in (-.9,-.3,0,.25):
     s=Sim(base=base,rtld_base=rtld);prime(s)
     s.put(s.state+0x14,'f',.7);s.put(s.state+0x18,'f',-.3);s.put(s.pitch_state,'f',.4)
     s.snapshot(point=point(yaw,pitch));s.observe(action)
     if action==2:s.snapshot(2,point(yaw,pitch))
     s.put(s.state+4,'I',0);s.put(s.pitch_state+4,'I',0)
     s.observe(0);assert s.restore()==1
     got=s.get(s.state+0x10,'f');assert abs(a.p.oracle.angle(got-yaw))<2e-6
     expected=max(-1,min(1,(math.sin(pitch)+.35)/(.65 if math.sin(pitch)>=-.35 else .5))) if action==2 else .4
     assert abs(s.get(s.pitch_state,'f')-expected)<1e-6
     # A native-generated offset can have an arbitrary shoulder/relative yaw.
     offset=(200,1800,-2000,100,1400,0,-100,1450,300,0,45)
     s.u.mem_write(s.stack+0x28,struct.pack('<11f',*offset));s.u.mem_write(s.stack+0x58,struct.pack('<12f',*matrix(.8)))
     s.call('camera_r5_align',(s.transition,s.state,s.stack+0x58,s.stack+0x28))
     m=a.p.oracle.vec(s.u.mem_read(s.stack+0x58,48));e=a.p.oracle.transform(m,offset[:3]);t=a.p.oracle.transform(m,offset[6:9])
     assert abs(a.p.oracle.angle(a.p.oracle.yaw(e,t)-yaw))<2e-6
     cases.append({'base':hex(base),'action':action,'yaw':yaw,'pitch':pitch,'restored_pitch':s.get(s.pitch_state,'f'),'aligned':True})
  for bad in ('owner','token','hard','transient'):
   s=Sim(base=base,rtld_base=rtld);prime(s);before=bytes(s.u.mem_read(s.transition,64))
   if bad=='owner':s.observe(0,p=s.p+0x100)
   elif bad=='token':s.observe(0,token=0x87654321)
   elif bad=='hard':s.observe(3);s.observe(0)
   else:assert bytes(s.u.mem_read(s.transition,64))==before
   assert s.restore()==0
   cases.append({'base':hex(base),'negative':bad,'no_resume':True})
  for dt in (.5,1.,3.,0.,-1.,float('nan'),float('inf')):
   for manual in (0,1):
    s=Sim(base=base,rtld_base=rtld);prime(s);s.observe(1);s.observe(0);assert s.restore()
    for yaw in (-2.,0.,1.8):
     m=matrix(yaw,(20,30,40));o=(200,1800,-2000,100,1400,0,-100,1450,300,0,45)
     old=point(yaw+.1,0,eye=(400,1700,-1200));s.u.mem_write(s.transition+0x28,struct.pack('<6f',*old[:6]))
     s.u.mem_write(s.stack+0x58,struct.pack('<12f',*m));s.u.mem_write(s.stack+0x28,struct.pack('<11f',*o));s.put(s.transition+0x10,'I',17)
     s.put(s.transition+0x14,'f',12.)
     s.call('camera_r5_ease',(s.transition,s.stack+0x58,s.stack+0x28,manual),dt)
     out=a.p.oracle.vec(s.u.mem_read(s.stack+0x28,44));assert out[3:6]==o[3:6] and out[9:]==o[9:]
     if manual or not math.isfinite(dt) or dt<=0:assert out==o
     else:
      alpha=min(dt,3)/(2+min(dt,3))
      for idx,prev in ((0,old[:3]),(6,old[3:6])):
       got=a.p.oracle.transform(m,out[idx:idx+3]);desired=a.p.oracle.transform(m,o[idx:idx+3])
       assert max(abs(got[j]-(prev[j]+alpha*(desired[j]-prev[j]))) for j in range(3))<.002,(dt,yaw,got,prev,desired)
    cases.append({'base':hex(base),'dt':str(dt),'manual':manual,'ease_geometry_and_abi':True})
  for label,expected,changes,free in (
   ('accepted-free',0,(),True),('unknown-reject',3,(),False),
   ('inventory',1,(('g',0x1A8,'I',1<<31),),False),
   ('item-get',1,(('g',0x5094,'I',2),),False),
   ('interaction-action',1,(('g',0x5090,'I',0x4000),),False),
   ('interaction-event',1,(('g',0x5090,'I',0x1000),),False),
   ('cutscene-over-menu',3,(('g',0x1A8,'I',1<<31),('g',0x5090,'I',0x10000000)),False),
   ('special-camera',3,(('ctrl',0x54,'B',5),),False),
   ('room-init',3,(('g',0x28,'B',2),),True),
   ('damage-main2',3,(('p',0x114,'B',2),),False),
   ('player-hard-stop',3,(('p',0x544,'I',2),),True),
   ('vault-A',1,(('p',0x114,'I',0x07010C00),),False),
   ('vault-11',1,(('p',0x114,'I',0x07010C00),('ctrl',0x54,'B',0x11)),False),
   ('vault-unknown-camera',3,(('p',0x114,'I',0x07010C00),('ctrl',0x54,'B',5)),False),
   ('vault-bad-phase',3,(('p',0x114,'I',0x07020C00),),False),
   ('vault-bad-variant',3,(('p',0x114,'I',0x08010C00),),False),
   ('held-ready',2,(('p',0x114,'H',0x600),('p',0x116,'H',1),('pad',0x18,'Q',16)),False),
   ('lower-after-release',1,(('p',0x114,'H',0x600),('p',0x116,'H',3),),False)):
   s=Sim(base=base,rtld_base=rtld);prime(s)
   s.put(s.b+0x1265A28,'Q',s.b+0x31CC60)
   s.put(s.p+0x938,'Q',s.save+0x800);s.put(s.save+0x838,'Q',s.save+0x900)
   for obj,off,fmt,value in changes:s.put(getattr(s,obj)+off,fmt,value)
   assert s.classify(free)==expected,(label,s.classify(free))
   cases.append({'base':hex(base),'classifier':label,'result':expected})
  # Five original call-site contracts: wrapper returns to call+4 with native
  # reset effects intact; no input callbacks during a same-P/same-room reload.
  for call in (0x111D4,0x11320,0x11348,0x115F8,0x11D70):
   s=Sim(base=base,rtld_base=rtld);prime(s);s.native_init();s.put(s.transition+0x10,'I',31)
   s.put(s.g+0x28,'B',2);s.nativeprefix=True
   s.seed_registers();s.u.reg_write(R.UC_ARM64_REG_X0,s.q);s.u.reg_write(R.UC_ARM64_REG_LR,s.b+call+4);s.stop_pc=s.b+call+4
   s.u.emu_start(s.b+S['camera_r5_native_reset'],s.stop_pc,count=100000)
   assert s.u.reg_read(R.UC_ARM64_REG_SP)==s.stack and s.get(s.transition+0x10,'I')==0
   assert s.get(s.q+0x222,'B')==1 and s.get(s.q+0x270,'Q')==0
   s.put(s.g+0x28,'B',3);assert s.restore()==0
   cases.append({'base':hex(base),'reset_callsite':hex(call),'same_room_same_owner_load_cleared':True})
  s=Sim(base=base,rtld_base=rtld);prime(s);s.put(s.transition+0x10,'I',17);s.put(s.transition+0x14,'f',0)
  s.call('camera_r5_ease',(s.transition,s.stack+0x58,s.stack+0x28,0),1.)
  assert s.get(s.transition+0x10,'I')==1
  cases.append({'base':hex(base),'ease_expiry_clears_without_collision_private_helper':True})
  for room in (0x101,0x202):
   s=Sim(base=base,rtld_base=rtld);prime(s);s.observe(1);s.put(s.transition+0x10,'I',31)
   s.put(s.g+0x5020,'I',0x101);s.put(s.g+0x30,'H',room);s.put(s.g+0x32,'B',2)
   s.u.mem_write(s.b+0x4E8B1C,a.p.oracle.old.build.branch(0x4E8B1C,S['camera_r5_room_commit'],True))
   s.seed_registers();s.u.reg_write(R.UC_ARM64_REG_X8,s.g);s.stop_pc=s.b+0x4E8B20
   s.u.emu_start(s.b+0x4E8B04,s.stop_pc,count=1000)
   assert s.get(s.g+0x5020,'I')==room+(2<<16) and s.get(s.transition+0x10,'I')==0 and s.get(s.transition+0x24,'I')==3
   assert s.u.reg_read(R.UC_ARM64_REG_X0)==1
   cases.append({'base':hex(base),'room_commit':hex(room),'routine3_same_player_hard_cleared':True,'original_room_part_store_preserved':True})
  # At every reachable candidate instruction in publish/snapshot, inject the
  # exact private state writes of an external same-room hard commit. The actual
  # native commit join/store contract is exercised separately above.
  targets=list(range(S['camera_r5_publish_observe'],S['camera_r5_publish_return'],4))+list(range(S['camera_r5_snapshot'],S['camera_r5_snapshot_done'],4))
  for aim in (False,True):
   s=Sim(base=base,rtld_base=rtld);prime(s);s.observe(0,token=0x101);s.snapshot()
   baseline=bytes(s.u.mem_read(s.transition,64))
   if aim:
    s.put(s.p+0x114,'I',0x00010600);s.put(s.pad+0x18,'Q',16);s.put(s.ctrl+0x54,'B',0x11)
    s.put(s.b+0x1265A28,'Q',s.b+0x31CC60);s.put(s.p+0x938,'Q',s.save+0x800);s.put(s.save+0x838,'Q',s.save+0x900)
   executed=0
   for target in targets:
    s.u.mem_write(s.transition,baseline);s.put(s.state,'I',0);fired=[False]
    def inject(u,pc,size,data):
     if pc==s.b+target and not fired[0]:
      fired[0]=True;s.put(s.transition+0x10,'I',0);s.put(s.transition+0xC,'I',s.get(s.transition+0xC,'I')+1);s.put(s.transition+0x24,'I',3)
    hook=s.u.hook_add(UC_HOOK_CODE,inject)
    try:s.call('camera_r5_publish_observe')
    finally:s.u.hook_del(hook)
    if fired[0]:
     executed+=1;assert s.get(s.transition+0x10,'I')&1==0,(aim,hex(target),s.get(s.transition+0x10,'I'))
    assert s.get(s.state,'I')==0
   cases.append({'base':hex(base),'same_room_commit_publish_race_aim':aim,'reachable_instruction_injections':executed,'old_have_never_republished':True})
 result={'passed':True,'bytes':len(CODE),'symbols':S,'cases':len(cases),'native':native,'rows':cases,'source_sha256':{n:hashlib.sha256((O/n).read_bytes()).hexdigest() for n in ('camera-r5-transition-core.S','camera-r5-transition-wrappers.S')},'code_sha256':hashlib.sha256(CODE).hexdigest(),'limitations':['Independent ABI core/wrappers; root actual scattered integration pending.','Native 19870/19A80/18360/19B20 prefix executed;331A30/338A50 return0 fixtures.','Analytic room geometry in inherited tests is not real room/hardware proof.','Hard-reset race injection changes the exact private commit state words at each reachable candidate instruction; it is not a live thread scheduler.']}
 (O/'camera-r5-transition-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('rows','symbols')},indent=2))
if __name__=='__main__':run()
