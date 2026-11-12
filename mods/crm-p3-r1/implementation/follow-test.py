"""Execute follow helper and original inverse/transform/collision-ray producer.
No game matrix/vector helper is stubbed. Only sinf/cosf imports in 18990 are
Python stubs; stop at the FIRST native 10940 scene-query entry. This validates
the collision inputs, not an actual room's walls/intersection response.
"""
from pathlib import Path
import hashlib,json,math,random,struct,sys
sys.path[:0]=[r'D:\RE4\work\codex\pydeps',r'D:\RE4\work\codex\crm-p3']
from asm_util import assemble
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE
from unicorn.arm64_const import *
O=Path(__file__).resolve().parent
raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
assert hashlib.sha256(raw).hexdigest()=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
code,syms=assemble([(O/'follow-subsdk.S').read_text()],0)
assert len(code)<=360,len(code)
def fbytes(*a):return struct.pack('<'+'f'*len(a),*a)
def f32(x):return struct.unpack('<f',fbytes(x))[0]
def bits(x):return struct.unpack('<I',fbytes(x))[0]
def floats(b):return struct.unpack('<'+'f'*(len(b)//4),b)
def close(a,b,tol=.01):assert max(abs(x-y) for x,y in zip(a,b))<tol,(a,b)
points=(200.,1400.,-2800.,0.,800.,0.,0.,900.,0.,0.,45.)

class Model:
 def __init__(self,base):
  self.b=base;self.entry=base+0x1400000;self.data=base+0x1500000
  self.mat=self.data;self.pts=self.data+0x100;self.state=self.data+0x200
  self.out=self.data+0x300;self.top=base+0x1610000;self.stop=base+0x1700000
  self.u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);u=self.u
  for a,n in [(base,0x1250000),(self.entry,0x1000),(self.data,0x1000),
              (self.top-0x10000,0x10000),(self.stop,0x1000)]:u.mem_map(a,n)
  u.mem_write(base,raw);u.mem_write(self.entry,code)
  u.mem_write(base+0xb25e48,struct.pack('<Q',self.out+0x100))
  u.mem_write(self.out+0x100,fbytes(100.))
  self.inverse_calls=0;self.transform_calls=0;self.ray=None
  u.hook_add(UC_HOOK_CODE,self.hook)
 def hook(self,u,pc,size,data):
  if pc==self.b+0x2797a0:self.inverse_calls+=1
  if pc==self.b+0x279a30:self.transform_calls+=1
  if pc in (self.b+0x654050,self.b+0x654060):
   x=struct.unpack('<f',struct.pack('<I',u.reg_read(UC_ARM64_REG_S0)))[0]
   y=math.cos(x) if pc==self.b+0x654050 else math.sin(x)
   u.reg_write(UC_ARM64_REG_S0,bits(y));u.reg_write(UC_ARM64_REG_PC,u.reg_read(UC_ARM64_REG_LR))
  if pc==self.b+0x10940:
   self.ray=tuple(struct.unpack('<f',struct.pack('<I',u.reg_read(UC_ARM64_REG_S0+i)))[0] for i in range(6))
   u.emu_stop()
 def prepare(self,r,a):
  for i in range(3):self.u.mem_write(self.mat+i*16,fbytes(*r[i],a[i]))
  self.u.mem_write(self.pts,fbytes(*points))
 def regs(self):
  u=self.u
  for i in range(18,30):u.reg_write(globals()['UC_ARM64_REG_X'+str(i)],0x1a00223344550000+i)
  for i in range(8,16):u.reg_write(UC_ARM64_REG_Q0+i,(0x1234556700000000+i)<<64|i)
  u.reg_write(UC_ARM64_REG_SP,self.top);u.reg_write(UC_ARM64_REG_LR,self.stop)
  u.reg_write(UC_ARM64_REG_FPCR,0)
 def call(self,dt=1.,player=11,scene=0,reset=0):
  u=self.u;self.regs()
  for i,v in enumerate((self.mat,self.pts,self.state,self.b+0x2797a0,player,scene,reset)):
   u.reg_write(UC_ARM64_REG_X0+i,v)
  u.reg_write(UC_ARM64_REG_S0,bits(dt))
  u.emu_start(self.entry,self.stop,count=10000)
  assert u.reg_read(UC_ARM64_REG_PC)==self.stop
  assert u.reg_read(UC_ARM64_REG_SP)==self.top
  for i in range(18,30):assert u.reg_read(globals()['UC_ARM64_REG_X'+str(i)])==0x1a00223344550000+i,i
  for i in range(8,16):assert u.reg_read(UC_ARM64_REG_Q0+i)==(0x1234556700000000+i)<<64|i
  assert u.reg_read(UC_ARM64_REG_FPCR)==0
  assert floats(u.mem_read(self.pts+12,12))==points[3:6]
  assert floats(u.mem_read(self.pts+36,8))==points[9:11]
  return floats(u.mem_read(self.pts,36))
 def world(self,offset):
  u=self.u;self.regs()
  for i,v in enumerate((self.mat,self.pts+offset,self.out)):
   u.reg_write(UC_ARM64_REG_X0+i,v)
  u.emu_start(self.b+0x279a30,self.stop,count=1000)
  return floats(u.mem_read(self.out,12))
 def first_ray(self):
  u=self.u;self.regs();self.ray=None
  for i,v in enumerate((0,self.mat,self.pts,self.out)):
   u.reg_write(UC_ARM64_REG_X0+i,v)
  u.emu_start(self.b+0x18990,self.stop,count=10000)
  assert self.ray is not None,hex(u.reg_read(UC_ARM64_REG_PC))
  return self.ray
 def valid(self):return struct.unpack('<I',self.u.mem_read(self.state+12,4))[0]

rng=random.Random(7814);cases=0;ray_cases=0;max_error=0.;series=0
matrices=[[[1.,0.,0.],[0.,1.,0.],[0.,0.,1.]],
          [[1.2,.2,.1],[.05,.8,.1],[.1,-.2,1.4]],
          [[-1.,0.,0.],[0.,2.,0.],[0.,0.,.5]]]
for k in range(13):
 yaw=k*.47;pitch=(k-6)*.065;c=math.cos(yaw);s=math.sin(yaw);cp=math.cos(pitch);sp=math.sin(pitch)
 matrices.append([[c,s*sp,s*cp],[0,cp,-sp],[-s,c*sp,c*cp]])

for base in [0x10000000,0x130000000]:
 m=Model(base)
 for r in matrices:
  m.u.mem_write(m.state,b'\0'*64);filtered=None;prev=None;series+=1
  for frame in range(90):
   a=(frame*55.,120.+4*math.sin(frame*.2),800.*math.sin(frame*.15))
   dt=[.25,.5,1.,2.,3.][frame%5];m.prepare(r,a)
   matrix_before=bytes(m.u.mem_read(m.mat,48))
   oldworld=[m.world(p) for p in (0,12,24)]
   if filtered is None:filtered=[a[0],a[2]];lag=[0.,0.]
   else:
    keep=3/(3+dt);lag=[max(-192.,min(192.,(filtered[i]-a[2*i])*keep)) for i in range(2)]
    filtered=[a[2*i]+lag[i] for i in range(2)]
   m.call(dt);cases+=1
   assert bytes(m.u.mem_read(m.mat,48))==matrix_before
   newworld=[m.world(p) for p in (0,12,24)]
   for i in (0,2):
    actual=[newworld[i][j]-oldworld[i][j] for j in range(3)]
    expected=(lag[0],0.,lag[1]);close(actual,expected,.004)
    max_error=max(max_error,max(abs(actual[j]-expected[j]) for j in range(3)))
   close(newworld[1],oldworld[1],1e-6)
   close([newworld[2][i]-newworld[0][i] for i in range(3)],
         [oldworld[2][i]-oldworld[0][i] for i in range(3)],.003)
   if frame in [1,25,89]:
    ray=m.first_ray();close(ray[:3],oldworld[1],.003);close(ray[3:],newworld[0],.003);ray_cases+=1
  # Every reset trigger must leave the new frame's local offsets byte-identical.
  for kind in ['player','scene','force','valid','dt0','dtneg','dtbig','dtnan','dtinf','dtneginf','jumpX','jumpY','jumpZ']:
   m.u.mem_write(m.state,b'\0'*64);m.prepare(r,(0,100,0));m.call()
   m.prepare(r,(100,100,100));m.call()
   a=[150.,100.,150.];kw={}
   if kind=='player':kw['player']=12
   if kind=='scene':kw['scene']=1
   if kind=='force':kw['reset']=1
   if kind=='valid':m.u.mem_write(m.state+12,b'\0'*4)
   if kind.startswith('dt'):kw['dt']={'dt0':0.,'dtneg':-1.,'dtbig':3.001,'dtnan':float('nan'),'dtinf':float('inf'),'dtneginf':-float('inf')}[kind]
   if kind.startswith('jump'):a[{'jumpX':0,'jumpY':1,'jumpZ':2}[kind]]+=1025.
   m.prepare(r,a);before=bytes(m.u.mem_read(m.pts,44));m.call(**kw)
   assert bytes(m.u.mem_read(m.pts,44))==before,kind
   close(floats(m.u.mem_read(m.state+32,8)),(a[0],a[2]),.001)
   cases+=1
  for axis in range(3):
   for bad in [float('nan'),float('inf'),-float('inf')]:
    a=[0.,100.,0.];a[axis]=bad;m.prepare(r,a)
    before=bytes(m.u.mem_read(m.pts,44));m.call(reset=1)
    assert not m.valid() and bytes(m.u.mem_read(m.pts,44))==before
    cases+=1
 # Singular full inverse is executed, then rejected without point mutation.
 m.u.mem_write(m.state,b'\0'*64)
 singular=[[1.,0.,0.],[0.,0.,0.],[0.,0.,1.]]
 m.prepare(singular,(0,0,0));m.call();m.prepare(singular,(100,0,50))
 before=bytes(m.u.mem_read(m.pts,44));n=m.inverse_calls;m.call()
 assert m.inverse_calls==n+1 and not m.valid() and bytes(m.u.mem_read(m.pts,44))==before
 cases+=1

out={'helper_bytes':len(code),'helper_sha256':hashlib.sha256(code).hexdigest(),
     'cases_passed':cases,'continuous_series':series,'frames_per_series':90,
     'native_collision_first_ray_cases':ray_cases,'native_inverse_stubbed':False,
     'native_transform_stubbed':False,'native_collision_geometry_helpers_stubbed':False,
     'external_math_stubs':['sinf','cosf'],'max_world_offset_error':max_error,
     'limits':['Stops at first 10940 query; no room geometry or hit response executed',
               'Caller must provide finite base rotation and clear valid during rejected gates',
               'scene tag zero until a real stable scene identity is proven; relies also on QFPS init and large raw jumps',
               'No hardware visual/feel claim']}
(O/'follow-results.json').write_text(json.dumps(out,indent=2)+'\n')
(O/'follow-subsdk.bin').write_bytes(code)
print(json.dumps(out,indent=2))
