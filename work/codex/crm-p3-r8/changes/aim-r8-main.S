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
    ldr w8,[sp,#0x68]
    str w8,[x21,#0x1c]
    str w8,[x21,#0x48]
    str wzr,[x21,#0x4c]
    str wzr,[x21,#0xb0]
    str wzr,[x21,#0xac]
    mov w8,#1
    str w8,[x21,#0x18]
    stlr x19,[x21]
    bl r8_capture_valid
    cbnz w0,r8_capture_done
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
r8_min_forward: .word 0x44160000 // 600 in front of the torso
r8_lower_tan: .word 0xbfa14cdc // tan(-.9)
r8_upper_tan: .word 0x3fc75923 // tan(1.0)
r8_control_gain: .word 0x3fab851f // inverse neutral pose gain, 1.34
r8_control_limit: .word 0x3fc90fdb // original normalized +/-1 maps to +/-pi/2
r8_norm_scale: .word 0x3f22f983 // original 2/pi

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
    ldrh w8,[x20,#0x114]
    cmp w8,#0x600
    b.ne r8_weapon_cancel
    ldr w8,[x21,#0x4c]
    cbnz w8,r8_weapon_manual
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
    cmp w8,#2
    b.eq r8_weapon_first_yaw
    cmp w8,#4
    b.eq r8_weapon_rebase
    ldrh w8,[x20,#0x116]
    cmp w8,#0x401
    b.ne r8_weapon_start_rebase
    // Keep the actual moving beam direction from this last native draw
    // frame. This is independent of the original world target after onset.
    bl r8_save_live_ray
    str d0,[x21,#0xa0]
    mov w8,v0.s[2]
    str w8,[x21,#0xa8]
    b r8_weapon_done
r8_weapon_first_yaw:
    mov x0,x20
    mov x1,x19
    mov x2,x21
    mov x3,sp
    bl r8_set_gun_heading
    mov x0,x19
    mov x1,sp
    add x2,sp,#0x10
    bl 0x2e8ef0
    b r8_weapon_full_solution
r8_weapon_start_rebase:
    mov w8,#4
    str w8,[x21,#0x18]
    fmov s0,#5.0
    str s0,[x21,#0x44]
r8_weapon_rebase:
    // At the native ready-clip change its own pitched FCV replaces the
    // level draw FCV. Attenuate a residual against the previous moving beam,
    // rather than adding the initial bend to an already raised gun.
    ldr q0,[sp]
    ldr q1,[sp,#0x10]
    fsub v0.4s,v1.4s,v0.4s
    mov v0.s[3],wzr
    ldr q3,[x21,#0xa0]
    mov v3.s[3],wzr // the fourth word is the live bore epoch
    fmul v4.4s,v0.4s,v0.4s
    faddp v4.4s,v4.4s,v4.4s
    faddp s4,v4.2s
    fsqrt s4,s4
    dup v4.4s,v4.s[0]
    fdiv v0.4s,v0.4s,v4.4s
    fmul v4.4s,v3.4s,v3.4s
    faddp v4.4s,v4.4s,v4.4s
    faddp s4,v4.2s
    fsqrt s4,s4
    dup v4.4s,v4.s[0]
    fdiv v3.4s,v3.4s,v4.4s
    bl r8_weapon_quaternion
    cbz w0,r8_weapon_cancel
    b r8_weapon_have_quaternion
r8_weapon_full_solution:
    mov x0,sp
    add x1,sp,#0x10
    add x2,x23,#0x80
    add x3,x21,#0x20
    add x4,x21,#0x30
    bl r8_solve_point
    cbz w0,r8_weapon_cancel
r8_weapon_have_quaternion:
    stur q17,[x21,#0x58]
    mov x0,x21
    fmov s0,#1.0
    ldr w8,[x21,#0x18]
    cmp w8,#4
    b.ne r8_weapon_set_matrix
    ldr s0,[x21,#0x44]
    fmov s1,#5.0
    fdiv s0,s0,s1
r8_weapon_set_matrix:
    bl r8_quat_matrix
    add x8,x21,#0x50
    stlr x23,[x8]
    ldr w8,[x21,#0x18]
    cmp w8,#4
    b.eq r8_weapon_rebuild
    mov w8,#3
    str w8,[x21,#0x18]
    str wzr,[x21,#0x40]
r8_weapon_rebuild:
    mov w8,#1
    str w8,[x21,#0xb0]
    mov x0,x20
    bl 0x2b4d70
r8_weapon_player_ready:
    str wzr,[x21,#0xb0]
    mov x0,x19
    bl 0x2b4d70
    mov x0,x19
    mov x1,sp
    add x2,sp,#0x10
    bl 0x2e8ef0
    bl r8_save_live_ray
    ldr w8,[x21,#0x18]
    cmp w8,#3
    b.ne r8_weapon_done
    str d0,[x21,#0xa0]
    mov w8,v0.s[2]
    str w8,[x21,#0xa8]
    b r8_weapon_done
r8_weapon_manual:
    ldr w8,[x21,#0x18]
    cmp w8,#2
    b.eq r8_weapon_cancel
    b r8_weapon_done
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

// Native per-bone world multiplication, AFTER the original animated parent
// and local matrices, BEFORE original position propagation to all children.
// Inactive path uses only the displaced x0 output, no flags or FP work.
r8_aim_bone_world:
    adrp x0,0xb2c000
    add x0,x0,#0xd70
    ldar x0,[x0]
    eor x0,x0,x25
    cbnz x0,r8_bone_original
    adrp x0,0xb2c000
    ldr x0,[x0,#0xd20]
    eor x0,x0,x19
    cbnz x0,r8_bone_original
    // Leave the animation solver's intermediate, read/modify/read matrices
    // in native space. Otherwise its IK counter-rotates the arm on frame 2.
    stp x8,x9,[sp,#-32]!
    mrs x0,nzcv
    str x0,[sp,#16]
    adrp x0,0xb2c000
    ldr w8,[x0,#0xdd0] // explicit rebuild; BL may return to a linker island bridge
    cbnz w8,r8_bone_ready
    ldr x8,[sp,#0xe8] // saved LR in original 2B4D70 frame, plus our 32
    adrp x9,0x318000
    add x9,x9,#0x424
    eor x0,x8,x9
    cbz x0,r8_bone_publish
    b r8_bone_not_publish
r8_bone_publish:
    // Ordinary draw-phase frames can use the fixed initial bend. A new
    // native clip/hand-off must be measured in native pose space first.
    adrp x0,0xb2c000
    ldr w8,[x0,#0xd6c]
    cbnz w8,r8_bone_ready
    ldr w8,[x0,#0xd38]
    cmp w8,#3
    b.ne r8_bone_not_publish
    ldrh w8,[x19,#0x116]
    cmp w8,#0x401
    b.ne r8_bone_not_publish
r8_bone_ready:
    ldr x0,[sp,#16]
    msr nzcv,x0
    ldp x8,x9,[sp],#32
    adrp x0,0xb2c000
    add x0,x0,#0xd20
    ldp q16,q17,[x23]
    ldr q18,[x23,#0x20]
    ldp q19,q20,[x0,#0x70]
    ldr q21,[x0,#0x90]
    fmul v22.4s,v16.4s,v19.s[0]
    fmla v22.4s,v17.4s,v19.s[1]
    fmla v22.4s,v18.4s,v19.s[2]
    fmul v23.4s,v16.4s,v20.s[0]
    fmla v23.4s,v17.4s,v20.s[1]
    fmla v23.4s,v18.4s,v20.s[2]
    fmul v24.4s,v16.4s,v21.s[0]
    fmla v24.4s,v17.4s,v21.s[1]
    fmla v24.4s,v18.4s,v21.s[2]
    stp q22,q23,[x23]
    str q24,[x23,#0x20]
    b r8_bone_original
r8_bone_not_publish:
    ldr x0,[sp,#16]
    msr nzcv,x0
    ldp x8,x9,[sp],#32
r8_bone_original:
    mov x0,x23
    b 0x2b4f24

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
    // Signed mapped aim axes and the actual gyro output. Deliberate manual
    // correction cancels world-point acquisition or starts native hand-off.
    ldr w12,[x10,#0x7b8]
    ldr w13,[x10,#0x7bc]
    cmp w12,#0
    cneg w12,w12,mi
    cmp w13,#0
    cneg w13,w13,mi
    orr w12,w12,w13
    cmp w12,#512
    b.hi r8_tick_manual
    ldr w12,[x10,#0x780]
    ldr w13,[x10,#0x784]
    and w12,w12,#0x7fffffff
    and w13,w13,#0x7fffffff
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
    b.eq r8_tick_fade
    ldr w13,[x8,#0x4c]
    cbnz w13,r8_tick_begin_fade
    ldrh w13,[x9,#0x116]
    cmp w13,#0x401
    b.ne r8_tick_begin_fade
    fmov s2,#18.0
    fcmp s1,s2
    b.ls r8_tick_exit
r8_tick_begin_fade:
    mov w12,#4
    str w12,[x8,#0x18]
    fmov s1,#5.0
    str s1,[x8,#0x44]
r8_tick_fade:
    ldr s1,[x8,#0x44]
    fsub s1,s1,s0
    fcmp s1,#0.0
    b.le r8_tick_cancel
    str s1,[x8,#0x44]
    ldr x12,[x8,#0x50]
    cbz x12,r8_tick_exit
    fmov s0,#5.0
    fdiv s0,s1,s0
    mov x0,x8
    b r8_quat_matrix
r8_tick_cancel:
    stlr xzr,[x8]
    str xzr,[x8,#0x50]
    str wzr,[x8,#0x18]
r8_tick_exit:
    ret

// Rotate the native body once for horizontal shoulder/muzzle parallax. Use
// the ACTUAL gun marker and bore, not a per-weapon assumed offset. No later
// frame changes body yaw. Input is P, gun, private state, native ray pair.
r8_set_gun_heading:
    sub sp,sp,#0x60
    stp x19,x20,[sp,#0x20]
    stp x21,x30,[sp,#0x30]
    mov x19,x0
    mov x20,x1
    mov x21,x2
    ldr s0,[x3]
    ldr s1,[x3,#8]
    ldr s2,[x3,#0x10]
    ldr s3,[x3,#0x18]
    fsub s2,s2,s0
    fsub s3,s3,s1
    fmul s4,s2,s2
    fmadd s4,s3,s3,s4
    fmov s5,#1.0
    fcmp s4,s5
    b.lo r8_heading_done
    fsqrt s4,s4
    fdiv s2,s2,s4
    fdiv s3,s3,s4
    ldr s4,[x19,#0xa4]
    ldr s5,[x19,#0xac]
    fsub s0,s0,s4
    fsub s1,s1,s5
    ldr s6,[x21,#0x20]
    ldr s7,[x21,#0x28]
    fsub s6,s6,s4
    fsub s7,s7,s5
    stp s6,s7,[sp]
    fmul s4,s0,s2
    fmadd s4,s1,s3,s4
    fmul s5,s6,s6
    fmadd s5,s7,s7,s5
    fmsub s5,s0,s0,s5
    fmsub s5,s1,s1,s5
    fmadd s5,s4,s4,s5
    fcmp s5,#0.0
    b.le r8_heading_done
    fsqrt s5,s5
    fsub s5,s5,s4
    ldr s4,r8_min_forward
    fcmp s5,s4
    b.lo r8_heading_done
    fmadd s0,s2,s5,s0
    fmadd s1,s3,s5,s1
    bl 0x654090
    str s0,[sp,#8]
    ldp s0,s1,[sp]
    bl 0x654090
    ldr s1,[sp,#8]
    fsub s0,s0,s1
    bl 0x2a6a90
    ldr s1,r8_heading_limit
    fneg s2,s1
    fmax s0,s0,s2
    fmin s0,s0,s1
    str s0,[sp,#0x0c]
    ldr s1,[x19,#0xb4]
    fadd s0,s0,s1
    bl 0x2a6a90
    str s0,[x19,#0xb4]
    // Update just the native player world basis. 2B4D10 would regenerate
    // every animated local FCV from Euler fields and discard the ready pose.
    ldr s0,[sp,#0x0c]
    bl 0x654060
    str s0,[sp,#0x10]
    ldr s0,[sp,#0x0c]
    bl 0x654050
    ldr s1,[sp,#0x10]
    add x8,x19,#0x18
    ldr q2,[x8]
    ldr q3,[x8,#0x20]
    fmul v4.4s,v2.4s,v0.s[0]
    fmla v4.4s,v3.4s,v1.s[0]
    fmul v5.4s,v3.4s,v0.s[0]
    fmls v5.4s,v2.4s,v1.s[0]
    mov v4.s[3],v2.s[3]
    mov v5.s[3],v3.s[3]
    str q4,[x8]
    str q5,[x8,#0x20]
    mov x0,x19
    bl 0x2b4d70
    mov x0,x20
    bl 0x2b4d70
r8_heading_done:
    ldp x19,x20,[sp,#0x20]
    ldp x21,x30,[sp,#0x30]
    add sp,sp,#0x60
    ret
r8_heading_limit: .word 0x3ecccccd // up to 0.4 rad once; normal turn remains available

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
    mov v0.16b,v1.16b
    ldr q3,[x4]
    mov v3.s[3],wzr
r8_weapon_quaternion:
    // Quaternion of the shortest arc mapping the actual muzzle line onto
    // the selected world point around the chest. Native local FCV is intact.
    fmul v4.4s,v0.4s,v3.4s
    faddp v4.4s,v4.4s,v4.4s
    faddp s4,v4.2s
    fmov s5,#1.0
    fadd s4,s4,s5
    fmov s5,#1.25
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
    str w8,[x21,#0xac]
    ret

// A fire FCV can raise the gun immediately even while the old draw FCV
// was still level. Reconcile only the live initial handoff. Let each native
// gun rebuild its true firing pose, then present that same hand to its own
// unaltered ammo, recoil, spread, pellet and damage instructions.
r8_aim_fire_end:
    adrp x8,0xb2c000
    ldr x8,[x8,#0xd20]
    eor x8,x8,x19
    cbnz x8,r8_fire_end_original
    stp x0,x1,[sp,#-32]!
    str x2,[sp,#16]
    ldr x1,[sp,#0xe8]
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
r8_fire_end_saved:
    ldr x2,[sp,#16]
    ldp x0,x1,[sp],#32
r8_fire_end_original:
    ldr w8,[x19,#0xac]
    b 0x2b4f64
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
    add x8,x21,#0x40c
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
    add x4,sp,#0x40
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
    mov w8,#1
    str w8,[x20,#0xb0]
    mov x0,x19
    bl 0x2b4d70
    str wzr,[x20,#0xb0]
    mov x0,x21
    bl 0x2b4d70
    ldr q0,[sp,#0x50]
    ldp q1,q2,[sp,#0x60]
    ldr q3,[sp,#0x80]
    stur q0,[x20,#0x58]
    stp q1,q2,[x20,#0x70]
    str q3,[x20,#0x90]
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
