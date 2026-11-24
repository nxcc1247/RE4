.section .text.red9_grip,"ax",%progbits
.p2align 2
.global crm_red9_grip
.hidden crm_red9_grip
.type crm_red9_grip, %function
crm_red9_grip:
    // This branch is reached only for unsupported Leon handgun slots.
    cmp w9, #3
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
handgun_fire crm_matilda_fire_repeat, 0x328, 0x368
handgun_fire crm_matilda_fire_first, 0x328, 0x4ac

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
    add x14, x14, #5, lsl #12
    ldrb w15, [x14, #0x3c]
    cbnz w15, 1f
    ldrb w15, [x14, #0x34]
    cmp w15, #0x11
    b.eq 3f
    sub w15, w15, #1
    cmp w15, #3
    b.hi 1f
    add x14, x13, #0x31d, lsl #12
    add x14, x14, #0xe60
    cmp x30, x14
    b.eq 2f
    add x14, x14, #0x34            // 31de94, after installing the firing clip
    b 4f
3:  add x14, x13, #0x328, lsl #12
    add x14, x14, #0x22c
    cmp x30, x14
    b.eq 2f
    add x14, x14, #0x2e0           // 32850c, first burst round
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
