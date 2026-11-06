"""Verify three shipped ordinary call sites with hardware-shaped Npad reports; no Switch connection."""
from pathlib import Path
import sys,inspect,struct,json,math,hashlib
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'crm-p4-r2-fix/tests'))
from input_verify import TwoPads, SRC, ns, R, release, W, driver
from actual_npad_poll import RealPoll
from unicorn import UC_HOOK_CODE
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
SOURCE=SRC[:SRC.index('    for packet in packets:')]+'    self.actual_poll(packets)\n'+SRC[SRC.index('    self.native_axes='):]
SOURCE=SOURCE.replace('if not masked:','if not masked and self.get(self.get(self.b+0xb27160,"Q"),"I")==2:')
exec(SOURCE,ns)
POLL=0x25fb78; SNAP=0x260164; PUBLISH=0x2a09c4
HOOKS=[0x655954,0x1d3448,0x320448]
class Ordered(RealPoll):
 input=ns['input']
 def import_call(self,u,pc,size,data):
  if getattr(self,'observe',False):
   r=pc-self.b
   if r in self.trackset:
    v=self.b+0xb2cc00; t=self.b+0xb2ccc0
    self.timeline.append(dict(at=hex(r),lr=hex(u.reg_read(R.UC_ARM64_REG_LR)-self.b),gen=self.get(t,'I'),pub=self.get(t+0x28,'I'),
         owner=self.get(v,'Q')!=0,descriptor=self.get(v+0x10,'Q')!=0,snapshot=self.get(v+0x28,'I'),route=self.get(t+4,'I')))
  super().import_call(u,pc,size,data)
 def start(self,build):
  self.setup(True,build)
  self.layout=json.loads((build/'layout.json').read_bytes())
  self.entry=self.layout['symbols']['r2_free_physical_look']
  self.trackset=set([POLL,SNAP,0x1b8668,PUBLISH,self.entry]+HOOKS)
  self.timeline=[]
  self.observe=True
 def word(self,addr):return bytes(self.u.mem_read(self.b+addr,4))
 def fire(self,at):
  # Start with the original BL itself, and stop exactly at its continuation.
  self.seed_registers()
  for i in range(29):
   self.u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),0xabcd12340000+i)
  self.u.reg_write(R.UC_ARM64_REG_X19,self.mid)
  for i in range(32):
   self.u.reg_write(getattr(R,f'UC_ARM64_REG_Q{i}'),((i+100)<<64)|i)
  self.u.reg_write(R.UC_ARM64_REG_FPCR,0);self.u.reg_write(R.UC_ARM64_REG_FPSR,0x11)
  preserve=[getattr(R,f'UC_ARM64_REG_X{i}') for i in [3,4,5,6,7,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29]]
  preserve += [getattr(R,f'UC_ARM64_REG_Q{i}') for i in range(8,32)]+[R.UC_ARM64_REG_SP,R.UC_ARM64_REG_FPCR,R.UC_ARM64_REG_FPSR]
  vals=[self.u.reg_read(i) for i in preserve]
  self.bounded(at,at+4)
  assert vals==[self.u.reg_read(i) for i in preserve]
  assert self.u.reg_read(R.UC_ARM64_REG_LR)==self.b+at+4
  def f(i):return struct.unpack('<f',struct.pack('<I',self.u.reg_read(i)))[0]
  return self.u.reg_read(R.UC_ARM64_REG_W0), f(R.UC_ARM64_REG_S0),f(R.UC_ARM64_REG_S1)
def polar(x,y):
 x=max(-32767,x);y=max(-32767,y);a,gx,gy=driver.reference.expected(x,y,32767);return int(a),gx,gy
def check_result(result,expected):
 assert result[0]==expected[0] and abs(result[1]-expected[1])<2e-6 and abs(result[2]-expected[2])<2e-6,(result,expected)
