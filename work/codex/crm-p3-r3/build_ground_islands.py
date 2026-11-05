"""Assemble a new helper into audited RET-following instruction padding.

Each 12-byte slot contains two source words and a direct branch to the next
slot. Labels and PC-relative encodings use their final physical locations.
Original instructions, function entries and code/data outside the whitelist
are never relocated or replaced. This is local build only, no device access.
"""
from pathlib import Path
import sys,json,hashlib,struct,math
from asm_util import absolute
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
from capstone.arm64_const import ARM64_OP_IMM
O=Path(__file__).parent
sha=lambda x:hashlib.sha256(x).hexdigest()

def build():
 source=(O/'ground-main-islands.S').read_text(encoding='utf-8')
 audit=json.loads((O/'moving-r3-compact-islands-audit.json').read_text())
 raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
 assert sha(raw)==audit['original_main_sha256']=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
 words=[];labels={}
 for line in source.splitlines():
  line=line.split('//',1)[0].strip()
  if not line:continue
  if ':'in line:
   label,line=line.split(':',1);assert label not in labels
   labels[label]=len(words);line=line.strip()
  if not line:continue
  assert not line.startswith('.')or line.startswith('.word '),line
  assert not line.startswith('MAIN '),'Use direct same-module native BL/ADRP in island source'
  if line.startswith('.word '):words.extend('.word '+x.strip()for x in line[6:].split(','))
  else:words.append(line)
 count=(len(words)+1)//2
 candidates={c['start']:c for c in audit['candidates']}
 whitelist=json.loads((O/'moving-r3-compact-islands-whitelist.json').read_text())
 pool=whitelist['offsets']
 assert set(pool)<=set(audit['eligible_offsets'])
 first=min(range(len(pool)-count+1),key=lambda i:pool[i+count-1]-pool[i])
 slots=pool[first:first+count]
 assert len(slots)==count and len(set(slots))==count
 for off in slots:
  c=candidates[off]
  assert c['eligible'] and not c['hits'] and c['next_entry_reference_confirmed']
  assert c['size']==12 and off%16==4 and c['next_entry']==off+12
  assert raw[off-4:off]==bytes.fromhex('c0035fd6')
  assert raw[off:off+12]==bytes(12)
 pcs=[slots[i//2]+(i%2)*4 for i in range(len(words))]
 syms={k:pcs[v]for k,v in labels.items()}
 defs='\n'.join(f'.equ {k}, {v:#x}'for k,v in syms.items())+'\n'
 ks=Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN)
 md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
 chunks=[];listing=[]
 for j,off in enumerate(slots):
  code=bytearray()
  for k in range(2):
   i=j*2+k
   if i==len(words):break
   line=words[i];pc=off+len(code)
   if line.startswith('.word '):b=struct.pack('<I',int(line[6:],0))
   else:b=bytes(ks.asm(defs+line,addr=pc)[0])
   assert len(b)==4,(line,b.hex())
   mnemonic=line.split()[0]
   if mnemonic in ('b','bl','cbz','cbnz','tbz','tbnz','adr','adrp')or mnemonic.startswith('b.')or (mnemonic=='ldr'and line.rsplit(',',1)[-1].strip()in syms):
    token=line.rsplit(',',1)[-1].strip()if ','in line else line.split(None,1)[1]
    expected=syms[token]if token in syms else int(token,0)
    decoded=list(md.disasm(b,pc));assert len(decoded)==1
    op=decoded[0].operands[-1]
    assert op.type==ARM64_OP_IMM and op.imm==expected,('PC-relative range/target',hex(pc),line,decoded[0].op_str)
   code+=b;listing.append(dict(pc=pc,source=line,hex=b.hex()))
  if j+1<len(slots):
   assert len(code)==8
   b=bytes(ks.asm(f'b {slots[j+1]:#x}',addr=off+8)[0]);assert len(b)==4
   code+=b;listing.append(dict(pc=off+8,source=f'b {slots[j+1]:#x}',hex=b.hex(),island_link=True))
  assert len(code)<=12
  chunks.append(dict(offset=off,original_hex=raw[off:off+len(code)].hex(),new_hex=code.hex()))
 result=dict(schema=1,source_sha256=sha(source.encode()),audit_sha256=sha((O/'moving-r3-compact-islands-audit.json').read_bytes()),
             original_main_sha256=sha(raw),source_words=len(words),island_count=len(slots),patch_bytes=sum(len(bytes.fromhex(c['new_hex']))for c in chunks),
             symbols=syms,chunks=chunks,listing=listing,
             limits=['Static audited RET-following alignment padding; arbitrary computed runtime targets are not formally excluded.'])
 (O/'ground-islands.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
 return result
if __name__=='__main__':
 r=build();print(json.dumps({k:v for k,v in r.items()if k not in ('chunks','listing')},indent=2))
