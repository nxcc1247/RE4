from pathlib import Path
import json, hashlib, sys
O=Path(__file__).parent
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
c=Cs(CS_ARCH_ARM64,CS_MODE_ARM);c.detail=True
pieces=[]
for start,end,title in [(0x2a6a90,0x2a6ae0,'Exact wrap helper liveness used for compact candidate'),(0x2b8090,0x2b80ac,'Actual final decode -> layer hook -> late leg IK'),(0x2b91e8,0x2b921c,'Late IK mode: w1=0 + P3C0=1 -> 3 legs'),(0x30e180,0x30e1bc,'Character byte G503C and Ashley1 branch'),(0x310d24,0x310d94,'Character-dependent Leon0/Ashley1 HP cases')]:
 pieces.append('\n'+title)
 for i in c.disasm(raw[start:end],start):pieces.append(f'{i.address:08X} {i.bytes.hex():8s} {i.mnemonic:8s} {i.op_str}')
(O/'anim-r3-final-native-evidence.txt').write_text('\n'.join(pieces)+'\n')
print('\n'.join(pieces[:25]))
