// Switch RE4 1.0.2, flat addresses; BL hook at 0x19CCC.
// Shared: crm_gate, crm_wrap. Builder defines crm_atan2f=0x654090,
// crm_cosf=0x654050, crm_sinf=0x654060, crm_calc_offset=0x18520.
// sinf/cosf verified through JUMP_SLOT records 6B55B0/6B5598 and GOT
// B24EE8/B24EE0. State address is provisional pending parent audit.
// State+18 is CAMERA relative yaw, never player yaw.
// Capture pairs prior published camera with current base: transition,
// collision/smoothing residuals and cross-thread cadence remain hardware unknown.
camera_hook:
    stp x29, x30, [sp, #-0x60]!
    stp x21, x22, [sp, #0x10]
    stp x23, x24, [sp, #0x20]
    stp x25, x26, [sp, #0x30]
    stp d8, d9, [sp, #0x40]
    str wzr, [sp, #0x58]
    str wzr, [sp, #0x5C]
    mov x24, x0
    mov x23, x1
    add x22, sp, #0xB8
    adrp x21, 0xB2C000
    add x21, x21, #0x740
    // One attempt only. Never spin on the input thread.
    ldaxr w8, [x21]
    cbnz w8, camera_busy
    mov w10, #1
    stxr w9, w10, [x21]
    cbnz w9, camera_busy
    str w10, [sp, #0x5C]
    bl crm_gate
    cbz x0, camera_invalid
    cmp x0, x20
    b.ne camera_invalid
    mov x26, x0
    mov x25, x1
    bl camera_r5_prepare
    tbnz w0, #31, camera_invalid
    strb w0, [sp, #0x59]
    cbnz w0, camera_r5_freshness
    ldrb w8, [x24, #0x222]
    cbnz w8, camera_invalid
camera_r5_freshness:
    // Check freshness even while invalid. Saturate timeout until a NEW epoch;
    // otherwise a stale producer would cause automatic pin/re-pin cycles.
    ldr w8, [x21, #0x1C]
    cbz w8, camera_invalid
    ldr w9, [x21, #0x20]
    cmp w8, w9
    b.ne camera_fresh
    ldr w9, [x21, #0x24]
    cmp w9, #8
    b.hs camera_invalid
    add w9, w9, #1
    str w9, [x21, #0x24]
    cmp w9, #8
    b.hs camera_invalid
    b camera_input
camera_fresh:
    str w8, [x21, #0x20]
    str wzr, [x21, #0x24]
camera_input:
    // Same mode selector and signed horizontal byte as 19BF0..19C20.
    adrp x8, 0xB25000
    ldr x9, [x8, #0xDD0]
    ldr x8, [x8, #0xDA8]
    ldr w9, [x9]
    add x10, x8, #0xC0
    add x8, x8, #8
    cmp w9, #1
    csel x8, x10, x8, eq
    ldrsb w8, [x8]
    str w8, [sp, #0x54]
    ldr s0, [x22, #8]
    ldr s1, [x22, #0x28]
    bl camera_checked_atan
    fmov s8, s0
    ldr w8, [x21, #4]
    cbz w8, camera_capture
    ldr x8, [x21, #8]
    cmp x8, x26
    b.eq camera_orbit
camera_capture:
    // Require horizontal stick deadzone; do not capture a large active look.
    ldr w8, [sp, #0x54]
    cmp w8, #0
    cneg w9, w8, mi
    cmp w9, #12
    b.hi camera_invalid
    ldr s0, [x25, #0x158]
    ldr s1, [x25, #0x160]
    ldr s2, [x25, #0x14C]
    ldr s3, [x25, #0x154]
    fsub s0, s0, s2
    fsub s1, s1, s3
    bl camera_checked_atan
    ldr w8, [x24, #0x274]
    and w9, w8, #0x7F800000
    mov w10, #0x7F800000
    cmp w9, w10
    b.eq camera_invalid
    str w8, [x21, #0x18]
    stp s0, s8, [x21, #0x10]
    str x26, [x21, #8]
    mov w8, #1
    str w8, [x21, #4]
camera_orbit:
    bl camera_r4_auto_orbit
    ldr w8, [sp, #0x54]
    cmp w8, #0
    cneg w9, w8, mi
    cmp w9, #12
    b.ls camera_rotate
    // Clamp signed input to [-63,63]. Deadzone is 12/63 ~= 0.19.
    mov w9, #63
    cmp w8, w9
    csel w8, w9, w8, gt
    neg w9, w9
    cmp w8, w9
    csel w8, w9, w8, lt
    scvtf s9, w8
    fabs s0, s9
    fmul s9, s9, s0
    // -0.06/(63*63); sign and speed remain a single-batch hardware test.
    mov w9, #0x9FB3
    movk w9, #0xB77D, lsl #16
    fmov s0, w9
    fmul s9, s9, s0
    ldr w8, [x25, #0xA4]
    and w9, w8, #0x7F800000
    mov w10, #0x7F800000
    cmp w9, w10
    b.eq camera_invalid
    fmov s0, w8
    fmov s1, wzr
    fmax s0, s0, s1
    fmov s1, #3.0
    fmin s0, s0, s1
    fmul s9, s9, s0
    ldr s0, [x21, #0x10]
    fadd s0, s0, s9
    bl crm_wrap
    str s0, [x21, #0x10]
    ldr s0, [x21, #0x14]
    fadd s0, s0, s9
    bl crm_wrap
    str s0, [x21, #0x14]
// Candidate replacement of camera_rotate through camera_columns only.
// Ordinary Chase pin already gated/locked; x21 state, x22 stack base matrix.
// Build a world-up visual camera basis from held baseTarget yaw. Translation
// is untouched; player/skeleton/collision transforms are not written.
// Preserve manual horizontal orbit and relative +274 consumer override.
camera_rotate:
    ldr s8, [x21, #0x14]
    fmov s0, s8
    bl crm_cosf
    fmov s9, s0
    fmov s0, s8
    bl crm_sinf
    fmov s1, wzr
    stp s9, s1, [x22]
    str s0, [x22, #8]
    fmov s2, #1.0
    stp s1, s2, [x22, #0x10]
    str s1, [x22, #0x18]
    fneg s0, s0
    stp s0, s1, [x22, #0x20]
    str s9, [x22, #0x28]

    // Temporarily override only the offset consumer. Keep original spring state.
    ldr w8, [x24, #0x274]
    str w8, [sp, #0x50]
    ldr w8, [x21, #0x18]
    str w8, [x24, #0x274]
    // Keep P2 lock through restore/offset/align/ease; input never spins.
    // Pitch wrapper does not reacquire P2. Its native18520 call is bounded.
    ldrb w8, [x24, #0x222]
    strb w8, [sp, #0x58]
    ldrb w8, [sp, #0x59]
    cbz w8, camera_r5_pitch_init_ready
    strb wzr, [x24, #0x222]
camera_r5_pitch_init_ready:
    mov x0, x24
    mov x1, x23
    bl pitch_mainbridge
    ldrb w8, [sp, #0x58]
    strb w8, [x24, #0x222]
    ldr w8, [sp, #0x50]
    str w8, [x24, #0x274]
    b camera_return
camera_invalid:
    adrp x8, 0xb2c000
    str wzr, [x8, #0xc80]
    str wzr, [x8, #0xc98]
    str wzr, [x21, #4]
    stlr wzr, [x21]
    str wzr, [sp, #0x5C]
    b camera_original
camera_busy:
    clrex
camera_original:
    mov x0, x24
    mov x1, x23
    bl pitch_mainbridge
camera_return:
    // R1 common chase-only path; s0 is the actual native offset pitch token.
    // crm_gate is integer-only and preserves it for framing.
    bl crm_gate
    cbz x0, camera_pose_done
    cmp x0, x20
    b.ne camera_pose_done
    mov x25, x1
    // All four modules are identity-bound; absent RTLD keeps original pose.
    ldr x16, [x21, #0xA8]
    cbz x16, camera_pose_done
    blr x16
    cbz w0, camera_pose_done
camera_follow:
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
camera_r5_no_lock:
    ldp d8, d9, [sp, #0x40]
    ldp x25, x26, [sp, #0x30]
    ldp x23, x24, [sp, #0x20]
    ldp x21, x22, [sp, #0x10]
    ldp x29, x30, [sp], #0x60
    ret
// Only called with lock held and this wrapper's frame active. A rejected vector
// branches to the wrapper's cleanup directly; it never returns through its BL.
// |x|+|z| must be finite and >=2^-20, avoiding zero/uninitialized camera/base.
camera_checked_atan:
    fabs s2, s0
    fabs s3, s1
    fadd s2, s2, s3
    mov w9, #0x7F800000
    fmov s3, w9
    fcmp s2, s3
    b.hs camera_invalid
    mov w9, #0x35800000
    fmov s3, w9
    fcmp s2, s3
    b.lo camera_invalid
    b crm_atan2f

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
