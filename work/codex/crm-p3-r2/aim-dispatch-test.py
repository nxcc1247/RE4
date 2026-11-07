"""Independent actual-instruction P3 dispatcher/main-bridge integration tests.
Root sources are read and assembled privately, never rewritten. Native movement,
its matrix/vector helpers and input history instructions execute unmodified.
Only the existing atan2f PLT is modelled as a hostile AAPCS64 math service.
"""
from pathlib import Path
import hashlib,json,math,struct,sys,time
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from asm_util import assemble
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm64_const import *
O=Path(__file__).resolve().parent
NAMES=['shared-main.S', 'camera-p3.S', 'framing-main.S', 'pitch-mainbridge.S', 'bridges-main.S', 'gyro-main.S', 'gyro-sdk.S', 'input-sdk.S', 'pitch-sdk.S', 'follow-sdk-bridge.S', 'aim-subsdk.S', 'moving-aim.S', 'follow-subsdk.S']
src={n:(O/n).read_text() for n in NAMES}
source_hash={n:hashlib.sha256(s.encode()).hexdigest() for n,s in src.items()}
main=(O/'integrated-main.bin').read_bytes();ms=json.loads((O/'integrated-main-symbols.json').read_text())
sdk=(O/'integrated-sdk.bin').read_bytes();ss=json.loads((O/'integrated-sdk-symbols.json').read_text())
sub=(O/'integrated-subsdk0.bin').read_bytes();us=json.loads((O/'integrated-subsdk0-symbols.json').read_text())
original=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
assert hashlib.sha256(original).hexdigest()=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
def u32(x):return struct.pack('<I',x&0xffffffff)
def u64(x):return struct.pack('<Q',x)
def f32(x):return struct.pack('<f',x)
def asf(x):return struct.unpack('<f',u32(x))[0]
MASKS=[0x14149060,0x1064a002,0x40008000,0x800]
counts={'phase_substate':0,'independent_gate':0,'abi':0,'sequences':0,'bridges':0}
details=[]

