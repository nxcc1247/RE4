from pathlib import Path
import hashlib,json,struct,sys
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64 import ARM64_REG_NZCV
O=Path(__file__).parent;d=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
assert hashlib.sha256(d).hexdigest()=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
ins={i.address:i for i in cs.disasm(d[0x33df80:0x33ee40],0x33df80)}
def succ(i):
 m=i.mnemonic;fall=i.address+4
 if m in ('ret','br'):return []
 if m=='b':return [int(i.op_str.lstrip('#'),16)]
 if m.startswith('b.') or m in ('cbz','cbnz','tbz','tbnz'):return [fall,int(i.op_str.split(',')[-1].strip().lstrip('#'),16)]
 return [fall]
def flags(start):
 pending=[start];seen=set();stops=[]
 while pending:
  a=pending.pop()
  if a in seen:continue
  seen.add(a)
  if a not in ins:stops.append({'site':hex(a),'outcome':'outside-reviewed-body'});continue
  i=ins[a];r,w=i.regs_access()
  # Capstone 5 marks some A64 CBZ/CBNZ as NZCV readers conservatively.
  # These instructions (and TBZ/TBNZ/unconditional B) test a GPR or branch
  # unconditionally; architecturally they neither read nor write NZCV.
  if i.mnemonic in ('cbz','cbnz','tbz','tbnz','b'):r=[v for v in r if v!=ARM64_REG_NZCV]
  if ARM64_REG_NZCV in r:stops.append({'site':hex(a),'outcome':'READ-BEFORE-WRITE','instruction':i.mnemonic+' '+i.op_str});continue
  if ARM64_REG_NZCV in w:stops.append({'site':hex(a),'outcome':'fresh-write','instruction':i.mnemonic+' '+i.op_str});continue
  if i.mnemonic in ('bl','blr'):stops.append({'site':hex(a),'outcome':'call-boundary-NZCV-dead','instruction':i.mnemonic+' '+i.op_str});continue
  if i.mnemonic=='ret':stops.append({'site':hex(a),'outcome':'return-NZCV-dead'});continue
  pending.extend(succ(i))
 return {'start':hex(start),'visited':len(seen),'first_flag_events':stops}
flag_results=[flags(a) for a in (0x33e308,0x33e3c4,0x33e3dc,0x33e88c,0x33e91c)]
assert not any(x['outcome']=='READ-BEFORE-WRITE' for r in flag_results for x in r['first_flag_events'])
scratch=[]
for i in ins.values():
 r,w=i.regs_access();names=[i.reg_name(v) for v in (*r,*w)]
 if any(n in ('x16','x17','w16','w17') or n[:1] in ('s','d','q','v') and n[1:] in ('28','29','30','31') for n in names):scratch.append({'address':hex(i.address),'instruction':i.mnemonic+' '+i.op_str,'registers':names})
assert not scratch
producer={i.address:i for i in cs.disasm(d[0x25fb10:0x260ce0],0x25fb10)}
def reachable(block=None):
 pending=[0x25fb10];seen=set()
 while pending:
  a=pending.pop()
  if a in seen or a==block or a not in producer:continue
  seen.add(a);pending.extend(succ(producer[a]))
 return 0x260a9c in seen,len(seen)
normal=reachable();without=reachable(0x25fb78);assert normal[0] and not without[0]
def sign(x,b):return x-(1<<b) if x&(1<<(b-1)) else x
external=[]
for a in range(0,0x655850,4):
 if 0x25fb10<=a<0x260ce0:continue
 w=struct.unpack_from('<I',d,a)[0];target=None
 if w&0x7c000000==0x14000000:target=a+sign(w&0x3ffffff,26)*4
 elif w&0xff000010==0x54000000 or w&0x7e000000==0x34000000:target=a+sign((w>>5)&0x7ffff,19)*4
 elif w&0x7e000000==0x36000000:target=a+sign((w>>5)&0x3fff,14)*4
 if target is not None and 0x25fb10<target<0x260ce0:external.append({'source':hex(a),'target':hex(target)})
report={'flags':flag_results,'scratch_register_hits':scratch,'normal_cfg_input_reachable':normal,'removing_poll_hook_input_reachable':without,'external_direct_branches_into_producer_interior':external,'limits':['CFG considers BL/BLR returning normally; exceptional unwinding is outside scope','No dynamic/indirect entrypoint proof; all original direct branch forms scanned','SDK pointer publication is single producer and process lifetime; hot code unload unsupported']}
(O/'gyro-liveness-review.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
