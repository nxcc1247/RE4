"""Frozen four-module IPS/binary B/L3/reload/resolver integration.
No build_layout/build_patch invocation or shared writes. Actual input producer,
SDK input and native continuation execute; original ammo/entry executes.
"""
from pathlib import Path
import ast,hashlib,itertools,json,math,struct,sys
O=Path(__file__).resolve().parent;MOD=Path(r'D:\RE4\mods\crm-p3-r3')
sys.path[:0]=[str(O),r'D:\RE4\work\codex\pydeps',r'D:\RE4\tools']
import ips_patch
from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as R
sha=lambda x:hashlib.sha256(x).hexdigest()
manifest=json.loads((MOD/'manifest.json').read_text())
bins={n:(O/f'integrated-{n}.bin').read_bytes() for n in ('main','sdk','subsdk0','rtld')}
symbols={n:json.loads((O/f'integrated-{n}-symbols.json').read_text()) for n in bins}
origins={'main':0x655850,'sdk':0x4e7960,'subsdk0':0x3418c8,'rtld':0x19a0}
hashes={n:sha(b) for n,b in bins.items()};patches={};patchhashes={}
flatpaths={'main':Path(r'D:\RE4\game\main_102_flat.bin'),
 'sdk':O.parent/'crm-p3/gyro-sdk-flat.bin','subsdk0':O.parent/'crm-p3/gyro-subsdk0-flat.bin','rtld':O/'rtld-r3-flat.bin'}
flats={};patched={}
for row in manifest['modules']:
    name=row['name'];blob=(MOD/row['patch_file']).read_bytes();patchhashes[name]=sha(blob)
    assert row['code_sha256']==hashes[name] and row['patch_sha256']==sha(blob)
    kind,records=ips_patch.parse_ips(blob);assert kind=='IPS32'
    flats[name]=flatpaths[name].read_bytes();assert sha(flats[name])==row['source_flat_sha256']
    image=bytearray(flats[name]);patches[name]=[(off-0x100,data) for off,data in records]
    for off,data in patches[name]:image[off:off+len(data)]=data
    patched[name]=bytes(image);start=origins[name]
    assert patched[name][start:start+len(bins[name])]==bins[name]

# Read just prior support definitions, not its driver/artifact writes. Candidate
# buffers made in that fixture are overwritten by actual IPS ranges before use.
path=O/'reload-r3-native-test.py';source=path.read_text();source=source[:source.index('\nfor b in (')]
env={'__file__':str(path),'__name__':'owned_r3_reload_support'}
exec(compile(source,str(path),'exec'),env)
Support=env['Model'];n=env['n'];ms=symbols['main'];ss=symbols['sdk'];us=symbols['subsdk0']

