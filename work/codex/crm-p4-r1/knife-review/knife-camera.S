// Owner P at +00 publishes only a normal Leon knife episode. The 48-byte
// state ends at B2CFF0. Native FCV, attack calls, damage and distance stay
// in the original handlers.
p4r1_knife_capture:
    sub sp,sp,#0xc0
    stp x19,x20,[sp,#0x70]
    stp x21,x22,[sp,#0x80]
    stp x23,x30,[sp,#0x90]
    mrs x8,fpsr
    str x8,[sp,#0xa0]
    mov x19,x0
    mov x20,x1
    adrp x21,0xb2c000
    add x21,x21,#0xfc0
    stlr xzr,[x21]
    bl p4r1_knife_capture_guard
    cbz w0,p4r1_knife_cap_no
    mov x22,x2                 // packed room and reset generation
    mov w23,w3                 // input poll epoch
    add x8,x20,#0x14c
    ldr q0,[x8]
    ldr d1,[x8,#16]
    str q0,[sp,#0x40]
    str d1,[sp,#0x50]
    ldur q1,[x8,#12]
    fsub v1.4s,v1.4s,v0.4s
    mov v0.s[3],wzr
    mov v1.s[3],wzr
    fmul v2.4s,v1.4s,v1.4s
    faddp v2.4s,v2.4s,v2.4s
    faddp s2,v2.2s
    fmov w8,s2
    ubfx w8,w8,#23,#8
    cmp w8,#255
    b.eq p4r1_knife_cap_no
    fmov s3,#1.0
    fcmp s2,s3
    b.lo p4r1_knife_cap_no
    fsqrt s2,s2
    dup v2.4s,v2.s[0]
    fdiv v1.4s,v1.4s,v2.4s
    str q0,[sp]
    str q1,[sp,#0x30]
    ldr s2,p4r1_knife_far
    fmla v0.4s,v1.4s,v2.s[0]
    str q0,[sp,#0x10]
    str q0,[sp,#0x20]
    mov x0,sp
    add x1,sp,#0x10
    mov w2,wzr
    mov w8,#0x5034
    ldrb w3,[x20,x8]
    add x4,sp,#0x58
    add x5,sp,#0x60
    str xzr,[x4]
    str wzr,[x5]
    bl 0x1d1980
    sub w8,w0,#1
    cmp w8,#2
    b.hi p4r1_knife_cap_far
    ldr q0,[sp,#0x10]
    ldur q1,[x19,#0xa4]
    mov v0.s[3],wzr
    mov v1.s[3],wzr
    mov w8,#0x44a00000          // standing torso reference, 1280 units
    fmov s2,w8
    mov s3,v1.s[1]
    fadd s3,s3,s2
    mov v1.s[1],v3.s[0]
    fsub v1.4s,v0.4s,v1.4s
    ldr q2,[sp,#0x30]
    fmul v1.4s,v1.4s,v2.4s
    faddp v1.4s,v1.4s,v1.4s
    faddp s1,v1.2s
    mov w8,#0x42000000
    fmov s2,w8
    fcmp s1,s2
    b.pl p4r1_knife_cap_target
p4r1_knife_cap_far:
    ldr q0,[sp,#0x20]
p4r1_knife_cap_target:
    str q0,[sp,#0x20]
    mov s1,v0.s[2]
    ldr s2,[x19,#0xa4]
    ldr s3,[x19,#0xac]
    fsub s0,s0,s2
    fsub s1,s1,s3
    fmul s2,s0,s0
    fmadd s2,s1,s1,s2
    fmov w8,s2
    ubfx w8,w8,#23,#8
    cmp w8,#255
    b.eq p4r1_knife_cap_no
    fmov s3,#1.0
    fcmp s2,s3
    b.lo p4r1_knife_cap_no
    bl 0x654090
    str s0,[sp,#0x68]
    bl p4r1_knife_capture_guard
    cbz w0,p4r1_knife_cap_no
    cmp x2,x22
    ccmp w3,w23,#0,eq
    b.ne p4r1_knife_cap_no
    dmb ishld
    add x8,x20,#0x14c
    ldp x9,x10,[x8]
    ldr x11,[x8,#16]
    ldp x12,x13,[sp,#0x40]
    ldr x14,[sp,#0x50]
    cmp x9,x12
    ccmp x10,x13,#0,eq
    ccmp x11,x14,#0,eq
    b.ne p4r1_knife_cap_no
    str x22,[x21,#8]
    str w23,[x21,#0x10]
    mov w8,#1
    str w8,[x21,#0x14]
    ldr d0,[sp,#0x20]
    ldr w8,[sp,#0x28]
    str d0,[x21,#0x18]
    str w8,[x21,#0x20]
    stur xzr,[x21,#0x24]
    str wzr,[x21,#0x2c]
    stlr x19,[x21]
    bl p4r1_knife_capture_guard
    cbz w0,p4r1_knife_cap_no
    cmp x2,x22
    ccmp w3,w23,#0,eq
    b.ne p4r1_knife_cap_no
    ldr s0,[sp,#0x68]
    mov w0,#1
    b p4r1_knife_cap_exit
p4r1_knife_cap_no:
    stlr xzr,[x21]
    mov w0,wzr
p4r1_knife_cap_exit:
    ldr x8,[sp,#0xa0]
    msr fpsr,x8
    ldp x23,x30,[sp,#0x90]
    ldp x21,x22,[sp,#0x80]
    ldp x19,x20,[sp,#0x70]
    add sp,sp,#0xc0
    ret
p4r1_knife_far: .word 0x47435000 // pose selection only, never a damage distance

// At the inherited SUB input producer, or at the first real knife FCV when
// input and player update order differ. x19=P x20=G.
p4r1_knife_capture_guard:
    adrp x8,0x113b000
    ldr x8,[x8,#0x398]
    cmp x8,x19
    b.ne p4r1_knife_guard_no
    adrp x8,0xb1a000
    ldr x8,[x8,#0xe08]
    cmp x8,x20
    b.ne p4r1_knife_guard_no
    cbz x19,p4r1_knife_guard_no
    cbz x20,p4r1_knife_guard_no
    mov w8,#0x503c
    ldrb w8,[x20,x8]
    cbnz w8,p4r1_knife_guard_no
    ldrb w8,[x20,#0x28]
    cmp w8,#3
    b.ne p4r1_knife_guard_no
    ldr w8,[x19,#0x544]
    tbnz w8,#1,p4r1_knife_guard_no
    ldr w8,[x20,#0x1a8]
    tbnz w8,#28,p4r1_knife_guard_no
    tbnz w8,#31,p4r1_knife_guard_no
    mov w8,#0x5090
    add x8,x20,x8
    ldp w9,w10,[x8]
    mov w11,#0x9060
    movk w11,#0x1414,lsl #16
    tst w9,w11
    b.ne p4r1_knife_guard_no
    mov w11,#0xa002
    movk w11,#0x1064,lsl #16
    tst w10,w11
    b.ne p4r1_knife_guard_no
    ldp w9,w10,[x8,#8]
    mov w11,#0x8000
    movk w11,#0x4000,lsl #16
    tst w9,w11
    b.ne p4r1_knife_guard_no
    tbnz w10,#11,p4r1_knife_guard_no
    adrp x8,0x1131000
    ldrb w8,[x8,#0x76c]
    cmp w8,#10
    b.ne p4r1_knife_guard_no
    ldr x8,[x19,#0x938]
    cbz x8,p4r1_knife_guard_no
    ldrsb w8,[x8,#0x4e]
    cmp w8,#0
    b.gt p4r1_knife_guard_no
    ldrh w8,[x19,#0x114]
    cmp w8,#0x300
    b.ls p4r1_knife_guard_button
    cmp w8,#0xb00
    b.ne p4r1_knife_guard_no
    ldrb w8,[x19,#0x116]
    cbnz w8,p4r1_knife_guard_no
    ldrb w8,[x19,#0x117]
    cmp w8,#0x64
    ccmp w8,#0,#4,ne
    b.ne p4r1_knife_guard_no
p4r1_knife_guard_button:
    str x30,[sp,#-16]!
    bl 0x338330
    ldr x30,[sp],#16
    cbz w0,p4r1_knife_guard_no
    mov w8,#0x5020
    ldr w2,[x20,x8]
    adrp x8,0xb2c000
    ldr w9,[x8,#0xc4c]
    orr x2,x2,x9,lsl #32
    ldr w3,[x8,#0x7e0]
    cbz w3,p4r1_knife_guard_no
    mov w0,#1
    ret
p4r1_knife_guard_no:
    mov w0,wzr
    ret

// camera_r5_classify already enforced original hard/soft UI, event/scene and
// A/17 checks. x1=P,x2=room. No FP or callee saved / x17 modification.
p4r1_knife_bound:
    adrp x8,0xb1a000
    ldr x8,[x8,#0xe08]
    cbz x8,p4r1_knife_bound_no
    mov w9,#0x503c
    ldrb w9,[x8,x9]
    cbnz w9,p4r1_knife_bound_no
    adrp x8,0xb2c000
    add x9,x8,#0xfc0
    ldar x10,[x9]
    cmp x10,x1
    b.ne p4r1_knife_bound_no
    ldp w10,w11,[x9,#8]
    cmp w10,w2
    ldr w12,[x8,#0xc4c]
    ccmp w11,w12,#0,eq
    b.ne p4r1_knife_bound_no
    ldr x10,[x1,#0x938]
    cbz x10,p4r1_knife_bound_no
    ldrsb w10,[x10,#0x4e]
    cmp w10,#0
    b.gt p4r1_knife_bound_no
    ldrh w10,[x1,#0x114]
    cmp w10,#0xb00
    b.ne p4r1_knife_bound_no
    ldrb w10,[x1,#0x116]
    ldrb w11,[x1,#0x117]
    cbnz w10,p4r1_knife_bound_active
    cmp w11,#3
    b.ls p4r1_knife_bound_yes
    cmp w11,#0x64
    b.eq p4r1_knife_bound_yes
    b p4r1_knife_bound_no
p4r1_knife_bound_active:
    ldr w12,[x9,#0x14]
    cmp w12,#2
    b.lo p4r1_knife_bound_no
    cmp w10,#1
    b.ne p4r1_knife_bound_swing
    cmp w11,#4
    b.ls p4r1_knife_bound_yes
    b p4r1_knife_bound_no
p4r1_knife_bound_swing:
    cmp w10,#3
    b.hi p4r1_knife_bound_no
    cmp w11,#1
    b.hi p4r1_knife_bound_no
p4r1_knife_bound_yes:
    mov w0,#1
    ret
p4r1_knife_bound_no:
    mov w0,wzr
    ret

// Entered from the ordinary-player branch after existing menu, event,
// room and camera gates. Hold the last free point across the knife edge.
p4r1_knife_press_class:
    tbz x8,#11,r7_press_other
    adrp x8,0xb1a000
    ldr x8,[x8,#0xe08]
    cbz x8,r7_press_other
    mov w9,#0x503c
    ldrb w9,[x8,x9]
    cbnz w9,r7_press_other
    adrp x8,0xb2c000
    ldr x9,[x8,#0xc40]
    cmp x9,x1
    b.ne r7_press_other
    ldr w9,[x8,#0xc48]
    cmp w9,w2
    b.ne r7_press_other
    ldr w9,[x8,#0xc50]
    tbz w9,#0,r7_press_other
    ldr w9,[x8,#0xc64]
    cmp w9,#3
    b.eq r7_press_other
    stp x1,x2,[sp,#-32]!
    str x30,[sp,#16]
    bl 0x338330
    ldr x30,[sp,#16]
    ldp x1,x2,[sp],#32
    cbz w0,r7_press_other
    b r7_press_soft

// Replaces only 31FF5C's BL to the native always-zero initializer.
p4r1_knife_init:
    sub sp,sp,#0x40
    stp x20,x21,[sp,#0x18]
    str x30,[sp,#0x28]
    adrp x20,0xb1a000
    ldr x20,[x20,#0xe08]
    cbz x20,p4r1_knife_init_no
    adrp x21,0xb2c000
    add x21,x21,#0xfc0
    bl p4r1_knife_capture_guard
    cbz w0,p4r1_knife_init_no
    ldar x8,[x21]
    cmp x8,x19
    b.ne p4r1_knife_init_recover
    ldr x8,[x21,#8]
    cmp x8,x2
    b.ne p4r1_knife_init_recover
    ldr w8,[x21,#0x14]
    cmp w8,#1
    b.ne p4r1_knife_init_recover
    ldr w8,[x21,#0x10]
    sub w8,w3,w8
    cmp w8,#4
    b.ls p4r1_knife_init_ready
p4r1_knife_init_recover:
    mov x0,x19
    mov x1,x20
    bl p4r1_knife_capture
    cbz w0,p4r1_knife_init_no
    str s0,[x19,#0xb4]
p4r1_knife_init_ready:
    ldr s0,[x21,#0x18]
    ldr s1,[x21,#0x20]
    ldr s2,[x19,#0xa4]
    ldr s3,[x19,#0xac]
    fsub s0,s0,s2
    fsub s1,s1,s3
    fmul s2,s0,s0
    fmadd s2,s1,s1,s2
    fsqrt s1,s2
    ldr s0,[x21,#0x1c]
    ldr s2,[x19,#0xa8]
    mov w8,#0x44a00000
    fmov s3,w8
    fadd s2,s2,s3
    fsub s0,s0,s2
    bl 0x654090
    // Actual 31 damage segments: the middle of the native sweep crosses
    // body heading at +.311 rad initially; the native FCV gain is ~.596.
    ldr s1,p4r1_knife_level
    fsub s0,s0,s1
    ldr s1,p4r1_knife_gain
    fdiv s0,s0,s1
    ldr s1,p4r1_knife_limit
    fmin s0,s0,s1
    fneg s1,s1
    fmax s0,s0,s1
    fcmp s0,#0.0
    fmov s1,#0.5
    fmul s1,s0,s1
    fcsel s0,s1,s0,gt            // native 31FF60 doubles a positive seed
    str s0,[sp]
    ldr x8,[x21,#8]
    str x8,[sp,#8]
    bl p4r1_knife_capture_guard
    cbz w0,p4r1_knife_init_no
    ldr x8,[sp,#8]
    cmp x8,x2
    b.ne p4r1_knife_init_no
    ldar x8,[x21]
    cmp x8,x19
    b.ne p4r1_knife_init_no
    mov w8,#2
    str w8,[x21,#0x14]
    ldr s0,[sp]
    b p4r1_knife_init_exit
p4r1_knife_init_no:
    fmov s0,wzr
p4r1_knife_init_exit:
    ldr x30,[sp,#0x28]
    ldp x20,x21,[sp,#0x18]
    add sp,sp,#0x40
    ret
p4r1_knife_level: .word 0x3e9f3b64 // .311
p4r1_knife_gain: .word 0x3f189375  // .596
p4r1_knife_limit: .word 0x3fc90fdb // native +/- pi/2 controller

// Read-only, reuses the existing native-guarded classification. A valid
// private knife ticket is required even when the earlier R6 knife gate passes.
p4r1_knife_identity:
    stp x17,x30,[sp,#-16]!
    adrp x8,0xb1a000
    ldr x1,[x8,#0xe08]
    cbz x1,p4r1_knife_id_no
    adrp x8,0x113b000
    ldr x2,[x8,#0x398]
    cbz x2,p4r1_knife_id_no
    ldrh w8,[x2,#0x114]
    cmp w8,#0xb00
    b.ne p4r1_knife_id_no
    adrp x8,0x1131000
    ldrb w8,[x8,#0x76c]
    cmp w8,#10
    b.ne p4r1_knife_id_no
    mov x0,xzr
    bl camera_r5_classify
    cmp w0,#2
    b.ne p4r1_knife_id_no
    bl p4r1_knife_bound
    cbz w0,p4r1_knife_id_no
    mov x0,x1
    adrp x8,0xb1a000
    ldr x1,[x8,#0xe08]
    ldp x17,x30,[sp],#16
    ret
p4r1_knife_id_no:
    mov x0,xzr
    ldp x17,x30,[sp],#16
    ret

// x0 is the original final CAMERA at 12078. Native clearance / Eye / FOV
// have all run before this wrapper. Only a verified knife writes Target.
p4r1_knife_view:
    adrp x8,0xb2c000
    add x8,x8,#0xfc0
    ldar x9,[x8]
    cbz x9,p4r1_knife_native_view
    sub sp,sp,#0xa0
    stp x19,x20,[sp,#0x40]
    stp x21,x22,[sp,#0x50]
    stp x23,x30,[sp,#0x60]
    stp d8,d9,[sp,#0x70]
    stp d10,d11,[sp,#0x80]
    str d12,[sp,#0x90]
    mrs x9,fpsr
    str x9,[sp,#0x98]
    mov x19,x0
    mov x20,x8
    bl p4r1_knife_identity
    cbz x0,p4r1_knife_view_not_held
    mov x21,x0
    mov x22,x1
    ldr x23,[x20,#8]
    ldur q0,[x19,#0xb0]
    ldur q1,[x19,#0xa4]
    fsub v0.4s,v0.4s,v1.4s
    mov v0.s[3],wzr
    str q0,[sp]
    bl r8_view_angles
    cbz w0,p4r1_knife_view_done
    fmov s8,s0
    fmov s9,s1
    fmov s10,s2
    str wzr,[sp,#0x38]
    ldrb w8,[x21,#0x116]
    cmp w8,#3
    b.eq p4r1_knife_lower
    ldr w8,[x20,#0x14]
    cmp w8,#4
    b.hs p4r1_knife_relative
    cmp w8,#3
    b.lo p4r1_knife_anchor
    bl right_camera_vector
    cbnz w0,p4r1_knife_handoff
    adrp x8,0xb2c000
    add x8,x8,#0x7b0
    ldp w8,w9,[x8]
    orr w8,w8,w9
    cbnz w8,p4r1_knife_handoff
    b p4r1_knife_anchor
p4r1_knife_lower:
    // Move3 switches the native table before the knife finishes sheathing.
    // If still aimed, the original picked world point is already on screen.
    // If the player was looking elsewhere, retain the last displayed point.
    // Collision and Eye stay native in both cases.
    ldr w8,[x20,#0x14]
    cmp w8,#5
    b.hs p4r1_knife_lower_input
    cmp w8,#4
    b.ne p4r1_knife_start_lower
    add x8,x22,#0x14c
    ldr q0,[x8]
    ldr d1,[x8,#16]
    str q0,[sp,#0x10]
    str d1,[sp,#0x20]
    ldur q1,[x8,#12]
    fsub v1.4s,v1.4s,v0.4s
    mov v1.s[3],wzr
    str q1,[sp]
    bl r8_view_angles
    cbz w0,p4r1_knife_anchor
    dmb ishld
    add x8,x22,#0x14c
    ldp x9,x10,[x8]
    ldr x11,[x8,#16]
    ldp x12,x13,[sp,#0x10]
    ldr x14,[sp,#0x20]
    cmp x9,x12
    ccmp x10,x13,#0,eq
    ccmp x11,x14,#0,eq
    b.ne p4r1_knife_anchor
    // The knife was already panned. Now keep the actual displayed direction,
    // even if native Chase moves Eye sharply as the sheath table changes.
    stp s0,s1,[x20,#0x24]
    mov w8,#6
    str w8,[x20,#0x14]
    b p4r1_knife_lower_input
p4r1_knife_start_lower:
    mov w8,#5
    str w8,[x20,#0x14]
p4r1_knife_lower_input:
    bl right_camera_vector
    cbz w0,p4r1_knife_lower_still
    adrp x8,0xb2c000
    ldr w8,[x8,#0x7e0]
    cbz w8,p4r1_knife_lower_still
    ldr w9,[x20,#0x10]
    cmp w8,w9
    b.eq p4r1_knife_lower_still
    str w8,[x20,#0x10]
    stp s0,s1,[sp,#0x30]
    ldr w8,[x20,#0x14]
    cmp w8,#6
    b.ne p4r1_knife_lower_previous
    ldp s0,s1,[x20,#0x24]
    b p4r1_knife_lower_turn
p4r1_knife_lower_previous:
    add x8,x22,#0x14c
    ldr q0,[x8]
    ldr d1,[x8,#16]
    str q0,[sp,#0x10]
    str d1,[sp,#0x20]
    ldur q1,[x8,#12]
    fsub v0.4s,v1.4s,v0.4s
    mov v0.s[3],wzr
    str q0,[sp]
    bl r8_view_angles
    cbz w0,p4r1_knife_anchor
    dmb ishld
    add x8,x22,#0x14c
    ldp x9,x10,[x8]
    ldr x11,[x8,#16]
    ldp x12,x13,[sp,#0x10]
    ldr x14,[sp,#0x20]
    cmp x9,x12
    ccmp x10,x13,#0,eq
    ccmp x11,x14,#0,eq
    b.ne p4r1_knife_anchor
p4r1_knife_lower_turn:
    ldr s2,[x22,#0xa4]
    fmov s3,#3.0
    fmin s2,s2,s3
    fmov s3,wzr
    fmax s2,s2,s3
    ldp s3,s4,[sp,#0x30]
    ldr s5,p4r1_knife_yaw_rate
    fmul s3,s3,s5
    fmadd s11,s3,s2,s0
    ldr s5,p4r1_knife_pitch_rate
    fmul s4,s4,s5
    fmadd s12,s4,s2,s1
    mov w8,#1
    str w8,[sp,#0x38]
    b p4r1_knife_build
p4r1_knife_lower_still:
    ldr w8,[x20,#0x14]
    cmp w8,#6
    b.ne p4r1_knife_anchor
    ldp s11,s12,[x20,#0x24]
    b p4r1_knife_build
p4r1_knife_anchor:
    ldur q0,[x20,#0x18]
    ldur q1,[x19,#0xa4]
    fsub v0.4s,v0.4s,v1.4s
    mov v0.s[3],wzr
    str q0,[sp]
    bl r8_view_angles
    cbz w0,p4r1_knife_view_done
    fmov s11,s0
    fmov s12,s1
    fsub s0,s11,s8
    bl crm_wrap
    str s0,[x20,#0x24]
    fsub s0,s12,s9
    str s0,[x20,#0x28]
    ldr w8,[x20,#0x14]
    cmp w8,#1
    b.eq p4r1_knife_build
    cmp w8,#5
    b.eq p4r1_knife_build
    mov w8,#3
    str w8,[x20,#0x14]
    b p4r1_knife_build
p4r1_knife_handoff:
    mov w8,#4
    str w8,[x20,#0x14]
p4r1_knife_relative:
    ldp s0,s1,[x20,#0x24]
    fadd s11,s8,s0
    fadd s12,s9,s1
p4r1_knife_build:
    ldr s0,p4r1_knife_opt_limit
    fneg s1,s0
    fmax s12,s12,s1
    fmin s12,s12,s0
    str s12,[sp,#0x2c]
    fmov s0,s12
    bl crm_cosf
    fmul s12,s0,s10
    fmov s0,s11
    bl crm_sinf
    fmul s0,s0,s12
    ldr s1,[x19,#0xa4]
    fadd s0,s0,s1
    str s0,[sp,#0x20]
    fmov s0,s11
    bl crm_cosf
    fmul s0,s0,s12
    ldr s1,[x19,#0xac]
    fadd s0,s0,s1
    str s0,[sp,#0x28]
    ldr s0,[sp,#0x2c]
    bl crm_sinf
    fmul s0,s0,s10
    ldr s1,[x19,#0xa8]
    fadd s0,s0,s1
    str s0,[sp,#0x24]
    bl p4r1_knife_current
    cbz w0,p4r1_knife_view_done
    ldr d0,[x19,#0xb0]
    ldr w8,[x19,#0xb8]
    str d0,[sp]
    str w8,[sp,#8]
    ldr d0,[sp,#0x20]
    ldr w8,[sp,#0x28]
    str d0,[x19,#0xb0]
    str w8,[x19,#0xb8]
    dmb ish
    bl p4r1_knife_current
    cbz w0,p4r1_knife_revert
    ldr w8,[sp,#0x38]
    cbz w8,p4r1_knife_view_done
    ldr s0,[sp,#0x2c]
    stp s11,s0,[x20,#0x24]
    mov w8,#6
    str w8,[x20,#0x14]
    b p4r1_knife_view_done
p4r1_knife_revert:
    ldr d0,[sp]
    ldr w8,[sp,#8]
    str d0,[x19,#0xb0]
    str w8,[x19,#0xb8]
    b p4r1_knife_view_done
p4r1_knife_view_not_held:
    // Input may precede the actual 31FA30 producer. Its one-frame pending
    // ticket is needed by the imminent native knife entry, not by rendering.
    ldr w8,[x20,#0x14]
    cmp w8,#1
    b.ne p4r1_knife_clear_view
    adrp x8,0x124e000
    ldr x8,[x8,#0xc50]
    tbz x8,#11,p4r1_knife_clear_view
    adrp x8,0xb2c000
    ldr w8,[x8,#0x7e0]
    ldr w9,[x20,#0x10]
    sub w8,w8,w9
    cmp w8,#4
    b.ls p4r1_knife_view_done
p4r1_knife_clear_view:
    stlr xzr,[x20]
p4r1_knife_view_done:
    ldr x8,[sp,#0x98]
    msr fpsr,x8
    ldr d12,[sp,#0x90]
    ldp d10,d11,[sp,#0x80]
    ldp d8,d9,[sp,#0x70]
    ldp x23,x30,[sp,#0x60]
    mov x0,x19
    ldp x21,x22,[sp,#0x50]
    ldp x19,x20,[sp,#0x40]
    add sp,sp,#0xa0
p4r1_knife_native_view:
    b 0x19f60
p4r1_knife_current:
    str x30,[sp,#-16]!
    bl p4r1_knife_identity
    cmp x0,x21
    ccmp x1,x22,#0,eq
    ldr x8,[x20,#8]
    ccmp x8,x23,#0,eq
    cset w0,eq
    ldr x30,[sp],#16
    ret
p4r1_knife_opt_limit: .word 0x3fc66666
p4r1_knife_yaw_rate: .word 0xbd75c28f
p4r1_knife_pitch_rate: .word 0x3ca3d70a
