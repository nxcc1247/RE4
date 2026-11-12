"""Link owned R5 helpers at final audited RET-padding PCs, never scatter a blob.

Twelve-byte original alignment slots carry two payload words and one B link.
64-bit literal pairs stay contiguous. Test-bit branches expand to an inverted
short test plus full-range B without altering NZCV. Original functions, RETs,
entry instructions, and the already allocated R3 ground slots are excluded.
"""
from pathlib import Path
import hashlib,json,re,struct
from asm_util import absolute
from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64_const import ARM64_OP_IMM
O=Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()

def parse(files):
 words=[];labels={};pending=[];transforms=[]
 def bind():
  for label in pending:
   assert label not in labels,label
   labels[label]=len(words)
  pending.clear()
 for name in files:
  for line_no,rawline in enumerate((O/name).read_text(encoding='utf-8').splitlines(),1):
   line=rawline.split('//',1)[0].strip()
   if not line or line.startswith(('.text','.global','.p2align')):continue
   if ':' in line:
    label,line=line.split(':',1);pending.append(label.strip());line=line.strip()
   if not line:continue
   if line.startswith('MAIN '):
    reg,off,base=[x.strip()for x in line[5:].split(',')]
    expanded=absolute(reg,int(off,0),base).splitlines()
   elif line.startswith('.word '):
    values=line[6:].split(',');assert len(values)<=2,(name,line_no,line)
    # LDR X literals span both words: do not insert the island B between them.
    if len(values)==2 and len(words)%2:words.append(dict(source='nop',file=name,line=line_no,alignment=True))
    expanded=['.word '+x.strip()for x in values]
   else:expanded=[line]
   bind()
   for instruction in expanded:
    if instruction.startswith(('tbz ','tbnz ')):
     mnemonic,operands=instruction.split(None,1);reg,bit,target=[s.strip()for s in operands.split(',')]
     # Keep the two-word expansion together. Its inverse test targets the
     # local B at slot+8; even a large gap to the next eligible RET is safe.
     if len(words)%2:words.append(dict(source='nop',file=name,line=line_no,alignment=True))
     skip=f'r4_test_skip_{len(transforms)}';inverse='tbnz'if mnemonic=='tbz'else'tbz'
     transforms.append(dict(source=instruction,index=len(words),skip=skip))
     words.append(dict(source=f'{inverse} {reg}, {bit}, {skip}',file=name,line=line_no))
     words.append(dict(source=f'b {target}',file=name,line=line_no))
     labels[skip]=len(words)
    else:words.append(dict(source=instruction,file=name,line=line_no))
 bind()
 assert not any(v==len(words)for v in labels.values()),'Trailing label needs actual storage'
 return words,labels,transforms

def allocate(files):
 words,labels,transforms=parse(files);count=(len(words)+1)//2
 audit=json.loads((O/'r4-islands-audit.json').read_text())
 ground=json.loads((O/'ground-islands.json').read_text())
 excluded={c['offset']for c in ground['chunks']}
 pool=[p for p in audit['eligible_offsets']if p not in excluded]
 _,first=min((pool[i+count-1]+12-pool[i],i)for i in range(len(pool)-count+1))
 slots=pool[first:first+count]
 # R5 has more independent helpers than fit in a single 1-MiB cluster. Each
 # conditional branch and literal still uses its actual encoding limit: build
 # decodes EVERY relative instruction and requires its exact intended target.
 # There is no blanket assumption that all relative forms have BL's reach.
 assert slots[-1]+12-slots[0]<0x8000000
 pcs=[slots[i//2]+4*(i%2)for i in range(len(words))]
 syms={k:pcs[v]for k,v in labels.items()}
 for branch in transforms:
  assert branch['index']%2==0
  syms[branch['skip']]=pcs[branch['index']]+8
 return dict(words=words,labels=labels,transforms=transforms,slots=slots,pcs=pcs,symbols=syms,audit=audit)

def build(files,aliases=None,write=True):
 plan=allocate(files);words=plan['words'];syms=dict(aliases or {})
 assert not(set(syms)&set(plan['symbols'])),set(syms)&set(plan['symbols'])
 syms.update(plan['symbols'])
 raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes();assert sha(raw)==plan['audit']['original_main_sha256']
 candidates={r['start']:r for r in plan['audit']['candidates']}
 defs='\n'.join(f'.equ {k}, {v:#x}'for k,v in syms.items())+'\n'
 ks=Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN);md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
 chunks=[];listing=[];relative=[]
 for j,off in enumerate(plan['slots']):
  c=candidates[off];assert c['eligible']and not c['hits']and c['next_entry_reference_confirmed']
  assert raw[off-4:off]==bytes.fromhex('c0035fd6')and raw[off:off+12]==bytes(12)
  data=bytearray()
  for k in range(2):
   i=j*2+k
   if i==len(words):break
   row=words[i];line=row['source'];pc=off+len(data)
   try:b=struct.pack('<I',(plan['symbols'][line[6:]] if line[6:] in plan['symbols'] else int(line[6:],0)))if line.startswith('.word ')else bytes(ks.asm(defs+line,addr=pc)[0])
   except Exception as e:raise RuntimeError((row,hex(pc)))from e
   assert len(b)==4,(row,b.hex())
   mnemonic=line.split()[0]
   is_relative=mnemonic in ('b','bl','cbz','cbnz','tbz','tbnz','adr','adrp')or mnemonic.startswith('b.')or(mnemonic=='ldr'and'['not in line)
   if is_relative:
    token=line.rsplit(',',1)[-1].strip()if ','in line else line.split(None,1)[1]
    expected=syms[token]if token in syms else int(token,0)
    decoded=list(md.disasm(b,pc));assert len(decoded)==1
    op=decoded[0].operands[-1];assert op.type==ARM64_OP_IMM and op.imm==expected,('PC-relative',hex(pc),line,decoded[0].op_str)
    relative.append(dict(pc=pc,target=expected,source=line))
   data+=b;listing.append(dict(pc=pc,hex=b.hex(),**row))
  if j+1<len(plan['slots']):
   assert len(data)==8
   target=plan['slots'][j+1];b=bytes(ks.asm(f'b {target:#x}',addr=off+8)[0]);data+=b
   listing.append(dict(pc=off+8,source=f'b {target:#x}',hex=b.hex(),island_link=True))
  assert len(data)<=12
  chunks.append(dict(offset=off,original_hex=raw[off:off+len(data)].hex(),new_hex=data.hex()))
 result=dict(schema=1,original_main_sha256=sha(raw),audit_sha256=sha((O/'r4-islands-audit.json').read_bytes()),
  source_files={n:sha((O/n).read_bytes())for n in files},source_words=len(words),island_count=len(chunks),
  patch_bytes=sum(len(bytes.fromhex(c['new_hex']))for c in chunks),first=plan['slots'][0],last_exclusive=plan['slots'][-1]+12,
  symbols=plan['symbols'],chunks=chunks,listing=listing,pc_relative_checks=relative,test_branch_expansions=plan['transforms'],
  limits=plan['audit']['limits'])
 if write:(O/'r4-islands.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
 return result
