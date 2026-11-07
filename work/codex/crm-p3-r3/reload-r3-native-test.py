"""R3 independent actual ARM64 entry, ammo, physical-button and sprint tests.
No integrated source/build/file is changed. Original weapon eligibility is real;
native reload clip/layer setup retains the explicitly named R2 boundary stubs.
"""
from pathlib import Path
import hashlib,importlib.util,itertools,json,struct,sys
O=Path(__file__).parent
sys.path[:0]=[r'D:\RE4\work\codex\pydeps',str(O)]
from asm_util import assemble
from unicorn import arm64_const as R
from unicorn import UC_HOOK_CODE
spec=importlib.util.spec_from_file_location('old_reload_support',O.parent/'crm-p3-r2/reload-native-test.py')
n=importlib.util.module_from_spec(spec);spec.loader.exec_module(n)
gate,gs=assemble([(O/'shared-main.S').read_text()],0x655850)
entry,es=assemble([(O/'reload-r3-entry-candidate.S').read_text()],0x1830000,{'main_crm_gate':gs['crm_gate']})
sprint,_=assemble([(O/'reload-r3-sprint-candidate.S').read_text()],0x1840000)
hookcode,_=assemble(['bl 0x1830000'],0x315f0c)
records=[];button_records=[];sprint_cases=0;continuation_cases=0;gate_failure_cases=0;abi_cases=0;sequences=[]

class Model(n.Model):
 def __init__(self,b):
  super().__init__(b)
  self.u.mem_write(b+0x655850,gate);self.u.mem_write(self.entry,entry)
  self.u.mem_write(b+0x1840000,sprint);self.u.mem_write(b+0x315f0c,hookcode)
  self.inv=b+0x124d918;self.items=b+0x1850000;self.mid=b+0x124e9c8
  self.put(b+0xb25f60,'Q',self.inv)
  self.put(b+0xb05050,'Q',b+0x2e8ee0)
  self.put(self.inv+0x10,'Q',self.items);self.put(self.inv+0x20,'Q',self.items)
  self.put(self.inv+0x30,'I',2);self.put(self.inv+0x1b,'B',0)
  self.put(self.items,'H',0x23);self.put(self.items+4,'B',1)
  self.put(self.items+14,'H',4);self.put(self.items+18,'B',1)
  self.put(self.g+0x84f0,'B',2)
  # Real original repeat timers/getters, used by complete input continuation.
  for a in (0xb25db0,0xb27160):self.put(b+a,'Q',b+struct.unpack_from('<Q',n.raw,a)[0])
  self.put(b+0xaf65a8,'I',30);self.put(b+0x127cbfc,'b',1)
  self.put(b+0x11c7d90,'Q',0xffffffffffffffff)
  self.break_pc=None;self.u.hook_add(UC_HOOK_CODE,self.trace)
  self.entry_snapshot=None
 def trace(self,u,pc,size,data):
  if pc==self.entry:
   self.entry_snapshot=([u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in range(18,30)],
                        [u.reg_read(getattr(R,f'UC_ARM64_REG_Q{i}')) for i in range(32)])
  if pc==self.break_pc:u.emu_stop()
 def eligibility(self,clip=0,spare=True,equipped=True):
  self.put(self.items+6,'I',clip<<19)
  self.put(self.items+18,'B',int(spare))
  self.put(self.inv+0x10,'Q',self.items if equipped else 0)
  return self.call(0x2e8ee0,self.w)
 def start(self,fallback=0x315f10):
  self.break_pc=self.b+fallback
  self.u.reg_write(R.UC_ARM64_REG_X0,self.p)
  self.u.reg_write(R.UC_ARM64_REG_SP,self.stack);self.u.reg_write(R.UC_ARM64_REG_LR,self.stop)
  try:self.u.emu_start(self.b+0x315e80,self.stop,count=50000)
  except Exception as e:raise RuntimeError(hex(self.u.reg_read(R.UC_ARM64_REG_PC)-self.b)) from e
  pc=self.u.reg_read(R.UC_ARM64_REG_PC);self.break_pc=None
  assert pc in (self.stop,self.b+fallback),hex(pc-self.b)
  return pc==self.stop
 def sprint(self,valid,axes,oldraw,raw,current,prev):
  self.u.mem_write(self.mid,struct.pack('<ii',*axes))
  self.u.mem_write(self.mid+0x10,struct.pack('<II',oldraw,raw))
  self.put(self.pad+0x10,'Q',prev);self.put(self.pad+0x18,'Q',current)
  for i,value in enumerate((self.p if valid else 0,self.mid,self.pad,current)):
   self.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),value)
  self.u.reg_write(R.UC_ARM64_REG_X18,0x12345678)
  for i in range(32):self.u.reg_write(getattr(R,f'UC_ARM64_REG_Q{i}'),(i+0x1234)<<64|i)
  result=self.call(0x1840000)
  assert self.u.reg_read(R.UC_ARM64_REG_X18)==0x12345678
  for i in range(32):assert self.u.reg_read(getattr(R,f'UC_ARM64_REG_Q{i}'))==(i+0x1234)<<64|i
  return result
 def continuation(self,current,prev):
  self.put(self.pad+0x10,'Q',prev);self.put(self.pad+0x18,'Q',current)
  self.u.reg_write(R.UC_ARM64_REG_X8,current);self.u.reg_write(R.UC_ARM64_REG_X9,prev)
  self.u.reg_write(R.UC_ARM64_REG_X19,self.mid);self.u.reg_write(R.UC_ARM64_REG_X24,self.pad)
  self.u.reg_write(R.UC_ARM64_REG_SP,self.stack)
  self.u.emu_start(self.b+0x260aa0,self.b+0x260d70,count=20000)
  assert self.u.reg_read(R.UC_ARM64_REG_PC)==self.b+0x260d70
  assert self.get(self.pad+0x10,'Q')==current
  assert self.get(self.pad+0x18,'Q')==current
  assert self.get(self.pad+0x20,'Q')==current&~prev
  assert self.get(self.pad+0x28,'Q')==prev&~current