def route_test(s,kind,selector,style,route,rx,ry,other=None,valid=True,left=(14000,22000)):
 s.put(s.get(s.b+0xb27160,'Q'),'I',kind)
 s.scripted=[(style,left,(rx,ry),int(valid),0)]
 if other:s.scripted.append(other)
 s.timeline=[]
 before=s.get(s.state+0x14,'f')
 q=s.render(raw=(rx,ry),left=left,selector=selector,alt=(-63,0),route=route)
 flags=s.get(s.b+0xb2ccc4,'I');generation=s.get(s.b+0xb2ccc0,'I')
 assert generation==s.get(s.b+0xb2cce8,'I')
 expected=(0,0)
 if valid and flags in (1,2):
  if other and other[3]:
   lx,ly,rx,ry=s.native_axes
  else:lx,ly=left
  expected=(rx,ry) if flags==1 else (lx,ly)
 direction=polar(*expected)
 delta=driver.step(s.get(s.state+0x14,'f')-before)
 assert abs(delta+.06*direction[1])<2e-5,(kind,selector,style,route,flags,s.native_axes,rx,ry,delta,direction,s.timeline)
 live=[r for r in s.timeline if r['at']==hex(s.entry)]
 assert live and all(r['pub']==r['gen']==generation for r in live),(generation,s.timeline)
 assert any(r['lr']==hex(HOOKS[0]+4) for r in live),(s.timeline,'camera call absent')
 published=[n for n,r in enumerate(s.timeline) if r['at']==hex(PUBLISH)]
 assert published and all(next(i for i,r in enumerate(s.timeline) if r is item)>published[0] for item in live),s.timeline
 for at in HOOKS:check_result(s.fire(at),direction)
 return dict(type=kind,style=style,selector=selector,route=flags,raw_valid=valid,actual=delta,native=list(s.native_axes),expected=expected,entry_traces=live)
def race_tests(s):
 cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM); fence=[]
 for pc in s.layout['used_slots']:
  for i in cs.disasm(bytes(s.u.mem_read(s.b+pc,12)),pc):
   if i.mnemonic=='dmb' and i.op_str=='ishld':fence.append(i.address)
 assert len(fence)==1,fence
 changes={'poll':(0xc0,'I',13),'published':(0xe8,'I',13),
   'output-owner':(0,'Q',s.nnout+16),'descriptor-owner':(0x10,'Q',s.desc+16),
   'snapshot':(0x28,'I',0),'route':(0xc4,'I',2)}
 for name,(off,fmt,value) in changes.items():
  addr=s.b+0xb2cc00;base=bytes(s.u.mem_read(addr,256))
  s.put(addr+0xc0,'I',12);s.put(addr+0xe8,'I',12)
  def interfere(u,pc,size,data):
   s.put(addr+off,fmt,value)
  h=s.u.hook_add(UC_HOOK_CODE,interfere,begin=s.b+fence[0],end=s.b+fence[0])
  try:check_result(s.fire(HOOKS[0]),(0,0,0))
  finally:s.u.hook_del(h);s.u.mem_write(addr,base)
 return list(changes)
def gap(s):
 ptr=s.b+0xb2cde0
 s.put(ptr+0x70,'I',1);s.put(ptr+0x58,'Q',s.p)
 s.put(ptr+0x60,'I',s.get(s.g+0x5020,'I'));s.put(ptr+0x64,'I',s.get(s.state+0x50c,'I'))
 s.put(ptr+0x8c,'I',7);s.timeline=[]
 s.seed_registers()
 for reg,val in [(19,s.mid),(20,s.p),(21,s.g),(22,s.state)]:
  s.u.reg_write(getattr(R,f'UC_ARM64_REG_X{reg}'),val)
 s.bounded(0x1e0664,0x1e0668)
 entries=[q for q in s.timeline if q['at']==hex(s.entry)]
 assert any(q['lr']==hex(0x32044c) for q in entries),s.timeline
 return entries
