"""Execute original three Npad normalizers plus R4 private raw input hooks.
Native bytes/ABI remain differential-identical; radial input has independent
geometric oracles. No full game or hardware claim. Does not build a package.
"""
from pathlib import Path
import hashlib,json,math,random,struct,sys
O=Path(__file__).resolve().parent
sys.path[:0]=[str(O),r'D:\RE4\work\codex\pydeps']
from asm_util import assemble
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE
from unicorn import arm64_const as R
from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
sha=lambda x:hashlib.sha256(x).hexdigest()
assert sha(raw)=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
source=(O/'omni-r4-main.S').read_text(encoding='utf-8')
code,sym=assemble([source],0x655850)
ks=Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN)
hooks={0x22149c:'omni_hid_capture',0x22193c:'omni_hid_capture',0x221df0:'omni_hid_capture',0x25f7e4:'omni_raw_commit'}
for h in list(hooks)[:3]:assert raw[h:h+4]==bytes.fromhex('9a1a0079')
assert raw[0x25f7e4:0x25f7e8]==bytes.fromhex('880a40b9')

class Model:
 def __init__(self,b,patched):
  self.b=b;self.u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);self.u.mem_map(b,0x1800000);self.u.mem_write(b,raw)
  self.ctx=b+0x1400000;self.nn=b+0x1401000;self.out=b+0x1402000;self.desc=b+0x1403000;self.slot=b+0x1404000
  self.ps=b+0xb2c740;self.state=b+0xb2cc00;self.sp=b+0x1504000;self.stop=b+0x100
  if patched:
   self.u.mem_write(b+0x655850,code)
   for h,label in hooks.items():self.u.mem_write(b+h,bytes(ks.asm(f'bl {b+sym[label]:#x}',addr=b+h)[0]))
 def put(self,a,f,*v):self.u.mem_write(a,struct.pack('<'+f,*v))
 def get(self,a,f):return struct.unpack('<'+f,self.u.mem_read(a,struct.calcsize('<'+f)))
 def regs(self):
  return ([self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in range(31)],
    [self.u.reg_read(getattr(R,f'UC_ARM64_REG_Q{i}')) for i in range(32)],
    [self.u.reg_read(v) for v in (R.UC_ARM64_REG_SP,R.UC_ARM64_REG_NZCV,R.UC_ARM64_REG_FPCR,R.UC_ARM64_REG_FPSR)])
 def seed(self):
  for i in range(31):self.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),0x1abe000+i)
  for i in range(32):self.u.reg_write(getattr(R,f'UC_ARM64_REG_Q{i}'),((0x12345678+i)<<64)|(i+0xcab))
  self.u.reg_write(R.UC_ARM64_REG_SP,self.sp);self.u.reg_write(R.UC_ARM64_REG_LR,self.stop)
  self.u.reg_write(R.UC_ARM64_REG_NZCV,0x60000000);self.u.reg_write(R.UC_ARM64_REG_FPCR,0);self.u.reg_write(R.UC_ARM64_REG_FPSR,0)
 def run(self,pc,end=None):
  target=self.stop if end is None else self.b+end
  h=self.u.hook_add(UC_HOOK_CODE,lambda u,p,s,d:u.emu_stop(),begin=target,end=target)
  try:self.u.emu_start(self.b+pc,target,count=10000)
  except Exception as e:raise RuntimeError((hex(pc),hex(self.u.reg_read(R.UC_ARM64_REG_PC)-self.b),str(e)))from e
  finally:self.u.hook_del(h)
  assert self.u.reg_read(R.UC_ARM64_REG_PC)==(self.stop if end is None else self.b+end)
 def hid(self,style,axes,right=(0,0),connected=True):
  self.seed();self.u.mem_write(self.ctx,bytes(512));self.u.mem_write(self.out,bytes(64));self.u.mem_write(self.nn,bytes(64));self.u.mem_write(self.state,bytes(48))
  self.put(self.nn+0x10,'iiii',*axes,*right);self.put(self.nn+0x20,'I',(0x15 if style==2 else 1) if connected else 0)
  for i,a in enumerate((self.ctx,self.out,self.nn,0)):self.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),a)
  self.run((0x221040,0x2214e0,0x221980)[style])
  return bytes(self.u.mem_read(self.out,64)),self.regs()
 def normalize(self,axes,valid=True):
  self.seed();self.put(self.ps+0x70,'iiii',*axes,13,-21);self.put(self.state+0x20,'ii',*axes);self.put(self.state+0x28,'I',int(valid))
  self.u.reg_write(R.UC_ARM64_REG_X22,self.ps);self.u.reg_write(R.UC_ARM64_REG_X25,self.b)
  before=self.regs();self.run(sym['omni_normalize']);after=self.regs()
  for i in range(18,31):assert after[0][i]==before[0][i],('GPR',i)
  for i in range(8,32):assert after[1][i]==before[1][i],('SIMD',i)
  assert after[2][0]==before[2][0] and after[2][2]==before[2][2]
  assert self.get(self.ps+0x78,'ii')==(13,-21)
  return self.get(self.ps+0x70,'ii')

