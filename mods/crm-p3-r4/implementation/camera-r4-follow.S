// Standalone AAPCS64 helper, module-independent. No fixed addresses.
// x0=actual base3x4, x1=local offsets(E0+0,E1+C,T+18), x2=64B state,
// x3=original main+2797A0 inverse function, x4=player, w5=scene tag,
// w6=force reset, s0=dt. Gate rejection MUST externally clear state+C.
// State: +00 player64, +08 scene32, +0C valid32, +10 previous raw XZ,
// +18 previous raw Y, +20 filtered XZ; other bytes reserved.
// Only horizontal base translation is filtered: keep=3/(3+2*dt), equivalent time constant1.5.
// Horizontal component lag capped at +/-128 (Euclidean upper bound181.02).
// Raw anchor jump >1024 on ANY axis, dt outside (0,3], identity/init change
// resets immediately. All constants are new tunable choices, not engine facts.
// R3 base never changes. Native full inverse converts world lag to local;
// E0, E1 and Target get the SAME vector. E1==Target must survive follow so
// collision retracts along the view ray. The pivot can lag <=182 world units.
// x18 and x19..29/d8..15 preserved; standard caller-saved GPR/SIMD/NZCV clobber.
// FPCR not modified; FPSR arithmetic flags may change, as in ordinary AAPCS calls.
// Non-finite raw translation rejects before any state-position/offset write.
// Caller guarantees finite base rotation. Singular inverse falls back.

follow_camera:
    stp x19, x20, [sp, #-0x60]!
    stp x29, x30, [sp, #0x10]
    mov x19, x1
    mov x20, x2
    ldr s1, [x0, #0xC]
    ldr s2, [x0, #0x2C]
    ins v1.s[1], v2.s[0]
    ldr s4, [x0, #0x1C]
    fabs v2.2s, v1.2s
    fmaxp v2.2s, v2.2s, v2.2s
    fabs s3, s4
    fmax s2, s2, s3
    mov w8, #0x7F800000
    fmov s3, w8
    fcmp s2, s3
    b.hs follow_invalid
    cbnz w6, follow_reset
    ldr x8, [x20]
    cmp x8, x4
    b.ne follow_reset
    ldp w8, w9, [x20, #8]
    cmp w8, w5
    ccmp w9, #0, #4, eq
    b.eq follow_reset
    fmov s2, #3.0
    fcmp s0, s2
    b.hi follow_reset
    fcmp s0, #0.0
    b.le follow_reset
    fadd s0, s0, s0
    fadd s0, s0, s2
    fdiv s0, s2, s0
    ldr d2, [x20, #0x10]
    fsub v2.2s, v1.2s, v2.2s
    fabs v2.2s, v2.2s
    fmaxp v2.2s, v2.2s, v2.2s
    ldr s3, [x20, #0x18]
    fsub s3, s4, s3
    fabs s3, s3
    fmax s2, s2, s3
    mov w8, #0x44800000
    fmov s3, w8
    fcmp s2, s3
    b.hi follow_reset
    ldr d2, [x20, #0x20]
    fsub v2.2s, v2.2s, v1.2s
    dup v0.2s, v0.s[0]
    fmul v2.2s, v2.2s, v0.2s
    mov w8, #0x43000000
    dup v3.2s, w8
    fmin v2.2s, v2.2s, v3.2s
    fneg v3.2s, v3.2s
    fmax v2.2s, v2.2s, v3.2s
    str d2, [sp, #0x50]
    fadd v3.2s, v1.2s, v2.2s
    str d3, [x20, #0x20]
    str d1, [x20, #0x10]
    str s4, [x20, #0x18]
    add x1, sp, #0x20
    blr x3
    cbz w0, follow_invalid
    ldp s0, s1, [sp, #0x50]
    add x8, sp, #0x20
    mov w9, #3
follow_point_loop:
    ldr s2, [x8]
    ldr s3, [x8, #8]
    fmul s2, s2, s0
    fmadd s2, s3, s1, s2
    ldr s3, [x19]
    ldr s4, [x19, #0x18]
    fadd s3, s3, s2
    fadd s4, s4, s2
    str s3, [x19]
    str s4, [x19, #0x18]
    ldr s5, [x19, #0xC]
    fadd s5, s5, s2
    str s5, [x19, #0xC]
    add x19, x19, #4
    add x8, x8, #0x10
    subs w9, w9, #1
    b.ne follow_point_loop
    b follow_done
follow_reset:
    str x4, [x20]
    mov w8, #1
    stp w5, w8, [x20, #8]
    str d1, [x20, #0x10]
    str s4, [x20, #0x18]
    str d1, [x20, #0x20]
    b follow_done
follow_invalid:
    str wzr, [x20, #0xC]
follow_done:
    ldp x29, x30, [sp, #0x10]
    ldp x19, x20, [sp], #0x60
    ret