for b in (0x10000000,0x130000000):
 m=Model(b)
 # All eligibility code299110/298B40/2970D0/293C90 and inventory search is native.
 for clip,spare,equipped in itertools.product((0,5,10,11),(False,True),(False,True)):
  got=m.eligibility(clip,spare,equipped)
  assert got==int(equipped and spare and clip<10),(clip,spare,equipped,got)
 # Requested B from normal idle/walk/back/run, either old control-mode scalar.
 for mode,move,pressed,held,clip,spare in itertools.product((0,1),range(4),(0,1<<18,1<<32,1<<48),(0,16),(0,10),(False,True)):
  m.state(move=move,phase=0,sub=0,held=bool(held));m.put(m.pad+0x20,'Q',pressed)
  m.put(b+0x11c7d68,'I',mode);m.eligibility(clip,spare)
  m.put(b+0x1265a51,'B',0x55);m.put(m.g+0x5090,'I',0)
  before=bytes(m.u.mem_read(m.p+0x114,4));success=m.start()
  expect=pressed==(1<<18) and not held and clip<10 and spare
  assert success==expect,(mode,move,pressed,held,clip,spare,success)
  assert m.get(m.g+0x5090,'I')&0x2000000
  if success:
   assert tuple(m.u.mem_read(m.p+0x114,4))==(0,6,4,0)
   assert m.get(m.p+0x504,'I')==1 and m.get(b+0x1265a51,'B')==0
   assert m.u.reg_read(R.UC_ARM64_REG_SP)==m.stack
   assert m.u.reg_read(R.UC_ARM64_REG_X0)==1
   # Existing unheld native reload starts the weapon reload without fake aim.
   m.call(0x31d020,m.p)
   assert tuple(m.u.mem_read(m.p+0x114,4))==(0,6,4,1)
   assert m.get(m.w+0x402,'B')==5 and not m.get(m.pad+0x18,'Q')&16
  else:
   assert bytes(m.u.mem_read(m.p+0x114,4))==before
   assert m.get(b+0x1265a51,'B')==0x55
   assert m.u.reg_read(R.UC_ARM64_REG_SP)==m.stack-0x120
   assert bool(m.u.reg_read(R.UC_ARM64_REG_X0))==bool(held)
  records.append({'base':hex(b),'mode':mode,'move':move,'pressed':hex(pressed),'held_aim':bool(held),'clip':clip,'spare':spare,'started':success})
 # Every shared STOP/status bit plus identity/camera/weapon failures at the real
 # native hook. The original caller already needs G nonnull before this hook.
 bads=[(b+0x113b398,'Q',0),(b+0x1265a28,'Q',b+0x31cc64),
       (m.p+0x938,'Q',0),(m.wc+0x38,'Q',0),(b+0x113176c,'B',0x11),
       (m.p+0x115,'B',4),(m.p+0x115,'B',6),(m.p+0x544,'I',2),
       (m.g+0x1a8,'I',1<<28),(m.g+0x1a8,'I',1<<31)]
 for off,mask in ((0x5090,0x14149060),(0x5094,0x1064a002),(0x5098,0x40008000),(0x509c,0x800)):
  bads.extend((m.g+off,'I',1<<bit) for bit in range(32) if mask&(1<<bit))
 for a,f,bad in bads:
  m.state(move=1,phase=0,sub=0,held=False);m.put(m.pad+0x20,'Q',1<<18)
  m.eligibility(0,True);old=m.get(a,f);m.put(a,f,bad)
  before=bytes(m.u.mem_read(m.p+0x114,4))
  for i in range(18,30):m.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),0x88770000+i)
  for i in range(32):m.u.reg_write(getattr(R,f'UC_ARM64_REG_Q{i}'),(0xaabb+i)<<64|i)
  # Stop on the precise original fallback entry; native338230 itself requires
  # valid global player/weapon and is unsafe for deliberately null fixtures.
  assert not m.start(fallback=0x338230),(hex(a-b),hex(bad))
  assert bytes(m.u.mem_read(m.p+0x114,4))==before
  current=[m.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}')) for i in range(18,30)]
  assert current==m.entry_snapshot[0]
  assert [m.u.reg_read(getattr(R,f'UC_ARM64_REG_Q{i}')) for i in range(32)]==m.entry_snapshot[1]
  m.put(a,f,old);gate_failure_cases+=1;abi_cases+=1
 # A successful path restores outer315E80 ABI, including x18. Its ORIGINAL
 # ldp d9,d8 epilogue clears their Q upper halves; those are not AAPCS preserved.
 m.state(move=3,phase=0,sub=0,held=False);m.put(m.pad+0x20,'Q',1<<18);m.eligibility(0,True)
 for i in range(18,30):m.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),0x88770000+i)
 for i in range(32):m.u.reg_write(getattr(R,f'UC_ARM64_REG_Q{i}'),(0xaabb+i)<<64|i)
 assert m.start()
 for i in range(18,30):assert m.u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}'))==0x88770000+i
 for i in range(32):assert m.u.reg_read(getattr(R,f'UC_ARM64_REG_Q{i}'))==(i if i in (8,9) else (0xaabb+i)<<64|i),i
 abi_cases+=1
 # Physical current NN-button bits -> original compatibility word -> middle raw.
 for physical in (1,2,4,8,16,32,16|2,32|2,16|32):
  m.put(m.motion+8,'Q',physical)
  m.u.reg_write(R.UC_ARM64_REG_X22,m.motion);m.u.reg_write(R.UC_ARM64_REG_W23,0)
  m.u.emu_start(b+0x2210a8,b+0x221188,count=1000)
  compatibility=m.u.reg_read(R.UC_ARM64_REG_W23)
  m.put(m.mid,'H',compatibility);m.u.reg_write(R.UC_ARM64_REG_X20,m.mid)
  m.u.emu_start(b+0x25fc8c,b+0x25fd30,count=1000)
  raw=m.u.reg_read(R.UC_ARM64_REG_W22)&0xffff
  if physical==2:assert raw==0x100
  if physical==16:assert raw==0x8000
  if physical==32:assert raw==0x4000
  button_records.append({'base':hex(b),'nn_bits':hex(physical),'compatibility':hex(compatibility),'middle_raw':hex(raw)})
 # Sprint edge/latch, first-activation B guard and full original edge/repeat path.
 for valid,axes,oldraw,raw,current,prev in itertools.product((False,True),((0,0),(18,24),(0,30),(0,31),(0,63),(63,63),(-63,-63)),(0,0x8000),(0,0x8000),(0,0x40,0x40040,0xffff),(0,0x40,0x40040,0xffff)):
  expect=current&~0x40
  if valid and sum(a*a for a in axes)>900 and ((raw&~oldraw)&0x8000 or (prev&0x40 and not prev&0x40000)):expect|=0x40
  got=m.sprint(valid,axes,oldraw,raw,current,prev)
  assert got==expect,(valid,axes,oldraw,raw,current,prev,got,expect)
  m.continuation(got,prev)
  assert (got^current)&~0x40==0
  sprint_cases+=1;continuation_cases+=1
 # Connected latch/B sequence: run -> B request -> native reload -> invalid
 # chase gate. Also no-ammo B: no state transition and latch drops next frame.
 for spare in (False,True):
  m.state(move=3,phase=0,sub=0,held=False);m.eligibility(0,spare)
  first=m.sprint(True,(0,63),0x8000,0,0x40041,0x41)
  assert first==0x40041
  m.continuation(first,0x41)
  started=m.start();assert started==spare
  second=m.sprint(not started,(0,63),0,0,0x40041,first)
  assert second==0x40001
  m.continuation(second,first)
  assert m.get(m.pad+0x20,'Q')&0x40000==0,'held B retriggered'
  assert m.get(m.pad+0x28,'Q')&0x40
  sequences.append({'base':hex(b),'spare':spare,'B_started_reload':started,'first_held':hex(first),'second_held':hex(second)})

