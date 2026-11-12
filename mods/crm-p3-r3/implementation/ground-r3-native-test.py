"""Original Switch bones/FCV/IK against explicit synthetic floor geometry.

The SAT query is a controlled geometry stub, not evidence about a shipped room.
All motion decode, bone matrices, IK and post-collision resync are original code.
"""
from pathlib import Path
import importlib.util, json, math, struct
O=Path(__file__).parent
spec=importlib.util.spec_from_file_location('anim_fixture',O/'anim-r3-native-fixture.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
from unicorn.arm64_const import *
pack,fs,bits=mod.pack,mod.fs,mod.bits

class GroundFixture(mod.Fixture):
 def __init__(self, floor=lambda x,z:0, heel_support=False):
  self.floor=floor;self.floor_calls=[];self.heel_support=heel_support
  super().__init__()
  self.w(self.p+0x352,pack('H',0x300))
  self.w(0xb25dd8,pack('Q',0x2040000))
 def _extern(self,u,pc,size,data):
  if pc==0x6542a0:
   u.reg_write(UC_ARM64_REG_S0,bits(math.acos(max(-1,min(1,fs(u.reg_read(UC_ARM64_REG_S0)))))))
   u.reg_write(UC_ARM64_REG_PC,u.reg_read(UC_ARM64_REG_LR));return
  if pc==0x82b0:
   ptr=u.reg_read(UC_ARM64_REG_X1);xyz=struct.unpack('<3f',self.r(ptr,12))
   up=fs(u.reg_read(UC_ARM64_REG_S0));down=fs(u.reg_read(UC_ARM64_REG_S1));v=self.floor(xyz[0],xyz[2])
   self.floor_calls.append(dict(point=xyz,up=up,down=down,floor=v))
   if not xyz[1]-down<=v<=xyz[1]+up:v=-100000.0
   if self.heel_support and v!=-100000.0 and u.reg_read(UC_ARM64_REG_LR)==0x292a6c:
    eff=u.reg_read(UC_ARM64_REG_X26);toe=self.val(eff+0x108,'Q')
    a=struct.unpack('<12f',self.r(self.p+0x18,48));b=struct.unpack('<12f',self.r(eff+0x48,48))
    length=-2*self.val(toe+0xac,'f')
    d=[length*sum(a[i*4+k]*b[k*4+2]for k in range(3))for i in range(3)]
    hp=[p+q for p,q in zip(xyz,d)];hf=self.floor(hp[0],hp[2])
    if hp[1]-down<=hf<=hp[1]+up:v=max(v,min(v+150,hf-d[1]))
   u.reg_write(UC_ARM64_REG_S0,bits(v));u.reg_write(UC_ARM64_REG_PC,u.reg_read(UC_ARM64_REG_LR));return
  return super()._extern(u,pc,size,data)
 def prepare(self,arc=0xb,frame=0,pos=(0,0,0)):
  self.init(arc);self.sample(frame=frame)
  self.w(self.p+0xa4,pack('3f',*pos));self.mat(self.p+0x18,pos)
  self.call(0x2b4d10,self.p);self.call(0x2b4d70,self.p)
 def ik(self):
  self.call(0x2928b0,self.p,3);self.call(0x2b4d70,self.p)
 def feet(self):
  out=[]
  for i in (20,21,24,25):
   v=struct.unpack('<3f',self.r(self.bone(i)+0x80,12))
   out.append(dict(id=i,world=v,floor=self.floor(v[0],v[2]),clearance=v[1]-self.floor(v[0],v[2])))
  return out
 def contacts(self):
  out=[]
  for i in (20,24):
   a=struct.unpack('<12f',self.r(self.bone(i)+0x18,48))
   p=list(struct.unpack('<3f',self.r(self.bone(i+1)+0xa4,12)))
   for end in ('toe','heel'):
    v=[sum(a[j*4+k]*p[k]for k in range(3))+a[j*4+3]for j in range(3)]
    out.append(dict(id=i,end=end,world=v,clearance=v[1]-self.floor(v[0],v[2])))
    p[2]=-p[2]
  return out

if __name__=='__main__':
 rows=[]
 for arc in (0xb,0x11,0x13,0x15,0x26):
  for slope in (0,.25,-.25,.5):
   f=GroundFixture(lambda x,z,s=slope:s*z);f.prepare(arc=arc,frame=5);initial=f.feet();f.ik();before=f.feet()
   # Match the original pre/post-collision sync: update root and translate posed bones.
   f.w(f.p+0xa4,pack('3f',0,-80,100));f.call(0x2b6db0,f.p);translated=f.feet();f.ik();after=f.feet();f.ik();again=f.feet()
   rows.append(dict(arc=hex(arc),slope=slope,initial=initial,before=before,translated=translated,after=after,again=again,queries=f.floor_calls))
 (O/'ground-r3-native-observations.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
 print(json.dumps([dict(arc=r['arc'],slope=r['slope'],before=[round(v['clearance'],2)for v in r['before']],translated=[round(v['clearance'],2)for v in r['translated']],after=[round(v['clearance'],2)for v in r['after']],repeat_error=max(abs(a['clearance']-b['clearance'])for a,b in zip(r['after'],r['again'])))for r in rows],indent=2))
