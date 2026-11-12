// Independent full R4 free/chase gate candidate. MAIN-relative PC labels.
// Same ABI as crm_gate: return x0=P/0,x1=G; scratchx2/x3/x8..10,NZCV.
// New allowlist is ordinary0..3 OR unheld standard-gun reload4/sub0..3 OR
// exact owned unheld ready1/sub0 produced by native reload completion.
// Held4 is rejected by the common tail; raise0 and other ready substates stay out.
crm_gate:
    adrp x0, 0x113b000
    ldr x0, [x0, #0x398]
    adrp x1, 0xb1a000
    ldr x1, [x1, #0xe08]
    cbz x0, reload_r4_fail
    cbz x1, reload_r4_fail
    ldrh w2, [x0, #0x114]
    bic w3, w2, #0x300
    cbz w3, reload_r4_common
    cmp w2, #0x600
    b.ne reload_r4_fail
    ldrh w2, [x0, #0x116]
    bic w3, w2, #0x300
    cmp w3, #4
    b.eq reload_r4_gun
    cmp w2, #0x404
    b.ne r6_unheld_check_ready
    adrp x8, 0x1265000
    ldr x8, [x8, #0xa28]
    adrp x9, 0x327000
    add x9, x9, #0xf0
    cmp x8, x9
    b.eq r6_unheld_gun_ok
    b reload_r4_fail
r6_unheld_check_ready:
    cmp w2, #1
    b.ne reload_r4_fail
    adrp x8, 0xb2c000
    ldr x8, [x8, #0x768]
    cmp x8, x0
    b.ne reload_r4_fail
reload_r4_gun:
    adrp x8, 0x1265000
    ldr x8, [x8, #0xa28]
    adrp x9, 0x31c000
    add x9, x9, #0xc60
    cmp x8, x9
    b.eq r6_unheld_gun_ok
    adrp x9, 0x335000
    add x9, x9, #0x1a0
    cmp x8, x9
    b.eq r6_unheld_gun_ok
    adrp x9, 0x327000
    add x9, x9, #0xf0
    cmp x8, x9
    b.ne reload_r4_fail
r6_unheld_gun_ok:
    ldr x8, [x0, #0x938]
    cbz x8, reload_r4_fail
    ldr x8, [x8, #0x38]
    cbz x8, reload_r4_fail
reload_r4_common:
    ldr w2, [x0, #0x544]
    tbnz w2, #1, reload_r4_fail
    ldr w2, [x1, #0x1a8]
    tbnz w2, #31, reload_r4_fail
    tbnz w2, #28, reload_r4_fail
    adrp x8, 0x1131000
    ldrb w2, [x8, #0x76c]
    cmp w2, #0xa
    b.ne reload_r4_fail
    adrp x8, 0x124e000
    ldr x8, [x8, #0xc50]
    tbnz x8, #4, reload_r4_fail
    mov w2, #0x5090
    add x2, x1, x2
    ldr x3, [x2]
    ldr x8, reload_r4_mask01
    tst x3, x8
    b.ne reload_r4_fail
    ldr x3, [x2, #8]
    ldr x8, reload_r4_mask23
    tst x3, x8
    b.ne reload_r4_fail
    ret
reload_r4_fail:
    mov x0, xzr
    ret
reload_r4_mask01: .word 0x14149060,0x1064a002
reload_r4_mask23: .word 0x40008000,0x00000800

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
    fabs s2, s0
    fcmp s2, s1
    b.le crm_wrap_done
    fadd s1, s1, s1
    fneg s2, s1
    fcmp s0, #0.0
    fcsel s1, s1, s2, gt
    fsub s0, s0, s1
crm_wrap_done:
    ret

.p2align 2
crm_pi:              .word 0x40490fdb
crm_two_pi:          .word 0x40c90fdb


