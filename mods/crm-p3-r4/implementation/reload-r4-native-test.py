"""Owned R4 gate/camera/sprint/native-completion evidence; no shared builds."""
from pathlib import Path
import hashlib,importlib.util,itertools,json,math,struct,sys
O=Path(__file__).resolve().parent;R3=O.parent/'crm-p3-r3'
sys.path[:0]=[str(O),r'D:\RE4\work\codex\pydeps']
from asm_util import assemble
from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as R
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
spec=importlib.util.spec_from_file_location('r4_original_support',R3/'reload-native-test.py');n=importlib.util.module_from_spec(spec);spec.loader.exec_module(n)
gate,gs=assemble([(O/'reload-r4-gate-candidate.S').read_text()],0x1830000)
cam,cs=assemble([(O/'reload-r4-camera-candidate.S').read_text()],0x1831000,{'crm_gate':0x1830000})
sprint,sp=assemble([(O/'sprint-r4-owner-candidate.S').read_text()],0x1832000,{'sprint_r4_deadzone_squared':0})
branch=lambda a,b:struct.pack('<I',0x94000000|(((b-a)//4)&0x3ffffff))

desc=bytearray()
for phase,sub,held,owned in itertools.product(range(256),range(256),(0,1),(0,1)):
 expected=not held and (phase==4 and sub<=3 or phase==1 and sub==0 and owned)
 desc+=struct.pack('<IBBBB',0x600|(phase<<16)|(sub<<24),held,owned,int(expected),0)
harness,_=assemble(['''
    stp x29,x30,[sp,#-16]!
    mov x28,xzr
gate_loop:
    ldr w8,[x21]
    str w8,[x22,#0x114]
    ldrb w8,[x21,#4]
    lsl x8,x8,#4
    str x8,[x23,#0x18]
    ldrb w8,[x21,#5]
    cmp w8,#0
    csel x8,x22,xzr,ne
    str x8,[x24]
    bl 0x1830000
    cmp x0,#0
    cset w9,ne
    ldrb w8,[x21,#6]
    cmp w8,w9
    b.ne gate_done
    add x28,x28,#1
    add x21,x21,#8
    cmp x21,x25
    b.ne gate_loop
    mov x28,#-1
gate_done:
    mov x0,x28
    ldp x29,x30,[sp],#16
    ret
'''],0x1840000)

class Model(n.Model):
 def __init__(self,b):
  super().__init__(b);self.owner=b+0xb2c768;self.mid=b+0x124e9c8;self.axes=b+0x1850000
  self.u.mem_write(b+0x1830000,gate);self.u.mem_write(b+0x1831000,cam);self.u.mem_write(b+0x1832000,sprint)
  self.u.mem_write(b+0x19b70,branch(0x19b70,0x1831000));self.u.mem_write(b+0x19bd4,branch(0x19bd4,0x1831000))
  for a in (0xb25db0,0xb27160):self.put(b+a,'Q',b+struct.unpack_from('<Q',n.raw,a)[0])
  self.put(b+0xaf65a8,'I',30);self.put(b+0x127cbfc,'b',1);self.put(b+0x11c7d90,'Q',0xffffffffffffffff)
  self.put(b+0xb25f08,'Q',b+0x1860000);self.put(b+0xb25f10,'Q',b+0x1870000)
  for a in (0xb097a0,0xb097a8,0xb097c0):self.put(b+a,'Q',b+struct.unpack_from('<Q',n.raw,a)[0])
  self.ready_hook=self.u.hook_add(UC_HOOK_CODE,self.ready_boundary)
 def ready_boundary(self,u,pc,size,data):
  if pc-self.b in (0x33df80,0x3183f0):
   self.calls['ready_boundary_'+hex(pc-self.b)]=self.calls.get('ready_boundary_'+hex(pc-self.b),0)+1
   u.reg_write(R.UC_ARM64_REG_X0,self.p)
   u.reg_write(R.UC_ARM64_REG_PC,u.reg_read(R.UC_ARM64_REG_LR))
 def free(self):return self.call(0x1830000)==self.p
 def runbit(self,qualified,axes,previous,current,oldraw,raw,owner,allow_start=True):
  self.u.mem_write(self.axes,struct.pack('<ii',*axes));self.u.mem_write(self.mid+0x10,struct.pack('<II',oldraw,raw))
  self.put(self.pad+0x10,'Q',previous);self.put(self.pad+0x18,'Q',current);self.put(self.owner,'Q',owner)
  args=(self.p if qualified else 0,self.axes,self.pad,current,self.owner,self.mid,int(allow_start))
  for i,v in enumerate(args):self.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),v)
  for i in range(18,30):self.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),0x123400+i)
  for i in range(32):self.u.reg_write(getattr(R,f'UC_ARM64_REG_Q{i}'),(0xABCD+i)<<64|i)
  self.u.reg_write(R.UC_ARM64_REG_FPCR,0);self.u.reg_write(R.UC_ARM64_REG_FPSR,0x9f)
  result=self.call(0x1832000)
  for i in range(18,30):assert self.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}'))==0x123400+i
  for i in range(32):assert self.u.reg_read(getattr(R,f'UC_ARM64_REG_Q{i}'))==(0xABCD+i)<<64|i
  assert self.u.reg_read(R.UC_ARM64_REG_FPCR)==0 and self.u.reg_read(R.UC_ARM64_REG_FPSR)==0x9f
  # Preserve original full edge/repeat processing, including its epilogue.
  self.put(self.pad+0x18,'Q',result)
  self.u.reg_write(R.UC_ARM64_REG_X8,result);self.u.reg_write(R.UC_ARM64_REG_X9,previous)
  self.u.reg_write(R.UC_ARM64_REG_X19,self.mid);self.u.reg_write(R.UC_ARM64_REG_X24,self.pad);self.u.reg_write(R.UC_ARM64_REG_SP,self.stack)
  self.u.emu_start(self.b+0x260aa0,self.b+0x260d70,count=20000)
  assert self.get(self.pad+0x10,'Q')==result and self.get(self.pad+0x20,'Q')==result&~previous and self.get(self.pad+0x28,'Q')==previous&~result
  return result,self.get(self.owner,'Q')
 def camera_select(self):
  self.put(self.q+0x1a0,'Q',0xAAA0000);self.put(self.q+0x1a8,'Q',0xBBB0000)
  self.put(self.q+0x270,'f',-.8);self.put(self.q+0x274,'f',.9)
  self.put(self.b+0x1265a08,'f',.375);self.put(self.b+0x12661c4,'f',.375)
  self.put(self.b+0x1265a51,'B',0)
  for off in (8,9,0xc0,0xc1):self.put(self.pad+off,'B',0)
  native=self.call(0x317630,self.p);free=self.free()
  self.u.reg_write(R.UC_ARM64_REG_X19,self.q);self.u.reg_write(R.UC_ARM64_REG_SP,self.stack)
  self.u.emu_start(self.b+0x19b64,self.b+0x19cc4,count=3000)
  assert self.u.reg_read(R.UC_ARM64_REG_PC)==self.b+0x19cc4 and self.u.reg_read(R.UC_ARM64_REG_SP)==self.stack
  chase=free or not native
  assert self.get(self.q+0x26c,'B')==(2 if chase else 0)
  assert self.get(self.q+0x1b0,'Q')==(0xBBB0000 if chase else 0xAAA0000)
  if chase:
   factor=self.get(self.b+0x6e8900,'f')
   f32=lambda v:struct.unpack('<f',struct.pack('<f',v))[0]
   assert self.get(self.q+0x270,'f')==f32(f32(-.8)*factor)
   assert self.get(self.q+0x274,'f')==f32(f32(.9)*factor)
  else:assert self.get(self.q+0x274,'f')==0.
  return {'chase':chase,'native_aim_predicate':bool(native),'free_gate':free}

