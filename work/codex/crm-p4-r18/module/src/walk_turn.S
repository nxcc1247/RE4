.section .text.walk_turn,"ax",%progbits
.p2align 2

// x20 and x21 already passed the gameplay/Chase gate. It also admits some
// reloads; leave those and each held stance on the original input path.
.macro ordinary_walk other
    mov w8, #0x850               // RUN, firearm ready, knife ready
    tst w28, w8
    b.ne \other
    ldrh w8, [x20, #0x114]
    bic w8, w8, #0x300
    cbnz w8, \other
.endm

.global crm_walk_turn_rate
.hidden crm_walk_turn_rate
.type crm_walk_turn_rate,%function
crm_walk_turn_rate:
    fmul s4, s0, s1              // displaced original step, used by sprint
    ordinary_walk 1f
    stp x30, xzr, [sp, #-32]!
    stp s0, s3, [sp, #16]
    str s5, [sp, #24]
    mov x0, x20
    mov x1, x21
    mov x2, x25
    fmov s1, s5
    fmov s2, s4
    bl crm_walk_step
    fmov s4, s0
    ldp s0, s3, [sp, #16]
    ldr s5, [sp, #24]
    ldr x30, [sp], #32
1:  ret
.size crm_walk_turn_rate,.-crm_walk_turn_rate

.global crm_walk_pin
.hidden crm_walk_pin
.type crm_walk_pin,%function
crm_walk_pin:
    cbnz w9, 1f                  // normal orbit: keep its owner checks
    ordinary_walk 2f
    stp x30, xzr, [sp, #-16]!
    mov x0, x21
    add x1, x22, #0x70
    add x2, sp, #8
    bl crm_walk_view
    cbz w0, 3f
    ldr s0, [sp, #8]
    ldr w23, [sp, #12]
    ldr x30, [sp], #16
    // Continue at the normal recenter/stick reference resolver.
    add x16, x25, #0x1d3, lsl #12
    add x16, x16, #0x444
    br x16
1:  ret
3:  ldr x30, [sp], #16
2:  add x16, x25, #0x1e0, lsl #12
    add x16, x16, #0x4e8
    br x16
.size crm_walk_pin,.-crm_walk_pin
