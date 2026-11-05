"""Actual scattered IPS vs contiguous source execution and neighbor preservation.
Original functions are never displaced: compare full image outside declared
patches, audit every slot, and execute preceding RET/next entry instructions.
"""
from pathlib import Path
import hashlib,itertools,json,math,struct,sys
O=Path(__file__).resolve().parent
sys.path[:0]=[str(O),r'D:\RE4\work\codex\pydeps',r'D:\RE4\tools']
from asm_util import assemble
from build_layout_r4 import ISLAND_FILES
import ips_patch
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM
from unicorn import arm64_const as R
sha=lambda b:hashlib.sha256(b).hexdigest()
path=O/'input-r5-actual-test.py';s=path.read_text(encoding='utf-8');s=s[:s.index('\ndef wrap(')]
env={'__file__':str(path),'__name__':'r4_input_fixture'};exec(compile(s,str(path),'exec'),env)
Model=env['Model'];manifest=env['manifest'];patches=env['patches'];raw=env['flats']['main'];ms=env['sym']['main'];mh=env['mh']
mapping=json.loads((O/'r4-islands.json').read_text());audit=json.loads((O/'r4-islands-audit.json').read_text())
ground=json.loads((O/'ground-islands.json').read_text())
assert mapping['audit_sha256']==sha((O/'r4-islands-audit.json').read_bytes())
assert mapping['original_main_sha256']==sha(raw)
for n,h in mapping['source_files'].items():assert sha((O/n).read_bytes())==h,n
candidates={c['start']:c for c in audit['candidates']}
for c in mapping['chunks']:
 a=c['offset'];rec=candidates[a];assert rec['eligible']and not rec['hits']and rec['next_entry_reference_confirmed']
 assert raw[a-4:a]==bytes.fromhex('c0035fd6')and raw[a:a+12]==bytes(12)
 assert not any(g['offset']<=a<g['offset']+12 for g in ground['chunks'])
image=bytearray(raw)
for off,b in patches['main']:image[off:off+len(b)]=b
intervals=sorted((int(c['flat'],16),int(c['flat'],16)+c['bytes'])for c in manifest['modules'][0]['changes'])
assert all(a[1]<=b[0]for a,b in zip(intervals,intervals[1:]))
cursor=0;unchanged=0
for a,b in intervals:
 assert image[cursor:a]==raw[cursor:a];unchanged+=a-cursor;cursor=b
assert image[cursor:]==raw[cursor:];unchanged+=len(raw)-cursor

