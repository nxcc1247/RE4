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

.global crm_red9_laser
.hidden crm_red9_laser
.type crm_red9_laser, %function
crm_red9_laser:
    sub x3, x30, #0x7b8
    sub x3, x3, #0x2e8, lsl #12
    b crm_red9_laser_ray
.size crm_red9_laser, .-crm_red9_laser

.global crm_red9_fire
.hidden crm_red9_fire
.type crm_red9_fire, %function
crm_red9_fire:
    sub x5, x30, #0xfe8
    sub x5, x5, #0x31d, lsl #12
    b crm_red9_fire_ray
.size crm_red9_fire, .-crm_red9_fire

.section .rodata.red9_grip,"a",%progbits
.p2align 3
.Lred9_reference:
    // Player-space muzzle, 50 m ray and chest pivot from Red9's ready clip.
    .float -186.0, 1512.6, 277.2, 0.0
    .float -111.7, 1407.6, 49979.8, 0.0
    .float 10.4, 1247.3, -6.5
