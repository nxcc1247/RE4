// Candidate only; parent allocates code space. State assigned main+B2CC80..CCB0.
// +00 phase(0 idle,1 delay,2 active), +04 elapsed, +08 owner,
// +10 frozen targetBaseYaw, +14 latest left angle / active frozen reference,
// +18 eligible, +1C latest actual published yaw.
// +20 sin(referenceYaw), +24 cos(referenceYaw), +28 active entry left angle,
// +2C input-owned consecutive transient-gap count (max8).
// Both entries run while the existing P2 lock is held. Invalid/zero-left/busy
// input exits and camera invalidation must clear phase+eligible in the parent.
// Main-module implementation; crm_wrap is existing bounded-angle helper.

// Input ABI: s0 actual published yaw after atan2; w0 current eligibility;
// x20 player. Eligibility: mapped KEY_RUN bit6, nonzero radial left input,
// both right bytes within +/-12 and accepted current common gate (including
// the precisely accepted unheld reload/owned completion windows in R4).
// Returns s0 either actual yaw or frozen reference; preserves w23 and all
// callee-saved registers, LR, FPCR/FPSR. Clobber x8,x9,NZCV only besides w0.
camera_r4_auto_reference:
    adrp x8, 0xB2C000
    add x8, x8, #0xC80
    str wzr, [x8, #0x2C]
    str w0, [x8, #0x18]
    str s0, [x8, #0x1C]
    ldr x9, [x8, #8]
    cmp x9, x20
    b.ne camera_r4_ref_owner
    cbz w0, camera_r4_ref_reset
    ldr w9, [x8]
    cmp w9, #2
    b.ne camera_r4_ref_live
    // Same stick keeps its pre-orbit world intent. A deliberate angular
    // change uses the CURRENT published screen basis without a neutral step.
    // Compare to the entry angle, not previous frame, so slow steering counts.
    mrs x9, fpsr
    stp x9, x30, [sp, #-16]!
    fmov s0, w23
    ldr s1, [x8, #0x28]
    fsub s0, s0, s1
    bl crm_wrap
    fabs s0, s0
    ldr s1, auto_r5_steer_threshold
    fcmp s0, s1
    ldp x9, x30, [sp], #16
    msr fpsr, x9
    b.hi auto_r5_reference_steer
    ldr s0, [x8, #0x14]
    ret
auto_r5_reference_steer:
    ldr s0, [x8, #0x1C]
    b camera_r4_ref_reset
camera_r4_ref_owner:
    str x20, [x8, #8]
camera_r4_ref_reset:
    str xzr, [x8, #0x28]
    str wzr, [x8]
camera_r4_ref_live:
    str w23, [x8, #0x14]
    ret

// Camera ABI: called at camera_orbit before existing manual orbit, with
// x21=P2 state, x25=G, x26=P, pin valid and P2 lock already held.
// Preserves x19..29 and d8..15; clobbers x0..3,x8..10,x16,x17,s0..7,NZCV.
// No player write. Only add the same yaw delta to the two private camera targets.
camera_r4_auto_orbit:
    mov x17, x30
    adrp x3, 0xB2C000
    add x3, x3, #0xC80
    ldr w8, [x3, #0x18]
    cbz w8, camera_r4_auto_reset
    ldr x8, [x3, #8]
    cmp x8, x26
    b.ne camera_r4_auto_reset
    ldr s6, [x25, #0xA4]
    fcmp s6, #0.0
    b.le camera_r4_auto_reset
    fmov s0, #3.0
    fcmp s6, s0
    b.hi camera_r4_auto_reset
    ldr w8, [x3]
    cmp w8, #2
    b.eq camera_r4_auto_active
    // Use the current input intent for the delay qualification: changing the
    // left stick away from toward-camera resets immediately, without waiting
    // for the player's bounded heading smoother to finish turning.
    ldr s0, [x3, #0x14]
    fabs s1, s0
    ldr s2, camera_r4_toward_threshold
    fcmp s1, s2
    b.lo camera_r4_auto_reset
    // The native start-frame and ongoing-walk paths both reach 30 units
    // at one second. Start from the established R5 entry-clock convention.
    fmov s1, wzr
    cbz w8, camera_r4_auto_elapsed
    ldr s1, [x3, #4]
camera_r4_auto_elapsed:
    fadd s1, s1, s6
    str s1, [x3, #4]
    mov w8, #1
    str w8, [x3]
    ldr s2, camera_r4_delay
    fcmp s1, s2
    b.lo camera_r4_auto_done
    ldr s0, [x26, #0xB4]
    fabs s1, s0
    fmov s2, #16.0
    fcmp s1, s2
    b.hi camera_r4_auto_reset
    ldr s1, [x3, #0x1C]
    fsub s0, s0, s1
    bl crm_wrap
    ldr s1, [x21, #0x14]
    fadd s0, s0, s1
    bl crm_wrap
    str s0, [x3, #0x10]
    // Freeze the CURRENT world movement direction even if input's heading
    // smoothing has not yet caught up with the published camera reference.
    // Input computes wrap(reference-leftAngle), hence reference=PYaw+leftAngle.
    ldr s0, [x3, #0x14]
    str s0, [x3, #0x28]
    ldr s1, [x26, #0xB4]
    fadd s0, s0, s1
    bl crm_wrap
    str s0, [x3, #0x14]
    // Publish the equivalent frozen world reference to unheld moving-reload
    // consumers too. Original libm may clobber every caller-saved register.
    stp x3, x17, [sp, #-0x20]!
    str s6, [sp, #0x10]
    bl crm_sinf
    ldr x3, [sp]
    str s0, [x3, #0x20]
    ldr s0, [x3, #0x14]
    bl crm_cosf
    ldp x3, x17, [sp]
    ldr s6, [sp, #0x10]
    add sp, sp, #0x20
    str s0, [x3, #0x24]
    mov w8, #2
    // Reload movement may sample outside P2 lock: publish vector before phase2.
    // That consumer must acquire phase and recheck owner/eligible on its sample.
    stlr w8, [x3]
camera_r4_auto_active:
    ldr s0, [x3, #0x10]
    fabs s1, s0
    fmov s2, #16.0
    fcmp s1, s2
    b.hi camera_r4_auto_reset
    ldr s1, [x21, #0x14]
    fsub s0, s0, s1
    bl crm_wrap
    // Fast large-angle response, bounded by .12rad per30-Hz unit, and a
    // 3-unit time constant near the target. Never chase the changing player yaw.
    fmov s1, #3.0
    fadd s1, s1, s6
    fdiv s1, s6, s1
    fmul s0, s0, s1
    ldr s1, camera_r4_max_step
    fmul s1, s1, s6
    fneg s2, s1
    fmin s0, s0, s1
    fmax s7, s0, s2
    ldr s0, [x21, #0x10]
    fadd s0, s0, s7
    bl crm_wrap
    str s0, [x21, #0x10]
    ldr s0, [x21, #0x14]
    fadd s0, s0, s7
    bl crm_wrap
    str s0, [x21, #0x14]
    b camera_r4_auto_done
camera_r4_auto_reset:
    str xzr, [x3, #0x28]
    str wzr, [x3]
    str wzr, [x3, #0x18]
camera_r4_auto_done:
    mov x30, x17
    ret
camera_r4_toward_threshold: .word 0x40060A92
camera_r4_delay: .word 0x41F00000
camera_r4_max_step: .word 0x3DF5C28F

// 0.08 rad (4.58 deg) cumulative angular change; amplitude-only noise keeps intent.
auto_r5_steer_threshold: .word 0x3DA3D70A
