"""Native projection + transient OT + original untextured renderer callback.
No device and no shared source/package writes. Explicit GPU command inspection,
not a claim that an actual GPU rendered the patch.
"""
from pathlib import Path
import sys,json,struct,math,hashlib
O=Path(__file__).parent;sys.path.insert(0,str(O));sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from asm_util import assemble
from unicorn import *
from unicorn.arm64_const import *
raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
pack=lambda f,*v:struct.pack('<'+f,*v)
bits=lambda f:struct.unpack('<I',pack('f',f))[0]
flt=lambda b:struct.unpack('<f',pack('I',b&0xffffffff))[0]
CODE=0x2300000
GATE=0x2370000
code,sym=assemble([(O/'reticle-r4-main.S').read_text()],CODE,{'crm_gate':GATE})
gatecode,gatesym=assemble([(O/'reload-r4-gate-candidate.S').read_text()],GATE)
subcode,subsym=assemble([(O/'reload-r4-aim-candidate.S').read_text(),(O/'reload-r4-movement-speed-candidate.S').read_text()],0x3418c8,{'layer_rtld_delta':0})
ACTUAL='--actual' in sys.argv
artifact_binding={};patched_modules={}
def result_path(stem):return O/(stem+('-actual' if ACTUAL else '')+'-results.json')
if ACTUAL:
 sys.path.insert(0,r'D:\RE4\tools')
 from ips_patch import parse_ips
 package=Path(r'D:\RE4\mods\crm-p3-r4');manifest_bytes=(package/'manifest.json').read_bytes();manifest=json.loads(manifest_bytes)
 sh=lambda b:hashlib.sha256(b).hexdigest()
 island_bytes=(O/'r4-islands.json').read_bytes();islands=json.loads(island_bytes)
 assert sh(island_bytes)==manifest['r4_islands']['map_sha256']
 assert islands['source_files']['reticle-r4-main.S']==sh((O/'reticle-r4-main.S').read_bytes())
 sym.update(islands['symbols'])
 originals={'main':Path(r'D:\RE4\game\main_102_flat.bin'),'sdk':O.parent/'crm-p3/gyro-sdk-flat.bin','subsdk0':O.parent/'crm-p3/gyro-subsdk0-flat.bin','rtld':O/'rtld-r3-flat.bin'}
 artifact_binding={'manifest_sha256':sh(manifest_bytes),'islands_sha256':sh(island_bytes),'modules':{}}
 for mod in manifest['modules']:
  n=mod['name'];original=originals[n].read_bytes();patch=(package/mod['patch_file']).read_bytes()
  assert sh(original)==mod['source_flat_sha256'] and sh(patch)==mod['patch_sha256'],n
  version,records=parse_ips(patch);assert version=='IPS32';out=bytearray(original)
  for off,payload in records:
   off-=0x100;assert 0<=off<=len(out)-len(payload);out[off:off+len(payload)]=payload
  patched_modules[n]=bytes(out)
  artifact_binding['modules'][n]={'patch_sha256':sh(patch),'original_flat_sha256':sh(original),'patched_flat_sha256':sh(out),'records':len(records)}
 artifact_binding['source_hashes']=islands['source_files']
