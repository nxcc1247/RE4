// R7 camera-only gate. All player input/weapon gates keep their original ABI.
r7_camera_gate:
    stp x17, x30, [sp, #-16]!
    bl crm_gate
    cbnz x0, r7_camera_return
    bl r7_lower_gate
r7_camera_return:
    ldp x17, x30, [sp], #16
    ret

// Physical aim is sampled before the player's weapon dispatcher. The ordinary
// state on this edge is a known handoff, not a hard scene change. Preserve the
// last free pose until the genuinely held native gun publishes a new one.
// Entry is after the native/global hard, menu, vault and event guards.
r7_classify_gun_press:
    adrp x8, 0x124e000
    ldr x8, [x8, #0xc50]
    tbz x8, #4, r7_press_other
    adrp x8, 0xb2c000
    ldr x9, [x8, #0xc40]
    cmp x9, x1
    b.ne r7_press_other
    ldr w9, [x8, #0xc48]
    cmp w9, w2
    b.ne r7_press_other
    ldr w9, [x8, #0xc50]
    tbz w9, #0, r7_press_other
    ldr w9, [x8, #0xc64]
    cmp w9, #3
    b.eq r7_press_other
    ldr x8, [x1, #0x938]
    cbz x8, r7_press_other
    ldr x8, [x8, #0x38]
    cbz x8, r7_press_other
    adrp x8, 0x1265000
    ldr x8, [x8, #0xa28]
    adrp x9, 0x31c000
    add x9, x9, #0xc60
    cmp x8, x9
    b.eq r7_press_soft
    adrp x9, 0x335000
    add x9, x9, #0x1a0
    cmp x8, x9
    b.eq r7_press_soft
    adrp x9, 0x327000
    add x9, x9, #0xf0
    cmp x8, x9
    b.ne r7_press_other
r7_press_soft:
    mov w0, #1
    ret
r7_press_other:
    mov w0, #3
    ret

// Pure read, no FP. Same scratch contract as crm_gate; x1 is current G.
r7_lower_gate:
    adrp x0, 0x113b000
    ldr x0, [x0, #0x398]
    adrp x1, 0xb1a000
    ldr x1, [x1, #0xe08]
    cbz x0, r7_lower_no
    cbz x1, r7_lower_no
    ldrb w2, [x1, #0x28]
    cmp w2, #3
    b.ne r7_lower_no
    ldr w2, [x0, #0x544]
    tbnz w2, #1, r7_lower_no
    ldr w2, [x1, #0x1a8]
    tbnz w2, #31, r7_lower_no
    tbnz w2, #28, r7_lower_no
    mov w8, #0x5090
    add x8, x1, x8
    ldp w2, w3, [x8]
    mov w9, #0x9060
    movk w9, #0x1414, lsl #16
    tst w2, w9
    b.ne r7_lower_no
    mov w9, #0xa002
    movk w9, #0x1064, lsl #16
    tst w3, w9
    b.ne r7_lower_no
    ldp w2, w3, [x8, #8]
    mov w9, #0x8000
    movk w9, #0x4000, lsl #16
    tst w2, w9
    b.ne r7_lower_no
    tbnz w3, #11, r7_lower_no
    adrp x8, 0x124e000
    ldr x8, [x8, #0xc50]
    tbnz x8, #4, r7_lower_no
    adrp x8, 0x1131000
    ldrb w8, [x8, #0x76c]
    cmp w8, #10
    ccmp w8, #17, #4, ne
    b.ne r7_lower_no
    adrp x9, 0xb2c000
    ldr x10, [x9, #0x7e8]
    cbz x10, r7_lower_no
    ldr x10, [x9, #0xc40]
    cmp x10, x0
    b.ne r7_lower_no
    mov w2, #0x5020
    ldr w2, [x1, x2]
    ldr w3, [x9, #0xc48]
    cmp w2, w3
    b.ne r7_lower_no
    ldr w3, [x9, #0xc50]
    tbz w3, #0, r7_lower_no
    ldr w10, [x9, #0xc64]
    cmp w10, #3
    b.eq r7_lower_no
    ldrh w8, [x0, #0x114]
    cmp w8, #0x600
    b.ne r7_lower_lingering_mode
    ldr x8, [x0, #0x938]
    cbz x8, r7_lower_no
    ldr x8, [x8, #0x38]
    cbz x8, r7_lower_no
    adrp x8, 0x1265000
    ldr x8, [x8, #0xa28]
    adrp x10, 0x31c000
    add x10, x10, #0xc60
    cmp x8, x10
    b.eq r7_lower_known_gun
    adrp x10, 0x335000
    add x10, x10, #0x1a0
    cmp x8, x10
    b.eq r7_lower_known_gun
    adrp x10, 0x327000
    add x10, x10, #0xf0
    cmp x8, x10
    b.ne r7_lower_no
r7_lower_known_gun:
    ldrb w8, [x0, #0x116]
    cmp w8, #3
    b.eq r7_lower_yes
    b.hi r7_lower_no
    tbnz w3, #1, r7_lower_yes
    ldr w8, [x9, #0xc64]
    cmp w8, #2
    b.eq r7_lower_yes
    b r7_lower_owner
r7_lower_lingering_mode:
    bic w8, w8, #0x300
    cbnz w8, r7_lower_no
    adrp x8, 0x1131000
    ldrb w8, [x8, #0x76c]
    cmp w8, #17
    b.ne r7_lower_no
    tbnz w3, #1, r7_lower_yes // weapon already restored ordinary P, camera is still the aim producer
    tbz w3, #5, r7_lower_no
r7_lower_owner:
    ldr x8, [x9, #0xf00]
    cmp x8, x0
    b.ne r7_lower_no
    ldr w8, [x9, #0xf08]
    cmp w8, w2
    b.ne r7_lower_no
    ldr w8, [x9, #0xf0c]
    ldr w3, [x9, #0xc4c]
    cmp w8, w3
    b.ne r7_lower_no
r7_lower_yes:
    ret
r7_lower_no:
    mov x0, xzr
    ret

// Under the normal camera lock, start the existing R6 descent exactly once.
// The last actually published aim/free point is already in the transition.
r7_release_prepare:
    str x30, [sp, #-16]!
    ldr w8, [x21, #0x50c]
    str w8, [sp, #8]
    bl r7_live_release_source
    bl r7_lower_gate
    cbz x0, r7_prepare_native
    adrp x8, 0xb2c000
    ldr x9, [x8, #0xf00]
    cmp x9, x0
    b.ne r7_prepare_start
    ldr x9, [x8, #0xf08]
    ldr x10, [x8, #0xc48]
    cmp x9, x10
    b.eq r7_prepare_native
r7_prepare_start:
    ldr x9, [x8, #0xc48]
    str x9, [x8, #0xf08]
    str x0, [x8, #0xf00]
    ldr w9, [x8, #0xc50]
    orr w9, w9, #7
    str w9, [x8, #0xc50]
    mov w9, #1
    str w9, [x8, #0xc64]
r7_prepare_native:
    dmb ish
    ldr w8, [sp, #8]
    ldr w9, [x21, #0x50c]
    cmp w8, w9
    b.eq r7_prepare_checked
    adrp x8, 0xb2c000
    str xzr, [x8, #0xf00]
    str wzr, [x21, #0x510]
    mov w8, #3
    str w8, [x21, #0x524]
r7_prepare_checked:
    ldr x30, [sp], #16
    b camera_r5_prepare

// 12040 observes the native filter before FDF8..FE3C may publish a camera
// override. Seed a genuine aim exit from the previously displayed G point.
// An unfinished release is left alone; subsequent frames use normal snapshots.
r7_live_release_source:
    ldr w8, [x21, #0x510]
    and w8, w8, #3
    cmp w8, #3
    b.ne r7_live_done
    ldr w8, [x21, #0x524]
    sub w8, w8, #1
    cmp w8, #1
    b.hi r7_live_done
    ldr x8, [x21, #0x500]
    cmp x8, x26
    b.ne r7_live_done
    mov w8, #0x5020
    ldr w8, [x25, x8]
    ldr w9, [x21, #0x508]
    cmp w8, w9
    b.ne r7_live_done
    add x8, x25, #0x14c
    ldr q16, [x8]
    ldr d17, [x8, #16]
    mov w9, wzr
    fmov s0, wzr
r7_live_finite:
    ldr s1, [x8, x9]
    fabs s1, s1
    fadd s0, s0, s1
    add w9, w9, #4
    cmp w9, #24
    b.ne r7_live_finite
    fmov w9, s0
    ubfx w9, w9, #23, #8
    cmp w9, #255
    b.eq r7_live_done
    ldr s0, [x8, #12]
    ldr s1, [x8, #20]
    ldr s2, [x8]
    ldr s3, [x8, #8]
    fsub s0, s0, s2
    fsub s1, s1, s3
    fabs s0, s0
    fabs s1, s1
    fadd s0, s0, s1
    mov w9, #0x35800000
    fmov s1, w9
    fcmp s0, s1
    b.lo r7_live_done
    dmb ishld
    ldr q0, [x8]
    ldr d1, [x8, #16]
    eor v2.16b, v0.16b, v16.16b
    eor v3.8b, v1.8b, v17.8b
    orr v2.16b, v2.16b, v3.16b
    umaxv b2, v2.16b
    umov w9, v2.b[0]
    cbnz w9, r7_live_done
    add x9, x21, #0x528
    str q0, [x9]
    str d1, [x9, #16]
r7_live_done:
    ret

// s7 is the existing per-frame easing fraction. Preserve its progression for
// FOV as well; normal free views and non-aim action transitions bypass this.
r7_release_fov:
    adrp x9, 0xb1a000
    ldr x9, [x9, #0xe08]
    cbz x9, r7_fov_done
    ldr s0, [x9, #0x168]
    ldr s1, [x2, #40]
    fmov s2, #1.0
    fcmp s0, s2
    b.lt r7_fov_done
    fcmp s1, s2
    b.lt r7_fov_done
    mov w9, #0x43160000
    fmov s2, w9
    fcmp s0, s2
    b.hs r7_fov_done
    fcmp s1, s2
    b.hs r7_fov_done
    fsub s1, s1, s0
    fmadd s0, s1, s7, s0
    str s0, [x2, #40]
r7_fov_done:
    ret

// SDK input rejection keeps the normal gameplay mask and only advances the
// camera heartbeat. The native gun/character state is never made FREE.
r7_input_camera_only:
    bl r7_lower_gate
    cbnz x0, r7_input_allowed
    b input_invalidate
r7_input_allowed:
    ldr w9, [x22, #0x1c]
    add w9, w9, #1
    str w9, [x22, #0x1c]
    b input_unlock

// Mode17 uses a polymorphic controller instead of Chase. During only this
// confirmed lower, solve the regular Chase including its original 18990.
r7_controller_join:
    ldrb w8, [x19, #0x54]
    cmp w8, #17
    b.eq r7_join_check
    b r6_vault_controller_join
r7_join_check:
    str x30, [sp, #-16]!
    bl r7_lower_gate
    cbz x0, r7_join_other
    add x0, x19, #0x2a8
    bl 0x19b20
    bl r7_lower_gate
    cbz x0, r7_join_other
    add x8, x19, #0x34c
    adrp x9, 0xb2c000
    ldr x10, [x9, #0xf00]
    cmp x10, x0
    b.eq r7_join_copy
    // An unacquired first frame has no initialized release solver. Preserve
    // the last displayed safe camera point instead of forwarding native Chase.
    add x8, x1, #0x14c
r7_join_copy:
    ldp q0, q1, [x8]
    add x9, x19, #0x58
    stp q0, q1, [x9]
    ldr x30, [sp], #16
    ldr x8, [x22]
    b 0x11f74
r7_join_other:
    ldr x30, [sp], #16
    b r6_vault_controller_join

// Only crm_gate or r7_camera_gate can supply a non-null accepted player.
// An interrupted return still has a shoulder-biased displayed optical ray.
// Keep the existing rear intent when a second press occurs before it settles.
// x0=P, x1=G; w0=0 ordinary seed, w0=1 / s0=validated rear yaw.
r7_reentry_heading:
    adrp x8, 0xb2c000
    ldr w9, [x8, #0xc50]
    tbnz w9, #7, r7_reentry_no
    and w9, w9, #0x30
    cmp w9, #0x30
    b.ne r7_reentry_no
    ldr x9, [x8, #0xe38]
    cmp x9, x0
    b.ne r7_reentry_no
    ldr w9, [x8, #0xe40]
    mov w10, #0x5020
    ldr w10, [x1, x10]
    cmp w9, w10
    b.ne r7_reentry_no
    ldr w9, [x8, #0xe44]
    ldr w10, [x8, #0xc4c]
    cmp w9, w10
    b.ne r7_reentry_no
    stp x8, x30, [sp, #-32]!
    str x0, [sp, #16]
    bl right_camera_vector
    ldr x9, [sp, #16]
    ldp x8, x30, [sp], #32
    cbnz w0, r7_reentry_no
    ldr s0, [x8, #0xe4c]
    fabs s1, s0
    fmov s2, #16.0
    fcmp s1, s2
    b.hi r7_reentry_no
    ldr s1, [x9, #0xb4]
    fsub s0, s0, s1
    stp x8, x30, [sp, #-16]!
    bl crm_wrap
    ldp x8, x30, [sp], #16
    fabs s0, s0
    mov w9, #0xd70a
    movk w9, #0x3da3, lsl #16
    fmov s1, w9
    fcmp s0, s1
    b.hi r7_reentry_no
    ldr s0, [x8, #0xe4c]
    mov w0, #1
    ret
r7_reentry_no:
    mov w0, wzr
    ret
