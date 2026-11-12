// During the aim-release ease only, hand manual orbit the actual displayed
// yaw/pitch. Keep the native collision and the existing eye/FOV ease running.
// x21=P2, x25=G, x26=P, w0=radial right activity; tail-call the original
// recenter arbiter so R and aim-release ownership are still cancelled by hand.
r8_lower_manual_step:
    ldr w8, [x21, #0x510]
    and w9, w8, #0x30
    cmp w9, #0x30
    b.ne r8_step_original
    cbnz w0, r8_step_read
    tbz w8, #7, r8_step_original
r8_step_read:
    stp x19, x30, [sp, #-0x60]!
    str w0, [sp, #0x10]
    ldr w19, [x21, #0x50c]
    ldr x8, [x21, #0x500]
    cmp x8, x26
    b.ne r8_step_exit
    mov w8, #0x5020
    ldr w8, [x25, x8]
    ldr w9, [x21, #0x508]
    cmp w8, w9
    b.ne r8_step_exit
    add x8, x25, #0x14c
    ldp q16, q17, [x8]
    stp q16, q17, [sp, #0x20]
    // Six finite coordinates and a non-degenerate sight line. FOV/roll
    // remain subject to their existing native/ease checks.
    mov x9, #0
    mov x10, sp
    add x10, x10, #0x20
    fmov s0, wzr
r8_step_finite:
    ldr s1, [x10, x9]
    fabs s1, s1
    fadd s0, s0, s1
    add x9, x9, #4
    cmp x9, #24
    b.ne r8_step_finite
    fmov w9, s0
    ubfx w9, w9, #23, #8
    cmp w9, #255
    b.eq r8_step_exit
    ldp s0, s1, [sp, #0x2c]
    ldr s2, [sp, #0x34]
    ldp s3, s4, [sp, #0x20]
    ldr s5, [sp, #0x28]
    fsub s0, s0, s3
    fsub s1, s1, s4
    fsub s2, s2, s5
    fmul s3, s0, s0
    fmadd s3, s2, s2, s3
    mov w9, #0x35800000
    fmov s4, w9
    fcmp s3, s4
    b.ls r8_step_exit
    fmadd s3, s1, s1, s3
    fmov w9, s3
    ubfx w9, w9, #23, #8
    cmp w9, #255
    b.eq r8_step_exit
    fsqrt s3, s3
    fdiv s3, s1, s3
    str s3, [sp, #0x44]
    fmov s1, s2
    bl crm_atan2f
    str s0, [sp, #0x40]
    // Native FDF8 publication is outside P2. If it overlapped the read,
    // retain the preceding verified pose and retry next frame.
    dmb ishld
    add x8, x25, #0x14c
    ldp q0, q1, [x8]
    ldp q16, q17, [sp, #0x20]
    eor v2.16b, v0.16b, v16.16b
    eor v3.8b, v1.8b, v17.8b
    orr v2.16b, v2.16b, v3.16b
    umaxv b2, v2.16b
    umov w9, v2.b[0]
    cbnz w9, r8_step_exit
    ldr w9, [x21, #0x50c]
    cmp w9, w19
    b.ne r8_step_exit
    ldr w9, [x21, #0x510]
    mov w10, #0x31
    and w10, w9, w10
    cmp w10, #0x31
    b.ne r8_step_exit
    add x8, x21, #0x528
    str q16, [x8]
    str d17, [x8, #16]
    tbnz w9, #7, r8_step_post
    ldr s0, [sp, #0x40]
    str s0, [x21, #0x10]
    ldr s0, [sp, #0x44] // previous displayed sin(pitch)
    mov w10, #0x3333
    movk w10, #0x3eb3, lsl #16
    fmov s1, w10
    fadd s2, s0, s1
    mov w10, #0x6666
    movk w10, #0x3f26, lsl #16
    fmov s3, w10
    fmov s4, #0.5
    fcmp s2, #0.0
    fcsel s3, s3, s4, ge
    fdiv s4, s2, s3
    fmov s5, #1.0
    fmin s4, s4, s5
    fneg s5, s5
    fmax s4, s4, s5
    str s4, [x21, #0xc0]
    mov w10, #1
    str w10, [x21, #0xc4]
    str x26, [x21, #0xc8]
    fmul s4, s4, s3
    fsub s4, s4, s1
    fsub s0, s0, s4
    adrp x8, 0xb2c000
    add x8, x8, #0xea0
    ldr s1, [x21, #0x514]
    fmov s2, #8.0
    fmax s1, s1, s2
    str s1, [x21, #0x514]
    stp s0, s1, [x8]
    orr w9, w9, #0x80
    str w9, [x21, #0x510]
r8_step_post:
    dmb ish
    ldr w9, [x21, #0x50c]
    cmp w9, w19
    b.eq r8_step_exit
    // Never republish an old pose into a freshly committed room.
    str wzr, [x21, #0x510]
    str wzr, [x21, #4]
    str wzr, [x21, #0xc4]
r8_step_exit:
    ldr w0, [sp, #0x10]
    ldp x19, x30, [sp], #0x60
r8_step_original:
    b r6_rear_step

// Same arguments as camera_r5_ease. The normal orbit already encoded the
// requested ray in E0/Target. Ease the movement of the eye, then rebuild
// the ray from that eye so the stick has its full normal angular response
// on this very frame. E1, collision, roll and native final filtering survive.
r8_lower_manual_ease:
    ldr w8, [x0, #0x10]
    and w9, w8, #0x30
    cmp w9, #0x30
    b.ne r8_ease_other
    mov w3, wzr
    tbz w8, #7, r8_ease_original
    sub sp, sp, #0x40
    stp x0, x30, [sp]
    str x2, [sp, #16]
    ldr w9, [x0, #0xc]
    str w9, [sp, #24]
    ldur q1, [x2, #24]
    ldr q2, [x2]
    fsub v1.4s, v1.4s, v2.4s
    mov v1.s[3], wzr
    str q1, [sp, #32]
    bl camera_r5_ease
    ldp x0, x30, [sp]
    ldr x2, [sp, #16]
    ldr w8, [x0, #0xc]
    ldr w9, [sp, #24]
    cmp w8, w9
    b.ne r8_ease_return
    ldr w8, [x0, #0x10]
    mov w9, #0xb0
    and w9, w8, w9
    cmp w9, #0xb0
    b.ne r8_ease_return
    ldr q0, [sp, #32]
    adrp x9, 0xb2c000
    add x9, x9, #0xea0
    ldp s1, s2, [x9]
    fabs s3, s1
    mov w9, #0x35800000
    fmov s4, w9
    fcmp s3, s4
    b.ls r8_ease_ray
    // Extreme aimed pitch can lie beyond the free-camera range. Fade that
    // small endpoint discrepancy smoothly; never clamp the first displayed pose.
    ldr s3, [x0, #0x14]
    fdiv s3, s3, s2
    fmov s4, #1.0
    fmin s3, s3, s4
    fmov s4, wzr
    fmax s3, s3, s4
    fmov s4, #3.0
    fsub s4, s4, s3
    fsub s4, s4, s3
    fmul s3, s3, s3
    fmul s3, s3, s4
    fmul s1, s1, s3
    mov s2, v0.s[0]
    mov s3, v0.s[2]
    fmul s4, s2, s2
    fmadd s4, s3, s3, s4
    fmov s5, #1.0
    fcmp s4, s5
    b.lo r8_ease_ray
    fsqrt s4, s4
    mov s5, v0.s[1]
    fmul s6, s4, s4
    fmadd s6, s5, s5, s6
    fsqrt s6, s6
    fdiv s5, s5, s6
    fadd s5, s5, s1
    fmov s7, #1.0
    fmin s5, s5, s7
    fneg s7, s7
    fmax s5, s5, s7
    fmul s1, s5, s5
    fmov s7, #1.0
    fsub s1, s7, s1
    fsqrt s1, s1
    fmul s1, s1, s6
    fdiv s1, s1, s4
    fmul s2, s2, s1
    fmul s3, s3, s1
    fmul s5, s5, s6
    mov v0.s[0], v2.s[0]
    mov v0.s[1], v5.s[0]
    mov v0.s[2], v3.s[0]
r8_ease_ray:
    ldur q2, [x2, #24]
    str q2, [sp, #48]
    ldr q1, [x2]
    fadd v0.4s, v0.4s, v1.4s
    stur d0, [x2, #24]
    umov w8, v0.s[2]
    str w8, [x2, #32]
    dmb ish
    adrp x8, 0xb1a000
    ldr x8, [x8, #0xe08]
    cmp x8, x25
    b.ne r8_ease_revert
    mov w9, #0x5020
    ldr w9, [x8, x9]
    ldr w10, [x0, #8]
    cmp w9, w10
    b.ne r8_ease_revert
    adrp x8, 0x113b000
    ldr x8, [x8, #0x398]
    cmp x8, x26
    b.ne r8_ease_revert
    ldr w8, [x0, #0xc]
    ldr w9, [sp, #24]
    cmp w8, w9
    b.eq r8_ease_return
r8_ease_revert:
    ldr d0, [sp, #48]
    ldr w8, [sp, #56]
    stur d0, [x2, #24]
    str w8, [x2, #32]
r8_ease_return:
    add sp, sp, #0x40
    ret
r8_ease_other:
    tbz w8, #7, r8_ease_original
    add x9, x0, #0x10
    ldaxr w8, [x9]
    tbz w8, #7, r8_ease_abandon
    and w8, w8, #0xffffff7f
    stlxr w10, w8, [x9]
    b r8_ease_original
r8_ease_abandon:
    clrex
r8_ease_original:
    b camera_r5_ease
