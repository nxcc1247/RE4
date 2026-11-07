from pathlib import Path
import sys, struct
sys.path.insert(0, r'D:\RE4\work\codex\pydeps')
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
raw = Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
for span in sys.argv[1:]:
    lo, hi = (int(a,16) for a in span.split(':'))
    print(f'\n[{lo:x}..{hi:x}]')
    for i in md.disasm(raw[lo:hi],lo):
        print(f'{i.address:08x}: {i.mnemonic:10} {i.op_str}')
