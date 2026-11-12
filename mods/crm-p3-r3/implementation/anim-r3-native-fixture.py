"""Original Switch motion decoder fixture using selectively extracted original assets.

Addresses are flat main (ASLR 0) for this independent native-function experiment.
No patch/package files or device interfaces are touched. Libm is the only default stub.
"""
from pathlib import Path
import sys,struct,json,math,hashlib
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from unicorn import *
from unicorn.arm64_const import *
O=Path(__file__).parent; AS=O/'animation-assets'
def pack(f,*v):return struct.pack('<'+f,*v)
def fs(v):return struct.unpack('<f',pack('I',v&0xffffffff))[0]
def bits(v):return struct.unpack('<I',pack('f',v))[0]
class Fixture:
 def __init__(self):
  self.u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);self.u.mem_map(0,0x2000000)
  self.u.mem_write(0,Path(r'D:\RE4\game\main_102_flat.bin').read_bytes())
  self.u.mem_map(0x2000000,0x200000);self.p=0x2000000;self.bones=0x2010000;self.g=0x2020000
  self.arc=0x2100000;self.top=0x21f0000;self.stop=0x21ff000;self.alt=0x2030000
  self.w(self.arc,(AS/'anim-r3-wep04.udas').read_bytes()[0x420:])
  self.entries=json.loads((AS/'anim-r3-wep04-entries.json').read_text())
  self.skeleton=json.loads((AS/'anim-r3-pl00-skeleton.json').read_text())
  self.w(self.p+9,bytes([0x20]));self.w(self.p+0x108,pack('Q',self.bones));self.w(self.p+0x11a,bytes([len(self.skeleton)]))
  self.w(0xb1ae08,pack('Q',self.g));self.w(self.g+0xa4,pack('f',1))
  self.mat(self.p+0x18);self.mat(self.p+0x48);self.w(self.p+0xbc,pack('3f',1,1,1));self.w(self.p+0xc8,pack('3f',1,1,1))
  worlds=[]
  for i,b in enumerate(self.skeleton):
   a=self.bone(i);parent=b['parent'];pos=b['pos'];world=pos if parent==255 else [x+y for x,y in zip(pos,worlds[parent])];worlds.append(world)
   self.w(a+0x78,pack('Q',self.p if parent==255 else self.bone(parent)))
   self.w(a+0x108,pack('Q',self.bone(i+1) if i+1<len(self.skeleton) else 0))
   self.w(a+0xa4,pack('3f',*pos));self.w(a+0xbc,pack('3f',1,1,1));self.w(a+0xc8,pack('3f',1,1,1))
   # +110 is lt_inv_mat, the inverse bind-world transform (native IKInit).
   # Rest rotations are identity, so its translation is the negative world position.
   self.mat(a+0x18,world);self.mat(a+0x48,pos);self.mat(a+0xd4,pos);self.mat(a+0x110,[-v for v in world])
   self.w(a+0x80,pack('3f',*world));self.w(a+0x8c,pack('3f',*world));self.w(a+0x98,pack('3f',*world))
  self.libm_calls={};self.calls=[];self.u.hook_add(UC_HOOK_CODE,self._extern)
  self.u.hook_add(UC_HOOK_MEM_INVALID,self._fault)
 def w(self,a,b):self.u.mem_write(a,b)
 def r(self,a,n):return bytes(self.u.mem_read(a,n))
 def val(self,a,fmt='I'):return struct.unpack('<'+fmt,self.r(a,struct.calcsize('<'+fmt)))[0]
 def bone(self,i):return self.bones+i*0x1f0
 def mat(self,a,pos=(0,0,0)):self.w(a,pack('12f',1,0,0,pos[0],0,1,0,pos[1],0,0,1,pos[2]))
 def _fault(self,u,access,addr,size,value,data):
  raise AssertionError(('unmapped',hex(u.reg_read(UC_ARM64_REG_PC)),access,hex(addr),size))
 def _extern(self,u,pc,size,data):
  if pc==self.stop:u.emu_stop();return
  fn={0x654050:math.cos,0x654060:math.sin,0x654090:math.atan2,0x654290:math.asin,0x654080:math.sqrt}.get(pc)
  if fn:
   x=fs(u.reg_read(UC_ARM64_REG_S0));y=fs(u.reg_read(UC_ARM64_REG_S1));v=fn(x,y) if fn==math.atan2 else fn(x)
   self.libm_calls[hex(pc)]=self.libm_calls.get(hex(pc),0)+1;u.reg_write(UC_ARM64_REG_S0,bits(v));u.reg_write(UC_ARM64_REG_PC,u.reg_read(UC_ARM64_REG_LR))
  elif 0x653000<=pc<0x655850:raise AssertionError(('unstubbed import',hex(pc)))
 def call(self,pc,*args,s0=0,limit=500000):
  u=self.u
  for i,v in enumerate(args):u.reg_write(UC_ARM64_REG_X0+i,v)
  u.reg_write(UC_ARM64_REG_SP,self.top);u.reg_write(UC_ARM64_REG_LR,self.stop);u.reg_write(UC_ARM64_REG_S0,bits(s0))
  u.emu_start(pc,self.stop,count=limit);assert u.reg_read(UC_ARM64_REG_PC)==self.stop,('limit',hex(u.reg_read(UC_ARM64_REG_PC)))
  self.calls.append(hex(pc));return u.reg_read(UC_ARM64_REG_X0)
 def clip(self,arc):return self.arc+self.entries[arc-4]['offset']
 def init(self,arc=0x26,ctx=None):
  ctx=self.p+0x228 if ctx is None else ctx
  self.call(0x2b7080,self.p,ctx,self.clip(arc),0,0,4,0,s0=0)
  return ctx
 def sample(self,ctx=None,frame=0):
  ctx=self.p+0x228 if ctx is None else ctx
  self.w(ctx+0x54,pack('H',0x8004));self.w(ctx+0xd4,pack('f',frame));self.call(0x2b8700,self.p,ctx)
 def pose(self):return [dict(id=i,pos=struct.unpack('<3f',self.r(self.bone(i)+0xa4,12)),rot=struct.unpack('<3f',self.r(self.bone(i)+0xb0,12)),flags=hex(self.val(self.bone(i)+0x1d8))) for i in range(len(self.skeleton))]
if __name__=='__main__':
 f=Fixture();f.init();f.sample(frame=10)
 print(json.dumps({'calls':f.calls,'libm':f.libm_calls,'legs':f.pose()[17:26]},indent=2))
