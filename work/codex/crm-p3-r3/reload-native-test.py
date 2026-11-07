"""R2 independent candidate and actual native reload state-machine tests.
No shared source or integrated build is modified. Animation asset setup and
layered aim consumer are boundary stubs; actual 2B6400/2B7C60 executes its
native pause/freeze early-out. State fields are fixture-controlled animation
times. Native31D020,31DCB0,338230,2D5F40,317630,33CB00 execute unmodified.
"""
from pathlib import Path
import hashlib,itertools,json,math,struct,sys
sys.path[:0]=[r'D:\RE4\work\codex\pydeps',r'D:\RE4\work\codex\crm-p3-r2']
from asm_util import assemble
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn import arm64_const as R
O=Path(__file__).parent;raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
assert hashlib.sha256(raw).hexdigest()=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
code,syms=assemble([(O/'reload-gate-candidate.S').read_text()],0)
def bits(v):return struct.unpack('<I',struct.pack('<f',v))[0]

class Model:
 def __init__(self,b):
  self.b=b;self.u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);u=self.u
  u.mem_map(b,0x1d00000);u.mem_write(b,raw)
  self.p=b+0x1800000;self.g=b+0x1810000;self.wc=b+0x1820000;self.w=b+0x1821000
  self.save=b+0x1822000;self.motion=b+0x1823000;self.pad=b+0x124ec38
  self.entry=b+0x1830000;self.stack=b+0x1c00000;self.stop=b+0x1c10000
  self.q=b+0x11319c0;self.calls={};self.rootwrites=[];self.record=False
  u.mem_write(self.entry,code)
  for a in [0xb25dd0,0xb25da8,0xb25d78,0xb25d88,0xb25da0,0xb25e30,
            0xb27d00,0xb27d78,0xb27e18,0xb27dc0,0xb27e20,0xb27d70]:
   self.put(b+a,'Q',b+struct.unpack_from('<Q',raw,a)[0])
  self.put(b+0x113b398,'Q',self.p);self.put(b+0xb1ae08,'Q',self.g)
  self.put(b+0xb1ae10,'Q',self.save);self.put(self.g+0x58,'Q',self.motion)
  self.put(self.p+0x938,'Q',self.wc);self.put(self.wc+0x38,'Q',self.w)
  self.put(self.w,'Q',b+0xb04fb0)
  self.put(b+0xb05058,'Q',b+0x2d5f40) # actual default gun held virtual
  self.put(b+0x1265a28,'Q',b+0x31cc60)
  self.put(b+0x113176c,'B',0xa);self.put(self.g+0x5034,'B',1)
  self.put(self.g+0x86ff,'B',1) # actual motion engine's frozen early-out
  self.put(self.p+0x348,'f',100);self.put(self.p+0x352,'H',0x300)
  self.put(self.g+0xa4,'f',1);self.put(self.p+0xa4,'f',100)
  self.put(self.p+0xa8,'f',20);self.put(self.p+0xac,'f',-80)
  self.put(self.p+0x300,'H',100);self.put(self.p+0x2fc,'f',0)
  for off in (0x88,0x8c,0x90,0x94,0x98,0x9c,0xa0,0xb4,0xb8,0xbc):self.put(self.motion+off,'I',0x400+off)
  self.code_hook=u.hook_add(UC_HOOK_CODE,self.hook);u.hook_add(UC_HOOK_MEM_WRITE,self.write)
 def put(self,a,f,v):self.u.mem_write(a,struct.pack('<'+f,v))
 def get(self,a,f):return struct.unpack('<'+f,self.u.mem_read(a,struct.calcsize('<'+f)))[0]
 def write(self,u,access,a,n,v,data):
  if self.record and a<self.p+0xb0 and a+n>self.p+0xa4:self.rootwrites.append((hex(u.reg_read(R.UC_ARM64_REG_PC)-self.b),hex(a-self.p),n))
 def hook(self,u,pc,size,data):
  off=pc-self.b
  if off in (0x31d020,0x31dcb0,0x338230,0x2d5f40,0x317630,0x33cb00,0x2b6400,0x2b7c60):
   self.calls[hex(off)]=self.calls.get(hex(off),0)+1
  if off in (0x2b7080,0x318f50,0x318ef0,0x33e6d0,0x315e10,0x338a50):
   self.calls['stub_'+hex(off)]=self.calls.get('stub_'+hex(off),0)+1
   # Asset/motion setup and weapon classification are explicit boundary doubles.
   u.reg_write(R.UC_ARM64_REG_X0,1 if off==0x315e10 else 0)
   if off==0x318ef0:u.reg_write(R.UC_ARM64_REG_S0,bits(0))
   u.reg_write(R.UC_ARM64_REG_PC,u.reg_read(R.UC_ARM64_REG_LR))
 def call(self,off,x0=None,stop=None):
  u=self.u;u.reg_write(R.UC_ARM64_REG_SP,self.stack);u.reg_write(R.UC_ARM64_REG_LR,self.stop)
  if x0 is not None:u.reg_write(R.UC_ARM64_REG_X0,x0)
  self.record=True
  try:u.emu_start(self.b+off,self.stop if stop is None else self.b+stop,count=10000)
  finally:self.record=False
  assert u.reg_read(R.UC_ARM64_REG_PC)==(self.stop if stop is None else self.b+stop)
  if stop is None:assert u.reg_read(R.UC_ARM64_REG_SP)==self.stack
  return u.reg_read(R.UC_ARM64_REG_X0)
 def state(self,main=0,move=6,phase=4,sub=1,held=True,cam=0xa):
  self.put(self.p+0x114,'I',main|(move<<8)|(phase<<16)|(sub<<24))
  self.put(self.pad+0x18,'Q',16 if held else 0);self.put(self.b+0x113176c,'B',cam)
 def gate(self,role=1,producer=False,abi=False):
  u=self.u
  if abi:
   for i in range(4,30):u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),0x330000+i)
   for i in range(32):u.reg_write(getattr(R,f'UC_ARM64_REG_Q{i}'),(0x1234567800000000+i)<<64|i)
  u.reg_write(R.UC_ARM64_REG_X0,role);u.reg_write(R.UC_ARM64_REG_X1,self.b);u.reg_write(R.UC_ARM64_REG_X2,self.p)
  off=syms['reload_candidate_common' if producer else 'reload_candidate_gate']
  result=self.call(self.entry-self.b+off)
  assert result in (0,self.p)
  if result:assert u.reg_read(R.UC_ARM64_REG_X3)==self.g
  assert u.reg_read(R.UC_ARM64_REG_X1)==self.b and u.reg_read(R.UC_ARM64_REG_X2)==self.p
  if abi:
   for i in list(range(4,8))+list(range(12,30)):
    assert u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}'))==0x330000+i,i
   for i in range(32):assert u.reg_read(getattr(R,f'UC_ARM64_REG_Q{i}'))==(0x1234567800000000+i)<<64|i
  return bool(result)