class Model(Support):
 def __init__(self,b,sdk,sub,rtld):
  super().__init__(b)
  self.sdk=sdk;self.sub=sub;self.rtld=rtld
  for off,data in patches['main']:self.u.mem_write(b+off,data)
  for name,base in [('sdk',sdk),('subsdk0',sub),('rtld',rtld)]:
   size=(len(patched[name])+0xfff)&~0xfff;self.u.mem_map(base,size);self.u.mem_write(base,patched[name])
  self.entry=b+ms['reload_r3_entry'];self.ps=b+0xb2c740;self.sensor=b+0xb2c780
  self.put(self.sensor+0x20,'Q',sdk+origins['sdk']);self.put(self.sensor+0x28,'Q',sub+us['aim_dispatch'])
  self.put(b+0xb24ce0,'Q',rtld+0x15d4)
  self.put(b+0xb27160,'Q',b+0xaff39c);self.put(b+0xaff39c,'I',2)
  self.put(b+0xb25db0,'Q',b+0x127c800);self.put(b+0x127c800,'B',0)
  self.put(self.g+0x158,'f',0.);self.put(self.g+0x160,'f',100.)
  self.put(self.p+0xb4,'f',0.)
  self.u.hook_add(UC_HOOK_CODE,self.math_hook);self.input_count=0;self.math_count=0
 def math_hook(self,u,pc,size,data):
  if pc!=self.b+0x654090:return
  x=struct.unpack('<f',struct.pack('<I',u.reg_read(R.UC_ARM64_REG_S0)))[0]
  y=struct.unpack('<f',struct.pack('<I',u.reg_read(R.UC_ARM64_REG_S1)))[0]
  result=struct.unpack('<I',struct.pack('<f',math.atan2(x,y)))[0]
  for i in range(18):u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),0xBAD00000+i)
  for i in range(32):
   q=getattr(R,f'UC_ARM64_REG_Q{i}');low=u.reg_read(q)&((1<<64)-1) if 8<=i<=15 else 0xBADF00D
   u.reg_write(q,(0xDEADBEEF<<64)|low)
  u.reg_write(R.UC_ARM64_REG_FPSR,0x9f);u.reg_write(R.UC_ARM64_REG_S0,result)
  u.reg_write(R.UC_ARM64_REG_PC,u.reg_read(R.UC_ARM64_REG_LR));self.math_count+=1
 def nn(self,physical):
  self.put(self.motion+8,'Q',physical)
  self.u.reg_write(R.UC_ARM64_REG_X22,self.motion);self.u.reg_write(R.UC_ARM64_REG_W23,0)
  self.u.emu_start(self.b+0x2210a8,self.b+0x221188,count=1000)
  compatibility=self.u.reg_read(R.UC_ARM64_REG_W23)
  self.put(self.mid,'H',compatibility);self.u.reg_write(R.UC_ARM64_REG_X20,self.mid)
  self.u.emu_start(self.b+0x25fc8c,self.b+0x25fd30,count=1000)
  return self.u.reg_read(R.UC_ARM64_REG_W22)&0xffff
 def input(self,*,axes=(0,63),oldraw=0,raw=0,current=1,prev=0,lock=0,pin=1,mode=0,right=(0,0),snapshot=True):
  self.u.mem_write(self.mid,struct.pack('<ii',*axes));self.put(self.mid+8,'b',right[0]);self.put(self.mid+9,'b',right[1])
  self.u.mem_write(self.mid+0x10,struct.pack('<II',oldraw,raw))
  self.put(self.pad+0x10,'Q',prev);self.put(self.pad+0x18,'Q',current)
  self.put(self.b+0x11c7d68,'I',mode)
  self.put(self.ps,'I',lock);self.put(self.ps+4,'I',pin);self.put(self.ps+8,'Q',self.p)
  self.put(self.b+0xb2c804,'I',1);self.put(self.b+0xb2c82c,'I',1)
  self.put(self.g+0xa4,'f',1.)
  frame=bytes((i*71+19)&255 for i in range(0x400));self.u.mem_write(self.stack,frame)
  for i in range(31):self.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),0x12340000+i)
  for i in range(32):self.u.reg_write(getattr(R,f'UC_ARM64_REG_Q{i}'),((i+100)<<64)|(i+200))
  self.u.reg_write(R.UC_ARM64_REG_SP,self.stack);self.u.reg_write(R.UC_ARM64_REG_FPCR,0);self.u.reg_write(R.UC_ARM64_REG_FPSR,3)
  self.u.reg_write(R.UC_ARM64_REG_X19,self.mid);self.u.reg_write(R.UC_ARM64_REG_X21,self.b+0x11c7d68)
  if snapshot:
   self.u.emu_start(self.b+0x260164,self.b+0x260168,count=1000)
   assert bytes(self.u.mem_read(self.sensor+0x30,16))==struct.pack('<4i',*axes,*right)
  self.u.reg_write(R.UC_ARM64_REG_X8,current);self.u.reg_write(R.UC_ARM64_REG_X19,self.mid);self.u.reg_write(R.UC_ARM64_REG_X24,self.pad)
  self.u.emu_start(self.b+0x260a9c,self.b+0x260d70,count=20000)
  assert self.u.reg_read(R.UC_ARM64_REG_PC)==self.b+0x260d70
  assert self.u.reg_read(R.UC_ARM64_REG_SP)==self.stack+0x2c0
  # Actual native epilogue restores caller's saved frame, not shim scratch.
  for first,second,off in [(29,30,0x2b0),(20,19,0x2a0),(22,21,0x290),(24,23,0x280),(26,25,0x270),(28,27,0x260)]:
   vals=struct.unpack_from('<QQ',frame,off)
   assert [self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in (first,second)]==list(vals)
  for i,off in [(9,0x250),(8,0x258)]:assert self.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}'))==struct.unpack_from('<Q',frame,off)[0]
  for i in range(10,16):assert self.u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}'))==i+200
  assert self.u.reg_read(R.UC_ARM64_REG_X18)==0x12340012
  assert self.u.reg_read(R.UC_ARM64_REG_FPCR)==0 and self.u.reg_read(R.UC_ARM64_REG_FPSR)==3
  held=self.get(self.pad+0x18,'Q');pressed=self.get(self.pad+0x20,'Q');released=self.get(self.pad+0x28,'Q')
  assert self.get(self.pad+0x10,'Q')==held and pressed==held&~prev and released==prev&~held
  self.input_count+=1
  return held,pressed,released
 def resolver(self,cached=0,anchor=True,signature=True):
  self.put(self.sensor+0x68,'Q',cached)
  self.put(self.b+0xb24ce0,'Q',self.rtld+0x15d4 if anchor else 0)
  self.put(self.rtld+0x19a0,'I',0x33525443 if signature else 0xBADCAFE)
  for i in range(31):self.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),0x11220000+i)
  for i in range(32):self.u.reg_write(getattr(R,f'UC_ARM64_REG_Q{i}'),(0xABC000+i)<<64|i)
  self.u.reg_write(R.UC_ARM64_REG_X19,self.sensor)
  self.u.reg_write(R.UC_ARM64_REG_FPCR,0);self.u.reg_write(R.UC_ARM64_REG_FPSR,0x9f)
  self.call(self.sdk-self.b+ss['sdk_rtld_resolve'])
  expected=cached or (self.rtld+0x19a4 if anchor and signature else 0)
  assert self.get(self.sensor+0x68,'Q')==expected
  for i in list(range(8))+list(range(11,19))+list(range(20,30)):
   assert self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}'))==0x11220000+i
  assert self.u.reg_read(R.UC_ARM64_REG_X19)==self.sensor
  for i in range(32):assert self.u.reg_read(getattr(R,f'UC_ARM64_REG_Q{i}'))==(0xABC000+i)<<64|i
  assert self.u.reg_read(R.UC_ARM64_REG_FPCR)==0 and self.u.reg_read(R.UC_ARM64_REG_FPSR)==0x9f
  self.put(self.rtld+0x19a0,'I',0x33525443)
  return expected

