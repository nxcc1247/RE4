"""Read-only original NSO audit; writes uniquely prefixed evidence only."""
from pathlib import Path
import sys,struct,hashlib,json
sys.path[:0]=[r'D:\RE4\tools',r'D:\RE4\work\codex\pydeps']
import nso_tool
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM,CS_OP_REG,CS_OP_IMM,CS_OP_MEM
O=Path(__file__).parent;root=Path(r'D:\RE4\game\upd_exefs');c=Cs(CS_ARCH_ARM64,CS_MODE_ARM);c.skipdata=True
out={}
for name in ('rtld','main'):
 src=(root/name).read_bytes();h,img,rep=nso_tool.unpack(src)
 assert all(x[-1] in ('LZ4','原样') for x in rep)
 mod=struct.unpack_from('<I',img,4)[0];assert img[mod:mod+4]==b'MOD0'
 rel=lambda a:mod+struct.unpack_from('<i',img,mod+a)[0]
 dynamic={}
 for a in range(rel(4),len(img)-16,16):
  tag,val=struct.unpack_from('<qQ',img,a)
  if tag==0:break
  dynamic[tag]=val
 syms=[];rels=[]
 if 4 in dynamic:
  count=struct.unpack_from('<I',img,dynamic[4]+4)[0]
  for i in range(count):
   no,info,other,shndx,value,size=struct.unpack_from('<IBBHQQ',img,dynamic[6]+i*dynamic[11]);p=dynamic[5]+no
   syms.append(dict(index=i,name=img[p:img.index(0,p)].decode(errors='replace'),info=info,defined=bool(shndx),value=value,size=size))
  for start,size in ((dynamic.get(7,0),dynamic.get(8,0)),(dynamic.get(23,0),dynamic.get(2,0))):
   for p in range(start,start+size,24):
    dest,info,add=struct.unpack_from('<QQq',img,p)
    rels.append(dict(record=p,dest=dest,type=info&0xffffffff,symbol=syms[info>>32]['name'] if info>>32<len(syms) else '',addend=add))
 out[name]=dict(header=h,nso_sha256=hashlib.sha256(src).hexdigest(),flat_sha256=hashlib.sha256(img).hexdigest(),
   mod0=dict(offset=mod,dynamic=rel(4),bss_start=rel(8),bss_end=rel(12),runtime_object=rel(24)),dynamic=dynamic,
   symbols=syms if name=='rtld' else [s for s in syms if any(z in s['name'].lower() for z in ('rtld','module','lookup','resolve'))],
   relocations=rels if name=='rtld' else [r for r in rels if any(z in r['symbol'].lower() for z in ('rtld','module','lookup','resolve'))])
 if name=='rtld':
  (O/'rtld-r3-flat.bin').write_bytes(img)
  end=h['segments'][0]['mem_size'];tail=(end+4095)&~4095
  hits=[]
  for i in c.disasm(img[:end],0):
   if i.mnemonic in ('b','bl','adr') or i.mnemonic.startswith(('b.','tb','cb')):
    for part in i.op_str.split(','):
     part=part.strip()
     if part.startswith('#'):
      try:target=int(part[1:],0)
      except ValueError:continue
      if end<=target<tail:hits.append((hex(i.address),i.mnemonic,i.op_str))
  out[name]['tail']={'start':end,'end':tail,'bytes':tail-end,'zero':not any(img[end:tail]),'branch_adr_hits':hits,
   'symbol_hits':[s for s in syms if s['defined'] and s['value']<tail and s['value']+max(s['size'],1)>end],
   'reloc_hits':[r for r in rels if end<=r['dest']<tail or end<=r['addend']<tail],
   'aligned_pointer_hits':[hex(a) for a in range(0,len(img)-8,8) if end<=struct.unpack_from('<Q',img,a)[0]<tail]}
  # Conservative bounded ADRP/ADR+ADD and direct memory/literal references.
  c.detail=True;refs=[];known={}
  for i in c.disasm(img[:end],0):
   if i.id==0:known.clear();continue
   known={k:v for k,v in known.items() if i.address-v[1]<=96}
   ops=i.operands
   for op in ops:
    if op.type==CS_OP_MEM and op.mem.base in known and op.mem.index==0:
     target=known[op.mem.base][0]+op.mem.disp
     if end<=target<tail:refs.append((hex(i.address),i.mnemonic,i.op_str,hex(target)))
   assigned={}
   if len(ops)>1 and ops[0].type==CS_OP_REG:
    if i.mnemonic in ('adr','adrp') and ops[1].type==CS_OP_IMM:assigned[ops[0].reg]=(ops[1].imm,i.address)
    elif i.mnemonic=='add' and len(ops)==3 and ops[1].type==CS_OP_REG and ops[2].type==CS_OP_IMM and ops[1].reg in known:
     assigned[ops[0].reg]=(known[ops[1].reg][0]+(ops[2].imm<<ops[2].shift.value),i.address)
    elif i.mnemonic=='mov' and ops[1].type==CS_OP_REG and ops[1].reg in known:assigned[ops[0].reg]=known[ops[1].reg]
   for reg in i.regs_access()[1]:known.pop(reg,None)
   known.update(assigned)
   for target,_ in assigned.values():
    if end<=target<tail:refs.append((hex(i.address),i.mnemonic,i.op_str,hex(target)))
   if i.mnemonic.startswith(('b','ret','cb','tb')):known.clear()
  out[name]['tail']['bounded_adrp_memory_hits']=refs;c.detail=False
  (O/'rtld-r3-original.asm.txt').write_text('\n'.join(f'{i.address:08X} {i.bytes.hex()} {i.mnemonic:8} {i.op_str}' for i in c.disasm(img[:end],0))+'\n')
(O/'rtld-r3-audit.json').write_text(json.dumps(out,indent=2)+'\n')
for name,v in out.items():print(name,json.dumps(v,indent=2) if name=='rtld' else json.dumps({k:x for k,x in v.items() if k not in ('header','relocations')},indent=2))
