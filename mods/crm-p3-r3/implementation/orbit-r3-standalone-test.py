"""Relocation/ABI equivalence for standalone R3 orbit; no game/device mutation."""
from pathlib import Path
import hashlib,json,math,struct,sys
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_MEM_WRITE
from unicorn.arm64_const import *
O=Path(__file__).parent
DATA=0x200000
def sha(v):return hashlib.sha256(v).hexdigest()
def f32(x):return struct.unpack('<f',struct.pack('<f',x))[0]
def bits(x):return struct.unpack('<I',struct.pack('<f',x))[0]
def source(name):return '\n'.join(l.split('//')[0] for l in (O/name).read_text().splitlines())
raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
assert sha(raw)=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
class Run:
 def __init__(self,entry,standalone):
  self.entry=entry;self.stop=entry+0x800;self.standalone=standalone
  s=source('orbit-r3-standalone.S') if standalone else f'.equ camera_pose_done,{self.stop}\n.equ camera_follow,{self.stop}\n'+source('orbit-r3-framing.S')
  self.code=bytes(Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN).asm(s,addr=entry)[0])
  self.u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);self.u.mem_map(entry,0x1000);self.u.mem_map(DATA,0x1000)
  self.u.mem_write(entry,self.code);self.writes=[]
  self.u.hook_add(UC_HOOK_MEM_WRITE,lambda u,a,p,n,v,d:self.writes.append((p,n)))
 def run(self,row,p,valid):
  u=self.u;payload=struct.pack('<11f',*row);u.mem_write(DATA,payload+b'CANARY!!');self.writes=[]
  regs={}
  for i in range(31):
   v=DATA if i==23 else self.stop if i==30 else 0x1234000000000000+i
   u.reg_write(globals()[f'UC_ARM64_REG_X{i}'],v);regs[i]=v
  for i in range(32):u.reg_write(globals()[f'UC_ARM64_REG_Q{i}'],0xFEEDBEEF123456780000000000000000+i)
  u.reg_write(UC_ARM64_REG_S0,bits(p));u.reg_write(UC_ARM64_REG_SP,0x300000)
  u.emu_start(self.entry,self.stop,count=200)
  assert u.reg_read(UC_ARM64_REG_PC)==self.stop
  if self.standalone:assert u.reg_read(UC_ARM64_REG_W0)==int(valid)
  for i,v in regs.items():
   if i not in ((0,9,16,17) if self.standalone else (9,16,17)):
    assert u.reg_read(globals()[f'UC_ARM64_REG_X{i}'])==v,('x',i)
  for i in range(8,32):assert u.reg_read(globals()[f'UC_ARM64_REG_Q{i}'])==0xFEEDBEEF123456780000000000000000+i
  assert u.reg_read(UC_ARM64_REG_SP)==0x300000
  out=bytes(u.mem_read(DATA,44));assert bytes(u.mem_read(DATA+44,8))==b'CANARY!!'
  if valid:
   assert out[12:24]==out[24:36] and out[36:]==payload[36:]
   assert all(DATA<=a and a+n<=DATA+36 for a,n in self.writes)
  else:assert out==payload and not self.writes
  return out
inline=Run(0x100000,False)
runners=[Run(0x700000,True),Run(0x7100000000,True)]
count=0
for base,n in ((0xAE2AB0,15),(0xAE3C38,5)):
 for g in range(n):
  rows=[list(struct.unpack_from('<11f',raw,base+g*0x108+i*44)) for i in range(3)]
  for p in (-1.,-.9,-.5,-.01,-0.,.01,.5,.9,1.):
   edge=rows[0 if p>=0 else 2]
   row=[f32(a*(1-abs(p))+b*abs(p)) for a,b in zip(rows[1][:9],edge[:9])]+rows[1][9:]
   for yaw in (-math.pi,-1.2,0.,.8,math.pi):
    s,c=math.sin(yaw),math.cos(yaw);q=row.copy()
    for i in (0,3,6):q[i],q[i+2]=f32(row[i]*c+row[i+2]*s),f32(-row[i]*s+row[i+2]*c)
    expected=inline.run(q,p,True)
    for r in runners:assert r.run(q,p,True)==expected;count+=1
nominal=list(struct.unpack_from('<11f',raw,0xAE2ADC))
bad=[(nominal,p) for p in (math.nan,math.inf,-math.inf,1.0001,-1.0001)]
bad.extend((r,0.) for r in (nominal[:6]+nominal[:3]+nominal[9:],[math.nan]+nominal[1:],[math.inf]+nominal[1:],[1e30]+nominal[1:]))
for row,p in bad:
 expected=inline.run(row,p,False)
 for r in runners:assert r.run(row,p,False)==expected;count+=1
assert len(runners[0].code)==220
assert runners[0].code==runners[1].code,'Unexpected address dependency'
code=runners[0].code
insns=list(Cs(CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN).disasm(code[:-16],runners[0].entry))
for i in insns:
 assert i.mnemonic not in ('bl','blr','br')
 if i.mnemonic.startswith('b.') or i.mnemonic in ('b','cbz','cbnz','tbz','tbnz'):
  target=int(i.op_str.rsplit('#',1)[1],16)
  assert runners[0].entry<=target<runners[0].entry+len(code)-16
(O/'orbit-r3-standalone.bin').write_bytes(code)
(O/'orbit-r3-standalone.asm.txt').write_text('\n'.join(f'{i.address:010X} {i.bytes.hex()} {i.mnemonic} {i.op_str}' for i in insns)+'\n')
result={'passed':True,'code_bytes':len(code),'inline_bytes':len(inline.code),'standalone_executions':count,'placements':[hex(r.entry) for r in runners],
 'byte_identical_outputs':True,'position_independent_identical_code':True,'valid_return':1,'invalid_return':0,'invalid_cases_each_placement':len(bad),
 'source_sha256':sha((O/'orbit-r3-standalone.S').read_bytes()),'code_sha256':sha(code),'test_sha256':sha(Path(__file__).read_bytes()),
 'scope':'20 original pose tables x 9 blend values x 5 horizontal yaws, two code placements; representative invalids; exact comparison with previously tested inline helper',
 'abi':'x23 offsets,s0 usedBlend; writes w0 return; clobbers x9/x16/x17,s0..7,NZCV; all other GPR/SIMD, SP and LR preserved',
 'limits':'Relocation and ABI check only. See separate native collision and 39192-case geometry reports; no hardware/real-room guarantee.'}
(O/'orbit-r3-standalone-results.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
