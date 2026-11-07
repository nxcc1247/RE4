from pathlib import Path
import sys,json,struct,hashlib
O=Path(__file__).parent
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN
b=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
assert hashlib.sha256(b).hexdigest()=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
rels=json.loads((O.parent/'crm-p3'/'gyro-main-relocations.json').read_text())
records=[r for r in rels if r.get('destination') in (0xB25E30,0xB25E70,0xB24EF8)]
assert any(r['destination']==0xB25E70 and r['addend']==0x1131F50 for r in records)
assert any(r['destination']==0xB24EF8 and r['symbol']=='powf' for r in records)
spans=[(0x12000,0x1207C),(0x1220C,0x12244),(0x13770,0x13B90),(0x19A80,0x19AB0),(0x654080,0x654090)]
md=Cs(CS_ARCH_ARM64,CS_MODE_LITTLE_ENDIAN);lines=['Original flat addresses; IPS=flat+100.']
for a,z in spans:
 lines.append(f'\n[{a:X},{z:X})')
 lines.extend(f'{i.address:08X} {i.bytes.hex().upper()} {i.mnemonic} {i.op_str}' for i in md.disasm(b[a:z],a))
(O/'camera-r4-native-evidence.asm.txt').write_text('\n'.join(lines)+'\n')
r={'source_sha256':hashlib.sha256(b).hexdigest(),'relocations':records,
 'hook':{'flat':'12040','ips':'12140','original_bytes':b[0x12040:0x12044].hex(),'original_call':'138B0'},
 'final_filter_object':'1131F50 via B25E70','controller':'1131718 via B25E30','filter_keep_offset':'FC','filter_force_copy_flag':'F8 bit0',
 'native_keep':struct.unpack('<f',bytes.fromhex('CDCC4C3F'))[0],
 'head_clearance':{'camera_mode':'A','bone_index':4,'leon_radius':struct.unpack_from('<f',b,0x6EA688)[0],
  'head_local_offset':list(struct.unpack_from('<3f',b,0xAE2830)),
  'trigger':'distance(eye,headPoint)<2*radius','override':'eyeLocalX=headLocalX-1.5*radius; Target unchanged',
  'history_flag':'filter+12C=1; filter+130 stores pre-clamp point'},
 'native_pipeline':'QFPS19B20 -> native12214 copy -> 13770 transition point -> 138B0 exponential smoothing AND head-clearance -> 12044 copy -> 19F60 basis -> FDB0 publication',
 'important_correction':'Earlier QFPS-only harness did not execute final filter and set E70 to controller. Correct E70 addend is1131F50; this evidence does not assert earlier simulation covered the final rendered camera.'}
(O/'camera-r4-native-evidence.json').write_text(json.dumps(r,indent=2)+'\n')
print(json.dumps(r,indent=2))
