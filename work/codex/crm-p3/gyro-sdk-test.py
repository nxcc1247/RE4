"""Execute real helper instructions with explicitly stubbed SDK/HID services."""
from pathlib import Path
import hashlib,json,math,re,struct,sys
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm64_const import *
O=Path(__file__).resolve().parent;ENTRY=0x4e7960
API={'gyro_sdk_style':0x2d1bd0,'gyro_sdk_handles':0x2d4620,'gyro_sdk_start':0x2d4680,'gyro_sdk_stop':0x2d46d0,'gyro_sdk_state':0x2d4b90}
def build():
 lines=[f'.equ {k},{v:#x}' for k,v in API.items()];sym=dict(API);pc=ENTRY
 for raw in (O/'gyro-sdk.S').read_text().splitlines():
  s=raw.split('//')[0].strip()
  if not s:continue
  if ':' in s:
   k,s=s.split(':',1);sym[k.strip()]=pc;lines.append(k+':');s=s.strip()
  if s:lines.append(s);pc+=4
 code=bytes(Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN).asm('\n'.join(lines),addr=ENTRY)[0])
 assert len(code)==pc-ENTRY and len(code)<1000
 (O/'gyro-sdk-code.bin').write_bytes(code)
 (O/'gyro-sdk-symbols.json').write_text(json.dumps(sym,indent=2))
 cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
 (O/'gyro-sdk-disassembly.txt').write_text('\n'.join(f'{i.address:08X} {i.mnemonic} {i.op_str}' for i in cs.disasm(code,ENTRY)))
 return code,sym
