// Candidate ONLY: x0 -> original 0x2C offset block, s0=used heldBlend [-1,1].
// Call after 18520, before original 18990 collision, chase-only common gate.
// Replaces old pose. Caller must pass the USED +270 value before restoring it.
// Clobbers x16, s0..s7, NZCV; no stack, external call, persistent state.
// Inherits finite sane original offset and finite heldBlend precondition.
// Horizontal ray yaw / original shoulder-side displacement remain invariant.
// This intentionally remaps target pitch to a body-centered neutral slope plus
// heldBlend; native eye/anchor table interpolation still runs in 18520.
framing_candidate:
    fmov w16, s0
    ldp s0, s1, [x0]
    ldr s2, [x0, #8]
    ldr s3, [x0, #0x18]
    ldr s4, [x0, #0x20]
    fsub s3, s3, s0
    fsub s4, s4, s2
    fmul s5, s3, s3
    fmadd s5, s4, s4, s5
    fsqrt s5, s5
    fcmp s5, #0.0
    b.le framing_done
    fdiv s3, s3, s5
    fdiv s4, s4, s5
    fmul s6, s0, s3
    fmadd s6, s2, s4, s6
    fneg s6, s6
    ldr s7, framing_depth
    fmax s7, s7, s6
    fsub s6, s7, s6
    fmsub s0, s6, s3, s0
    fmsub s2, s6, s4, s2
    fadd s5, s5, s6
    ldr s6, framing_lift
    fadd s1, s1, s6
    ldr s3, framing_center
    fsub s3, s3, s1
    fdiv s3, s3, s7
    fmov s4, w16
    fadd s3, s3, s4
    fmadd s3, s3, s5, s1
    stp s0, s1, [x0]
    str s2, [x0, #8]
    str s3, [x0, #0x1C]
    ldr s0, [x0, #0x10]
    fadd s0, s0, s6
    str s0, [x0, #0x10]
framing_done:
    ret
framing_depth:
    .word 0x453B8000 // 3000.0 minimum root horizontal depth
framing_lift:
    .word 0x42C80000 // 100.0
framing_center:
    .word 0x44610000 // 900.0
