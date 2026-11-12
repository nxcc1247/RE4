"""Explicit changes to the R8 camera/weapon hooks, against original opcodes."""
def wire(layout,builder):
    old="(2838304, 'r8_aim_bone_world', False, 'e00317aa')"
    new=repr((0x2e87e4,'r9_aim_laser_result',False,'f603002a'))
    assert builder.count(old)==1
    builder=builder.replace(old,new)
    return layout,builder
