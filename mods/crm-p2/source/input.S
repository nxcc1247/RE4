// RE4 Switch 1.0.2 / 82C2A04A21D3E0B850F273D4149C9003.
// All addresses below are flat module offsets; IPS offsets add 0x100.
// Link/assemble this together with camera.S at the audited code-cave VA.
// PROVISIONAL state address B2C740: builder MUST reject it until its audit passes.
// State ABI (64 bytes): lock +00, valid +04, player +08, camTarget +10,
// baseTarget +14, heldRelativeYaw +18, inputEpoch +1C, lastCameraEpoch +20,
// staleCount +24, reserved +28..3F. No layout changes are made here.
//
// Patch 260A9C original 09 0B 40 F9 (ldr x9,[x24,#0x10]) with B input_hook.
// Entry: x8 normalized current held, x19 intermediate axes, x24 final input.
// Exit: all GPR/SIMD/FP control/status state preserved except intentional x8;
// replay original x9 load and branch 260AA0. NZCV is dead on the resumed path.
// The only new calls are crm_gate, crm_wrap, and existing atan2f PLT 654090.
// P2: movement follows published eye/target yaw each frame. The private +10
// target remains camera-owned; do not feed collision error back into its pin.
// x18 is saved/restored, never used as a scratch register. All q0..q31 are
// saved because AAPCS64 preserves only the LOW 64 bits of v8..v15 across BL.
// x19/x24 are never modified; x20..x23 are private, saved temporaries.

.text
.global input_hook
.global crm_gate
.global crm_wrap
.p2align 2

