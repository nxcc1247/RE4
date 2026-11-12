"""Actual IPS: raw NN sample -> native filters -> private omni -> native input.
No assembler/build call, no substitute candidate bytes. All four actual payloads
and main instruction islands are applied. NN service is represented by samples;
the original three Npad normalizers and both axial filter stages execute.
"""
from pathlib import Path
import hashlib,itertools,json,math,struct,sys
O=Path(__file__).resolve().parent;P=O.parent/'crm-p3-r3';MOD=Path(r'D:\RE4\mods\crm-p3-r7')
sys.path[:0]=[str(O),r'D:\RE4\work\codex\pydeps',r'D:\RE4\tools']
import ips_patch
from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as R
sha=lambda b:hashlib.sha256(b).hexdigest()
manifest=json.loads((MOD/'manifest.json').read_text());mh=sha((MOD/'manifest.json').read_bytes())
sym={n:json.loads((O/f'integrated-{n}-symbols.json').read_text())for n in ('main','sdk','subsdk0','rtld')}
paths={'main':Path(r'D:\RE4\game\main_102_flat.bin'),'sdk':O.parent/'crm-p3/gyro-sdk-flat.bin','subsdk0':O.parent/'crm-p3/gyro-subsdk0-flat.bin','rtld':O.parent/'crm-p3-r5/rtld-r3-flat.bin'}
patches={};hashes={};flats={}
for row in manifest['modules']:
 n=row['name'];b=(MOD/row['patch_file']).read_bytes();assert sha(b)==row['patch_sha256'];flats[n]=paths[n].read_bytes();assert sha(flats[n])==row['source_flat_sha256']
 kind,rows=ips_patch.parse_ips(b);assert kind=='IPS32';patches[n]=[(off-256,p)for off,p in rows];hashes[n]=sha(b)
 assert sha((O/f'integrated-{n}.bin').read_bytes())==row['code_sha256']

# Reuse only fixture definitions, never its test driver or artifact writes.
path=P/'input-r3-integrated-test.py';src=path.read_text(encoding='utf-8');src=src[:src.index('\ncounts=')]
env={'__file__':str(path),'__name__':'r4_fixture_support'};exec(compile(src,str(path),'exec'),env)
Support=env['Model']

