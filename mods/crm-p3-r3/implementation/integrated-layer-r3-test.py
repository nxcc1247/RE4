"""Frozen four-module IPS -> actual layer hook -> native matrices/leg IK.

Only libm and the original floor query are stubbed. The latter is explicit
synthetic geometry; results do not certify actual room collision/visuals.
Never imports a builder or modifies a shared production source/package.
"""
from pathlib import Path
import sys, importlib.util, json, struct, math, hashlib
O=Path(__file__).parent; sys.path.insert(0,str(O))
sp=importlib.util.spec_from_file_location('ground',O/'ground-r3-native-test.py')
g=importlib.util.module_from_spec(sp);sp.loader.exec_module(g)
from unicorn.arm64_const import *
pack=g.pack
PKG=Path(r'D:\RE4\mods\crm-p3-r3')
manifest=json.loads((PKG/'manifest.json').read_text())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
frozen={str(PKG/'manifest.json'):sha(PKG/'manifest.json')}
PATCHES={}
for mod in manifest['modules']:
 p=PKG/mod['patch_file'];assert sha(p)==mod['patch_sha256'];frozen[str(p)]=sha(p)
 data=p.read_bytes();assert data[:5]==b'IPS32';off=5;records=[]
 while data[off:off+4]!=b'EEOF':
  address=int.from_bytes(data[off:off+4],'big')-0x100
  n=int.from_bytes(data[off+4:off+6],'big');off+=6
  if n:blob=data[off:off+n];off+=n
  else:n=int.from_bytes(data[off:off+2],'big');blob=data[off+2:off+3]*n;off+=3
  records.append((address,blob))
 assert off+4==len(data)
 PATCHES[mod['name']]=records

class Integrated(g.GroundFixture):
 def __init__(self,floor=lambda x,z:0,layer=True,bases=(0x4000000,0x5000000,0x6000000)):
  super().__init__(floor)
  self.sdk,self.sub,self.rtld=bases;self.entry_counts={};self.pipeline=False
  for base,size in ((self.sdk,0x600000),(self.sub,0x400000),(self.rtld,0x10000)):self.u.mem_map(base,size)
  for module,base in [('main',0),('sdk',self.sdk),('subsdk0',self.sub),('rtld',self.rtld)]:
   for addr,blob in PATCHES[module]:self.w(base+addr,blob)
  if not layer:self.w(0x2b8098,bytes.fromhex('e00313aa'))
  self.w(0xb2c7a8,pack('Q',self.sub+0x3418cc));self.w(0xb2c7e8,pack('Q',self.rtld+0x19a4))
  self.w(0x113b398,pack('Q',self.p));self.w(0x113176c,bytes([0x11]))
  self.w(0x124ec50,pack('Q',16));self.w(0x1265a28,pack('Q',0x31cc60))
  self.w(self.p+0x938,pack('Q',0x2060000));self.w(0x2060038,pack('Q',0x2061000))
  self.w(self.p+0x348,pack('f',100));self.w(self.p+0x3c0,bytes([1]))
  self.w(self.p+0x548,pack('Q',0x2041000));self.w(0x2041010,pack('Q',self.clip(0x11)));self.w(0x2041040,pack('Q',self.clip(0x13)))
  self.w(self.p+0x114,pack('I',0x10600))
  self.w(0xb2c7d8,pack('Q',self.p));self.w(0xb2c7f0,pack('2i',0,100))
  self.upper=[]
  for i,b in enumerate(self.skeleton):
   a=i
   while a!=255 and a!=17:a=self.skeleton[a]['parent']
   if a!=17:self.upper.append(i)
 def _extern(self,u,pc,size,data):
  if getattr(self,'pipeline',False) and pc==0x2b80a4:u.emu_stop();return
  if getattr(self,'pipeline',False) and pc==0x2b90f0:
   assert u.reg_read(UC_ARM64_REG_X0)==self.p and u.reg_read(UC_ARM64_REG_W1)==0,'native hook replay arguments'
  if hasattr(self,'rtld') and pc in (0x2b8098,0x2b90f0,0x2928b0,self.sub+0x3418cc,self.rtld+0x1a80):self.entry_counts[hex(pc)]=self.entry_counts.get(hex(pc),0)+1
  return super()._extern(u,pc,size,data)
 def pose_prepare(self,arc,frame,pos,yaw=0,p3c0=1):
  self.prepare(arc,frame,pos)
  self.w(self.p+0xb4,pack('f',yaw));self.w(self.p+0x3c0,bytes([p3c0]))
  co,si=math.cos(yaw),math.sin(yaw)
  self.w(self.p+0x18,pack('12f',co,0,si,pos[0],0,1,0,pos[1],-si,0,co,pos[2]))
 def pipeline_run(self,epoch):
  self.w(0xb2c7e0,pack('I',epoch));u=self.u
  regs={i:0xcafe000000000000+i for i in range(19,30)};regs[19]=self.p
  for i,v in regs.items():u.reg_write(globals()['UC_ARM64_REG_X'+str(i)],v)
  u.reg_write(UC_ARM64_REG_SP,self.top);u.reg_write(UC_ARM64_REG_LR,self.stop)
  self.pipeline=True;u.emu_start(0x2b8098,0x2b80a4,count=800000);self.pipeline=False
  assert u.reg_read(UC_ARM64_REG_PC)==0x2b80a4,hex(u.reg_read(UC_ARM64_REG_PC))
  assert u.reg_read(UC_ARM64_REG_SP)==self.top
  for i,v in regs.items():assert u.reg_read(globals()['UC_ARM64_REG_X'+str(i)])==v,('ABI',i)
  # These are the actual final native world matrices after late leg IK.
  matrices=[struct.unpack('<12f',self.r(self.bone(i)+0x18,48))for i in range(len(self.skeleton))]
  assert all(math.isfinite(v)for row in matrices for v in row)
  return dict(owner=self.val(0xb2c880,'Q'),phase=self.val(0xb2c898,'f'),alpha=self.val(0xb2c89c,'f'),matrices=matrices,contacts=self.contacts(),queries=len(self.floor_calls))

