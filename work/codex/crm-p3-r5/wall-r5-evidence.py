from pathlib import Path
import sys,hashlib,json
O=Path(__file__).parent;sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes();c=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
ranges=[(0x18990,0x19a80),(0x19cc4,0x19e14),(0x138b0,0x13b90),(0x11f70,0x12044)]
out=[]
for a,b in ranges:
 out.append(f'[{a:X},{b:X})')
 out.extend(f'{i.address:08X} {i.mnemonic:9} {i.op_str}'for i in c.disasm(raw[a:b],a))
(O/'wall-r5-native-evidence.asm.txt').write_text('\n'.join(out)+'\n')
(O/'wall-r5-native-evidence.json').write_text(json.dumps({'original_main_sha256':hashlib.sha256(raw).hexdigest(),'ranges':[[hex(a),hex(b)]for a,b in ranges]},indent=2))
print('\n'.join(out[:75]))
