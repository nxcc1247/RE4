// Switch RE4 1.0.2, flat addresses; BL hook at 0x19CCC.
// Shared: crm_gate, crm_wrap. Builder defines crm_atan2f=0x654090,
// crm_cosf=0x654050, crm_sinf=0x654060, crm_calc_offset=0x18520.
// sinf/cosf verified through JUMP_SLOT records 6B55B0/6B5598 and GOT
// B24EE8/B24EE0. State address is provisional pending parent audit.
// State+18 is CAMERA relative yaw, never player yaw.
// Capture pairs prior published camera with current base: transition,
// collision/smoothing residuals and cross-thread cadence remain hardware unknown.
camera_hook:
    stp x29, x30, [sp, #-0x70]!
    stp x21, x22, [sp, #0x10]
    stp x23, x24, [sp, #0x20]
    stp x25, x26, [sp, #0x30]
    stp d8, d9, [sp, #0x40]
    str wzr, [sp, #0x58]
    str wzr, [sp, #0x5C]
    mov x24, x0
    mov x23, x1
    add x22, sp, #0xC8
    adrp x21, 0xB2C000
    add x21, x21, #0x740
    // One attempt only. Never spin on the input thread.
    ldaxr w8, [x21]
    cbnz w8, camera_busy
    mov w10, #1
    stxr w9, w10, [x21]
    cbnz w9, camera_busy
    str w10, [sp, #0x5C]
    bl r7_camera_gate
    cbnz x0, camera_r6_free
    bl r6_vault_gate
    cbz x0, camera_invalid
    cmp x0, x20
    b.ne camera_invalid
    mov x26, x0
    mov x25, x1
    // Mark a temporary action even if input was suspended during the vault.
    mov x1, x26
    mov w8, #0x5020
    ldr w2, [x25, x8]
    mov w0, #1
    add x3, x21, #0x500
    bl camera_r5_observe
    mov x0, x24
    mov x1, x23
    bl 0x18520
    mov x0, x22
    mov x1, x23
    mov x2, x26
    bl r6_vault_offsets
    b camera_pose_done
camera_r6_free:
    cmp x0, x20
    b.ne camera_invalid
    mov x26, x0
    mov x25, x1
    bl r7_release_prepare
    tbnz w0, #31, camera_invalid
    strb w0, [sp, #0x59]
    cbnz w0, camera_r5_freshness
    ldrb w8, [x24, #0x222]
    cbnz w8, camera_invalid
camera_r5_freshness:
    // Check freshness even while invalid. Saturate timeout until a NEW epoch;
    // otherwise a stale producer would cause automatic pin/re-pin cycles.
    ldr w8, [x21, #0x1C]
    cbz w8, camera_invalid
    ldr w9, [x21, #0x20]
    cmp w8, w9
    b.ne camera_fresh
    ldr w9, [x21, #0x24]
    cmp w9, #8
    b.hs camera_invalid
    add w9, w9, #1
    str w9, [x21, #0x24]
    cmp w9, #8
    b.hs camera_invalid
    b camera_input
camera_fresh:
    str w8, [x21, #0x20]
    str wzr, [x21, #0x24]
camera_input:
    // Sample both axes once. Yaw, pitch and handoff decisions share this
    // coherent pair throughout the frame. Upper stack belongs to this hook.
    bl right_camera_vector
    stp s0, s1, [sp, #0x60]
    str w0, [sp, #0x68]
    ldr s0, [x22, #8]
    ldr s1, [x22, #0x28]
    bl camera_checked_atan
    fmov s8, s0
    ldr w8, [x21, #4]
    cbz w8, camera_capture
    ldr x8, [x21, #8]
    cmp x8, x26
    b.eq camera_orbit
camera_capture:
    // The finite published view and fresh input epoch establish the new
    // anchor. A held look must be usable immediately after regaining control.
    ldr s0, [x25, #0x158]
    ldr s1, [x25, #0x160]
    ldr s2, [x25, #0x14C]
    ldr s3, [x25, #0x154]
    fsub s0, s0, s2
    fsub s1, s1, s3
    bl camera_checked_atan
    ldr w8, [x24, #0x274]
    and w9, w8, #0x7F800000
    mov w10, #0x7F800000
    cmp w9, w10
    b.eq camera_invalid
    str w8, [x21, #0x18]
    stp s0, s8, [x21, #0x10]
    str x26, [x21, #8]
    mov w8, #1
    str w8, [x21, #4]
camera_orbit:
    // Stop an automatic turn before its first step on a manual frame, even
    // if the camera runs before the next movement-input eligibility update.
    ldr w8, [sp, #0x68]
    cbz w8, camera_r6_auto_ready
    adrp x8, 0xb2c000
    str wzr, [x8, #0xc98]
camera_r6_auto_ready:
    ldr w0, [sp, #0x68]
    bl r6_rear_step
    cbnz w0, camera_r6_auto_done
    bl camera_r4_auto_orbit
camera_r6_auto_done:
    ldr s9, [sp, #0x60]
    fcmp s9, #0.0
    b.eq camera_rotate
    ldr s0, camera_r6_yaw_speed
    fmul s9, s9, s0
    ldr w8, [x25, #0xA4]
    and w9, w8, #0x7F800000
    mov w10, #0x7F800000
    cmp w9, w10
    b.eq camera_invalid
    fmov s0, w8
    fmov s1, wzr
    fmax s0, s0, s1
    fmov s1, #3.0
    fmin s0, s0, s1
    fmul s9, s9, s0
    ldr s0, [x21, #0x10]
    fadd s0, s0, s9
    bl crm_wrap
    str s0, [x21, #0x10]
    ldr s0, [x21, #0x14]
    fadd s0, s0, s9
    bl crm_wrap
    str s0, [x21, #0x14]
// Candidate replacement of camera_rotate through camera_columns only.
// Ordinary Chase pin already gated/locked; x21 state, x22 stack base matrix.
// Build a world-up visual camera basis from held baseTarget yaw. Translation
// is untouched; player/skeleton/collision transforms are not written.
// Preserve manual horizontal orbit and relative +274 consumer override.
camera_rotate:
    ldr s8, [x21, #0x14]
    fmov s0, s8
    bl crm_cosf
    fmov s9, s0
    fmov s0, s8
    bl crm_sinf
    fmov s1, wzr
    stp s9, s1, [x22]
    str s0, [x22, #8]
    fmov s2, #1.0
    stp s1, s2, [x22, #0x10]
    str s1, [x22, #0x18]
    fneg s0, s0
    stp s0, s1, [x22, #0x20]
    str s9, [x22, #0x28]

    // Temporarily override only the offset consumer. Keep original spring state.
    ldr w8, [x24, #0x274]
    str w8, [sp, #0x50]
    ldr w8, [x21, #0x18]
    str w8, [x24, #0x274]
    // Keep P2 lock through restore/offset/align/ease; input never spins.
    // Pitch wrapper does not reacquire P2. Its native18520 call is bounded.
    ldrb w8, [x24, #0x222]
    strb w8, [sp, #0x58]
    ldrb w8, [sp, #0x59]
    cbz w8, camera_r5_pitch_init_ready
    strb wzr, [x24, #0x222]
camera_r5_pitch_init_ready:
    mov x0, x24
    mov x1, x23
    // Pass the same frame's normalized Y by bit pattern; pitch still
    // applies the user's native inversion and time scale.
    ldr w4, [sp, #0x64]
    mov w5, #1
    bl pitch_mainbridge
    ldrb w8, [sp, #0x58]
    strb w8, [x24, #0x222]
    ldr w8, [sp, #0x50]
    str w8, [x24, #0x274]
    b camera_return
camera_invalid:
    adrp x8, 0xb2c000
    str wzr, [x8, #0xc80]
    str wzr, [x8, #0xc98]
    str xzr, [x8, #0xca8]
    str wzr, [x21, #4]
    stlr wzr, [x21]
    str wzr, [sp, #0x5C]
    b camera_original
camera_busy:
    clrex
    // Never modify or release someone else's lock. A verified vault or
    // rear-return episode can still use the last safe ordinary pose.
    bl r6_camera_hold_gate
    cbz x0, camera_original
    cmp x0, x20
    b.ne camera_original
    mov x26, x0
    mov x0, x24
    mov x1, x23
    bl 0x18520
    mov x0, x22
    mov x1, x23
    mov x2, x26
    bl r6_vault_offsets
    b camera_pose_done
camera_original:
    mov x0, x24
    mov x1, x23
    mov w5, wzr // no captured pair on this path; SDK checks its own gate
    bl pitch_mainbridge
camera_return:
    // R1 common chase-only path; s0 is the actual native offset pitch token.
    // crm_gate is integer-only and preserves it for framing.
    bl r7_camera_gate
    cbz x0, camera_pose_done
    cmp x0, x20
    b.ne camera_pose_done
    mov x25, x1
    // All four modules are identity-bound; absent RTLD keeps original pose.
    ldr x16, [x21, #0xA8]
    cbz x16, camera_pose_done
    blr x16
    cbz w0, camera_pose_done
camera_follow:
    ldr w8, [sp, #0x5C]
    cbz w8, camera_r5_follow_only
    add x0, x21, #0x500
    mov x1, x21
    mov x2, x22
    mov x3, x23
    bl camera_r5_align
camera_r5_follow_only:
    bl rtld_follow_bridge
    ldr w8, [sp, #0x5C]
    cbz w8, camera_pose_done
    ldr w3, [sp, #0x68] // manual input cancels recovery ease on this frame
    add x0, x21, #0x500
    mov x1, x22
    mov x2, x23
    ldr s0, [x25, #0xA4]
    bl camera_r5_ease
camera_pose_done:
    ldr w8, [sp, #0x5C]
    cbz w8, camera_r5_no_lock
    stlr wzr, [x21]
camera_r5_no_lock:
    ldp d8, d9, [sp, #0x40]
    ldp x25, x26, [sp, #0x30]
    ldp x23, x24, [sp, #0x20]
    ldp x21, x22, [sp, #0x10]
    ldp x29, x30, [sp], #0x70
    ret
// Only called with lock held and this wrapper's frame active. A rejected vector
// branches to the wrapper's cleanup directly; it never returns through its BL.
// |x|+|z| must be finite and >=2^-20, avoiding zero/uninitialized camera/base.
camera_checked_atan:
    fabs s2, s0
    fabs s3, s1
    fadd s2, s2, s3
    mov w9, #0x7F800000
    fmov s3, w9
    fcmp s2, s3
    b.hs camera_invalid
    mov w9, #0x35800000
    fmov s3, w9
    fcmp s2, s3
    b.lo camera_invalid
    b crm_atan2f
camera_r6_yaw_speed: .word 0xbd75c28f // -0.06 per native dt unit