def branch(a,b):return pack('I',0x14000000|(((b-a)//4)&0x3ffffff))
rels=json.loads((O.parent/'crm-p3/gyro-main-relocations.json').read_text())
names={r['destination']:r['symbol']for r in rels if r['type']==1026}
def plt_name(pc):
 w0,w1=struct.unpack_from('<II',raw,pc);imm=(((w0>>5)&0x7ffff)<<2)|((w0>>29)&3)
 if imm&0x100000:imm-=0x200000
 got=(pc&~4095)+(imm<<12)+(((w1>>10)&4095)*8)
 return names[got]
LIBM={0x654050:('cosf',math.cos),0x654060:('sinf',math.sin),0x654090:('atan2f',math.atan2),0x654300:('tanf',math.tan)}
for pc,(n,fn) in LIBM.items():assert plt_name(pc)==n,(hex(pc),plt_name(pc),n)
assert plt_name(0x653c90)=='memcpy'

class Fixture:
 def __init__(self):
  self.u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);self.u.mem_map(0,0x2000000);self.u.mem_write(0,raw);self.u.mem_map(0x2000000,0x1000000)
  self.u.mem_map(0x5000000,0x800000)
  if ACTUAL:
   self.u.mem_map(0x4000000,0xc00000);self.u.mem_map(0x6000000,0x20000)
   for n,base in {'main':0,'sdk':0x4000000,'subsdk0':0x5000000,'rtld':0x6000000}.items():self.w(base,patched_modules[n])
  else:
   self.w(0x655850,(O/'integrated-main.bin').read_bytes());self.w(0x53418c8,subcode);self.w(GATE,gatecode)
   self.w(CODE,code);self.w(0x2e89f0,branch(0x2e89f0,sym['reticle_publish']))
  self.g=0x2000000;self.p=0x2010000;self.weapon=0x2020000;self.ctrl=0x2030000;self.out=0x2040000;self.bone=0x2050000
  self.prim=0x2100000;self.ot=0x2120000;self.gpu=0x2400000;self.gx=0x2b00000;self.stop=0x2ffe000;self.stack=0x2ff0000
  self.w(0xb1ae08,pack('Q',self.g));self.w(0x113b398,pack('Q',self.p));self.w(self.p+0x938,pack('Q',self.ctrl));self.w(self.ctrl+0x38,pack('Q',self.weapon))
  self.w(0xb2c7a8,pack('Q',0x53418cc));self.w(0xb2c7d8,pack('Q',self.p));self.w(0xb2c7e0,pack('I',7))
  self.w(0x113176c,bytes([0x11]));self.w(self.p+0x114,pack('I',0x10600));self.w(self.p+0x348,pack('f',100));self.w(self.p+0x352,pack('H',0x300))
  self.w(0x124ec50,pack('Q',16));self.w(0x1265a28,pack('Q',0x31cc60))
  self.w(self.g+0x4f60,pack('Q',self.prim));self.w(self.g+0x4f68,pack('I',0x10000));self.w(0x1272ce4,pack('I',0))
  self.w(0x11842b8,pack('Q',self.gpu));self.w(0x1184150,pack('Q',self.gx));self.w(0x1184158,pack('I',0))
  self.w(0xae2820,pack('I',1));self.w(0x11c7d68,pack('I',0));self.w(0xae6ef8+0x20,pack('Q',0))
  for n in range(30):self.w(0x1272da8+n*16,pack('QH',self.ot+n*32,1))
  self.commands=[];self.external={};self.lasers=[];self.wall=None;self.queries=[];self.logs=[];self.camera_control_stubs=False
  self.u.hook_add(UC_HOOK_CODE,self.hook);self.u.hook_add(UC_HOOK_MEM_INVALID,self.fault)
  self.reset_buffers();self.camera()
 def w(self,p,b):self.u.mem_write(p,b)
 def r(self,p,n):return bytes(self.u.mem_read(p,n))
 def val(self,p,f='Q'):return struct.unpack('<'+f,self.r(p,struct.calcsize('<'+f)))[0]
 def ret(self,value=None):
  if value is not None:self.u.reg_write(UC_ARM64_REG_X0,value)
  self.u.reg_write(UC_ARM64_REG_PC,self.u.reg_read(UC_ARM64_REG_LR))
 def fault(self,u,a,p,n,v,d):raise AssertionError(('unmapped',hex(u.reg_read(UC_ARM64_REG_PC)),hex(p),n))
 def hook(self,u,pc,size,data):
  if pc==self.stop:u.emu_stop();return
  if self.camera_control_stubs and pc in (0x10470,0x11e50,0x364890):self.ret();return
  if pc in (0x2d0,0x330):self.ret();return # host mutex only; native buffer allocator runs
  if pc==0x653c90:
   a,b,n=[u.reg_read(UC_ARM64_REG_X0+i)for i in range(3)];self.w(a,self.r(b,n));self.ret(a);return
  if pc in LIBM:
   self.external[hex(pc)]=self.external.get(hex(pc),0)+1
   f=LIBM[pc][1];x=flt(u.reg_read(UC_ARM64_REG_S0));y=flt(u.reg_read(UC_ARM64_REG_S1));z=f(x,y)if pc==0x654090 else f(x)
   u.reg_write(UC_ARM64_REG_S0,bits(z));self.ret();return
  if pc in (0x281d30,0x7320):self.logs.append(hex(pc));self.ret(0);return
  if pc==0x8330:
   a,b,c=[u.reg_read(UC_ARM64_REG_X0+i)for i in (1,2,3)];start=struct.unpack('<3f',self.r(a,12));end=struct.unpack('<3f',self.r(b,12));t=None
   if self.wall is not None and end[2]!=start[2]:t=(self.wall-start[2])/(end[2]-start[2])
   hit=t is not None and 0<=t<=1
   if hit:self.w(c,pack('3f',*(s+t*(e-s)for s,e in zip(start,end))))
   self.queries.append(dict(start=start,end=end,hit=hit,wall=self.wall));self.ret(1 if hit else 0);return
  if pc==0x90c0:self.ret(0);return # no special surface material in synthetic scene
  if pc in (0x1f1830,0x1f1900):
   self.lasers.append([flt(u.reg_read(UC_ARM64_REG_S0+i))for i in range(6)]);self.ret();return # native laser-effect submission only
  if 0x653000<=pc<0x655850:raise AssertionError(('unexpected PLT',hex(pc)))
 def call(self,pc,*args,fp=(),count=500000):
  u=self.u
  for i,v in enumerate(args):u.reg_write(UC_ARM64_REG_X0+i,v)
  for i,v in enumerate(fp):u.reg_write(UC_ARM64_REG_S0+i,bits(v))
  u.reg_write(UC_ARM64_REG_SP,self.stack);u.reg_write(UC_ARM64_REG_LR,self.stop)
  saved={n:0xface000000000000+n for n in range(19,30)}
  for n,v in saved.items():u.reg_write(globals()['UC_ARM64_REG_X'+str(n)],v)
  ds={i:0xabcd1234+i for i in range(8,16)}
  for i,v in ds.items():u.reg_write(globals()['UC_ARM64_REG_D'+str(i)],v)
  u.emu_start(pc,self.stop,count=count)
  assert u.reg_read(UC_ARM64_REG_PC)==self.stop,('instruction limit',hex(u.reg_read(UC_ARM64_REG_PC)))
  assert u.reg_read(UC_ARM64_REG_SP)==self.stack
  for n,v in saved.items():assert u.reg_read(globals()['UC_ARM64_REG_X'+str(n)])==v,('ABI GPR',n)
  for i,v in ds.items():assert u.reg_read(globals()['UC_ARM64_REG_D'+str(i)])==v,('ABI FP',i)
  return u.reg_read(UC_ARM64_REG_X0)
 def reset_buffers(self,remaining=0x10000):
  self.w(self.g+0x4f50,pack('Q',self.prim+0x10000-remaining));self.w(self.gpu+0x600008,pack('QQ',0,0));self.w(self.ot,bytes(30*32));self.logs=[]
 def camera(self,eye=(0,1500,3000),yaw=0,pitch=0,fov=50,aspect=16/9):
  self.eye=eye;forward=(math.sin(yaw)*math.cos(pitch),math.sin(pitch),-math.cos(yaw)*math.cos(pitch));self.forward=forward
  target=tuple(a+5000*b for a,b in zip(eye,forward));up=(0,1,0)
  self.w(self.g+0x14c,pack('3f',*eye));self.w(self.g+0x158,pack('3f',*target));self.w(self.g+0x16c,pack('3f',*up));self.w(self.g+0x168,pack('f',fov))
  self.call(0x279f70,self.g+0xd8,self.g+0x14c,self.g+0x16c,self.g+0x158)
  self.call(0x27a140,self.g+0x10c,fp=(fov,aspect,100,100000))
  # Camera mat is inverse view orientation, required by original getMarkerPos's optional camera mode.
  view=struct.unpack('<12f',self.r(self.g+0xd8,48));mat=[view[c*4+r]for r in range(3)for c in range(3)]
  self.w(self.g+0xa8,pack('12f',mat[0],mat[1],mat[2],0,mat[3],mat[4],mat[5],0,mat[6],mat[7],mat[8],0))
  self.w(0x124ed58,pack('4f',0,0,512,448));self.reset_buffers()
 def project(self,p):
  visible=self.call(0x4e10c0,self.out,fp=p)
  return visible,struct.unpack('<3f',self.r(self.out,12))
 def draw(self,p):
  self.w(self.out+0x20,pack('4f',*p,0));self.call(sym['reticle_draw'],self.g,self.out+0x20)
  return self.queued()
 def queued(self):
  node=self.val(self.ot+13*32+0x10)
  if not node:return None
  payload,callback=struct.unpack('<2Q',self.r(node,16));assert callback==0x4babe0
  block=self.val(0x1272ce4,'I');assert self.prim+block*0x10000<=payload<=self.prim+(block+1)*0x10000-64
  return dict(node=node,payload=payload,vertices=[struct.unpack('<3f',self.r(payload+i*12,12))for i in range(4)],color=self.val(payload+0x30,'I'),blend=self.val(payload+0x38,'I'))
 def consume(self,q):
  before=self.val(self.gpu+0x600008);n=self.call(0x4f4900,13);assert n==1;end=self.val(self.gpu+0x600008);records=[];off=before
  while off<end:
   p=self.gpu+off;fn=self.val(p);n=self.val(p+8,'H');assert 0<n<0x1000
   records.append((fn,self.r(p,n)));off+=n
  assert off==end
  vertices=[struct.unpack_from('<3f',b,16)for fn,b in records if fn==0x250c10]
  colors=[b[16:20].hex()for fn,b in records if fn==0x24fde0]
  begins=[struct.unpack_from('<IIH',b,16)for fn,b in records if fn==0x24fd10]
  depth=[(b[16],struct.unpack_from('<I',b,20)[0],b[24])for fn,b in records if fn==0x251fd0]
  assert vertices==q['vertices'] and colors==['ffffffff']*4
  assert begins==[(0x98,0,4)] and depth==[(0,3,0)],(begins,depth)
  return len(records)
 def native_laser(self,wall=-2000,nocalc=0,draw=1):
  self.wall=wall
  # One actual native weapon bone, local -X points in world -Z.
  mat=(0,0,-1,300,0,1,0,1400,1,0,0,2000)
  self.w(self.weapon+0x108,pack('Q',self.bone));self.w(self.weapon+0x11a,bytes([1]));self.w(self.weapon+9,bytes([0x20]))
  self.w(self.weapon+0x18,pack('12f',1,0,0,0,0,1,0,0,0,0,1,0));self.w(self.bone+0x48,pack('12f',*mat));self.w(self.bone+0x78,pack('Q',self.weapon))
  self.w(self.g+0x5034,bytes([4]));self.call(0x2e8750,self.weapon,draw,nocalc,0)
  return struct.unpack('<3f',self.r(self.weapon+0x40c,12))

def run():
 f=Fixture();rows=[]
 for fov in (25,50,90):
  for yaw,pitch in [(0,0),(.8,.3),(-2,-.5)]:
   f.camera(yaw=yaw,pitch=pitch,fov=fov)
   for distance in (200,5000,90000):
    p=tuple(a+b*distance for a,b in zip(f.eye,f.forward));q=f.draw(p);assert q
    points=[f.project(v)[1]for v in q['vertices']];xs=[p[0]for p in points];ys=[p[1]for p in points]
    width=max(xs)-min(xs);height=max(ys)-min(ys)
    assert abs(width-1)<.015 and abs(height-1.5)<.015,(fov,yaw,pitch,distance,width,height)
    center=((min(xs)+max(xs))/2,(min(ys)+max(ys))/2)
    _,actual=f.project(p);assert max(abs(a-b)for a,b in zip(center,actual))<.01
    commands=f.consume(q);rows.append(dict(fov=fov,yaw=yaw,pitch=pitch,distance=distance,width=width,height=height,commands=commands));f.reset_buffers()
 invalid=[];f.camera()
 for name,p in [('behind',(0,1500,4000)),('near',(0,1500,2950)),('far',(0,1500,-200000)),('offscreen',(100000,1500,-2000)),('NaN',(float('nan'),1500,-2000)),('infinity',(float('inf'),1500,-2000))]:
  f.reset_buffers();assert f.draw(p)is None,name;invalid.append(name)
 for remain in (0,32,64,96):
  f.reset_buffers(remain);q=f.draw((0,1500,-2000));assert q is None,('low-water allocation',remain)
  assert f.val(f.g+0x4f50)<=f.prim+0x10000
 f.reset_buffers(128);q=f.draw((0,1500,-2000));assert q and f.val(f.g+0x4f50)==f.prim+0x10000
 # Actual original laser routine -> original ray/collision arithmetic -> new publish hook.
 lasers=[]
 for wall in (-50000,-2000,1500,2000):
  f=Fixture();shot=f.native_laser(wall);owner=f.val(0xb2cc50)
  should=wall<=1500;assert (owner==f.p)==should,(wall,owner,shot)
  if should:
   copied=struct.unpack('<3f',f.r(0xb2cc40,12));assert copied==shot
   f.call(sym['reticle_update']);q=f.queued();assert q
   assert f.val(0xb2cc50)==0
   screens=[f.project(v)[1]for v in q['vertices']];_,hit=f.project(shot)
   center=[sum(v[j]for v in screens)/4 for j in range(2)];assert max(abs(a-b)for a,b in zip(center,hit))<.005
   lasers.append(dict(wall=wall,hit=shot,screen=hit,center=center,shift_from_center=[hit[0]-256,hit[1]-224]))
  else:lasers.append(dict(wall=wall,native_close_suppressed=True))
 f=Fixture();f.native_laser(-2000);f.w(0xb2cc50,pack('Q',0));f.native_laser(-2000,nocalc=1);assert f.val(0xb2cc50)==0
 f.native_laser(-2000,draw=0);assert f.val(0xb2cc50)==0
 out=dict(passed=True,actual_ips=ACTUAL,artifacts=artifact_binding,code_bytes=len(code),source_sha256=hashlib.sha256((O/'reticle-r4-main.S').read_bytes()).hexdigest(),projection_cases=rows,invalid=invalid,allocation_remaining=[0,32,64,96,128],native_laser=lasers,
  libm_verified={hex(pc):n for pc,(n,fn) in LIBM.items()},limits=['Synthetic wall collision; no actual room hit mesh','Native transient OT, ExecOt callback traversal and GPU command construction execute; GPU driver/pixels are not executed','Mutex, verified libm/memcpy, diagnostic logging, surface material lookup and native laser-effect submission are explicit stubs',('Exact production IPS/island layout used; later payload changes require a new run'if ACTUAL else'Gameplay gates use latest R4 candidates; final root fragments and module layout need an integration rerun')])
 result_path('hud-r4-native').write_text(json.dumps(out,indent=2));print(json.dumps({k:v for k,v in out.items()if k not in ('projection_cases','artifacts')},indent=2))
if __name__=='__main__':run()
