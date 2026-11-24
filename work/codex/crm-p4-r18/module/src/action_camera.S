.section .text.action_camera,"ax",%progbits
.p2align 2

.macro main_base reg, scratch
    adrp \reg, __module_start
    movz \scratch, #0x8000
    movk \scratch, #0x23b, lsl #16
    // 0x023b8000, the verified main-to-module displacement.
    sub \reg, \reg, \scratch
.endm

.global crm_pause_orbit
.hidden crm_pause_orbit
.type crm_pause_orbit,%function
crm_pause_orbit:
    // Input already owns the orbit lock. Options is main-loop routine 6;
    // its substates freeze the scene while the pad continues to be polled.
    // Keep the live orbit only when it still belongs to this player and room.
    sub x16, x30, #0x1df, lsl #12
    sub x16, x16, #0xe1c
    cbz x21, 1f
    ldrb w8, [x21, #0x28]
    cmp w8, #6
    b.ne 1f
    add x9, x16, #0xfff, lsl #12
    add x9, x9, #0x13c, lsl #12
    ldr x9, [x9, #0x398]
    cbz x9, 1f
    ldr x10, [x22, #0x500]
    cmp x9, x10
    b.ne 1f
    add x10, x21, #5, lsl #12
    ldr w10, [x10, #0x20]
    ldr w8, [x22, #0x508]
    cmp w8, w10
    b.ne 1f
    ldr w8, [x22, #0x510]
    tbz w8, #0, 1f
    // The pitch consumer independently invalidates its live sample while
    // Options is open. Let the regular free-camera restore seed it on resume.
    tbnz w8, #1, 2f
    tbz w8, #6, 2f
    orr w8, w8, #4
    str w8, [x22, #0x510]
2:
    // Input scratch is still cleared by the original path before unlock.
    add x16, x16, #0x1e0, lsl #12
    add x16, x16, #0x3f4
    br x16
1:  add x16, x16, #0x275, lsl #12
    add x16, x16, #0xce4
    br x16
.size crm_pause_orbit, .-crm_pause_orbit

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

// The pre-collision shoulder preset validates the owner and session twice.
// Adapt its camera-only identity result to a bound Leon blade.
.global crm_held_frame_identity
.hidden crm_held_frame_identity
.type crm_held_frame_identity, %function
crm_held_frame_identity:
    main_base x16, x8
    add x8, x16, #0xfff, lsl #12
    native_address x8, x8, 0x24f, 0xc50
    ldr x8, [x8]
    tbnz x8, #4, 1f
    tbz x8, #11, 2f
    stp x18, x30, [sp, #-16]!
    native_address x8, x16, 0x63a, 0x7f4
    blr x8
    ldp x18, x30, [sp], #16
    cbz x0, 2f
    ldrb w8, [x0, #0x116]
    cmp w8, #2
    b.hi 2f
    ldr x2, [x0, #0x938]
    main_base x16, x8
    native_address x8, x16, 0xb2c, 0xfc8
    ldp w3, w4, [x8]
    ret
1:  native_address x16, x16, 0x5a1, 0xb28
    br x16
2:  mov x0, xzr
    ret
.size crm_held_frame_identity, .-crm_held_frame_identity
