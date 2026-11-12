"""Bind R8 helpers using actual island RVAs and verified original opcodes."""
from pathlib import Path

def wire(layout,builder):
    changes=Path(__file__).resolve().parent/'changes'
    for name in ('aim-r8-main.S','aim-view.S','lower-manual.S'):
        assert (changes/name).is_file(),name
    old="ua={'r7_reentry_offset'"
    assert layout.count(old)==1
    layout=layout.replace(old,"ua={'main_r8_aim_capture':isym['r8_aim_capture'],'main_r8_aim_tick':isym['r8_aim_tick'],'r7_reentry_offset'")
    import struct
    view_opcode=struct.pack('<I',0x94000000|(((0x19f60-0x12078)//4)&0x03ffffff)).hex()
    hooks=[(0x12078,'r8_make_aim_view',True,view_opcode),
           (0x318f50,'r8_aim_pose_init',False,'f70f1cf8'),(0x31842c,'r8_aim_weapon_world',True,'5172fe97'),
           (0x2b4f20,'r8_aim_bone_world',False,'e00317aa'),(0x2b4f60,'r8_aim_fire_end',False,'68ae40b9')]
    assert builder.count('def build():')==1
    builder=builder.replace('def build():','HOOKS += '+repr(hooks)+'\n\ndef build():')
    return layout,builder
