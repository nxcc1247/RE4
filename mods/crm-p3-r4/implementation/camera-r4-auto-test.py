"""Execute auto-reference/orbit assembly and its closed native-camera loop.
Private fixture addresses are not production cave allocations.
"""
from pathlib import Path
import importlib.util,json,struct,math,hashlib,inspect,textwrap
O=Path(__file__).parent
sp=importlib.util.spec_from_file_location('publish_fixture',O/'camera-r4-publish-test.py')
p=importlib.util.module_from_spec(sp);sp.loader.exec_module(p)
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
R=p.R;A=0x1C20000;CT=0x1C21000;ST=0x100000;GT=0x1C22000
AUTO,SYM=p.assemble([(O/'camera-r4-auto.S').read_text()],A,{'crm_wrap':p.full.SYMS['main']['crm_wrap'],'crm_sinf':0x654060,'crm_cosf':0x654050})
GATE,_=p.assemble([(O/'reload-r4-gate-candidate.S').read_text()],GT,{})
CAM,_=p.assemble(['stp x29,x30,[sp,#-16]!\nbl auto\nldp x29,x30,[sp],#16\nldr w8,[sp,#0x54]\nret'],CT,{'auto':SYM['camera_r4_auto_orbit']})
f32=lambda x:struct.unpack('<f',struct.pack('<f',x))[0]
# Old fixture assumes the previous held word is the fixed sentinel A55A.
# Permit a real per-frame previous-held value while keeping its ABI assertions.
_old_input=p.oracle.Scene.input
_ns={}
exec(textwrap.dedent(inspect.getsource(_old_input)).replace('==0xA55A','==self.get(self.pad+0x10,\'Q\')'),_old_input.__globals__,_ns)
native_input=_ns['input']

class Auto(p.Rendered):
 def __init__(self,planes=(),base=0x7100000000):
  super().__init__('r4',planes,base,0x7000000000 if base==0x7100000000 else 0x180000000)
  self.autostate=self.b+0xB2CC80;self.want_sprint=False
  self.u.mem_write(self.b+A,AUTO);self.u.mem_write(self.b+CT,CAM)
  self.u.mem_write(self.b+GT,GATE)
  self.u.mem_write(self.b+p.full.SYMS['main']['crm_gate'],p.oracle.old.build.branch(p.full.SYMS['main']['crm_gate'],GT))
  c=p.full.SYMS['main']['camera_orbit']
  assert bytes(self.u.mem_read(self.b+c,4))==bytes.fromhex('e85740b9')
  self.u.mem_write(self.b+c,p.oracle.old.build.branch(c,CT,True))
  begin=p.full.SYMS['sdk']['sdk_input'];at=begin-p.full.ORIGINS['sdk']
  found=[i.address for i in Cs(CS_ARCH_ARM64,CS_MODE_ARM).disasm(p.full.CODE['sdk'][at:],begin) if i.mnemonic=='fmov' and i.op_str=='s1, w23']
  assert len(found)==1;self.input_ref_hook=found[0]
  # The fixture uses native MID63 to exercise the frozen input loop. Production
  # root supplies its new4096 private axes; the helper only consumes eligibility.
  source='''
  stp x29,x30,[sp,#-16]!
  mov w0,#0
  tbz x28,#6,ready
  ldp w8,w9,[x19]
  orr w8,w8,w9
  cbz w8,ready
  MAIN x8,0x11c7d68,x25
  ldr w8,[x8]
  add x9,x24,#0xc0
  add x10,x24,#8
  cmp w8,#1
  csel x9,x9,x10,eq
  ldrsb w8,[x9]
  cmp w8,#0
  cneg w8,w8,mi
  cmp w8,#12
  b.hi ready
  ldrsb w8,[x9,#1]
  cmp w8,#0
  cneg w8,w8,mi
  cmp w8,#12
  b.hi ready
  mov w0,#1
 ready:
  MAIN x16,0x1c20000,x25
  blr x16
  ldp x29,x30,[sp],#16
  fmov s1,w23
  ret
  '''
  stub,_=p.assemble([source],ST,{})
  self.u.mem_write(self.sdk+ST,stub)
  self.u.mem_write(self.sdk+self.input_ref_hook,p.oracle.old.build.branch(self.input_ref_hook,ST,True))
 def memory_write(self,uc,access,address,size,value,data):
  if hasattr(self,'autostate') and self.autostate<=address and address+size<=self.autostate+48:return
  return super().memory_write(uc,access,address,size,value,data)
 def input(self,axes=(0,0),held=0,rx=0,mode=0,ry=0,invert=False):
  self.put(self.mid+0x10,'I',0);self.put(self.mid+0x14,'I',(1<<15) if self.want_sprint else 0)
  self.put(self.pad+0x10,'Q',64 if self.want_sprint else 0)
  # Root owns early-zero/invalid/busy exits which cannot reach the atan2 hook.
  # Execute the documented clear writes explicitly in this integration fixture.
  if axes==(0,0) or held&16 or self.get(self.g+0x1A8,'I')&(1<<31):
   self.put(self.autostate,'I',0);self.put(self.autostate+0x18,'I',0)
  return native_input(self,axes,held,rx,mode,ry,invert)

