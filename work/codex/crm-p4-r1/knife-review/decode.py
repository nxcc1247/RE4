from pathlib import Path
import sys
import struct
HERE=Path(__file__).resolve().parent
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
FLAT=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
def decode(a,b):
    return [f'{i.address:08X} {i.mnemonic:7} {i.op_str}' for i in cs.disasm(FLAT[a:b],a)]
def calls(target):
    return [i for i in range(0,0x656000,4) if struct.unpack_from('<I',FLAT,i)[0] in
            ((0x94000000|((target-i)//4&0x3ffffff)),(0x14000000|((target-i)//4&0x3ffffff)))]
if __name__=='__main__':
    for name,lo,hi in (('knife',0x31fa30,0x321bc0),('held',0x338110,0x338b50),
                       ('knife-control',0x33cff0,0x33d0c0),('selector',0x317630,0x317810)):
        (HERE/(name+'.asm.txt')).write_text('\n'.join(decode(lo,hi))+'\n')
