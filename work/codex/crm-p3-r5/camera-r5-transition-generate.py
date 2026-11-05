"""Generate owned review candidates only, from frozen R4 sources."""
from pathlib import Path
O=Path(__file__).parent;R4=O.parent/'crm-p3-r4'
s=(R4/'camera-p3.S').read_text()
def replace(old,new):
 global s
 assert s.count(old)==1,(old,s.count(old));s=s.replace(old,new)
replace('    mov x24, x0\n','    str wzr, [sp, #0x58]\n    str wzr, [sp, #0x5C]\n    mov x24, x0\n')
replace('    cbnz w9, camera_busy\n    bl crm_gate','    cbnz w9, camera_busy\n    str w10, [sp, #0x5C]\n    bl crm_gate')
start=s.index('    // Original 19CF0 reads this byte;');end=s.index('    // Check freshness',start)
s=s[:start]+'''    mov x26, x0
    mov x25, x1
    bl camera_r5_prepare
    tbnz w0, #31, camera_invalid
    strb w0, [sp, #0x59]
    cbnz w0, camera_r5_freshness
    ldrb w8, [x24, #0x222]
    cbnz w8, camera_invalid
camera_r5_freshness:
'''+s[end:]
replace('    stlr wzr, [x21]\n    mov x0, x24','''    // Keep P2 lock through restore/offset/align/ease; input never spins.
    // Pitch wrapper does not reacquire P2. Its native18520 call is bounded.
    ldrb w8, [x24, #0x222]
    strb w8, [sp, #0x58]
    ldrb w8, [sp, #0x59]
    cbz w8, camera_r5_pitch_init_ready
    strb wzr, [x24, #0x222]
camera_r5_pitch_init_ready:
    mov x0, x24''')
replace('    bl pitch_mainbridge\n    ldr w8, [sp, #0x50]','''    bl pitch_mainbridge
    ldrb w8, [sp, #0x58]
    strb w8, [x24, #0x222]
    ldr w8, [sp, #0x50]''')
replace('    stlr wzr, [x21]\n    b camera_original','    stlr wzr, [x21]\n    str wzr, [sp, #0x5C]\n    b camera_original')
replace('camera_follow:\n    bl rtld_follow_bridge\ncamera_pose_done:', '''camera_follow:
    ldr w8, [sp, #0x5C]
    cbz w8, camera_r5_follow_only
    add x0, x21, #0x500
    mov x1, x21
    mov x2, x22
    mov x3, x23
    bl camera_r5_align
camera_r5_follow_only:
    bl rtld_follow_bridge
    ldr w8, [sp, #0x5C]
    cbz w8, camera_pose_done
    // Manual horizontal OR vertical input bypasses the new ease immediately.
    adrp x8, 0xB25000
    ldr x9, [x8, #0xDD0]
    ldr x8, [x8, #0xDA8]
    ldr w9, [x9]
    add x10, x8, #0xC0
    add x8, x8, #8
    cmp w9, #1
    csel x8, x10, x8, eq
    ldrsb w9, [x8]
    ldrsb w10, [x8, #1]
    cmp w9, #0
    cneg w9, w9, lt
    cmp w10, #0
    cneg w10, w10, lt
    cmp w9, #12
    ccmp w10, #12, #2, ls
    cset w3, hi
    add x0, x21, #0x500
    mov x1, x22
    mov x2, x23
    ldr s0, [x25, #0xA4]
    bl camera_r5_ease
camera_pose_done:
    ldr w8, [sp, #0x5C]
    cbz w8, camera_r5_no_lock
    stlr wzr, [x21]
camera_r5_no_lock:''')
(O/'camera-r5-transition-camera.S').write_text(s)
s=(R4/'camera-r4-final-publish-clearance.S').read_text()
s=s.replace('camera_r4_publish_done:\n','camera_r4_publish_done:\n    bl camera_r5_publish_observe\n')
old='''camera_r4_publish_original:
    ldp x0, x1, [sp]
    ldr x30, [sp, #0x10]
    add sp, sp, #0x40
    b 0x138B0'''
new='''camera_r4_publish_original:
    ldp x0, x1, [sp]
    bl 0x138B0
    b camera_r4_publish_done'''
assert old in s;s=s.replace(old,new)
(O/'camera-r5-transition-publish.S').write_text(s)
print('Wrote owned camera/publish integration candidates; no shared file edits.')
if __name__=='__main__':pass