entry=(O/'bridges-main.S').read_text(encoding='utf-8').split('aim_pointer_legacy:')[0]
aliases={k:v for k,v in ms.items()if k not in mapping['symbols']and k not in('input_hook','input_missing')}
aliases['sprint_r4_deadzone_squared']=0
contiguous,cs=assemble([entry]+[(O/n).read_text(encoding='utf-8')for n in ISLAND_FILES],0x1900000,aliases)
def branch(pc,target,link=False):return struct.pack('<I',(0x94000000 if link else 0x14000000)|(((target-pc)//4)&0x3ffffff))
count=0;compared=0
for base,sdk,sub,rtld in ((0x7100000000,0x7140000000,0x7120000000,0x7102800000),(0x7203400000,0x7251200000,0x7237000000,0x7201000000)):
 actual=Model(base,sdk,sub,rtld);reference=Model(base,sdk,sub,rtld)
 reference.u.mem_write(base+0x1900000,contiguous)
 for pc,label,link in ((0x260a9c,'input_hook',False),(0x260164,'omni_physical_snapshot',False),(0x22149c,'omni_hid_capture',True),(0x22193c,'omni_hid_capture',True),(0x221df0,'omni_hid_capture',True),(0x25f7e4,'omni_raw_commit',True),(0x2b8f38,'omni_motion_rate',False)):
  reference.u.mem_write(base+pc,branch(pc,cs[label],link))
 for deg,radius,lock,held in itertools.product(range(0,360,15),(0,8192,32767),(0,1),(False,True)):
  a=math.radians(deg);pair=(round(radius*math.sin(a)),round(radius*math.cos(a)))
  kwargs=dict(style=deg%3,cam_yaw=.71,body=(.71-a+math.pi)%(2*math.pi)-math.pi,current=17 if held else 1,raw_buttons=0x8000,prev=65,lock=lock)
  outs=[]
  for m in(actual,reference):
   m.state(move=6 if held else 1,phase=2 if held else 1,sub=0,held=held)
   m.put(base+0xb2c768,'Q',m.p);m.put(m.auto,'I',2);m.put(m.auto+8,'Q',m.p);m.put(m.auto+0x18,'I',1);m.put(m.auto+0x14,'f',.71)
   outs.append(m.input_raw(pair,**kwargs))
  assert outs[0]==outs[1],(deg,radius,lock,held)
  for address,size in ((actual.p,0x1000),(actual.g,0x9000),(actual.ps,1392),(actual.pad,0x100),(actual.mid,32),(actual.desc,96)):
   assert actual.u.mem_read(address,size)==reference.u.mem_read(address,size),(hex(address-base),deg,radius,lock,held)
   compared+=size
  count+=1

# No modified slot may change the immediately preceding RET or the first native
# instruction of the following referenced function. Exercise the real words at
# both ASLR bases with identical valid argument/stack state and compare all regs.
neighbor_checks=0
for base in (0x7100000000,0x7203400000):
 sims=[]
 for flat in(raw,bytes(image)):
  u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);u.mem_map(base,0x1800000);u.mem_write(base,flat)
  for i in range(31):u.reg_write(getattr(R,f'UC_ARM64_REG_X{i}'),base+0x1400000)
  for i in range(32):u.reg_write(getattr(R,f'UC_ARM64_REG_Q{i}'),(i+55)<<64|i)
  u.reg_write(R.UC_ARM64_REG_SP,base+0x1501000);u.reg_write(R.UC_ARM64_REG_LR,base+0x1700000);u.reg_write(R.UC_ARM64_REG_NZCV,0xa0000000)
  sims.append((u,u.context_save()))
 for slot in mapping['chunks']+ground['chunks']:
  for pc in (slot['offset']-4,slot['offset']+12):
   states=[]
   for u,context in sims:
    u.context_restore(context);u.mem_write(base+0x1500000,bytes(0x2000));u.mem_write(base+0x1400000,bytes(0x2000))
    u.emu_start(base+pc,base+0x1700000,count=1)
    regs=[u.reg_read(getattr(R,f'UC_ARM64_REG_X{i}'))for i in range(31)]+[u.reg_read(getattr(R,f'UC_ARM64_REG_Q{i}'))for i in range(32)]+[u.reg_read(r)for r in(R.UC_ARM64_REG_SP,R.UC_ARM64_REG_PC,R.UC_ARM64_REG_NZCV,R.UC_ARM64_REG_FPCR,R.UC_ARM64_REG_FPSR)]
    states.append((regs,bytes(u.mem_read(base+0x1400000,0x2000)),bytes(u.mem_read(base+0x1500000,0x2000))))
   assert states[0]==states[1],hex(pc)
   neighbor_checks+=1
out=dict(passed=True,manifest_sha256=mh,patch_sha256=env['hashes'],script_sha256=sha(Path(__file__).read_bytes()),island_map_sha256=sha((O/'r4-islands.json').read_bytes()),
 source_sha256=mapping['source_files'],fragmented_vs_contiguous_input_pairs=count,compared_state_bytes=compared,original_bytes_outside_changes_verified=unchanged,
 native_neighbor_instruction_pairs=neighbor_checks,pc_relative_targets_checked=len(mapping['pc_relative_checks']),test_bit_branch_expansions=len(mapping['test_branch_expansions']),
 limits=audit['limits']+['Neighbor test executes the preserved RET and entry word, not every original function to completion.', 'Full camera/HUD/aim paths have separate actual-artifact regression suites.'])
(O/'islands-r5-actual-results.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:v for k,v in out.items()if k!='source_sha256'},indent=2))
