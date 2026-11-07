// Only reached when P4R1's ordinary camera gate returned zero. x0 is the
// vault gate result. A vault takes its original successor with x0 intact.
r2_wall_select:
    cbz x0, r2_check_hold
    b 0x28b04c
r2_check_hold:
    cbz x20, r2_return_native
    adrp x8, 0xb2c000
    ldr x9, [x8, #0x7a0]
    cbz x9, r2_return_native
    ldr x9, [x8, #0x7a8]
    cbz x9, r2_return_native
    ldrh w9, [x20, #0x114]
    cmp w9, #0x600
    b.ne r2_return_native
    stp x29, x30, [sp, #-0x90]!
    stp x21, x22, [sp, #0x10]
    mrs x9, fpsr
    str w9, [sp, #0x70]
    add x21, sp, #0x90
    bl 0x5a1b28
    cbz x0, r2_finish
    cmp x0, x20
    b.ne r2_finish
    // The original frame stores solved Eye, desired Eye, near point and Target.
    // All inputs must be finite before calling the native matrix and ray code.
    add x0, x21, #8
    bl r2_finite_xyz
    cbz w0, r2_finish
    add x0, x21, #0x28
    bl r2_finite_xyz
    cbz w0, r2_finish
    add x0, x21, #0x34
    bl r2_finite_xyz
    cbz w0, r2_finish
    add x0, x21, #0x40
    bl r2_finite_xyz
    cbz w0, r2_finish
    ldur q0, [x21, #8]
    ldr q1, [x21, #0x28]
    mov v0.s[3], wzr
    mov v1.s[3], wzr
    fcmeq v2.4s, v0.4s, v1.4s
    mov w8, #-1
    mov v2.s[3], w8
    uminv s2, v2.4s
    fmov w8, s2
    cbnz w8, r2_finish
    // Candidate keeps collision-solved X and desired Y/Z until the new ray hits.
    ldr w8, [x21, #8]
    str w8, [sp, #0x20]
    ldur x8, [x21, #0x2c]
    stur x8, [sp, #0x24]
    str wzr, [sp, #0x2c]
    add x0, x21, #0x58
    add x1, x21, #0x34
    add x2, sp, #0x30
    bl 0x279a30
    add x0, x21, #0x58
    add x1, sp, #0x20
    add x2, sp, #0x40
    bl 0x279a30
    add x0, sp, #0x30
    bl r2_finite_xyz
    cbz w0, r2_finish
    add x0, sp, #0x40
    bl r2_finite_xyz
    cbz w0, r2_finish
    ldr q0, [sp, #0x30]
    ldr q1, [sp, #0x40]
    mov v0.s[3], wzr
    mov v1.s[3], wzr
    fsub v1.4s, v1.4s, v0.4s
    mov v1.s[3], wzr
    fmul v2.4s, v1.4s, v1.4s
    faddp v2.4s, v2.4s, v2.4s
    faddp s2, v2.2s
    fmov w9, s2
    mov w8, #0x7f800000
    cmp w9, w8
    b.hs r2_finish
    mov w8, #0x39800000
    cmp w9, w8
    b.lo r2_finish
    str s2, [sp, #0x74]
    str q1, [sp, #0x80]
    ldp s0, s1, [sp, #0x30]
    ldr s2, [sp, #0x38]
    ldp s3, s4, [sp, #0x40]
    ldr s5, [sp, #0x48]
    add x0, sp, #0x50
    add x1, sp, #0x60
    bl 0x10940
    tbz w0, #0, r2_compose
    add x0, sp, #0x50
    bl r2_finite_xyz
    cbz w0, r2_finish
    ldr q0, [sp, #0x30]
    ldr q2, [sp, #0x50]
    mov v0.s[3], wzr
    mov v2.s[3], wzr
    fsub v2.4s, v2.4s, v0.4s
    mov v2.s[3], wzr
    ldr q1, [sp, #0x80]
    fmul v3.4s, v2.4s, v1.4s
    faddp v3.4s, v3.4s, v3.4s
    faddp s3, v3.2s
    ldr s4, [sp, #0x74]
    fdiv s3, s3, s4
    fmov w9, s3
    and w9, w9, #0x7fffffff
    mov w8, #0x7f800000
    cmp w9, w8
    b.hs r2_finish
    fmov s4, #1.125
    fmul s3, s3, s4
    fmov s4, #0.125
    fsub s3, s3, s4
    fmov s4, wzr
    fmax s3, s3, s4
    fmov s4, #1.0
    fmin s3, s3, s4
    ldur q0, [x21, #0x34]
    ldr q1, [sp, #0x20]
    mov v0.s[3], wzr
    fsub v1.4s, v1.4s, v0.4s
    mov v1.s[3], wzr
    fmla v0.4s, v1.4s, v3.s[0]
    str q0, [sp, #0x20]
r2_compose:
    ldr q0, [sp, #0x20]
    ldr q1, [x21, #0x40]
    ldr q2, [x21, #0x28]
    mov v1.s[3], wzr
    mov v2.s[3], wzr
    fsub v1.4s, v1.4s, v2.4s
    mov v1.s[3], wzr
    // Reject a zero view vector as well as overflow in either composed point.
    fabs v2.4s, v1.4s
    faddp v2.4s, v2.4s, v2.4s
    faddp s2, v2.2s
    fcmp s2, #0.0
    b.le r2_finish
    fadd v1.4s, v1.4s, v0.4s
    str q1, [sp, #0x60]
    add x0, sp, #0x20
    bl r2_finite_xyz
    cbz w0, r2_finish
    add x0, sp, #0x60
    bl r2_finite_xyz
    cbz w0, r2_finish
    // Commit only after both points validate. Publish exactly three components each.
    ldp w8, w9, [sp, #0x20]
    ldr w10, [sp, #0x28]
    stp w8, w9, [x21, #8]
    str w10, [x21, #0x10]
    ldp w8, w9, [sp, #0x60]
    ldr w10, [sp, #0x68]
    stp w8, w9, [x21, #0x14]
    str w10, [x21, #0x1c]
r2_finish:
    ldr w9, [sp, #0x70]
    msr fpsr, x9
    ldp x21, x22, [sp, #0x10]
    ldp x29, x30, [sp], #0x90
r2_return_native:
    b 0x290b18
r2_finite_xyz:
    ldp w8, w9, [x0]
    ldr w10, [x0, #8]
    and w8, w8, #0x7fffffff
    and w9, w9, #0x7fffffff
    and w10, w10, #0x7fffffff
    mov w11, #0x7f800000
    cmp w8, w11
    ccmp w9, w11, #2, lo
    ccmp w10, w11, #2, lo
    cset w0, lo
    ret