counts={'all_phase_sub_gate':0,'normal_gate':0,'critical_gate':0,'sprint_and_native_continuation':0,'camera_original_path':0,'native_completion':0};transitions=[]
for base in (0x10000000,0x130000000):
 m=Model(base)
 # Remove per-instruction support hooks for bounded pure-GPR exhaustive loop.
 m.u.hook_del(m.code_hook)
 m.u.hook_del(m.ready_hook)
 m.u.mem_write(base+0x1900000,bytes(desc));m.u.mem_write(base+0x1840000,harness)
 for i,v in {21:base+0x1900000,22:m.p,23:m.pad,24:m.owner,25:base+0x1900000+len(desc)}.items():m.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),v)
 m.u.reg_write(R.UC_ARM64_REG_SP,m.stack);m.u.reg_write(R.UC_ARM64_REG_LR,m.stop)
 m.u.emu_start(base+0x1840000,m.stop,count=50000000)
 assert m.u.reg_read(R.UC_ARM64_REG_PC)==m.stop,hex(m.u.reg_read(R.UC_ARM64_REG_PC)-base)
 got=m.u.reg_read(R.UC_ARM64_REG_X0)
 assert got==0xffffffffffffffff,('gate case',got,struct.unpack_from('<IBBBB',desc,got*8))
 counts['all_phase_sub_gate']+=len(desc)//8
 m.code_hook=m.u.hook_add(UC_HOOK_CODE,m.hook)
 m.ready_hook=m.u.hook_add(UC_HOOK_CODE,m.ready_boundary)
 for main,move,held in itertools.product(range(4),range(18),(False,True)):
  m.state(main=main,move=move,phase=0,sub=0,held=held)
  assert m.free()==(main==0 and move<=3 and not held);counts['normal_gate']+=1
 for a,fmt,bad in [(base+0x1265a28,'Q',base+0x31cc64),(m.p+0x938,'Q',0),(m.wc+0x38,'Q',0),(m.p+0x544,'I',2),(m.g+0x1a8,'I',1<<28),(m.g+0x1a8,'I',1<<31),(base+0x113176c,'B',0x11)]+[(m.g+off,'I',1<<bit) for off,mask in ((0x5090,0x14149060),(0x5094,0x1064a002),(0x5098,0x40008000),(0x509c,0x800)) for bit in range(32) if mask&(1<<bit)]:
  for phase,sub in [(4,0),(4,3),(1,0)]:
   m.state(phase=phase,sub=sub,held=False);m.put(m.owner,'Q',m.p);old=m.get(a,fmt);m.put(a,fmt,bad)
   assert not m.free();m.put(a,fmt,old);counts['critical_gate']+=1
 for valid,axes,prev,current,oldraw,raw,ownerkind,allow in itertools.product((False,True),((0,0),(1,0),(0,1),(1024,1024),(0,4096)),(0,0x40,0x40040),(1,0x40041),(0,0x8000),(0,0x8000),range(3),(False,True)):
  m.state(move=1,phase=0,sub=0,held=False)
  owner=(0,m.p,m.p+0x1000)[ownerkind]
  expected=current&~0x40
  if valid and axes!=(0,0) and (allow and (raw&~oldraw)&0x8000 or owner==m.p and prev&0x40):expected|=0x40
  out,who=m.runbit(valid,axes,prev,current,oldraw,raw,owner,allow)
  assert out==expected and who==(m.p if valid else 0),(valid,axes,prev,current,oldraw,raw,owner,allow,out,expected)
  counts['sprint_and_native_continuation']+=1
 for mode,phase,sub,held,owned in itertools.product((0,1),(0,1,2,3,4,6),range(4),(False,True),(False,True)):
  m.state(phase=phase,sub=sub,held=held);m.put(base+0x11c7d68,'I',mode);m.put(m.owner,'Q',m.p if owned else 0)
  m.camera_select();counts['camera_original_path']+=1
 # Original reload completion yields ready0; original ready0 initializes its
 # native layer and calls lower when unheld. No new state fields are written.
 for mode,kind in itertools.product((0,1),('clip_end','recovery_end')):
  sub=1 if kind=='clip_end' else 3
  m.state(phase=4,sub=sub,held=False);m.put(base+0x11c7d68,'I',mode);m.put(m.owner,'Q',m.p)
  m.put(m.p+0x254,'f',0.);m.put(m.p+0x2fc,'f',99. if sub==1 else 0.);m.put(m.p+0x300,'H',100)
  m.put(m.p+0x504,'I',8 if sub==3 else 0);m.put(base+0x1265a08,'f',0.);m.put(base+0x12661c4,'f',0.)
  m.call(0x31d020,m.p);ready=tuple(m.u.mem_read(m.p+0x114,4));assert ready==(0,6,1,0)
  assert m.free() and m.camera_select()['chase']
  run,who=m.runbit(True,(0,4096),0x40041,1,0x100,0,m.p,False);assert run&0x40 and who==m.p
  m.put(m.pad+0x18,'Q',run);m.call(0x31ce30,m.p);lower=tuple(m.u.mem_read(m.p+0x114,4))
  assert lower==(0,0,2,0),(mode,kind,lower)
  assert m.free() and m.get(m.w+0x402,'H')==4
  transitions.append({'base':hex(base),'mode':mode,'completion':kind,'ready':ready,'native_next':lower,'RUN_preserved':True})
  counts['native_completion']+=1

