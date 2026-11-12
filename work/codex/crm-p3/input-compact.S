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
// Exit: live input registers and FP control/status preserved except intentional x8;
// replay original x9 load and branch 260AA0. NZCV is dead on the resumed path.
// The only new calls are crm_gate, crm_wrap, and existing atan2f PLT 654090.
// P2: movement follows published eye/target yaw each frame. The private +10
// target remains camera-owned; do not feed collision error back into its pin.
// x18 is never used as a scratch register. Callee-saved d8..15 are never modified;
// no incoming FP scratch value is live in the audited continuation.
// x19/x24 are never modified; x20..x23/x26..x28 are dead-at-hook scratch.

.text
.global input_hook
.global crm_gate
.global crm_wrap
.p2align 2

// Internal hook contract: only x8/x19/x24/SP and original caller frame are
// live at 260A9C. Exact downstream getters take no arguments, and the original
// epilogue restores x19..28/x29/LR/d8/d9 before the no-argument rumble tailcall.
// All our calls preserve x18/x19/x24/x29 and d8..15 by AAPCS64. See live audit.
// x26/x27 keep FP state and x28 keeps intentional held input across BL calls.
input_hook:
    mov x28, x8
    mrs x26, fpcr
    mrs x27, fpsr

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
    mov x8, x28
    and x8, x8, #0xfffffffffffffff0
    orr x8, x8, x23
    mov x28, x8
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
    msr fpcr, x26
    msr fpsr, x27
    mov x8, x28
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