counts={'input':0,'entry':0,'ammo':0,'gate':0,'entry_reject_abi':0,'entry_success_abi':0,'missing_sdk':0,'resolver':0,'connected':0};rows=[]
layouts=[(0x10000000,0x40000000,0x60000000,0x8000000),(0x130000000,0x90000000,0x180000000,0x23000000)]
for base,sdk,sub,rtld in layouts:
 m=Model(base,sdk,sub,rtld)
 for cached,anchor,signature in itertools.product((0,rtld+0x19a4),(False,True),(False,True)):
  m.resolver(cached,anchor,signature);counts['resolver']+=1
 assert m.nn(2)==0x100 and m.nn(16)==0x8000 and m.nn(32)==0x4000
 for clip,spare,equipped in itertools.product((0,5,10,11),(False,True),(False,True)):
  assert m.eligibility(clip,spare,equipped)==int(equipped and spare and clip<10);counts['ammo']+=1
 for mode,move,pressed,held,clip,spare in itertools.product((0,1),range(4),(0,1<<18,1<<32,1<<48),(0,16),(0,10),(False,True)):
  m.state(move=move,phase=0,sub=0,held=bool(held));m.put(m.pad+0x20,'Q',pressed);m.put(base+0x11c7d68,'I',mode);m.eligibility(clip,spare)
  before=bytes(m.u.mem_read(m.p+0x114,4));ok=m.start();expected=pressed==(1<<18) and not held and clip<10 and spare
  assert ok==expected,(mode,move,pressed,held,clip,spare,ok)
  assert bytes(m.u.mem_read(m.p+0x114,4))==(bytes((0,6,4,0)) if ok else before)
  if ok:
   assert m.get(m.p+0x504,'I')==1;m.call(0x31d020,m.p)
   assert bytes(m.u.mem_read(m.p+0x114,4))==bytes((0,6,4,1)) and m.get(m.w+0x402,'B')==5
  counts['entry']+=1
 # Rejection must preserve native caller state at the actual integrated entry,
 # including null/foreign identities that cannot safely run original338230.
 rejects=[(base+0x113b398,'Q',0),(base+0x1265a28,'Q',base+0x31cc64),
   (m.p+0x938,'Q',0),(m.wc+0x38,'Q',0),(base+0x113176c,'B',0x11),
   (m.p+0x115,'B',4),(m.p+0x115,'B',6),(m.p+0x544,'I',2),
   (m.g+0x1a8,'I',1<<28),(m.g+0x1a8,'I',1<<31)]
 for off,mask in ((0x5090,0x14149060),(0x5094,0x1064a002),(0x5098,0x40008000),(0x509c,0x800)):
  rejects.extend((m.g+off,'I',1<<bit) for bit in range(32) if mask&(1<<bit))
 for address,fmt,bad in rejects:
  m.state(move=1,phase=0,sub=0,held=False);m.put(m.pad+0x20,'Q',1<<18);m.eligibility(0,True)
  old=m.get(address,fmt);m.put(address,fmt,bad);before=bytes(m.u.mem_read(m.p+0x114,4))
  for i in range(18,30):m.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),0x88770000+i)
  for i in range(32):m.u.reg_write(getattr(R,f'UC_ARM64_REG_Q{i}'),(0xaabb+i)<<64|i)
  assert not m.start(fallback=0x338230)
  assert bytes(m.u.mem_read(m.p+0x114,4))==before
  assert [m.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in range(18,30)]==m.entry_snapshot[0]
  assert [m.u.reg_read(getattr(R,f'UC_ARM64_REG_Q{i}')) for i in range(32)]==m.entry_snapshot[1]
  m.put(address,fmt,old);counts['entry_reject_abi']+=1
 m.state(move=3,phase=0,sub=0,held=False);m.put(m.pad+0x20,'Q',1<<18);m.eligibility(0,True)
 for i in range(18,30):m.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),0x88770000+i)
 for i in range(32):m.u.reg_write(getattr(R,f'UC_ARM64_REG_Q{i}'),(0xaabb+i)<<64|i)
 assert m.start()
 for i in range(18,30):assert m.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}'))==0x88770000+i
 for i in range(32):assert m.u.reg_read(getattr(R,f'UC_ARM64_REG_Q{i}'))==(i if i in (8,9) else (0xaabb+i)<<64|i)
 counts['entry_success_abi']+=1
 # Full actual input/producer/SDK and original press/release/repeat continuation.
 for mode,valid,axes,oldraw,raw,current,prev,lock in itertools.product((0,1),(False,True),((0,0),(18,24),(0,30),(0,31),(0,63),(45,45)),(0,0x8000),(0,0x8000),(1,0x40041),(0,0x41,0x40041),(0,1)):
  m.state(main=0 if valid else 1,move=1,phase=0,sub=0,held=False)
  expected=bool(valid and sum(a*a for a in axes)>900 and ((raw&~oldraw)&0x8000 or prev&0x40 and not prev&0x40000))
  out=m.input(axes=axes,oldraw=oldraw,raw=raw,current=current,prev=prev,lock=lock,mode=mode)
  assert bool(out[0]&0x40)==expected,(mode,valid,axes,oldraw,raw,current,prev,lock,out)
  assert out[0]&0x40000==current&0x40000,'B bit lost'
  if not valid:assert m.get(base+0xb2c804,'I')==m.get(base+0xb2c82c,'I')==0
  if lock:assert m.get(m.ps,'I')==1
 # Sprint invalidation classes, including menu/status bits and lockbusy.
 bads=[(m.p+0x114,'B',1),(m.p+0x115,'B',4),(m.p+0x544,'I',2),(m.g+0x1a8,'I',1<<28),(m.g+0x1a8,'I',1<<31),(base+0x113176c,'B',0x11),(base+0x113b398,'Q',0)]
 for off,mask in ((0x5090,0x14149060),(0x5094,0x1064a002),(0x5098,0x40008000),(0x509c,0x800)):
  bads.extend((m.g+off,'I',1<<bit) for bit in range(32) if mask&(1<<bit))
 for a,fmt,bad in bads:
  for lock in (0,1):
   m.state(move=1,phase=0,sub=0,held=False);old=m.get(a,fmt);m.put(a,fmt,bad)
   out=m.input(raw=0x8000,current=0x40041,prev=0x41,lock=lock)
   assert not out[0]&0x40 and out[0]&0x40000
   assert m.get(base+0xb2c804,'I')==m.get(base+0xb2c82c,'I')==0
   m.put(a,fmt,old);counts['gate']+=1
 # Connected physical L3 -> B -> original reload -> unheld aim snapshot -> stop.
 for mode,spare in itertools.product((0,1),(False,True)):
  m.state(move=1,phase=0,sub=0,held=False);m.eligibility(0,spare)
  a=m.input(raw=m.nn(16),current=1,prev=0,mode=mode);assert a[0]&0x40
  b=m.input(oldraw=0x8000,raw=0,current=1,prev=a[0],mode=mode);assert b[0]&0x40
  c=m.input(raw=m.nn(2),current=0x40041,prev=b[0],mode=mode);assert c[1]&0x40000
  started=m.start();assert started==spare
  if started:m.call(0x31d020,m.p)
  d=m.input(oldraw=0x100,raw=0x100,current=0x40041,prev=c[0],mode=mode)
  assert not d[0]&0x40 and not d[1]&0x40000
  if started:assert m.get(m.sensor+0x58,'Q')==m.p,'unheld reload snapshot missing'
  e=m.input(oldraw=0x100,raw=0,current=1,prev=d[0],mode=mode);assert e[2]&0x40000 and not e[0]&0x40
  m.state(move=1,phase=0,sub=0,held=False)
  f=m.input(raw=0x8000,current=1,prev=e[0],mode=mode);assert f[0]&0x40
  z=m.input(axes=(0,0),oldraw=0x8000,raw=0,current=0,prev=f[0],mode=mode);assert z[2]&0x40 and not z[0]&0x40
  rows.append({'base':hex(base),'mode':mode,'spare':spare,'B_started_reload':started,'held_sequence':[hex(v[0]) for v in (a,b,c,d,e,f,z)]});counts['connected']+=1
 # Held aim must cancel run while B stays available to the original aimed path.
 for mode in (0,1):
  m.state(move=6,phase=1,sub=0,held=True)
  h=m.input(current=0x40051,prev=0x41,raw=0x8100,mode=mode)
  assert h[0]&0x10 and h[0]&0x40000 and not h[0]&0x40
  assert m.get(m.sensor+0x58,'Q')==m.p
  m.state(move=6,phase=1,sub=0,held=False)
  m.input(current=1,prev=h[0],mode=mode)
  assert m.get(m.sensor+0x58,'Q')==0,'released nonreload snapshot leaked'
 # Missing SDK cache follows exact original input semantics; feature becomes
 # available only once the existing poll has validated and published SDK.
 m.state(move=1,phase=0,sub=0,held=False);m.put(m.sensor+0x20,'Q',0)
 out=m.input(raw=0x8000,current=0x40041,prev=0)
 assert out==(0x40041,0x40041,0);counts['missing_sdk']+=1
 m.put(m.sensor+0x20,'Q',sdk+origins['sdk'])
 counts['input']+=m.input_count

