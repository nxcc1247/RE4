.section .text.gyro_hooks,"ax",%progbits
.p2align 2

.macro entry name
    .global \name
    .hidden \name
    .type \name, %function
\name:
.endm

// Poll after the native pad update. Its result is also the caller's result.
entry crm_motion_after_pad
    stp x19, x30, [sp, #-32]!
    movz x19, #0x5cec
    movk x19, #0x65, lsl #16
    sub x19, x30, x19
    add x16, x19, #0x25f, lsl #12
    add x16, x16, #0x680
    blr x16
    str x0, [sp, #16]
    mov x0, x19
    str x18, [sp, #24]
    bl crm_gyro_sample
    mov x0, x19
    bl crm_knife_body_tick
    ldr x18, [sp, #24]
    ldr x0, [sp, #16]
    ldp x19, x30, [sp], #32
    ret
.size crm_motion_after_pad, .-crm_motion_after_pad

// Aim input is read inside native routines with live integer and SIMD state.
.macro preserve
    sub sp, sp, #688
    stp x0, x1, [sp]
    stp x2, x3, [sp, #16]
    stp x4, x5, [sp, #32]
    stp x6, x7, [sp, #48]
    stp x8, x9, [sp, #64]
    stp x10, x11, [sp, #80]
    stp x12, x13, [sp, #96]
    stp x14, x15, [sp, #112]
    stp x16, x17, [sp, #128]
    mrs x9, nzcv
    mrs x10, fpsr
    stp x9, x10, [sp, #144]
    str x30, [sp, #160]
    stp q0, q1, [sp, #176]
    stp q2, q3, [sp, #208]
    stp q4, q5, [sp, #240]
    stp q6, q7, [sp, #272]
    stp q16, q17, [sp, #304]
    stp q18, q19, [sp, #336]
    stp q20, q21, [sp, #368]
    stp q22, q23, [sp, #400]
    stp q24, q25, [sp, #432]
    stp q26, q27, [sp, #464]
    stp q28, q29, [sp, #496]
    stp q30, q31, [sp, #528]
    stp q8, q9, [sp, #560]
    stp q10, q11, [sp, #592]
    stp q12, q13, [sp, #624]
    stp q14, q15, [sp, #656]
.endm

.macro restore
    ldp q14, q15, [sp, #656]
    ldp q12, q13, [sp, #624]
    ldp q10, q11, [sp, #592]
    ldp q8, q9, [sp, #560]
    ldp q30, q31, [sp, #528]
    ldp q28, q29, [sp, #496]
    ldp q26, q27, [sp, #464]
    ldp q24, q25, [sp, #432]
    ldp q22, q23, [sp, #400]
    ldp q20, q21, [sp, #368]
    ldp q18, q19, [sp, #336]
    ldp q16, q17, [sp, #304]
    ldp q6, q7, [sp, #272]
    ldp q4, q5, [sp, #240]
    ldp q2, q3, [sp, #208]
    ldp q0, q1, [sp, #176]
    ldr x30, [sp, #160]
    ldp x9, x10, [sp, #144]
    msr nzcv, x9
    msr fpsr, x10
    ldp x16, x17, [sp, #128]
    ldp x14, x15, [sp, #112]
    ldp x12, x13, [sp, #96]
    ldp x10, x11, [sp, #80]
    ldp x8, x9, [sp, #64]
    ldp x6, x7, [sp, #48]
    ldp x4, x5, [sp, #32]
    ldp x2, x3, [sp, #16]
    ldp x0, x1, [sp]
    add sp, sp, #688
.endm

.macro aim_source name, input, low, source
entry \name
    preserve
    sub x0, x30, #\low
    sub x0, x0, #0x33e, lsl #12
    mov x1, x19
    mov w2, #\source
    bl crm_apply_aim_motion
    restore
    ldp w9, w10, [\input]
    ret
.size \name, .-\name
.endm

aim_source crm_motion_moving, x20, 0x100, 1
aim_source crm_motion_standing, x21, 0x7c0, 0

// Enter at the game's pitch addition, after its per-weapon stick curve.
.macro native_pitch name, offset, delta, previous, result
entry \name
    sub sp, sp, #32
    str x16, [sp]
    str q16, [sp, #16]
    adrp x16, crm_weapon_pitch_delta
    add x16, x16, :lo12:crm_weapon_pitch_delta
    ldr s16, [x16, #\offset]
    str wzr, [x16, #\offset]
    fadd \delta, \delta, s16
    ldr q16, [sp, #16]
    ldr x16, [sp], #32
    fadd \result, \previous, \delta
    ret
.size \name, .-\name
.endm
native_pitch crm_pitch_moving, 4, s3, s5, s4
native_pitch crm_pitch_standing, 0, s5, s7, s5

entry crm_motion_scope
    ldr x11, [x11, #0xdc0]
    preserve
    sub x0, x30, #0x5f8
    sub x0, x0, #0x15, lsl #12
    mov x1, x19
    mov w2, #2
    bl crm_apply_aim_motion
    restore
    ret
.size crm_motion_scope, .-crm_motion_scope

// Same native draw-turn query in each equipped weapon's raise initializer.
entry crm_weapon_draw_turn
    adrp x0, __module_start
    sub x0, x0, #0xfff, lsl #12
    sub x0, x0, #0xfff, lsl #12
    sub x0, x0, #0x3ba, lsl #12
    mov x1, x19
    b crm_native_draw_turn
.size crm_weapon_draw_turn, .-crm_weapon_draw_turn

entry crm_special_shoulder_draw
    mov x1, x19
    adrp x2, __module_start - 0x23b8000
    b crm_special_shoulder_pitch
.size crm_special_shoulder_draw, .-crm_special_shoulder_draw

// Wep14 clears the two normalized aim samples after applying its draw FCV.
// A scoped attachment or unowned draw still uses the retail clear. Preserve
// NZCV from the cmp at 343b6c for its original b.ne at 343b78.
entry crm_mine_clear_pitch
    adrp x16, crm_mine_pitch_owner
    add x16, x16, :lo12:crm_mine_pitch_owner
    ldr x17, [x16]
    eor x17, x17, x19
    cbnz x17, 1f
    str xzr, [x16]
    ret
1:  str xzr, [x21]
    ret
.size crm_mine_clear_pitch, .-crm_mine_clear_pitch

// Scope construction clears the pitch after building the native local sight
// vector. The regular scope update is the sole owner of both axes afterwards.
entry crm_rifle_scope_entry
    str wzr, [x19, #0x118]
    preserve
    mov x1, x19
    sub x0, x30, #0x140
    sub x0, x0, #0x15, lsl #12
    bl crm_rifle_enter
    restore
    ret
.size crm_rifle_scope_entry, .-crm_rifle_scope_entry

// Preserve all stock event, frame and stack arguments to the animation mixer.
entry crm_gun_raise_mixer
    sub sp, sp, #112
    ldp x9, x10, [sp, #112]
    stp x9, x10, [sp]
    stp x0, x1, [sp, #16]
    stp x2, x3, [sp, #32]
    stp x4, x5, [sp, #48]
    stp x6, x7, [sp, #64]
    stp x19, x30, [sp, #80]
    str x2, [sp, #96]               // native draw before an optional visual substitution
    adrp x0, __module_start
    sub x0, x0, #0xfff, lsl #12
    sub x0, x0, #0xfff, lsl #12
    sub x0, x0, #0x3ba, lsl #12
    add x3, sp, #32
    bl crm_start_gun_raise
    mov x19, x0
    ldp x6, x7, [sp, #64]
    cbz x19, 1f
    and w6, w19, #0xff
1:  ldp x4, x5, [sp, #48]
    ldp x2, x3, [sp, #32]
    ldp x0, x1, [sp, #16]
    bl __module_start - (0x23b8000 - 0x318f50)
    tbz w19, #8, 2f
    ldr x9, [sp, #96]
    ldrh w9, [x9]
    ldr x10, [sp, #24]
    strh w9, [x10, #0x300]          // original time of ready/fire/reload events
2:  ldp x19, x30, [sp, #80]
    add sp, sp, #112
    ret
.size crm_gun_raise_mixer, .-crm_gun_raise_mixer

// At both P.R.L. sites x19 is the live gun and the native part-8 muzzle
// is already resolved. Keep the stock point/vector transform as fallback.
.macro prl_sight name, transform, return_pc, short_flash
entry \name
    stp x2, x30, [sp, #-16]!
    bl __module_start - (0x23b8000 - \transform)
    ldp x2, x30, [sp], #16
    mov x0, x19
.if \short_flash
    add x1, sp, #0x20
.else
    sub x1, x29, #0x60
.endif
    sub x3, x30, #(\return_pc & 0xfff)
    sub x3, x3, #(\return_pc >> 12), lsl #12
    mov w4, #\short_flash
    b crm_prl_sight
.size \name, .-\name
.endm
prl_sight crm_prl_flash_cone, 0x279a30, 0x2d9208, 1
prl_sight crm_prl_beam_axis, 0x279ab0, 0x2d9304, 0

// Inside the early bore solve the muzzle and mutable world target are
// already on the caller's stack. The original next call reads both.
entry crm_raise_sway_target
    mov x3, sp
    add x4, sp, #0x20
    str x30, [sp, #-16]!
    sub x0, x30, #0xaec
    sub x0, x0, #0x4e9, lsl #12
    mov x1, x20
    mov x2, x19
    bl crm_raise_native_sway
    ldr x30, [sp], #16
    mov x0, sp
    ret
.size crm_raise_sway_target, .-crm_raise_sway_target

entry crm_aim_settle_phase
    ldr w8, [x20, #0x4c]
    mov w9, #0x41800000
    cmp w8, w9
    mov w8, #2
    cinc w8, w8, hs
    ret
.size crm_aim_settle_phase, .-crm_aim_settle_phase

entry crm_aim_camera_horizontal
    sub x2, x30, #0xb4c
    sub x2, x2, #0x19, lsl #12
    b crm_aim_camera_basis
.size crm_aim_camera_horizontal, .-crm_aim_camera_horizontal

.macro manual_check name, return_pc, predicate
entry \name
    preserve
    sub x0, x30, #(\return_pc & 0xfff)
    sub x0, x0, #(\return_pc >> 12), lsl #12
    bl \predicate
    cbnz w0, 1f
    restore
    movz x16, #((\return_pc - 0x2b5a68) & 0xffff)
    movk x16, #((\return_pc - 0x2b5a68) >> 16), lsl #16
    sub x16, x30, x16
    br x16
1:
    restore
    mov w0, #1
    ret
.size \name, .-\name
.endm

manual_check crm_motion_manual, 0x5b239c, crm_gyro_aim_active
manual_check crm_motion_calibration_manual, 0x50edac, crm_gyro_manual_input
manual_check crm_motion_view_manual, 0x586bbc, crm_gyro_manual_input

entry crm_camera_lookat_start
    sub x2, x30, #0x680
    sub x2, x2, #0x10, lsl #12
    b crm_lookat_construct
.size crm_camera_lookat_start, .-crm_camera_lookat_start

entry crm_camera_lookat_transition
    sub x2, x30, #0x10
    sub x2, x2, #0x12, lsl #12
    b crm_lookat_interpolate
.size crm_camera_lookat_transition, .-crm_camera_lookat_transition

entry crm_camera_render_view
    sub x1, x30, #0x7c
    sub x1, x1, #0x12, lsl #12
    b crm_camera_render
.size crm_camera_render_view, .-crm_camera_render_view

// The gait dispatcher already checked the active weapon action and snapshot.
// Preserve its walk/run intent in w11 across the shared skeleton check.
entry crm_weapon_gait_hook
    stp x11, x30, [sp, #-16]!
    mov x0, x20
    mov x1, x21
    bl crm_weapon_gait
    cmp w0, #0
    cset w8, eq
    ldp x11, x30, [sp], #16
    ret
.size crm_weapon_gait_hook, .-crm_weapon_gait_hook
