// Candidate BL replaces original19CE0:ldr s1,[sp,#8] (E10B40BD).
// Executes AFTER native18990 selected its collision-safe eye, BEFORE native
// 19D18..44 applies 0.4new+0.6old to only local EyeX/TargetX.
// Gate accepted ordinary Chase only; avoid axis-asymmetric yaw hysteresis by
// seeding old X from this collision result. It never changes collision output.
// Original continuation reloads all clobbered GPRs/FP before use. crm_gate is
// verified integer-only and does not clobber x17. Caller frame/SP untouched.
camera_r3_postcollision:
    mov x17, x30
    bl crm_gate
    mov x30, x17
    cbz x0, camera_r3_post_done
    cmp x0, x20
    b.ne camera_r3_post_done
    adrp x8, 0x1132000
    ldr s0, [sp, #8]
    str s0, [x8, #0xA30]
    ldr s0, [sp, #0x14]
    str s0, [x8, #0xA3C]
camera_r3_post_done:
    ldr s1, [sp, #8]
    ret
