.section .text.walk_turn,"ax",%progbits
.p2align 2

// Native player update computed w22 (the camera's moved flag) before this
// callback. Include displacement from camera-relative walks and mobile weapon poses.
// The original post-collision code then publishes the final player matrix to
// Chase; the orbit, camera distance and wall solver keep their own inputs.
.global crm_notify_player_motion
.hidden crm_notify_player_motion
.type crm_notify_player_motion,%function
crm_notify_player_motion:
    stp x29, x30, [sp, #-32]!
    ldur x8, [x19, #0xa4]        // original X/Y
    ldr w9, [x19, #0xac]         // original Z
    str x8, [sp, #16]
    str w9, [sp, #24]
    add x16, x30, #0x344, lsl #12
    add x16, x16, #0x524        // main+655ca0, original movement bridge
    blr x16
    ldr x8, [sp, #16]
    ldr w9, [sp, #24]
    ldur x10, [x19, #0xa4]
    ldr w11, [x19, #0xac]
    cmp x8, x10
    ccmp w9, w11, #0, eq
    mov w8, #1
    csel w22, w22, w8, eq
    ldp x29, x30, [sp], #32
    ret
.size crm_notify_player_motion,.-crm_notify_player_motion

// x20 and x21 already passed the gameplay/Chase gate. It also admits some
// reloads; leave those and each held stance on the original input path.
.macro free_locomotion other
    mov w8, #0x810               // firearm ready, knife ready
    tst w28, w8
    b.ne \other
    ldrh w8, [x20, #0x114]
    cmp w8, #0x400               // native standing left/right turn
    b.eq .Lfree\@
    bic w8, w8, #0x300
    cbnz w8, \other
.Lfree\@:
.endm

// A reload admitted by this pad gate moves later in the weapon dispatcher.
// Keep its physical axes and button edges, without also steering the body
// toward the stick as if it were a sprint.
.macro reload_motion_owns_turn target
    ldrh w8, [x20, #0x114]
    cmp w8, #0x600
    b.ne .Lnot_reload\@
    ldrb w8, [x20, #0x116]
    cmp w8, #4
    b.eq \target
.Lnot_reload\@:
.endm

// The native standing turn also runs for a tick on diagonal walk entry.
// Input and the Chase camera must agree that it is ordinary locomotion.
// The camera calls this with a different x25 from the input dispatcher.
.global crm_walk_gate
.hidden crm_walk_gate
.type crm_walk_gate,%function
crm_walk_gate:
    adrp x16, __module_start
    movz w8, #0x8000
    movk w8, #0x23b, lsl #16
    sub x16, x16, x8
    add x8, x16, #0xfff, lsl #12
    add x8, x8, #0x13c, lsl #12
    ldr x0, [x8, #0x398]
    cbz x0, 1f
    ldrh w8, [x0, #0x114]
    cmp w8, #0x400
    b.eq .Lwalk_gate_common
    cmp w8, #0x500
    b.ne 1f
    adrp x9, crm_turn_camera
    add x9, x9, :lo12:crm_turn_camera
    ldr x10, [x9]
    cmp x10, x0
    b.ne 1f
    add x10, x16, #0xb2c, lsl #12
    ldr w8, [x10, #0x7e0]
    ldr w9, [x9, #24]
    sub w8, w8, w9
    cmp w8, #2
    b.hi 1f
.Lwalk_gate_common:
    add x8, x16, #0xb1a, lsl #12
    ldr x1, [x8, #0xe08]
    cbz x1, 1f
    ldrb w8, [x1, #0x28]
    cmp w8, #3
    b.ne 1f
    add x8, x16, #0xfff, lsl #12
    add x8, x8, #0x24f, lsl #12
    ldr x8, [x8, #0xc50]
    tbnz x8, #11, 1f           // let the native knife entry take the camera
    add x16, x16, #0x1ad, lsl #12
    add x16, x16, #0x9b4         // reload_r4_common
    br x16
1:  add x16, x16, #0x1a2, lsl #12
    add x16, x16, #0x6b4         // original crm_gate
    br x16
.size crm_walk_gate,.-crm_walk_gate

// The aim-entry helpers use a full halfword, including the primary action
// byte. Add exactly 0x0400 while preserving their old unsigned <= 0x0300
// check for every other state. These are tail branches in leaf functions.
.macro turn_entry name, state, target
.global \name
.hidden \name
.type \name,%function
\name:
    cmp \state, #0x400
    b.eq 1f
    cmp \state, #0x300
1:  adrp x16, __module_start
    sub x16, x16, #0xfff, lsl #12
    sub x16, x16, #(((0x23b8000 - \target) >> 12) - 0xfff), lsl #12
    sub x16, x16, #((0x23b8000 - \target) & 0xfff)
    br x16
.size \name,.-\name
.endm
turn_entry crm_turn_gun_wait, w13, 0x51d1c8
turn_entry crm_turn_knife_entry, w8, 0x6162b8

.global crm_walk_turn_rate
.hidden crm_walk_turn_rate
.type crm_walk_turn_rate,%function
crm_walk_turn_rate:
    fmul s4, s0, s1              // displaced original step for other states
    free_locomotion 1f
    tbz x28, #6, 1f
    stp x30, xzr, [sp, #-32]!
    stp s0, s3, [sp, #16]
    str s5, [sp, #24]
    mov x0, x20
    mov x1, x21
    mov x2, x25
    fmov s1, s5
    fmov s2, s4
    bl crm_sprint_step
    fmov s4, s0
    ldp s0, s3, [sp, #16]
    ldr s5, [sp, #24]
    ldr x30, [sp], #32
1:  ret
.size crm_walk_turn_rate,.-crm_walk_turn_rate

// Native movement masks out forward while the body is more than ~70 degrees
// from its new heading. A playable sprint can turn during its next stride.
.global crm_sprint_forward
.hidden crm_sprint_forward
.type crm_sprint_forward,%function
crm_sprint_forward:
    cset w23, lo                 // displaced result for weapon and other states
    tbz x28, #6, 1f
    free_locomotion 1f
    mov w23, #1
1:  ret
.size crm_sprint_forward,.-crm_sprint_forward

.global crm_walk_pin
.hidden crm_walk_pin
.type crm_walk_pin,%function
crm_walk_pin:
    ldrh w8, [x20, #0x114]
    cmp w8, #0x500
    b.eq .Lwalk_unlock          // keep the orbit alive; the animation turns the body
    reload_motion_owns_turn .Lwalk_unlock
    free_locomotion .Lother_state
    tbz x28, #6, .Lnative_walk
    cbnz w9, 1f                  // normal orbit: keep its owner checks
    stp x30, xzr, [sp, #-16]!
    mov x0, x21
    add x1, x22, #0x70
    add x2, sp, #8
    bl crm_sprint_view
    cbz w0, 3f
    ldr s0, [sp, #8]
    ldr w23, [sp, #12]
    ldr x30, [sp], #16
    // Continue at the normal recenter/stick reference resolver.
    add x16, x25, #0x1d3, lsl #12
    add x16, x16, #0x444
    br x16
1:  ret
3:  ldr x30, [sp], #16
.Lno_pin:
    add x16, x25, #0x1e0, lsl #12
    add x16, x16, #0x4e8
    br x16
.Lother_state:
    cbz w9, .Lno_pin
    ret
.Lnative_walk:
    bl .Lroute_walk
.Lwalk_unlock:
    add x8, x25, #0xb2c, lsl #12
    str wzr, [x8, #0xe50]
    add x16, x25, #0x1e0, lsl #12
    add x16, x16, #0x3f8         // input_unlock
    br x16
.size crm_walk_pin,.-crm_walk_pin

// When the camera owns the lock, the old gap handler could also overwrite
// slow walking with a synthetic forward press. Use the same clip mapping there.
.global crm_walk_busy
.hidden crm_walk_busy
.type crm_walk_busy,%function
crm_walk_busy:
    ldrh w8, [x20, #0x114]
    cmp w8, #0x500
    b.eq .Lreload_busy
    reload_motion_owns_turn .Lreload_busy
    free_locomotion 1f
    tbz x28, #6, 2f
1:  add x16, x25, #0x31f, lsl #12
    add x16, x16, #0x878         // r6_gap_hold with original LR
    br x16
2:  b .Lroute_walk
.Lreload_busy:
    ret
.size crm_walk_busy,.-crm_walk_busy

// Called under the camera lock, after pin capture and before stick orbit.
.global crm_walk_turn_orbit_hook
.hidden crm_walk_turn_orbit_hook
.type crm_walk_turn_orbit_hook,%function
crm_walk_turn_orbit_hook:
    adrp x9, crm_turn_camera
    ldr x9, [x9, :lo12:crm_turn_camera]
    cbz x9, 1f
    stp x0, x30, [sp, #-32]!
    stp x17, x18, [sp, #16]
    mov x0, x21
    mov x1, x26
    mov x2, x25
    sub x3, x30, #0x655, lsl #12
    sub x3, x3, #0x9d0
    bl crm_walk_turn_orbit
    ldp x17, x18, [sp, #16]
    ldp x0, x30, [sp], #32
1:  sub x16, x30, #0x9e, lsl #12
    sub x16, x16, #0x738
    br x16                    // displaced r8_lower_manual_step
.size crm_walk_turn_orbit_hook,.-crm_walk_turn_orbit_hook

// Keep the weapon's speed and its original basis as the fallback.
.global crm_reload_step_hook
.hidden crm_reload_step_hook
.type crm_reload_step_hook,%function
crm_reload_step_hook:
    mov x6, x19
    b crm_weapon_step
.size crm_reload_step_hook,.-crm_reload_step_hook

.global crm_reload_layer_hook
.hidden crm_reload_layer_hook
.type crm_reload_layer_hook,%function
crm_reload_layer_hook:
    mov x4, x16
    b crm_reload_leg_layer
.size crm_reload_layer_hook,.-crm_reload_layer_hook

// Feed the current actor's own forward/back clip with analog amplitude.
// The physical stick remains available for world travel and the IK targets.
.Lroute_walk:
    stp x29, x30, [sp, #-16]!
    mov x0, x25
    mov x1, x20
    mov x2, x21
    bl crm_strafe_input
    ldp x29, x30, [sp], #16
    ret

// Query the same actor/room/epoch that owns native root motion. Keep the
// original action and held data in x8/x9 for every fallback continuation.
.macro get_walk_action
    stp x8, x9, [sp, #-32]!
    stp x0, x30, [sp, #16]
    adrp x0, __module_start
    sub x0, x0, #0xfff, lsl #12
    sub x0, x0, #0xfff, lsl #12
    sub x0, x0, #0x3ba, lsl #12
    mov x1, x19
    bl crm_field_walk_action
    mov w16, w0
    ldp x0, x30, [sp, #16]
    ldp x8, x9, [sp], #32
.endm

.global crm_choose_walk_action
.hidden crm_choose_walk_action
.type crm_choose_walk_action,%function
crm_choose_walk_action:
    get_walk_action
    tbnz w16, #31, .Lstock_choose
    ldr x9, [x20, #0x18]
    cbz w16, .Lwalk_interactions
    cmp w16, #3
    b.ne .Lchoose_stride
    cmp w8, #1
    b.eq .Lwalk_interactions
    cmp w8, #3
    b.eq .Lwalk_interactions
    mov w16, #1                // retail walk handler checks permission to run
.Lchoose_stride:
    cmp w8, w16
    b.eq .Lwalk_interactions
    cmp w16, #2
    b.eq .Lstart_back
    add x16, x30, #0x28         // 315fc0: initialize the forward animation
    br x16
.Lstart_back:
    add x16, x30, #0x734        // 3166cc: initialize the retreat animation
    br x16
.Lwalk_interactions:
    add x16, x30, #0x38         // 315fd0: keep checking reload and interactions
    br x16
.Lstock_choose:
    cmp w8, #3
    ret
.size crm_choose_walk_action,.-crm_choose_walk_action

// Continue the correct clip without applying the native tank-steering yaw
// on top of the player's already updated orientation.
.macro clip name, dir, bit, native, next, step
.global \name
.hidden \name
.type \name,%function
\name:
    get_walk_action
    tbnz w16, #31, .Loriginal\@
.if \dir == 1
    cmp w16, #3
    b.eq .Lcontinue_clip\@
.endif
    cmp w16, #\dir
    b.ne .Lidle\@
.Lcontinue_clip\@:
    add x16, x30, #\step
    br x16
.Loriginal\@:
    tbz w8, #\bit, .Lidle\@
    add x16, x30, #(\native-\next)
    br x16
.Lidle\@:
    ret
.size \name,.-\name
.endm
clip crm_keep_forward_clip, 1, 0, 0x30d84c, 0x30d83c, 0x44
clip crm_keep_backward_clip, 2, 1, 0x30d9dc, 0x30d9cc, 0x30

.global crm_start_running
.hidden crm_start_running
.type crm_start_running,%function
crm_start_running:
    get_walk_action
    cmp w16, #3
    b.eq .Ltry_run
    tbnz w8, #6, .Ltry_run
    add x16, x30, #0xc         // existing walk
    br x16
.Ltry_run:
    ret                        // stock 338230 decides whether running is allowed
.size crm_start_running,.-crm_start_running

.global crm_run_stride
.hidden crm_run_stride
.type crm_run_stride,%function
crm_run_stride:
    get_walk_action
    tbnz w16, #31, .Lstock_stride
    cbz w16, .Lrun_idle
    cmp w16, #3
    b.ne .Lrun_walk
    add x16, x30, #0x60        // normalize player's current heading
    br x16
.Lrun_walk:
    add x16, x30, #0xc         // stock run-to-walk animation blend
    br x16
.Lrun_idle:
    add x16, x30, #0xd0
    br x16
.Lstock_stride:
    mov w9, #0x41
    ret
.size crm_run_stride,.-crm_run_stride

.global crm_run_continue
.hidden crm_run_continue
.type crm_run_continue,%function
crm_run_continue:
    get_walk_action
    cmp w16, #3
    b.ne .Lstock_run_end
    add x16, x30, #0xc         // retail run update after the obstacle check
    br x16
.Lstock_run_end:
    mvn w9, w8
    ret
.size crm_run_continue,.-crm_run_continue
