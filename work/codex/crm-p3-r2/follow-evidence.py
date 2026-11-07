from pathlib import Path
import hashlib,json,struct,sys
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
O=Path(__file__).resolve().parent
raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
sha=hashlib.sha256(raw).hexdigest()
assert sha=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
ranges=[('player camera matrix producer',0x311824,0x311840),
 ('QFPS matrix copy',0x17f00,0x17f40),
 ('base direct copy and one-shot local translation',0x18000,0x18090),
 ('floor normal orientation smoothing',0x181b0,0x18230),
 ('QFPS reset / smooth default',0x19a80,0x19ae8),
 ('base constructed',0x19b20,0x19b60),
 ('offset / collision / postcollision x smoothing',0x19cc4,0x19d90),
 ('postcollision smooth ratio propagation',0x19d90,0x19e10),
 ('global aim immediate ratio',0x11f20,0x11f54),
 ('post-QFPS interpolation and smoothing',0x11f70,0x12054),
 ('transition interpolation',0x13770,0x13874),
 ('global camera smoothing',0x138b0,0x13a44),
 ('precollision point transform',0x18990,0x189e8),
 ('first collision ray arguments',0x18ba4,0x18bc0),
 ('original full affine inverse',0x2797a0,0x279a30),
 ('original affine point transform',0x279a30,0x279aa4),
 ('powf PLT',0x654080,0x654090)]
c=Cs(CS_ARCH_ARM64,CS_MODE_ARM);lines=[f'source_sha256={sha}','All addresses flat; IPS=flat+100.']
for name,a,z in ranges:
 lines.append(f'\n## {name}: {a:08X}..{z:08X}')
 for i in c.disasm(raw[a:z],a):lines.append(f'{i.address:08X} {i.bytes.hex()} {i.mnemonic:8} {i.op_str}')
(O/'follow-evidence.asm.txt').write_text('\n'.join(lines)+'\n')
constants={hex(a):struct.unpack_from('<f',raw,a)[0] for a in [0x6e8900,0x6e8a10,0x6e8a2c,0x6e8a30]}
reloc=json.loads(Path(r'D:\RE4\work\codex\crm-p3\gyro-main-relocations.json').read_text())
powf=[r for r in reloc if r.get('symbol')=='powf']
assert powf[0]['destination']==0xb24ef8
out={'source_sha256':sha,'ranges':[{'name':n,'start':hex(a),'end_exclusive':hex(z)} for n,a,z in ranges],
     'float_constants':constants,'powf_relocation':powf,
     'existing_hook':{'offset':'0x19CCC','original_bytes':raw[0x19ccc:0x19cd0].hex(),'original':'BL 0x18520'},
     'collision_call':{'offset':'0x19CDC','original_bytes':raw[0x19cdc:0x19ce0].hex(),'original':'BL 0x18990'}}
(O/'follow-evidence.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out,indent=2))
