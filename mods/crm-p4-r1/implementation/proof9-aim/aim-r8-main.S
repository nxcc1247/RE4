// R8 gun entry. Private state is main+B2CD20..CDE0 (max 192 bytes).
// +00 owner, +08 gun, +10 room, +14 reset generation, +18 phase
// +20 selected world target, +2C hit kind, +30 unit original view direction,
// +3C native control seed, +40 age, +44 fade remaining, +48 epoch, +4C manual.
// +50 chest part (published only with a valid rotation), +58 quaternion (xyzw),
// +70 3x4 rotation rows. No projectile, laser, original local bone or HUD write.
r8_aim_capture:
    sub sp,sp,#0xc0
    stp x19,x20,[sp,#0x70]
    stp x21,x22,[sp,#0x80]
    stp x23,x24,[sp,#0x90]
    stp x29,x30,[sp,#0xa0]
    mrs x8,fpsr
    str x8,[sp,#0xb8]
    mov x19,x0
    mov x20,x1
    adrp x21,0xb2c000
    add x21,x21,#0xd20
    stlr xzr,[x21]
    str xzr,[x21,#0x50]
    str wzr,[x21,#0x18]
    str wzr,[x21,#0x1c] // a failed repeat press cannot inherit the prior ticket
    adrp x8,0xb2c000
    add x8,x8,#0xf60
    stlr wzr,[x8]
    add x8,x8,#0x10
    stlr wzr,[x8]
    adrp x8,0x124e000
    ldr x8,[x8,#0xc50]
    tbz x8,#4,r8_capture_done
    cbz x19,r8_capture_done
    cbz x20,r8_capture_done
    ldr x8,[x19,#0x938]
    cbz x8,r8_capture_done
    ldr x22,[x8,#0x38]
    cbz x22,r8_capture_done
    ldr x8,[x22,#0x3f8]
    cmp x8,x19
    b.ne r8_capture_done
    ldrb w8,[x19,#0x11a]
    cmp w8,#10
    b.ls r8_capture_done
    adrp x8,0x1265000
    ldr x8,[x8,#0xa28]
    adrp x9,0x31c000
    add x9,x9,#0xc60
    cmp x8,x9
    b.eq r8_capture_registered
    adrp x9,0x335000
    add x9,x9,#0x1a0
    cmp x8,x9
    b.eq r8_capture_registered
    adrp x9,0x327000
    add x9,x9,#0xf0
    cmp x8,x9
    b.ne r8_capture_done
r8_capture_registered:
    adrp x8,0xb25000
    ldr x9,[x8,#0xda0]
    cbz x9,r8_capture_done
    ldr x9,[x9]
    cbz x9,r8_capture_done
    ldrb w9,[x9,#3]
    tbz w9,#5,r8_capture_assist_ok
    ldr x9,[x19,#0x668]
    cbnz x9,r8_capture_done
r8_capture_assist_ok:
    ldr x9,[x8,#0xe00]
    cbz x9,r8_capture_done
    mov w8,#0x5020
    ldr w23,[x20,x8]
    adrp x9,0xb2c000
    ldr w24,[x9,#0xc4c]
    orr x24,x23,x24,lsl #32
    ldr w8,[x9,#0x7e0]
    cbz w8,r8_capture_done
    str w8,[sp,#0x68]
    add x8,x20,#0x14c
    ldp x9,x10,[x8]
    ldr x11,[x8,#16]
    dmb ishld
    ldp x12,x13,[x8]
    ldr x14,[x8,#16]
    cmp x9,x12
    ccmp x10,x13,#0,eq
    ccmp x11,x14,#0,eq
    b.ne r8_capture_done
    stp x9,x10,[sp,#0x50]
    str x11,[sp,#0x60]
    ldr q0,[sp,#0x50]
    ldur q1,[sp,#0x5c]
    mov v0.s[3],wzr
    mov v1.s[3],wzr
    fsub v1.4s,v1.4s,v0.4s
    fmul v2.4s,v1.4s,v1.4s
    faddp v2.4s,v2.4s,v2.4s
    faddp s2,v2.2s
    fmov w8,s2
    ubfx w8,w8,#23,#8
    cmp w8,#255
    b.eq r8_capture_done
    fmov s3,#1.0
    fcmp s2,s3
    b.lo r8_capture_done
    fsqrt s2,s2
    dup v2.4s,v2.s[0]
    fdiv v1.4s,v1.4s,v2.4s
    str q1,[sp,#0x30]
    str q0,[sp]
    ldr s2,r8_beam_length
    fmla v0.4s,v1.4s,v2.s[0]
    str q0,[sp,#0x10]
    str q0,[sp,#0x20]
    mov x0,sp
    add x1,sp,#0x10
    mov w2,wzr
    mov w8,#0x5034
    ldrb w3,[x20,x8]
    add x4,sp,#0x40
    add x5,sp,#0x48
    str xzr,[x4]
    str wzr,[x5]
    bl 0x1d1980
    mov w23,w0
    sub w8,w0,#1
    cmp w8,#2
    b.hi r8_capture_far
    ldr q0,[sp,#0x10]
    ldr q1,[x19,#0xa4]
    mov v0.s[3],wzr
    mov v1.s[3],wzr
    ldr s2,r8_torso_height
    mov s3,v1.s[1]
    fadd s3,s3,s2
    mov v1.s[1],v3.s[0]
    fsub v2.4s,v0.4s,v1.4s
    ldr q3,[sp,#0x30]
    fmul v4.4s,v2.4s,v3.4s
    faddp v4.4s,v4.4s,v4.4s
    faddp s4,v4.2s
    ldr s5,r8_min_forward
    fcmp s4,s5
    b.pl r8_capture_target
    b r8_capture_done // contact is behind the body; preserve the native blocked-raise response
r8_capture_far:
    mov w23,wzr
    ldr q0,[sp,#0x20]
r8_capture_target:
    // A real gun cannot point beyond its upward/downward pose range.
    // Clamp target elevation relative to the character, retaining azimuth.
    ldr s1,[x19,#0xa4]
    ldr s2,[x19,#0xa8]
    ldr s3,[x19,#0xac]
    ldr s4,r8_torso_height
    fadd s2,s2,s4
    mov s5,v0.s[2]
    fsub s1,s0,s1
    fsub s5,s5,s3
    fmul s3,s1,s1
    fmadd s3,s5,s5,s3
    fcmp s3,#0.0
    b.le r8_capture_done
    fsqrt s3,s3
    mov s4,v0.s[1]
    fsub s4,s4,s2
    ldr s5,r8_lower_tan
    ldr s6,r8_upper_tan
    fmul s5,s3,s5
    fmul s6,s3,s6
    fmax s4,s4,s5
    fmin s4,s4,s6
    fadd s2,s2,s4
    mov v0.s[1],v2.s[0]
    // w0 is used as a check result, so preserve the target vector first.
    str q0,[sp,#0x10]
    bl r8_capture_valid
    cbz w0,r8_capture_done
    ldr q0,[sp,#0x10]
    str q0,[x21,#0x20]
    str w23,[x21,#0x2c]
    ldr q0,[sp,#0x30]
    str q0,[x21,#0x30]
    fmov s0,s4
    fmov s1,s3
    bl 0x654090
    ldr s1,r8_control_gain
    fmul s0,s0,s1
    ldr s1,r8_control_limit
    fneg s2,s1
    fmax s0,s0,s2
    fmin s0,s0,s1
    str s0,[x21,#0x3c]
    bl r8_capture_valid
    cbz w0,r8_capture_done
    str x22,[x21,#8]
    str x24,[x21,#0x10] // the ORIGINAL packed room and reset generation
    str xzr,[x21,#0x40]
    ldur x9,[x19,#0xa4]
    ldr w10,[x19,#0xac]
    stur x9,[x21,#0xa0] // player origin for an aiming strafe
    str w10,[x21,#0xa8]
    ldr w9,[x19,#0xb4]
    str w9,[x21,#0x68]
    ldr w8,[sp,#0x68]
    str w8,[x21,#0x1c]
    str w8,[x21,#0x48]
    str wzr,[x21,#0x4c]
    str wzr,[x21,#0xb0]
    str wzr,[x21,#0xac]
    str wzr,[x21,#0x6c]
    mov w8,#1
    str w8,[x21,#0x18]
    stlr x19,[x21]
    bl r8_capture_valid
    cbz w0,p4r1_capture_raced
    mov x0,x21
    mov x1,x19
    mov x2,x20
    add x3,sp,#0x50
    bl p4r1_entry_state
    b r8_capture_done
p4r1_capture_raced:
    stlr xzr,[x21]
    str wzr,[x21,#0x1c]
    str wzr,[x21,#0x18]
r8_capture_done:
    ldr x8,[sp,#0xb8]
    msr fpsr,x8
    ldp x29,x30,[sp,#0xa0]
    ldp x23,x24,[sp,#0x90]
    ldp x21,x22,[sp,#0x80]
    ldp x19,x20,[sp,#0x70]
    add sp,sp,#0xc0
    ret
// Verify the original 24 rendered bytes, owner/weapon, room/generation and
// input epoch before and after release-publishing the private state.
r8_capture_valid:
    dmb ishld
    add x8,x20,#0x14c
    ldp x9,x10,[x8]
    ldr x11,[x8,#16]
    ldp x12,x13,[sp,#0x50]
    ldr x14,[sp,#0x60]
    cmp x9,x12
    ccmp x10,x13,#0,eq
    ccmp x11,x14,#0,eq
    b.ne r8_capture_invalid
    adrp x8,0x113b000
    ldr x8,[x8,#0x398]
    cmp x8,x19
    b.ne r8_capture_invalid
    adrp x8,0xb1a000
    ldr x8,[x8,#0xe08]
    cmp x8,x20
    b.ne r8_capture_invalid
    ldr x8,[x19,#0x938]
    cbz x8,r8_capture_invalid
    ldr x8,[x8,#0x38]
    cmp x8,x22
    b.ne r8_capture_invalid
    ldr x8,[x22,#0x3f8]
    cmp x8,x19
    b.ne r8_capture_invalid
    adrp x8,0x124e000
    ldr x8,[x8,#0xc50]
    tbz x8,#4,r8_capture_invalid
    mov w8,#0x5020
    ldr w8,[x20,x8]
    adrp x9,0xb2c000
    ldr w10,[x9,#0xc4c]
    orr x8,x8,x10,lsl #32
    cmp x8,x24
    b.ne r8_capture_invalid
    ldr w8,[x9,#0x7e0]
    ldr w10,[sp,#0x68]
    cmp w8,w10
    b.ne r8_capture_invalid
    mov w0,#1
    ret
r8_capture_invalid:
    mov w0,wzr
    ret
r8_beam_length: .word 0x47435000
r8_torso_height: .word 0x44b54000 // 1450
r8_min_forward: .word 0x41800000 // near-front 16, genuine muzzle reach is solved from its actual marker
r8_lower_tan: .word 0xbfa14cdc // tan(-.9)
r8_upper_tan: .word 0x3fc75923 // tan(1.0)
r8_control_gain: .word 0x3fab851f // inverse neutral pose gain, 1.34
r8_control_limit: .word 0x3fc90fdb // original normalized +/-1 maps to +/-pi/2
r8_norm_scale: .word 0x3f22f983 // original 2/pi


// x0=gun capture. Return v2=published optical target while the legitimate
// early interval is active. Feed the same real point to the warm and first
// gun pose; subsequent native FCV motion/aim uses its relative calibration.
p4r1_target_read:
    ldr q2,[x0,#0x20]
    adrp x8,0xb2c000
    add x8,x8,#0xf70
    ldar w9,[x8]
    cbz w9,p4r1_target_return
    ldr w10,[x0,#0x1c]
    cmp w9,w10
    b.ne p4r1_target_return
    ldr w10,[x8,#0x18]
    tbz w10,#0,p4r1_target_return
    ldr w10,[x8,#4]
    ldr q2,[x8,#0x20]
    dmb ishld
    ldar w11,[x8]
    cmp w11,w9
    b.ne p4r1_target_fallback
    ldr w11,[x8,#4]
    cmp w11,w10
    b.eq p4r1_target_return
p4r1_target_fallback:
    ldr q2,[x0,#0x20]
p4r1_target_return:
    ret
p4r1_finish_calibration:
    adrp x8,0xb2c000
    add x8,x8,#0xf70
    ldar w9,[x8]
    cbz w9,p4r1_first_return
    ldr w10,[x0,#0x1c]
    cmp w9,w10
    b.ne p4r1_first_return
    ldr w10,[x8,#0x18]
    tbz w10,#0,p4r1_first_return
    mov w10,#1
    add x8,x8,#0x1c
    stlr w10,[x8]
p4r1_first_return:
    ret

// x0=R9 gun state, x1=P, x2=G. Before its original ready input consumer
// runs, deliver each genuine nonzero SDK sample exactly once. In the first
// ready-dispatch frame, only compute the shared world point: 33DF80 itself
// consumes the current sample into the live native controller at that point.
p4r1_gyro_collect:
    ldr w8,[x0,#0x18]
    sub w8,w8,#1
    cmp w8,#2
    b.hi p4r1_collect_empty
    adrp x8,0xb2c000
    add x8,x8,#0xf70
    ldar w9,[x8]
    cbz w9,p4r1_collect_empty
    ldr w10,[x0,#0x1c]
    cmp w10,w9
    b.ne p4r1_collect_empty
    adrp x10,0xb2c000
    ldr w11,[x10,#0x794]
    cbz w11,p4r1_collect_empty
    ldr w11,[x10,#0x7e0]
    cbz w11,p4r1_collect_empty
    ldr w12,[x8,#4]
    cmp w11,w12
    b.eq p4r1_collect_empty
    ldr x12,[x10,#0x798]
    cbz x12,p4r1_collect_empty
    ldr w13,[x10,#0xcc0] // one actual Npad poll, across all SUB invocations
    cbz w13,p4r1_collect_empty
    ldr w14,[x8,#0x2c]
    cmp w13,w14
    b.eq p4r1_collect_empty
    mov w17,w13
    ldr x13,[x10,#0x780]
    mov w14,w13
    lsr x15,x13,#32
    and w14,w14,#0x7fffffff
    and w15,w15,#0x7fffffff
    orr w16,w15,w14
    cbz w16,p4r1_collect_empty
    mov w16,#0x41800000 // absolute maximum admitted by the original consumer
    cmp w14,w16
    ccmp w15,w16,#2,ls
    b.hi p4r1_collect_empty
    sub sp,sp,#0xc0
    stp x19,x20,[sp,#0x70]
    stp x21,x22,[sp,#0x80]
    stp x23,x24,[sp,#0x90]
    stp x25,x30,[sp,#0xa0]
    mrs x14,fpsr
    str x14,[sp,#0xb0]
    mov x19,x0
    mov x20,x1
    mov x21,x2
    mov x22,x8
    mov w23,w9               // original owner ticket
    mov w24,w11              // original native input epoch
    mov x25,x12              // SDK sample
    str w17,[sp,#0x5c]       // sensor serials can overlap across styles/devices
    str x13,[sp,#0x40]       // published yaw, normalized pitch
    ldr w8,[x19,#0x18]
    str w8,[sp,#0x58]
    ldr s0,[x20,#0x524]
    cmp w8,#1
    b.ne p4r1_have_native_yaw
    ldr s1,[x22,#0x10]
    fadd s0,s0,s1
p4r1_have_native_yaw:
    ldr s1,[sp,#0x40]
    fadd s1,s0,s1
    ldr s2,p4r1_yaw_limit
    fneg s3,s2
    fmax s1,s1,s3
    fmin s1,s1,s2
    fsub s1,s1,s0
    str s1,[sp,#0x40]
    cmp w8,#1
    b.ne p4r1_have_ready_pitch
    ldr s0,[x19,#0x3c]
    ldr s1,r8_norm_scale
    fmul s0,s0,s1
    ldr s1,[x22,#0x3c]
    fadd s0,s0,s1
    b p4r1_pitch_limit
p4r1_have_ready_pitch:
    adrp x9,0xb27000
    ldr x9,[x9,#0xd00]
    ldr s0,[x9,#4]
p4r1_pitch_limit:
    ldr s1,[sp,#0x44]
    fadd s1,s0,s1
    fmov s2,#1.0
    fneg s3,s2
    fmax s1,s1,s3
    fmin s1,s1,s2
    fsub s1,s1,s0
    str s1,[sp,#0x44]
    ldr q0,[x22,#0x30]
    mov v0.s[3],wzr
    str q0,[sp]
    ldr q1,[x22,#0x20]
    fsub v1.4s,v1.4s,v0.4s
    mov v1.s[3],wzr
    str q1,[sp,#0x20]
    mov s0,v1.s[0]
    mov s1,v1.s[2]
    bl 0x654090
    ldr s1,[sp,#0x40]
    fadd s0,s0,s1
    str s0,[sp,#0x48]
    ldr q2,[sp,#0x20]
    mov s0,v2.s[1]
    mov s1,v2.s[0]
    mov s3,v2.s[2]
    fmul s1,s1,s1
    fmadd s1,s3,s3,s1
    fsqrt s1,s1
    bl 0x654090
    ldr s1,[sp,#0x44]
    fmov s2,#1.25            // measured steady native gun pitch per normalized unit
    fmul s1,s1,s2
    str s1,[sp,#0x64]
    fadd s0,s0,s1
    fmov s1,#1.25
    fneg s2,s1
    fmax s0,s0,s2
    fmin s0,s0,s1
    str s0,[sp,#0x4c]
    bl 0x654050
    str s0,[sp,#0x50]
    ldr s0,[sp,#0x4c]
    bl 0x654060
    str s0,[sp,#0x54]
    ldr s0,[sp,#0x48]
    bl 0x654060
    ldr s1,[sp,#0x50]
    fmul s0,s0,s1
    str s0,[sp,#0x20]
    ldr s0,[sp,#0x48]
    bl 0x654050
    ldr s1,[sp,#0x50]
    fmul s0,s0,s1
    str s0,[sp,#0x28]
    ldr w8,[sp,#0x54]
    str w8,[sp,#0x24]
    ldr q0,[sp]
    ldr q1,[sp,#0x20]
    mov v1.s[3],wzr
    ldr s2,r8_beam_length
    fmla v0.4s,v1.4s,v2.s[0]
    ldur q3,[x20,#0xa4]
    ldr q4,[x19,#0xa0]
    fsub v3.4s,v3.4s,v4.4s
    mov v3.s[3],wzr
    str q3,[sp,#0x20]
    fadd v0.4s,v0.4s,v3.4s
    str q0,[sp,#0x10]
    ldr q1,[sp]
    fadd v1.4s,v1.4s,v3.4s
    str q1,[sp]              // original view translated with a moving player
    mov x0,sp
    add x1,sp,#0x10
    mov w2,wzr
    mov w8,#0x5034
    ldrb w3,[x21,x8]
    add x4,sp,#0x30
    add x5,sp,#0x38
    str xzr,[x4]
    str wzr,[x5]
    bl 0x1d1980
    // Revalidate immediately before committing either native controls or
    // the shared target. The original room-edge hook clears both tickets.
    ldr q0,[sp,#0x10]
    ldr q1,[sp,#0x20]
    fsub v0.4s,v0.4s,v1.4s // store the entry-player-relative world point
    str q0,[sp,#0x10]
    ldar x8,[x19]
    cmp x8,x20
    b.ne p4r1_collect_done
    ldar w8,[x22]
    cmp w8,w23
    b.ne p4r1_collect_done
    ldr w8,[x19,#0x1c]
    cmp w8,w23
    b.ne p4r1_collect_done
    adrp x8,0x113b000
    ldr x8,[x8,#0x398]
    cmp x8,x20
    b.ne p4r1_collect_done
    adrp x8,0xb1a000
    ldr x8,[x8,#0xe08]
    cmp x8,x21
    b.ne p4r1_collect_done
    ldr x8,[x20,#0x938]
    cbz x8,p4r1_collect_done
    ldr x8,[x8,#0x38]
    ldr x9,[x19,#8]
    cmp x8,x9
    b.ne p4r1_collect_done
    mov w8,#0x5020
    ldr w8,[x21,x8]
    ldr w9,[x19,#0x10]
    cmp w8,w9
    b.ne p4r1_collect_done
    adrp x8,0xb2c000
    ldr w9,[x8,#0xc4c]
    ldr w10,[x19,#0x14]
    cmp w9,w10
    b.ne p4r1_collect_done
    ldr w9,[x8,#0x7e0]
    cmp w9,w24
    b.ne p4r1_collect_done
    ldr x9,[x8,#0x798]
    cmp x9,x25
    b.ne p4r1_collect_done
    ldr w9,[x8,#0xcc0]
    ldr w10,[sp,#0x5c]
    cmp w9,w10
    b.ne p4r1_collect_done
    adrp x9,0x124e000
    ldr x9,[x9,#0xc50]
    tbz x9,#4,p4r1_collect_done
    ldr w9,[x21,#0x1a8]
    tbnz w9,#31,p4r1_collect_done
    tbnz w9,#28,p4r1_collect_done
    adrp x9,0xb25000
    ldr x10,[x9,#0xdd0]
    ldr w10,[x10]
    cbnz w10,p4r1_collect_done
    ldr x9,[x9,#0xda0]
    cbz x9,p4r1_collect_done
    ldr x9,[x9]
    cbz x9,p4r1_collect_done
    ldrb w9,[x9,#3]
    tbz w9,#5,p4r1_after_assist
    ldr x9,[x20,#0x668]
    cbnz x9,p4r1_collect_done
p4r1_after_assist:
    ldr w8,[x19,#0x18]
    ldr w9,[sp,#0x58]
    cmp w8,w9
    b.ne p4r1_collect_done
    stlr wzr,[x22]
    ldr s0,[sp,#0x40]
    ldr s1,[sp,#0x44]
    cmp w8,#1
    b.ne p4r1_collected_after_init
    ldr s2,[x22,#0x3c]
    fadd s2,s2,s1
    str s2,[x22,#0x3c]
    b p4r1_commit_target
p4r1_collected_after_init:
    cmp w8,#3
    b.hs p4r1_commit_target // after the first beam, all axes are already native
    ldrb w9,[x20,#0x116]
    cbnz w9,p4r1_commit_target // original 33DF80 will consume this sample
    adrp x9,0x1265000
    ldr x9,[x9,#0xa28]
    adrp x10,0x335000
    add x10,x10,#0x1a0
    cmp x9,x10
    b.ne p4r1_pre_native_axes
    ldrh w9,[x20,#0x116]
    cmp w9,#0x100
    b.ne p4r1_pre_native_axes
    // The shotgun's 335E40..335E58 already invokes the real axis consumer
    // from frame 5 of its native clip, several ticks before its first beam.
    ldr s2,[x20,#0x2fc]
    fmov s3,#5.0
    fcmp s2,s3
    b.hs p4r1_commit_target
p4r1_pre_native_axes:
    ldr s2,[x20,#0x524]
    fadd s2,s2,s0
    str s2,[x20,#0x524]
    adrp x9,0xb27000
    ldr x9,[x9,#0xd00]
    ldp s2,s3,[x9]
    fadd s2,s2,s1
    fadd s3,s3,s1
    fmov s4,#1.0
    fneg s5,s4
    fmax s2,s2,s5
    fmin s2,s2,s4
    fmax s3,s3,s5
    fmin s3,s3,s4
    stp s2,s3,[x9]
p4r1_commit_target:
    ldr s1,[sp,#0x64]
    ldp s2,s3,[x22,#0x10]
    fadd s2,s2,s0
    fadd s3,s3,s1
    stp s2,s3,[x22,#0x10]
    ldr x8,[sp,#0x10]
    ldr w9,[sp,#0x18]
    str x8,[x22,#0x20]
    str w9,[x22,#0x28]
    str w24,[x22,#4]
    str x25,[x22,#8]
    ldr w8,[sp,#0x5c]
    str w8,[x22,#0x2c]
    mov w8,#1
    str w8,[x22,#0x18]
    stlr w23,[x22]
p4r1_collect_done:
    ldr x8,[sp,#0xb0]
    msr fpsr,x8
    ldp x25,x30,[sp,#0xa0]
    ldp x23,x24,[sp,#0x90]
    ldp x21,x22,[sp,#0x80]
    ldp x19,x20,[sp,#0x70]
    add sp,sp,#0xc0
p4r1_collect_empty:
    ret
p4r1_yaw_limit: .word 0x3f4ccccd // ordinary native relative-yaw limit (0.8)

// Native 318F50 initializes the three actual pose clips. Only its first
// captured gun entry writes the native lock and blend once; the original
// clips, ready timing, firing, sway, stick and gyro consumers remain intact.
r8_aim_pose_init:
    adrp x8,0xb2c000
    add x8,x8,#0xd20
    ldar x9,[x8]
    eor x9,x9,x1
    cbnz x9,r8_pose_init_original
    ldr w9,[x8,#0x18]
    cmp w9,#1
    b.ne r8_pose_init_original
    ldrh w9,[x1,#0x114]
    cmp w9,#0x600
    b.ne r8_pose_init_original
    ldrb w9,[x1,#0x116]
    cbnz w9,r8_pose_init_original
    ldr x9,[x1,#0x938]
    cbz x9,r8_pose_init_original
    ldr x10,[x9,#0x38]
    ldr x11,[x8,#8]
    cmp x10,x11
    b.ne r8_pose_init_cancel
    adrp x10,0xb25000
    ldr x10,[x10,#0xda0]
    cbz x10,r8_pose_init_cancel
    ldr x10,[x10]
    cbz x10,r8_pose_init_cancel
    ldrb w10,[x10,#3]
    tbz w10,#5,r8_pose_init_seed
    ldr x10,[x1,#0x668]
    cbnz x10,r8_pose_init_cancel
r8_pose_init_seed:
    ldr s0,[x8,#0x3c]
    str s0,[x9,#0x28]
    adrp x10,0xb27000
    ldr x10,[x10,#0xd00]
    ldr s1,r8_norm_scale
    fmul s0,s0,s1
    adrp x11,0xb2c000
    add x11,x11,#0xf70
    ldar w12,[x11]
    ldr w13,[x8,#0x1c]
    cmp w12,w13
    b.ne p4r1_seed_original
    cbz w12,p4r1_seed_original
    ldr w12,[x11,#0x18]
    tbz w12,#0,p4r1_seed_original
    ldr s1,[x11,#0x3c]
    fadd s0,s0,s1
    ldr s1,[x1,#0x524]
    ldr s2,[x11,#0x10]
    fadd s1,s1,s2
    str s1,[x1,#0x524]
p4r1_seed_original:
    stp s0,s0,[x10]
    mov w9,#2
    str w9,[x8,#0x18]
    b r8_pose_init_original
r8_pose_init_cancel:
    stlr xzr,[x8]
    str xzr,[x8,#0x50]
    str wzr,[x8,#0x18]
r8_pose_init_original:
    str x23,[sp,#-0x40]!
    b 0x318f54

// Existing player->weapon finalization: call the genuine gun transform first
// and measure the real equipped muzzle via 2E8EF0. Solve ONLY on the first
// actual draw/ready beam, before the original 2E8750/1D1980 consumer.
r8_aim_weapon_world:
    adrp x8,0xb2c000
    add x8,x8,#0xd20
    ldar x9,[x8]
    eor x9,x9,x22
    cbnz x9,r8_weapon_original
    ldr w9,[x8,#0x18]
    cmp w9,#2
    b.lo r8_weapon_original
    tbz w21,#0,r8_weapon_original
    tbnz w20,#0,r8_weapon_original
    ldr x9,[x8,#8]
    cmp x9,x0
    b.ne r8_weapon_original
    sub sp,sp,#0xc0
    stp x19,x20,[sp,#0x70]
    stp x21,x22,[sp,#0x80]
    stp x23,x24,[sp,#0x90]
    stp x29,x30,[sp,#0xa0]
    mrs x9,fpsr
    str x9,[sp,#0xb8]
    mov x19,x0
    mov x20,x22
    mov x21,x8
    bl 0x2b4d70
    ldr w8,[x21,#0x6c]
    cbz w8,r9_held_basis_ready
    // Return from the firing clip to the previous held-game-control neutral.
    str wzr,[x21,#0x6c]
    mov x0,x21
    fmov s0,#1.0
    bl r8_quat_matrix
r9_held_basis_ready:
    ldrh w8,[x20,#0x114]
    cmp w8,#0x600
    b.ne r8_weapon_cancel
    adrp x8,0xb25000
    ldr x9,[x8,#0xdd0]
    ldr w9,[x9]
    cbnz w9,r8_weapon_alternate
    ldr x9,[x8,#0xda0]
    cbz x9,r8_weapon_cancel
    ldr x9,[x9]
    cbz x9,r8_weapon_cancel
    ldrb w9,[x9,#3]
    tbz w9,#5,r8_weapon_assist_ok
    ldr x9,[x20,#0x668]
    cbnz x9,r8_weapon_cancel
r8_weapon_assist_ok:
    mov x0,x20
    mov w1,#2
    bl 0x2b4f90
    cbz x0,r8_weapon_cancel
    mov x23,x0
    ldrb w8,[x23,#0x1d8]
    tbnz w8,#1,r8_weapon_cancel
    mov x0,x19
    mov x1,sp
    add x2,sp,#0x10
    bl 0x2e8ef0
    ldr w8,[x21,#0x18]
    cmp w8,#4
    b.eq r9_weapon_relative
    cmp w8,#2
    b.ne r9_solve_native
    ldr w8,[x21,#0x4c]
    cbnz w8,r8_weapon_cancel // deliberate correction already preceded the first beam
r9_solve_native:
    // While the native raise is changing FCVs, measure strictly its current
    // native baseline (no previous bend on 318420). Translate the entry point
    // by any player movement, so strafing does not bind aim to a room location.
    ldur q0,[x20,#0xa4]
    ldr q1,[x21,#0xa0]
    mov x0,x21
    bl p4r1_target_read
    fsub v0.4s,v0.4s,v1.4s
    fadd v0.4s,v0.4s,v2.4s
    mov v0.s[3],wzr
    str q0,[sp,#0x20]
    mov x0,sp
    add x1,sp,#0x10
    add x2,x23,#0x80
    add x3,sp,#0x20
    mov w5,wzr
    bl r8_solve_point
    cbz w0,r8_weapon_cancel
    ldr w8,[x21,#0x18]
    cmp w8,#3
    b.ne r9_basis_ready
    ldrh w8,[x20,#0x116]
    cmp w8,#0x101
    b.ne r9_basis_unsettled
    ldr s0,[x20,#0x2fc]
    fmov s1,#4.0
    fcmp s0,s1
    b.lo r9_basis_unsettled
    ldur q0,[x21,#0x58]
    fmul v0.4s,v0.4s,v17.4s
    faddp v0.4s,v0.4s,v0.4s
    faddp s0,v0.2s
    fabs s0,s0
    ldr s1,r9_basis_cos
    fcmp s0,s1
    b.lo r9_basis_unsettled
    adrp x8,0xb1a000
    ldr x8,[x8,#0xe08]
    cbz x8,r9_basis_unsettled
    ldr s0,[x8,#0xa4]
    ldr s1,[x21,#0x44]
    fadd s1,s1,s0
    str s1,[x21,#0x44]
    fmov s0,#3.0
    fcmp s1,s0
    b.lo r9_basis_ready
    mov w8,#4
    str w8,[x21,#0x18]
    mov x0,x21
    bl p4r1_finish_calibration
    b r9_basis_ready
r9_basis_unsettled:
    str wzr,[x21,#0x44]
r9_basis_ready:
    stur q17,[x21,#0x58]
    ldr w8,[x20,#0xb4]
    str w8,[x21,#0x68] // basis in which this neutral correction was measured
    mov x0,x21
    fmov s0,#1.0
    bl r8_quat_matrix
    add x8,x21,#0x50
    stlr x23,[x8]
    ldr w8,[x21,#0x18]
    cmp w8,#2
    b.ne r8_weapon_rebuild
    mov w8,#3
    str w8,[x21,#0x18]
    str wzr,[x21,#0x40]
    b r8_weapon_rebuild
r9_weapon_relative:
    ldr x8,[x21,#0x50]
    cbz x8,r8_weapon_done // alternate controller has its own screen ray
    // Transport the measured *relative* pose with the player's heading. No
    // world target is read in this phase, including under stick/gyro input.
    ldr s0,[x20,#0xb4]
    ldr s1,[x21,#0x68]
    fsub s0,s0,s1
    fabs s1,s0
    ldr s2,r9_heading_epsilon
    fcmp s1,s2
    b.ls r8_weapon_rebuild
    str s0,[sp,#0x20]
    bl 0x654060
    str s0,[sp,#0x24]
    ldr s0,[sp,#0x20]
    bl 0x654050
    ldr s1,[sp,#0x24]
    ldr s2,[x21,#0x58]
    ldr s3,[x21,#0x60]
    fmul s4,s2,s0
    fmadd s4,s3,s1,s4
    fmul s5,s3,s0
    fmsub s5,s2,s1,s5
    str s4,[x21,#0x58]
    str s5,[x21,#0x60]
    ldr w8,[x20,#0xb4]
    str w8,[x21,#0x68]
    mov x0,x21
    fmov s0,#1.0
    bl r8_quat_matrix
r8_weapon_rebuild:
    mov x0,x20
    mov x1,x21
    bl r9_apply_world
    mov x0,x19
    bl 0x2b4d70
    mov x0,x19
    mov x1,sp
    add x2,sp,#0x10
    bl 0x2e8ef0
    bl r8_save_live_ray
    b r8_weapon_done
r9_heading_epsilon: .word 0x3727c5ac // 1.e-5 radians
r9_basis_cos: .word 0x3f7fff60 // cos(.4 degrees / 2)
r8_weapon_alternate:
    // Selector 1 casts using its own native screen/alternate aim path. Its
    // physical controls are retained; the capture remains for shoulder entry.
    mov w8,#3
    str w8,[x21,#0x18]
    str wzr,[x21,#0x40]
    b r8_weapon_done
r8_weapon_cancel:
    stlr xzr,[x21]
    str xzr,[x21,#0x50]
    str wzr,[x21,#0x18]
r8_weapon_done:
    ldr x8,[sp,#0xb8]
    msr fpsr,x8
    ldp x29,x30,[sp,#0xa0]
    ldp x23,x24,[sp,#0x90]
    ldp x21,x22,[sp,#0x80]
    ldp x19,x20,[sp,#0x70]
    add sp,sp,#0xc0
    ret
r8_weapon_original:
    b 0x2b4d70

// The original passes consume one-shot IK rotation flags. Rebuilding the
// player again would silently drop these rotations. Instead transform the
// already-computed final world matrices and positions of the chest subtree.
r9_apply_world:
    ldr x3,[x1,#0x50]
    cbz x3,r9_world_end
    ldr x4,[x0,#0x108]
    ldrb w5,[x0,#0x11a]
    cbz w5,r9_world_end
    ldp q19,q20,[x1,#0x70]
    ldr q21,[x1,#0x90]
    ldr s25,[x3,#0x80]
    ldr s26,[x3,#0x84]
    ldr s27,[x3,#0x88]
r9_world_part:
    cbz x4,r9_world_end
    mov x6,x4
    // Limit ancestry by the complete native bone count, independent of order.
    ldrb w7,[x0,#0x11a]
r9_world_parent:
    cmp x6,x3
    b.eq r9_world_upper
    cmp x6,x0
    b.eq r9_world_next
    cbz x6,r9_world_next
    ldr x6,[x6,#0x78]
    subs w7,w7,#1
    b.ne r9_world_parent
    b r9_world_next
r9_world_upper:
    ldur q16,[x4,#0x18]
    ldur q17,[x4,#0x28]
    ldur q18,[x4,#0x38]
    // World row translations already contain the genuine computed origin.
    // Subtract pivot before rotation, add pivot afterwards, leave scales,
    // animation clips, local pose, flags and the native lower-body alone.
    mov s28,v16.s[3]
    fsub s28,s28,s25
    mov v16.s[3],v28.s[0]
    mov s28,v17.s[3]
    fsub s28,s28,s26
    mov v17.s[3],v28.s[0]
    mov s28,v18.s[3]
    fsub s28,s28,s27
    mov v18.s[3],v28.s[0]
    fmul v22.4s,v16.4s,v19.s[0]
    fmla v22.4s,v17.4s,v19.s[1]
    fmla v22.4s,v18.4s,v19.s[2]
    fmul v23.4s,v16.4s,v20.s[0]
    fmla v23.4s,v17.4s,v20.s[1]
    fmla v23.4s,v18.4s,v20.s[2]
    fmul v24.4s,v16.4s,v21.s[0]
    fmla v24.4s,v17.4s,v21.s[1]
    fmla v24.4s,v18.4s,v21.s[2]
    mov s28,v22.s[3]
    fadd s28,s28,s25
    mov v22.s[3],v28.s[0]
    str s28,[x4,#0x80]
    mov s28,v23.s[3]
    fadd s28,s28,s26
    mov v23.s[3],v28.s[0]
    str s28,[x4,#0x84]
    mov s28,v24.s[3]
    fadd s28,s28,s27
    mov v24.s[3],v28.s[0]
    str s28,[x4,#0x88]
    stur q22,[x4,#0x18]
    stur q23,[x4,#0x28]
    stur q24,[x4,#0x38]
r9_world_next:
    ldr x4,[x4,#0x108]
    subs w5,w5,#1
    b.ne r9_world_part
r9_world_end:
    ret

// x0=private state, s0=weight. Normalize a quaternion lerp against identity
// and write three world-basis rows. No chest translation is changed: the
// original routine writes all three translation elements immediately after.
r8_quat_matrix:
    ldur q16,[x0,#0x58]
    fmul v16.4s,v16.4s,v0.s[0]
    fmov s1,#1.0
    fsub s1,s1,s0
    mov s2,v16.s[3]
    fadd s2,s2,s1
    mov v16.s[3],v2.s[0]
    fmul v17.4s,v16.4s,v16.4s
    faddp v17.4s,v17.4s,v17.4s
    faddp s17,v17.2s
    fsqrt s17,s17
    dup v17.4s,v17.s[0]
    fdiv v16.4s,v16.4s,v17.4s
    mov s0,v16.s[0]
    mov s1,v16.s[1]
    mov s2,v16.s[2]
    mov s3,v16.s[3]
    fadd s4,s0,s0
    fadd s5,s1,s1
    fadd s6,s2,s2
    fmov s7,#1.0
    fmsub s16,s5,s1,s7
    fmsub s16,s6,s2,s16
    fmul s17,s4,s1
    fmsub s17,s6,s3,s17
    fmul s18,s4,s2
    fmadd s18,s5,s3,s18
    str s16,[x0,#0x70]
    str s17,[x0,#0x74]
    str s18,[x0,#0x78]
    fmul s16,s4,s1
    fmadd s16,s6,s3,s16
    fmsub s17,s4,s0,s7
    fmsub s17,s6,s2,s17
    fmul s18,s5,s2
    fmsub s18,s4,s3,s18
    str s16,[x0,#0x80]
    str s17,[x0,#0x84]
    str s18,[x0,#0x88]
    fmul s16,s4,s2
    fmsub s16,s5,s3,s16
    fmul s17,s5,s2
    fmadd s17,s4,s3,s17
    fmsub s18,s4,s0,s7
    fmsub s18,s5,s1,s18
    str s16,[x0,#0x90]
    str s17,[x0,#0x94]
    str s18,[x0,#0x98]
    ret

// Called once per input publication immediately after a new B2C7E0 epoch.
// With no live capture it returns after one acquire. Once the first real beam
// is aligned only its quaternion persists; the original gun no longer sees a
// fixed world target, and all native stick/gyro/sway updates continue.
r8_aim_tick:
    adrp x8,0xb2c000
    add x8,x8,#0xd20
    ldar x9,[x8]
    cbz x9,r8_tick_exit
    adrp x10,0x113b000
    ldr x10,[x10,#0x398]
    cmp x10,x9
    b.ne r8_tick_cancel
    adrp x10,0xb1a000
    ldr x11,[x10,#0xe08]
    cbz x11,r8_tick_cancel
    mov w10,#0x5020
    ldr w10,[x11,x10]
    ldr w12,[x8,#0x10]
    cmp w10,w12
    b.ne r8_tick_cancel
    adrp x10,0xb2c000
    ldr w12,[x10,#0xc4c]
    ldr w13,[x8,#0x14]
    cmp w12,w13
    b.ne r8_tick_cancel
    ldr w12,[x11,#0x1a8]
    tbnz w12,#31,r8_tick_cancel
    tbnz w12,#28,r8_tick_cancel
    adrp x12,0x124e000
    ldr x12,[x12,#0xc50]
    tbz x12,#4,r8_tick_cancel
    ldr x12,[x9,#0x938]
    cbz x12,r8_tick_cancel
    ldr x12,[x12,#0x38]
    ldr x13,[x8,#8]
    cmp x12,x13
    b.ne r8_tick_cancel
    adrp x12,0xb25000
    ldr x12,[x12,#0xda0]
    cbz x12,r8_tick_cancel
    ldr x12,[x12]
    cbz x12,r8_tick_cancel
    ldrb w12,[x12,#3]
    tbz w12,#5,r8_tick_assist_ok
    ldr x12,[x9,#0x668]
    cbnz x12,r8_tick_cancel
r8_tick_assist_ok:
    // Use the physical radial input, plus the actual native mapped +/-63
    // pair (which can come from the alternate control selector).
    stp x8,x9,[sp,#-48]!
    stp x10,x11,[sp,#16]
    str x30,[sp,#32]
    mov x0,x8
    mov x1,x9
    mov x2,x11
    bl p4r1_gyro_collect
    bl right_camera_vector
    ldr x30,[sp,#32]
    ldp x10,x11,[sp,#16]
    ldp x8,x9,[sp],#48
    cbnz w0,r8_tick_manual
    ldr w12,[x10,#0x7b8]
    ldr w13,[x10,#0x7bc]
    smull x12,w12,w12
    smaddl x12,w13,w13,x12
    cmp x12,#64
    b.hi r8_tick_manual
    ldr w12,[x10,#0x794]
    cbz w12,r8_tick_epoch
    add x12,x10,#0xf70
    ldar w13,[x12]
    ldr w14,[x8,#0x1c]
    cmp w13,w14
    b.ne p4r1_ordinary_gyro
    cbz w13,p4r1_ordinary_gyro
    ldr w13,[x12,#0x18]
    tbz w13,#0,p4r1_ordinary_gyro
    ldr w13,[x8,#0x18]
    cmp w13,#3
    b.ls r8_tick_epoch // the shared target tracks real gyro through the FCV change
p4r1_ordinary_gyro:
    ldr w12,[x10,#0x780]
    ldr w13,[x10,#0x784]
    and w12,w12,#0x7fffffff
    and w13,w13,#0x7fffffff
    add x14,x10,#0xf70
    ldar w15,[x14]
    cbz w15,p4r1_legacy_manual_threshold
    ldr w14,[x8,#0x1c]
    cmp w14,w15
    b.ne p4r1_legacy_manual_threshold
    ldr x14,[x10,#0x798]
    cbz x14,p4r1_legacy_manual_threshold
    mov w14,#0x41800000
    cmp w12,w14
    ccmp w13,w14,#2,ls
    b.hi r8_tick_epoch
    orr w12,w12,w13
    cbnz w12,r8_tick_manual // SDK already removed its physical noise floor
    b r8_tick_epoch
p4r1_legacy_manual_threshold:
    mov w14,#0x3b800000
    cmp w12,w14
    b.hi r8_tick_manual
    cmp w13,w14
    b.ls r8_tick_epoch
r8_tick_manual:
    mov w12,#1
    str w12,[x8,#0x4c]
r8_tick_epoch:
    ldr w12,[x10,#0x7e0]
    ldr w13,[x8,#0x48]
    cmp w12,w13
    b.eq r8_tick_exit
    str w12,[x8,#0x48]
    ldr s0,[x11,#0xa4]
    fmov w12,s0
    ubfx w12,w12,#23,#8
    cmp w12,#255
    b.eq r8_tick_cancel
    fcmp s0,#0.0
    b.le r8_tick_cancel
    fmov s1,#3.0
    fmin s0,s0,s1
    ldr s1,[x8,#0x40]
    fadd s1,s1,s0
    str s1,[x8,#0x40]
    ldr w12,[x8,#0x18]
    cmp w12,#3
    b.hs r8_tick_after_first
    ldrh w13,[x9,#0x114]
    cmp w13,#0x600
    b.eq r8_tick_wait
    cmp w12,#1
    b.ne r8_tick_cancel
    cmp w13,#0x300
    b.hi r8_tick_cancel
r8_tick_wait:
    fmov s2,#20.0
    fcmp s1,s2
    b.hi r8_tick_cancel
    ret
r8_tick_after_first:
    ldrh w13,[x9,#0x114]
    cmp w13,#0x600
    b.ne r8_tick_cancel
    cmp w12,#4
    b.eq r8_tick_exit
    ldr w13,[x8,#0x4c]
    cbnz w13,r9_begin_relative
    // Let the real draw->ready FCV switch finish before keeping a relative
    // neutral offset. At rest each gun still retains its ordinary free sway.
r9_calibration_timeout:
    fmov s2,#24.0
    fcmp s1,s2
    b.ls r8_tick_exit
r9_begin_relative:
    mov w12,#4
    str w12,[x8,#0x18]
    mov x0,x8
    b p4r1_finish_calibration
r8_tick_cancel:
    stlr xzr,[x8]
    str xzr,[x8,#0x50]
    str wzr,[x8,#0x18]
r8_tick_exit:
    ret

r8_solve_point:
    ldr q0,[x0]
    ldr q1,[x1]
    ldr q2,[x2]
    ldr q3,[x3]
    mov v0.s[3],wzr
    mov v1.s[3],wzr
    mov v2.s[3],wzr
    mov v3.s[3],wzr
    fsub v1.4s,v1.4s,v0.4s // native bore direction
    fsub v0.4s,v0.4s,v2.4s // current muzzle relative to chest
    fsub v3.4s,v3.4s,v2.4s // target relative to chest
    fmul v4.4s,v1.4s,v1.4s
    faddp v4.4s,v4.4s,v4.4s
    faddp s4,v4.2s
    fmov s5,#1.0
    fcmp s4,s5
    b.lo r8_solve_invalid
    fsqrt s4,s4
    dup v4.4s,v4.s[0]
    fdiv v1.4s,v1.4s,v4.4s
    fmul v4.4s,v3.4s,v3.4s
    faddp v4.4s,v4.4s,v4.4s
    faddp s4,v4.2s // squared chest-to-target distance
    fmul v5.4s,v0.4s,v1.4s
    faddp v5.4s,v5.4s,v5.4s
    faddp s5,v5.2s // O dot D
    fmul v6.4s,v0.4s,v0.4s
    faddp v6.4s,v6.4s,v6.4s
    faddp s6,v6.2s
    fsub s6,s4,s6
    fmadd s6,s5,s5,s6
    fcmp s6,#0.0
    b.le r8_weapon_direction
    fsqrt s6,s6
    fsub s6,s6,s5
    ldr s7,r8_min_forward
    fcmp s6,s7
    b.lo r8_weapon_direction
    fmla v0.4s,v1.4s,v6.s[0]
    fsqrt s4,s4
    dup v4.4s,v4.s[0]
    fdiv v0.4s,v0.4s,v4.4s
    fdiv v3.4s,v3.4s,v4.4s
    b r8_weapon_quaternion
r8_weapon_direction:
    mov w0,wzr
    ret
r8_weapon_quaternion:
    // Quaternion of the shortest arc mapping the actual muzzle line onto
    // the selected world point around the chest. Native local FCV is intact.
    fmul v4.4s,v0.4s,v3.4s
    faddp v4.4s,v4.4s,v4.4s
    faddp s4,v4.2s
    fmov s5,#1.0
    fadd s4,s4,s5
    fmov s5,#1.25
    cbz w5,r9_solve_cone
    fmov s5,#0.125 // a hidden early pose may only get a *partial* large rotation
r9_solve_cone:
    fcmp s4,s5
    b.lo r8_solve_invalid
    mov v0.s[3],v0.s[0]
    mov v3.s[3],v3.s[0]
    ext v5.16b,v0.16b,v0.16b,#4
    ext v6.16b,v0.16b,v5.16b,#8
    ext v7.16b,v3.16b,v3.16b,#4
    ext v16.16b,v3.16b,v7.16b,#8
    fmul v17.4s,v5.4s,v16.4s
    fmls v17.4s,v6.4s,v7.4s
    mov v17.s[3],v4.s[0]
    fmul v4.4s,v17.4s,v17.4s
    faddp v4.4s,v4.4s,v4.4s
    faddp s4,v4.2s
    fmov w8,s4
    ubfx w8,w8,#23,#8
    cmp w8,#255
    b.eq r8_solve_invalid
    fsqrt s4,s4
    dup v4.4s,v4.s[0]
    fdiv v17.4s,v17.4s,v4.4s
    mov w0,#1
    ret
r8_solve_invalid:
    mov w0,wzr
    ret

// Snapshot the published physical bore for the narrow fire handoff. The
// fourth lane of each rotation row is independent private storage.
r8_save_live_ray:
    ldr q0,[sp]
    ldr q1,[sp,#0x10]
    fsub v0.4s,v1.4s,v0.4s
    mov v0.s[3],wzr
    ldr x8,[sp]
    ldr w9,[sp,#8]
    stur x8,[x21,#0xb4]
    str w9,[x21,#0xbc]
    mov w8,v0.s[0]
    mov w9,v0.s[1]
    mov w10,v0.s[2]
    str w8,[x21,#0x7c]
    str w9,[x21,#0x8c]
    str w10,[x21,#0x9c]
    adrp x8,0xb2c000
    ldr w8,[x8,#0x7e0]
    str w8,[x21,#0xb0] // pair is pending the real 1D1980 result
    str wzr,[x21,#0xac]
    ret

// Genuine 2E8750 muzzle cast has returned. This data precedes its original
// 500-unit visibility test: very close impacts can be real without a visible
// effect or a newly populated gun+40C. Preserve the native impact/result.
r9_aim_laser_result:
    mov w22,w0
    stp x8,x9,[sp,#-48]!
    stp x10,x11,[sp,#16]
    mrs x11,nzcv
    str x11,[sp,#32]
    adrp x8,0xb2c000
    add x8,x8,#0xd20
    ldar x9,[x8]
    cbz x9,r9_result_exit
    ldr x10,[x8,#8]
    cmp x10,x19
    b.ne r9_result_exit
    ldr x10,[x19,#0x3f8]
    cmp x10,x9
    b.ne r9_result_exit
    adrp x10,0x113b000
    ldr x10,[x10,#0x398]
    cmp x10,x9
    b.ne r9_result_exit
    ldr x10,[x9,#0x938]
    cbz x10,r9_result_exit
    ldr x10,[x10,#0x38]
    cmp x10,x19
    b.ne r9_result_exit
    adrp x9,0x124e000
    ldr x9,[x9,#0xc50]
    tbz x9,#4,r9_result_exit
    cmp w22,#3
    b.hi r9_result_exit
    adrp x9,0xb1a000
    ldr x9,[x9,#0xe08]
    cbz x9,r9_result_exit
    mov w10,#0x5020
    ldr w10,[x9,x10]
    ldr w11,[x8,#0x10]
    cmp w10,w11
    b.ne r9_result_exit
    adrp x9,0xb2c000
    ldr w10,[x9,#0xc4c]
    ldr w11,[x8,#0x14]
    cmp w10,w11
    b.ne r9_result_exit
    ldr w9,[x9,#0x7e0]
    cbz w9,r9_result_exit
    ldr w10,[x8,#0xb0]
    cmp w10,w9
    b.ne r9_result_exit
    ldr x10,[x24,#0x10]
    ldr w11,[x24,#0x18]
    str x10,[x8,#0x30]
    str w11,[x8,#0x38]
    add x8,x8,#0xac
    stlr w9,[x8]
r9_result_exit:
    ldr x11,[sp,#32]
    msr nzcv,x11
    ldp x10,x11,[sp,#16]
    ldp x8,x9,[sp],#48
    b 0x2e87e8

// A fire FCV can raise the gun immediately even while the old draw FCV
// was still level. Reconcile only the live initial handoff. Let each native
// gun rebuild its true firing pose, then present that same hand to its own
// unaltered ammo, recoil, spread, pellet and damage instructions.
r8_aim_fire_end:
    adrp x8,0xb2c000
    ldr x8,[x8,#0xd20]
    cbz x8,r8_fire_end_original
    eor x8,x8,x19
    cbnz x8,r9_gun_world_end
    stp x0,x1,[sp,#-32]!
    str x2,[sp,#16]
    ldr x1,[sp,#0xe8]
    adrp x8,0x311000
    add x8,x8,#0x770
    eor x2,x1,x8
    cbz x2,r9_render_pose
    adrp x8,0x31d000
    add x8,x8,#0xed4
    eor x2,x1,x8
    cbz x2,r8_fire_handgun
    adrp x8,0x336000
    add x8,x8,#0x5d8
    eor x2,x1,x8
    cbz x2,r8_fire_shotgun
    adrp x8,0x328000
    add x8,x8,#0x24c
    eor x2,x1,x8
    cbz x2,r8_fire_machine
    add x8,x8,#0x134
    eor x2,x1,x8
    cbnz x2,r8_fire_end_saved
r8_fire_machine:
    mov w1,#3
    b r8_fire_do
r8_fire_shotgun:
    mov w1,#2
    b r8_fire_do
r8_fire_handgun:
    mov w1,#1
r8_fire_do:
    mov x0,x19
    bl r8_fire_pose
    b r8_fire_end_saved
r9_render_pose:
    adrp x1,0xb2c000
    add x1,x1,#0xd20
    mov x0,x19
    ldr w2,[x1,#0x18]
    cmp w2,#2
    b.ne r9_render_calibrated
    bl r9_warm_raise
    b r8_fire_end_saved
r9_render_calibrated:
    ldrb w2,[x19,#0x116]
    cmp w2,#2
    b.ne r9_render_held
    mov w2,wzr
    bl r9_recoil_world
    b r8_fire_end_saved
r9_render_held:
    bl r9_apply_world
    b r8_fire_end_saved
r9_gun_world_end:
    adrp x8,0xb2c000
    ldr x8,[x8,#0xd28]
    eor x8,x8,x19
    cbnz x8,r8_fire_end_original
    stp x0,x1,[sp,#-32]!
    str x2,[sp,#16]
    ldr x1,[sp,#0xe8]
    adrp x8,0x2e8000
    add x8,x8,#0x7a4
    eor x8,x8,x1
    cbnz x8,r8_fire_end_saved
    adrp x1,0xb2c000
    add x1,x1,#0xd20
    ldar x0,[x1]
    cbz x0,r8_fire_end_saved
    mov w2,#1
    bl r9_recoil_world
r8_fire_end_saved:
    ldr x2,[sp,#16]
    ldp x0,x1,[sp],#32
r8_fire_end_original:
    ldr w8,[x19,#0xac]
    b 0x2b4f64
// On the earlier, beam-invisible draw frames, bring the visual upper body
// into its first reachable line progressively while the real draw clip plays.
// The only effect is on already-computed world transforms for this frame.
r9_warm_raise:
    sub sp,sp,#0xb0
    stp x19,x20,[sp,#0x70]
    stp x21,x22,[sp,#0x80]
    stp x23,x30,[sp,#0x90]
    mrs x8,fpsr
    str x8,[sp,#0xa0]
    mov x19,x0
    mov x20,x1
    ldr w8,[x20,#0x4c]
    cbnz w8,r9_warm_done
    ldrh w8,[x19,#0x114]
    cmp w8,#0x600
    b.ne r9_warm_done
    ldr x8,[x19,#0x938]
    cbz x8,r9_warm_done
    ldr x21,[x8,#0x38]
    cbz x21,r9_warm_done
    ldr x8,[x20,#8]
    cmp x8,x21
    b.ne r9_warm_done
    adrp x8,0xb25000
    ldr x8,[x8,#0xdd0]
    ldr w8,[x8]
    cbnz w8,r9_warm_done
    mov x0,x19
    mov w1,#2
    bl 0x2b4f90
    cbz x0,r9_warm_done
    mov x22,x0
    ldrb w8,[x22,#0x1d8]
    tbnz w8,#1,r9_warm_done
    mov x0,x19
    mov x1,sp
    bl p4r1_handgun_grip
    cbz w0,p4r1_warm_original_mark
    add x23,sp,#0x40 // genuine reference chest from this gun's ready grip
    b p4r1_warm_reference_ready
p4r1_warm_original_mark:
    add x23,x22,#0x80
    mov x0,x21
    bl 0x2b4d70
    mov x0,x21
    mov x1,sp
    add x2,sp,#0x10
    bl 0x2e8ef0
p4r1_warm_reference_ready:
    ldur q0,[x19,#0xa4]
    ldr q1,[x20,#0xa0]
    mov x0,x20
    bl p4r1_target_read
    fsub v0.4s,v0.4s,v1.4s
    fadd v0.4s,v0.4s,v2.4s
    mov v0.s[3],wzr
    str q0,[sp,#0x20]
    mov x0,sp
    add x1,sp,#0x10
    mov x2,x23
    add x3,sp,#0x20
    mov w5,#1
    bl r8_solve_point
    cbz w0,r9_warm_done
    stur q17,[x20,#0x58]
    // Measured original raise clips: their first ready state occurs at age
    // 4, 6 or 10 native motion units; its state change is authoritative.
    ldr s0,[x19,#0x2fc]
    fmov s1,#4.0
    adrp x8,0x1265000
    ldr x8,[x8,#0xa28]
    adrp x9,0x327000
    add x9,x9,#0xf0
    cmp x8,x9
    fmov s2,#6.0
    fcsel s1,s2,s1,eq
    adrp x9,0x335000
    add x9,x9,#0x1a0
    cmp x8,x9
    fmov s2,#10.0
    fcsel s1,s2,s1,eq
    fdiv s0,s0,s1
    fmov s1,#1.0
    fmov s2,wzr
    fmax s0,s0,s2
    fmin s0,s0,s1
    ldrb w8,[x19,#0x116]
    cbz w8,r9_warm_ease
    fmov s0,#1.0
r9_warm_ease:
    fadd s1,s0,s0
    fmov s2,#3.0
    fsub s2,s2,s1
    fmul s0,s0,s0
    fmul s0,s0,s2
    mov x0,x20
    bl r8_quat_matrix
    add x8,x20,#0x50
    stlr x22,[x8]
    mov x0,x19
    mov x1,x20
    bl r9_apply_world
    mov x0,x21
    bl 0x2b4d70
r9_warm_done:
    ldr x8,[sp,#0xa0]
    msr fpsr,x8
    ldp x23,x30,[sp,#0x90]
    ldp x21,x22,[sp,#0x80]
    ldp x19,x20,[sp,#0x70]
    add sp,sp,#0xb0
    ret
// Some original shooting handlers publish a new laser independently of the
// ordinary 3183F0 path. Their current local FCV is a firing/recoil clip.
// Establish its neutral once from the previous verified physical contact,
// then retain that relative matrix so normal recoil/aim changes stay live.
// This same matrix is used by the final player model in the same frame.
// +6C marks the temporary matrix. The ordinary neutral quaternion at +58
// survives intact. x2=1 for the actual later gun cast, 0 for final player.
r9_recoil_world:
    sub sp,sp,#0xb0
    stp x19,x20,[sp,#0x70]
    stp x21,x22,[sp,#0x80]
    stp x23,x30,[sp,#0x90]
    mrs x8,fpsr
    str x8,[sp,#0xa0]
    mov x19,x0
    mov x21,x1
    mov w23,w2
    ldr x8,[x21,#0x50]
    cbz x8,r9_recoil_done
    ldrh w8,[x19,#0x114]
    cmp w8,#0x600
    b.ne r9_recoil_done
    ldrb w8,[x19,#0x116]
    cmp w8,#2
    b.ne r9_recoil_done
    ldr x8,[x19,#0x938]
    cbz x8,r9_recoil_done
    ldr x20,[x8,#0x38]
    cbz x20,r9_recoil_done
    ldr x8,[x21,#8]
    cmp x20,x8
    b.ne r9_recoil_done
    adrp x8,0xb25000
    ldr x8,[x8,#0xdd0]
    ldr w8,[x8]
    cbnz w8,r9_recoil_done
    adrp x8,0xb2c000
    ldr w8,[x8,#0x7e0]
    cbz w8,r9_recoil_done
    cbz w23,r9_recoil_check_matrix
    ldr w9,[x21,#0xb0]
    cmp w8,w9
    b.eq r9_recoil_done // ordinary path has already posed this cast
r9_recoil_check_matrix:
    ldr w9,[x21,#0x6c]
    cbz w9,r9_recoil_native // trigger queued, but the firing clip has not run yet
    cmp w9,#2
    b.eq r9_recoil_apply
    ldr w9,[x21,#0xac]
    cbz w9,r9_recoil_native
    sub w8,w8,w9
    cmp w8,#2
    b.hi r9_recoil_native
    // At the player publish the gun has not yet been rebuilt against this
    // post-IK pose. A standalone laser has just performed that exact build.
    cbnz w23,r9_recoil_measure
    mov x0,x20
    bl 0x2b4d70
r9_recoil_measure:
    mov x0,x20
    mov x1,sp
    add x2,sp,#0x10
    bl 0x2e8ef0
    mov x0,sp
    add x1,sp,#0x10
    ldr x2,[x21,#0x50]
    add x2,x2,#0x80
    add x3,x21,#0x30
    mov w5,wzr
    bl r8_solve_point
    cbz w0,r9_recoil_native
    ldur q0,[x21,#0x58]
    str q0,[sp,#0x20]
    stur q17,[x21,#0x58]
    mov x0,x21
    fmov s0,#1.0
    bl r8_quat_matrix
    ldr q0,[sp,#0x20]
    stur q0,[x21,#0x58]
    mov w8,#2
    str w8,[x21,#0x6c]
r9_recoil_apply:
    mov x0,x19
    mov x1,x21
    bl r9_apply_world
    cbz w23,r9_recoil_done
    mov x0,x20
    bl 0x2b4d70
    mov x0,x20
    mov x1,sp
    add x2,sp,#0x10
    bl 0x2e8ef0
    bl r8_save_live_ray
    b r9_recoil_done
r9_recoil_native:
    cbnz w23,r9_recoil_done
    mov x0,x19
    mov x1,x21
    bl r9_apply_world
r9_recoil_done:
    ldr x8,[sp,#0xa0]
    msr fpsr,x8
    ldp x23,x30,[sp,#0x90]
    ldp x21,x22,[sp,#0x80]
    ldp x19,x20,[sp,#0x70]
    add sp,sp,#0xb0
    ret
r8_fire_pose:
    sub sp,sp,#0x110
    stp x19,x20,[sp,#0xb0]
    stp x21,x22,[sp,#0xc0]
    stp x23,x24,[sp,#0xd0]
    stp x25,x30,[sp,#0xe0]
    mrs x8,fpsr
    str x8,[sp,#0xf0]
    mov x19,x0
    mov w24,w1
    adrp x20,0xb2c000
    add x20,x20,#0xd20
    ldar x8,[x20]
    cmp x8,x19
    b.ne r8_fire_done
    ldr w8,[x20,#0x18]
    cmp w8,#3
    b.lo r8_fire_done
    ldr x8,[x19,#0x938]
    cbz x8,r8_fire_done
    ldr x21,[x8,#0x38]
    cbz x21,r8_fire_done
    ldr x8,[x20,#8]
    cmp x8,x21
    b.ne r8_fire_done
    ldr x22,[x20,#0x50]
    cbz x22,r8_fire_done
    adrp x8,0xb25000
    ldr x9,[x8,#0xdd0]
    ldr w9,[x9]
    cbnz w9,r8_fire_done
    ldr x9,[x8,#0xda0]
    cbz x9,r8_fire_done
    ldr x9,[x9]
    cbz x9,r8_fire_done
    ldrb w9,[x9,#3]
    tbz w9,#5,r8_fire_unlocked
    ldr x9,[x19,#0x668]
    cbnz x9,r8_fire_done
r8_fire_unlocked:
    adrp x8,0xb2c000
    ldr w8,[x8,#0x7e0]
    ldr w9,[x20,#0xac]
    cbz w9,r8_fire_done
    sub w8,w8,w9
    cmp w8,#2
    b.hi r8_fire_done
    add x8,x20,#0x30
    ldr q0,[x8]
    mov v0.s[3],wzr
    str q0,[sp,#0xa0]
    ldr s1,[x20,#0xb4]
    ldr s2,[x20,#0xb8]
    mov v1.s[1],v2.s[0]
    ldr s2,[x20,#0xbc]
    mov v1.s[2],v2.s[0]
    mov v1.s[3],wzr
    fsub v0.4s,v0.4s,v1.4s
    ldr s1,[x20,#0x7c]
    ldr s2,[x20,#0x8c]
    mov v1.s[1],v2.s[0]
    ldr s2,[x20,#0x9c]
    mov v1.s[2],v2.s[0]
    mov v1.s[3],wzr
    fmul v2.4s,v1.4s,v1.4s
    faddp v2.4s,v2.4s,v2.4s
    faddp s2,v2.2s
    fmov s3,#1.0
    fcmp s2,s3
    b.lo r8_fire_done
    fsqrt s2,s2
    dup v2.4s,v2.s[0]
    fdiv v1.4s,v1.4s,v2.4s
    str q1,[sp,#0x40]
    fmul v2.4s,v0.4s,v1.4s
    faddp v2.4s,v2.4s,v2.4s
    faddp s2,v2.2s
    ldr s3,r8_min_forward
    fcmp s2,s3
    b.lo r8_fire_done
    fmls v0.4s,v1.4s,v2.s[0]
    fmul v0.4s,v0.4s,v0.4s
    faddp v0.4s,v0.4s,v0.4s
    faddp s0,v0.2s
    fmov s1,#16.0
    fmul s1,s1,s1
    ldr s3,r8_hit_sine_slack
    fmadd s1,s2,s3,s1
    fcmp s0,s1
    b.hi r8_fire_done
    mov x0,x19
    mov w1,#10
    bl 0x2b4f90
    cbz x0,r8_fire_done
    add x23,x0,#0x18
    ldr s0,r8_fire_hand_x
    cmp w24,#1
    b.eq r8_fire_marker_ready
    fmov s0,#-15.5
    cmp w24,#2
    b.eq r8_fire_marker_ready
    fmov s0,wzr
r8_fire_marker_ready:
    fmov s1,#-24.0
    ldr s2,r8_fire_mark_z
    stp s0,s1,[sp,#0x20]
    str s2,[sp,#0x28]
    mov x0,x23
    add x1,sp,#0x20
    mov x2,sp
    bl 0x279a30
    ldr w8,r8_negative_range
    str w8,[sp,#0x30]
    stur xzr,[sp,#0x34]
    mov x0,x23
    add x1,sp,#0x30
    add x2,sp,#0x10
    bl 0x279ab0
    ldr q0,[sp]
    ldr q1,[sp,#0x10]
    fadd v1.4s,v1.4s,v0.4s
    str q1,[sp,#0x10]
    mov x0,sp
    add x1,sp,#0x10
    add x2,x22,#0x80
    add x3,sp,#0xa0
    mov w5,wzr
    bl r8_solve_point
    cbz w0,r8_fire_done
    ldur q0,[x20,#0x58]
    ldp q1,q2,[x20,#0x70]
    ldr q3,[x20,#0x90]
    str q0,[sp,#0x50]
    stp q1,q2,[sp,#0x60]
    str q3,[sp,#0x80]
    stur q17,[x20,#0x58]
    mov x0,x20
    fmov s0,#1.0
    bl r8_quat_matrix
    mov x0,x19
    mov x1,x20
    bl r9_apply_world
    mov x0,x21
    bl 0x2b4d70
    ldr q0,[sp,#0x50]
    ldp q1,q2,[sp,#0x60]
    ldr q3,[sp,#0x80]
    stur q0,[x20,#0x58]
    stp q1,q2,[x20,#0x70]
    str q3,[x20,#0x90]
    ldr w8,[x20,#0x6c]
    cbnz w8,r8_fire_done
    mov w8,#1 // fire really ran; the next independent pose can calibrate
    str w8,[x20,#0x6c]
r8_fire_done:
    ldr x8,[sp,#0xf0]
    msr fpsr,x8
    ldp x25,x30,[sp,#0xe0]
    ldp x23,x24,[sp,#0xd0]
    ldp x21,x22,[sp,#0xc0]
    ldp x19,x20,[sp,#0xb0]
    add sp,sp,#0x110
    ret
r8_fire_hand_x: .word 0x436a8000 // native handgun shot +234.5; TMP +0, central shotgun -15.5
r8_fire_mark_z: .word 0x421951ec
r8_negative_range: .word 0xc7435000
r8_hit_sine_slack: .word 0x3d000000 // small distance-scaled roundoff tolerance

// For Leon's verified common handguns, the invisible draw uses one neutral
// grip, measured from the real ready FCV, while the game's draw is playing.
// A holstered muzzle swings across the body and must not be the warm target.
// The first actual laser, shots and subsequent live corrections still use
// the real currently equipped gun and collision. No other actor is sampled.
// x0=player, x1=caller scratch for world O, far endpoint, and reference chest.
p4r1_handgun_grip:
    adrp x8,0xb1a000
    ldr x8,[x8,#0xe08]
    cbz x8,p4r1_grip_no
    mov w9,#0x503c
    ldrb w9,[x8,x9]
    cbnz w9,p4r1_grip_no
    adrp x9,0x1265000
    ldr x9,[x9,#0xa28]
    adrp x10,0x31c000
    add x10,x10,#0xc60
    cmp x9,x10
    b.ne p4r1_grip_no
    mov w9,#0x5034
    ldrb w9,[x8,x9]
    cmp w9,#1
    b.eq p4r1_grip_1
    cmp w9,#2
    b.eq p4r1_grip_2
    cmp w9,#4
    b.eq p4r1_grip_4
    cmp w9,#5
    b.eq p4r1_grip_5
    cmp w9,#6
    b.eq p4r1_grip_6
p4r1_grip_no:
    mov w0,wzr
    ret
p4r1_grip_1:
    ldr d0,p4r1_grip_1_xy
    ldr s1,p4r1_grip_1_z
    b p4r1_grip_regular
p4r1_grip_2:
    ldr d0,p4r1_grip_2_xy
    ldr s1,p4r1_grip_2_z
    b p4r1_grip_regular
p4r1_grip_4:
    ldr d0,p4r1_grip_4_xy
    ldr s1,p4r1_grip_4_z
    b p4r1_grip_regular
p4r1_grip_5:
    ldr d0,p4r1_grip_5_xy
    ldr s1,p4r1_grip_5_z
    b p4r1_grip_wide
p4r1_grip_6:
    ldr d0,p4r1_grip_6_xy
    ldr s1,p4r1_grip_6_z
    b p4r1_grip_wide
p4r1_grip_regular:
    ldr d2,p4r1_regular_dir_xy
    ldr s3,p4r1_regular_dir_z
    ldr d4,p4r1_regular_chest_xy
    ldr s5,p4r1_regular_chest_z
    b p4r1_grip_world
p4r1_grip_wide:
    ldr d2,p4r1_wide_dir_xy
    ldr s3,p4r1_wide_dir_z
    ldr d4,p4r1_wide_chest_xy
    ldr s5,p4r1_wide_chest_z
    b p4r1_grip_world
p4r1_grip_world:
    sub sp,sp,#0x60
    stp x19,x20,[sp,#0x40]
    str x30,[sp,#0x50]
    add x19,x0,#0x18
    mov x20,x1
    str d0,[sp]
    str s1,[sp,#8]
    str d2,[sp,#0x10]
    str s3,[sp,#0x18]
    str d4,[sp,#0x20]
    str s5,[sp,#0x28]
    mov x0,x19
    mov x1,sp
    mov x2,x20
    bl 0x279a30
    mov x0,x19
    add x1,sp,#0x10
    add x2,x20,#0x10
    bl 0x279ab0
    ldr q0,[x20]
    ldr q1,[x20,#0x10]
    fadd v1.4s,v1.4s,v0.4s
    str q1,[x20,#0x10]
    mov x0,x19
    add x1,sp,#0x20
    add x2,x20,#0x40
    bl 0x279a30
    ldr x30,[sp,#0x50]
    ldp x19,x20,[sp,#0x40]
    add sp,sp,#0x60
    mov w0,#1
    ret
p4r1_grip_1_xy: .word 0xc3234641, 0x44b3cc3e
p4r1_grip_1_z: .word 0x4331b2ea
p4r1_grip_2_xy: .word 0xc323268a, 0x44b37960
p4r1_grip_2_z: .word 0x4353bb7c
p4r1_grip_4_xy: .word 0xc3233bd3, 0x44b3a825
p4r1_grip_4_z: .word 0x4350b6f0
p4r1_grip_5_xy: .word 0xc49b1e00, 0x4507b9b7
p4r1_grip_5_z: .word 0x4414ad75
p4r1_grip_6_xy: .word 0xc4980d14, 0x450dc50d
p4r1_grip_6_z: .word 0x44406036
p4r1_regular_dir_xy: .word 0xc29783a6, 0x4414eca8
p4r1_regular_dir_z: .word 0x47434c6d
p4r1_regular_chest_xy: .word 0x412f49b8, 0x449c0ba6
p4r1_regular_chest_z: .word 0xc0ce774f
p4r1_wide_dir_xy: .word 0x443f0ad0, 0x45d0bc26
p4r1_wide_dir_z: .word 0x474189ec
p4r1_wide_chest_xy: .word 0xbf97341a, 0x449dc8a5
p4r1_wide_chest_z: .word 0xc1a3c835
// State at B2CF60 is per capture and scoped to Leon's ordinary handguns.
// Data at B2CF70 is a separate release-published early gyro target.
p4r1_entry_state:
    stp x19,x30,[sp,#-32]!
    str x20,[sp,#16]
    mov x19,x0
    mov x20,x2
    mov w8,#0x503c
    ldrb w8,[x2,x8]
    cbnz w8,p4r1_entry_return
    adrp x8,0xb25000
    ldr x8,[x8,#0xdd0]
    ldr w8,[x8]
    cbnz w8,p4r1_entry_return // the alternate pointer controller has its own axis semantics
    adrp x8,0xb2c000
    add x8,x8,#0xf60
    ldr w9,[x19,#0x1c]
    cbz w9,p4r1_entry_return
    adrp x10,0x1265000
    ldr x10,[x10,#0xa28]
    adrp x11,0x31c000
    add x11,x11,#0xc60
    cmp x10,x11
    b.ne p4r1_entry_gyro
    mov w10,#0x5034
    ldrb w10,[x2,x10]
    cmp w10,#1
    b.eq p4r1_entry_hand
    cmp w10,#2
    b.eq p4r1_entry_hand
    sub w10,w10,#4
    cmp w10,#2
    b.hi p4r1_entry_gyro
p4r1_entry_hand:
    str wzr,[x8,#4]
    str xzr,[x8,#8]
    stlr w9,[x8]
p4r1_entry_gyro:
    add x8,x8,#0x10
    str wzr,[x8,#4]
    str xzr,[x8,#8]
    str xzr,[x8,#0x10]
    str xzr,[x8,#0x18]
    ldr x10,[x19,#0x20]
    ldr w11,[x19,#0x28]
    str x10,[x8,#0x20]
    str w11,[x8,#0x28]
    str wzr,[x8,#0x2c] // source Npad poll epoch; not part of target.xyz
    ldr x10,[x3]
    ldr w11,[x3,#8]
    str x10,[x8,#0x30]
    str w11,[x8,#0x38]
    str wzr,[x8,#0x3c] // native normalized pitch accumulated before init
    stlr w9,[x8]
    mov x0,x19
    mov x2,x20
    bl p4r1_gyro_collect
p4r1_entry_return:
    ldr x20,[sp,#16]
    ldp x19,x30,[sp],#32
    ret

// Native 319020 blends a supplied pitch into the animation's upper FCV.
// Delay only the entry seed while the level draw clip is active, then bring
// it in over the first eight native units of the real ready clip. All real
// stick/gyro contributions remain present in the ORIGINAL input weight.
p4r1_hand_layer:
    adrp x8,0xb2c000
    add x8,x8,#0xf60
    ldar w9,[x8]
    cbz w9,p4r1_layer_vanilla
    adrp x10,0xb2c000
    add x10,x10,#0xd20
    ldar x11,[x10]
    cbz x11,p4r1_layer_vanilla
    ldr w12,[x10,#0x1c]
    cmp w12,w9
    b.ne p4r1_layer_vanilla
    adrp x12,0xb27000
    ldr x12,[x12,#0xdc0]
    cmp x12,x0
    b.ne p4r1_layer_vanilla
    adrp x12,0x31d000
    add x12,x12,#0x6c4
    cmp x30,x12
    b.eq p4r1_layer_selected
    add x12,x12,#0x274
    cmp x30,x12
    b.eq p4r1_layer_selected
    add x12,x12,#0x2f0
    cmp x30,x12
    b.eq p4r1_layer_selected
    adrp x12,0x33e000
    add x12,x12,#0x678
    cmp x30,x12
    b.ne p4r1_layer_vanilla
p4r1_layer_selected:
    ldrh w12,[x11,#0x114]
    cmp w12,#0x600
    b.ne p4r1_layer_vanilla
    ldrh w12,[x11,#0x116]
    ldr s1,[x8,#8]
    fmov s2,#8.0
    fcmp s1,s2
    b.hs p4r1_layer_vanilla
    cmp w12,#1
    b.eq p4r1_layer_ready
    cmp w12,#0x101
    b.ne p4r1_layer_weight
p4r1_layer_ready:
    ldr w12,[x10,#0x18]
    cmp w12,#4
    b.eq p4r1_layer_weight // keep the neutral that was in effect at manual handoff
    adrp x12,0xb2c000
    ldr w12,[x12,#0x7e0]
    ldr w13,[x8,#4]
    cmp w12,w13
    b.eq p4r1_layer_weight
    str w12,[x8,#4]
    ldr w13,[x8,#0xc]
    cbnz w13,p4r1_layer_step
    mov w13,#1
    str w13,[x8,#0xc]
    b p4r1_layer_weight
p4r1_layer_step:
    adrp x12,0xb1a000
    ldr x12,[x12,#0xe08]
    cbz x12,p4r1_layer_vanilla
    ldr s3,[x12,#0xa4]
    fadd s1,s1,s3
    fmin s1,s1,s2
    str s1,[x8,#8]
p4r1_layer_weight:
    fdiv s1,s1,s2
    fadd s2,s1,s1
    fmov s3,#3.0
    fsub s3,s3,s2
    fmul s1,s1,s1
    fmul s1,s1,s3
    fmov s2,#1.0
    fsub s1,s2,s1
    ldr s2,[x10,#0x3c]
    ldr s3,r8_norm_scale
    fmul s2,s2,s3
    fmsub s0,s1,s2,s0
p4r1_layer_vanilla:
    str d8,[sp,#-0x30]!
    b 0x319024
