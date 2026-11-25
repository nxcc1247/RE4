.section .text.knife_draw,"ax",%progbits
.p2align 2
.global crm_knife_capture_point
.hidden crm_knife_capture_point
.type crm_knife_capture_point, %function
crm_knife_capture_point:
    // The native frame has the direction of the previous displayed ray and
    // its distant point. A steep ground hit can be underneath or behind Leon.
    ldr s7, [sp, #0x34]
    fmov s6, #-0.5
    fcmp s7, s6
    b.ge 1f
    ldr q0, [sp, #0x20]
1:
    str q0, [sp, #0x20]
    ret
.size crm_knife_capture_point, .-crm_knife_capture_point

.global crm_knife_capture_yaw
.hidden crm_knife_capture_yaw
.type crm_knife_capture_yaw, %function
crm_knife_capture_yaw:
    ldr s7, [sp, #0x34]
    fmov s6, #-0.5
    fcmp s7, s6
    b.ge 1f
    ldr s0, [sp, #0x30]
    ldr s1, [sp, #0x38]
1:
    stp x18, x30, [sp, #-32]!
    sub x0, x30, #0xe48
    sub x0, x0, #0x600, lsl #12
    str x0, [sp, #16]
    add x16, x0, #0x654, lsl #12
    add x16, x16, #0x90
    blr x16
    ldr x0, [sp, #16]
    mov x1, x19
    bl crm_knife_body_seed
    ldp x18, x30, [sp], #32
    ret
.size crm_knife_capture_yaw, .-crm_knife_capture_yaw

// The legacy free-look PAD pair can be neutral during a held knife. Use
// the confirmed Npad right stick under either native route. Route 2 is
// also selected by the game itself on knife entry with standard controls.
// Apply the shared radial curve and the user's vertical inversion.
.global crm_knife_stick_y
.hidden crm_knife_stick_y
.type crm_knife_stick_y, %function
crm_knife_stick_y:
    mov w1, #1
    b crm_aim_stick_axis
.size crm_knife_stick_y, .-crm_knife_stick_y

.global crm_aim_stick_axis
.hidden crm_aim_stick_axis
.type crm_aim_stick_axis, %function
crm_aim_stick_axis:
    stp x19, x30, [sp, #-32]!
    str w1, [sp, #16]
    mov x19, x0
    add x8, x19, #0xb2c, lsl #12
    add x8, x8, #0xc00
    ldar x9, [x8]
    cbz x9, 2f
    ldr x10, [x8, #0x10]
    cbz x10, 2f
    ldr w11, [x8, #0x28]
    cmp w11, #1
    b.ne 2f
    add x12, x8, #0xc0
    ldar w11, [x12]
    cbz w11, 2f
    ldr w13, [x8, #0xe8]
    cmp w13, w11
    b.ne 2f
    ldr w15, [x8, #0xc4]
    sub w13, w15, #1
    cmp w13, #1
    b.hi 2f
    ldr x14, [x8, #0xd8]
    dmb ishld
    ldar x13, [x8]
    cmp x13, x9
    b.ne 2f
    ldr x13, [x8, #0x10]
    cmp x13, x10
    b.ne 2f
    ldr w13, [x8, #0xc4]
    cmp w13, w15
    b.ne 2f
    ldr w13, [x8, #0x28]
    cmp w13, #1
    b.ne 2f
    ldar w13, [x12]
    cmp w11, w13
    b.ne 2f
    ldr w13, [x8, #0xe8]
    cmp w11, w13
    b.ne 2f
    mov w8, w14
    lsr x9, x14, #32
    mov w10, #32767
    add x16, x19, #0x2a5, lsl #12
    add x16, x16, #0xcf8
    blr x16
    ldr w8, [sp, #16]
    cbz w8, 1f
    fmov s0, s1
    add x8, x19, #0xb1a, lsl #12
    ldr x8, [x8, #0xe10]
    cbz x8, 1f
    ldr w8, [x8]
    tbz w8, #31, 1f
    fneg s0, s0
1:  ldp x19, x30, [sp], #32
    ret
2:  fmov s0, wzr
    b 1b
.size crm_aim_stick_axis, .-crm_aim_stick_axis

// Seed the two optical vectors from the preceding rendered frame. Preserve
// the native snapshot at caller SP+0x50 for all three race checks.
.global crm_gun_capture_view
.hidden crm_gun_capture_view
.type crm_gun_capture_view, %function
crm_gun_capture_view:
    ldur q1, [sp, #0x5c]
    stp x18, x30, [sp, #-48]!
    str q0, [sp, #16]
    stur q1, [sp, #28]
    add x2, sp, #16
    mov x0, x19
    mov x1, x20
    sub x3, x30, #0x5cc
    sub x3, x3, #0x3d9, lsl #12
    bl crm_gun_entry_seed
    ldr q0, [sp, #16]
    ldur q1, [sp, #28]
    ldp x18, x30, [sp], #48
    ret
.size crm_gun_capture_view, .-crm_gun_capture_view

// The capture and hand-layer setup both retain the current game in x20.
// Keep their live arguments while replacing the original actor-byte test.
.macro rig_gate name, predicate
.global \name
.hidden \name
.type \name, %function
\name:
    // Both sites replace a byte test in an existing function. Preserve
    // integer temporaries and flags across the C predicate as well as args.
    stp x0, x1, [sp, #-160]!
    stp x2, x3, [sp, #16]
    stp x4, x5, [sp, #32]
    stp x6, x7, [sp, #48]
    stp x9, x10, [sp, #64]
    stp x11, x12, [sp, #80]
    stp x13, x14, [sp, #96]
    stp x15, x16, [sp, #112]
    stp x17, x30, [sp, #128]
    mrs x17, nzcv
    str x17, [sp, #144]
    mov x0, x20
    bl \predicate
    eor w8, w0, #1
    ldr x17, [sp, #144]
    msr nzcv, x17
    ldp x17, x30, [sp, #128]
    ldp x15, x16, [sp, #112]
    ldp x13, x14, [sp, #96]
    ldp x11, x12, [sp, #80]
    ldp x9, x10, [sp, #64]
    ldp x6, x7, [sp, #48]
    ldp x4, x5, [sp, #32]
    ldp x2, x3, [sp, #16]
    ldp x0, x1, [sp], #160
    ret
.size \name, .-\name
.endm

rig_gate crm_gun_rig_gate, crm_gun_playable_rig
rig_gate crm_knife_rig_gate, crm_knife_playable_rig

// Legacy knife capture, ticket validation and button classification are leaf
// routines. Tail-enter from their old rig loads and retain their incoming LR.
.macro knife_rig name, source, result, page, offset
.global \name
.hidden \name
.type \name, %function
\name:
    stp x8, x20, [sp, #-32]!
    str x30, [sp, #16]
    mov x20, \source
    bl crm_knife_rig_gate
    mov \result, w8
    ldr x30, [sp, #16]
.ifc \result,w8
    ldr x20, [sp, #8]
    add sp, sp, #32
.else
    ldp x8, x20, [sp], #32
.endif
    adrp x16, __module_start
    sub x16, x16, #0xc00, lsl #12
    sub x16, x16, #0xc00, lsl #12
    sub x16, x16, #0xbb8, lsl #12
    add x16, x16, #\page, lsl #12
    add x16, x16, #\offset
    br x16
.size \name, .-\name
.endm

knife_rig crm_knife_capture_rig, x20, w8, 0x60d, 0xf2c
knife_rig crm_knife_bound_rig, x8, w9, 0x619, 0xcbc
knife_rig crm_knife_press_rig, x8, w9, 0x632, 0x95c

.global crm_gun_near_contact
.hidden crm_gun_near_contact
.type crm_gun_near_contact, %function
crm_gun_near_contact:
    stp x18, x30, [sp, #-16]!
    bl crm_gun_rig_gate
    ldp x18, x30, [sp], #16
    cbnz w8, 1f
    // The eye can see a wall behind the muzzle. Keep its heading using
    // the existing far target; bullets still use the game's collision.
    ret
1:  // Resume the native invalid-contact exit for the other characters.
    sub x16, x30, #0x5b8
    add x16, x16, #0x3a, lsl #12
    add x16, x16, #0x224
    br x16
.size crm_gun_near_contact, .-crm_gun_near_contact

// Preserve the draw's event track and duration. Blend elevation using a
// compatible set of clips from the current character's motion archive.
.global crm_knife_draw_tracks
.hidden crm_knife_draw_tracks
.type crm_knife_draw_tracks, %function
crm_knife_draw_tracks:
    mov x4, x2
    strh wzr, [sp, #12]         // unused halfword after the two mixer arguments
    sub x9, x30, #0xc0
    sub x9, x9, #0x320, lsl #12
    add x10, x9, #0xb2c, lsl #12
    add x11, x10, #0xfc0
    ldar x12, [x11]
    cmp x12, x19
    b.ne 1f
    ldr w12, [x11, #0x14]
    cmp w12, #2                 // just accepted by this draw's FCV initializer
    b.ne 1f
    add x9, x9, #0xb1a, lsl #12
    ldr x9, [x9, #0xe08]
    cbz x9, 1f
    stp x8, x20, [sp, #-32]!
    str x30, [sp, #16]
    mov x20, x9
    bl crm_knife_rig_gate
    mov w12, w8
    ldr x30, [sp, #16]
    ldp x8, x20, [sp], #32
    cbnz w12, 1f
    mov w12, #0x5020
    ldr w12, [x9, x12]
    ldr w13, [x11, #8]
    cmp w12, w13
    b.ne 1f
    ldr w12, [x10, #0xc4c]
    ldr w13, [x11, #12]
    cmp w12, w13
    b.ne 1f
    ldr w12, [x10, #0x7e0]
    ldr w13, [x11, #16]
    sub w12, w12, w13
    cmp w12, #4
    b.hi 1f
    ldr x9, [x9, #0x70]
    cbz x9, 1f
    // The native draw and ready use the current actor's motion archive.
    // Leave alternate weapon-specific draw/event pairs on their own tracks.
    ldp w10, w11, [x9, #0x8c]
    add x10, x9, x10
    add x11, x9, x11
    cmp x10, x2
    ccmp x11, x5, #0, eq
    b.ne 1f
    // The mixer's neutral track defines the channel layout. Leon's draw
    // matches his neutral ready layout. Ada's draw has a different channel
    // count and encoding; pairing it with her ready elevation tracks can
    // stretch the forearm even on the subsequent held pose.
    ldr w12, [x9, #0x204]
    cbz w12, 1f
    add x12, x9, x12
    ldrh w14, [x12, #2]
    ldrh w13, [x2, #2]
    cbz w13, 1f
    // The native ready mixer at 0x320330 selects these two pointers.
    ldr w10, [x9, #0x20c]
    ldr w11, [x9, #0x214]
    cbz w10, 1f
    cbz w11, 1f
    cmp w14, w13
    b.eq .Lknife_pitch_tracks
    // Some rigs change channel layout between draw and ready. Blend the
    // complete native ready set from the outgoing pose. Keep the draw event
    // track and its original number of frames for input and strike timing.
    add x10, x9, x10
    add x11, x9, x11
    ldr w13, [x12]
    ldr w14, [x10]
    ldr w15, [x11]
    cmp w13, w14
    ccmp w13, w15, #0, eq
    b.ne 1f
    ldrh w14, [x2]
    cmp w14, #2
    b.lo 1f
    uxth w13, w13
    cmp w14, w13
    b.hi 1f
    strh w14, [sp, #12]
    mov x2, x12
    mov x3, x10
    mov x4, x11
    mov w6, #10
    ret
.Lknife_pitch_tracks:
    add x3, x9, x10
    add x4, x9, x11
    // Let the native mixer carry the standing torso into the aimed pose.
    // The chosen angle is live on the first tick, including during a turn.
    mov w6, #10
1:  ret
.size crm_knife_draw_tracks, .-crm_knife_draw_tracks

// Only a visual substitution needs its original event clock restored.
.global crm_knife_draw_clock
.hidden crm_knife_draw_clock
.type crm_knife_draw_clock, %function
crm_knife_draw_clock:
    ldrh w9, [sp, #12]
    cbz w9, 1f
    strh w9, [x19, #0x300]
1:  ldr s0, [x21]
    ret
.size crm_knife_draw_clock, .-crm_knife_draw_clock

.global crm_handgun_draw_end_hook
.hidden crm_handgun_draw_end_hook
.type crm_handgun_draw_end_hook, %function
crm_handgun_draw_end_hook:
    sub x1, x30, #0xc74
    sub x1, x1, #0x31d, lsl #12
    b crm_handgun_draw_end
.size crm_handgun_draw_end_hook, .-crm_handgun_draw_end_hook

.global crm_knife_draw_end_hook
.hidden crm_knife_draw_end_hook
.type crm_knife_draw_end_hook, %function
crm_knife_draw_end_hook:
    sub x2, x30, #0x788
    sub x2, x2, #0x320, lsl #12
    b crm_knife_draw_end
.size crm_knife_draw_end_hook, .-crm_knife_draw_end_hook

// The native pose mixer takes its interpolation count in w6. Only the first
// ready clip after this actor's draw gets the longer arm/torso transition.
.global crm_knife_ready_blend
.hidden crm_knife_ready_blend
.type crm_knife_ready_blend, %function
crm_knife_ready_blend:
    mov w6, #3
    adrp x9, crm_knife_ready
    add x9, x9, :lo12:crm_knife_ready
    ldr x10, [x9]
    cbz x10, 1f
    cmp x10, x19
    b.ne 1f
    str xzr, [x9]
    sub x10, x30, #0x364
    sub x10, x10, #0x320, lsl #12
    add x10, x10, #0xb2c, lsl #12
    ldr w10, [x10, #0x7e0]
    ldr w9, [x9, #8]
    sub w10, w10, w9
    cmp w10, #2
    b.hi 1f
    mov w6, #10
1:  ret
.size crm_knife_ready_blend, .-crm_knife_ready_blend