assert hashes=={n:sha((O/f'integrated-{n}.bin').read_bytes()) for n in bins},'frozen code changed'
assert patchhashes=={r['name']:sha((MOD/r['patch_file']).read_bytes()) for r in manifest['modules']},'frozen IPS changed'
out={'status':'PASS','counts':counts,'module_code_sha256':hashes,'module_patch_sha256':patchhashes,
 'layouts':[dict(zip(('main','sdk','subsdk0','rtld'),map(hex,x))) for x in layouts],
 'actual_IPS_applied':True,'rebuilt':False,'source_of_hook_bytes':'actual manifest-bound IPS records',
 'native':['260164 snapshot hook','260A9C actual input hook','SDK sdk_input and subsdk aim_produce','260AA0..260D70 full original press/release/repeat and epilogue','315F0C hook inside315E80','299110/298B40/2970D0/293C90 real ammo eligibility','31D020 initial native reload transition','SDK sdk_rtld_resolve'],
 'sequences':rows,'limits':['atan2f is hostile ABI-conforming numerical stub',
  'Animation asset/layer setup and lower-animation classification retain explicitly named R2 support boundary stubs',
  'No hardware, IPC sampling, custom control config or real room mesh execution',
  'Module discovery cache lifetime assumes the same loaded four-module process; cached pointer is intentionally reused']}
(O/'input-r3-integrated-results.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out,indent=2))