def oracle(pair,valid=True):
 if any(abs(x)>(32768 if valid else 127)for x in pair):return(0,0)
 r=math.hypot(*pair);dead=struct.unpack('<f',struct.pack('<I',0x45b8507b))[0] if valid else 30
 full=32767 if valid else 63
 if r<=dead:return(0,0)
 scale=(min(r,full)-dead)/(full-dead)*4096/r
 return tuple(round(x*scale)for x in pair)

counts={'native_hid_pairs':0,'normalize':0,'commit':0,'snapshot':0,'forward':0,'disconnected':0,'native_motion':0,'rate_abi':0}
max_angle_error=0.;unique_angles=set();magnitudes={}
for base in (0x7100000000,0x7203400000):
 old=Model(base,False);new=Model(base,True)
 samples=[(round(r*math.sin(a*math.pi/180)),round(r*math.cos(a*math.pi/180)))for r in (0,5800,6000,12000,22000,32767)for a in range(0,360,3)]
 for style in range(3):
  for pair in samples:
   a,ar=old.hid(style,pair,(13100,-21900));z,zr=new.hid(style,pair,(13100,-21900))
   assert a==z and ar==zr,('native differs',style,pair)
   assert new.get(new.state,'Q')[0]==new.out and new.get(new.state+8,'ii')==pair
   counts['native_hid_pairs']+=1
  assert old.hid(style,(32767,0),connected=False)==new.hid(style,(32767,0),connected=False)
  assert new.get(new.state,'Q')==(0,);counts['disconnected']+=1
 # Commit requires the exact native output allocation identity, and snapshot the
 # exact descriptor selected by the native input. Rejection cannot claim validity.
 for pending,raw_owner in ((new.out,new.desc),(0,0),(new.out+64,0)):
  new.seed();new.put(new.state,'QQ',pending,0x234500001234);new.put(new.state+0x10,'QQ',0,0)
  new.put(new.out+16,'I',0x55667788);new.u.reg_write(R.UC_ARM64_REG_X19,new.desc);new.u.reg_write(R.UC_ARM64_REG_X20,new.out+8)
  before=new.regs();new.run(sym['omni_raw_commit']);after=new.regs()
  assert new.get(new.state+0x10,'Q')==(raw_owner,)
  for i in range(31):
   if i!=8:assert before[0][i]==after[0][i],i
  assert after[0][8]==0x55667788 and before[1:]==after[1:]
  counts['commit']+=1
 for owner in (new.desc,new.desc+64,0):
  new.seed();new.put(new.state+0x10,'QQ',owner,0x234500001234);new.put(new.slot,'Q',new.desc)
  new.put(new.out,'iibb',-21,56,15,-19);new.put(new.ctx,'I',0x31415926)
  for r,v in ((19,new.out),(21,new.ctx),(26,new.slot)):new.u.reg_write(getattr(R,f'UC_ARM64_REG_X{r}'),v)
  before=new.regs();new.run(sym['omni_physical_snapshot'],0x260168);after=new.regs()
  assert new.get(new.ps+0x70,'4i')==(-21,56,15,-19)
  assert new.get(new.state+0x28,'I')==(int(owner==new.desc),)
  assert before[0][:8]+before[0][9:]==after[0][:8]+after[0][9:] and before[1:]==after[1:]
  assert after[0][8]==0x31415926;counts['snapshot']+=1
 rng=random.Random(4661)
 for valid,pairs in ((True,samples+[(rng.randrange(-32768,32769),rng.randrange(-32768,32769))for _ in range(500)]+[(2**31-1,0),(-2**31,1)]),(False,[(a,b)for a in range(-63,64,7)for b in range(-63,64,9)]+[(128,0)])):
  for pair in pairs:
   result=new.normalize(pair,valid);want=oracle(pair,valid)
   assert max(abs(a-b)for a,b in zip(result,want))<=1,(pair,valid,result,want)
   assert math.hypot(*result)<=4096.71
   if valid and math.hypot(*pair)>12000:
    angle=abs(math.atan2(result[0]*pair[1]-result[1]*pair[0],result[0]*pair[0]+result[1]*pair[1]))
    if max(abs(x)for x in pair)<=32768:max_angle_error=max(max_angle_error,angle)
   counts['normalize']+=1
 for a in range(3600):
  p=(round(32767*math.sin(a*math.pi/1800)),round(32767*math.cos(a*math.pi/1800)))
  result=new.normalize(p);unique_angles.add(result);counts['normalize']+=1
 for r in (5900,8192,16384,24576,32767):magnitudes[str(r)]=new.normalize((0,r))
 for pair in ((0,0),(0,1),(0,20),(30,40),(0,1024),(0,2048),(0,4096),(2896,2896)):
  for forward in (0,1):
   new.seed();new.put(new.ps+0x70,'ii',*pair);new.u.reg_write(R.UC_ARM64_REG_X22,new.ps);new.u.reg_write(R.UC_ARM64_REG_X19,new.out);new.u.reg_write(R.UC_ARM64_REG_X20,new.ctx);new.u.reg_write(R.UC_ARM64_REG_W23,forward)
   new.run(sym['omni_forward']);out=new.get(new.out,'ii')
   assert out==(0,math.ceil(min(63,math.hypot(*pair)*63/4096))if forward else 0),(pair,forward,out)
   assert new.get(base+0xb2cc38,'Q')==(new.ctx,)
   assert abs(new.get(base+0xb2cc30,'f')[0]-(min(1,math.hypot(*pair)/4096)if forward else 0))<1e-7
   counts['forward']+=1
 # Exact native rate hook ABI and frame progression, including a foreign NPC,
 # aim/reload/menu-like state invalidation, stale owner, and corrupt amplitudes.
 new.u.mem_write(base+0x2b8f38,bytes(ks.asm(f'b {base+sym["omni_motion_rate"]:#x}',addr=base+0x2b8f38)[0]))
 for move,main,owner,ctxmatch,amplitude in [(m,0,True,True,a)for m in range(8)for a in (0.,.125,.5,1.)]+[(1,1,True,True,.5),(1,0,False,True,.5),(1,0,True,False,.5),(1,0,True,True,float('nan')),(1,0,True,True,float('inf')),(1,0,True,True,-1.)]:
  take=main==0 and 1<=move<=3 and owner and ctxmatch and 0<=amplitude<=1
  for m in (old,new):
   m.seed();m.u.mem_write(m.ctx,bytes(2048));m.put(m.ctx+0x114,'BB',main,move)
   m.put(base+0x113b398,'Q',m.ctx);m.put(base+0xb2cc38,'Q',m.ctx if owner else 0);m.put(base+0xb2cc30,'f',amplitude)
   context=m.ctx+0x228 if ctxmatch else m.ctx+0x500;m.put(context+0xdc,'f',1.25);m.u.reg_write(R.UC_ARM64_REG_X0,context)
   m.run(0x2b8f38,0x2b8f3c)
  ar=old.regs();nr=new.regs();expected=1.25*(amplitude if take else 1.)
  assert ar[0]==nr[0] and ar[2]==nr[2]
  for i in range(32):
   if i!=1:assert ar[1][i]==nr[1][i],i
  assert abs(struct.unpack('<f',struct.pack('<I',new.u.reg_read(R.UC_ARM64_REG_S1)))[0]-expected)<1e-6
  counts['rate_abi']+=1
  for dt in (.5,1.,3.):
   for m in (old,new):
    m.seed();m.put(base+0xb25d78,'Q',m.slot);m.put(m.slot,'Q',m.nn);m.put(m.nn+0xa4,'f',dt)
    m.put(context+0xd4,'f',4.);m.put(context+0xd8,'H',100);m.put(context+0xdc,'f',1.25);m.put(context+0x54,'H',4);m.put(context+0xc0,'Q',0)
    m.u.reg_write(R.UC_ARM64_REG_X0,context);m.run(0x2b8f10)
   frame=new.get(context+0xd4,'f')[0]
   assert abs(frame-(4.+expected*dt))<1e-6,(move,main,owner,ctxmatch,amplitude,dt,frame)
   assert new.get(context+0xdc,'f')==(1.25,),'native rate field mutated'
   if not take or amplitude==1.:assert old.get(context+0xc8,'24s')==new.get(context+0xc8,'24s')
   counts['native_motion']+=1
out=dict(passed=True,counts=counts,original_sha256=sha(raw),source_sha256=sha(source.encode()),code_bytes=len(code),symbols=sym,unique_fullscale_directions_0p1_degree=len(unique_angles),maximum_angle_error_degrees=math.degrees(max_angle_error),radial_examples=magnitudes,
 limits=['Executes native FullKey/Handheld/JoyDual normalizers and hook ABIs; no nn HID service or physical device.', 'Native ordinary animation-frame progression verified; full FCV root/collision and combined package tested separately.'])
(O/'omni-r4-native-results.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in out.items()if k!='symbols'},indent=2))