csd=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
ranges=[(0x19b64,0x19cc4),(0x317630,0x317708),(0x31d020,0x31d440),(0x31ce30,0x31cf68),(0x31dbb0,0x31dd90),(0x30db04,0x30db24)]
(O/'reload-r4-native-evidence.asm.txt').write_text('\n'.join(f'{i.address:08X} {i.bytes.hex()} {i.mnemonic} {i.op_str}' for a,z in ranges for i in csd.disasm(n.raw[a:z],a))+'\n')
out={'status':'PASS','counts':counts,'code_bytes':{'full_free_gate':len(gate),'camera_predicate_wrapper':len(cam),'sprint_standalone':len(sprint)},
 'original_main_sha256':hashlib.sha256(n.raw).hexdigest(),'candidate_code_sha256':{'gate':hashlib.sha256(gate).hexdigest(),'camera':hashlib.sha256(cam).hexdigest(),'sprint':hashlib.sha256(sprint).hexdigest()},
 'owner':'main+B2C768, retains centered valid owner, clears invalid owner','analog':'canonical signed4096, magnitude-squared>0','transitions':transitions,
 'native':['original317630','original19B64..19CC4 two row/pitch decisions','original260AA0..260D70','original31D020/31DBB0/31CE30/31DCB0'],
 'boundary_stubs':['Frozen R3 reload support asset/layer/aim-consumer stubs','33DF80 and3183F0 boundary aim/weapon updates for ready completion fixture'],
 'limits':['No hardware or full rendered reload camera','Owner is last valid free-movement player, not proof of every prior engine phase','No change to reload animation/ammo semantics; original motion frozen fixture is used for transition-only cases']}
(O/'reload-r4-native-results.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out,indent=2))
