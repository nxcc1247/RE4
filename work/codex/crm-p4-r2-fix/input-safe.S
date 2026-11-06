// FullKey 22149C, Handheld 22193C, JoyDual 221DF0. Native hooks call with BL.
// Two Npad IDs share x20 (the normalizer output) during one game poll.
// gyro_poll clears B2CC00 before its native 25F680. In a single accepted report
// keep all four calibrated raw axes. On subsequent accepted reports for the
// same output, use the four full-width clamped values the native game is about
// to store at x20+C,E,10,12. A rejected/disconnected report never reaches a
// hook. Consumers retain the existing descriptor/epoch proof and miss fallback.
// No new persistent state. Native GPRs, flags, SP, LR and FP state are preserved.
p4r2_input_capture:
    stp x9, x10, [sp, #-32]!
    mrs x9, nzcv
    str x9, [sp, #16]
    adrp x9, 0xb2c000
    add x9, x9, #0xc00
    ldar x10, [x9]
    stlr xzr, [x9]
    cmp x10, x20
    b.eq p4r2_input_merged
    ldr x10, [x22, #0x10]
    str x10, [x9, #8]
    ldr x10, [x22, #0x18]
    b p4r2_input_publish
p4r2_input_merged:
    // All three original producers own w26=LX, w28=LY, w27=RX, w8=RY.
    orr x10, x26, x28, lsl #32
    str x10, [x9, #8]
    orr x10, x27, x8, lsl #32
p4r2_input_publish:
    str x10, [x9, #0xc8]
    stlr x20, [x9]
    ldr x9, [sp, #16]
    msr nzcv, x9
    ldp x9, x10, [sp], #32
    strh w26, [x20, #0xc]
    ret

