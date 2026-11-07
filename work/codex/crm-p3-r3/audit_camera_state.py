"""Repeat the bounded original-module storage scan for the R1 camera state."""
from pathlib import Path
import json,hashlib,struct
O=Path(__file__).parent;OLD=O.parent/'crm-p3'
img=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
mod=struct.unpack_from('<I',img,4)[0];assert img[mod:mod+4]==b'MOD0'
rel=lambda off:mod+struct.unpack_from('<i',img,mod+off)[0]
dyn={}
for pos in range(rel(4),len(img)-16,16):
    tag,value=struct.unpack_from('<qQ',img,pos)
    if not tag:break
    dyn[tag]=value
nsyms=struct.unpack_from('<I',img,dyn[4]+4)[0]
symbols=[]
for ix in range(nsyms):
    no,info,other,shndx,value,size=struct.unpack_from('<IBBHQQ',img,dyn[6]+ix*dyn[11])
    at=dyn[5]+no;name=img[at:img.index(0,at)].decode(errors='replace')
    symbols.append(dict(index=ix,name=name,defined=bool(shndx),value=value,size=size))
(O/'camera-state-original-symbols.json').write_text(json.dumps(symbols))
source=(OLD/'gyro_storage_scan.py').read_text()
source=source.replace("for module,r in meta.items():", "for module,r in {'main':meta['main']}.items():")
source=source.replace("ranges['new_gyro_state']=(0xb2c780,0xb2c800)","ranges['camera_revision_state']=(0xb2c800,0xb2c880)")
source=source.replace("(O/'gyro-storage-scan.json')", "(Path(__file__).parent/'camera-state-scan.json')")
source=source.replace("(O/f'gyro-{module}-symbols.json')", "(Path(__file__).parent/'camera-state-original-symbols.json')")
# Existing O remains the frozen original audit artifact directory, READ ONLY.
exec(compile(source,str(O/'camera-state-scan-derived.py'),'exec'),{'__file__':__file__})
report=json.loads((O/'camera-state-scan.json').read_text())
meta=json.loads((OLD/'gyro-modules.json').read_text())['main']
state=report['main']['ranges']['camera_revision_state']
assert report['main']['source_sha256']=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
for key in ('symbol_hits','relocation_hits','pointer_hits','pc_relative_hits','bounded_adrp_hits'):assert not state[key],key
data=meta['header']['segments'][2];data_end=data['mem_offset']+data['mem_size']
assert data_end==0xb2c738 and meta['mod0']['bss_start']==0xb2d000
assert data_end<=0xb2c800<0xb2c880<=meta['mod0']['bss_start']
state['initialization']='Loader-zeroed RW page tail, beyond initialized flat bytes; all_zero field is not physical-file evidence'
state['layout']={'pitch':[hex(0xb2c800),24],'follow':[hex(0xb2c820),64],'reserved':[hex(0xb2c860),32]}
state['limits']=['Same NSO mapping/zero-fill proof as P3; no device memory map','ADRP propagation bounded to24 instructions/control-flow; cannot exclude every computed alias']
(O/'camera-state-scan.json').write_text(json.dumps(report,indent=2)+'\n')
print('R1 camera128-byte state stays in audited RW tail; no bounded original ownership hits')