class Case:
 def __init__(self,base):
  self.base=base;self.sb=base+0x4000000;self.ub=base+0x8000000
  self.p=base+0x2000000;self.g=base+0x2002000;self.wep=base+0x2010000;self.gun=base+0x2012000
  self.top=base+0x2110000;self.stop=base+0x2200000;self.state=base+0xb2c780
  self.u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);u=self.u
  for a,n in [(base,0x1280000),(self.p,0x20000),(self.top-0x10000,0x10000),
              (self.stop,0x1000),(self.sb+0x4e7000,0x2000),(self.ub+0x341000,0x2000)]:u.mem_map(a,n)
  u.mem_write(base,original);u.mem_write(base+0x655850,main)
  u.mem_write(self.sb+0x4e7960,sdk);u.mem_write(self.ub+0x3418c8,sub)
  u.hook_add(UC_HOOK_CODE,self.atan,begin=base+0x654090,end=base+0x654090)
  u.hook_add(UC_HOOK_CODE,self.native,begin=base+0x2b86a0,end=base+0x2b86a0)
  self.native_calls=0;self.atan_calls=0
  self.reset()
 def w(self,a,data):self.u.mem_write(a,data)
 def r32(self,a):return struct.unpack('<I',self.u.mem_read(a,4))[0]
 def r64(self,a):return struct.unpack('<Q',self.u.mem_read(a,8))[0]
 def rf(self,a):return struct.unpack('<f',self.u.mem_read(a,4))[0]
 def reset(self):
  self.w(self.p,b'\0'*0x1000);self.w(self.g,b'\0'*0x9000);self.w(self.wep,b'\0'*0x1000)
  for row in range(3):self.w(self.p+0x18+row*16,struct.pack('<ffff',*[1. if i==row else 0. for i in range(3)],0.))
  self.w(self.p+0xa4,struct.pack('<ffffff',100.,20.,-80.,.11,-.7,.31))
  self.w(self.p+0x114,bytes([0,6,1,1]));self.w(self.p+0x352,struct.pack('<H',0x300));self.w(self.p+0x348,f32(30))
  self.w(self.p+0x938,u64(self.wep));self.w(self.wep+0x38,u64(self.gun))
  self.w(self.g+0xa4,f32(1));self.w(self.g+0x14c,struct.pack('<ffffff',0.,0.,0.,0.,0.,100.))
  for off,val in [(0x113b398,self.p),(0xb1ae08,self.g),(0x1265a28,self.base+0x31cc60),
                  (0xb25dc0,self.base+0x124e9c8),(0xb25d78,self.base+0xb1ae08)]:self.w(self.base+off,u64(val))
  self.w(self.base+0x113176c,b'\x11');self.w(self.base+0x1131c34,f32(.5))
  self.w(self.base+0x124ec48,u64(16));self.w(self.base+0x124ec50,u64(16))
  self.w(self.state,b'\0'*0x80);self.w(self.base+0xb2c740,b'\0'*0x40)
  self.w(self.state+0x20,u64(self.sb+0x4e7960));self.w(self.state+0x28,u64(self.ub+us['aim_dispatch']))
  self.w(self.state+0x30,struct.pack('<iiii',0,63,31,-32))
  self.w(self.state+0x40,struct.pack('<iiiiii',31,-32,0,0,0,0))
  self.w(self.state+0x58,u64(self.p));self.w(self.state+0x60,u32(2)+u32(1))
  self.w(self.state+0x70,struct.pack('<ii',0,63))
  self.w(self.base+0x124e9c8,struct.pack('<ii',-61,55)+bytes([31,224])+b'\0'*18)
  self.native_calls=0;self.atan_calls=0
 def atan(self,u,a,size,data):
  self.atan_calls+=1;result=math.atan2(asf(u.reg_read(UC_ARM64_REG_S0)),asf(u.reg_read(UC_ARM64_REG_S1)))
  lr=u.reg_read(UC_ARM64_REG_LR)
  for j in range(18):u.reg_write(UC_ARM64_REG_X0+j,0xaaaa0000+j)
  for j in list(range(8))+list(range(16,32)):u.reg_write(UC_ARM64_REG_Q0+j,0xfedcba98765432100123456789abcdef)
  for j in range(8,16):u.reg_write(UC_ARM64_REG_Q0+j,(0xabcdef<<64)|u.reg_read(UC_ARM64_REG_D0+j))
  u.reg_write(UC_ARM64_REG_NZCV,0x90000000);u.reg_write(UC_ARM64_REG_FPSR,0x11)
  u.reg_write(UC_ARM64_REG_S0,struct.unpack('<I',f32(result))[0]);u.reg_write(UC_ARM64_REG_PC,lr)
 def native(self,u,a,size,data):self.native_calls+=1
 def quick(self,mode,label='aim_dispatch'):
  u=self.u;u.reg_write(UC_ARM64_REG_X0,mode);u.reg_write(UC_ARM64_REG_X1,self.base);u.reg_write(UC_ARM64_REG_X2,self.p)
  u.reg_write(UC_ARM64_REG_SP,self.top);u.reg_write(UC_ARM64_REG_LR,self.stop)
  u.emu_start(self.ub+us[label],self.stop,count=1500)
  assert u.reg_read(UC_ARM64_REG_PC)==self.stop,(label,hex(u.reg_read(UC_ARM64_REG_PC)))
  return u.reg_read(UC_ARM64_REG_X0)
 def checked(self,mode,label='aim_dispatch'):
  u=self.u;saved={}
  for j in range(31):
   reg=globals()[f'UC_ARM64_REG_X{j}'];v=0x1234000000000000+j;u.reg_write(reg,v)
   if j>=18 and j<30:saved[reg]=v
  qsaved={}
  for j in range(32):
   v=((0xaabb0000+j)<<64)|(0xccdd0000+j);u.reg_write(UC_ARM64_REG_Q0+j,v);qsaved[j]=v
  u.reg_write(UC_ARM64_REG_X12,0x1122334455667788)
  u.reg_write(UC_ARM64_REG_FPCR,0x1000000);u.reg_write(UC_ARM64_REG_FPSR,0x95)
  before_fp=(u.reg_read(UC_ARM64_REG_FPCR),u.reg_read(UC_ARM64_REG_FPSR))
  out=self.quick(mode,label)
  assert all(u.reg_read(r)==v for r,v in saved.items()),('calleeGPR',mode)
  assert u.reg_read(UC_ARM64_REG_SP)==self.top
  for j in range(8,16):assert u.reg_read(UC_ARM64_REG_D0+j)==qsaved[j]&((1<<64)-1)
  if mode==2:
   assert u.reg_read(UC_ARM64_REG_X1)==self.base and u.reg_read(UC_ARM64_REG_X2)==self.p
   assert u.reg_read(UC_ARM64_REG_X12)==0x1122334455667788
   for j,v in qsaved.items():assert u.reg_read(UC_ARM64_REG_Q0+j)==v,('pointerFP',j)
  if mode in (1,2):assert before_fp==(u.reg_read(UC_ARM64_REG_FPCR),u.reg_read(UC_ARM64_REG_FPSR))
  counts['abi']+=1;return out
 def input(self,held):
  u=self.u;self.w(self.base+0x124ec50,u64(held));before=(0x1000000,0x95)
  u.reg_write(UC_ARM64_REG_FPCR,before[0]);u.reg_write(UC_ARM64_REG_FPSR,before[1])
  u.reg_write(UC_ARM64_REG_X8,held);u.reg_write(UC_ARM64_REG_X19,self.base+0x124e9c8)
  u.reg_write(UC_ARM64_REG_X24,self.base+0x124ec38);u.reg_write(UC_ARM64_REG_SP,self.top)
  u.reg_write(UC_ARM64_REG_LR,self.stop)
  u.emu_start(self.base+ms['input_hook'],self.base+0x260aa4,count=3000)
  assert u.reg_read(UC_ARM64_REG_PC)==self.base+0x260aa4
  assert u.reg_read(UC_ARM64_REG_SP)==self.top
  assert before==(u.reg_read(UC_ARM64_REG_FPCR),u.reg_read(UC_ARM64_REG_FPSR))
  assert self.r64(self.base+0x124ec48)==self.r64(self.base+0x124ec50)
  counts['bridges']+=1

