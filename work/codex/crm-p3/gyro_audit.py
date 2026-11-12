"""Read-only inputs; write gyro-prefixed evidence for the P3 feasibility audit."""
from pathlib import Path
import hashlib,json,struct,sys,zipfile
sys.path[:0]=[r'D:\RE4\tools',r'D:\RE4\work\codex\pydeps']
import nso_tool,ips_patch
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
R=Path(r'D:\RE4'); O=R/'work/codex/crm-p3'; O.mkdir(parents=True,exist_ok=True)
cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
u32=lambda b,o:struct.unpack_from('<I',b,o)[0]
def asm(b,lo,hi):return '\n'.join(f'{i.address:08X} {i.mnemonic:8} {i.op_str}' for i in cs.disasm(b[lo:hi],lo))
results={}
with zipfile.ZipFile(R/'ref/re4_gyro_aim_for_ns.zip') as z:
 for module in ('main','sdk','subsdk0'):
  src=(R/'game/upd_exefs'/module).read_bytes();h,img,rep=nso_tool.unpack(src)
  for _,_,_,_,_,how in rep:assert how in ('LZ4','原样'),how
  (O/f'gyro-{module}-flat.bin').write_bytes(img)
  mod=u32(img,4);assert img[mod:mod+4]==b'MOD0'
  relative=lambda off:mod+struct.unpack_from('<i',img,mod+off)[0]
  dyn={}
  for p in range(relative(4),len(img)-16,16):
   tag,v=struct.unpack_from('<qQ',img,p)
   if not tag:break
   dyn[tag]=v
  nsyms=u32(img,dyn[4]+4) if 4 in dyn else (dyn[5]-dyn[6])//dyn[11]
  symbols=[]
  for ix in range(nsyms):
   nameoff,info,other,shndx,value,size=struct.unpack_from('<IBBHQQ',img,dyn[6]+ix*dyn[11])
   no=dyn[5]+nameoff;name=img[no:img.index(0,no)].decode(errors='replace')
   symbols.append(dict(index=ix,name=name,defined=bool(shndx),value=value,size=size))
  relocs=[]
  for start,size in [(dyn.get(7,0),dyn.get(8,0)),(dyn.get(23,0),dyn.get(2,0))]:
   for p in range(start,start+size,24):
    dest,info,addend=struct.unpack_from('<QQq',img,p)
    relocs.append(dict(record=p,destination=dest,type=info&0xffffffff,symbol_index=info>>32,addend=addend,symbol=symbols[info>>32]['name'] if info>>32<len(symbols) else ''))
  stem=h['build_id'].rstrip('0')
  member=next(n for n in z.namelist() if n.endswith('.ips') and h['build_id'].startswith(Path(n).stem))
  patch=z.read(member);magic,recs=ips_patch.parse_ips(patch); patched=bytearray(img)
  patches=[];dis=[]
  for off,data in recs:
   va=off-0x100
   patches.append(dict(ips=hex(off),va=hex(va),length=len(data),new_hex=data.hex() if len(data)<=16 else None,old_hex=img[va:va+len(data)].hex() if len(data)<=16 else None))
   if va+len(data)>len(patched):patched.extend(b'\0'*(va+len(data)-len(patched)))
   patched[va:va+len(data)]=data
   dis.append(f'IPS {off:X}, VA {va:X}, {len(data)} bytes\n'+asm(patched,va,va+len(data)))
  (O/f'gyro-{module}-patch-disassembly.txt').write_text('\n\n'.join(dis),encoding='utf-8')
  filtered=[s for s in symbols if any(x in s['name'].lower() for x in ('sixaxis','gyroscope','npad','sampling','getsystemtick'))]
  related=[r for r in relocs if any(x in r['symbol'].lower() for x in ('sixaxis','gyroscope','npad','sampling','getsystemtick'))]
  res=dict(nso_sha256=hashlib.sha256(src).hexdigest(),flat_sha256=hashlib.sha256(img).hexdigest(),header=h,mod0=dict(base=mod,bss_start=relative(8),bss_end=relative(12),runtime_object=relative(24)),patch_member=member,patch_sha256=hashlib.sha256(patch).hexdigest(),patches=patches,related_symbols=filtered,related_relocations=related)
  results[module]=res
  (O/f'gyro-{module}-symbols.json').write_text(json.dumps(symbols,indent=2),encoding='utf-8')
  (O/f'gyro-{module}-relocations.json').write_text(json.dumps(relocs,indent=2),encoding='utf-8')
(O/'gyro-modules.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
for m,r in results.items():
 print(m,json.dumps({'segments':r['header']['segments'],'mod0':r['mod0'],'patches':r['patches'],'related_symbols':r['related_symbols'],'related_relocations':r['related_relocations']},indent=2))
