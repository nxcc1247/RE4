"""Real main bridge + SDK sampler + five consumer shims; HID services stubbed."""
from pathlib import Path
import contextlib,hashlib,importlib.util,io,json,math,struct,sys
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from unicorn.arm64_const import *
O=Path(__file__).resolve().parent;ENTRY=0x655850
INTEGRATED='--integrated' in sys.argv
PREFIX='gyro-integrated-main' if INTEGRATED else 'gyro-main'
spec=importlib.util.spec_from_file_location('sdk_harness',O/'gyro-sdk-test.py');sdk=importlib.util.module_from_spec(spec)
with contextlib.redirect_stdout(io.StringIO()):spec.loader.exec_module(sdk)
resolver_delta=json.loads((O/'integrated-main-symbols.json').read_text())['rtld_resolver_sdk_delta']
lines=[f'.equ rtld_resolver_sdk_delta,{resolver_delta}'];symbols={};pc=ENTRY
for raw in (O/'gyro-main.S').read_text().splitlines():
 s=raw.split('//',1)[0].strip()
 if not s:continue
 if ':' in s:k,s=s.split(':',1);symbols[k]=pc;lines.append(k+':');s=s.strip()
 if s:lines.append(s);pc+=4*len(s[6:].split(',')) if s.startswith('.word ') else 4
code=bytes(Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN).asm('\n'.join(lines),addr=ENTRY)[0])
assert len(code)==pc-ENTRY
sdk_image=sdk.code;sub_image=None;source_names=['gyro-main.S','gyro-sdk.S']
if INTEGRATED:
 source_names=['shared-main.S', 'camera-p3.S', 'framing-main.S', 'pitch-mainbridge.S', 'bridges-main.S', 'gyro-main.S', 'gyro-sdk.S', 'input-sdk.S', 'pitch-sdk.S', 'follow-sdk-bridge.S', 'aim-subsdk.S', 'moving-aim.S', 'follow-subsdk.S']
 code=(O/'integrated-main.bin').read_bytes();symbols=json.loads((O/'integrated-main-symbols.json').read_text())
 sdk_image=(O/'integrated-sdk.bin').read_bytes();sdk_symbols=json.loads((O/'integrated-sdk-symbols.json').read_text())
 sub_image=(O/'integrated-subsdk0.bin').read_bytes();sub_symbols=json.loads((O/'integrated-subsdk0-symbols.json').read_text())
 assert sdk_symbols['sdk_input']==sdk.ENTRY+516 and sub_symbols['aim_dispatch']==0x3418cc
 assert len(code)<=1968 and len(sdk_image)<=1696 and len(sub_image)<=1848
 pc=ENTRY+len(code)
(O/(PREFIX+'-code.bin')).write_bytes(code);(O/(PREFIX+'-symbols.json')).write_text(json.dumps(symbols,indent=2))
cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
(O/(PREFIX+'-disassembly.txt')).write_text('\n'.join(f'{i.address:08X} {i.mnemonic} {i.op_str}' for i in cs.disasm(code,ENTRY)))
original=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
assert hashlib.sha256(original).hexdigest()=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
expected={0x25fb78:('bl','#0x25f680'),0x33e304:('fadd','s4, s5, s3'),0x33e3c0:('ldr','s7, [x19, #0x524]'),0x33e3d8:('str','s1, [x19, #0x524]'),0x33e888:('fadd','s5, s7, s5'),0x33e918:('str','s2, [x19, #0xb4]')}
for address,expected_insn in expected.items():
 i=list(cs.disasm(original[address:address+4],address))[0];assert (i.mnemonic,i.op_str)==expected_insn
evidence=[]
for address in expected:
 evidence.append('\n'.join(f'{i.address:08X} {i.mnemonic} {i.op_str}' for i in cs.disasm(original[address-8:address+20],address-8)))
scratch={'x16','x17','w16','w17',*(f'{p}{n}' for p in ('s','d','q','v') for n in range(28,32))}
hits=[]
for i in cs.disasm(original[0x33df80:0x33ee40],0x33df80):
 words=i.op_str.replace(',',' ').split()
 if any(w.split('.')[0] in scratch for w in words):hits.append((hex(i.address),i.mnemonic,i.op_str))