def f32(x):return struct.unpack('<f',struct.pack('<f',x))[0]
code,sym=build();results=[]
class Case:
 def __init__(self,base):
  self.base=base;self.u=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
  self.state=base+0x800000;self.top=base+0x920000;self.stop=base+0xa00000
  for a,n in [(base,0x500000),(self.state,0x1000),(base+0x900000,0x20000),(self.stop,0x1000)]:self.u.mem_map(a,n)
  self.u.mem_write(base+ENTRY,code)
  for v in API.values():self.u.mem_write(base+v,bytes.fromhex('c0035fd6'))
  self.styles={0:1,32:0};self.count=None;self.sample=1;self.attributes=1;self.axes=(1.,2.,3.);self.events=[]
  self.calls=0;self.badwrites=[]
  self.u.hook_add(UC_HOOK_CODE,self.hook);self.u.hook_add(UC_HOOK_MEM_WRITE,self.write)
 def write(self,u,access,address,size,value,data):
  if not(self.top-0xb0<=address and address+size<=self.top) and not(self.state<=address and address+size<=self.state+32):self.badwrites.append((hex(address),size))
 def read32(self,a):return struct.unpack('<I',self.u.mem_read(a,4))[0]
 def hook(self,u,a,size,data):
  self.calls+=1
  if self.calls>3000:raise AssertionError('unbounded execution')
  if a==self.stop:u.emu_stop();return
  names=[k for k,v in API.items() if self.base+v==a]
  if not names:return
  name=names[0];x=[u.reg_read(UC_ARM64_REG_X0+i) for i in range(4)]
  out=0x9a9a
  if name=='gyro_sdk_style':
   ident=self.read32(x[0]);assert ident in (0,32);out=self.styles.get(ident,0);self.events.append(('style',ident))
  elif name=='gyro_sdk_handles':
   ident=self.read32(x[2]);assert x[1] in (1,2) and x[3] in (1,2,4)
   assert x[1]==(2 if x[3]==4 else 1)
   out=x[1] if self.count is None else self.count
   for j in range(x[1]):u.mem_write(x[0]+j*4,struct.pack('<I',0x100+j))
   self.events.append(('handles',ident,x[3],x[1],out))
  elif name in ('gyro_sdk_start','gyro_sdk_stop'):
   assert x[0]==self.state+0x10;self.events.append((name.removeprefix('gyro_sdk_'),self.read32(x[0])))
  else:
   assert x[1]==self.state+0x10
   payload=bytearray(0x60);struct.pack_into('<Q',payload,8,self.sample)
   struct.pack_into('<fff',payload,0x1c,*self.axes);payload[0x58]=self.attributes
   u.mem_write(x[0],bytes(payload));self.events.append(('state',self.sample))
  # Model all caller-saved registers being destroyed by real SDK calls.
  for j in range(18):u.reg_write(UC_ARM64_REG_X0+j,0xa5a50000+j)
  for j in list(range(8))+list(range(16,32)):u.reg_write(UC_ARM64_REG_Q0+j,0x123456789abcdef01122334455667788)
  for j in range(8,16):u.reg_write(UC_ARM64_REG_Q0+j,(0xfedcba9876543210<<64)|(u.reg_read(UC_ARM64_REG_Q0+j)&((1<<64)-1)))
  u.reg_write(UC_ARM64_REG_NZCV,0x90000000);u.reg_write(UC_ARM64_REG_W0,out&0xffffffff)
  u.reg_write(UC_ARM64_REG_PC,u.reg_read(UC_ARM64_REG_LR))
 def run(self,dt=1.,preferred=0):
  self.calls=0;before={}
  for j in range(19,30):
   value=0x1234000000000000+j;self.u.reg_write(globals()[f'UC_ARM64_REG_X{j}'],value);before[j]=value
  self.u.reg_write(UC_ARM64_REG_X18,0x88776655)
  for j in range(8,16):self.u.reg_write(UC_ARM64_REG_Q0+j,((j+200)<<64)|(j+100))
  self.u.reg_write(UC_ARM64_REG_SP,self.top);self.u.reg_write(UC_ARM64_REG_LR,self.stop)
  self.u.reg_write(UC_ARM64_REG_X0,self.state);self.u.reg_write(UC_ARM64_REG_W1,preferred)
  self.u.reg_write(UC_ARM64_REG_S0,struct.unpack('<I',struct.pack('<f',dt))[0])
  self.u.emu_start(self.base+ENTRY,self.stop+4,count=3000)
  assert self.u.reg_read(UC_ARM64_REG_PC)==self.stop
  assert self.u.reg_read(UC_ARM64_REG_SP)==self.top
  assert self.u.reg_read(UC_ARM64_REG_X18)==0x88776655
  for j,v in before.items():assert self.u.reg_read(globals()[f'UC_ARM64_REG_X{j}'])==v,('GPR',j)
  for j in range(8,16):assert self.u.reg_read(UC_ARM64_REG_D0+j)==j+100,('SIMD',j)
  assert not self.badwrites,self.badwrites
  return self.u.reg_read(UC_ARM64_REG_W0),struct.unpack('<ff',self.u.mem_read(self.state,8))
def check(name,base,fn):fn(Case(base));results.append({'name':name,'base':hex(base)})
def close(a,b):assert math.isclose(a,b,rel_tol=2e-6,abs_tol=2e-7),(a,b)
def warm(c):assert c.run()==(0,(0.,0.));c.sample+=1
def mode(c,style,preferred):
 c.styles={0:0,32:0};c.styles[preferred]=style
 assert c.run(preferred=preferred)==(0,(0.,0.));c.sample=2
 ok,(yaw,pitch)=c.run(preferred=preferred);assert ok==1
 close(pitch,f32(f32(1.)*f32(.13333334028720856)))
 close(yaw,(2 if style==2 else 3)*f32(.20943951606750488)*(1 if style==2 else 1.5))
 assert c.read32(c.state+0x10)==(0x101 if style==4 else 0x100)
 assert c.run(preferred=preferred)==(0,(0.,0.))
def invalid_rate(c,axes):
 warm(c);c.axes=axes;assert c.run()==(0,(0.,0.))
def transition(c):
 warm(c);assert c.run()[0]==1;c.styles={0:4,32:0};c.sample+=1
 assert c.run()==(0,(0.,0.));assert ('stop',0x100) in c.events
 assert ('start',0x101) in c.events;c.sample+=1;assert c.run()[0]==1