class Model(Support):
 def __init__(self,b,sdk,sub,rtld):
  super().__init__(b,sdk,sub,rtld)
  self.bases={'main':b,'sdk':sdk,'subsdk0':sub,'rtld':rtld}
  for n,(lo,hi)in {'main':(0x655850,0x656000),'sdk':(0x4e7960,0x4e8000),'subsdk0':(0x3418c8,0x342000),'rtld':(0x19a0,0x2000)}.items():
   self.u.mem_write(self.bases[n]+lo,bytes(hi-lo))
   for off,data in patches[n]:self.u.mem_write(self.bases[n]+off,data)
  self.u.ctl_flush_tb()
  self.entry=b+sym['main']['reload_r3_entry'];self.ps=b+0xb2c740;self.raw=b+0xb2cc00;self.auto=b+0xb2cc80
  self.nnctx=b+0x1880000;self.nnstate=b+0x1881000;self.nnout=b+0x1882000;self.desc=b+0x1883000;self.slot=b+0x1884000
  self.put(self.sensor+0x20,'Q',sdk+0x4e7960);self.put(self.sensor+0x28,'Q',sub+sym['subsdk0']['aim_dispatch']);self.put(self.sensor+0x68,'Q',rtld+0x19a4)
  self.put(self.g+0x28,'B',3);self.put(self.g+0x5020,'I',0x010001)
  for a in (0xb27178,0xb27180):self.put(b+a,'Q',b+struct.unpack_from('<Q',flats['main'],a)[0])
  self.calls_actual=0
 def bounded(self,off,end,count=50000):
  target=self.b+end;h=self.u.hook_add(UC_HOOK_CODE,lambda u,p,s,d:u.emu_stop(),begin=target,end=target)
  try:self.u.emu_start(self.b+off,target,count=count)
  except Exception as e:raise RuntimeError((hex(off),hex(self.u.reg_read(R.UC_ARM64_REG_PC)-self.b)))from e
  finally:self.u.hook_del(h)
  assert self.u.reg_read(R.UC_ARM64_REG_PC)==target
 def raw_native(self,pair,style=0,right=(0,0)):
  self.u.mem_write(self.raw,bytes(48));self.u.mem_write(self.nnctx,bytes(512));self.u.mem_write(self.nnstate,bytes(64));self.u.mem_write(self.nnout,bytes(64));self.u.mem_write(self.desc,bytes(96))
  self.u.mem_write(self.nnstate+0x10,struct.pack('<4i',*pair,*right));self.put(self.nnstate+0x20,'I',0x15 if style==2 else 1)
  self.u.reg_write(R.UC_ARM64_REG_SP,self.stack);self.u.reg_write(R.UC_ARM64_REG_LR,self.stop)
  for i,v in enumerate((self.nnctx,self.nnout,self.nnstate,0)):self.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),v)
  self.bounded((0x221040,0x2214e0,0x221980)[style],self.stop-self.b)
  assert self.get(self.raw,'Q')==self.nnout
  self.u.reg_write(R.UC_ARM64_REG_X19,self.desc);self.u.reg_write(R.UC_ARM64_REG_X20,self.nnout+8)
  self.bounded(0x25f7e4,0x25fab0)
  assert self.get(self.raw+0x10,'Q')==self.desc
  self.u.reg_write(R.UC_ARM64_REG_X19,self.mid);self.u.reg_write(R.UC_ARM64_REG_X20,self.desc)
  self.bounded(0x25fde8,0x260110)
  self.put(self.slot,'Q',self.desc)
  return struct.unpack('<ii',self.u.mem_read(self.mid,8))
 def input_raw(self,pair,*,style=0,right=(0,0),current=1,prev=0,raw_buttons=0,old_buttons=0,lock=0,pin=1,cam_yaw=0.,body=None):
  old_axes=self.raw_native(pair,style,right)
  self.u.mem_write(self.mid+0x10,struct.pack('<II',old_buttons,raw_buttons));self.put(self.pad+0x10,'Q',prev);self.put(self.pad+0x18,'Q',current)
  self.put(self.ps,'I',lock);self.put(self.ps+4,'I',pin);self.put(self.ps+8,'Q',self.p)
  self.put(self.g+0x14c,'f',0);self.put(self.g+0x154,'f',0);self.put(self.g+0x158,'f',100*math.sin(cam_yaw));self.put(self.g+0x160,'f',100*math.cos(cam_yaw))
  self.put(self.g+0xa4,'f',1.)
  if body is not None:self.put(self.p+0xb4,'f',body)
  frame=bytes((i*71+19)&255 for i in range(0x400));self.u.mem_write(self.stack,frame)
  for i in range(31):self.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),0x12340000+i)
  for i in range(32):self.u.reg_write(getattr(R,f'UC_ARM64_REG_Q{i}'),((i+100)<<64)|(i+200))
  self.u.reg_write(R.UC_ARM64_REG_SP,self.stack);self.u.reg_write(R.UC_ARM64_REG_FPCR,0);self.u.reg_write(R.UC_ARM64_REG_FPSR,3)
  self.u.reg_write(R.UC_ARM64_REG_X19,self.mid);self.u.reg_write(R.UC_ARM64_REG_X21,self.b+0x11c7d68);self.u.reg_write(R.UC_ARM64_REG_X26,self.slot)
  self.bounded(0x260164,0x260168)
  assert self.get(self.raw+0x28,'I')==1
  self.u.reg_write(R.UC_ARM64_REG_X8,current);self.u.reg_write(R.UC_ARM64_REG_X19,self.mid);self.u.reg_write(R.UC_ARM64_REG_X24,self.pad)
  self.bounded(0x260a9c,0x260d70)
  assert self.u.reg_read(R.UC_ARM64_REG_SP)==self.stack+0x2c0
  for first,second,off in [(29,30,0x2b0),(20,19,0x2a0),(22,21,0x290),(24,23,0x280),(26,25,0x270),(28,27,0x260)]:
   assert [self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}'))for i in(first,second)]==list(struct.unpack_from('<QQ',frame,off))
  assert self.u.reg_read(R.UC_ARM64_REG_X18)==0x12340012
  assert self.u.reg_read(R.UC_ARM64_REG_FPCR)==0 and self.u.reg_read(R.UC_ARM64_REG_FPSR)==3
  held=self.get(self.pad+0x18,'Q');pressed=self.get(self.pad+0x20,'Q');released=self.get(self.pad+0x28,'Q')
  assert self.get(self.pad+0x10,'Q')==held and pressed==held&~prev and released==prev&~held
  self.calls_actual+=1
  return held,pressed,released,old_axes