assert not hits,hits
(O/'gyro-main-evidence.txt').write_text('Original source SHA256 verified. No x16/x17 or v28..v31 operands in original [33DF80,33EE40). This bounded scan covers common and alternate aim bodies.\n\n'+'\n\n'.join(evidence))
def reg(n):return globals()[f'UC_ARM64_REG_X{n}']
def f32(x):return struct.unpack('<f',struct.pack('<f',x))[0]
def close(a,b):assert math.isclose(a,b,rel_tol=3e-6,abs_tol=3e-7),(a,b)
results=[]
RETURNS={'gyro_pitch':0x33e308,'gyro_yaw':0x33e3c4,'gyro_overflow':0x33e3dc,'gyro_alt_pitch':0x33e88c,'gyro_alt_yaw':0x33e91c}
class MainCase(sdk.Case):
 def __init__(self,main):
  self.main=main;self.sub=main+0x10000000
  super().__init__(main+0x20000000)
  self.state=main+0xb2c780;self.player=main+0x2400000;self.g=main+0x2410000;self.stop=main+0x2500000
  for offset,size in [(0x654000,0x3000),(0x25f000,0x2000),(0x33e000,0x1000),(0xb1a000,0x1000),(0xb24000,0x2000),(0xb2c000,0x1000),(0x1131000,0x1000),(0x113b000,0x1000),(0x113e000,0x1000),(0x124e000,0x1000),(0x2400000,0x1000),(0x2410000,0x6000),(0x2500000,0x1000),(0x2510000,0x1000),(0x2520000,0x1000)]:self.u.mem_map(main+offset,size)
  self.u.mem_map(self.sub+0x341000,0x1000)
  self.u.mem_write(main+ENTRY,code)
  self.u.mem_write(self.base+sdk.ENTRY,sdk_image)
  self.u.mem_write(self.sub+0x3418c8,struct.pack('<I',0x334d5243))
  if sub_image:self.u.mem_write(self.sub+0x3418c8,sub_image)
  self.u.mem_write(main+0xb25158,struct.pack('<Q',main+0x653c40))
  self.u.mem_write(main+0xb255b0,struct.pack('<Q',main+0x653c40))
  self.u.mem_write(main+0xb1ae08,struct.pack('<Q',self.g))
  self.u.mem_write(main+0x113e05c,struct.pack('<I',1))
  self.u.mem_write(self.g+0xa4,struct.pack('<f',1.))
  self.u.mem_write(main+0xb2c740,b'\xa5'*64)
  for x in (0x25f680,0x654540,0x654df0):self.u.mem_write(main+x,bytes.fromhex('c0035fd6'))
  self.original_result=0x123456789abc;self.resolved=[];self.consumer_return=None;self.input_mode=False
 def write(self,u,access,address,size,value,data):
  allowed=(self.top-0xd0<=address and address+size<=self.top) or (self.state<=address and address+size<=self.state+48)
  allowed=allowed or (hasattr(self,'player') and any(a<=address and address+size<=a+4 for a in (self.player+0xb4,self.player+0x524)))
  if getattr(self,'input_mode',False):
   allowed=allowed or (self.state-64<=address and address+size<=self.state+128) or (self.main+0x2510000<=address and address+size<=self.main+0x2530000)
   allowed=allowed or (size==4 and address in (self.main+0xb2c804,self.main+0xb2c82c))
  if not allowed:self.badwrites.append((hex(address),size))
 def clobber(self,value):
  for j in range(18):self.u.reg_write(reg(j),0xabcd0000+j)
  for j in list(range(8))+list(range(16,32)):self.u.reg_write(UC_ARM64_REG_Q0+j,0x112233445566778899aabbccddeeff00)
  self.u.reg_write(UC_ARM64_REG_X0,value);self.u.reg_write(UC_ARM64_REG_PC,self.u.reg_read(UC_ARM64_REG_LR))
 def hook(self,u,a,size,data):
  if self.consumer_return and a==self.consumer_return:u.emu_stop();return
  if a==self.main+0x25f680:self.resolved.append('original');self.clobber(self.original_result);return
  if a==self.main+0x654540:
   assert self.read32(u.reg_read(UC_ARM64_REG_X0))==0
   self.resolved.append('style-plt');u.mem_write(self.main+0xb25158,struct.pack('<Q',self.base+0x2d1bd0));self.clobber(1);return
  if a==self.main+0x654df0:
   self.resolved.append('movie-plt');u.mem_write(self.main+0xb255b0,struct.pack('<Q',self.sub+0x1288e0));self.clobber(42);return
  if a==self.main+0x654090:
   f=lambda j:struct.unpack('<f',struct.pack('<I',u.reg_read(UC_ARM64_REG_S0+j)))[0]
   value=math.atan2(f(0),f(1));self.clobber(0)
   u.reg_write(UC_ARM64_REG_S0,struct.unpack('<I',struct.pack('<f',value))[0]);return
  super().hook(u,a,size,data)
 def prepare(self):
  self.calls=0;self.badwrites=[]
  for j in range(31):self.u.reg_write(reg(j),0x1111222200000000+j)
  for j in range(32):self.u.reg_write(UC_ARM64_REG_Q0+j,(0x123456789abcdef0<<64)|(j+100))
  self.u.reg_write(UC_ARM64_REG_LR,self.stop);self.u.reg_write(UC_ARM64_REG_SP,self.top)
 def poll(self):
  self.consumer_return=None;self.prepare()
  before={j:self.u.reg_read(reg(j)) for j in range(18,30)}
  self.u.emu_start(self.main+symbols['gyro_poll'],self.stop+4,count=5000)
  assert self.u.reg_read(UC_ARM64_REG_PC)==self.stop
  assert self.u.reg_read(UC_ARM64_REG_X0)==self.original_result
  assert self.u.reg_read(UC_ARM64_REG_SP)==self.top
  for j,v in before.items():assert self.u.reg_read(reg(j))==v,('poll callee',j)
  for j in range(8,16):assert self.u.reg_read(UC_ARM64_REG_D0+j)==j+100
  assert bytes(self.u.mem_read(self.main+0xb2c740,64))==b'\xa5'*64
  assert not self.badwrites,self.badwrites
  return struct.unpack('<ff',self.u.mem_read(self.state,8))
 def input(self,mode):
  self.prepare();self.input_mode=True;self.consumer_return=self.main+0x260aa0
  mid=self.main+0x2510000;final=self.main+0x2520000
  self.u.mem_write(self.state-64,bytes(64));self.u.mem_write(mid,struct.pack('<ii',0,63));self.u.mem_write(final+0x10,struct.pack('<QQ',0x40,0x81))
  self.u.mem_write(self.main+0x113b398,struct.pack('<Q',self.player if mode=='normal' else 0))
  if mode=='normal':
   self.u.mem_write(self.player+0x114,bytes(4));self.u.mem_write(self.player+0xb4,struct.pack('<f',.2))
   self.u.mem_write(self.main+0x113176c,b'\x0a');self.u.mem_write(self.main+0x124ec50,struct.pack('<Q',0x81))
   self.u.mem_write(self.g+0x14c,struct.pack('<ffffff',0.,0.,0.,0.,0.,1.))
   self.u.mem_write(self.state-64+4,struct.pack('<IQ',1,self.player))
  self.u.reg_write(UC_ARM64_REG_X19,mid);self.u.reg_write(UC_ARM64_REG_X24,final);self.u.reg_write(UC_ARM64_REG_X8,0x81)
  self.u.reg_write(UC_ARM64_REG_FPCR,0);self.u.reg_write(UC_ARM64_REG_FPSR,0x08000000)
  self.u.emu_start(self.main+symbols['input_hook'],self.consumer_return+4,count=5000)
  assert self.u.reg_read(UC_ARM64_REG_PC)==self.consumer_return
  assert self.u.reg_read(UC_ARM64_REG_X8)==(0xc1 if mode=='normal' else 0x81) and self.u.reg_read(UC_ARM64_REG_X9)==0x40, 'R3 retains the prior L3 sprint latch only in normal movement'
  assert self.u.reg_read(UC_ARM64_REG_X19)==mid and self.u.reg_read(UC_ARM64_REG_X24)==final
  assert self.u.reg_read(UC_ARM64_REG_SP)==self.top and self.u.reg_read(UC_ARM64_REG_FPCR)==0 and self.u.reg_read(UC_ARM64_REG_FPSR)==0x08000000
  assert self.read32(self.state-64)==0 and not self.badwrites,self.badwrites
  if mode=='normal':close(struct.unpack('<f',self.u.mem_read(self.player+0xb4,4))[0],.15)
 def consumer(self,name,delta,active=1,vanilla=.95):
  self.prepare();self.consumer_return=self.main+RETURNS[name]
  self.u.reg_write(UC_ARM64_REG_X19,self.player)
  self.u.mem_write(self.state,struct.pack('<ff',delta,delta))
  self.u.mem_write(self.state+0x14,struct.pack('<I',active))
  self.u.mem_write(self.player+0xb4,struct.pack('<f',2.5));self.u.mem_write(self.player+0x524,struct.pack('<f',.125))
  valid=bool(active) and math.isfinite(delta) and abs(delta)<=16
  d=f32(delta) if valid else 0.
  values={1:.25,2:2.5,3:.25,4:0.,5:.25,7:.5,9:1.}
  if name=='gyro_overflow':values[1]=f32(vanilla+d)
  for j,v in values.items():self.u.reg_write(UC_ARM64_REG_S0+j,struct.unpack('<I',struct.pack('<f',v))[0])
  before=[self.u.reg_read(reg(j)) for j in range(31)];qb=[self.u.reg_read(UC_ARM64_REG_Q0+j) for j in range(32)]
  self.u.emu_start(self.main+symbols[name],self.consumer_return+4,count=500)
  assert self.u.reg_read(UC_ARM64_REG_PC)==self.consumer_return
  assert self.u.reg_read(UC_ARM64_REG_SP)==self.top and not self.badwrites
  for j,v in enumerate(before):
   if j not in (16,17):assert self.u.reg_read(reg(j))==v,(name,'GPR',j)
  changed={'gyro_pitch':(3,4),'gyro_yaw':(1,7),'gyro_overflow':(1,),'gyro_alt_pitch':(5,),'gyro_alt_yaw':(2,)}[name]
  for j,v in enumerate(qb):
   if j not in (*changed,28,29,30,31):assert self.u.reg_read(UC_ARM64_REG_Q0+j)==v,(name,'Q',j)
  def s(j):return struct.unpack('<f',struct.pack('<I',self.u.reg_read(UC_ARM64_REG_S0+j)))[0]
  def m(a):return struct.unpack('<f',self.u.mem_read(a,4))[0]
  if name=='gyro_pitch':close(s(4),f32(.25+f32(.25+d)))
  elif name=='gyro_alt_pitch':close(s(5),f32(.5+f32(.25+d)))
  elif name=='gyro_yaw':close(s(1),f32(.25+d));close(s(7),.125)
  elif name=='gyro_alt_yaw':close(m(self.player+0xb4),f32(2.5+d))
  else:
   incoming=f32(vanilla+d)
   if valid and d:
    raw=f32(incoming-d);lo=f32(-.800000011920929)
    inside=f32(min(max(incoming,lo),1.)-min(max(raw,lo),1.))
    body=f32(2.5+f32(d-inside));relative=f32(raw+inside)
   else:body=2.5;relative=incoming
   close(m(self.player+0xb4),body);close(m(self.player+0x524),relative)
  assert bytes(self.u.mem_read(self.main+0xb2c740,64))==b'\xa5'*64