started=time.monotonic()
for base in (0x10000000,0x130000000):
 c=Case(base)
 # Exhaustive 16-bit phase/substate space, separately for pointer and movement.
 for mode in (1,2):
  for phase in range(256):
   c.w(c.p+0x116,bytes([phase]))
   for substate in range(256):
    c.w(c.p+0x117,bytes([substate]))
    # Call the real gate directly to enumerate movement without 65536 displacements.
    out=c.quick(mode,'aim_gate')
    allowed=(phase==1 and substate in (0,1,4)) or (phase==2 and substate<=1) or (phase==4 and substate<=3) or (mode==2 and phase==0 and substate<=3)
    assert bool(out)==allowed,('phase/substate',mode,phase,substate,out)
    counts['phase_substate']+=1
 c.reset()
 for off,accept in [(0x114,0),(0x115,6)]:
  for val in range(256):
   c.w(c.p+off,bytes([val]));assert bool(c.quick(2))==(val==accept),('main/move',off,val);counts['independent_gate']+=1
  c.w(c.p+off,bytes([accept]))
 for mode in (1,2):
  for camera in range(256):
   c.w(base+0x113176c,bytes([camera]));assert bool(c.quick(mode,'aim_gate'))==(camera in (10,17));counts['independent_gate']+=1
 c.reset()
 for word,mask in enumerate(MASKS):
  for bit in range(32):
   c.w(c.g+0x5090+4*word,u32(1<<bit));assert bool(c.quick(2))==(not bool(mask&(1<<bit))),('status',word,bit);counts['independent_gate']+=1
  c.w(c.g+0x5090+4*word,u32(0))
 for bit in range(32):
  c.w(c.g+0x1a8,u32(1<<bit));assert bool(c.quick(2))==(bit not in (31,28));counts['independent_gate']+=1
 c.w(c.g+0x1a8,u32(0))
 for collision in (0,0x100,0x200,0x300,0xffff):
  c.w(c.p+0x352,struct.pack('<H',collision))
  assert bool(c.quick(2))
  assert bool(c.quick(1,'aim_gate'))==((collision&0x300)==0x300)
  counts['independent_gate']+=2
 c.reset()
 for bits in [0,1,0x3f800000,0x7f7fffff,0x7f800000,0x7fc00000,0x80000000,0xbf800000,0xff800000,0xffffffff]:
  c.w(c.p+0x348,u32(bits));assert bool(c.quick(2))
  assert bool(c.quick(1,'aim_gate'))==(0<bits<0x7f800000),('radius',hex(bits));counts['independent_gate']+=2
 c.reset()
 for addr,bad in [(base+0x113b398,0),(base+0xb1ae08,0),(base+0x1265a28,base+0x31b9f0),
                  (base+0x124ec50,0),(c.p+0x938,0),(c.wep+0x38,0),(c.state+0x58,c.p+8)]:
  old=bytes(c.u.mem_read(addr,8));c.w(addr,u64(bad));assert c.checked(2)==0;assert c.checked(1)==c.p
  c.w(addr,old);counts['independent_gate']+=2
 c.w(c.p+0x544,u32(2));assert c.checked(2)==0;c.w(c.p+0x544,u32(0))
 assert c.checked(2)==c.state+0x40
 for phase,subs in [(0,range(4)),(1,(0,1,4)),(2,(0,1)),(4,range(4))]:
  for substate in subs:
   c.w(c.p+0x116,bytes([phase,substate]));assert c.checked(2)==c.state+0x40
 c.reset();before=c.rf(c.p+0xac);assert c.checked(1)==c.p;assert c.native_calls==1 and abs(c.rf(c.p+0xac)-before-30)<1e-5
 assert c.checked(1)==c.p and c.native_calls==1
 c.w(c.state+0x60,u32(3));c.checked(1);assert c.native_calls==2
 c.w(c.state+0x60,u32(0));c.w(c.state+0x64,u32(0xffffffff));c.checked(1);assert c.native_calls==3
 counts['sequences']+=3
 # Real input gateway + relocated SDK input + producer + original history write.
 c.reset();c.w(c.p+0x115,b'\0');c.w(base+0x113176c,b'\x0a');c.w(base+0x124ec48,u64(0))
 c.w(c.g+0x158,f32(100));c.w(c.g+0x160,f32(0));c.input(16|15|64)
 assert c.atan_calls==1 and abs(c.rf(c.p+0xb4)-math.pi/2)<1e-6
 assert c.rf(base+0x1131c34)==0, 'seed must clear orbit consumed by native14380'
 assert c.r64(c.state+0x58)==c.p and bytes(c.u.mem_read(c.state+0x70,8))==struct.pack('<ii',0,63)
 assert c.r64(base+0x124ec50)==16|64
 c.w(c.p+0x115,b'\x06');c.w(c.p+0x116,b'\0\x01');c.w(c.g+0x158,f32(-100));c.input(16)
 assert c.atan_calls==1 and abs(c.rf(c.p+0xb4)-math.pi/2)<1e-6
 assert c.checked(2)==c.state+0x40;c.checked(1);assert c.native_calls==0
 c.w(c.p+0x116,b'\x01\x01');c.w(base+0x113176c,b'\x11');c.input(16)
 c.checked(1);assert c.native_calls==1
 c.input(0);assert c.r64(c.state+0x58)==0 and c.checked(2)==0
 c.checked(1);assert c.native_calls==1
 counts['sequences']+=5
 # R2 ordinary cameraA movement and held/released reload use the real producer,
 # snapshot dispatcher and native movement helper. Leaving reload is immediate.
 for camera in (10,17):
  for held in (0,16):
   for substate in range(4):
    c.reset();c.w(base+0x113176c,bytes([camera]));c.w(c.p+0x116,bytes([4,substate]))
    yaw=c.rf(c.p+0xb4);c.input(held|15)
    assert c.r64(c.state+0x58)==c.p and c.rf(c.p+0xb4)==yaw
    assert c.r64(base+0x124ec50)==held
    before=c.rf(c.p+0xac);c.checked(1)
    assert c.native_calls==1 and abs(c.rf(c.p+0xac)-before-30)<1e-5
    c.checked(1);assert c.native_calls==1
    c.w(c.p+0x116,bytes([1,0]));c.input(held);c.checked(1)
    assert c.native_calls==(2 if held else 1)
    if not held:assert c.r64(c.state+0x58)==0 and c.checked(2)==0
    counts['sequences']+=1
 # Failures during unheld reload cannot reuse the last motion snapshot.
 for addr,value,fmt in [(c.g+0x5090,1<<18,'I'),(c.g+0x1a8,1<<31,'I'),
                        (c.p+0x544,2,'I'),(base+0x1265a28,base+0x31b9f0,'Q')]:
  c.reset();c.w(c.p+0x116,bytes([4,1]));c.w(base+0x113176c,b'\x0a')
  c.input(0);c.checked(1);assert c.native_calls==1
  c.w(addr,struct.pack('<'+fmt,value));c.input(0);c.checked(1)
  assert c.native_calls==1 and c.r64(c.state+0x58)==0
  counts['sequences']+=1
 # Invalid view skips both yaw seed and orbit clear; successful snapshot still exists.
 for view in [(0.,0.),(float('nan'),0.),(float('inf'),1.)]:
  c.reset();c.w(c.p+0x115,b'\0');c.w(base+0x113176c,b'\x0a');c.w(base+0x124ec48,u64(0))
  c.w(c.g+0x158,f32(view[0]));c.w(c.g+0x160,f32(view[1]));old=c.rf(c.p+0xb4);c.input(16)
  assert c.atan_calls==0 and c.rf(c.p+0xb4)==old and c.rf(base+0x1131c34)==.5
  counts['sequences']+=1
 # Actual pointer gateways preserve all FP and original digital-active w8 on fallback.
 for name,reg,ret in [('aim_pointer_legacy',UC_ARM64_REG_X20,0x33e0fc),('aim_pointer_alternate',UC_ARM64_REG_X21,0x33e7bc)]:
  for enabled in (False,True):
   c.reset();u=c.u;u.reg_write(reg,base+0xb25000);u.reg_write(UC_ARM64_REG_X19,c.p)
   u.reg_write(UC_ARM64_REG_W8,1);u.reg_write(UC_ARM64_REG_SP,c.top);u.reg_write(UC_ARM64_REG_LR,c.stop)
   qs=[]
   for j in range(32):v=((j+1)<<64)|(j+100);u.reg_write(UC_ARM64_REG_Q0+j,v);qs.append(v)
   if not enabled:c.w(c.state+0x58,u64(0))
   u.emu_start(base+ms[name],base+ret,count=1500)
   assert u.reg_read(UC_ARM64_REG_PC)==base+ret
   assert u.reg_read(reg)==(c.state+0x40 if enabled else base+0x124e9c8)
   assert u.reg_read(UC_ARM64_REG_W8)==(0 if enabled else 1)
   assert all(u.reg_read(UC_ARM64_REG_Q0+j)==v for j,v in enumerate(qs))
   counts['bridges']+=1
 # Actual movement bridge returns P and executes the same real native helper.
 c.reset();u=c.u;u.reg_write(UC_ARM64_REG_X19,c.p);u.reg_write(UC_ARM64_REG_SP,c.top);u.reg_write(UC_ARM64_REG_LR,c.stop)
 u.reg_write(UC_ARM64_REG_FPCR,0x1000000);u.reg_write(UC_ARM64_REG_FPSR,0x95)
 u.emu_start(base+ms['movement_hook'],c.stop,count=1500)
 assert u.reg_read(UC_ARM64_REG_X0)==c.p and u.reg_read(UC_ARM64_REG_SP)==c.top and c.native_calls==1
 assert u.reg_read(UC_ARM64_REG_FPCR)==0x1000000 and u.reg_read(UC_ARM64_REG_FPSR)==0x95
 counts['bridges']+=1
 details.append({'base':hex(base),'completed':True})

changed=[n for n in NAMES if (O/n).read_text()!=src[n]]
result={'counts':counts,'total':sum(counts.values()),'seconds':round(time.monotonic()-started,2),
        'code_sizes':{'main':len(main),'sdk':len(sdk),'subsdk':len(sub)},'source_hashes':source_hash,
        'source_changed_during_run':changed,'native_movement_stubbed':False,
        'atan2f_stubbed_with_hostile_ABI':True,'bases':details,
        'limits':['Collision/animation algorithms and hardware are not executed',
                  'Snapshot assumes one ordered game input producer; cross-thread camera restore is not proven']}
(O/'aim-dispatch-results.json').write_text(json.dumps(result,indent=2)+'\n')
assert not changed,('Root sources changed during test; rerun against final source',changed)
print(json.dumps(result,indent=2))
