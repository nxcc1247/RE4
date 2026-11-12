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

INVERSE = dict(tbz='tbnz',tbnz='tbz',cbz='cbnz',cbnz='cbz')
for a,b in [('eq','ne'),('hs','lo'),('cs','cc'),('mi','pl'),('vs','vc'),('hi','ls'),('ge','lt'),('gt','le')]:
 INVERSE['b.'+a]='b.'+b
 INVERSE['b.'+b]='b.'+a

def parse(files,far=frozenset(),copies=None):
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
    if copies and (name,line_no) in copies:
     # A PC-relative load that cannot reach its immutable literal gets a
     # nearby identical copy. A branch bypasses the data on fallthrough.
     if len(words)%2:words.append(dict(source='nop',file=name,line=line_no,alignment=True))
     reg=instruction.partition(' ')[2].split(',')[0].strip()
     literal=f'p4_literal_{len(words)}'
     resume=literal+'_after'
     words.extend([dict(source=f'ldr {reg}, {literal}',file=name,line=line_no),
                   dict(source=f'b {resume}',file=name,line=line_no)])
     labels[literal]=len(words)
     for data in copies[name,line_no]:
      words.append(dict(source=data,file=name,line=line_no,copied_literal=True))
     labels[resume]=len(words)
    elif instruction.startswith(('tbz ','tbnz ')) or (name,line_no) in far:
     mnemonic,operands=instruction.split(None,1)
     args=[s.strip()for s in operands.split(',')]
     target=args.pop()
     # Keep the two-word expansion together. Its inverse test targets the
     # local B at slot+8; even a large gap to the next eligible RET is safe.
     if len(words)%2:words.append(dict(source='nop',file=name,line=line_no,alignment=True))
     skip=f'r4_test_skip_{len(transforms)}'
     transforms.append(dict(source=instruction,index=len(words),skip=skip))
     words.append(dict(source=INVERSE[mnemonic]+' '+', '.join(args+[skip]),file=name,line=line_no))
     words.append(dict(source=f'b {target}',file=name,line=line_no))
     labels[skip]=len(words)
    else:words.append(dict(source=instruction,file=name,line=line_no))
 bind()
 assert not any(v==len(words)for v in labels.values()),'Trailing label needs actual storage'
 return words,labels,transforms

def allocate(files,far=frozenset(),copies=None):
 copies={} if copies is None else copies
 words,labels,transforms=parse(files,far,copies);count=(len(words)+1)//2
 audit=json.loads((O/'r4-islands-audit.json').read_text())
 ground=json.loads((O/'ground-islands.json').read_text())
 excluded={c['offset']for c in ground['chunks']}
 pool=[p for p in audit['eligible_offsets']if p not in excluded]
 assert count<=len(pool),('audited code capacity',count,len(pool))
 literals=[]
 for j,row in enumerate(words):
  op,_,args=row['source'].partition(' ')
  if op not in ('ldr','adr') or '[' in args:continue
  target=args.rsplit(',',1)[-1].strip()
  if target in labels:literals.append((j,labels[target]))
 def word_pc(start,j):
  return pool[start+j//2]+4*(j%2)
 def misplaced(start):
  return [(src,dst) for src,dst in literals if not -0x100000<=word_pc(start,dst)-word_pc(start,src)<0x100000]
 _,_,first=min((len(misplaced(i)),pool[i+count-1]+12-pool[i],i) for i in range(len(pool)-count+1))
 bad=misplaced(first)
 if bad:
  expanded=dict(copies)
  for src,dst in bad:
   row=words[src]
   op,args=row['source'].split(None,1);reg=args.split(',')[0].strip()
   assert op=='ldr' and reg[0] in 'wsxd',(op,reg)
   size=2 if reg[0] in 'xd' else 1
   values=tuple(item['source'] for item in words[dst:dst+size])
   key=row['file'],row['line']
   assert key not in copies and len(values)==size and all(v.startswith('.word ') for v in values),key
   expanded[key]=values
  return allocate(files,far,expanded)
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
 # CBZ/CBNZ and B.cond reach +/-1 MiB. Relax only edges that actually
 # exceed it at their assigned addresses, then place the enlarged program again.
 additional=set()
 for row,pc in zip(words,pcs):
  op,sep,args=row['source'].partition(' ')
  if op not in INVERSE or op in ('tbz','tbnz'):continue
  target=args.rsplit(',',1)[-1].strip()
  dest=syms.get(target)
  if dest is None and target.lower().startswith('0x'):dest=int(target,0)
  if dest is not None and not -0x100000<=dest-pc<0x100000:
   additional.add((row['file'],row['line']))
 if additional:
  assert additional.isdisjoint(far),additional
  return allocate(files,far|additional,copies)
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
  assert raw[off-4:off].hex()==c['ret_hex']and raw[off:off+12]==bytes(12)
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
