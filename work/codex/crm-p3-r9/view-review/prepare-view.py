"""Independent view-only candidate. The R8 gun and published R8 remain intact."""
from pathlib import Path
from difflib import unified_diff

out=Path(__file__).resolve().parent
source=out.parents[1]/'crm-p3-r8'/'aim-view.S'
old=source.read_text(encoding='utf-8')
i=old.index('    // Let original manual/gyro')
j=old.index('    cmp w8,#4\n    b.eq r8_view_settling',i)
new=old[:i]+'''    // The native raising animation changes P+524 on its own. The gun can
    // also turn the body once while aligning its muzzle. Neither is manual
    // camera input. Let the verified aim input or native fire/reload take
    // ownership; keep this short acquisition independent of their movement.
    ldr w9,[x21,#0x4c]
    cbnz w9,r8_view_handoff
    bl right_camera_vector     // same mapped physical pair/dead zone as free look
    cbnz w0,r8_view_handoff
    adrp x9,0xb2c000
    add x9,x9,#0x740
    ldr w10,[x9,#0x54]        // native gyro consumers ignore an inactive sensor
    cbz w10,r9_view_check_fire
    ldp w10,w11,[x9,#0x40]    // current filtered gyro output
    and w10,w10,#0x7fffffff
    and w11,w11,#0x7fffffff
    mov w12,#0x3b800000
    cmp w10,w12
    b.hi r8_view_handoff
    cmp w11,w12
    b.hi r8_view_handoff
r9_view_check_fire:
    ldrb w10,[x22,#0x116]
    cmp w10,#1
    b.hi r8_view_handoff
    ldr w8,[x21,#0x18]
'''+old[j:]
new=new.replace('    ldr w11,[x22,#0xb4]\n    str w11,[x20,#0x3c]\n    ldr w11,[x22,#0x524]\n    str w11,[x20,#0x40]\n','')
new=new.replace('    ldr w11,[x21,#0x3c]\n','').replace('    str w11,[x20,#0x2c]\n','')
new=new.replace('r8_view_angle_epsilon: .word 0x3b83126f // .004 rad\n','')
(out/'aim-view.S').write_text(new,encoding='utf-8')
(out/'aim-view.patch').write_bytes(''.join(unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),
           fromfile='a/aim-view.S',tofile='b/aim-view.S')).encode())
