// Main input continuation relocated into SDK RX padding.
sdk_input:
// x22 is AAPCS-preserved by aim_produce and preserved by crm_gate.
MAIN x22, 0xB2C740, x25
bl r6_look_publish // current mapped sample, before the native PAD publication
bl omni_normalize
ldr x16, [x22, #0x68]
cbz x16, sdk_no_aim
mov w0, #0
mov x1, x25
blr x16
cbz x0, sdk_no_aim
and x28, x28, #0xfffffffffffffff0
str x28, [x24, #0x18]
sdk_no_aim:
bl crm_gate
mov x20, x0
mov x21, x1
bl r6_route_r_buttons
// Native B stays separate; owner-bound L3 latch survives unheld reload.
mov x0, x20
add x1, x22, #0x70
mov x2, x24
mov x3, x28
add x4, x22, #0x28
mov x5, x19
mov w6, #1
cbz x20, input_sprint_call
ldrb w8, [x20, #0x115]
cmp w8, #6
b.ne input_sprint_call
ldrb w8, [x20, #0x116]
cmp w8, #4
cset w6, eq
input_sprint_call:
bl sprint_r4_update
mov x28, x0
str x28, [x24, #0x18]
// Clear per-frame motion owner before publishing a newly validated amplitude.
adrp x8, 0xb2c000
str xzr, [x8, #0xc38]
// Independent camera valid words must clear even when the P2 lock is busy.
cbnz x20, input_try_lock
bl r7_lower_gate
cbnz x0, input_try_lock
str wzr, [x22, #0xC4]
str wzr, [x22, #0xEC]
input_try_lock:
ldaxr w9, [x22]
cbnz w9, input_busy
mov w10, #1
stxr w9, w10, [x22]
cbnz w9, input_busy
cbnz x20, r7_input_ordinary
b r7_input_camera_only
r7_input_ordinary:
ldr w9, [x22, #0x1c]
add w9, w9, #1
str w9, [x22, #0x1c]
ldr w9, [x22, #4]
cbz w9, input_no_pin
ldr x9, [x22, #8]
cmp x9, x20
b.ne input_invalidate
ldp w9, w10, [x22, #0x70]
scvtf s0, w9
scvtf s1, w10
fmul s2, s0, s0
fmadd s2, s1, s1, s2
ldr s3, input_mag2
fcmp s2, s3
b.le input_center
bl 0x654090
fmov w23, s0
ldr w9, [x21, #0x14C]
ldr w10, [x21, #0x154]
ldr w11, [x21, #0x158]
ldr w12, [x21, #0x160]
ldr w13, [x21, #0x14C]
cmp w9, w13
b.ne input_no_pin
ldr w13, [x21, #0x154]
cmp w10, w13
b.ne input_no_pin
ldr w13, [x21, #0x158]
cmp w11, w13
b.ne input_no_pin
ldr w13, [x21, #0x160]
cmp w12, w13
b.ne input_no_pin
fmov s2, w9
fmov s3, w10
fmov s0, w11
fmov s1, w12
fsub s0, s0, s2
fsub s1, s1, s3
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
// Manual input overrides automatic recentering. Left nonzero and gate are
// already established. Preserve the actual yaw S0 while checking right axes.
str s0, [sp, #-16]!
bl right_input_vector
ldr s0, [sp], #16
cbz w0, r6_input_right_neutral
adrp x8, 0xb2c000
str wzr, [x8, #0xe50]
r6_input_right_neutral:
eor w0, w0, #1
ubfx x8, x28, #6, #1
and w0, w0, w8
bl camera_r4_auto_reference
bl r6_rear_left_reference
bl r6_remember_control_basis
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
ldr s5, [x21, #0xa4]
fmov w9, s5
ubfx w9, w9, #23, #8
cmp w9, #255
b.eq input_invalidate
fmov s1, #3.0
fmin s5, s5, s1
fmov s1, wzr
fmax s5, s5, s1
// Pad茅 [2/2] for 1-exp(-ln(2)*dt): half error at dt=1, zero at dt=0.
// Finite dt has already been clamped to [0,3]. No new libm call or FP mode.
ldr s1, movement_r5_ln2
fmul s2, s5, s1
fmov s1, #6.0
fmul s6, s2, s1
fmadd s6, s2, s2, s6
fmov s1, #12.0
fadd s6, s6, s1
fmul s1, s2, s1
fdiv s1, s1, s6
fmul s4, s0, s1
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
mov x8, x28
and x8, x8, #0xfffffffffffffff0
orr x8, x8, x23
mov x28, x8
str x8, [x24, #0x18]
bl omni_forward
b input_unlock
input_center:
adrp x8, 0xb2c000
str wzr, [x8, #0xe50]
mov w23, wzr
bl omni_forward
and x28, x28, #0xfffffffffffffff0
str x28, [x24, #0x18]
bl input_auto_clear
b input_unlock
input_invalidate:
cbnz x20, input_r5_observed
bl camera_r5_input_observe
input_r5_observed:
bl input_auto_clear
str wzr, [x22, #4]
// Reset private camera state even if aim/menu does not call the chase camera.
// x22 already addresses main+B2C740; both stores remain in audited RW tail.
str wzr, [x22, #0xC4]
str wzr, [x22, #0xEC]
input_unlock:
stlr wzr, [x22]
b input_restore
input_no_pin:
// A transient pin/snapshot gap must not turn a fixed stick into tank steering.
bl input_r5_hold_heading
cbnz w0, input_unlock
bl input_auto_clear
b input_unlock
input_busy:
clrex
bl input_r5_hold_heading
cbnz w0, input_restore
bl input_auto_clear
input_restore:
msr fpcr, x26
msr fpsr, x27
mov x8, x28
ldr x9, [x24, #0x10]
b 0x260aa0
// Only our private recenter state; do not touch a lock owned by camera.
input_auto_clear:
adrp x8, 0xb2c000
str wzr, [x8, #0xc80]
str wzr, [x8, #0xc98]
str xzr, [x8, #0xca8]
ret
input_mag2: .word 0
input_turn_rate: .word 0x3f19999a
input_forward_limit: .word 0x3f9c28f6

// Transient-gap fallback, existing active episode only. Do not touch phase,
// camera targets, epoch or a lock held by another thread. Input wrapper already
// owns complete caller-save/FP protection. x20=P iff current common gate passed.
// Return w0=1 if native direction was made safe; w0=0 requests normal hard reset.
// Clobbers x0,x8..10,x17,s0..3,NZCV; sets w23 forward and x28 held output.
// x23/x28 belong to the already-saved enclosing input wrapper, not AAPCS calls.
input_r5_hold_heading:
    mov w0, wzr
    cbz x20, auto_r5_hold_return
    str x30, [sp, #-16]!
    bl r6_gap_hold
    ldr x30, [sp], #16
    cbnz w0, auto_r5_hold_return
    tbz x28, #6, auto_r5_hold_return
    adrp x8, 0xB2C000
    add x8, x8, #0xC80
    ldar w9, [x8]
    cmp w9, #2
    b.ne auto_r5_hold_return
    ldr x9, [x8, #8]
    cmp x9, x20
    b.ne auto_r5_hold_return
    ldr w9, [x8, #0x18]
    cbz w9, auto_r5_hold_return
    ldp w9, w10, [x22, #0x70]
    orr w9, w9, w10
    cbz w9, auto_r5_hold_return
    stp x8, x30, [sp, #-16]!
    bl right_input_vector
    ldp x8, x30, [sp], #16
    cbz w0, input_r6_gap_neutral
    mov w0, wzr
    b auto_r5_hold_return
input_r6_gap_neutral:
    // Input owns this diagnostic counter; it is not a camera target or lock.
    // At most8 consecutive input gaps. A successful reference read clears it.
    ldr w9, [x8, #0x2C]
    cmp w9, #8
    b.hs auto_r5_hold_return
    add w9, w9, #1
    str w9, [x8, #0x2C]
    mov x17, x30
    and x28, x28, #0xfffffffffffffff0
    orr x28, x28, #1
    str x28, [x24, #0x18]
    mov w23, #1
    bl omni_forward
    mov x30, x17
    mov w0, #1
auto_r5_hold_return:
    ret

movement_r5_ln2: .word 0x3f317218
