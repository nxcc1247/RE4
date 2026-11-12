from pathlib import Path
import json,struct,sys,hashlib
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64 import ARM64_OP_REG,ARM64_OP_IMM,ARM64_OP_MEM
O=Path(r'D:\RE4\work\codex\crm-p3')
meta=json.loads((O/'gyro-modules.json').read_text())
cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM);cs.detail=True
def sign(x,b):return x-(1<<b) if x&(1<<(b-1)) else x
def hit(a,n,lo,hi):return a<hi and a+n>lo
def rn(i,r):
 n=i.reg_name(r);return 'x'+n[1:] if n.startswith('w') else n
report={}
for module,r in meta.items():
 d=(O/f'gyro-{module}-flat.bin').read_bytes()
 text=r['header']['segments'][0];ro=r['header']['segments'][1]
 ranges={'rx_tail':(text['mem_offset']+text['mem_size'],ro['mem_offset'])}
 if module=='main':ranges['new_gyro_state']=(0xb2c780,0xb2c800)
 syms=json.loads((O/f'gyro-{module}-symbols.json').read_text());rels=json.loads((O/f'gyro-{module}-relocations.json').read_text())
 result={n:{'start':hex(lo),'end_exclusive':hex(hi),'size':hi-lo,'all_zero':not any(d[lo:hi]),'symbol_hits':[],'relocation_hits':[],'pointer_hits':[],'pc_relative_hits':[],'bounded_adrp_hits':[]} for n,(lo,hi) in ranges.items()}
 for name,(lo,hi) in ranges.items():
  result[name]['symbol_hits']=[s for s in syms if s['defined'] and hit(s['value'],max(s['size'],1),lo,hi)]
  result[name]['relocation_hits']=[x for x in rels if hit(x['destination'],8,lo,hi) or lo<=x['addend']<hi]
 for pc in range(0,len(d)-7,8):
  v=struct.unpack_from('<Q',d,pc)[0]
  for name,(lo,hi) in ranges.items():
   if lo<=v<hi:result[name]['pointer_hits'].append({'site':hex(pc),'value':hex(v)})
 for pc in range(text['mem_offset'],text['mem_offset']+text['mem_size'],4):
  w=struct.unpack_from('<I',d,pc)[0];target=None;kind=''
  if w&0x7c000000==0x14000000:target=pc+sign(w&0x3ffffff,26)*4;kind='B/BL'
  elif w&0xff000010==0x54000000 or w&0x7e000000==0x34000000:target=pc+sign((w>>5)&0x7ffff,19)*4;kind='conditional/compare branch'
  elif w&0x7e000000==0x36000000:target=pc+sign((w>>5)&0x3fff,14)*4;kind='test branch'
  elif w&0x9f000000==0x10000000:target=pc+sign((((w>>5)&0x7ffff)<<2)|((w>>29)&3),21);kind='ADR'
  elif w&0x3b000000==0x18000000:target=pc+sign((w>>5)&0x7ffff,19)*4;kind='literal load'
  if target is not None:
   for name,(lo,hi) in ranges.items():
    if hit(target,16 if kind=='literal load' else 1,lo,hi):result[name]['pc_relative_hits'].append({'site':hex(pc),'target':hex(target),'kind':kind})
  if w&0x9f000000!=0x90000000:continue
  page=(pc&~4095)+(sign((((w>>5)&0x7ffff)<<2)|((w>>29)&3),21)<<12)
  if not any(lo-0x10000<=page<hi for lo,hi in ranges.values()):continue
  known={'x'+str(w&31):page}
  for i in cs.disasm(d[pc+4:pc+4+24*4],pc+4):
   if i.mnemonic.startswith(('b','ret','cb','tb')):break
   derived=None;ops=i.operands
   if i.mnemonic=='add' and len(ops)==3 and ops[0].type==ARM64_OP_REG and ops[1].type==ARM64_OP_REG and ops[2].type==ARM64_OP_IMM:
    name=rn(i,ops[1].reg)
    if name in known:derived=(rn(i,ops[0].reg),known[name]+(ops[2].imm<<ops[2].shift.value))
   for op in ops:
    if op.type==ARM64_OP_MEM and op.mem.index==0 and rn(i,op.mem.base) in known:
     addr=known[rn(i,op.mem.base)]+op.mem.disp
     for name,(lo,hi) in ranges.items():
      if hit(addr,32,lo,hi):result[name]['bounded_adrp_hits'].append({'adrp':hex(pc),'site':hex(i.address),'address':hex(addr),'instruction':i.mnemonic+' '+i.op_str})
   if derived:
    for name,(lo,hi) in ranges.items():
     if lo<=derived[1]<hi:result[name]['bounded_adrp_hits'].append({'adrp':hex(pc),'site':hex(i.address),'address':hex(derived[1]),'instruction':i.mnemonic+' '+i.op_str})
   _,writes=i.regs_access()
   for reg in writes:known.pop(rn(i,reg),None)
   if derived:known[derived[0]]=derived[1]
   if not known:break
 report[module]={'source_sha256':hashlib.sha256(d).hexdigest(),'ranges':result}
(O/'gyro-storage-scan.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report,indent=2))
