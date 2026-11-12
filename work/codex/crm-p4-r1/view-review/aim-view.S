// 12078 originally calls 19F60 with the final CAMERA at x0. The game has
// already solved the shoulder, wall and head-clearance Eye and filtered FOV.
// Change only the display Target before the native view matrix is built.
// Native filter history, camera controller, laser and player are untouched.
r8_make_aim_view:
    adrp x8,0x124e000
    ldr x8,[x8,#0xc50]
    tbnz x8,#4,r8_view_start
    adrp x8,0xb2c000
    add x8,x8,#0xf10
    str xzr,[x8]
    b 0x19f60
r8_view_start:
    sub sp,sp,#0xa0
    stp x19,x20,[sp,#0x30]
    stp x21,x22,[sp,#0x40]
    stp x23,x24,[sp,#0x50]
    stp x25,x30,[sp,#0x60]
    stp d8,d9,[sp,#0x70]
    stp d10,d11,[sp,#0x80]
    str d12,[sp,#0x90]
    mrs x8,fpsr
    str x8,[sp,#0x98]
    mov x19,x0
    adrp x20,0xb2c000
    add x20,x20,#0xf10
    adrp x21,0xb2c000
    add x21,x21,#0xd20
    bl r8_view_identity
    cbz x0,r8_view_clear
    mov x22,x0                // player
    mov x23,x1                // game owner
    mov x24,x2                // current gun
    mov x25,x5                // gun controller
    stp w3,w4,[sp,#0x18]       // room and generation
    ldar x8,[x21]
    cbz x8,r8_view_cached
    cmp x8,x22
    b.ne r8_view_clear
    ldr x8,[x21,#8]
    cmp x8,x24
    b.ne r8_view_clear
    ldr x8,[x21,#0x10]
    ldr x9,[sp,#0x18]
    cmp x8,x9
    b.ne r8_view_clear
    ldr w8,[x21,#0x18]
    sub w12,w8,#1
    cmp w12,#3
    b.hi r8_view_clear
    ldr w10,[x21,#0x1c]
    cbz w10,r8_view_clear
    ldr x8,[x20]
    cmp x8,x22
    b.ne r8_view_new
    ldr w8,[x20,#0x18]
    cmp w8,w10
    b.ne r8_view_new
    ldr x8,[x20,#8]
    cmp x8,x24
    b.ne r8_view_clear
    ldr x8,[x20,#0x10]
    cmp x8,x9
    b.ne r8_view_clear
    b r8_view_measure
r8_view_new:
    // Publish our camera-only session after taking a coherent copy of the
    // input producer's target. A repeated press gets its own epoch.
    ldr q0,[x21,#0x20]
    dmb ishld
    ldar x8,[x21]
    cmp x8,x22
    b.ne r8_view_clear
    ldr w8,[x21,#0x1c]
    cmp w8,w10
    b.ne r8_view_clear
    str q0,[x20,#0x20]
    ldur q0,[x22,#0xa4]
    str q0,[x20,#0x30]
    str x24,[x20,#8]
    str x9,[x20,#0x10]
    str w10,[x20,#0x18]
    mov w8,#1
    str w8,[x20,#0x1c]       // first anchored frame; no previous bias yet
    str wzr,[x20,#0x4c]
    str wzr,[x20,#0x3c]
    str wzr,[x20,#0x40]
    stlr x22,[x20]
    b r8_view_measure
r8_view_cached:
    // Native aiming continues after the brief gun-entry correction has
    // faded. An invalid/new press must not inherit an old display correction.
    ldr x8,[x20]
    cmp x8,x22
    b.ne r8_view_clear
    ldr x8,[x20,#8]
    cmp x8,x24
    b.ne r8_view_clear
    ldr x8,[x20,#0x10]
    ldr x9,[sp,#0x18]
    cmp x8,x9
    b.ne r8_view_clear
    ldr w8,[x20,#0x18]
    ldr w9,[x21,#0x1c]
    cmp w8,w9
    b.ne r8_view_clear
r8_view_measure:
    // Keep the original length of its display ray. Both native angles
    // continue to come from this frame's real shoulder camera.
    ldur q0,[x19,#0xb0]
    ldur q1,[x19,#0xa4]
    fsub v0.4s,v0.4s,v1.4s
    mov v0.s[3],wzr
    str q0,[sp]
    bl r8_view_angles
    cbz w0,r8_view_clear
    fmov s8,s0               // native yaw
    fmov s9,s1               // native pitch
    fmov s10,s2              // original ray length
    bl p4r1_early_view_sync
    cmp w0,#1
    b.eq r8_view_anchor
    cmp w0,#2
    b.eq r8_view_handoff
    ldr w8,[x20,#0x1c]
    cmp w8,#3
    b.eq r8_view_relative
    cmp w8,#1
    b.eq r8_view_anchor
    // The native raising animation changes P+524 on its own. The gun can
    // also turn the body once while aligning its muzzle. Neither is manual
    // camera input. Let the verified aim input or native fire/reload take
    // ownership; keep this short acquisition independent of their movement.
    ldr w9,[x21,#0x4c]
    cbnz w9,r8_view_handoff
    bl right_camera_vector     // same mapped physical pair/dead zone as free look
    cbnz w0,r8_view_handoff
    adrp x9,0xb2c000
    add x9,x9,#0x740
    ldr w10,[x9,#0x54]        // native gyro consumers ignore an inactive sensor
    cbz w10,r9_view_check_fire
    ldp w10,w11,[x9,#0x40]    // current filtered gyro output
    and w10,w10,#0x7fffffff
    and w11,w11,#0x7fffffff
    // A fresh SDK output is already deadzoned; small real movements count.
    mov w12,#0x503c
    ldrb w12,[x23,x12]
    cbnz w12,p4r1_view_other_character
    ldr x12,[x9,#0x58]
    cbz x12,r9_view_check_fire
    orr w13,w10,w11
    cbz w13,r9_view_check_fire
    mov w12,#0x7f800000
    cmp w10,w12
    b.hs r9_view_check_fire
    cmp w11,w12
    b.lo r8_view_handoff
    b r9_view_check_fire
p4r1_view_other_character:
    mov w12,#0x3b800000          // preserve the previous character's input gate
    cmp w10,w12
    b.hi r8_view_handoff
    cmp w11,w12
    b.hi r8_view_handoff
r9_view_check_fire:
    ldrb w10,[x22,#0x116]
    cmp w10,#1
    b.hi r8_view_handoff
    ldr w8,[x21,#0x18]
    cmp w8,#4
    b.eq r8_view_settling
    cbnz w8,r8_view_anchor
r8_view_settling:
    // The original shoulder filter still settles briefly after gun init.
    // On timeout leave a constant angular offset, including for a stationary
    // aim, so later native camera and weapon behavior remain fully live.
    ldr s0,[x23,#0xa4]
    fmov s1,#3.0
    fmin s0,s0,s1
    fmov s1,wzr
    fmax s0,s0,s1
    ldr s1,[x20,#0x4c]
    fadd s0,s0,s1
    str s0,[x20,#0x4c]
    fmov s1,#16.0
    fcmp s0,s1
    b.hs r8_view_handoff
r8_view_anchor:
    // Translate the first sight point by ordinary player displacement so an
    // aiming strafe cannot pin the camera to the old place in the room.
    ldr q0,[x20,#0x20]
    ldur q1,[x22,#0xa4]
    ldr q2,[x20,#0x30]
    ldur q3,[x19,#0xa4]
    fsub v1.4s,v1.4s,v2.4s
    fadd v0.4s,v0.4s,v1.4s
    fsub v0.4s,v0.4s,v3.4s
    mov v0.s[3],wzr
    str q0,[sp]
    bl r8_view_angles
    cbz w0,r8_view_clear
    fmov s11,s0              // desired optical yaw/pitch from collision-safe Eye
    fmov s12,s1
    fsub s0,s11,s8
    bl crm_wrap
    str s0,[x20,#0x44]
    fsub s0,s12,s9
    str s0,[x20,#0x48]
    mov w8,#2
    str w8,[x20,#0x1c]
    b r8_view_compose
r8_view_handoff:
    mov w8,#3
    str w8,[x20,#0x1c]
r8_view_relative:
    ldr s0,[x20,#0x44]
    fadd s11,s8,s0
    ldr s0,[x20,#0x48]
    fadd s12,s9,s0
r8_view_compose:
    ldr s0,r8_view_pitch_limit
    fneg s1,s0
    fmax s12,s12,s1
    fmin s12,s12,s0
    str s12,[sp,#0x2c]
    fmov s0,s12
    bl crm_cosf
    fmul s12,s10,s0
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
    // A commit or change of player/gun while doing trigonometry must keep
    // this invocation's original point. Neither the native Eye nor its
    // history have been touched.
    bl r8_view_still_current
    cbz w0,r8_view_clear
    ldr d0,[x19,#0xb0]
    ldr w8,[x19,#0xb8]
    str d0,[sp]
    str w8,[sp,#8]
    ldr d0,[sp,#0x20]
    ldr w8,[sp,#0x28]
    str d0,[x19,#0xb0]
    str w8,[x19,#0xb8]
    dmb ish
    bl r8_view_still_current
    cbnz w0,r8_view_done
    ldr d0,[sp]
    ldr w8,[sp,#8]
    str d0,[x19,#0xb0]
    str w8,[x19,#0xb8]
r8_view_clear:
    str xzr,[x20]
r8_view_done:
    ldr x8,[sp,#0x98]
    msr fpsr,x8
    mov x0,x19
    ldp x19,x20,[sp,#0x30]
    ldp x21,x22,[sp,#0x40]
    ldp x23,x24,[sp,#0x50]
    ldp x25,x30,[sp,#0x60]
    ldp d8,d9,[sp,#0x70]
    ldp d10,d11,[sp,#0x80]
    ldr d12,[sp,#0x90]
    add sp,sp,#0xa0
    b 0x19f60
r8_view_pitch_limit: .word 0x3fc66666    // 1.55 rad; keep a usable view basis

r8_view_still_current:
    stp x16,x30,[sp,#-16]!
    bl r8_view_identity
    cmp x0,x22
    ccmp x1,x23,#0,eq
    ccmp x2,x24,#0,eq
    b.ne r8_view_stale
    ldp w8,w9,[sp,#0x28]
    cmp w3,w8
    ccmp w4,w9,#0,eq
    b.ne r8_view_stale
    ldar x8,[x20]
    cmp x8,x22
    b.ne r8_view_stale
    ldr w8,[x20,#0x18]
    ldr w9,[x21,#0x1c]
    cmp w8,w9
    cset w0,eq
    b r8_view_current_done
r8_view_stale:
    mov w0,wzr
r8_view_current_done:
    ldp x16,x30,[sp],#16
    ret

// Input at caller SP: delta XYZ. Return w0 valid, s0 yaw, s1 pitch, s2 length.
r8_view_angles:
    sub sp,sp,#0x20
    str x30,[sp,#0x18]
    ldp s0,s2,[sp,#0x20]
    ldr s1,[sp,#0x28]
    fmul s3,s0,s0
    fmadd s3,s1,s1,s3
    fsqrt s3,s3
    fmul s4,s2,s2
    fmadd s4,s3,s3,s4
    fmov w8,s4
    ubfx w9,w8,#23,#8
    cmp w9,#255
    b.eq r8_angles_bad
    fmov s5,#1.0
    fcmp s4,s5
    b.lo r8_angles_bad
    fsqrt s4,s4
    stp s2,s3,[sp]
    str s4,[sp,#8]
    bl crm_atan2f
    str s0,[sp,#12]
    ldp s0,s1,[sp]
    bl crm_atan2f
    fmov s1,s0
    ldr s0,[sp,#12]
    ldr s2,[sp,#8]
    mov w0,#1
    b r8_angles_done
r8_angles_bad:
    mov w0,wzr
r8_angles_done:
    ldr x30,[sp,#0x18]
    add sp,sp,#0x20
    ret

// Verify the current original camera owner, held aim, bound gun, scene state
// and the R7 classifier. Return P, G, gun, room, generation and gun control.
r8_view_identity:
    stp x17,x30,[sp,#-32]!
    adrp x8,0x124e000
    ldr x8,[x8,#0xc50]
    tbz x8,#4,r8_identity_no
    adrp x8,0xb1a000
    ldr x1,[x8,#0xe08]
    cbz x1,r8_identity_no
    str x1,[sp,#16]
    adrp x8,0x113b000
    ldr x2,[x8,#0x398]
    cbz x2,r8_identity_no
    ldrh w8,[x2,#0x114]
    cmp w8,#0x600
    b.ne r8_identity_no
    mov x0,xzr
    bl camera_r5_classify
    cmp w0,#2
    b.ne r8_identity_no
    mov w3,w2
    mov x0,x1
    ldr x1,[sp,#16]
    ldr x5,[x0,#0x938]
    cbz x5,r8_identity_no
    ldr x2,[x5,#0x38]
    cbz x2,r8_identity_no
    ldr x8,[x2,#0x3f8]
    cmp x8,x0
    b.ne r8_identity_no
    ldr x8,[x0,#0x668]
    cbz x8,r8_identity_room
    adrp x8,0xb25000
    ldr x8,[x8,#0xda0]
    cbz x8,r8_identity_no
    ldr x8,[x8]
    cbz x8,r8_identity_no
    ldrb w8,[x8,#3]
    tbnz w8,#5,r8_identity_no
r8_identity_room:
    adrp x8,0xb2c000
    ldr w4,[x8,#0xc4c]
    ldp x17,x30,[sp],#32
    ret
r8_identity_no:
    mov x0,xzr
    ldp x17,x30,[sp],#32
    ret

// Read the world point the gun has actually steered during its raising FCV.
// The gun owns the sample, its angle accumulation and its native handoff.
// Here repeated renders only compose an absolute point, never add an angle.
// x20=view state,x21=gun session,x22=P,x24=bound gun. Return 0 normal,
// 1 compose the latest held point, 2 hand control to the native relative view.
p4r1_early_view_sync:
    mov w8,#0x503c
    ldrb w8,[x23,x8]
    cbnz w8,p4r1_early_no
    ldr w8,[x20,#0x40]
    cmp w8,#2
    b.ne p4r1_early_check
    adrp x9,0xb2c000
    ldr w9,[x9,#0x7e0]
    ldr w10,[x20,#0x3c]
    cmp w9,w10
    b.eq p4r1_early_keep_final
    mov w0,#2
    ret
p4r1_early_keep_final:
    mov w0,#1
    ret
p4r1_early_check:
    adrp x9,0xb2c000
    add x9,x9,#0xf70
    ldar w10,[x9]
    cbz w10,p4r1_early_no
    str x30,[sp,#-16]!
    bl right_camera_vector
    ldr x30,[sp],#16
    cbnz w0,p4r1_early_no
    adrp x9,0xb2c000
    add x9,x9,#0xf70
    ldar w12,[x9]
    cbz w12,p4r1_early_no
    ldr w8,[x20,#0x18]
    cmp w8,w12
    b.ne p4r1_early_no
    ldr w8,[x21,#0x1c]
    cmp w8,w12
    b.ne p4r1_early_no
    ldar x8,[x21]
    cmp x8,x22
    b.ne p4r1_early_no
    ldr x8,[x21,#8]
    cmp x8,x24
    b.ne p4r1_early_no
    ldr x8,[x21,#0x10]
    ldr x10,[x20,#0x10]
    cmp x8,x10
    b.ne p4r1_early_no
    ldr w13,[x9,#4]
    cbz w13,p4r1_early_no
    ldr x14,[x9,#8]
    cbz x14,p4r1_early_no
    ldr x15,[x9,#0x18]
    tbz w15,#0,p4r1_early_no
    ldr x16,[x9,#0x20]
    ldr w17,[x9,#0x28]
    fmov d0,x16
    mov v0.s[2],w17
    mov v0.s[3],wzr
    fabs v1.4s,v0.4s
    faddp v1.4s,v1.4s,v1.4s
    faddp s1,v1.2s
    fmov w8,s1
    ubfx w8,w8,#23,#8
    cmp w8,#255
    b.eq p4r1_early_no
    dmb ishld
    ldar w8,[x9]
    cmp w8,w12
    ldr w8,[x9,#4]
    ccmp w8,w13,#0,eq
    ldr x8,[x9,#8]
    ccmp x8,x14,#0,eq
    ldr x8,[x9,#0x18]
    ccmp x8,x15,#0,eq
    ldr x8,[x9,#0x20]
    ccmp x8,x16,#0,eq
    ldr w8,[x9,#0x28]
    ccmp w8,w17,#0,eq
    b.ne p4r1_early_no
    str x16,[x20,#0x20]
    str w17,[x20,#0x28]
    mov w8,#1
    tbz x15,#32,p4r1_early_set
    adrp x10,0xb2c000
    ldr w10,[x10,#0x7e0]
    str w10,[x20,#0x3c]
    mov w8,#2
p4r1_early_set:
    str w8,[x20,#0x40]
    mov w0,#1
    ret
p4r1_early_no:
    mov w0,wzr
    ret