out={'passed':True,'source_sha256':hashlib.sha256(n.raw).hexdigest(),
 'candidate_entry_bytes':len(entry),'candidate_sprint_bytes':len(sprint),'additional_rw_bytes':0,
 'entry_original_hook':{'flat':'315F0C','bytes':'c9880094','instruction':'bl338230','new':'BLreload_r3_entry'},
 'native_entry_cases':len(records),'physical_button_cases':len(button_records),'sprint_cases':sprint_cases,
 'actual_full_input_continuations':continuation_cases,'native_ammo_cases':32,
 'gate_failure_cases':gate_failure_cases,'entry_abi_cases':abi_cases,'sprint_B_sequences':sequences,
 'native_entry':records,'physical_buttons':button_records,
 'limits':['Animation asset setup/layer setup use named R2 boundary stubs; eligibility, ammo tables/inventory and initial transition are native',
 'Default key layouts0/1/2 inspected separately; user custom config/remapping and hardware not observed',
 'Sprint helper assumes original bounded physical-left filtered axes[-63,63]; integration must run before P2 axis rewrite and even if camera lock busy',
 'Original B aim/reload path retained by fallback; independent B requires ordinary non-aim chase gate and standard gun handler']}
(O/'reload-r3-native-results.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps({k:v for k,v in out.items() if k not in ('native_entry','physical_buttons')},indent=2))
