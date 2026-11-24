.section .text.walk_turn,"ax",%progbits
.p2align 2

// x20 and x21 already passed the gameplay/Chase gate. It also admits some
// reloads; leave those and each held stance on the original input path.
.macro free_locomotion other
    mov w8, #0x810               // firearm ready, knife ready
    tst w28, w8
    b.ne \other
    ldrh w8, [x20, #0x114]
    cmp w8, #0x400               // native standing left/right turn
    b.eq .Lfree\@
    bic w8, w8, #0x300
    cbnz w8, \other
.Lfree\@:
.endm

// Native tank controls enter routine 4 when turning without walking. Admit
// it at the input call only, through all the original common gameplay gates.
// The sprint latch can then see L3 even when it is first pressed mid-turn.
.global crm_walk_input_gate
.hidden crm_walk_input_gate
.type crm_walk_input_gate,%function
crm_walk_input_gate:
    add x8, x25, #0xfff, lsl #12
    add x8, x8, #0x13c, lsl #12
    ldr x0, [x8, #0x398]
    cbz x0, 1f
    ldrh w8, [x0, #0x114]
    cmp w8, #0x400
    b.ne 1f
    add x8, x25, #0xb1a, lsl #12
    ldr x1, [x8, #0xe08]
    cbz x1, 1f
    add x16, x25, #0x1ad, lsl #12
    add x16, x16, #0x9b4         // reload_r4_common
    br x16
1:  add x16, x25, #0x1a2, lsl #12
    add x16, x16, #0x6b4         // original crm_gate
    br x16
.size crm_walk_input_gate,.-crm_walk_input_gate

.global crm_walk_turn_rate
.hidden crm_walk_turn_rate
.type crm_walk_turn_rate,%function
crm_walk_turn_rate:
    fmul s4, s0, s1              // displaced original step for other states
    free_locomotion 1f
    tbz x28, #6, 1f
    stp x30, xzr, [sp, #-32]!
    stp s0, s3, [sp, #16]
    str s5, [sp, #24]
    mov x0, x20
    mov x1, x21
    mov x2, x25
    fmov s1, s5
    fmov s2, s4
    bl crm_sprint_step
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
    free_locomotion .Lother_state
    tbz x28, #6, .Lnative_walk
    cbnz w9, 1f                  // normal orbit: keep its owner checks
    stp x30, xzr, [sp, #-16]!
    mov x0, x21
    add x1, x22, #0x70
    add x2, sp, #8
    bl crm_sprint_view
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
.Lno_pin:
    add x16, x25, #0x1e0, lsl #12
    add x16, x16, #0x4e8
    br x16
.Lother_state:
    cbz w9, .Lno_pin
    ret
.Lnative_walk:
    // The native mapper already published the player's axes and directions.
    // Keep them and skip both the yaw solver and its forced forward input.
    // The per-frame motion-scale owner was cleared before this lock.
    // Leave no previous sprint/return movement reference for the next sprint.
    add x8, x25, #0xb2c, lsl #12
    str wzr, [x8, #0xe50]
    add x16, x25, #0x1e0, lsl #12
    add x16, x16, #0x3f8         // input_unlock
    br x16
.size crm_walk_pin,.-crm_walk_pin

// When the camera owns the lock, the old gap handler could also overwrite
// slow walking with a synthetic forward press. A walk keeps native input.
.global crm_walk_busy
.hidden crm_walk_busy
.type crm_walk_busy,%function
crm_walk_busy:
    free_locomotion 1f
    tbz x28, #6, 2f
1:  add x16, x25, #0x31f, lsl #12
    add x16, x16, #0x878         // r6_gap_hold with original LR
    br x16
2:  ret
.size crm_walk_busy,.-crm_walk_busy
