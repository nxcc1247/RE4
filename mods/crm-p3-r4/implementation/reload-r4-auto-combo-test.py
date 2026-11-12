"""Actual dispatcher/motion + current camera auto ASM, two ASLR bases.
Published G view is an explicit fixture between native auto-orbit and movement;
no rendered collision camera is claimed. Imported sin/cos are hostile AAPCS.
"""
from pathlib import Path
import hashlib,itertools,json,math,struct,sys
O=Path(__file__).resolve().parent;R3=O.parent/'crm-p3-r3';sys.path[:0]=[str(O),r'D:\RE4\work\codex\pydeps']
prefix=(O/'reload-r4-dispatch-test.py').read_text().split('\nfor base in (')[0]
env={'__file__':str(O/'reload-r4-auto-combo-fixture.py'),'__name__':'auto_combo_fixture'}
exec(compile(prefix,str(O/'reload-r4-auto-combo-fixture.py'),'exec'),env)
Case=env['Case'];ns=env['ns'];assemble=env['assemble'];u32=env['u32'];u64=env['u64'];f32=env['f32'];R=env['R'];HOOK=env['UC_HOOK_CODE']
camera_source=(O/'camera-r4-auto.S').read_text();camera_hash=hashlib.sha256((O/'camera-r4-auto.S').read_bytes()).hexdigest()
assert 'stlr w8, [x3]' in camera_source and 'str s0, [x3, #0x24]' in camera_source
wrap,ws=assemble([(R3/'shared-main.S').read_text()],0x1900000)
auto,au=assemble([camera_source],0x1901000,{'crm_wrap':ws['crm_wrap'],'crm_sinf':0x654060,'crm_cosf':0x654050})
rows=[];counts={'snapshot_cases':0,'invalid_frozen_vector':0,'read_race_reset':0,'combo_frames':0,'sequences':0};snapshots=[]
angle=lambda a:math.atan2(math.sin(a),math.cos(a))
class Combo(Case):
 def __init__(self,b):
  super().__init__(b);self.ast=b+0xb2cc80;self.pin=b+0xb2c740;self.samples=[]
  self.u.mem_map(b+0x1900000,0x3000);self.w(b+0x1900000,wrap);self.w(b+0x1901000,auto)
  self.u.hook_add(HOOK,self.capture,begin=self.ub+ns['us']['moving_aim'],end=self.ub+ns['us']['moving_aim'])
  self.u.hook_add(HOOK,self.math,begin=b+0x654050,end=b+0x654060)
 def capture(self,u,pc,size,data):
  p=u.reg_read(R.UC_ARM64_REG_X5);self.samples.append({'x5':p,'vec':struct.unpack('<ff',u.mem_read(p,8)) if p else None})
 def math(self,u,pc,size,data):
  fn={self.base+0x654050:math.cos,self.base+0x654060:math.sin}.get(pc)
  if fn is None:return
  val=fn(ns['asf'](u.reg_read(R.UC_ARM64_REG_S0)));lr=u.reg_read(R.UC_ARM64_REG_LR)
  for i in range(18):u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),0xDADA0000+i)
  for i in list(range(8))+list(range(16,32)):u.reg_write(getattr(R,f'UC_ARM64_REG_Q{i}'),0x11112222333344445555666677778888)
  for i in range(8,16):u.reg_write(getattr(R,f'UC_ARM64_REG_Q{i}'),(0xCCCC<<64)|u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')))
  u.reg_write(R.UC_ARM64_REG_S0,struct.unpack('<I',f32(val))[0]);u.reg_write(R.UC_ARM64_REG_NZCV,0x90000000);u.reg_write(R.UC_ARM64_REG_PC,lr)
 def state(self,phase=4,sub=1,held=0,run=64,owner=True,axes=(0,4096),dt=1.):
  self.reset();self.samples=[];self.w(self.ast,b'\0'*0x30)
  self.w(self.base+0x113176c,b'\x0a');self.w(self.p+0x116,bytes([phase,sub]));self.w(self.base+0x124ec50,u64(held|run))
  self.w(self.base+0xb2c768,u64(self.p if owner else 0));self.w(self.state_addr+0x30,struct.pack('<ii',*axes))
  self.w(self.g+0xa4,f32(dt))
 @property
 def state_addr(self):return self.base+0xb2c780
 def orbit(self):
  for i,v in ((21,self.pin),(25,self.g),(26,self.p)):self.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),v)
  self.u.reg_write(R.UC_ARM64_REG_SP,self.top);self.u.reg_write(R.UC_ARM64_REG_LR,self.stop)
  self.u.emu_start(self.base+au['camera_r4_auto_orbit'],self.stop,count=2000)
  assert self.u.reg_read(R.UC_ARM64_REG_SP)==self.top and self.u.reg_read(R.UC_ARM64_REG_PC)==self.stop

