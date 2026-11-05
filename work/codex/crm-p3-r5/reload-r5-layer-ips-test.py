"""Actual four IPS dispatcher->RTLD layer and original reload/locomotion FCV."""
from pathlib import Path
import importlib.util,hashlib,json,math,struct,sys
O=Path(__file__).resolve().parent;R3=O.parent/'crm-p3-r3';sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
s=importlib.util.spec_from_file_location('r4release',O/'release-r5-loader.py');rel=importlib.util.module_from_spec(s);s.loader.exec_module(rel)
rel.meta['script_sha256']=rel.sha(Path(__file__).read_bytes())
s=importlib.util.spec_from_file_location('nativeFCV',R3/'anim-r3-native-fixture.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
pack=m.pack;UC=m
class F(m.Fixture):
 def __init__(self,arc=0x2a):
  super().__init__();self.state=0xb2c880;self.sb=0x4000000;self.ub=0x8000000;self.rb=0xc000000
  for off,data in rel.patches['main']:self.w(off,data)
  for name,base in [('sdk',self.sb),('subsdk0',self.ub),('rtld',self.rb)]:
   self.u.mem_map(base,(len(rel.patched[name])+4095)&~4095);self.w(base,rel.patched[name])
  for addr,val in [(0x113b398,self.p),(0x1265a28,0x31cc60),(0xb2c7a0,self.sb+rel.origins['sdk']),(0xb2c7a8,self.ub+rel.symbols['subsdk0']['aim_dispatch']),(0xb2c7e8,self.rb+rel.origins['rtld']+4),(self.p+0x938,0x2040200),(0x2040238,0x2041200),(self.p+0x548,0x2040000),(0x2040010,self.clip(0x11)),(0x2040030,self.clip(0x15)),(0x2040040,self.clip(0x13))]:self.w(addr,pack('Q',val))
  self.w(0x113176c,b'\x0a');self.w(self.p+0x114,b'\x00\x06\x04\x01');self.w(self.p+0x352,pack('H',0x300));self.w(self.p+0x348,pack('f',100))
  self.init(arc)
 def dispatch_layer(self,gate):
  self.w(0xb2c7d8,pack('Q',self.p if gate&1 else 0));self.w(0xb2c7f0,pack('2i',1 if gate&2 else 0,0));self.w(0x124ec50,pack('Q',64 if gate&4 else 0))
  self.call(self.ub+rel.symbols['subsdk0']['aim_dispatch'],3,0,self.p)
original=(R3/'anim-r3-asm-test.py').read_text();a=original.index('def native_pose');b=original.index('\nrows=[]',a)
defs=original[a:b].replace('f.call(CODE,f.p,0,f.state,gate)','f.dispatch_layer(gate)')
env={'UC':m,'pack':pack,'struct':struct};exec(compile(defs,str(O/'reload-r4-layer-ips-fixture.py'),'exec'),env)
native=env['native_pose'];layer=env['layer'];rows=[];frames=0
for arc in (0x28,0x2a,0x2f):
 for yaw in (0.,.7):
  for theta in (0.,.37,1.4,2.8):
   for speed,dt in ((58,.5),(58,1.),(140,1.),(140,3.)):
    f=F(arc);f.w(f.p+0xb4,pack('f',yaw));native(f);layer(f,1,(0,0),7 if speed==140 else 3);frames+=1
    selected=[]
    def observe(u,pc,size,data):
     if pc==0x2b7080 and u.reg_read(m.UC_ARM64_REG_X0)!=f.p:selected.append(u.reg_read(m.UC_ARM64_REG_X2))
    f.u.hook_add(m.UC_HOOK_CODE,observe,begin=0x2b7080,end=0x2b7080)
    dx,dz=speed*dt*math.sin(theta+yaw),speed*dt*math.cos(theta+yaw)
    for ep in range(2,6):native(f);r=layer(f,ep,((ep-1)*dx,(ep-1)*dz),7 if speed==140 else 3);frames+=1
    assert r['owner']==f.p and r['alpha']==1
    chosen=0x13 if r['back'] else 0x15 if speed==140 else 0x11
    assert selected and all(p==f.clip(chosen)for p in selected)
    stride=math.hypot(f.val(f.state+0xb4,'f'),f.val(f.state+0xbc,'f'));assert abs(r['phase']-(4*math.hypot(dx,dz)/stride)%1)<3e-6
    phase=r['phase'];native(f);dupe=layer(f,5,(4*dx,4*dz),7 if speed==140 else 3);frames+=1;assert dupe['phase']==phase
    for ep in range(6,10):native(f);r=layer(f,ep,(4*dx,4*dz),5 if speed==140 else 1);frames+=1
    assert r['alpha']==0 and r['phase']==phase
    rows.append([arc,yaw,theta,speed,dt,chosen])
rel.assert_unchanged()
out={'status':'PASS','actual_package':rel.meta,'cases':len(rows),'native_frames':frames,
 'scope':['Actual SUB dispatcher->RTLD layer with four complete IPS images','Original Switch reload/locomotion FCV,3 clips,4 travel angles,2 bodyyaws,58/140 speeds includingdt3','All upperbone/P/cache/ABI/FP checks reused from frozenR3','RUN+30/back+40 chosen by actual dispatcher, realstride-scaled phase, duplicate epoch, center fade'],
 'limits':['PL00/WEP04 asset fixture; no rendered floor/world collision','Fixture modulecache pointers populated as already validated runtime identities; resolver tested separately']}
(O/'reload-r5-layer-ips-results.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
