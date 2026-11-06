// P4R1 fixed flat anchors. Enter these wrappers by B, never BL.
// Left anchor 0x1e9f64, right anchor 0x29fec4. Symbols ending in _native
// below are whole P4R1 continuations, not helper ABI calls.
r2_left_agreement:
    stp x0,x1,[sp,#-64]!
    stp x2,x3,[sp,#16]
    stp x4,x5,[sp,#32]
    str x30,[sp,#48]
    ldr x0,[x8,#0x20]
    ldr x1,[x22,#0x70]
    bl r2_check_pair
    cmp w0,#0
    ldr x30,[sp,#48]
    ldp x4,x5,[sp,#32]
    ldp x2,x3,[sp,#16]
    ldp x0,x1,[sp],#64
    b.ne 0x1ea1f8
    ldp w9,w10,[x8,#0x20]
    b 0x1e9f68
r2_right_agreement:
    stp x0,x1,[sp,#-64]!
    stp x2,x3,[sp,#16]
    stp x4,x5,[sp,#32]
    str x30,[sp,#48]
    mov x0,x10
    ldrsb w1,[x19,#8]
    ldrsb w2,[x19,#9]
    orr x1,x1,x2,lsl #32
    bl r2_check_pair
    cmp w0,#0
    ldr x30,[sp,#48]
    ldp x4,x5,[sp,#32]
    ldp x2,x3,[sp,#16]
    ldp x0,x1,[sp],#64
    b.ne 0x2a07f8
    lsr x12,x10,#32
    b 0x29fec8
// x0 and x1 hold packed pairs of signed 32-bit raw and mapped native axes.
// The native game quantizes individual channels well beyond its radial deadzone.
// Keep those smaller raw directions. Reject only a gross per-axis contradiction.
r2_check_pair:
    mov w2,#2
r2_axis:
    eor w5,w0,w1
    cmp w0,#0
    cneg w3,w0,mi
    cmp w1,#0
    cneg w4,w1,mi
    cmp w3,#6,lsl #12
    b.lo r2_guard_still
    cmp w4,#2
    b.ls r2_mismatch
r2_guard_still:
    cmp w3,#1,lsl #12
    b.hi r2_guard_sign
    cmp w4,#20
    b.hs r2_mismatch
r2_guard_sign:
    tbz w5,#31,r2_guard_next
    cmp w3,#2,lsl #12
    b.lo r2_guard_next
    cmp w4,#16
    b.hs r2_mismatch
r2_guard_next:
    lsr x0,x0,#32
    lsr x1,x1,#32
    subs w2,w2,#1
    b.ne r2_axis
    mov w0,wzr
    ret
r2_mismatch:
    mov w0,#1
    ret