def prime(s,dt=1.):
 for k in range(4):s.frame(init=k==0)
 yaw=s.rendered_history[-1]['rendered_yaw'];s.put(s.p+0xB4,'f',p.oracle.angle(yaw-math.pi))
 s.put(s.g+0xA4,'f',dt)

def direct(s,label,eligibility=1,yaw=.7):
 s.seed_registers();s.u.reg_write(R.UC_ARM64_REG_X0,eligibility);s.u.reg_write(R.UC_ARM64_REG_X20,s.p)
 s.u.reg_write(R.UC_ARM64_REG_S0,p.oracle.bits(yaw));s.u.reg_write(R.UC_ARM64_REG_LR,s.b+CT+0x100)
 g={i:s.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in range(18,30)}
 d={i:s.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')) for i in range(8,16)}
 w23=s.u.reg_read(R.UC_ARM64_REG_W23);s.stop_pc=s.b+CT+0x100
 s.u.emu_start(s.b+SYM['camera_r4_auto_reference'],s.stop_pc,count=10000)
 assert s.u.reg_read(R.UC_ARM64_REG_SP)==s.stack
 assert {i:s.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in g}==g
 assert {i:s.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')) for i in d}==d
 assert s.u.reg_read(R.UC_ARM64_REG_W23)==w23
 return s.sf(R.UC_ARM64_REG_S0)

def cam_direct(s,dt):
 s.put(s.g+0xA4,'f',dt);s.seed_registers()
 for n,v in ((21,s.state),(25,s.g),(26,s.p)):s.u.reg_write(getattr(R,f'UC_ARM64_REG_X{n}'),v)
 s.u.reg_write(R.UC_ARM64_REG_LR,s.b+CT+0x100);s.stop_pc=s.b+CT+0x100
 g={i:s.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in range(18,30)}
 d={i:s.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')) for i in range(8,16)}
 before=bytes(s.u.mem_read(s.p,0x1000))
 s.u.emu_start(s.b+SYM['camera_r4_auto_orbit'],s.stop_pc,count=10000)
 assert s.u.reg_read(R.UC_ARM64_REG_SP)==s.stack
 assert {i:s.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in g}==g
 assert {i:s.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')) for i in d}==d
 assert bytes(s.u.mem_read(s.p,0x1000))==before

def run():
 rows=[];resets=[];dtcases=[]
 for base in (0x7100000000,0x100000000):
  for dt in (1.,.5):
   for name,planes in (('open',()),('wall700',(((0,0,1),-700),)),('corner800',(((0,0,1),-800),((1,0,0),-800)))):
    s=Auto(planes,base);prime(s,dt);s.want_sprint=True;phases=[];ys=[];delayunits=0;activation=None;frozen=None;anchor=[0.,0.,0.]
    for k in range(int(180/dt)):
     r=s.frame(axes=(0,-63),anchor=anchor)
     phase=s.get(s.autostate,'I');phases.append(phase);ys.append(r['player_yaw'])
     if phase==0:delayunits=0
     if phase==1:delayunits=s.get(s.autostate+4,'f')
     if phase==2 and activation is None:
      activation=k;assert delayunits<75<=delayunits+dt,(name,dt,k,delayunits,s.get(s.autostate+4,'f'));frozen=r['player_yaw'];initial_camera=r['rendered_yaw']
     if phase==2:assert abs(p.oracle.angle(r['player_yaw']-frozen))<2e-5
     if phase==2:
      ref=s.get(s.autostate+0x14,'f');vx=s.get(s.autostate+0x20,'f');vz=s.get(s.autostate+0x24,'f')
      assert abs(vx-math.sin(ref))<1e-7 and abs(vz-math.cos(ref))<1e-7
     anchor[0]+=math.sin(r['player_yaw'])*60*dt;anchor[2]+=math.cos(r['player_yaw'])*60*dt
    assert activation is not None
    err=abs(p.oracle.angle(s.rendered_history[-1]['rendered_yaw']-frozen))
    assert err<.002,(name,dt,err)
    rows.append({'base':hex(base),'dt':dt,'scenario':name,'frames':len(phases),'activation_frame':activation+1,'activation_seconds':(activation+1)*dt/30,'final_behind_error_deg':math.degrees(err),'world_heading_stable_after_activation':True})
  # Ordinary backward walking must never auto-turn, even far beyond2.5 seconds.
  s=Auto(base=base);prime(s)
  for k in range(180):s.frame(axes=(0,-63));assert s.get(s.autostate,'I')==0
  rows.append({'base':hex(base),'scenario':'ordinary_backward_walk','frames':180,'no_autoturn':True})
  s=Auto(base=base);prime(s);s.want_sprint=True
  for k in range(40):s.frame(axes=(0,-63))
  assert s.get(s.autostate,'I')==1
  s.frame(axes=(63,0));assert s.get(s.autostate,'I')==0
  for k in range(74):s.frame(axes=(0,-63));assert s.get(s.autostate,'I')!=2
  s.frame(axes=(0,-63));assert s.get(s.autostate,'I')==2
  resets.append({'base':hex(base),'reason':'delay_left_turn_then_fresh75','immediate_reset_and_full_new_delay':True})
  for reason in ('sprint-release','left-neutral','right-x','right-y','aim','menu','owner-change'):
   s=Auto(base=base);prime(s);s.want_sprint=True
   for k in range(95):s.frame(axes=(0,-63))
   assert s.get(s.autostate,'I')==2
   kwargs={'axes':(0,-63)}
   if reason=='sprint-release':s.want_sprint=False
   elif reason=='left-neutral':kwargs['axes']=(0,0)
   elif reason=='right-x':kwargs['rx']=40
   elif reason=='right-y':kwargs['ry']=40
   elif reason=='aim':kwargs['held']=16
   elif reason=='menu':s.put(s.g+0x1A8,'I',1<<31)
   elif reason=='owner-change':s.put(s.autostate+8,'Q',s.p+0x100)
   s.frame(**kwargs)
   assert s.get(s.autostate,'I') in (0,1) and s.get(s.autostate,'I')!=2,reason
   resets.append({'base':hex(base),'reason':reason,'phase':s.get(s.autostate,'I'),'frozen_reference_released':True})
  # Exact accepted reload eligibility does not clear a frozen reference. The
  # agent's native-gate tests separately prove which move6 windows are accepted.
  s=Auto(base=base);prime(s)
  s.put(s.autostate,'I',2);s.put(s.autostate+8,'Q',s.p);s.put(s.autostate+0x14,'f',-.75)
  for state in (0x00040600,0x01040600,0x02040600,0x03040600,0x00010600):
   s.put(s.p+0x114,'I',state);assert direct(s,'reload')==-.75;assert s.get(s.autostate,'I')==2
  resets.append({'base':hex(base),'reason':'accepted_reload_reference_continuity','states':[hex(x) for x in (0x00040600,0x01040600,0x02040600,0x03040600,0x00010600)],'input_reference_ABI_checked':True})
  for dt in (0.,-1.,3.01,float('inf'),float('-inf'),float('nan')):
   s=Auto(base=base);prime(s);s.put(s.autostate,'I',2);s.put(s.autostate+8,'Q',s.p);s.put(s.autostate+0x18,'I',1)
   before=bytes(s.u.mem_read(s.state+0x10,8));cam_direct(s,dt)
   assert s.get(s.autostate,'I')==0 and bytes(s.u.mem_read(s.state+0x10,8))==before
   dtcases.append({'base':hex(base),'dt':str(dt),'phase_reset_no_target_write':True,'camera_ABI_no_player_write':True})
 result={'passed':True,'candidate_bytes':len(AUTO),'reference_bytes':SYM['camera_r4_auto_orbit']-A,'orbit_and_literals_bytes':len(AUTO)-(SYM['camera_r4_auto_orbit']-A),
  'native_closed_loop_cases':rows,'reset_cases':resets,'invalid_dt_cases':dtcases,'baseline_module_sha256':p.full.HASHES,
  'source_sha256':{n:hashlib.sha256((O/n).read_bytes()).hexdigest() for n in ('camera-r4-auto.S','camera-r4-auto-test.py','camera-r4-final-publish.S','camera-r4-follow.S','reload-r4-gate-candidate.S')},
  'limits':['Four frozen R3 module payloads plus private candidate trampolines; not final root R4 integrated payload or production code allocation.',
  'Original native MID63 upstream is retained to exercise feedback; root new4096 radial axes and exact early-exit reset integration need final root verification.',
  'Native camera, collision and final publication execute with analytic plane queries and rest-head fixture, not actual rooms or animation.',
  'Reload continuity check executes reference helper under supplied accepted eligibility; exact native reload producer/gate is independently tested by movement agent.',
  'No runtime scheduling proof; reference and camera helper contract requires existing P2 lock and reset stores at untaken/invalid input exits.']}
 (O/'camera-r4-auto-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':run()