def disconnected(c):
 warm(c);c.styles={0:0,32:0};assert c.run()==(0,(0.,0.))
 assert ('stop',0x100) in c.events and c.read32(c.state+0x14)==0
 c.styles={0:1,32:0};c.sample+=1;assert c.run()==(0,(0.,0.))
def handles_fail(c,count):
 c.count=count;assert c.run()==(0,(0.,0.));assert c.read32(c.state+0x14)==0
 assert not any(e[0]=='start' for e in c.events)
def attr(c):
 warm(c);c.attributes=0;assert c.run()==(0,(0.,0.));c.attributes=1;c.sample=0;assert c.run()==(0,(0.,0.))
def deadzone(c):
 warm(c);c.axes=(0.0001,0.,-0.0001);assert c.run()==(1,(0.,0.))
def signed(c):
 warm(c);c.axes=(-1.,-2.,-3.);ok,(yaw,pitch)=c.run();assert ok==1 and yaw<0 and pitch<0
def boundary(c):
 warm(c);c.axes=(8.,8.,-8.);assert c.run(4.)[0]==1
def fallback(c):
 c.styles={0:0,32:2}
 assert c.run(preferred=0)==(0,(0.,0.))
 assert c.events[:2]==[('style',0),('style',32)]
 assert c.read32(c.state+8)==32
 c.sample=2;assert c.run(preferred=0)[0]==1
def clears_previous(c):
 warm(c);assert c.run()[0]==1
 for dt in (0.,float('nan'),float('inf')):
  assert c.run(dt)==(0,(0.,0.))
def scales_dt(c):
 warm(c);ok,(yaw,pitch)=c.run(.5);assert ok==1
 close(yaw,f32(f32(f32(3)*f32(.20943951606750488))*.5)*1.5)
 close(pitch,f32(f32(1)*f32(.13333334028720856))*.5)
for base in (0x100000,0x7100000000):
 for style in (1,2,4):
  for preferred in (0,32):check(f'mode-{style}-id-{preferred}',base,lambda c,s=style,p=preferred:mode(c,s,p))
 check('fallback-to-other-id',base,fallback)
 check('style-transition',base,transition);check('disconnect-reconnect',base,disconnected)
 for count in (0,2,-1):check(f'bad-fullkey-handle-count-{count}',base,lambda c,n=count:handles_fail(c,n))
 for dt in (0.,-1.,5.,float('nan'),float('inf'),float('-inf')):
  check('invalid-dt-'+str(dt),base,lambda c,t=dt:(lambda r: (_ for _ in ()).throw(AssertionError(r)) if r!=(0,(0.,0.)) or c.events else None)(c.run(t)))
 for v in (8.1,-8.1,float('nan'),float('inf'),float('-inf')):
  check('invalid-pitch-'+str(v),base,lambda c,v=v:invalid_rate(c,(v,0.,0.)))
  check('invalid-yaw-'+str(v),base,lambda c,v=v:invalid_rate(c,(0.,0.,v)))
 check('invalid-attributes-zero-sample',base,attr);check('deadzone',base,deadzone)
 check('axis-signs',base,signed);check('dt-rate-boundary',base,boundary)
 check('bad-dt-clears-previous-output',base,clears_previous)
 check('fractional-dt-scales-output',base,scales_dt)
report={'passed':True,'cases':len(results),'results':results,'code_bytes':len(code),'entry':hex(ENTRY),'end_exclusive':hex(ENTRY+len(code)),'source_sha256':hashlib.sha256((O/'gyro-sdk.S').read_bytes()).hexdigest(),'code_sha256':hashlib.sha256(code).hexdigest(),'limitations':['Actual helper instructions executed; SDK/HID services stubbed, no sensor hardware or IPC','Single producer contract; no concurrency proof','No native main aim consumer or integrated P3 execution tested here']}
(O/'gyro-sdk-results.json').write_text(json.dumps(report,indent=2))
print(json.dumps({k:v for k,v in report.items() if k!='results'},indent=2))