# Case.reset assigns self.state to numeric private aim address; name configuration
# method separately to avoid that frozen fixture field shadowing the method.
Combo.configure=Combo.state
for base in (0x10000000,0x130000000):
 c=Combo(base)
 for phase,sub,held,run,ap,eligible,who,yaw in itertools.product((1,4),(0,1),(0,16),(0,64),(0,1,2,3),(0,1),(0,1,2),(-1.3,.7)):
  c.configure(phase,sub,held,run,True,(1700,2600));c.w(c.ast,u32(ap));c.w(c.ast+8,u64((0,c.p,c.p+8)[who]));c.w(c.ast+0x18,u32(eligible));c.w(c.ast+0x20,struct.pack('<ff',math.sin(yaw),math.cos(yaw)))
  actual=-.4;c.w(c.g+0x158,f32(100*math.sin(actual)));c.w(c.g+0x160,f32(100*math.cos(actual)))
  published=bool(held or phase==4 or phase==1 and sub==0)
  assert bool(c.quick(0))==published
  before=(c.rf(c.p+0xa4),c.rf(c.p+0xac));c.checked(1)
  if published:
   use=not held and ap==2 and eligible and who==1
   assert bool(c.samples[-1]['x5'])==bool(use)
   if use:assert c.samples[-1]['x5']==c.top-8 and c.samples[-1]['vec']==struct.unpack('<ff',c.u.mem_read(c.ast+0x20,8))
   reference=yaw if use else actual;speed=30 if held else 140 if run else 58
   ex=(math.sin(reference)*2600-math.cos(reference)*1700)*speed/4096
   ez=(math.cos(reference)*2600+math.sin(reference)*1700)*speed/4096
   assert abs(c.rf(c.p+0xa4)-before[0]-ex)<.001 and abs(c.rf(c.p+0xac)-before[1]-ez)<.001
  else:assert not c.samples and not c.native_calls
  counts['snapshot_cases']+=1
 for vec in ((0.,0.),(float('nan'),1.),(1.,float('inf')),(1e-8,0.)):
  c.configure();c.w(c.ast,u32(2));c.w(c.ast+8,u64(c.p));c.w(c.ast+0x18,u32(1));c.w(c.ast+0x20,struct.pack('<ff',*vec))
  assert c.quick(0);before=bytes(c.u.mem_read(c.p,0x1000));c.checked(1)
  assert not c.native_calls and before==bytes(c.u.mem_read(c.p,0x1000));counts['invalid_frozen_vector']+=1
 # Simulate invalidation between copied vector and second phase/owner/eligible
 # check. Hook is on the actual STUR/STR stack copy instruction in dispatcher.
 from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
 start=ns['us']['aim_move'];stores=[i.address for i in Cs(CS_ARCH_ARM64,CS_MODE_ARM).disasm(ns['sub'][start-0x3418c8:],start) if i.mnemonic=='str' and i.op_str=='x10, [sp, #0x38]']
 assert len(stores)==1
 for field in (0,8,0x18):
  c.configure();c.w(c.ast,u32(2));c.w(c.ast+8,u64(c.p));c.w(c.ast+0x18,u32(1));c.w(c.ast+0x20,struct.pack('<ff',1.,0.));assert c.quick(0)
  hh=c.u.hook_add(HOOK,lambda u,pc,size,data:c.w(c.ast+field,u64(0) if field==8 else u32(0)),begin=c.ub+stores[0],end=c.ub+stores[0])
  c.checked(1);c.u.hook_del(hh);assert c.samples[-1]['x5']==0;counts['read_race_reset']+=1
 # Actual camera auto activation under hostile libm publishes frozen sin/cos.
 # While its private camera target rotates180deg, each native move stays on the
 # frozen world heading. G tracks this changing target as an explicit fixture.
 for dt in (.5,1.,3.):
  for left in ((0,-4096),(1481,-3819)):
   c.configure(axes=left,dt=dt);body=1.1;left_angle=math.atan2(*left);live=angle(body+left_angle)
   c.w(c.p+0xb4,f32(body));c.w(c.pin+0x10,f32(live));c.w(c.pin+0x14,f32(live))
   c.w(c.ast,u32(1));c.w(c.ast+4,f32(75-dt));c.w(c.ast+8,u64(c.p));c.w(c.ast+0x14,f32(left_angle));c.w(c.ast+0x18,u32(1));c.w(c.ast+0x1c,f32(live))
   yaw0=c.rf(c.pin+0x14);path=[];frozen=None
   for frame in range(60):
    c.orbit();assert c.r32(c.ast)==2
    if frozen is None:frozen=tuple(struct.unpack('<ff',c.u.mem_read(c.ast+0x20,8)))
    assert tuple(struct.unpack('<ff',c.u.mem_read(c.ast+0x20,8)))==frozen
    live=c.rf(c.pin+0x14);c.w(c.g+0x158,f32(100*math.sin(live)));c.w(c.g+0x160,f32(100*math.cos(live)))
    # Exact native reload-ending ready0 bridge is included mid-sequence.
    c.w(c.p+0x116,b'\x01\x00' if frame>=40 else b'\x04\x03')
    assert c.quick(0);before=(c.rf(c.p+0xa4),c.rf(c.p+0xac));c.checked(1)
    actual=(c.rf(c.p+0xa4)-before[0],c.rf(c.p+0xac)-before[1]);mag=max(4096,math.hypot(*left));scale=140*dt/mag
    expect=((frozen[0]*left[1]-frozen[1]*left[0])*scale,(frozen[1]*left[1]+frozen[0]*left[0])*scale)
    assert max(abs(a-b) for a,b in zip(actual,expect))<.003,(base,dt,left,frame,actual,expect)
    assert c.samples[-1]['x5']==c.top-8;path.append(actual);counts['combo_frames']+=1
   assert abs(angle(c.rf(c.pin+0x14)-yaw0))>1.5 and c.rf(c.p+0xb4)==struct.unpack('<f',f32(body))[0]
   rows.append({'base':hex(base),'dt':dt,'left':left,'frames':60,'camera_turn':angle(c.rf(c.pin+0x14)-yaw0),'frozen_vector':frozen,'fixed_world_displacement':path[-1]});counts['sequences']+=1
out={'status':'PASS','counts':counts,'camera_source_sha256':camera_hash,'dispatcher_code_sha256':hashlib.sha256(ns['sub']).hexdigest(),'rows':rows,
 'abi':'w4=speed bits, x5=0 actual G or caller stack snapshot of finite frozen horizontal view; helper returns P',
 'scope':['actual camera auto activation with release-published sin/cos and hostile sin/cos imports','actual acquire/recheck snapshot dispatcher and original2B86A0/279AB0/28B570','held aims alwaysactual, unheld only owned eligiblephase2','phase/owner/eligibility invalidation during snapshot fallsbackactual','continuous moving reload→ownedready0 while camera rotates'],
 'limits':['G view publication follows private camera yaw in controlled fixture; not full18520/18990/worldcollision rendering','Same-owner reset/reactivation ABA cannot be proved impossible without generation counter; local stable snapshot prevents later live mutation during helper']}
(O/'reload-r4-auto-combo-results.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
