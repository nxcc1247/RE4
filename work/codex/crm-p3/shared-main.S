crm_gate:
    adrp x0, 0x113b000
    ldr x0, [x0, #0x398]
    adrp x1, 0xb1a000
    ldr x1, [x1, #0xe08]
    cbz x0, crm_gate_fail
    cbz x1, crm_gate_fail
    ldrb w2, [x0, #0x114]
    cbnz w2, crm_gate_fail
    ldrb w2, [x0, #0x115]
    cmp w2, #3
    b.hi crm_gate_fail
    ldr w2, [x0, #0x544]
    tbnz w2, #1, crm_gate_fail
    ldr w2, [x1, #0x1a8]
    tbnz w2, #31, crm_gate_fail
    tbnz w2, #28, crm_gate_fail
    adrp x8, 0x1131000
    ldrb w2, [x8, #0x76c]
    cmp w2, #0xa
    b.ne crm_gate_fail
    adrp x8, 0x124e000
    ldr x8, [x8, #0xc50]
    tbnz x8, #4, crm_gate_fail
    mov w2, #0x5090
    add x2, x1, x2
    ldr w3, [x2]
    mov w8, #0x9060
    movk w8, #0x1414, lsl #16
    tst w3, w8
    b.ne crm_gate_fail
    ldr w3, [x2, #4]
    mov w8, #0xa002
    movk w8, #0x1064, lsl #16
    tst w3, w8
    b.ne crm_gate_fail
    ldr w3, [x2, #8]
    mov w8, #0x8000
    movk w8, #0x4000, lsl #16
    tst w3, w8
    b.ne crm_gate_fail
    ldr w3, [x2, #0xc]
    tst w3, #0x800
    b.ne crm_gate_fail
    ret
crm_gate_fail:
    mov x0, xzr
    ret

// Shared fixed-time angle reduction. s0 input/output; clobbers s1/s2/NZCV.
// All callers must reject non-finite/corrupt angle state (input uses |a|<=16).
// Truncating by 2*pi and correcting once matches [-pi,+pi] endpoint handling
// for the bounded gameplay angles, without a potentially unbounded loop.
crm_wrap:
    ldr s1, crm_two_pi
    fdiv s2, s0, s1
    frintz s2, s2
    fmul s2, s2, s1
    fsub s0, s0, s2
    ldr s1, crm_pi
    fcmp s0, s1
    b.le crm_wrap_low
    fadd s1, s1, s1
    fsub s0, s0, s1
    ret
crm_wrap_low:
    fneg s2, s1
    fcmp s0, s2
    b.ge crm_wrap_done
    fadd s1, s1, s1
    fadd s0, s0, s1
crm_wrap_done:
    ret

.p2align 2
input_mag2:          .word 0x44610000 // 900.0f
input_turn_rate:     .word 0x3e4ccccd // 0.20f
input_forward_limit: .word 0x3f9c28f6 // 1.22f
crm_pi:              .word 0x40490fdb
crm_two_pi:          .word 0x40c90fdb

