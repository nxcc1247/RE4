// Independent R5 candidates. Caller owns P2 try-lock; no helper spins.
// State64 B: owner00/packedRoomPartJump08:u32/resetGeneration0C:u32/
// flags10/remaining14/base18/relative1C/pitch20/
// action24/last published Eye28/Target34. flags HAVE1 AIM2 PENDING4 ALIGN8 EASE16.
// action FREE0 SOFT1 HELD_AIM2 HARD3. Busy/torn/no-pin is NOT an action.
// All entries preserve x18..x29 and d8..d15; scratch x0..x17/v0..v7/NZCV.
// External functions: crm_atan2f,crm_wrap,crm_cosf,crm_sinf (AAPCS64).

// w0=action,x1=player,x2=u32 G+5020 room/part/jump,x3=state. Under P2 lock.
camera_r5_observe:
    cbz w0, r6_observe_action_ready
    adrp x8, 0xb2c000
    add x8, x8, #0xde0
    str xzr, [x8, #0x120]
    str wzr, [x8, #0x68]
    str wzr, [x8, #0x70]
    add x9, x8, #0x50
    ldar w10, [x9]
    str w10, [x8, #0x54]
r6_observe_action_ready:
    ldr x8, [x3]
    ldr w9, [x3, #8]
    cmp x8, x1
    ccmp w9, w2, #0, eq
    b.ne camera_r5_new_identity
    cmp w0, #3
    b.eq camera_r5_new_identity
    cbz w0, camera_r5_observe_free
    // HARD stays latched until a camera-accepted FREE state. An old input
    // callback cannot turn a room-commit hard reset into a valid aim snapshot.
    ldr w8, [x3, #0x24]
    cmp w8, #3
    b.eq camera_r5_observe_return
    b camera_r5_observe_done
camera_r5_observe_free:
    ldr w8, [x3, #0x24]
    cbz w8, camera_r5_observe_done
    cmp w8, #3
    b.eq camera_r5_new_identity
    ldr w8, [x3, #0x10]
    tbz w8, #0, camera_r5_observe_done
    orr w8, w8, #4
    str w8, [x3, #0x10]
    b camera_r5_observe_done
camera_r5_new_identity:
    str x1, [x3]
    str w2, [x3, #8]
    str xzr, [x3, #0x10]
    cbz w0, camera_r5_observe_done
    mov w0, #3
camera_r5_observe_done:
    str w0, [x3, #0x24]
camera_r5_observe_return:
    ret

// x0=state,x1=published eight-float point,x2=pin,x3=pitch,w4=action.
// Caller classifies current mode and validates current owner/token under lock.
// Skip soft/hard; free caller additionally requires pin/pitch current and valid.
camera_r5_snapshot:
    cmp w4, #1 // only a verified vault caller passes SOFT to snapshot
    b.eq camera_r5_snapshot_check
    cmp w4, #2
    b.eq camera_r5_snapshot_check
    cbnz w4, camera_r5_snapshot_done
camera_r5_snapshot_check:
    fmov s0, wzr
    mov x8, #0
camera_r5_snapshot_finite:
    ldr s1, [x1, x8]
    fabs s1, s1
    fadd s0, s0, s1
    add x8, x8, #4
    cmp x8, #24
    b.ne camera_r5_snapshot_finite
    fmov w8, s0
    ubfx w8, w8, #23, #8
    cmp w8, #255
    b.eq camera_r5_snapshot_done
    ldr q0, [x1]
    ldr d1, [x1, #16]
    str q0, [x0, #0x28]
    str d1, [x0, #0x38]
    cmp w4, #1
    b.eq camera_r5_snapshot_done
    ldr w8, [x0, #0x10]
    orr w8, w8, #1
    cbz w4, camera_r5_snapshot_free
    orr w8, w8, #2
    str w8, [x0, #0x10]
    ret
camera_r5_snapshot_free:
    and w8, w8, #0xfffffffd
    orr w8, w8, #64 // saved ordinary pitch is valid for this identity
    str w8, [x0, #0x10]
    ldr x8, [x2, #0x14]
    str x8, [x0, #0x18]
    ldr w8, [x3]
    str w8, [x0, #0x20]
    b r6_save_free_anchor
camera_r5_snapshot_done:
    ret

// x0=state,x1=pin,x2=pitch,w3=inputEpoch,w4=confirmed native soft reset.
// Return w0=1 restored, else0. Caller has validated owner/token + free gate.
// w4 is NOT simply any init222: only a known soft reset may force restore.
// Native init222 is hidden only across pitch consumer, then restored before18990.
camera_r5_restore:
    cbz w3, camera_r5_restore_no
    ldr w8, [x0, #0x10]
    tbz w8, #0, camera_r5_restore_no
    tbnz w8, #2, camera_r5_restore_go
    cbz w4, camera_r5_restore_no
camera_r5_restore_go:
    stp x19, x20, [sp, #-0x40]!
    stp x21, x22, [sp, #0x10]
    stp x23, x30, [sp, #0x20]
    mov x19, x0
    mov x20, x1
    mov x21, x2
    mov w22, w3
    mov w23, w8
    ldp s0, s2, [x19, #0x34]
    ldr s1, [x19, #0x3C]
    ldp s3, s4, [x19, #0x28]
    ldr s5, [x19, #0x30]
    fsub s0, s0, s3
    fsub s1, s1, s5
    fsub s2, s2, s4
    fabs s3, s0
    fabs s4, s1
    fadd s3, s3, s4
    mov w8, #0x35800000
    fmov s4, w8
    fcmp s3, s4
    b.lo camera_r5_restore_bad
    // Keep the last aiming POINT as the start of the visible handoff, but
    // return to the standing camera's pitch, not the downward gun ray.
    tbz w23, #1, camera_r5_restore_yaw
    fmov s2, wzr
    tbz w23, #6, r6_restore_pitch_done
    ldr s2, [x19, #0x20]
    fmov w8, s2
    ubfx w8, w8, #23, #8
    cmp w8, #255
    b.ne r6_restore_clamp_pitch
    fmov s2, wzr
r6_restore_clamp_pitch:
    fmov s3, #1.0
    fneg s4, s3
    fmax s2, s2, s4
    fmin s2, s2, s3
r6_restore_pitch_done:
    str s2, [x19, #0x20]
    str wzr, [x19, #0x1c]
camera_r5_restore_yaw:
    bl crm_atan2f
    str s0, [x20, #0x10]
    ldr x8, [x19, #0x18]
    str x8, [x20, #0x14]
    ldr x8, [x19]
    str x8, [x20, #8]
    str x8, [x21, #8]
    ldr w8, [x19, #0x20]
    str w8, [x21]
    mov w8, #1
    str w8, [x20, #4]
    str w8, [x21, #4]
    str w22, [x20, #0x20]
    str wzr, [x20, #0x24]
    str w22, [x21, #0x10]
    str wzr, [x21, #0x14]
    mov w8, #25
    fmov s0, #12.0
    tbz w23, #1, r6_restore_clock
    mov w8, #57 // HAVE, ALIGN, EASE, aim-release smoothstep
    fmov s0, #18.0
r6_restore_clock:
    str w8, [x19, #0x10]
    str s0, [x19, #0x14]
    tbz w23, #1, r6_restore_ready
    ldr x0, [x19]
    mov w1, #2
    bl r6_begin_rear
r6_restore_ready:
    mov w0, #1
    b camera_r5_restore_exit
camera_r5_restore_bad:
    str xzr, [x19, #0x10]
    mov w0, wzr
camera_r5_restore_exit:
    ldp x23, x30, [sp, #0x20]
    ldp x21, x22, [sp, #0x10]
    ldp x19, x20, [sp], #0x40
    ret
camera_r5_restore_no:
    mov w0, wzr
    ret

// x0=transition,x1=pin,x2=world-up base matrix,x3=framed local offset.
// One-shot AFTER original18520+orbit and BEFORE follow/collision. Under lock.
// Desired world yaw includes current manual orbit delta already in pin+10.
camera_r5_align:
    ldr w8, [x0, #0x10]
    tbnz w8, #5, r7_align_release
    tbz w8, #3, camera_r5_align_done
r7_align_release:
    and w8, w8, #0xfffffff7
    str w8, [x0, #0x10]
    stp x19, x20, [sp, #-0x30]!
    str x30, [sp, #0x10]
    stp d8, d9, [sp, #0x20]
    mov x19, x1
    mov x20, x2
    ldr s0, [x3, #0x18]
    ldr s1, [x3, #0x20]
    ldr s2, [x3]
    ldr s3, [x3, #8]
    fsub s0, s0, s2
    fsub s1, s1, s3
    bl crm_atan2f
    ldr s1, [x19, #0x10]
    fsub s0, s1, s0
    bl crm_wrap
    str s0, [x19, #0x14]
    fmov s8, s0
    bl crm_cosf
    fmov s9, s0
    fmov s0, s8
    bl crm_sinf
    fmov s1, wzr
    stp s9, s1, [x20]
    str s0, [x20, #8]
    fmov s2, #1.0
    stp s1, s2, [x20, #0x10]
    str s1, [x20, #0x18]
    fneg s0, s0
    stp s0, s1, [x20, #0x20]
    str s9, [x20, #0x28]
    ldp d8, d9, [sp, #0x20]
    ldr x30, [sp, #0x10]
    ldp x19, x20, [sp], #0x30
camera_r5_align_done:
    ret

// x0=transition,x1=world-up matrix,x2=offset,s0=dt,w3=manual right active.
// Call AFTER follow, BEFORE native18990. E1 is left bit-identical.
// Last published safe Eye/Target transformed to this frame's local space.
// Caller applies only accepted free state; special/aim pose is untouched.
camera_r5_ease:
    ldr w8, [x0, #0x10]
    tbz w8, #4, camera_r5_ease_done
    cbnz w3, camera_r5_ease_cancel
    ldr s1, [x0, #0x14]
    fcmp s1, #0.0
    b.le camera_r5_ease_cancel
    fmov w9, s0
    ubfx w9, w9, #23, #8
    cmp w9, #255
    b.eq camera_r5_ease_cancel
    fcmp s0, #0.0
    b.le camera_r5_ease_done
    fmov s1, #3.0
    fmin s0, s0, s1
    ldr s1, [x0, #0x14]
    fsub s2, s1, s0
    fmov s3, wzr
    fmax s2, s2, s3
    str s2, [x0, #0x14]
    tbz w8, #5, r6_regular_ease
    // Residual of smoothstep is u*u*(3-2*u), where u is time remaining.
    // Convert to the fraction of THIS frame's remaining displacement.
    fmov s3, #18.0
    fdiv s1, s1, s3
    fdiv s2, s2, s3
    fmov s4, #3.0
    fsub s5, s4, s1
    fsub s5, s5, s1
    fmul s5, s5, s1
    fmul s5, s5, s1
    fsub s6, s4, s2
    fsub s6, s6, s2
    fmul s6, s6, s2
    fmul s6, s6, s2
    fdiv s7, s6, s5
    fmov s1, #1.0
    fsub s7, s1, s7
    str x30, [sp, #-16]!
    bl r7_release_fov
    ldr x30, [sp], #16
    b r6_ease_points
r6_regular_ease:
    fmov s1, #2.0
    fadd s1, s1, s0
    fdiv s7, s0, s1
r6_ease_points:
    mov w9, #0
    add x10, x0, #0x28
camera_r5_ease_point:
    ldp s0, s1, [x10]
    ldr s2, [x10, #8]
    ldr s3, [x1, #0xC]
    fsub s0, s0, s3
    ldr s3, [x1, #0x1C]
    fsub s1, s1, s3
    ldr s3, [x1, #0x2C]
    fsub s2, s2, s3
    ldr s3, [x1]
    ldr s4, [x1, #8]
    fmul s5, s0, s3
    fmsub s5, s2, s4, s5
    fmul s2, s2, s3
    fmadd s2, s0, s4, s2
    ldp s3, s4, [x2]
    ldr s6, [x2, #8]
    fsub s3, s3, s5
    fsub s4, s4, s1
    fsub s6, s6, s2
    fmadd s5, s3, s7, s5
    fmadd s1, s4, s7, s1
    fmadd s2, s6, s7, s2
    stp s5, s1, [x2]
    str s2, [x2, #8]
    add x10, x10, #12
    add x2, x2, #24
    add w9, w9, #1
    cmp w9, #2
    b.ne camera_r5_ease_point
    // Do not clear until NEXT frame: post-collision needs EASE this frame.
camera_r5_ease_done:
    ret
camera_r5_ease_cancel:
    and w8, w8, #0xffffffcf
    str w8, [x0, #0x10]
    ret