def wrap(x):return(x+math.pi)%(2*math.pi)-math.pi
counts={'continuous_directions':0,'gates_and_resets':0,'sprint_reload_sequence':0,'auto_reference':0};max_error=0.;quantized_old_axes=0;transient_holds=0
for bases in ((0x7100000000,0x7140000000,0x7120000000,0x7102800000),(0x7203400000,0x7251200000,0x7237000000,0x7201000000)):
 m=Model(*bases);b=m.b
 for style,r,deg in itertools.product(range(3),(8192,16384,32767),range(0,360,5)):
  a=math.radians(deg);pair=(round(r*math.sin(a)),round(r*math.cos(a)));desired=wrap(.43-a)
  m.state(move=1,phase=1,sub=0,held=False)
  out=m.input_raw(pair,style=style,cam_yaw=.43,body=desired)
  private=struct.unpack('<ii',m.u.mem_read(m.ps+0x70,8));assert private!=(0,0)
  error=abs(wrap(m.get(m.p+0xb4,'f')-desired));max_error=max(max_error,error);assert error<.001
  assert out[0]&1 and not out[0]&14 and not out[0]&64
  assert m.get(b+0xb2cc38,'Q')==m.p and 0<m.get(b+0xb2cc30,'f')<=1.
  if pair[0] and pair[1] and 0 in out[3]:quantized_old_axes+=1
  counts['continuous_directions']+=1
 # Hard gameplay changes and centering clear an active episode. Eligible short
 # input gaps retain world intent; an unacquired camera lock stays untouched.
 for move,held,lock,pin,axes in itertools.product((1,6),(False,True),(0,1),(0,1),((0,0),(0,32767))):
  m.state(move=move,phase=1 if move==1 else 2,sub=0,held=held)
  m.put(m.auto,'I',2);m.put(m.auto+8,'Q',m.p);m.put(m.auto+0x18,'I',1);m.put(m.auto+0x14,'f',.5)
  m.put(m.auto+0x28,'f',0.);m.put(m.auto+0x2c,'I',0)
  out=m.input_raw(axes,current=16 if held else 1,prev=64,lock=lock,pin=pin,body=0.)
  short_gap=move==1 and not held and axes!=(0,0) and bool(out[0]&64) and (lock or not pin)
  if short_gap:
   assert m.get(m.auto,'I')==2 and m.get(m.auto+0x18,'I')==1
   assert out[0]&15==1 and m.get(m.auto+0x2c,'I')==1
   transient_holds+=1
  elif held or lock or not pin or axes==(0,0) or move==6:
   assert m.get(m.auto,'I')==m.get(m.auto+0x18,'I')==0,(move,held,lock,pin,axes)
  assert m.get(m.ps,'I')==lock
  counts['gates_and_resets']+=1
 # B retains a previously owner-qualified sprint. Native B entrance/ammo and
 # native reload initialization run, with no forged held-aim bit.
 m.state(move=1,phase=1,sub=0,held=False);m.put(b+0xb2c768,'Q',0);m.eligibility(0,True)
 a=m.input_raw((0,32767),raw_buttons=0x8000,body=0.)
 assert a[0]&64
 c=m.input_raw((0,32767),current=0x40041,prev=a[0],raw_buttons=0x100,old_buttons=0x8000,body=0.)
 assert c[0]&64 and c[1]&0x40000 and not c[0]&16
 assert m.start();m.call(0x31d020,m.p)
 d=m.input_raw((0,32767),current=1,prev=c[0],body=0.)
 assert d[0]&64 and m.get(m.sensor+0x58,'Q')==m.p
 assert m.get(m.sensor+0x40,'Q')==0,'unheld reload aims from right stick'
 m.state(move=6,phase=1,sub=0,held=False)
 e=m.input_raw((0,32767),current=1,prev=d[0],body=0.)
 assert e[0]&64 and m.get(m.sensor+0x58,'Q')==m.p
 m.state(move=1,phase=1,sub=0,held=False)
 z=m.input_raw((0,0),current=0,prev=e[0],body=0.);assert not z[0]&64
 counts['sprint_reload_sequence']+=1
 # Actual input honors frozen world reference while rendered camera turns.
 for yaw in (-2.,-1.,0.,1.,2.):
  m.state(move=3,phase=3,sub=0,held=False);m.put(b+0xb2c768,'Q',m.p)
  m.put(m.auto,'I',2);m.put(m.auto+8,'Q',m.p);m.put(m.auto+0x18,'I',1);m.put(m.auto+0x14,'f',0.)
  m.put(m.auto+0x28,'f',math.pi);m.put(m.auto+0x2c,'I',0)
  out=m.input_raw((0,-32767),current=1,prev=64,cam_yaw=yaw,body=math.pi)
  assert abs(wrap(m.get(m.p+0xb4,'f')-math.pi))<1e-6 and out[0]&64
  assert m.get(m.auto,'I')==2;counts['auto_reference']+=1
out=dict(passed=True,manifest_sha256=mh,patch_sha256=hashes,script_sha256=sha(Path(__file__).read_bytes()),counts=counts,input_calls=sum(counts.values()),eligible_transient_holds=transient_holds,maximum_heading_error_degrees=math.degrees(max_error),old_native_directions_with_an_axis_erased=quantized_old_axes,
 limits=['Original three Npad normalizers and native filters/input continuation execute, with sampled NN state instead of HID IPC.', 'Camera collision/render and full moving-aim body displacement use separate actual-artifact suites.'])
(O/'input-r6-actual-results.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print(json.dumps(out,indent=2))