for main in (0x100000,0x7100000000):
 for sdk_present in (True,False):
  for sub_present in (True,False):
   c=MainCase(main)
   if not sdk_present:c.u.mem_write(c.base+sdk.ENTRY,b'\0'*8)
   if not sub_present:c.u.mem_write(c.sub+0x3418c8,b'\0'*4)
   assert c.poll()==(0.,0.)
   ptrs=struct.unpack('<QQ',c.u.mem_read(c.state+0x20,16))
   assert ptrs==(c.base+sdk.ENTRY if sdk_present else 0,c.sub+0x3418cc if sub_present else 0)
   c.sample=2;out=c.poll()
   assert (out[0]!=0 and out[1]!=0) if sdk_present else out==(0.,0.)
   assert c.resolved.count('style-plt')==(1 if sdk_present else 2)
   assert c.resolved.count('movie-plt')==(1 if sub_present else 2)
   results.append(f'bridge/sdk={sdk_present}/sub={sub_present}/base={main:x}')
 c=MainCase(main);c.poll();c.sample=2;assert c.poll()!=(0.,0.)
 c.u.mem_write(c.main+0xb1ae08,bytes(8));assert c.poll()==(0.,0.)
 results.append(f'bridge-null-G-clears-output/{main:x}')
 c=MainCase(main)
 for name in RETURNS:
  for active in (0,1):
   for delta in (-10.,-1.,-.2,0.,.2,1.,10.,float('nan'),float('inf'),float('-inf'),17.,-17.):
    c.consumer(name,delta,active);results.append(f'{name}/{delta}/active={active}/{main:x}')
 c.consumer('gyro_overflow',-.2,1,vanilla=-.75);results.append(f'asymmetric-negative-limit/{main:x}')
 if INTEGRATED:
  c=MainCase(main);c.input('missing');results.append(f'input-before-resolver-falls-back/{main:x}')
  c=MainCase(main);c.poll();c.input('gated');results.append(f'poll-resolves-sdk-input-gated-return/{main:x}')
  c=MainCase(main);c.poll();c.input('normal');results.append(f'poll-resolves-sdk-input-normal-p2-turn/{main:x}')
report={'passed':True,'cases':len(results),'results':results,'main_code_bytes':len(code),'poll_bytes':symbols['gyro_pitch']-symbols['gyro_poll'],'consumer_bytes':symbols['gyro_sdk_signature']-symbols['gyro_pitch'],'literal_bytes':pc-symbols['gyro_sdk_signature'],'source_sha256':hashlib.sha256((O/'gyro-main.S').read_bytes()).hexdigest(),'code_sha256':hashlib.sha256(code).hexdigest(),'limitations':['Actual bridge, sampler and five shims execute; SDK/HID and original main poll calls stubbed','No hardware/actual lazy binder execution; no original full aiming routine integration','Single producer/cached-module-pointer contract; code not hot-unloaded during process']}
report.update(integrated=INTEGRATED,sdk_bytes=len(sdk_image),subsdk_bytes=len(sub_image or b''),source_hashes={n:hashlib.sha256((O/n).read_bytes()).hexdigest() for n in source_names})
(O/(PREFIX+'-results.json')).write_text(json.dumps(report,indent=2))
print(json.dumps({k:v for k,v in report.items() if k!='results'},indent=2))
