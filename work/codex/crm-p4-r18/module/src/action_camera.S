.section .text.action_camera,"ax",%progbits
.p2align 2

.macro main_base reg, scratch
    adrp \reg, __module_start
    movz \scratch, #0x8000
    movk \scratch, #0x23b, lsl #16
    // 0x023b8000, the verified main-to-module displacement.
    sub \reg, \reg, \scratch
.endm

.macro native_address reg, main, page, low
    add \reg, \main, #\page, lsl #12
    add \reg, \reg, #\low
.endm

.global crm_action_observe_hook
.hidden crm_action_observe_hook
.type crm_action_observe_hook, %function
crm_action_observe_hook:
    stp x18, x30, [sp, #-176]!
    stp x0, x1, [sp, #16]
    stp x2, x3, [sp, #32]
    stp q0, q1, [sp, #48]
    stp q2, q3, [sp, #80]
    stp q4, q5, [sp, #112]
    stp q6, q7, [sp, #144]
    main_base x4, x16
    bl crm_action_camera_observe
    ldp q6, q7, [sp, #144]
    ldp q4, q5, [sp, #112]
    ldp q2, q3, [sp, #80]
    ldp q0, q1, [sp, #48]
    ldp x2, x3, [sp, #32]
    ldp x0, x1, [sp, #16]
    ldp x18, x30, [sp], #176
    main_base x16, x17
    native_address x16, x16, 0x5dc, 0x304
    br x16
.size crm_action_observe_hook, .-crm_action_observe_hook

.global crm_action_resume_hook
.hidden crm_action_resume_hook
.type crm_action_resume_hook, %function
crm_action_resume_hook:
    stp x18, x30, [sp, #-16]!
    main_base x16, x17
    native_address x16, x16, 0x5ee, 0x4c4
    blr x16
    mov x0, x26
    mov x1, x25
    main_base x2, x16
    bl crm_action_camera_resume
    ldp x18, x30, [sp], #16
    ret
.size crm_action_resume_hook, .-crm_action_resume_hook

.global crm_action_ease_hook
.hidden crm_action_ease_hook
.type crm_action_ease_hook, %function
crm_action_ease_hook:
    stp x18, x30, [sp, #-64]!
    stp x0, x1, [sp, #16]
    stp x2, x3, [sp, #32]
    str q0, [sp, #48]
    main_base x1, x16
    bl crm_action_camera_follow
    ldr q0, [sp, #48]
    ldp x2, x3, [sp, #32]
    ldp x0, x1, [sp, #16]
    ldp x18, x30, [sp], #64
    main_base x16, x17
    native_address x16, x16, 0x24c, 0xde4
    br x16
.size crm_action_ease_hook, .-crm_action_ease_hook

.global crm_knife_lower_hook
.hidden crm_knife_lower_hook
.type crm_knife_lower_hook, %function
crm_knife_lower_hook:
    ldr w3, [sp, #0x38]       // actual right-stick update on this render
    stp x18, x30, [sp, #-16]!
    main_base x0, x16
    mov x1, x21
    mov x2, x22
    fmov s0, s12
    bl crm_knife_lower_pitch
    fmov s12, s0
    mov w8, #0x6666
    movk w8, #0x3fc6, lsl #16
    fmov s0, w8              // replay the original optical pitch limit
    ldp x18, x30, [sp], #16
    ret
.size crm_knife_lower_hook, .-crm_knife_lower_hook

// Read both outputs from the installed mapped-stick helper. Return 1 for
// neutral, 2 for a horizontal pan, and 3 for active vertical input.
.section .text.action_camera,"ax",%progbits
.p2align 2
.global crm_knife_stick_mode
.hidden crm_knife_stick_mode
.type crm_knife_stick_mode, %function
crm_knife_stick_mode:
    stp x29, x30, [sp, #-16]!
    str x1, [sp, #-16]!
    blr x0
    ldr x1, [sp], #16
    str s1, [x1]
    ldp x29, x30, [sp], #16
    cbnz w0, 1f
    mov w0, #1
    ret
1:  fcmp s1, #0.0
    mov w0, #2
    mov w8, #3
    csel w0, w0, w8, eq
    ret
.size crm_knife_stick_mode, .-crm_knife_stick_mode
