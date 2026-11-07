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
    // Conservative candidate: only finite solved Eye and desired Eye/Target
    // are required. No ray/origin/near-point validation is performed.
    add x0, x21, #8
    bl r2_finite_xyz
    cbz w0, r2_finish
    add x0, x21, #0x28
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
    // Conservative native-collision candidate. Form the desired optical
    // direction (desiredTarget - desiredEye), compose Target as
    // solvedEye + direction, and leave solved Eye untouched.
    ldur q0, [x21, #8]
    ldr q1, [x21, #0x28]
    ldr q2, [x21, #0x40]
    mov v0.s[3], wzr
    mov v1.s[3], wzr
    mov v2.s[3], wzr
    // If solved Eye equals desired Eye on all three axes, keep frame unchanged.
    fcmeq v3.4s, v0.4s, v1.4s
    mov w8, #-1
    mov v3.s[3], w8
    uminv s3, v3.4s
    fmov w8, s3
    cbnz w8, r2_finish
    // Desired direction = desiredTarget - desiredEye.
    fsub v1.4s, v2.4s, v1.4s
    mov v1.s[3], wzr
    // Direction must be finite and nonzero to define an optical axis.
    add x0, sp, #0x30
    str q1, [sp, #0x30]
    bl r2_finite_xyz
    cbz w0, r2_finish
    fabs v3.4s, v1.4s
    faddp v3.4s, v3.4s, v3.4s
    faddp s3, v3.2s
    fcmp s3, #0.0
    b.le r2_finish
    // New Target = solved Eye + desired direction.
    fadd v2.4s, v0.4s, v1.4s
    mov v2.s[3], wzr
    str q2, [sp, #0x40]
    add x0, sp, #0x40
    bl r2_finite_xyz
    cbz w0, r2_finish
    // Commit only the composed Target. Solved Eye is never rewritten.
    ldp w8, w9, [sp, #0x40]
    ldr w10, [sp, #0x48]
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