input_hook:
    sub sp, sp, #0x2d0
    stp x0, x1, [sp, #0x00]
    stp x2, x3, [sp, #0x10]
    stp x4, x5, [sp, #0x20]
    stp x6, x7, [sp, #0x30]
    stp x8, x9, [sp, #0x40]
    stp x10, x11, [sp, #0x50]
    stp x12, x13, [sp, #0x60]
    stp x14, x15, [sp, #0x70]
    stp x16, x17, [sp, #0x80]
    stp x18, x30, [sp, #0x90]
    stp x20, x21, [sp, #0xa0]
    stp x22, x23, [sp, #0xb0]
    stp q0, q1, [sp, #0xc0]
    stp q2, q3, [sp, #0xe0]
    stp q4, q5, [sp, #0x100]
    stp q6, q7, [sp, #0x120]
    stp q8, q9, [sp, #0x140]
    stp q10, q11, [sp, #0x160]
    stp q12, q13, [sp, #0x180]
    stp q14, q15, [sp, #0x1a0]
    stp q16, q17, [sp, #0x1c0]
    stp q18, q19, [sp, #0x1e0]
    stp q20, q21, [sp, #0x200]
    stp q22, q23, [sp, #0x220]
    stp q24, q25, [sp, #0x240]
    stp q26, q27, [sp, #0x260]
    stp q28, q29, [sp, #0x280]
    stp q30, q31, [sp, #0x2a0]
    mrs x9, fpcr
    mrs x10, fpsr
    str x9, [sp, #0x2c0]
    str x10, [sp, #0x2c8]

    bl crm_gate
    mov x20, x0
    mov x21, x1
    adrp x22, 0xb2c000
    add x22, x22, #0x740
    // One exclusive attempt, never spin or clear another thread's lock.
    ldaxr w9, [x22]
    cbnz w9, input_busy
    mov w10, #1
    stxr w9, w10, [x22]
    cbnz w9, input_restore
    cbz x20, input_invalidate
    ldr w9, [x22, #0x1c]
    add w9, w9, #1
    str w9, [x22, #0x1c]
    ldr w9, [x22, #4]
    cbz w9, input_unlock
    ldr x9, [x22, #8]
    cmp x9, x20
    b.ne input_invalidate

    ldp w9, w10, [x19]
    scvtf s0, w9
    scvtf s1, w10
    fmul s2, s0, s0
    fmadd s2, s1, s1, s2
    ldr s3, input_mag2
    fcmp s2, s3
    // Original 260600..260604 does NOT erase existing digital direction bits
    // inside the analog deadzone. Preserve them, axes, and yaw here as well.
    b.le input_unlock
    bl 0x654090
    // w23 is callee-saved and its original value was saved on entry. Keep the
    // stick angle across the second atan2f, which may destroy all scratch FP.
    fmov w23, s0
    // FE20 publishes this eye/target pair; FF28..FF3C uses it for the view.
    // Re-read the four raw coordinates to reject a detectable concurrent
    // publication. This is a bounded consistency check, not a game-owned lock.
    ldr w9, [x21, #0x14C]
    ldr w10, [x21, #0x154]
    ldr w11, [x21, #0x158]
    ldr w12, [x21, #0x160]
    ldr w13, [x21, #0x14C]
    cmp w9, w13
    b.ne input_unlock
    ldr w13, [x21, #0x154]
    cmp w10, w13
    b.ne input_unlock
    ldr w13, [x21, #0x158]
    cmp w11, w13
    b.ne input_unlock
    ldr w13, [x21, #0x160]
    cmp w12, w13
    b.ne input_unlock
    fmov s2, w9
    fmov s3, w10
    fmov s0, w11
    fmov s1, w12
    fsub s0, s0, s2
    fsub s1, s1, s3
    // Reject non-finite or near-vertical/zero projected view vectors. Never
    // manufacture atan2(0,0); retain original input and invalidate safely.
    fabs s2, s0
    fabs s3, s1
    fadd s2, s2, s3
    mov w9, #0x7F800000
    fmov s3, w9
    fcmp s2, s3
    b.hs input_invalidate
    mov w9, #0x35800000
    fmov s3, w9
    fcmp s2, s3
    b.lo input_invalidate
    bl 0x654090
    fmov s1, w23
    fsub s0, s0, s1
    bl crm_wrap
    ldr s3, [x20, #0xb4]
    fmov s1, #16.0
    fabs s4, s3
    fcmp s4, s1
    b.hi input_invalidate
    fsub s0, s0, s3
    bl crm_wrap
    // s0 = wrapped target error, s3 = original player yaw.
    fmov s1, #0.25
    fmul s4, s0, s1
    ldr s5, [x21, #0xa4]
    // Match camera.S: reject every non-finite dt before any player write.
    fmov w9, s5
    ubfx w9, w9, #23, #8
    cmp w9, #255
    b.eq input_invalidate
    fmov s1, #3.0
    fmin s5, s5, s1
    fmov s1, wzr
    fmax s5, s5, s1
    ldr s1, input_turn_rate
    fmul s5, s5, s1
    fneg s6, s5
    fmin s4, s4, s5
    fmax s4, s4, s6
    fsub s5, s0, s4
    fabs s5, s5
    ldr s1, input_forward_limit
    fcmp s5, s1
    cset w23, lo
    fadd s0, s3, s4
    bl crm_wrap
    str s0, [x20, #0xb4]
    // Preserve every non-direction key, including the original run bit 6.
    // Both current x8 (its saved slot) and held memory must agree before the
    // original game's pressed/released/repeat computation at 260AA0 onward.
    ldr x8, [sp, #0x40]
    and x8, x8, #0xfffffffffffffff0
    orr x8, x8, x23
    str x8, [sp, #0x40]
    str x8, [x24, #0x18]
    mov w9, #63
    cmp w23, #0
    csel w9, w9, wzr, ne
    stp wzr, w9, [x19]
    b input_unlock

input_invalidate:
    str wzr, [x22, #4]
input_unlock:
    stlr wzr, [x22]
    b input_restore
input_busy:
    clrex
input_restore:
    ldr x9, [sp, #0x2c0]
    ldr x10, [sp, #0x2c8]
    msr fpcr, x9
    msr fpsr, x10
    ldp q0, q1, [sp, #0xc0]
    ldp q2, q3, [sp, #0xe0]
    ldp q4, q5, [sp, #0x100]
    ldp q6, q7, [sp, #0x120]
    ldp q8, q9, [sp, #0x140]
    ldp q10, q11, [sp, #0x160]
    ldp q12, q13, [sp, #0x180]
    ldp q14, q15, [sp, #0x1a0]
    ldp q16, q17, [sp, #0x1c0]
    ldp q18, q19, [sp, #0x1e0]
    ldp q20, q21, [sp, #0x200]
    ldp q22, q23, [sp, #0x220]
    ldp q24, q25, [sp, #0x240]
    ldp q26, q27, [sp, #0x260]
    ldp q28, q29, [sp, #0x280]
    ldp q30, q31, [sp, #0x2a0]
    ldp x0, x1, [sp, #0x00]
    ldp x2, x3, [sp, #0x10]
    ldp x4, x5, [sp, #0x20]
    ldp x6, x7, [sp, #0x30]
    ldp x8, x9, [sp, #0x40]
    ldp x10, x11, [sp, #0x50]
    ldp x12, x13, [sp, #0x60]
    ldp x14, x15, [sp, #0x70]
    ldp x16, x17, [sp, #0x80]
    ldp x18, x30, [sp, #0x90]
    ldp x20, x21, [sp, #0xa0]
    ldp x22, x23, [sp, #0xb0]
    add sp, sp, #0x2d0
    ldr x9, [x24, #0x10]
    b 0x260aa0

// Side-effect-free shared gate. Outputs x0=P or zero, x1=G (possibly zero).
// Clobbers ONLY x0..x3, x8..x10 and NZCV. No FP/SIMD or memory writes.
// The status masks retain their documented "candidate port mapping" status.
// Extra direct evidence exists for G+5090 bit18 (subscreen). Options coverage
// and transition timing still require the consolidated hardware test.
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

// Required differential checks before producing the installable IPS:
// 1. Original hook bytes and source hash/build ID; all cave/state/gyro conflicts.
// 2. Fallback for each gate, absent/foreign state, busy lock, STXR failure,
//    deadzone and corrupt angle/dt: original x8/axes/yaw, all registers (q HIGH
//    halves too), stack, FPCR/FPSR; x9 must equal original [x24+10].
// 3. Held/run preservation and forward/neutral agreement in x8, [x24+18], axes;
//    original edge generation at 260AA0 must see exactly the modified current.
// 4. Eight stick directions, +/-pi crossing, dt<0/0/1/3/>3, threshold 900,
//    strict forward threshold 1.22, release, identity change and epoch overflow.
// 5. Branch ranges, literal pools, final assembled size, unlocked exits, bounded
//    lock contention and state ABI agreement with camera.S.
