"""Independent read-only checks of emitted production island bytes and transforms."""
from pathlib import Path
import sys,json,hashlib,struct,re
O=Path(__file__).parent;sys.path[:0]=[r'D:\RE4\work\codex\pydeps',r'D:\RE4\tools']
from ips_patch import parse_ips
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM
from unicorn import arm64_const as R
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
sha=lambda b:hashlib.sha256(b).hexdigest()
raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes();pb=Path(r'D:\RE4\mods\crm-p3-r4')
mb=(pb/'manifest.json').read_bytes();man=json.loads(mb);main=next(x for x in man['modules']if x['name']=='main')
patch=(pb/main['patch_file']).read_bytes();assert sha(patch)==main['patch_sha256']
_,records=parse_ips(patch);patched=bytearray(raw)
for off,data in records:patched[off-0x100:off-0x100+len(data)]=data
ib=(O/'r4-islands.json').read_bytes();plan=json.loads(ib);assert sha(ib)==man['r4_islands']['map_sha256']
payload=[r for r in plan['listing']if not r.get('island_link')];syms=plan['symbols'];counts={};literal_pairs=[]
for c in plan['chunks']:
 a=c['offset'];b=bytes.fromhex(c['new_hex'])
 assert len(b)<=12 and raw[a:a+12]==bytes(12) and raw[a-4:a]==bytes.fromhex('c0035fd6')
 assert bytes(patched[a-4:a])==raw[a-4:a] and bytes(patched[a+12:a+16])==raw[a+12:a+16]
 assert bytes(patched[a:a+len(b)])==b
counts['unchanged_preceding_RET_and_next_entry']=len(plan['chunks'])
for name,want in plan['source_files'].items():
 src=(O/name).read_bytes();assert sha(src)==want
 for n,line in enumerate(src.decode().splitlines(),1):
  s=line.split('//',1)[0]
  if '.word 'not in s:continue
  vals=s.split('.word ',1)[1].split(',')
  if len(vals)!=2:continue
  rows=[x for x in payload if x['file']==name and x['line']==n and x['source'].startswith('.word ')]
  assert len(rows)==2 and rows[1]['pc']==rows[0]['pc']+4
  expected=struct.pack('<II',*(int(v.strip(),0)for v in vals));a=rows[0]['pc'];assert patched[a:a+8]==expected
  literal_pairs.append({'symbol':next(k for k,v in syms.items()if v==a),'pc':hex(a),'mod8':a%8,'value':expected.hex()})
counts['literal_pairs_contiguous']=len(literal_pairs)
md=Cs(CS_ARCH_ARM64,CS_MODE_ARM);md.detail=True
for base in (0x10000000,0x130000000):
 u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);u.mem_map(base,0x1300000);u.mem_write(base,bytes(patched));n=0
 for tr in plan['test_branch_expansions']:
  i=tr['index'];row=payload[i];entry=base+row['pc'];s=tr['source'];mn,rest=s.split(None,1);reg,bit,target=[x.strip()for x in rest.split(',')]
  bit=int(bit.lstrip('#'),0);dst=base+(syms[target]if target in syms else int(target,0));skip=base+syms[tr['skip']]
  rid=getattr(R,'UC_ARM64_REG_X'+reg[1:])
  for on in (0,1):
   for flags in range(16):
    values={getattr(R,'UC_ARM64_REG_X'+str(j)):0x1234000000000000+j for j in range(31)}
    values[rid]=(values[rid]&~(1<<bit))|(on<<bit)
    for r,v in values.items():u.reg_write(r,v)
    nzcv=flags<<28;u.reg_write(R.UC_ARM64_REG_NZCV,nzcv)
    expected=dst if (on==0)==(mn=='tbz') else skip
    u.emu_start(entry,expected,count=8)
    assert u.reg_read(R.UC_ARM64_REG_PC)==expected,(base,tr,on,flags)
    assert u.reg_read(R.UC_ARM64_REG_NZCV)==nzcv
    assert all(u.reg_read(r)==v for r,v in values.items())
    n+=1
 counts[f'test_bit_transform_{base:x}']=n
 literal_count=0
 for row in payload:
  ins=list(md.disasm(bytes.fromhex(row['hex']),row['pc']))
  if len(ins)!=1 or ins[0].mnemonic!='ldr' or not ins[0].op_str.startswith('x') or '['in ins[0].op_str:continue
  a=ins[0].operands[-1].imm;reg=ins[0].reg_name(ins[0].operands[0].reg)
  u.reg_write(R.UC_ARM64_REG_NZCV,0xf0000000);u.emu_start(base+row['pc'],base+row['pc']+4,count=1)
  assert u.reg_read(getattr(R,'UC_ARM64_REG_'+reg.upper()))==struct.unpack_from('<Q',patched,a)[0]
  assert u.reg_read(R.UC_ARM64_REG_NZCV)==0xf0000000;literal_count+=1
 counts[f'actual_64bit_literal_load_{base:x}']=literal_count
out={'passed':True,'manifest_sha256':sha(mb),'main_patch_sha256':sha(patch),'island_map_sha256':sha(ib),'builder_sha256':sha((O/'build_r4_islands.py').read_bytes()),'counts':counts,'literal_pairs':literal_pairs,
 'review':['Pairs are contiguous but physically4mod8 (12-byte gaps start at4mod16). AArch64 normal-memory unaligned LDR is used; original native Camera code also executes LDUR X9,[SP,#0x64] at187E8 and LDUR X12,[SP,#0x7C] at187F0 with aligned SP. Thus no new alignment regime is introduced; hardware page type/SCTLR is not emulated.',
 'TBZ/TBNZ becomes inverse test to physical skip plus unconditional B; slot links only use B and do not touch NZCV/GPR/SP. Both outcomes and all NZCV values tested at two bases.',
 'BL at a second payload word returns to the slot link B; BL at first returns to second payload. Neither inserted link writes LR. Actual HUD calls/ABI separately executed from production IPS.',
 'All preceding original RET and next function first words remain byte-identical; whole functions can still contain separately authorized native hooks.',
 'Allocator rejects touched/unknown-reference audit candidates and uses less-than1MiB span; per-instruction Capstone target checks enforce actual branch/literal reach. Unknown indirect control flow remains an audit limit.'],
 'blocking_findings':[]}
(O/'hud-r4-islands-review-results.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
