.section .text.red9_grip,"ax",%progbits
.p2align 2
// getPartsPtr(2) in the retail model is the joint originally saved by
// the aim solver. A model can be replaced without replacing its player or
// weapon. Compare against the current joint before reading the saved pivot.
.macro current_chest name, model, state, joint, resume
.global \name
.hidden \name
\name:
    ldr \joint, [\state, #0x50]
    cbz \joint, 3f
    stp x9, x10, [sp, #-16]!
    ldrb w10, [\model, #0x11a]
    sub w10, w10, #3
    tbnz w10, #31, 2f
    ldr x9, [\model, #0x108]
    cbz x9, 2f
    ldrb w10, [\model, #9]
    tbnz w10, #5, 1f
    ldr x9, [x9, #0x108]
    cbz x9, 2f
    ldr x9, [x9, #0x108]
    b 4f
1:  add x9, x9, #0x3e0
4:  eor x9, x9, \joint
    cbz x9, 5f
2:  mov \joint, xzr
5:  ldp x9, x10, [sp], #16
3:  b __module_start - (0x23b8000 - \resume)
.endm
current_chest crm_aim_chest, x0, x1, x3, 0x4fc918
current_chest crm_recoil_chest, x19, x21, x8, 0x5472bc
current_chest crm_fire_chest, x19, x20, x22, 0x5527c8

.global crm_aim_next_joint
.hidden crm_aim_next_joint
crm_aim_next_joint:
    ldrb w7, [x0, #9]
    tbz w7, #5, 1f
    add x4, x4, #0x1f0
    b __module_start - (0x23b8000 - 0x501d78)
1:  ldr x4, [x4, #0x108]
    b __module_start - (0x23b8000 - 0x501d78)

// These are leaf entries in older solver islands. Preserve the game's return
// address and all live registers except for the result of the replaced load.
.macro view_gun_rig name, result, resume
.global \name
.hidden \name
\name:
    stp x8, x20, [sp, #-32]!
    str x30, [sp, #16]
    mov x20, x23
    bl crm_gun_rig_gate
    mov \result, w8
    ldr x30, [sp, #16]
.ifc \result,w8
    ldr x20, [sp, #8]
    add sp, sp, #32
.else
    ldp x8, x20, [sp], #32
.endif
    b __module_start - (0x23b8000 - \resume)
.endm
view_gun_rig crm_gun_view_measure_rig, w12, 0x587084
view_gun_rig crm_gun_early_view_rig, w8, 0x5af488

.global crm_ready_grip_source
.hidden crm_ready_grip_source
crm_ready_grip_source:
    // The legacy table contains coordinates measured from Leon's own FCVs.
    // Other rigs use the caller's native gun matrix and chest joint instead.
    stp x0, x1, [sp, #-32]!
    stp x8, x30, [sp, #16]
    mov x0, x8
    bl crm_has_calibrated_grip
    mov w9, w0
    ldp x8, x30, [sp, #16]
    ldp x0, x1, [sp], #32
    cbz w9, 1f
    b __module_start - (0x23b8000 - 0x55a288)
1:  mov w0, wzr
    ret

.global crm_red9_grip
.hidden crm_red9_grip
.type crm_red9_grip, %function
crm_red9_grip:
    // The seventh comparison in the verified grip table replaces its final
    // conditional branch. Keep the original slot-six calibration intact.
    b.ne 2f
    b __module_start - (0x23b8000 - 0x55c498)
2:  cmp w9, #3
    b.eq 1f
    mov w0, wzr
    ret
1:
    adr x16, .Lred9_reference
    ldr d0, [x16]
    ldr s1, [x16, #8]
    ldr d2, [x16, #16]
    ldr s3, [x16, #24]
    ldr d4, [x16, #32]
    ldr s5, [x16, #40]
    // Join the existing ready-grip transform with the native x0/x1 arguments.
    adrp x16, __module_start
    movz x17, #0xb5ac
    movk x17, #0x1e5, lsl #16
    sub x16, x16, x17
    br x16
.size crm_red9_grip, .-crm_red9_grip

// The TMP publishes its first beam in ready substate 0 or 4, before its
// pitched ready clip has finished blending. A manual-input flag here would
// cancel the draw solve and briefly publish the level muzzle from that clip.
// The caller already checked the player, equipped gun, room and aim button.
// Keep processing real stick/gyro input; delay only the calibration handoff.
.global crm_machine_draw_manual
.hidden crm_machine_draw_manual
crm_machine_draw_manual:
    adrp x16, __module_start - (0x23b8000 - 0x1265000)
    ldr x16, [x16, #0xa28]
    adrp x17, __module_start - (0x23b8000 - 0x327000)
    add x17, x17, #0xf0
    cmp x16, x17
    b.ne 1f
    add x16, x11, #5, lsl #12
    ldrb w16, [x16, #0x34]
    cmp w16, #0x11             // Slot 17 belongs to Wep17; reject a stale TMP handoff
    b.eq 1f
    ldrb w16, [x9, #0x116]
    cmp w16, #2
    b.hs 1f                   // fire, reload and other actions
    ldr w16, [x8, #0x18]
    cmp w16, #3
    b.lo 2f                   // capture or first visible beam
    b.hi 1f                   // already using relative aim
    ldrh w16, [x9, #0x116]
    cmp w16, #0x101
    b.ne 2f
    ldrb w16, [x9, #0x309]
    cbnz w16, 2f              // native ready mixer still active
1:  str w12, [x8, #0x4c]
2:  b __module_start - (0x23b8000 - 0x519d18)

// Only the ready controller's PlWepLockRand call uses the reduced idle
// increments. Fire and all other users retain the weapon's original copy.
.global crm_machine_sway_copy
.hidden crm_machine_sway_copy
crm_machine_sway_copy:
    stp w8, w9, [x22, #0x10]
    adrp x16, __module_start - (0x23b8000 - 0x33e000)
    add x16, x16, #0x5f0
    eor x16, x16, x30
    cbnz x16, 1f
    cbnz w1, 1f                  // native acquisition and impulse paths
    adrp x16, __module_start - (0x23b8000 - 0x1265000)
    ldr x16, [x16, #0xa28]
    adrp x17, __module_start - (0x23b8000 - 0x327000)
    add x17, x17, #0xf0
    eor x16, x16, x17
    cbnz x16, 1f
    stp x0, x1, [sp, #-32]!
    stp x9, x30, [sp, #16]
    adrp x1, __module_start - 0x23b8000
    add x2, x22, #8
    mov x3, x19
    mov x4, x20
    bl crm_machine_held_sway
    ldr w8, [x22, #0x10]         // PlWepLockRand keeps this value across fractional ticks
    ldp x9, x30, [sp, #16]
    ldp x0, x1, [sp], #32
1:  b __module_start - (0x23b8000 - 0x33ecb0)

// A strong stick or gyro input can request relative aiming on the very
// first laser frame. Sample the changing bore until the native ready blend
// finishes; locking the preceding pose makes the torso lurch one frame later.
// The input producer, camera and native weapon controller run every frame.
.macro ready_blend player, active
    ldrh w17, [\player, #0x116]
    sub w17, w17, #0x101
    cbnz w17, .Lother_motion\@
    ldrb w17, [\player, #0x309]
    cbnz w17, \active
.Lother_motion\@:
.endm

.global crm_ready_blend_handoff
.hidden crm_ready_blend_handoff
crm_ready_blend_handoff:
    ready_blend x9, 3f
    adrp x16, __module_start
    movz x17, #0x8000
    movk x17, #0x23b, lsl #16
    sub x16, x16, x17
    cbz w13, 2f
    add x16, x16, #0x51e, lsl #12
    add x16, x16, #0x1d4      // r9_begin_relative
    br x16
2:  add x16, x16, #0x51d, lsl #12
    add x16, x16, #0xbb8      // original no-input calibration timer
    br x16
3:  ret

// The first-beam hand-layer check already accepted its own capture. At its
// cancel tail only, permit an ordinary gun's separately owned aim capture to
// finish blending when manual input has already arrived. Stale tickets, other
// controllers and unrelated poses take the original cancel branch.
.global crm_ready_blend_first_beam
.hidden crm_ready_blend_first_beam
crm_ready_blend_first_beam:
    ldr w16, [x21, #0x1c]     // original pose-state serial
    cbz w16, 2f
    ldr w17, [x21, #0x250]    // ordinary aim producer at main+B2CF70
    eor w17, w17, w16
    cbnz w17, 2f
    ready_blend x20, 1f
2:  sub x16, x21, #0xb2c, lsl #12
    sub x16, x16, #0xd20
    add x16, x16, #0x4fb, lsl #12
    add x16, x16, #0x264      // r8_weapon_cancel
    br x16
1:  sub x16, x21, #0xb2c, lsl #12
    sub x16, x16, #0xd20
    add x16, x16, #0x4e2, lsl #12
    add x16, x16, #0xd08      // r9_solve_native
    br x16

// The two matched Ada holster assets raise the muzzle late in the draw.
.global crm_handgun_warm_weight
.hidden crm_handgun_warm_weight
crm_handgun_warm_weight:
    adrp x8, crm_handgun_draw
    add x8, x8, :lo12:crm_handgun_draw
    ldp x9, x10, [x8]
    cmp x9, x19
    ccmp x10, x21, #0, eq
    b.ne 1f
    ldr w9, [x8, #16]
    ldr w10, [x20, #0x1c]
    cmp w9, w10
    b.ne 1f
    fmov s1, #0.25
    fsub s0, s0, s1
    fmov s1, wzr
    fmax s0, s0, s1
    fmov s1, #0.75
    fdiv s0, s0, s1
1:  fadd s1, s0, s0
    ret

.section .text.handgun_ray,"ax",%progbits
.p2align 2
.global crm_handgun_laser
.hidden crm_handgun_laser
.type crm_handgun_laser, %function
crm_handgun_laser:
    sub x3, x30, #0x7b8
    sub x3, x3, #0x2e8, lsl #12
    b crm_handgun_laser_ray
.size crm_handgun_laser, .-crm_handgun_laser

// Native model-update epilogue, after the mod's final firing-pose pass.
// Skip every model except the equipped gun before entering the C helper.
.global crm_flash_gun_update
.hidden crm_flash_gun_update
crm_flash_gun_update:
    str w8, [x19, #0x2b0]
    sub x16, x30, #0xf68
    sub x16, x16, #0x2b4, lsl #12
    movz x17, #0xb000
    movk x17, #0x113, lsl #16
    add x17, x16, x17
    ldr x17, [x17, #0x398]
    cbz x17, 1f
    ldr x8, [x17, #0x938]
    cbz x8, 1f
    ldr x8, [x8, #0x38]
    cmp x8, x19
    b.ne 1f
    stp x0, x30, [sp, #-16]!
    mov x0, x19
    mov x1, x17
    mov x2, x16
    bl crm_gun_effect_pose
    ldp x0, x30, [sp], #16
1:  ret

.global crm_weapon_effect_sequence
.hidden crm_weapon_effect_sequence
crm_weapon_effect_sequence:
    sub x16, x30, #0xe14
    sub x16, x16, #0x1f7, lsl #12
    stp x16, x30, [sp, #-32]!
    add x17, x16, #0x8d000
    add x17, x17, #0x470
    blr x17
    cmn w25, #1                  // whole gun as parent, no extra world transforms
    b.ne 1f
    cbnz x24, 1f
    cbnz x23, 1f
    str x0, [sp, #16]
    mov x1, x26                   // native EstSet's retained parent model
    mov w2, w22                   // loaded effect bank and sequence variant
    mov w3, w21
    mov w4, w19
    ldr x5, [sp]
    bl crm_flash_sequence
    ldr x0, [sp, #16]
1:  ldp x16, x30, [sp], #32
    ret

// Accept Wep17 at the four ordinary aiming camera comparisons without
// replacing the gameplay dispatcher or touching the native burst counter.
.macro matilda_camera name, reference, resume
.global \name
.hidden \name
\name:
    cmp x8, \reference
    b.eq 1f
    stp x16, x17, [sp, #-16]!
    adrp x16, __module_start - (0x23b8000 - 0x345000)
    add x16, x16, #0x2d0
    cmp x8, x16
    mov w17, #17
    b.eq 4f
    adrp x16, __module_start - (0x23b8000 - 0x321000)
    add x16, x16, #0x2e0
    cmp x8, x16
    b.ne 2f
    mov w17, #46
4:  adrp x16, __module_start - (0x23b8000 - 0xb1a000)
    ldr x16, [x16, #0xe08]
    cbz x16, 3f
    add x16, x16, #5, lsl #12
    ldrb w16, [x16, #0x34]
    cmp w16, w17
    b 2f
3:  cmp x16, #1
2:  ldp x16, x17, [sp], #16
1:  b __module_start - (0x23b8000 - \resume)
.endm
matilda_camera crm_matilda_camera_class, x9, 0x26b99c
matilda_camera crm_matilda_press_class, x9, 0x34951c
matilda_camera crm_matilda_lower_class, x10, 0x34f478
matilda_camera crm_matilda_capture_class, x9, 0x3ccca8

.global crm_matilda_raise
.hidden crm_matilda_raise
crm_matilda_raise:
    mov x2, x0
    mov x1, x19
    sub x0, x30, #0xf40
    sub x0, x0, #0x345, lsl #12
    b crm_matilda_draw_pitch

.macro handgun_fire name, page, low
.global \name
.hidden \name
.type \name, %function
\name:
    sub x5, x30, #\low
    sub x5, x5, #\page, lsl #12
    b crm_handgun_fire_ray
.size \name, .-\name
.endm

handgun_fire crm_handgun_fire, 0x31d, 0xfe8

.macro tmp_spread name, low, repeat
.global \name
.hidden \name
.type \name, %function
\name:
    sub x3, x30, #\low
    sub x3, x3, #0x328, lsl #12
    mov x4, x19
    mov w5, #\repeat
    b crm_tmp_spread_ray
.size \name, .-\name
.endm

tmp_spread crm_tmp_spread_repeat, 0x2c8, 1
tmp_spread crm_tmp_spread_first, 0x3fc, 0

.global crm_matilda_spread
.hidden crm_matilda_spread
crm_matilda_spread:
    sub x3, x30, #0xf40
    sub x3, x3, #0x346, lsl #12
    mov x4, x19
    mov w5, #2
    b crm_tmp_spread_ray

.global crm_tmp_fire_pose
.hidden crm_tmp_fire_pose
.type crm_tmp_fire_pose, %function
crm_tmp_fire_pose:
    stp x0, x1, [sp, #-32]!
    stp x18, x30, [sp, #16]
    sub x2, x30, #0xfb8
    sub x2, x2, #0x655, lsl #12
    bl crm_tmp_keep_held_pose
    mov w16, w0
    ldp x18, x30, [sp, #16]
    ldp x0, x1, [sp], #32
    cbnz w16, 1f
    sub x16, x30, #0xfb8
    sub x16, x16, #0x655, lsl #12
    add x16, x16, #0x54f, lsl #12
    add x16, x16, #0xf34
    br x16
1:
    ret
.size crm_tmp_fire_pose, .-crm_tmp_fire_pose

// The ready mixer removes the unblended entry seed from its live weight.
// The first fire sample must use the very same weight, before it advances
// the firing clip. A later render-only correction cannot repair the pelvis.
.global crm_handgun_fire_layer
.hidden crm_handgun_fire_layer
.type crm_handgun_fire_layer, %function
crm_handgun_fire_layer:
    sub x13, x12, #0x678
    sub x13, x13, #0x33e, lsl #12
    b.eq 2f                          // original shared aim-layer caller
    add x14, x13, #0xb1a, lsl #12
    ldr x14, [x14, #0xe08]
    cbz x14, 1f
    // Use the same playable rig check as the draw and preserve the
    // in-flight mixer (x8) and the original elevation argument (s0).
    stp x8, x20, [sp, #-48]!
    str q0, [sp, #16]
    str x30, [sp, #32]
    mov x20, x14
    bl crm_gun_rig_gate
    mov w15, w8
    ldr x30, [sp, #32]
    ldr q0, [sp, #16]
    ldp x8, x20, [sp], #48
    cbnz w15, 1f
    add x14, x14, #5, lsl #12
    ldrb w15, [x14, #0x34]
    cmp w15, #0x11
    b.eq 3f
    add x14, x13, #0xfff, lsl #12
    add x14, x14, #0x266, lsl #12
    ldr x15, [x14, #0xa28]          // active PlWepMove controller
    add x14, x13, #0x31c, lsl #12
    add x14, x14, #0xc60
    cmp x15, x14
    b.ne 1f
    add x14, x13, #0x31d, lsl #12
    add x14, x14, #0xe60
    cmp x30, x14
    b.eq 2f
    add x14, x14, #0x34            // 31de94, after installing the firing clip
    b 4f
3:  add x14, x13, #0xfff, lsl #12
    add x14, x14, #0x266, lsl #12
    ldr x15, [x14, #0xa28]
    add x14, x13, #0x345, lsl #12
    add x14, x14, #0x2d0
    cmp x15, x14
    b.ne 1f
    add x14, x13, #0x346, lsl #12
    add x14, x14, #0xe54           // after Matilda's firing clip is installed
    cmp x30, x14
    b.eq 2f
    add x14, x14, #0x34            // after its native burst clock advances
4:  cmp x30, x14
    b.eq 2f
1:  add x14, x13, #0x578, lsl #12
    add x14, x14, #0xfe8
    br x14
2:  add x14, x13, #0x571, lsl #12
    add x14, x14, #0x508
    br x14
.size crm_handgun_fire_layer, .-crm_handgun_fire_layer

.section .rodata.red9_grip,"a",%progbits
.p2align 3
.Lred9_reference:
    // Player-space muzzle, 50 m ray and chest pivot from Red9's ready clip.
    .float -186.0, 1512.6, 277.2, 0.0
    .float -111.7, 1407.6, 49979.8, 0.0
    .float 10.4, 1247.3, -6.5
