from pathlib import Path
import hashlib,sys
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
O=Path(__file__).parent;b=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
assert hashlib.sha256(b).hexdigest()=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
c=Cs(CS_ARCH_ARM64,CS_MODE_ARM);out=[]
for name,a,z in [('consume_camera_orbit',0x14380,0x14394),
                 ('raise_parent_calls_aim',0x31CCC0,0x31CD1C),
                 ('raise_capture_orbit_A',0x31D4C0,0x31D4D4),
                 ('raise_capture_orbit_B',0x31D5B0,0x31D5C4),
                 ('raise_apply_orbit',0x31D88C,0x31D904),
                 ('capture_anchor',0x2B56C0,0x2B5760),
                 ('apply_clear_anchor',0x2B5760,0x2B582C),
                 ('player_anchor_capture',0x3172C0,0x3172F8),
                 ('part_sync',0x2B6DB0,0x2B6E94),
                 ('position_history',0x2B5650,0x2B5694),
                 ('parts_update_tail',0x2B4F20,0x2B4F90),
                 ('legacy_bridge_continuation',0x33E0F4,0x33E14C),
                 ('alternate_bridge_continuation',0x33E7B4,0x33E808),
                 ('argument_free_getter',0x338230,0x338330),
                 ('unrelated_global_160',0x32A380,0x32A408)]:
 out.append(f'\n{name} flat {a:08X}..{z:08X} exclusive')
 out.extend(f'{i.address:08X} {i.bytes.hex()} {i.mnemonic} {i.op_str}' for i in c.disasm(b[a:z],a))
(O/'aim-review-evidence.asm.txt').write_text('\n'.join(out)+'\n')
print(len(out),'evidence lines')