def before_publication(s):
 # Advance the actual gyro poll (which retires prior owners/epoch). Even an
 # early camera visit with live nonsensical PAD must be neutral until commit.
 s.seed_registers();s.execute(0x25fb78,0x25fb7c)
 t=s.b+0xb2ccc0
 pending=s.get(t,'I');published=s.get(t+0x28,'I');assert published!=pending
 for at in HOOKS:check_result(s.fire(at),(0,0,0))
 s.actual_poll([(1,(0,0),(29000,0),1,0)])
 assert s.get(s.b+0xb2cc00,'Q')==s.nnout
 assert s.get(t+0x28,'I')!=pending
 for at in HOOKS:check_result(s.fire(at),(0,0,0))
 return {'pending_epoch':pending,'published_before':published,'after_first_hid_capture_without_publish':'neutral at all three callers'}
def main():
 build=Path(sys.argv[1]); result=Path(sys.argv[2])
 j=json.loads((build/'manifest.json').read_bytes())
 main=next(r for r in j['modules'] if r['name']=='main')
 assert hashlib.sha256((build/main['patch_file']).read_bytes()).hexdigest()==main['patch_sha256']
 report=dict(passed=False,main_sha256=main['patch_sha256'],cases=[],races={},gap={},trace=[],prepublish={},unsupported=[])
 for addr,rt in [(0x7100000000,0x7000000000),(0x100000000,0x180000000)]:
  s=Ordered(release,W,address=addr,rtld=rt);s.start(build)
  for style in range(3):
   for select in (0,1):
    for kind in (1,2):
     for val in [(0,0),(26000,-12000),(-32767,0),(8000,23000),(-10000,-23000)]:
      report['cases'].append(route_test(s,kind,select,style,'right',*val))
     report['cases'].append(route_test(s,kind,select,style,'right',0,0,valid=False))
     report['cases'].append(route_test(s,kind,select,style,'right',32767,0,other=((style+1)%3,(0,0),(-32767,0),1,1)))
     report['cases'].append(route_test(s,kind,select,style,'right',-32767,0,other=((style+1)%3,(0,0),(-32767,0),1,1)))
    for route in ['left','suppressed_swap','suppressed_input']:
     report['cases'].append(route_test(s,2,select,style,route,-27000,8000))
  # Validate direct-entry signed endpoints, mapping, neutral races and original gap caller.
  report['cases'].append(route_test(s,2,1,1,'right',22000,0))
  report['races'][hex(addr)]=race_tests(s);report['gap'][hex(addr)]=gap(s)
  s.timeline=[]
  report['cases'].append(route_test(s,2,1,1,'right',0,0))
  report['trace'].append(s.timeline)
  report['prepublish'][hex(addr)]=before_publication(s)
  # Native Switch RE4 implements styles 0,1,2. A standalone left/right
  # Joy-Con (styles 3,4) offers no raw owner in 220B40. Never carry the last
  # enrolled controller or its nonzero alternate PAD through these frames.
  for unsupported in (3,4):
   row=route_test(s,2,1,unsupported,'right',-32767,0)
   assert row['route']==0 and all(not r['owner'] and not r['snapshot'] for r in row['entry_traces']),row
   report['unsupported'].append(row)
 report['passed']=True;report['frame_count']=len(report['cases']);report['isolated_bl_abi_checks']=3*len(report['cases'])
 report['type_not_2_valid_cases']=sum(r['type']!=2 and r['raw_valid'] for r in report['cases'])
 report['type_not_2_invalid_cases']=sum(r['type']!=2 and not r['raw_valid'] for r in report['cases'])
 report['race_checks']=sum(len(v) for v in report['races'].values())
 report['prepublish_neutral_abi_checks']=6*len(report['prepublish'])
 report['unsupported_no_stale_frames']=len(report['unsupported'])
 result.write_text(json.dumps(report,indent=2)+'\n')
 print({k:v for k,v in report.items() if k not in ('cases','races','gap','trace','prepublish','unsupported')})
if __name__=='__main__':main()
