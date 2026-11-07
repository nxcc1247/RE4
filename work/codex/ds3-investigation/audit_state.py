"""Bounded original-image ownership scan for the proposed final 16 page-tail bytes."""
import hashlib, json, struct
from pathlib import Path
HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'crm-p3'
img=Path('D:/RE4/game/main_102_flat.bin').read_bytes()
assert hashlib.sha256(img).hexdigest()=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
mod=struct.unpack_from('<I',img,4)[0]
assert img[mod:mod+4]==b'MOD0'
dyn={}
start=mod+struct.unpack_from('<i',img,mod+4)[0]
for pos in range(start,len(img)-16,16):
    tag,value=struct.unpack_from('<qQ',img,pos)
    if not tag:break
    dyn[tag]=value
syms=[]
for ix in range(struct.unpack_from('<I',img,dyn[4]+4)[0]):
    no,info,other,shndx,value,size=struct.unpack_from('<IBBHQQ',img,dyn[6]+ix*dyn[11])
    at=dyn[5]+no
    syms.append(dict(index=ix,name=img[at:img.index(0,at)].decode(errors='replace'),defined=bool(shndx),value=value,size=size))
symbols=HERE/'state-symbols.json'
symbols.write_text(json.dumps(syms),encoding='utf-8')
source=(OLD/'gyro_storage_scan.py').read_text('utf-8')
source=source.replace('for module,r in meta.items():',"for module,r in {'main':meta['main']}.items():")
source=source.replace("ranges['new_gyro_state']=(0xb2c780,0xb2c800)","ranges['ds3_hand_consumer']=(0xb2cff0,0xb2d000)")
source=source.replace("(O/f'gyro-{module}-symbols.json')","(Path(__file__).parent/'state-symbols.json')")
source=source.replace("(O/'gyro-storage-scan.json')","(Path(__file__).parent/'state-audit.json')")
source=source.replace('print(json.dumps(report,indent=2))','')
exec(compile(source,str(HERE/'original-scan-derived.py'),'exec'),{'__file__':__file__})
report=json.loads((HERE/'state-audit.json').read_text())
r=report['main']['ranges']['ds3_hand_consumer']
meta=json.loads((OLD/'gyro-modules.json').read_text())['main']
assert len(img)==0xb2c738 and meta['mod0']['bss_start']==0xb2d000
for key in ('symbol_hits','relocation_hits','pc_relative_hits','bounded_adrp_hits'):
    assert not r[key],(key,r[key])
assert r['pointer_hits']==[{'site':'0x20','value':'0xb2cff8'}],r['pointer_hits']
# MOD0+0x18 is the relative module-runtime-object offset, not an absolute pointer.
relative=struct.unpack_from('<i',img,mod+0x18)[0]
assert mod==8 and mod+0x18==0x20
assert mod+relative==meta['mod0']['runtime_object']==0xb2d000
r['classified_header_hit']={'site':'0x20','kind':'MOD0-relative runtime-object offset',
    'raw':'0xb2cff8','resolved':'0xb2d000','inside_proposed_range':False}
r['initialization']='Loader-zeroed final 16 bytes of rounded RW data page, before actual BSS.'
report.update(passed=True,limitations=['24-instruction basic-block ADRP propagation; arbitrary computed aliases not excluded.',
    'Loader mapping evidence inherited from NSO metadata; no live hardware map.',
    'Existing P4R1 state ends B2CFF0; DS2 adds RX code only.'],
    script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
(HERE/'state-audit.json').write_text(json.dumps(report,indent=2)+'\n')
print('16-byte state range passed bounded original-image scan',flush=True)
