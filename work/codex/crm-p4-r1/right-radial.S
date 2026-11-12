// Shared leaf. Inputs w8=X, w9=Y, w10=full scale (32767 raw or 63 MID).
// Outputs w0=active, s0=X velocity share, s1=Y velocity share.
// Clobbers x11,x12,s2..s6; preserves x8..x10, FPCR/FPSR, NZCV and LR.
// No state, no allocation, no memory access except the constant.
right_r6_radial:
    mrs x11, nzcv
    mrs x12, fpsr
    cmp w10, #63
    b.eq right_r6_mid
    mov w0, #32767
    cmp w10, w0
    b.ne right_r6_zero
    sxth w0, w8
    cmp w0, w8
    b.ne right_r6_zero
    sxth w0, w9
    cmp w0, w9
    b.ne right_r6_zero
    b right_r6_axes
right_r6_mid:
    sxtb w0, w8
    cmp w0, w8
    b.ne right_r6_zero
    sxtb w0, w9
    cmp w0, w9
    b.ne right_r6_zero
right_r6_axes:
    scvtf s0, w8
    scvtf s1, w9
    scvtf s2, w10
    fneg s3, s2
    // -32768 has the same magnitude as +32767. MID is an s8 container
    // whose physical cardinal scale saturates at +/-63.
    fmax s0, s0, s3
    fmin s0, s0, s2
    fmax s1, s1, s3
    fmin s1, s1, s2
    fmul s4, s0, s0
    fmadd s4, s1, s1, s4
    fsqrt s4, s4
    ldr s3, right_r6_dead_fraction
    fmul s3, s2, s3
    fcmp s4, s3
    b.ls right_r6_zero
    // t = (min(radius, full) - dead) / (full - dead).
    fmin s5, s4, s2
    fsub s5, s5, s3
    fsub s2, s2, s3
    fdiv s5, s5, s2
    // Both axes share the same gain t*(0.5 + 0.5*t)/radius.
    fmov s6, #0.5
    fmadd s6, s5, s6, s6
    fmul s5, s5, s6
    fdiv s5, s5, s4
    fmul s0, s0, s5
    fmul s1, s1, s5
    mov w0, #1
    b right_r6_return
right_r6_zero:
    mov w0, wzr
    fmov s0, wzr
    fmov s1, wzr
right_r6_return:
    msr fpsr, x12
    msr nzcv, x11
    ret
right_r6_dead_fraction: .word 0x3e020821 // float32(8/63)
