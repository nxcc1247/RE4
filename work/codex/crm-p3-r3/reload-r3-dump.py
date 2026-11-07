from pathlib import Path
import sys,struct,hashlib
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
raw=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
c=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
for arg in sys.argv[1:]:
 if ':' in arg:
  a,z=(int(x,16) for x in arg.split(':'))
  for i in c.disasm(raw[a:z],a):print(f'{i.address:08X} {i.bytes.hex()} {i.mnemonic:8} {i.op_str}')
 else:
  a=int(arg,16)
  print(hex(a),raw[a:a+64].hex(),[hex(x) for x in struct.unpack_from('<8Q',raw,a)])