def run():
 gate_cases=0;native=[];camera_cases=[];unheld_exhaustive=0
 for base in (0x10000000,0x130000000):
  m=Model(base)
  # All 65536 phase/sub byte pairs, held RELEASED: exact reload-only exception.
  for phase in range(256):
   for sub in range(256):
    m.state(phase=phase,sub=sub,held=False)
    allowed=phase==4 and sub<=3
    assert m.gate(producer=True)==allowed,(phase,sub,'producer')
    assert m.gate(role=1)==allowed,(phase,sub,'move')
    assert m.gate(role=2)==allowed,(phase,sub,'pointer')
    gate_cases+=3;unheld_exhaustive+=1
  # Held consumer old-state allowlist plus reload, both actual camera paths.
  for role,cam,phase,sub in itertools.product((1,2),(0xa,0x11,0,0x10,0x12),range(7),range(8)):
   m.state(phase=phase,sub=sub,cam=cam)
   allowed=cam in (0xa,0x11) and ((phase==0 and role==2 and sub<=3) or (phase==1 and sub in (0,1,4)) or (phase==2 and sub<=1) or (phase==4 and sub<=3))
   assert m.gate(role)==allowed,(role,cam,phase,sub)
   gate_cases+=1
  # Preserve original normal-move producer rising-aim eligibility.
  for move in range(4):
   m.state(move=move,phase=0,sub=0);assert m.gate(producer=True,abi=True)
   assert not m.gate(role=1) and not m.gate(role=2);gate_cases+=3
  # Unheld reload cannot escape any main/move byte combination.
  for main in range(256):
   for move in range(256):
    m.state(main=main,move=move,held=False)
    assert m.gate(producer=True)==(main==0 and move==6),(main,move)
    gate_cases+=1
  # Changed scope never bypasses safety flags/identity/weapon/physics consumers.
  for address,fmt,bad,roles in [(m.g+0x1a8,'I',1<<31,(0,1,2)),(m.g+0x5090,'I',1<<18,(0,1,2)),
    (m.p+0x544,'I',2,(0,1,2)),(base+0x1265a28,'Q',base+0x31cc64,(0,1,2)),
    (m.p+0x348,'I',0x7f800000,(1,)),(m.p+0x352,'H',0,(1,)),(m.p+0x938,'Q',0,(1,2))]:
   old=m.get(address,fmt);m.state(held=False);m.put(address,fmt,bad)
   for role in roles:assert not m.gate(role,producer=role==0,abi=True);gate_cases+=1
   m.put(address,fmt,old)
  # The actual original held predicate, reached through weapon vtable+A8.
  for mode,held in itertools.product((0,1),(False,True)):
   m.state(held=held);m.put(base+0x11c7d68,'I',mode)
   assert m.call(0x338230,m.p)==int(held)
  # Native phase4 dispatch, all audited substates, both control modes, released
  # and held, below/above reload animation threshold, neutral/nonneutral aim.
  for mode,sub,held,frame,vertical in itertools.product((0,1),range(4),(False,True),(0.,37.),(0.,.5)):
   m.state(sub=sub,held=held);m.put(base+0x11c7d68,'I',mode)
   m.put(m.p+0x254,'f',frame);m.put(m.p+0x504,'I',0)
   m.put(base+0x1265a08,'f',vertical);m.put(base+0x12661c4,'f',vertical)
   before=bytes(m.u.mem_read(m.p+0xa4,12));m.rootwrites=[]
   m.call(0x31d020,m.p)
   after=tuple(m.u.mem_read(m.p+0x114,4))
   assert not m.rootwrites and bytes(m.u.mem_read(m.p+0xa4,12))==before
   if sub==0:assert after==(0,6,4,1) and m.get(m.w+0x402,'H')==5
   if sub==1 and frame==0:assert after==(0,6,4,1)
   if sub==1 and frame==37 and not held:assert after==(0,0,2,1),after
   native.append({'base':hex(base),'mode':mode,'sub':sub,'held':held,'animation_frame':frame,'vertical':vertical,'after':after})
  # Completion boundary at native counter >=8, and exact duration of release.
  for mode in (0,1):
   m.state(sub=1,held=False);m.put(base+0x11c7d68,'I',mode)
   m.put(base+0x1265a08,'f',0);m.put(base+0x12661c4,'f',0)
   m.put(m.p+0x254,'f',0);m.put(m.p+0x2fc,'f',99)
   m.call(0x31d020,m.p)
   assert tuple(m.u.mem_read(m.p+0x114,4))==(0,6,1,0)
   assert not m.gate(producer=True) and not m.gate(role=1)
   m.put(m.p+0x2fc,'f',0)
   m.state(sub=3,held=False);m.put(base+0x11c7d68,'I',mode)
   m.put(base+0x1265a08,'f',0);m.put(base+0x12661c4,'f',0);m.put(m.p+0x504,'I',8)
   m.call(0x31d020,m.p);assert tuple(m.u.mem_read(m.p+0x114,4))==(0,6,1,0)
   assert not m.gate(producer=True) and not m.gate(role=1)
   m.state(sub=1,held=False);m.put(m.p+0x254,'f',35);m.call(0x31d020,m.p)
   assert tuple(m.u.mem_read(m.p+0x114,4))==(0,6,4,1) and m.gate(role=1)
   m.put(m.p+0x254,'f',36);m.call(0x31d020,m.p)
   assert tuple(m.u.mem_read(m.p+0x114,4))==(0,0,2,1) and not m.gate(role=1)
  # Execute QFPS's real aim camera branch: phase1,2,4 use actual317630/33CB00,
  # modeA is the native enclosing19B20 path; no predicate/math stub in this test.
  m.put(base+0x11c7d68,'I',0);m.put(base+0x1265a08,'f',.375)
  for phase,sub,flag in itertools.product((0,1,2,3,4,6),range(4),(0,1)):
   m.state(phase=phase,sub=sub);m.put(base+0x1265a51,'B',flag);m.put(base+0x1265a50,'B',0)
   expected=(sub!=0 if phase==0 else phase not in (3,6)) and not (phase==4 and flag)
   result=m.call(0x317630,m.p);assert bool(result)==expected,(phase,sub,flag,result)
   if expected:
    m.u.reg_write(R.UC_ARM64_REG_X19,m.q);m.u.reg_write(R.UC_ARM64_REG_X8,base+0x113b398)
    m.put(m.q+0x270,'f',-.8);m.put(m.q+0x274,'f',.9)
    m.call(0x19bcc,stop=0x19cc4)
    assert m.get(m.q+0x270,'f')==.375 and m.get(m.q+0x274,'f')==0
    camera_cases.append({'base':hex(base),'phase':phase,'sub':sub,'flag':flag,'native_qfps_aim_branch':True})

 out={'candidate_bytes':len(code),'candidate_sha256':hashlib.sha256(code).hexdigest(),
  'gate_instruction_cases':gate_cases,'unheld_phase_sub_pairs_per_main_base':65536,
  'unheld_phase_sub_pairs_total':unheld_exhaustive,'main_move_pairs_each_base':65536,
  'native_reload_transition_cases':len(native),'native_completion_boundary_cases':16,
  'native_qfps_aim_branch_cases':len(camera_cases),
  'aslr_bases':['0x10000000','0x130000000'],
  'native_input_predicate':'338230 -> original vtable+A8 2D5F40 -> final held bit4',
  'boundary_stubs':['2B7080 animation asset setup','318F50 layer setup','318EF0 layer angle helper','33E6D0 aim consumer (root separate integration)','315E10 lower-animation choice=1','338A50 classification=0'],
  'motion_advance':'Actual2B6400/2B7C60 executes native G+86FF freeze early-out; animation times supplied by fixture',
  'limits':['No runtime animation clip assets, room collision mesh, ammo inventory execution or hardware feel',
            'Post-hook foot compensation/sync accumulation mechanism already validated separately; this script establishes reload state transitions and no direct root writes under its fixture'],
  'transitions':native,'camera_cases':camera_cases}
 (O/'reload-native-results.json').write_text(json.dumps(out,indent=2)+'\n')
 print(json.dumps({k:v for k,v in out.items() if k not in ('transitions','camera_cases')},indent=2))

if __name__=='__main__':run()
