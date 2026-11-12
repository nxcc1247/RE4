from pathlib import Path
import sys,struct,json,hashlib
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
O=Path(__file__).parent;B=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
assert hashlib.sha256(B).hexdigest()=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
targets=(0x19A80,0x19B20,0x17F40,0x14380,0x14440,0x11E50,0x31DCB0)
refs={hex(t):[] for t in targets}
for at in range(0,0x655850,4):
 w=struct.unpack_from('<I',B,at)[0]
 if w&0xFC000000==0x94000000:
  n=w&0x3ffffff;n=n-(1<<26) if n&(1<<25) else n;t=at+n*4
  if t in targets:refs[hex(t)].append(hex(at))
spans=[(0x19A80,0x19B20),(0x19B20,0x19CD0),(0x31DCB0,0x31DD90),(0x13B90,0x14580),(0x11E50,0x12250),
 (0x10470,0x10684),(0x12320,0x12520),(0x13770,0x138B0),(0x21AE28,0x21AE54),(0x21E15C,0x21E194),
 (0x4A5700,0x4A5724),(0x4E8AD0,0x4E8B34),(0x4A0998,0x4A09C4),(0x4A0D38,0x4A0D5C),(0x4A0E54,0x4A0E78),
 (0x30D430,0x30D454),(0x30E870,0x30EA20),(0x30EDFC,0x30EE44),(0x1E2C0,0x1E318)]
for ref in refs['0x19a80']:a=int(ref,16);spans.append((a-0x50,a+0x50))
lines=['All addresses flat. Original file identity unchanged.']
for lo,hi in spans:
 lines.append(f'\n[{lo:X},{hi:X})')
 lines.extend(f'{i.address:08X} {i.bytes.hex()} {i.mnemonic} {i.op_str}' for i in cs.disasm(B[lo:hi],lo))
(O/'camera-r5-transition-evidence.asm.txt').write_text('\n'.join(lines)+'\n')
(O/'camera-r5-transition-evidence.json').write_text(json.dumps({'sha256':hashlib.sha256(B).hexdigest(),'callers':refs,
 'new_hooks_original':{hex(a):B[a:a+4].hex() for a in (0x111D4,0x11320,0x11348,0x115F8,0x11D70,0x4E8B1C)},
 'native_move12_table':{'slot':'0xB067C0+12*8','value':hex(struct.unpack_from('<Q',B,0xB067C0+12*8)[0])},
 'room_evidence':{'room_part_jump':'G+5020 packed32','next_commit':'4E8B04..18','shared_postcommit_join':'4E8B1C','previous_copy':'4A5704..20','normal_routine':'G+28==3 at21AE34..44/21E168..70'},
 'name_limit':'Move12 is directly proven. Fance/vault naming is an inference from local DOL symbol semantics and matching motion/obstacle flow, not a Switch symbol.'},indent=2)+'\n')
print(json.dumps(refs,indent=2))
