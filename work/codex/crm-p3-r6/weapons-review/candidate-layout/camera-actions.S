// main+B2CDE0..B2CE80. Anchor 00..3f, input request 40..57, rear episode
// 58..7f. The camera snapshot and rear controls execute under the P2 lock.
// The single input producer publishes a request ticket last; the camera checks
// owner, packed room and reset generation before consuming it.
r6_save_free_anchor:
    // x0=transition, x1=final world point. Only a verified FREE snapshot calls.
    adrp x8, 0xb2c000
    add x8, x8, #0xde0
    str wzr, [x8, #0x1c]
    ldr x9, [x0]
    cbz x9, r6_anchor_done
    ldr x10, [x9, #0xa4]
    ldr w11, [x9, #0xac]
    str x10, [x8]
    str w11, [x8, #8]
    ldp w10, w11, [x0, #8]
    str w11, [x8, #0xc]
    str x9, [x8, #0x10]
    str w10, [x8, #0x18]
    ldp q0, q1, [x1]
    ldr s2, [x1, #0x1c]
    fmov s3, #1.0
    fcmp s2, s3
    b.lt r6_anchor_done
    mov w9, #0x43160000 // 150 degrees
    fmov s3, w9
    fcmp s2, s3
    b.hs r6_anchor_done
    ldr w9, [x1, #0x18]
    ubfx w9, w9, #23, #8
    cmp w9, #255
    b.eq r6_anchor_done
    stp q0, q1, [x8, #0x20]
    mov w9, #1
    add x8, x8, #0x1c
    stlr w9, [x8]
r6_anchor_done:
    ret

// Camera-only gate; never grants movement, firing or input to a vault state.
// Returns x0=current P or 0, x1=G. Only known rail-vault phase/variant, with
// the same player, room, generation and last free-camera anchor, can enter.
r6_vault_gate:
    adrp x8, 0x113b000
    ldr x2, [x8, #0x398]
    cbz x2, r6_vault_no
    ldrh w8, [x2, #0x114]
    cmp w8, #0xc00
    b.ne r6_vault_no
    ldrb w8, [x2, #0x116]
    cmp w8, #1
    b.hi r6_vault_no
    ldrb w8, [x2, #0x117]
    cmp w8, #7
    b.hi r6_vault_no
    adrp x8, 0xb1a000
    ldr x1, [x8, #0xe08]
    cbz x1, r6_vault_no
    ldr w8, [x1, #0x1a8]
    tbnz w8, #31, r6_vault_no
    stp x17, x30, [sp, #-32]!
    str x1, [sp, #16]
    mov x0, xzr
    bl camera_r5_classify
    cmp w0, #1
    b.ne r6_vault_reject
    adrp x8, 0xb2c000
    add x9, x8, #0xde0
    add x10, x9, #0x1c
    ldar w10, [x10]
    cbz w10, r6_vault_reject
    ldr x10, [x9, #0x10]
    cmp x10, x1
    b.ne r6_vault_reject
    ldr w10, [x9, #0x18]
    cmp w10, w2
    b.ne r6_vault_reject
    ldr w10, [x9, #0xc]
    ldr w11, [x8, #0xc4c]
    cmp w10, w11
    b.ne r6_vault_reject
    ldr w10, [x8, #0xc50]
    and w10, w10, #3
    cmp w10, #1
    b.ne r6_vault_reject
    ldr x10, [x8, #0x7e8]
    cbz x10, r6_vault_reject
    mov x0, x1
    ldr x1, [sp, #16]
    ldp x17, x30, [sp], #32
    ret
r6_vault_reject:
    ldp x17, x30, [sp], #32
r6_vault_no:
    mov x0, xzr
    ret

// x0=native rigid matrix, x1=already populated 18520 local offset, x2=P.
// Translate the pre-vault free pose by Leon's displacement. Invert the
// native rigid transform for E0 and Target only; native E1/18990 still solves
// the safe Eye against the room. Commit points together after finite checks.
r6_vault_offsets:
    adrp x8, 0xb2c000
    add x8, x8, #0xde0
    ldp s0, s1, [x2, #0xa4]
    ldr s2, [x2, #0xac]
    ldp s3, s4, [x8]
    ldr s5, [x8, #8]
    fsub s0, s0, s3
    fsub s1, s1, s4
    fsub s2, s2, s5
    fabs s3, s0
    fabs s4, s1
    fabs s5, s2
    fadd s3, s3, s4
    fadd s3, s3, s5
    mov w9, #0x45800000
    fmov s4, w9
    fcmp s3, s4
    b.hs r6_vault_offset_done
    ldr s3, [x0, #0xc]
    ldr s4, [x0, #0x1c]
    ldr s5, [x0, #0x2c]
    fsub s0, s0, s3
    fsub s1, s1, s4
    fsub s2, s2, s5
    ldp q16, q17, [x0]
    ldr q18, [x0, #0x20]
    sub sp, sp, #32
    mov x12, sp
    add x10, x8, #0x20
    mov w11, #2
r6_vault_point:
    ldp s3, s4, [x10]
    ldr s5, [x10, #8]
    fadd s3, s3, s0
    fadd s4, s4, s1
    fadd s5, s5, s2
    fmul v6.4s, v16.4s, v3.s[0]
    fmla v6.4s, v17.4s, v4.s[0]
    fmla v6.4s, v18.4s, v5.s[0]
    mov v6.s[3], wzr
    fabs v7.4s, v6.4s
    faddp v7.4s, v7.4s, v7.4s
    faddp v7.4s, v7.4s, v7.4s
    fmov w9, s7
    ubfx w9, w9, #23, #8
    cmp w9, #255
    b.eq r6_vault_drop
    str q6, [x12], #16
    add x10, x10, #12
    subs w11, w11, #1
    b.ne r6_vault_point
    ldr d0, [sp]
    ldr w9, [sp, #8]
    str d0, [x1]
    str w9, [x1, #8]
    ldr d0, [sp, #16]
    ldr w9, [sp, #24]
    str d0, [x1, #24]
    str w9, [x1, #32]
    ldr x10, [x8, #0x38]
    str x10, [x1, #36]
r6_vault_drop:
    add sp, sp, #32
r6_vault_offset_done:
    ret

// Native 11F70 joins every controller producer. Keep mode 11's own update,
// then use the ordinary Chase solver only during a known rail vault. Mode A
// already used 19B20. No controller mode, player state, animation or flag is
// rewritten. Final height, smoothing and head clearance still run natively.
r6_vault_controller_join:
    ldrb w8, [x19, #0x54]
    cmp w8, #0x11
    b.ne r6_join_replay
    str x30, [sp, #-16]!
    bl r6_vault_gate
    cbz x0, r6_join_return
    add x0, x19, #0x2a8
    bl 0x19b20
    add x8, x19, #0x34c
    ldp q0, q1, [x8]
    add x9, x19, #0x58
    stp q0, q1, [x9]
r6_join_return:
    ldr x30, [sp], #16
r6_join_replay:
    ldr x8, [x22]
    b 0x11f74

// Called on the physical R press edge from the two Ashley-on-R layouts in
// accepted free gameplay. x0=P,x1=G. One producer, release ticket written last.
r6_queue_rear:
    cbz x0, r6_queue_done
    cbz x1, r6_queue_done
    adrp x8, 0xb2c000
    add x9, x8, #0xde0
    str x0, [x9, #0x40]
    mov w10, #0x5020
    ldr w10, [x1, x10]
    ldr w11, [x8, #0xc4c]
    stp w10, w11, [x9, #0x48]
    add x9, x9, #0x50
    ldr w10, [x9]
    add w10, w10, #1
    stlr w10, [x9]
r6_queue_done:
    ret

// x0=P, w1=1 for R or 2 for lowering aim. The exact body facing is sampled
// once; movement during the turn cannot make the target chase its own tail.
r6_begin_rear:
    adrp x8, 0xb2c000
    add x9, x8, #0xde0
    ldr s0, [x0, #0xb4]
    fabs s1, s0
    fmov s2, #16.0
    fcmp s1, s2
    b.hi r6_rear_invalid
    str x0, [x9, #0x58]
    add x12, x8, #0xc40
    ldp w10, w11, [x12, #8]
    stp w10, w11, [x9, #0x60]
    str s0, [x9, #0x6c]
    str w1, [x9, #0x68]
    str wzr, [x9, #0x70]
    add x12, x8, #0x7b0
    ldp w10, w11, [x12]
    orr w12, w10, w11
    cbz w12, r6_begin_done
    ldr s0, [x8, #0x750]
    str s0, [x9, #0x78]
    scvtf s0, w10
    scvtf s1, w11
    stp x9, x30, [sp, #-16]!
    bl crm_atan2f
    ldp x9, x30, [sp], #16
    str s0, [x9, #0x74]
    mov w10, #1
    str w10, [x9, #0x70]
r6_begin_done:
    ret
r6_rear_invalid:
    str wzr, [x9, #0x68]
    str wzr, [x9, #0x70]
    ret

// x21=P2, x25=G, x26=P, w0=manual right-stick activity. Returns w0=1
// while this episode owns yaw. Ordinary sprint logic resumes on a later frame.
r6_rear_step:
    stp x19, x30, [sp, #-32]!
    str w0, [sp, #16]
    adrp x19, 0xb2c000
    add x19, x19, #0xde0
    add x8, x19, #0x50
    ldar w9, [x8]
    ldr w10, [x19, #0x54]
    cmp w10, w9
    b.eq r6_rear_existing
    str w9, [x19, #0x54]
    ldr x8, [x19, #0x40]
    cmp x8, x26
    b.ne r6_rear_existing
    ldp w8, w9, [x19, #0x48]
    add x12, x21, #0x500
    ldp w10, w11, [x12, #8]
    cmp w8, w10
    ccmp w9, w11, #0, eq
    b.ne r6_rear_existing
    mov x0, x26
    mov w1, #1
    bl r6_begin_rear
r6_rear_existing:
    ldr w8, [sp, #16]
    cbnz w8, r6_rear_cancel
    ldr w8, [x19, #0x68]
    cbz w8, r6_rear_none
    ldr x9, [x19, #0x58]
    cmp x9, x26
    b.ne r6_rear_cancel
    ldp w8, w9, [x19, #0x60]
    add x12, x21, #0x500
    ldp w10, w11, [x12, #8]
    cmp w8, w10
    ccmp w9, w11, #0, eq
    b.ne r6_rear_cancel
    ldr s0, [x19, #0x6c]
    ldr s1, [x21, #0x10]
    fsub s0, s0, s1
    bl crm_wrap
    ldr s2, [x25, #0xa4]
    fmov w8, s2
    ubfx w8, w8, #23, #8
    cmp w8, #255
    b.eq r6_rear_cancel
    fcmp s2, #0.0
    b.le r6_rear_owned
    fmov s3, #3.0
    fmin s2, s2, s3
    fabs s3, s0
    ldr s4, r6_rear_finish
    fcmp s3, s4
    b.ls r6_rear_snap
    ldr w8, [x19, #0x68]
    cmp w8, #1
    fmov s3, #2.0
    fmov s4, #4.0
    fcsel s3, s3, s4, eq
    fadd s3, s3, s2
    fdiv s3, s2, s3
    fmul s0, s0, s3
    fmov s3, #0.25
    fmov s4, #0.125
    fcsel s3, s3, s4, eq
    fmul s3, s3, s2
    fneg s4, s3
    fmax s0, s0, s4
    fmin s0, s0, s3
    b r6_rear_apply
r6_rear_snap:
    str wzr, [x19, #0x68]
r6_rear_apply:
    str s0, [sp, #20]
    ldr s1, [x21, #0x10]
    fadd s0, s0, s1
    bl crm_wrap
    str s0, [x21, #0x10]
    ldr s0, [sp, #20]
    ldr s1, [x21, #0x14]
    fadd s0, s0, s1
    bl crm_wrap
    str s0, [x21, #0x14]
r6_rear_owned:
    str wzr, [x21, #0x540]
    str wzr, [x21, #0x558]
    str xzr, [x21, #0x568]
    mov w0, #1
    b r6_rear_exit
r6_rear_cancel:
    str wzr, [x19, #0x68]
    str wzr, [x19, #0x70]
r6_rear_none:
    mov w0, wzr
r6_rear_exit:
    ldp x19, x30, [sp], #32
    ret
r6_rear_finish: .word 0x3b23d70a // 0.0025 radians

// Input already has the P2 lock. Preserve unchanged world movement throughout
// a user-requested or aim-return orbit; deliberate steering uses the live view.
// s0=current reference, w23=left angle bits, x20=P, x22=P2 state.
r6_rear_left_reference:
    adrp x8, 0xb2c000
    add x8, x8, #0xde0
    ldr w9, [x8, #0x70]
    cbz w9, r6_left_done
    ldr x9, [x8, #0x58]
    cmp x9, x20
    b.ne r6_left_release
    ldp w9, w10, [x8, #0x60]
    add x13, x22, #0x500
    ldp w11, w12, [x13, #8]
    cmp w9, w11
    ccmp w10, w12, #0, eq
    b.ne r6_left_release
    stp x8, x30, [sp, #-32]!
    str s0, [sp, #16]
    fmov s0, w23
    ldr s1, [x8, #0x74]
    fsub s0, s0, s1
    bl crm_wrap
    fabs s0, s0
    ldr s1, r6_steer_threshold
    fcmp s0, s1
    ldr s0, [sp, #16]
    ldp x8, x30, [sp], #32
    b.hi r6_left_release
    ldr s0, [x8, #0x78]
r6_left_done:
    ret
r6_left_release:
    str wzr, [x8, #0x70]
    ret
r6_steer_threshold: .word 0x3da3d70a
