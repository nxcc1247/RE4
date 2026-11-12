"""Small literal-checked edits for R7/R8 SUB entry and builder aliases.
This file does not write unless a destination is explicitly supplied by the
caller; root owns shared R8 source/builder integration.
"""
def change(text,original,replacement):
    assert text.count(original)==1,original
    return text.replace(original,replacement)

def subsdk(text):
    text=change(text,'''    str w8, [x22, #0x60]
    MAIN x8, 0x113b398, x19''','''    str w8, [x22, #0x60]
    stp x0,x1,[sp,#-16]!
    ldr w16,aim_r8_tick_offset
    add x16,x19,x16
    blr x16
    ldp x0,x1,[sp],#16
    MAIN x8, 0x113b398, x19''')
    text=change(text,'''    MAIN x8, 0x1131c34, x19
    str wzr, [x8]
aim_publish:''','''    MAIN x8, 0x1131c34, x19
    str wzr, [x8]
    mov x0,x20
    mov x1,x21
    ldr w16,aim_r8_capture_offset
    add x16,x19,x16
    blr x16
aim_publish:''')
    return text+'\naim_r8_capture_offset: .word main_r8_aim_capture\naim_r8_tick_offset: .word main_r8_aim_tick\n'

HOOKS=((0x318f50,'r8_aim_pose_init',False,'f70f1cf8'),
       (0x31842c,'r8_aim_weapon_world',True,'5172fe97'),
       (0x2e87e4,'r9_aim_laser_result',False,'f603002a'),
       (0x2b4f60,'r8_aim_fire_end',False,'68ae40b9'))
