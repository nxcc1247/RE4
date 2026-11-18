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

.section .rodata.red9_grip,"a",%progbits
.p2align 3
.Lred9_reference:
    // Player-space muzzle, 50 m ray and chest pivot from Red9's ready clip.
    .float -186.0, 1512.6, 277.2, 0.0
    .float -111.7, 1407.6, 49979.8, 0.0
    .float 10.4, 1247.3, -6.5
