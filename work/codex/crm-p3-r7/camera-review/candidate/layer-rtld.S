// R4 extension: w3 = gate | analog_nonzero<<1 | qualified_RUN<<2.
// All original upper-body isolation, phase scaling, caches and native decoder
// remain unchanged. A forward RUN selects P+548 table offset30, exactly the
// original run handler30DB04..20; back mode retains existing backward40.
// Caller owns positive analog intent and never passes a RUN-only invalid gate.
// Native lower-body locomotion layer, relocatable to an audited RX cave.
// x0=P, x1=main base, x2=private 0x380-byte state, w3=gate|movement intent<<1.
// Caller invokes only for actual pPL, before the original legs IK pass.
// Caller owns aim_gate(action1), current snapshot owner, and character whitelist.
// gate0 resets this layer. Original MotionMove + weapon context remain untouched.
// State: owner0, epoch8, backC, lastXZ10/14, phase18, alpha1C,
// theta28, distance2C, cos30,sin34. Context40..138, pointers140..240,
// descriptors240..280, bone indices280..2A0. Remaining bytes reserved.
// 0x600 stack: empty model0..330, 9 bone save slots340..580, ABI saves580+.
anim_r3_layer:
    cbnz w3, anim_enter
    str xzr, [x2]
    ret
anim_enter:
    sub sp, sp, #0x600
    add x8, sp, #0x580
    stp x29, x30, [x8, #0x50]
    mov x29, x8
    stp x19, x20, [x29]
    stp x21, x22, [x29, #0x10]
    stp x23, x24, [x29, #0x20]
    stp x25, x26, [x29, #0x30]
    mrs x8, fpcr
    mrs x9, fpsr
    stp x8, x9, [x29, #0x60]
    mov x19, x0
    mov x20, x1
    mov x21, x2
    add x22, x21, #0x40
    str w3, [sp, #0x5f4]
    cbz x19, anim_reset
    ldrb w8, [x19, #0x11a]
    cmp w8, #26
    b.lo anim_reset
    ldr w8, [x19, #0xa4]
    ldr w9, [x19, #0xac]
    ldr w10, [x19, #0xb4]
    ubfx w8, w8, #23, #8
    ubfx w9, w9, #23, #8
    ubfx w10, w10, #23, #8
    cmp w8, #255
    b.eq anim_reset
    cmp w9, #255
    b.eq anim_reset
    cmp w10, #255
    b.eq anim_reset
    add x8, x20, #0xb2c, lsl #12
    ldr w7, [x8, #0x7e0]
    ldr x8, [x21]
    cmp x8, x19
    b.ne anim_first
    ldr w8, [x21, #8]
    str wzr, [x21, #0x2c]
    cmp w8, w7
    b.eq anim_sample
    sub w8, w7, w8
    cmp w8, #1
    b.ne anim_first
    str w7, [x21, #8]
    ldr s0, [x19, #0xa4]
    ldr s1, [x19, #0xac]
    ldp s2, s3, [x21, #0x10]
    stp s0, s1, [x21, #0x10]
    tbz w3, #1, anim_stopped
    fsub s0, s0, s2
    fsub s1, s1, s3
    fmul s2, s0, s0
    fmadd s2, s1, s1, s2
    fmov w8, s2
    ubfx w8, w8, #23, #8
    cmp w8, #255
    b.eq anim_reset
    fsqrt s2, s2
    ldr s3, anim_max_distance
    fcmp s2, s3
    b.hi anim_first
    fmov s3, #0.25
    fcmp s2, s3
    b.le anim_stopped
    // Previous frame's collision-adjusted world displacement drives phase/yaw.
    str s2, [x21, #0x2c]
    MAIN x16, 0x654090, x20
    blr x16
    ldr s1, [x19, #0xb4]
    fsub s0, s0, s1
    str s0, [sp, #0x5f0]
    MAIN x16, 0x654050, x20
    blr x16
    str s0, [x21, #0x30]
    ldr s0, [sp, #0x5f0]
    MAIN x16, 0x654060, x20
    blr x16
    ldr s1, [x21, #0x30]
    ldr w9, [x21, #0xc]
    // Hysteresis avoids forward/back flip-flop near pure sideways travel.
    fmov s2, #0.25
    fcmp s1, s2
    csel w8, wzr, w9, gt
    fneg s2, s2
    fcmp s1, s2
    csinc w8, w8, wzr, ge
    str w8, [x21, #0xc]
    cbz w8, anim_forward
    fneg s0, s0
    fneg s1, s1
anim_forward:
    stp s1, s0, [x21, #0x30]
    cmp w8, w9
    ldr s2, [x21, #0x1c]
    fmov s3, #0.25
    fmin s4, s2, s3
    fcsel s2, s2, s4, eq
    fadd s2, s2, s3
    fmov s3, #1.0
    fmin s2, s2, s3
    str s2, [x21, #0x1c]
    MAIN x16, 0x654090, x20
    blr x16
    str s0, [x21, #0x28]
    b anim_sample
anim_stopped:
    ldr s0, [x21, #0x1c]
    fmov s1, #0.25
    fsub s0, s0, s1
    fmov s1, wzr
    fmax s0, s0, s1
    str s0, [x21, #0x1c]
anim_sample:
    ldr s0, [x21, #0x1c]
    fcmp s0, #0.0
    b.le anim_return
    ldr x8, [x19, #0x548]
    cbz x8, anim_reset
    ldr w9, [x21, #0xc]
    mov w10, #0x10
    mov w11, #0x40
    cmp w9, #0
    csel x10, x10, x11, eq
    // RUN bit2 supplied only by the qualified caller. Native run uses+30.
    // Keep existing backward clip/orientation while travel is still backward.
    ldr w11, [sp, #0x5f4]
    tbz w11, #2, anim_r4_clip_ready
    cbnz w9, anim_r4_clip_ready
    mov w10, #0x30
anim_r4_clip_ready:
    ldr x23, [x8, x10]
    cbz x23, anim_reset
    ldrh w8, [x23]
    sub w8, w8, #1
    cmp w8, #4095
    b.hi anim_reset
    ldrb w8, [x23, #2]
    sub w8, w8, #1
    cmp w8, #127
    b.hi anim_reset
    // Native initializer on an empty PRIVATE model. No live IK/caches touched.
    mov x8, sp
    mov w9, #51
anim_zero_fake:
    stp xzr, xzr, [x8], #16
    subs w9, w9, #1
    b.ne anim_zero_fake
    str xzr, [x22, #0xe8]
    mov x0, sp
    mov x1, x22
    mov x2, x23
    mov x3, xzr
    mov w4, wzr
    mov w5, #4
    mov w6, #1
    fmov s0, wzr
    MAIN x16, 0x2b7080, x20
    blr x16
    // Actual native cycle displacement sets distance -> phase scale.
    ldr s0, [x22, #0x74]
    ldr s1, [x22, #0x7c]
    fmul s0, s0, s0
    fmadd s0, s1, s1, s0
    fmov w8, s0
    ubfx w8, w8, #23, #8
    cmp w8, #255
    b.eq anim_reset
    fsqrt s0, s0
    fmov s1, #1.0
    fcmp s0, s1
    b.le anim_reset
    ldr s1, [x21, #0x2c]
    fdiv s1, s1, s0
    ldr s0, [x21, #0x18]
    fadd s0, s0, s1
    fcvtzu w8, s0
    ucvtf s1, w8
    fsub s0, s0, s1
    str s0, [x21, #0x18]
    ldr s1, [x22, #0x28]
    fmul s0, s0, s1
    str s0, [x22, #0xd4]
    // Compact only real pelvis/leg channels; retain original interpolation data.
    ldrb w23, [x22, #0x38]
    ldr x24, [x22, #8]
    ldr x25, [x22, #0x40]
    ldr x26, [x22, #0x48]
    mov w7, wzr
    add x9, x21, #0x140
    add x10, x21, #0x240
    add x11, x21, #0x280
anim_filter:
    ldr x12, [x24], #8
    ldrb w13, [x25], #1
    ldrh w14, [x26], #2
    sub w8, w13, #17
    cmp w8, #8
    b.hi anim_next
    and w8, w14, #0xe00
    cmp w8, #0x600
    b.eq anim_next
    mov w8, #0x36
    tst w14, w8
    b.eq anim_next
    cmp w7, #32
    b.hs anim_reset
    str x12, [x9], #8
    strh w14, [x10], #2
    strb w13, [x11], #1
    add w7, w7, #1
anim_next:
    subs w23, w23, #1
    b.ne anim_filter
    cbz w7, anim_reset
    strb w7, [x22, #0x38]
    add x8, x21, #0x140
    str x8, [x22, #8]
    add x8, x21, #0x240
    str x8, [x22, #0x48]
    add x8, x21, #0x280
    str x8, [x22, #0x40]
    mov w8, #0x8004
    strh w8, [x22, #0x54]
    mov w8, #0x40000000
    str w8, [x22, #0x58]
    mov x0, x19
    mov w1, #17
    MAIN x16, 0x2b4f90, x20
    blr x16
    add x23, sp, #0x340
    mov w24, #9
    mov x25, x0
anim_save_legs:
    str x25, [x23]
    add x8, x25, #0x1b4
    ldr q0, [x8]
    stur q0, [x23, #8]
    ldrh w8, [x25, #0x1c4]
    strh w8, [x23, #24]
    add x8, x25, #0xa4
    ldp q0, q1, [x8]
    stp q0, q1, [x23, #32]
    add x8, x25, #0x1b4
    stp xzr, xzr, [x8]
    strh wzr, [x25, #0x1c4]
    add x23, x23, #64
    ldr x25, [x25, #0x108]
    subs w24, w24, #1
    b.ne anim_save_legs
    mov x0, x19
    mov x1, x22
    MAIN x16, 0x2b8700, x20
    blr x16
    // Rotate pelvis and foot IK targets toward actual travel; arms stay unchanged.
    add x23, sp, #0x340
    mov w24, #17
anim_blend_bone:
    ldr x25, [x23]
    ldur q0, [x23, #8]
    add x8, x25, #0x1b4
    str q0, [x8]
    ldrh w8, [x23, #24]
    strh w8, [x25, #0x1c4]
    cmp w24, #17
    b.eq anim_add_yaw
    cmp w24, #20
    b.eq anim_rotate_target
    cmp w24, #24
    b.ne anim_blend_pose
anim_rotate_target:
    ldp s2, s3, [x21, #0x30]
    ldr s0, [x25, #0xa4]
    ldr s1, [x25, #0xac]
    fmul s4, s2, s0
    fmadd s4, s3, s1, s4
    fmul s5, s2, s1
    fmsub s5, s3, s0, s5
    str s4, [x25, #0xa4]
    str s5, [x25, #0xac]
anim_add_yaw:
    ldr s0, [x25, #0xb4]
    ldr s1, [x21, #0x28]
    fadd s0, s0, s1
    str s0, [x25, #0xb4]
anim_blend_pose:
    add x26, x25, #0xa4
    add x10, x23, #32
    mov w9, #6
// Original 2A6A90 touches only x8 and s0..2/NZCV; x10/w9 remain live.
anim_blend_component:
    ldr s0, [x26]
    ldr s1, [x10]
    fsub s0, s0, s1
    cmp w9, #3
    b.hi anim_linear
    MAIN x16, 0x2a6a90, x20
    blr x16
anim_linear:
    ldr s1, [x10], #4
    ldr s2, [x21, #0x1c]
    fmadd s0, s0, s2, s1
    str s0, [x26], #4
    subs w9, w9, #1
    b.ne anim_blend_component
    add x0, x25, #0x48
    add x1, x25, #0xb0
    MAIN x16, 0x2a5430, x20
    blr x16
    add x0, x25, #0x48
    add x1, x25, #0xa4
    MAIN x16, 0x2a5b90, x20
    blr x16
    add x0, x25, #0x48
    add x1, x25, #0xbc
    MAIN x16, 0x2a5b00, x20
    blr x16
    add x23, x23, #64
    add w24, w24, #1
    cmp w24, #26
    b.ne anim_blend_bone
    b anim_return
anim_first:
    str x19, [x21]
    str w7, [x21, #8]
    str wzr, [x21, #0xc]
    ldr s0, [x19, #0xa4]
    ldr s1, [x19, #0xac]
    stp s0, s1, [x21, #0x10]
    str xzr, [x21, #0x18]
    str xzr, [x21, #0x28]
    mov w8, #0x3f800000
    str x8, [x21, #0x30]
    b anim_return
anim_reset:
    str xzr, [x21]
anim_return:
    mov x0, x19
    ldp x8, x9, [x29, #0x60]
    msr fpcr, x8
    msr fpsr, x9
    ldp x19, x20, [x29]
    ldp x21, x22, [x29, #0x10]
    ldp x23, x24, [x29, #0x20]
    ldp x25, x26, [x29, #0x30]
    ldp x29, x30, [x29, #0x50]
    add sp, sp, #0x600
    ret
anim_max_distance: .word 0x44000000 // finite512 world units/frame; teleports reset
