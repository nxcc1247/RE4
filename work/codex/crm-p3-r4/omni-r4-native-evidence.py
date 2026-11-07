from pathlib import Path
import hashlib,struct,sys
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
O=Path(__file__).parent
d=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
assert hashlib.sha256(d).hexdigest()=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
c=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
ranges=[('raw_float_normalization',0x25f7d0,0x25fb10),('HID_left_normalization',0x221040,0x2214d0),
        ('ordinary_state_speed',0x313e80,0x313f80),('walk_entry',0x314900,0x314b80),
        ('motion_rate_getter',0x319020,0x319160),('late_axis_getters',0x260e40,0x260f40)]
lines=[]
for name,a,b in ranges:
 lines.append(f'\n{name}: {a:08X}..{b:08X}')
 lines.extend(f'{i.address:08X} {i.bytes.hex()} {i.mnemonic:10} {i.op_str}' for i in c.disasm(d[a:b],a))
for at in [0x6e97c8,0x6e9f78,0x6e897c]:lines.append(f'constant {at:08X}: {d[at:at+4].hex()} {struct.unpack_from("<f",d,at)[0]}')
(O/'omni-r4-native-evidence.asm.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print('Saved focused raw-controller / locomotion evidence')