def compare_upper(a,b):
 for i in a.upper:
  assert a.r(a.bone(i),0x1f0)==b.r(b.bone(i),0x1f0),('upper body altered after IK',i)

def main():
 rows=[];geometries=[('flat',lambda x,z:0),('slope',lambda x,z:.25*z),('steps',lambda x,z:100 if z<0 else 0)]
 # Actual native aim, fire and reload clips, world directions and body yaw.
 for arc,phase in [(0x26,1),(0x29,2),(0x2d,4)]:
  for floorname,floor in geometries:
   for direction in range(8):
    yaw=.7 if direction%2 else -1.2;theta=direction*math.pi/4+yaw;dx,dz=30*math.sin(theta),30*math.cos(theta)
    a=Integrated(floor);b=Integrated(floor,False)
    for f in (a,b):f.w(f.p+0x114,pack('I',(phase<<16)|0x600))
    for n in range(1,7):
     pos=(dx*(n-1),0,dz*(n-1))
     for f in (a,b):f.pose_prepare(arc,2.5,pos,yaw)
     ra=a.pipeline_run(n);rb=b.pipeline_run(n);compare_upper(a,b)
     if n==1:
      assert ra['matrices']==rb['matrices'],'first epoch changes pose'
     else:assert ra['owner']==a.p and 0<ra['alpha']<=1
    assert ra['alpha']==1 and ra['queries']>0
    lowerdelta=max(abs(x-y)for i in range(17,26)for x,y in zip(ra['matrices'][i],rb['matrices'][i]))
    assert lowerdelta>.01,'leg world motion absent'
    rows.append(dict(arc=hex(arc),phase=phase,direction=direction,yaw=yaw,floor=floorname,alpha=ra['alpha'],cycle=ra['phase'],lower_world_delta=lowerdelta,contacts=ra['contacts']))
 gates=[]
 rejected=[('Ashley',lambda f:f.w(f.g+0x503c,bytes([1]))),('Ada',lambda f:f.w(f.g+0x503c,bytes([2]))),
  ('no_snapshot',lambda f:f.w(0xb2c7d8,pack('Q',0))),('no_rtld',lambda f:f.w(0xb2c7e8,pack('Q',0))),('no_subsdk',lambda f:f.w(0xb2c7a8,pack('Q',0))),
  ('raise',lambda f:f.w(f.p+0x116,bytes([0]))),('bad_state',lambda f:f.w(f.p+0x114,pack('I',0x100))),
  ('menu_flag',lambda f:f.w(f.g+0x5090,pack('I',0x20))),('not_owner',lambda f:f.w(0x113b398,pack('Q',0))),
  ('wrong_camera',lambda f:f.w(0x113176c,bytes([0x10]))),('no_collision',lambda f:f.w(f.p+0x352,pack('H',0))),
  ('no_weapon',lambda f:f.w(f.p+0x938,pack('Q',0))),('no_aim',lambda f:f.w(0x124ec50,pack('Q',0)))]
 for name,change in rejected:
  a=Integrated();b=Integrated(layer=False)
  for f in (a,b):f.pose_prepare(0x26,3,(0,0,30));change(f)
  ra=a.pipeline_run(1);rb=b.pipeline_run(1)
  assert ra['owner']==0 and ra['matrices']==rb['matrices'],('rejection',name)
  gates.append(name)
 # Native reload remains eligible when aim is released; camera A remains eligible.
 for name,state,held,cam in [('released_reload',0x40600,0,0x11),('camera_A_ready',0x10600,16,0xa),('ready_sub4',0x4010600,16,0x11)]:
  a=Integrated()
  for n in (1,2):
   a.pose_prepare(0x2d if state==0x40600 else 0x26,2,(0,0,(n-1)*30));a.w(a.p+0x114,pack('I',state));a.w(0x124ec50,pack('Q',held));a.w(0x113176c,bytes([cam]));r=a.pipeline_run(n)
  assert r['owner']==a.p and r['alpha']==.25,(name,r)
  gates.append(name)
 # Duplicate, missing epoch, centered stick while root changes, and module ASLR.
 boundaries=[]
 for bases in [(0x4000000,0x5000000,0x6000000),(0x7000000,0x8000000,0x9000000)]:
  a=Integrated(bases=bases)
  for n in range(1,6):a.pose_prepare(0x26,2,(0,0,(n-1)*30));r=a.pipeline_run(n)
  assert r['alpha']==1;cycle=r['phase']
  a.pose_prepare(0x26,2,(0,0,120));r=a.pipeline_run(5);assert r['phase']==cycle and r['alpha']==1
  a.w(0xb2c7f0,pack('2i',0,0))
  for n in range(6,10):a.pose_prepare(0x26,2,(0,0,(n-1)*30));r=a.pipeline_run(n);assert r['phase']==cycle
  assert r['owner']==a.p and r['alpha']==0
  a.w(0xb2c7f0,pack('2i',0,100));a.pose_prepare(0x26,2,(0,0,330));r=a.pipeline_run(12);assert r['alpha']==0
  a.pose_prepare(0x26,2,(0,0,360));r=a.pipeline_run(13);assert r['alpha']==.25
  boundaries.append(dict(bases=list(map(hex,bases)),passed=True))
 assert all(sha(Path(p))==v for p,v in frozen.items()),'production package mutated during test'
 out=dict(passed=True,trajectory_cases=len(rows),gates=gates,epoch_and_intent=boundaries,production_sha256=frozen,
  test_sha256=sha(Path(__file__)),fixture_sha256=sha(O/'anim-r3-native-fixture.py'),
  scope=['Frozen four-module IPS bytes, actual main hook 2B8098 -> main bridge -> subsdk role3 -> rtld layer -> original 2B90F0/world matrices/2928B0 leg IK',
   'All non-pelvis-descendant bones remain byte-identical after native IK relative to original layer-disabled path, with the same heel helper installed',
   'Original PL00 skeleton/WEP04 motion resources and original native decoding, matrices and IK; synthetic floor query and libm only'],
  limits=['No actual room/collision mesh or hardware visual proof','Primary-context PL00/WEP04 motion fixture; secondary upper-body blend and other weapon/costume resources are not exercised','Main ASLR is zero; sub/SDK/rtld alternate bases are exercised'],rows=rows)
 (O/'integrated-layer-r3-results.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
 print(json.dumps({k:v for k,v in out.items()if k!='rows'},indent=2))

if __name__=='__main__':main()
