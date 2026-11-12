// Independent R4 dispatcher candidate based on frozenR3; root integrates.
// Root must stage canonical4096 private-left into state+30 before producer.
// New moving_aim ABI w4=float speed bits; layer gate bit2=unheld RUN.
// x5 optional frozen view vector only for unheld +owned eligible auto phase2.
// Exact owned unheld reload-ending ready0 allowed; other unheld ready rejected.
// Synthetic aim axes zero when unheld. Gyro consumers must use companion gate.
subsdk_magic: .word 0x364d5243
// Dispatcher ABI x0=0 produce /1 move /2 pointer; x1=main base; x2=P for consumers.
// Pointer path is PURE GPR: clobbers x0,x3,x8..11,x16,x17,NZCV; x12 preserved.
aim_dispatch:
    cmp w0, #3
    b.eq aim_move
    cmp w0, #2
    b.eq aim_pointer
    cmp w0, #1
    b.eq aim_move
    b aim_produce

aim_flags_mask01: .word 0x14149060, 0x1064a002
aim_flags_mask23: .word 0x40008000, 0x00000800

// Pure bounded consumer gate. x1 main base and x2 P are preserved; x3=G.
aim_gate:
    cbz x2, aim_fail
    ldrh w8, [x2, #0x114]
    cmp w8, #0x600
    b.eq aim_r6_phase
    cmp w8, #0xb00
    b.ne aim_fail
    // The knife classifier below checks its native held predicate and substate.
aim_r6_phase:
    ldrb w8, [x2, #0x116]
    ldrb w9, [x2, #0x117]
    cbnz w8, aim_not_raise
    cmp w0, #2
    b.ne aim_fail
    cmp w9, #3
    b.hi aim_fail
    b aim_phase_ok
aim_not_raise:
    cmp w8, #4
    b.eq aim_reload_phase
    cmp w8, #1
    b.eq aim_ready_phase
    cmp w8, #2
    b.ne aim_fail
    cmp w9, #1
    b.hi aim_fail
    b aim_phase_ok
aim_reload_phase:
    cmp w9, #3
    b.ls aim_phase_ok
    cmp w9, #4
    b.ne aim_fail
    MAIN x8, 0x1265a28, x1
    ldr x8, [x8]
    MAIN x10, 0x3270f0, x1
    cmp x8, x10
    b.ne aim_fail
    b aim_phase_ok
aim_ready_phase:
    cmp w9, #4
    b.ne aim_r6_ready_normal
    MAIN x8, 0x1265a28, x1
    ldr x8, [x8]
    MAIN x10, 0x3270f0, x1
    cmp x8, x10
    b.eq aim_fail
    b aim_phase_ok
aim_r6_ready_normal:
    cmp w9, #1
    b.hi aim_fail
aim_phase_ok:
    MAIN x8, 0x113176c, x1
    ldrb w8, [x8]
    cmp w8, #0x11
    b.eq aim_camera_ok
    // ModeA is also the original ordinary gun aim/reload QFPS path.
    cmp w8, #0xa
    b.ne aim_fail
aim_camera_ok:
    ldr x8, [x2, #0x938]
    cbz x8, aim_fail
    ldr x8, [x8, #0x38]
    cbz x8, aim_fail
    cmp w0, #2
    b.eq aim_common
    ldrh w8, [x2, #0x352]
    and w8, w8, #0x300
    cmp w8, #0x300
    b.ne aim_fail
    ldr w8, [x2, #0x348]
    // Strict finite positive radius, implemented in integer bits (no FP clobber).
    sub w8, w8, #1
    mov w9, #0xffff
    movk w9, #0x7f7f, lsl #16
    cmp w8, w9
    b.hs aim_fail
aim_common:
    cbz x2, aim_fail
    MAIN x8, 0x113b398, x1
    ldr x8, [x8]
    cmp x8, x2
    b.ne aim_fail
    ldrb w8, [x2, #0x114]
    cbnz w8, aim_fail
    ldr w8, [x2, #0x544]
    tbnz w8, #1, aim_fail
    MAIN x8, 0xb1ae08, x1
    ldr x3, [x8]
    cbz x3, aim_fail
    ldr w8, [x3, #0x1a8]
    tbnz w8, #31, aim_fail
    tbnz w8, #28, aim_fail
    stp x17, x30, [sp, #-16]!
    ldr w16, aim_r6_intent_delta
    add x16, x1, x16
    blr x16
    ldp x17, x30, [sp], #16
    cbz w11, aim_fail
    mov w8, #0x5090
    add x8, x3, x8
    // Same sixteen flag bytes/masks, paired as two 64-bit reads.
    ldr x9, [x8]
    ldr x10, aim_flags_mask01
    tst x9, x10
    b.ne aim_fail
    ldr x9, [x8, #8]
    ldr x10, aim_flags_mask23
    tst x9, x10
    b.ne aim_fail
    mov x0, x2
    ret
aim_fail:
    mov x0, xzr
    ret

aim_r6_intent_delta: .word r6_weapon_intent_delta

aim_pointer:
    // x17 must also survive the shared gate. LR's outer-function copy is on
    // the native aim stack, but retain it here so dispatcher remains a function.
    mov x17, x30
    bl aim_gate
    mov x30, x17
    cbz x0, aim_pointer_return
    MAIN x16, 0xb2c780, x1
    ldr x8, [x16, #0x58]
    cmp x8, x2
    b.ne aim_fail
    add x0, x16, #0x40
aim_pointer_return:
    ret

aim_produce:
    stp x29, x30, [sp, #-0x40]!
    stp x19, x20, [sp, #0x10]
    stp x21, x22, [sp, #0x20]
    mov x19, x1
    MAIN x22, 0xb2c780, x19
    str xzr, [x22, #0x58]
    ldr w8, [x22, #0x60]
    add w8, w8, #1
    str w8, [x22, #0x60]
    MAIN x8, 0x113b398, x19
    ldr x2, [x8]
    bl aim_common
    cbz x0, aim_produce_done
    mov x20, x2
    mov x21, x3
    // Capture coherent filtered physical axes for both consumers.
    ldr x8, [x22, #0x30]
    str x8, [x22, #0x70]
    ldr x8, [x22, #0x38]
    // Ordinary reload camera owns right stick; native reload aim consumer
    // still gets our private zero vector instead of physical-left fallback.
    MAIN x9, 0x124ec50, x19
    ldr x9, [x9]
    cmp w11, #3
    csel x8, x8, xzr, ne
    str x8, [x22, #0x40]
    stp xzr, xzr, [x22, #0x48]
    // Aim entry only: normal move state and Chase, actual held rising edge.
    ldrb w8, [x20, #0x115]
    cmp w8, #3
    b.hi aim_publish
    MAIN x8, 0x113176c, x19
    ldrb w8, [x8]
    cmp w8, #0xa
    b.ne aim_publish
    MAIN x8, 0x124ec48, x19
    ldr x8, [x8]
    cmp w11, #2
    b.ne aim_r6_original_edge
    tbz x9, #11, aim_r6_original_edge
    tbnz x8, #11, aim_publish
    b aim_r6_seed_view
aim_r6_original_edge:
    tbnz x8, #4, aim_publish
aim_r6_seed_view:
    mov x0, x20
    mov x1, x21
    ldr w16, aim_r7_reentry_offset
    add x16, x19, x16
    blr x16
    cbnz w0, aim_r7_seed_ready
    ldr s0, [x21, #0x158]
    ldr s1, [x21, #0x160]
    ldr s2, [x21, #0x14c]
    ldr s3, [x21, #0x154]
    fsub s0, s0, s2
    fsub s1, s1, s3
    fabs s2, s0
    fabs s3, s1
    fadd s2, s2, s3
    mov w8, #0x7f800000
    fmov s3, w8
    fcmp s2, s3
    b.hs aim_publish
    mov w8, #0x35800000
    fmov s3, w8
    fcmp s2, s3
    b.lo aim_publish
    MAIN x16, 0x654090, x19
    blr x16
aim_r7_seed_ready:
    str s0, [x20, #0xb4]
    // Native raise consumes +51C into a deferred body-yaw turn. We already
    // seeded the published world view including this relative angle, so do
    // not let raise add it a second time. Only change it on a successful seed.
    MAIN x8, 0x1131c34, x19
    str wzr, [x8]
aim_publish:
    str x20, [x22, #0x58]
    mov x0, #1
aim_produce_done:
    ldp x21, x22, [sp, #0x20]
    ldp x19, x20, [sp, #0x10]
    ldp x29, x30, [sp], #0x40
    ret

aim_move:
    stp x29, x30, [sp, #-0x40]!
    str x23, [sp, #0x30]
    mov w23, w0
    stp x19, x20, [sp, #0x10]
    stp x21, x22, [sp, #0x20]
    mov x19, x1
    mov x20, x2
    bl aim_gate
    cbz x0, aim_move_done
    mov x21, x3
    MAIN x22, 0xb2c780, x19
    ldr x8, [x22, #0x58]
    cmp x8, x20
    b.ne aim_move_done
    cmp w23, #3
    b.eq aim_layer_call
    ldp w8, w9, [x22, #0x60]
    cmp w8, w9
    b.eq aim_move_done
    str w8, [x22, #0x64]
    mov x0, x20
    mov x1, x21
    add x2, x22, #0x70
    MAIN x3, 0x2b86a0, x19
    MAIN x8, 0x124ec50, x19
    ldr x8, [x8]
    mov x5, xzr // Every call initializes the optional frozen vector pointer.
    mov w4, #0x41f00000 // held aiming remains30
    cmp w11, #3
    b.ne aim_r4_speed_ready
    mov w4, #0x42680000 // unheld walk58, WEP04 reference
    tbz x8, #6, aim_r4_choose_view
    mov w4, #0x430c0000 // unheld RUN140, WEP04 reference
aim_r4_choose_view:
    // Only the already-qualified unheld reload reaches this point. Held
    // shotgun/TMP/knife continue to face the live view through their native paths.
    add x6, sp, #0x38
    ldr w16, aim_r6_ref_offset
    add x16, x19, x16
    blr x16
    cbz w7, aim_r6_legacy_ref
    mov x5, x6
    b aim_r4_speed_ready
aim_r6_legacy_ref:
    // aim_gate already restricts unheld to reload4/sub0..3 or owned ready0.
    MAIN x9, 0xb2cc80, x19
    ldar w10, [x9] // Pairs camera phase2 release publication.
    cmp w10, #2
    b.ne aim_r4_speed_ready
    ldr x10, [x9, #8]
    cmp x10, x20
    b.ne aim_r4_speed_ready
    ldr w10, [x9, #0x18]
    cbz w10, aim_r4_speed_ready
    // Snapshot into unused caller stack slot; never pass a mutable live vector.
    ldr x10, [x9, #0x20]
    str x10, [sp, #0x38]
    ldar w10, [x9]
    cmp w10, #2
    b.ne aim_r4_speed_ready
    ldr x10, [x9, #8]
    cmp x10, x20
    b.ne aim_r4_speed_ready
    ldr w10, [x9, #0x18]
    cbz w10, aim_r4_speed_ready
    add x5, sp, #0x38
aim_r4_speed_ready:
    bl moving_aim
    b aim_move_done
aim_layer_call:
    mov w8, #0x503c
    ldrb w8, [x21, x8]
    cbnz w8, aim_move_done
    ldr x16, [x22, #0x68]
    cbz x16, aim_move_done
    add x16, x16, #layer_rtld_delta
    mov x0, x20
    mov x1, x19
    add x2, x22, #0x100
    // Valid layer plus independent physical-left movement intent.
    ldp w8, w9, [x22, #0x70]
    mul w8, w8, w8
    madd w8, w9, w9, w8
    cmp w8, #0
    cset w3, gt
    lsl w3, w3, #1
    orr w3, w3, #1
    MAIN x8, 0x124ec50, x19
    ldr x8, [x8]
    tbz x8, #6, aim_r4_layer_flags_ready
    cmp w11, #3
    b.ne aim_r4_layer_flags_ready
    orr w3, w3, #4
aim_r4_layer_flags_ready:
    blr x16
aim_move_done:
    ldr x23, [sp, #0x30]
    mov x0, x20
    ldp x21, x22, [sp, #0x20]
    ldp x19, x20, [sp, #0x10]
    ldp x29, x30, [sp], #0x40
    ret


// Exact R4 SDK identity is verified by gyro_poll before this pointer is set.
// x19 still holds main base here; tail dispatch preserves aim_move's BL LR.
moving_aim:
    MAIN x16, 0xb2c7a0, x19
    ldr x16, [x16]
    cbz x16, moving_sdk_missing
    add x16, x16, #moving_sdk_delta
    br x16
moving_sdk_missing:
    ret

aim_r6_ref_offset: .word r6_reload_ref_delta

aim_r7_reentry_offset: .word r7_reentry_offset
