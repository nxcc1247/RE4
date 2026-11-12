// Free HUD candidate. x0=P and x1=G from the existing accepted free gate.
// Verified WEP01, WEP02, WEP04, WEP07 and WEP11 classes on the PL00 rig. Two original
// first-visible poses cast into the live scene.
// Draw the first beam. Later held-aim movement belongs to the original gun.
preview_r6_update:
    sub sp, sp, #0x180
    stp x19, x20, [sp]
    stp x21, x22, [sp, #0x10]
    stp x23, x24, [sp, #0x20]
    stp x25, x26, [sp, #0x30]
    stp x27, x30, [sp, #0x40]
    stp d8, d9, [sp, #0x50]
    mrs x8, fpsr
    str x8, [sp, #0x178]
    mov x19, x0
    mov x20, x1
    ldrh w8, [x19, #0x114]
    str w8, [sp, #0x16c]
    cbz w8, preview_r6_state_ok
    cmp w8, #0x100
    b.ne preview_r6_end
preview_r6_state_ok:
    ldrb w8, [x20, #0x28]
    cmp w8, #3
    b.ne preview_r6_end
    mov w8, #0x5034
    ldrb w27, [x20, x8]
    adrp x8, 0x1265000
    ldr x8, [x8, #0xa28]
    cmp w27, #1
    b.eq preview_r6_handler04
    cmp w27, #2
    b.eq preview_r6_handler04
    cmp w27, #4
    b.eq preview_r6_handler04
    cmp w27, #7
    b.eq preview_r6_handler07
    cmp w27, #11
    b.ne preview_r6_end
    adrp x9, 0x327000
    add x9, x9, #0xf0
    b preview_r6_handler_ready
preview_r6_handler07:
    adrp x9, 0x335000
    add x9, x9, #0x1a0
    b preview_r6_handler_ready
preview_r6_handler04:
    adrp x9, 0x31c000
    add x9, x9, #0xc60
preview_r6_handler_ready:
    cmp x8, x9
    b.ne preview_r6_end
    adrp x8, 0xb25000
    ldr x9, [x8, #0xdd0]
    cbz x9, preview_r6_end
    ldr w9, [x9]
    cbnz w9, preview_r6_end
    ldr x9, [x8, #0xda0]
    cbz x9, preview_r6_end
    ldr x9, [x9]
    cbz x9, preview_r6_end
    ldrb w9, [x9, #3]
    tbnz w9, #5, preview_r6_end
    ldr x9, [x8, #0xe00]
    cbz x9, preview_r6_end
    ldr x8, [x19, #0x668]
    cbnz x8, preview_r6_end
    // The first beam agrees at normal 30/60 Hz. Fractional steps such as .75
    // can first expose another pose, so suppress them rather than interpolate.
    ldr w8, [x20, #0xa4]
    mov w9, #0x3f000000
    mov w10, #0x3f800000
    cmp w8, w9
    ccmp w8, w10, #4, ne
    b.ne preview_r6_end
    adrp x8, 0xb2c000
    ldr x9, [x8, #0x7b0]
    ldr w10,[sp,#0x16c]
    cbnz w10, preview_r6_walking_input
    cbnz x9,preview_r6_end
    b preview_r6_input_ok
preview_r6_walking_input:
    cmp w27,#4
    b.ne preview_r6_end
    cbz x9, preview_r6_end
preview_r6_input_ok:
    // Free-look does not consume the gyro aim output. Sampling a real IMU
    // while the gun is down must not disable the preview on every frame.
    ldr w9,[x8,#0x780]
    ldr w10,[x8,#0x784]
    and w9,w9,#0x7fffffff
    and w10,w10,#0x7fffffff
    mov w11,#0x3b800000 // 1/256 rad per sample; meaningful motion uses the open hint
    cmp w9,w11
    b.hi preview_r6_end
    cmp w10,w11
    b.hi preview_r6_end
    bl right_camera_vector
    cbnz w0, preview_r6_end
    // Compare 3 original ARC slot offsets plus the first FCV word. Only read
    // FCV after the offset comparison. The weapon's class is checked below.
    ldr x8, [x20, #0x58]
    cbz x8, preview_r6_end
    bl preview_r6_archive
    cbz w0, preview_r6_end
    // Disallow a reticle during any in-progress camera restore or orbit.
    adrp x8, 0xb2c000
    ldr w9, [x8, #0xc50] // actual transition.flags, not the HID owner at CC10
    tbnz w9, #4, preview_r6_end
    ldr w9, [x8, #0xc80]
    cmp w9, #2
    b.eq preview_r6_end
    ldrb w8, [x19, #9]
    tbz w8, #5, preview_r6_end
    ldrb w8, [x19, #0x11a]
    cmp w8, #119
    b.ne preview_r6_end
    ldr x8, [x19, #0x938]
    cbz x8, preview_r6_end
    ldr x21, [x8, #0x38]
    cbz x21, preview_r6_end
    bl preview_r6_check_class
    cbz w0, preview_r6_end
    ldr x8, [x21, #0x3f8]
    cmp x8, x19
    b.ne preview_r6_end
    ldr x22, [x21, #0x108]
    cbz x22, preview_r6_end
    ldr x8, [x19, #0x108]
    cbz x8, preview_r6_end
    mov w9, #0x1360 // 10 * 0x1f0
    add x9, x8, x9
    ldr x10, [x22, #0x78]
    cmp x10, x9
    b.ne preview_r6_end
    sub x10, x9, #0x1f0
    ldr x11, [x9, #0x78]
    cmp x10, x11
    b.ne preview_r6_end
    sub x11, x10, #0x1f0
    ldr x12, [x10, #0x78]
    cmp x11, x12
    b.ne preview_r6_end
    // Only an upright, unit player transform is covered by the pose resource.
    ldr w8, [x19, #0x2c]
    mov w9, #0x3f800000
    cmp w8, w9
    b.ne preview_r6_end
    ldp w8, w10, [x19, #0xbc]
    cmp w8, w9
    ccmp w10, w9, #0, eq
    b.ne preview_r6_end
    ldr w8, [x19, #0xc4]
    cmp w8, w9
    b.ne preview_r6_end
    // Genuine WEP04/WEP07/WEP11 root matrices are identity in these models.
    // Accept either sign of zero and require positive one on the diagonal.
    add x8, x22, #0x48
    mov w9, #0
preview_r6_mount_check:
    ldr w10, [x8], #4
    cmp w9, #0
    ccmp w9, #5, #4, ne
    ccmp w9, #10, #4, ne
    b.eq preview_r6_diagonal
    and w10, w10, #0x7fffffff
    cbnz w10, preview_r6_end
    b preview_r6_next_component
preview_r6_diagonal:
    mov w11, #0x3f800000
    cmp w10, w11
    b.ne preview_r6_end
preview_r6_next_component:
    add w9, w9, #1
    cmp w9, #12
    b.lo preview_r6_mount_check
    add x8, x19, #0xa4
    mov w9, #3
preview_r6_position_check:
    ldr w10, [x8], #4
    and w10, w10, #0x7fffffff
    mov w11, #0x4a000000
    cmp w10, w11
    b.hi preview_r6_end
    subs w9, w9, #1
    b.ne preview_r6_position_check
    // Consecutive stationary positions and weapon identity. Only HUD writes
    // this 40-byte history; room commit generation excludes same-room reload.
    adrp x8, 0xb2c000
    add x8, x8, #0xd20
    adrp x9, 0xb2c000
    ldr w10, [x9, #0xcc0]
    cbz w10, preview_r6_end
    ldr w11, [x9, #0xc4c]
    ldp w12, w13, [x8]
    stp w10, w11, [x8]
    sub w14, w10, w12
    cmp w14, #1
    ccmp w11, w13, #0, eq
    ldr w11, [x9, #0xda8]
    ldr w12, [x20, #0xa4]
    str w12, [x9, #0xda8]
    ccmp w11, w12, #0, eq
    mov w14, #0x5020
    ldr w10, [x20, x14]
    ldr w11, [x8, #0x24]
    str w10, [x8, #0x24]
    ccmp w10, w11, #0, eq
    ldp x10, x11, [x8, #8]
    stp x19, x21, [x8, #8]
    ccmp x10, x19, #0, eq
    ccmp x11, x21, #0, eq
    ldr x10, [x9, #0x7b0]
    ldr x11, [x9, #0xdb0]
    str x10, [x9, #0xdb0]
    ccmp x10, x11, #0, eq
    ldr x10, [x19, #0xa4]
    ldr w11, [x19, #0xac]
    ldr x12, [x8, #0x18]
    ldr w13, [x8, #0x20]
    str x10, [x8, #0x18]
    str w11, [x8, #0x20]
    ldr w14, [sp,#0x16c]
    cbnz w14,preview_r6_walk_history
    ccmp x10, x12, #0, eq
    ccmp w11, w13, #0, eq
    b.ne preview_r6_end
    b preview_r6_heading
preview_r6_walk_history:
    b.ne preview_r6_end
    lsr x14,x10,#32
    lsr x15,x12,#32
    cmp w14,w15 // genuinely level over the last interval
    b.ne preview_r6_end
    fmov s0,w10
    fmov s1,w12
    fmov s2,w11
    fmov s3,w13
    fsub s0,s0,s1
    fsub s2,s2,s3
    stp s0,s2,[sp,#0x78]
    fmul s0,s0,s0
    fmadd s0,s2,s2,s0
    fmov s1,#1.0
    fcmp s0,s1
    b.lo preview_r6_end
    mov w8,#0x46800000 // 128^2: reject passive jumps / sprint
    fmov s1,w8
    fcmp s0,s1
    b.hi preview_r6_end
preview_r6_heading:
    // This is the exact horizontal basis seeded by the installed aim hook.
    ldr s0, [x20, #0x158]
    ldr s1, [x20, #0x160]
    ldr s2, [x20, #0x14c]
    ldr s3, [x20, #0x154]
    fsub s0, s0, s2
    fsub s1, s1, s3
    fmul s2, s0, s0
    fmadd s2, s1, s1, s2
    fmov w8, s2
    ubfx w9, w8, #23, #8
    cmp w9, #255
    b.eq preview_r6_end
    fmov s3, #1.0
    fcmp s2, s3
    b.lo preview_r6_end
    fsqrt s2, s2
    fdiv s8, s0, s2
    fdiv s9, s1, s2
    ldr w8,[sp,#0x16c]
    cbz w8,preview_r6_path_ok
    bl preview_r6_walk_path
    cbz w0,preview_r6_end
preview_r6_path_ok:
    // The exact native marker and identity root transform are fingerprinted
    // above. Rebuild the original neutral first beam in player-local space.
    mov w26, wzr
preview_r6_pass:
    bl preview_r6_local_ray
    add x0, sp, #0xd0
    add x1, sp, #0xf0
    bl preview_r6_world_rotate
    add x0, sp, #0xe0
    add x1, sp, #0x100
    bl preview_r6_world_rotate
    ldp s0, s1, [sp, #0xf0]
    ldr s2, [sp, #0xf8]
    ldp s3, s4, [x19, #0xa4]
    ldr s5, [x19, #0xac]
    fadd s0, s0, s3
    fadd s1, s1, s4
    fadd s2, s2, s5
    ldr w8,[sp,#0x16c]
    cbz w8,preview_r6_origin_ready
    cmp w26,#2
    b.eq preview_r6_origin_ready
    ldp s3,s5,[sp,#0x60]
    fadd s0,s0,s3
    fadd s2,s2,s5
preview_r6_origin_ready:
    stp s0, s1, [sp, #0xf0]
    str s2, [sp, #0xf8]
    ldr s3, [sp, #0x100]
    ldr s4, [sp, #0x104]
    ldr s5, [sp, #0x108]
    fadd s3, s3, s0
    fadd s4, s4, s1
    fadd s5, s5, s2
    str s3, [sp, #0x100]
    str s4, [sp, #0x104]
    str s5, [sp, #0x108]
    add x0, sp, #0xf0
    add x1, sp, #0x100
    mov w2, wzr
    mov w3, w27
    add x4, sp, #0x130
    add x5, sp, #0x138
    str xzr, [x4]
    str wzr, [x5]
    bl 0x1d1980
    sub w8, w0, #1
    cmp w8, #2 // world 1 or enemy 2/3, as returned by the actual ray
    b.hi preview_r6_end
    ldr x8, [sp, #0x130]
    cmp w0, #1
    b.eq preview_r6_world_hit
    ldr w9,[sp,#0x16c]
    cbnz w9,preview_r6_end // a walking forecast only shows static terrain
    cbz x8, preview_r6_end
    b preview_r6_pair_actor
preview_r6_world_hit:
    cbnz x8, preview_r6_end
preview_r6_pair_actor:
    cbnz w26, preview_r6_match_actor
    mov x25, x8
    b preview_r6_read_hit
preview_r6_match_actor:
    cmp x8, x25
    b.ne preview_r6_end
preview_r6_read_hit:
    ldr s0, [sp, #0x100]
    ldr s1, [sp, #0x104]
    ldr s2, [sp, #0x108]
    ldp s3, s4, [sp, #0xf0]
    ldr s5, [sp, #0xf8]
    fsub s3, s0, s3
    fsub s4, s1, s4
    fsub s5, s2, s5
    fmul s3, s3, s3
    fmadd s3, s4, s4, s3
    fmadd s3, s5, s5, s3
    ldr s4, preview_r6_min_hit2
    fcmp s3, s4
    b.lt preview_r6_end
    fmov w8, s3
    ubfx w8, w8, #23, #8
    cmp w8, #255
    b.eq preview_r6_end
    fsqrt s3, s3
    cbnz w26, preview_r6_check_depth
    str s3, [sp, #0x160]
    ldr w8, [sp, #0x138]
    str w8, [sp, #0x164]
    str s0, [sp, #0x110]
    str s1, [sp, #0x114]
    str s2, [sp, #0x118]
    add x0, sp, #0x140
    b preview_r6_project
preview_r6_check_depth:
    ldr w8, [sp, #0x138]
    ldr w9, [sp, #0x164]
    cmp w8, w9
    b.ne preview_r6_end
    ldr s4, [sp, #0x160]
    fsub s5, s4, s3
    fabs s5, s5
    ldr s6, preview_r6_depth_fraction
    fmov s7, #20.0
    fmadd s6, s4, s6, s7
    fcmp s5, s6
    b.hi preview_r6_end
    add x0, sp, #0x150
preview_r6_project:
    bl 0x4e10c0
    cbz w0, preview_r6_end
    cbnz w26, preview_r6_agreement
    mov w26, #1
    b preview_r6_pass
preview_r6_agreement:
    ldr s0, [sp, #0x140]
    ldr s1, [sp, #0x144]
    ldr s2, [sp, #0x150]
    ldr s3, [sp, #0x154]
    fsub s0, s0, s2
    fsub s1, s1, s3
    fmul s0, s0, s0
    fmadd s0, s1, s1, s0
    fmov s1, #16.0
    cmp w26,#2
    b.ne preview_r6_check_error
    fmov s1,#1.0 // full versus blocked world displacement <=1 logical pixel
preview_r6_check_error:
    fcmp s0, s1
    b.hi preview_r6_end
    cmp w26,#2
    b.ne preview_r6_walk_spread_done
    // A slanted wall can slide the body sideways even on a level floor.
    // Reserve pixel margin for an entire sideways step at this hit depth,
    // in addition to the measured free-versus-blocked depth displacement.
    fsqrt s0,s0
    str s0,[sp,#0x80]
    ldp s3,s4,[sp,#0x60]
    fmul s3,s3,s3
    fmadd s3,s4,s4,s3
    fsqrt s3,s3
    ldr s0,[sp,#0x110]
    ldr s1,[sp,#0x114]
    ldr s2,[sp,#0x118]
    fmadd s0,s9,s3,s0
    fmsub s2,s8,s3,s2
    add x0,sp,#0x90
    bl 0x4e10c0
    cbz w0,preview_r6_end
    ldp s0,s1,[sp,#0x90]
    ldr s2,[sp,#0x140]
    ldr s3,[sp,#0x144]
    fsub s0,s0,s2
    fsub s1,s1,s3
    fmul s0,s0,s0
    fmadd s0,s1,s1,s0
    fsqrt s0,s0
    ldr s1,[sp,#0x80]
    fadd s0,s0,s1
    fmov s1,#1.0
    fcmp s0,s1
    b.hi preview_r6_end
preview_r6_walk_spread_done:
    ldr w8,[sp,#0x16c]
    cbz w8,preview_r6_all_rays
    cmp w26,#1
    b.ne preview_r6_all_rays
    mov w26,#2
    b preview_r6_pass
preview_r6_all_rays:
    cbz x25, preview_r6_draw
    bl preview_r6_still_actor
    cbz w0, preview_r6_end
preview_r6_draw:
    mov x0, x20
    add x1, sp, #0x110
    mov w2, wzr
    bl reticle_draw
    b preview_r7_exact_done
preview_r6_end:
    mov w0,wzr
preview_r7_exact_done:
    ldr x8, [sp, #0x178]
    msr fpsr, x8
    ldp d8, d9, [sp, #0x50]
    ldp x27, x30, [sp, #0x40]
    ldp x25, x26, [sp, #0x30]
    ldp x23, x24, [sp, #0x20]
    ldp x21, x22, [sp, #0x10]
    ldp x19, x20, [sp]
    add sp, sp, #0x180
    ret

// For an enemy, both current queries must hit the same actor. Require nine
// consecutive samples with the same handle, owner, weapon, room and exact
// root position/angles and BOTH impact points. Sliding or rotating the target,
// an occluder moving in, a changed room or a missing HUD tick starts this over.
preview_r6_still_actor:
    adrp x10, 0xb2c000
    add x11, x10, #0xd48
    ldr w8, [x10, #0xcc0]
    ldr w9, [x11]
    str w8, [x11]
    sub w9, w8, w9
    cmp w9, #1
    ldr x8, [x11, #8]
    str x25, [x11, #8]
    ccmp x8, x25, #0, eq
    ldr w8, [x10, #0xc4c]
    ldr w9, [x11, #0x10]
    str w8, [x11, #0x10]
    ccmp w9, w8, #0, eq
    mov w12, #0x5020
    ldr w8, [x20, x12]
    ldr w9, [x11, #0x14]
    str w8, [x11, #0x14]
    ccmp w9, w8, #0, eq
    ldp x8, x9, [x11, #0x18]
    stp x19, x21, [x11, #0x18]
    ccmp x8, x19, #0, eq
    ccmp x9, x21, #0, eq
    add x12, sp, #0x110 // primary current hit
    add x13, x11, #0x28
    // Memory operations preserve the accumulated equality condition.
    ldr x8, [x12]
    ldr x9, [x13]
    str x8, [x13]
    ccmp x9, x8, #0, eq
    ldr w8, [x12, #8]
    ldr w9, [x13, #8]
    str w8, [x13, #8]
    ccmp w9, w8, #0, eq
    add x12, sp, #0x100 // secondary current hit
    ldr x8, [x12]
    ldr x9, [x11, #0x38]
    str x8, [x11, #0x38]
    ccmp x9, x8, #0, eq
    ldr w8, [x12, #8]
    ldr w9, [x11, #0x40]
    str w8, [x11, #0x40]
    ccmp w9, w8, #0, eq
    // Three root positions and three angles at actor+A4..BB.
    add x12, x25, #0xa4
    ldp x8, x9, [x12]
    ldp x14, x15, [x11, #0x48]
    stp x8, x9, [x11, #0x48]
    ccmp x14, x8, #0, eq
    ccmp x15, x9, #0, eq
    ldr x8, [x12, #0x10]
    ldr x9, [x11, #0x58]
    str x8, [x11, #0x58]
    ccmp x9, x8, #0, eq
    ldr w8, [x11, #4]
    add w8, w8, #1
    mov w9, #1
    csel w8, w8, w9, eq
    mov w9, #9
    cmp w8, w9
    csel w8, w9, w8, hs
    str w8, [x11, #4]
    cset w0, hs
    ret

// Only WEP04's first beam is proven to have one held-move update in front
// of it. R6's native SDK moves 30*dt*stick/full. Require observed recent
// movement in the predicted direction, level ground at both ends, and later
// compare the blocked and unblocked hits to a one-pixel bound.
preview_r6_walk_path:
    str x30,[sp,#0x88]
    adrp x8,0xb2c000
    add x8,x8,#0x7b0
    ldp w8,w9,[x8]
    cmp w8,#4096
    b.gt preview_r6_walk_decline
    cmn w8,#4096
    b.lt preview_r6_walk_decline
    cmp w9,#4096
    b.gt preview_r6_walk_decline
    cmn w9,#4096
    b.lt preview_r6_walk_decline
    scvtf s0,w8
    scvtf s1,w9
    fmul s2,s0,s0
    fmadd s2,s1,s1,s2
    fsqrt s2,s2
    mov w8,#0x43c80000 // stable deliberate motion, 400/4096
    fmov s3,w8
    fcmp s2,s3
    b.lo preview_r6_walk_decline
    mov w8,#0x45800000 // 4096
    fmov s3,w8
    fmax s2,s2,s3
    ldr s3,[x20,#0xa4]
    fmov s4,#30.0
    fmul s3,s3,s4
    fdiv s3,s3,s2
    fmul s4,s8,s1
    fmsub s4,s9,s0,s4
    fmul s5,s9,s1
    fmadd s5,s8,s0,s5
    fmul s4,s4,s3
    fmul s5,s5,s3
    stp s4,s5,[sp,#0x60]
    ldp s0,s1,[sp,#0x78]
    fmul s2,s0,s4
    fmadd s2,s1,s5,s2
    fcmp s2,#0.0
    b.le preview_r6_walk_decline
    fmul s2,s2,s2
    fmul s0,s0,s0
    fmadd s0,s1,s1,s0
    fmul s1,s4,s4
    fmadd s1,s5,s5,s1
    fmul s0,s0,s1
    mov w8,#0x3f700000 // cos虏 >= .9375
    fmov s1,w8
    fmul s0,s0,s1
    fcmp s2,s0
    b.lo preview_r6_walk_decline
    ldp s0,s1,[x19,#0xa4]
    ldr s2,[x19,#0xac]
    fadd s0,s0,s4
    fadd s2,s2,s5
    stp s0,s1,[sp,#0x68]
    str s2,[sp,#0x70]
    adrp x0,0xb25000
    ldr x0,[x0,#0xdd8]
    cbz x0,preview_r6_walk_decline
    add x1,x19,#0xa4
    mov x2,xzr
    mov w3,wzr
    fmov s0,#16.0
    fmov s1,#16.0
    bl 0x82b0
    str s0,[sp,#0x74]
    ldr s1,[x19,#0xa8]
    fsub s0,s0,s1
    fabs s0,s0
    fmov s1,#4.0
    fcmp s0,s1
    b.hi preview_r6_walk_decline
    adrp x0,0xb25000
    ldr x0,[x0,#0xdd8]
    add x1,sp,#0x68
    mov x2,xzr
    mov w3,wzr
    fmov s0,#16.0
    fmov s1,#16.0
    bl 0x82b0
    ldr s1,[sp,#0x74]
    fsub s0,s0,s1
    fabs s0,s0
    fmov s1,#0.5
    fcmp s0,s1
    b.hi preview_r6_walk_decline
    mov w0,#1
    ldr x30,[sp,#0x88]
    ret
preview_r6_walk_decline:
    mov w0,wzr
    ldr x30,[sp,#0x88]
    ret
preview_r6_world_rotate:
    ldp s0, s1, [x0]
    ldr s2, [x0, #8]
    fmul s3, s9, s0
    fmadd s3, s8, s2, s3
    fmul s4, s9, s2
    fmsub s4, s8, s0, s4
    stp s3, s1, [x1]
    str s4, [x1, #8]
    ret
preview_r6_min_hit2: .word 0x48afc800 // 600 squared
preview_r6_depth_fraction: .word 0x3cf5c28f

// Weapon registration, runtime model, item and actual vtable gates.
preview_r6_check_class:
    mov w8, #0x5035
    ldrb w8, [x20, x8]
    cmp w27, #1
    b.eq preview_r6_class01
    cmp w27, #2
    b.eq preview_r6_class02
    cmp w27, #4
    b.eq preview_r6_class04
    cmp w27, #7
    b.eq preview_r6_class07
    cmp w8, #3
    b.hi preview_r6_decline
    cmp w8, #2
    mov w9, #0x30
    mov w10, #0x32
    csel w9, w9, w10, lo
    adrp x11, 0xb27000
    ldr x11, [x11, #0xbb0]
    mov w12, #6
    b preview_r6_match_class
preview_r6_class07:
    cbnz w8, preview_r6_decline
    mov w9, #0x2c
    adrp x11, 0xb28000
    ldr x11, [x11, #0x30]
    mov w12, #5
    b preview_r6_match_class
preview_r6_class01:
    cmp w8,#1
    b.hi preview_r6_decline
    mov w9,#0x21
    adrp x11,0xb27000
    ldr x11,[x11,#0xb98]
    mov w12,#4
    b preview_r6_match_class
preview_r6_class02:
    cmp w8,#1
    b.hi preview_r6_decline
    add w9,w8,#0x23
    adrp x11,0xb27000
    ldr x11,[x11,#0xbe0]
    mov w12,#4
    b preview_r6_match_class
preview_r6_class04:
    cmp w8, #1
    b.hi preview_r6_decline
    mov w9, #0x27
    adrp x11, 0xb27000
    ldr x11, [x11, #0xff8]
    mov w12, #4
preview_r6_match_class:
    ldrh w8, [x21, #0x400]
    cmp w8, w9
    b.ne preview_r6_decline
    ldrb w8, [x21, #0x11a]
    cmp w8, w12
    b.ne preview_r6_decline
    add x11, x11, #16
    ldr x9, [x21]
    cmp x9, x11
    cset w0, eq
    ret
preview_r6_decline:
    mov w0, wzr
    ret

preview_r6_archive:
    cmp w27, #1
    b.eq preview_r6_arc01
    cmp w27, #2
    b.eq preview_r6_arc02
    cmp w27, #4
    b.eq preview_r6_arc04
    cmp w27, #7
    b.eq preview_r6_arc07
    b preview_r6_arc11

preview_r6_arc01:
    ldr w11, preview_r6_arc01_0
    ldr w12, preview_r6_arc01_1
    ldr w13, preview_r6_arc01_2
    ldr w14, preview_r6_arc01_3
    b preview_r6_check_arc
preview_r6_arc01_0: .word 0x0003ba00
preview_r6_arc01_1: .word 0x0003cdc0
preview_r6_arc01_2: .word 0x0003e1c0
preview_r6_arc01_3: .word 0x011a0028

preview_r6_arc02:
    ldr w11, preview_r6_arc02_0
    ldr w12, preview_r6_arc02_1
    ldr w13, preview_r6_arc02_2
    ldr w14, preview_r6_arc02_3
    b preview_r6_check_arc
preview_r6_arc02_0: .word 0x00033060
preview_r6_arc02_1: .word 0x00034420
preview_r6_arc02_2: .word 0x00035820
preview_r6_arc02_3: .word 0x011a0028

preview_r6_arc04:
    ldr w11, preview_r6_arc04_0
    ldr w12, preview_r6_arc04_1
    ldr w13, preview_r6_arc04_2
    ldr w14, preview_r6_arc04_3
    b preview_r6_check_arc
preview_r6_arc04_0: .word 0x0003b300
preview_r6_arc04_1: .word 0x0003c6c0
preview_r6_arc04_2: .word 0x0003dac0
preview_r6_arc04_3: .word 0x011a0028

preview_r6_arc07:
    ldr w11, preview_r6_arc07_0
    ldr w12, preview_r6_arc07_1
    ldr w13, preview_r6_arc07_2
    ldr w14, preview_r6_arc07_3
    b preview_r6_check_arc
preview_r6_arc07_0: .word 0x00034980
preview_r6_arc07_1: .word 0x00035a20
preview_r6_arc07_2: .word 0x00036bc0
preview_r6_arc07_3: .word 0x0118001c

preview_r6_arc11:
    ldr w11, preview_r6_arc11_0
    ldr w12, preview_r6_arc11_1
    ldr w13, preview_r6_arc11_2
    ldr w14, preview_r6_arc11_3
    b preview_r6_check_arc
preview_r6_arc11_0: .word 0x0004f920
preview_r6_arc11_1: .word 0x00050de0
preview_r6_arc11_2: .word 0x00051240
preview_r6_arc11_3: .word 0x01180014

preview_r6_check_arc:
    ldp w9,w10,[x8,#0x98]
    cmp w9,w11
    ccmp w10,w12,#0,eq
    ldr w10,[x8,#0xa0]
    ccmp w10,w13,#0,eq
    b.ne preview_r6_decline
    ldr w9,[x8,w9,uxtw]
    cmp w9,w14
    cset w0,eq
    ret

preview_r6_local_ray:
    // Third walking ray repeats the first pose at the current feet.
    cmp w26,#2
    b.eq preview_r6_04_first
    cmp w27,#1
    b.eq preview_r6_local01
    cmp w27,#2
    b.eq preview_r6_local02
    cmp w27,#4
    b.ne preview_r6_local_extra
    cbz w26, preview_r6_04_first
    b preview_r6_04_guard
preview_r6_local01:
    cbz w26, preview_r6_01_first
    b preview_r6_01_guard
preview_r6_local02:
    cbz w26, preview_r6_02_first
    b preview_r6_02_guard
preview_r6_local_extra:
    ldr w8,[x20,#0xa4]
    mov w9,#0x3f000000
    cmp w27,#7
    b.eq preview_r6_local07
    cbnz w26,preview_r6_11_guard
    cmp w8,w9
    b.eq preview_r6_11_half
    b preview_r6_11_full
preview_r6_local07:
    cbnz w26,preview_r6_07_guard
    cmp w8,w9
    b.eq preview_r6_07_half
    b preview_r6_07_full

preview_r6_04_first:
    ldr w8, preview_r6_04_first_0
    ldr w9, preview_r6_04_first_1
    ldr w10, preview_r6_04_first_2
    ldr w11, preview_r6_04_first_3
    ldr w12, preview_r6_04_first_4
    ldr w13, preview_r6_04_first_5
    b preview_r6_write_ray
preview_r6_04_first_0: .word 0xc3233bd3
preview_r6_04_first_1: .word 0x44b3a825
preview_r6_04_first_2: .word 0x4350b6f1
preview_r6_04_first_3: .word 0xc29783a5
preview_r6_04_first_4: .word 0x4414eca7
preview_r6_04_first_5: .word 0x47434c6c

preview_r6_04_guard:
    ldr w8, preview_r6_04_guard_0
    ldr w9, preview_r6_04_guard_1
    ldr w10, preview_r6_04_guard_2
    ldr w11, preview_r6_04_guard_3
    ldr w12, preview_r6_04_guard_4
    ldr w13, preview_r6_04_guard_5
    b preview_r6_write_ray
preview_r6_04_guard_0: .word 0xc3248121
preview_r6_04_guard_1: .word 0x44b41c42
preview_r6_04_guard_2: .word 0x43541b1a
preview_r6_04_guard_3: .word 0x431659e9
preview_r6_04_guard_4: .word 0x43ea595b
preview_r6_04_guard_5: .word 0x47434d9a

preview_r6_01_first:
    ldr w8, preview_r6_01_first_0
    ldr w9, preview_r6_01_first_1
    ldr w10, preview_r6_01_first_2
    ldr w11, preview_r6_01_first_3
    ldr w12, preview_r6_01_first_4
    ldr w13, preview_r6_01_first_5
    b preview_r6_write_ray
preview_r6_01_first_0: .word 0xc3234641
preview_r6_01_first_1: .word 0x44b3cc3e
preview_r6_01_first_2: .word 0x4331b2e9
preview_r6_01_first_3: .word 0xc29783a5
preview_r6_01_first_4: .word 0x4414eca7
preview_r6_01_first_5: .word 0x47434c6c

preview_r6_01_guard:
    ldr w8, preview_r6_01_guard_0
    ldr w9, preview_r6_01_guard_1
    ldr w10, preview_r6_01_guard_2
    ldr w11, preview_r6_01_guard_3
    ldr w12, preview_r6_01_guard_4
    ldr w13, preview_r6_01_guard_5
    b preview_r6_write_ray
preview_r6_01_guard_0: .word 0xc324bf45
preview_r6_01_guard_1: .word 0x44b442b8
preview_r6_01_guard_2: .word 0x43351804
preview_r6_01_guard_3: .word 0x431659e9
preview_r6_01_guard_4: .word 0x43ea595b
preview_r6_01_guard_5: .word 0x47434d9a

preview_r6_02_first:
    ldr w8, preview_r6_02_first_0
    ldr w9, preview_r6_02_first_1
    ldr w10, preview_r6_02_first_2
    ldr w11, preview_r6_02_first_3
    ldr w12, preview_r6_02_first_4
    ldr w13, preview_r6_02_first_5
    b preview_r6_write_ray
preview_r6_02_first_0: .word 0xc323268a
preview_r6_02_first_1: .word 0x44b37960
preview_r6_02_first_2: .word 0x4353bb7d
preview_r6_02_first_3: .word 0xc29783a5
preview_r6_02_first_4: .word 0x4414eca7
preview_r6_02_first_5: .word 0x47434c6c

preview_r6_02_guard:
    ldr w8, preview_r6_02_guard_0
    ldr w9, preview_r6_02_guard_1
    ldr w10, preview_r6_02_guard_2
    ldr w11, preview_r6_02_guard_3
    ldr w12, preview_r6_02_guard_4
    ldr w13, preview_r6_02_guard_5
    b preview_r6_write_ray
preview_r6_02_guard_0: .word 0xc324588b
preview_r6_02_guard_1: .word 0x44b3ed66
preview_r6_02_guard_2: .word 0x43571e88
preview_r6_02_guard_3: .word 0x431659e9
preview_r6_02_guard_4: .word 0x43ea595b
preview_r6_02_guard_5: .word 0x47434d9a

preview_r6_07_full:
    ldr w8, preview_r6_07_full_0
    ldr w9, preview_r6_07_full_1
    ldr w10, preview_r6_07_full_2
    ldr w11, preview_r6_07_full_3
    ldr w12, preview_r6_07_full_4
    ldr w13, preview_r6_07_full_5
    b preview_r6_write_ray
preview_r6_07_full_0: .word 0xc2f197e0
preview_r6_07_full_1: .word 0x44bb64c3
preview_r6_07_full_2: .word 0x438d22ee
preview_r6_07_full_3: .word 0x43d8032a
preview_r6_07_full_4: .word 0xc4f944ff
preview_r6_07_full_5: .word 0x47432655

preview_r6_07_half:
    ldr w8, preview_r6_07_half_0
    ldr w9, preview_r6_07_half_1
    ldr w10, preview_r6_07_half_2
    ldr w11, preview_r6_07_half_3
    ldr w12, preview_r6_07_half_4
    ldr w13, preview_r6_07_half_5
    b preview_r6_write_ray
preview_r6_07_half_0: .word 0xc2ed4f86
preview_r6_07_half_1: .word 0x44bad8b9
preview_r6_07_half_2: .word 0x438d1e2c
preview_r6_07_half_3: .word 0x43f25604
preview_r6_07_half_4: .word 0xc4d25078
preview_r6_07_half_5: .word 0x4743314c

preview_r6_07_guard:
    ldr w8, preview_r6_07_guard_0
    ldr w9, preview_r6_07_guard_1
    ldr w10, preview_r6_07_guard_2
    ldr w11, preview_r6_07_guard_3
    ldr w12, preview_r6_07_guard_4
    ldr w13, preview_r6_07_guard_5
    b preview_r6_write_ray
preview_r6_07_guard_0: .word 0xc2ee3e88
preview_r6_07_guard_1: .word 0x44bafbfb
preview_r6_07_guard_2: .word 0x438d1717
preview_r6_07_guard_3: .word 0x43eb168f
preview_r6_07_guard_4: .word 0xc4dab942
preview_r6_07_guard_5: .word 0x47432f25

preview_r6_11_full:
    ldr w8, preview_r6_11_full_0
    ldr w9, preview_r6_11_full_1
    ldr w10, preview_r6_11_full_2
    ldr w11, preview_r6_11_full_3
    ldr w12, preview_r6_11_full_4
    ldr w13, preview_r6_11_full_5
    b preview_r6_write_ray
preview_r6_11_full_0: .word 0xc4a351ec
preview_r6_11_full_1: .word 0x449962cf
preview_r6_11_full_2: .word 0x4235d9bc
preview_r6_11_full_3: .word 0x44ad7a63
preview_r6_11_full_4: .word 0x44735f03
preview_r6_11_full_5: .word 0x4743333e

preview_r6_11_half:
    ldr w8, preview_r6_11_half_0
    ldr w9, preview_r6_11_half_1
    ldr w10, preview_r6_11_half_2
    ldr w11, preview_r6_11_half_3
    ldr w12, preview_r6_11_half_4
    ldr w13, preview_r6_11_half_5
    b preview_r6_write_ray
preview_r6_11_half_0: .word 0xc4a37185
preview_r6_11_half_1: .word 0x4498db11
preview_r6_11_half_2: .word 0x4226b9e2
preview_r6_11_half_3: .word 0x44ce242c
preview_r6_11_half_4: .word 0x44adda17
preview_r6_11_half_5: .word 0x4743216c

preview_r6_11_guard:
    ldr w8, preview_r6_11_guard_0
    ldr w9, preview_r6_11_guard_1
    ldr w10, preview_r6_11_guard_2
    ldr w11, preview_r6_11_guard_3
    ldr w12, preview_r6_11_guard_4
    ldr w13, preview_r6_11_guard_5
    b preview_r6_write_ray
preview_r6_11_guard_0: .word 0xc4a369cb
preview_r6_11_guard_1: .word 0x4498fdc5
preview_r6_11_guard_2: .word 0x422a78ec
preview_r6_11_guard_3: .word 0x44c5f117
preview_r6_11_guard_4: .word 0x44a0eec6
preview_r6_11_guard_5: .word 0x47432652

preview_r6_write_ray:
    stp w8,w9,[sp,#0xd0]
    str w10,[sp,#0xd8]
    stp w11,w12,[sp,#0xe0]
    str w13,[sp,#0xe8]
    ret

// Unheld directional hint. x0=P, x1=G. Consult current registered class,
// original marker/calibrated first pose and actual world intersection every
// HUD frame. A hollow mark represents direction if the first contact is not
// dependable (moving camera, novice assist, close counter, or active NPC).
// It is independent of the Npad descriptor address and poll generation.
preview_r7_hint:
    sub sp,sp,#0x180
    stp x19,x20,[sp]
    stp x21,x22,[sp,#0x10]
    stp x23,x24,[sp,#0x20]
    stp x25,x26,[sp,#0x30]
    stp x27,x30,[sp,#0x40]
    stp d8,d9,[sp,#0x50]
    mrs x8,fpsr
    str x8,[sp,#0x178]
    mov x19,x0
    mov x20,x1
    ldrb w8,[x20,#0x28]
    cmp w8,#3
    b.ne preview_r7_hint_skip
    ldrb w8,[x19,#0x114]
    cbnz w8,preview_r7_hint_skip
    ldrb w8,[x19,#0x115]
    cmp w8,#2
    b.hi preview_r7_hint_skip
    mov w8,#0x5034
    ldrb w27,[x20,x8]
    cmp w27,#1
    b.eq preview_r7_standard
    cmp w27,#2
    b.eq preview_r7_standard
    cmp w27,#4
    b.eq preview_r7_standard
    cmp w27,#5
    b.eq preview_r7_standard
    cmp w27,#6
    b.eq preview_r7_standard
    cmp w27,#7
    b.eq preview_r7_shotgun
    cmp w27,#11
    b.ne preview_r7_hint_skip
    adrp x9,0x327000
    add x9,x9,#0xf0
    b preview_r7_handler
preview_r7_shotgun:
    adrp x9,0x335000
    add x9,x9,#0x1a0
    b preview_r7_handler
preview_r7_standard:
    adrp x9,0x31c000
    add x9,x9,#0xc60
preview_r7_handler:
    adrp x8,0x1265000
    ldr x8,[x8,#0xa28]
    cmp x8,x9
    b.ne preview_r7_hint_skip
    adrp x8,0xb25000
    ldr x9,[x8,#0xe00]
    cbz x9,preview_r7_hint_skip
    ldr x8,[x19,#0x938]
    cbz x8,preview_r7_hint_skip
    ldr x21,[x8,#0x38]
    cbz x21,preview_r7_hint_skip
    ldr x8,[x21,#0x3f8]
    cmp x8,x19
    b.ne preview_r7_hint_skip
    cmp w27,#5
    b.eq preview_r7_extra_class
    cmp w27,#6
    b.eq preview_r7_extra_class
    bl preview_r6_check_class
    cbz w0,preview_r7_hint_skip
    b preview_r7_class_ready
preview_r7_extra_class:
    bl preview_r7_check_extra
    cbz w0,preview_r7_hint_skip
preview_r7_class_ready:
    ldr x8,[x20,#0x58]
    cbz x8,preview_r7_hint_skip
    cmp w27,#5
    b.eq preview_r7_extra_arc
    cmp w27,#6
    b.eq preview_r7_extra_arc
    bl preview_r6_archive
    b preview_r7_arc_done
preview_r7_extra_arc:
    bl preview_r7_archive_extra
preview_r7_arc_done:
    cbz w0,preview_r7_hint_skip
    // Native PL00 may use separately allocated linked cParts (2B4F90),
    // including costume variants with extra bones. Resolve hand 10 using the
    // two layouts that the native game itself supports.
    ldrb w8,[x19,#0x11a]
    cmp w8,#10
    b.ls preview_r7_hint_skip
    ldr x8,[x19,#0x108]
    cbz x8,preview_r7_hint_skip
    ldrb w9,[x19,#9]
    tbz w9,#5,preview_r7_linked_hand
    mov w9,#0x1360
    add x8,x8,x9
    b preview_r7_check_hand
preview_r7_linked_hand:
    mov w9,#10
preview_r7_next_bone:
    ldr x8,[x8,#0x108]
    cbz x8,preview_r7_hint_skip
    subs w9,w9,#1
    b.ne preview_r7_next_bone
preview_r7_check_hand:
    ldr x22,[x21,#0x108]
    cbz x22,preview_r7_hint_skip
    ldr x9,[x22,#0x78]
    cmp x9,x8
    b.ne preview_r7_hint_skip
    // The characterized muzzle transforms are rigidly hand-mounted. A bad
    // or materially different model mount must not masquerade as that gun.
    add x23,x22,#0x48
    mov w24,wzr
preview_r7_mount:
    ldr s0,[x23],#4
    cmp w24,#0
    ccmp w24,#5,#4,ne
    ccmp w24,#10,#4,ne
    fmov s1,#1.0
    b.eq preview_r7_mount_value
    fmov s1,wzr
preview_r7_mount_value:
    fsub s0,s0,s1
    fabs s0,s0
    mov w8,#0x3ca30000
    fmov s1,w8
    fcmp s0,s1
    b.hi preview_r7_hint_skip
    add w24,w24,#1
    cmp w24,#12
    b.lo preview_r7_mount
    ldr s0,[x20,#0x158]
    ldr s1,[x20,#0x160]
    ldr s2,[x20,#0x14c]
    ldr s3,[x20,#0x154]
    fsub s0,s0,s2
    fsub s1,s1,s3
    fmul s2,s0,s0
    fmadd s2,s1,s1,s2
    fmov w8,s2
    ubfx w8,w8,#23,#8
    cmp w8,#255
    b.eq preview_r7_hint_skip
    fmov s3,#1.0
    fcmp s2,s3
    b.lo preview_r7_hint_skip
    fsqrt s2,s2
    fdiv s8,s0,s2
    fdiv s9,s1,s2
    mov w26,wzr
    ldr w8,[x20,#0xa4]
    mov w9,#0x3f400000 // .75 native step has an independently measured first pose
    cmp w8,w9
    b.ne preview_r7_check_guard_step
    bl preview_r7_three_quarters
    b preview_r7_ray_ready
preview_r7_check_guard_step:
    mov w9,#0x3f200000 // .625 already supplies the secondary native pose in each profile
    cmp w8,w9
    cset w26,eq
    cmp w27,#5
    b.eq preview_r7_own_ray
    cmp w27,#6
    b.eq preview_r7_own_ray
    bl preview_r6_local_ray
    b preview_r7_ray_ready
preview_r7_own_ray:
    bl preview_r7_ray_extra
preview_r7_ray_ready:
    add x0,sp,#0xd0
    add x1,sp,#0xf0
    bl preview_r6_world_rotate
    add x0,sp,#0xe0
    add x1,sp,#0x100
    bl preview_r6_world_rotate
    ldp s0,s1,[sp,#0xf0]
    ldr s2,[sp,#0xf8]
    ldp s3,s4,[x19,#0xa4]
    ldr s5,[x19,#0xac]
    fadd s0,s0,s3
    fadd s1,s1,s4
    fadd s2,s2,s5
    stp s0,s1,[sp,#0xf0]
    str s2,[sp,#0xf8]
    ldr s3,[sp,#0x100]
    ldr s4,[sp,#0x104]
    ldr s5,[sp,#0x108]
    str s3,[sp,#0x110]
    str s4,[sp,#0x114]
    str s5,[sp,#0x118]
    fadd s3,s3,s0
    fadd s4,s4,s1
    fadd s5,s5,s2
    str s3,[sp,#0x100]
    str s4,[sp,#0x104]
    str s5,[sp,#0x108]
    add x0,sp,#0xf0
    add x1,sp,#0x100
    mov w2,wzr
    mov w3,w27
    add x4,sp,#0x130
    add x5,sp,#0x138
    str xzr,[x4]
    str wzr,[x5]
    bl 0x1d1980
    sub w8,w0,#1
    cmp w8,#2
    b.hi preview_r7_focus_plane
    ldr s0,[sp,#0x100]
    ldr s1,[sp,#0x104]
    ldr s2,[sp,#0x108]
    ldp s3,s4,[sp,#0xf0]
    ldr s5,[sp,#0xf8]
    fsub s3,s0,s3
    fsub s4,s1,s4
    fsub s5,s2,s5
    fmul s3,s3,s3
    fmadd s3,s4,s4,s3
    fmadd s3,s5,s5,s3
    mov w8,#0x2400
    movk w8,#0x4874,lsl #16 // 250000, the native 500-unit minimum squared
    fmov s4,w8
    fcmp s3,s4
    b.lo preview_r7_focus_plane
    mov x0,x20
    add x1,sp,#0x100
    mov w2,#1
    bl reticle_draw
    cbnz w0,preview_r7_hint_out
preview_r7_focus_plane:
    // On an empty/very close surface or an unclippable impact, display the
    // current first-beam DIRECTION at native camera focus distance. This open
    // hint is not a claimed hit on the counter/NPC or at infinite depth.
    ldr s0,[x20,#0x158]
    ldr s1,[x20,#0x15c]
    ldr s2,[x20,#0x160]
    ldp s3,s4,[sp,#0xf0]
    ldr s5,[sp,#0xf8]
    fsub s0,s0,s3
    fsub s1,s1,s4
    fsub s2,s2,s5
    fmul s0,s0,s0
    fmadd s0,s1,s1,s0
    fmadd s0,s2,s2,s0
    fmov w8,s0
    ubfx w8,w8,#23,#8
    cmp w8,#255
    b.eq preview_r7_hint_skip
    fsqrt s0,s0
    mov w8,#0x44fa0000 // 2000 minimum focus distance from the gun
    fmov s1,w8
    fmax s0,s0,s1
    mov w8,#0x463b0000 // 11968 maximum; within ordinary room clip range
    fmov s1,w8
    fmin s0,s0,s1
    mov w8,#0x5000
    movk w8,#0x4743,lsl #16 // 50000 native beam length
    fmov s1,w8
    fdiv s0,s0,s1
    ldr s1,[sp,#0x110]
    ldr s2,[sp,#0x114]
    ldr s6,[sp,#0x118]
    fmadd s3,s1,s0,s3
    fmadd s4,s2,s0,s4
    fmadd s5,s6,s0,s5
    str s3,[sp,#0x100]
    str s4,[sp,#0x104]
    str s5,[sp,#0x108]
    mov x0,x20
    add x1,sp,#0x100
    mov w2,#1
    bl reticle_draw
    b preview_r7_hint_out
preview_r7_hint_skip:
    mov w0,wzr
preview_r7_hint_out:
    ldr x8,[sp,#0x178]
    msr fpsr,x8
    ldp d8,d9,[sp,#0x50]
    ldp x27,x30,[sp,#0x40]
    ldp x25,x26,[sp,#0x30]
    ldp x23,x24,[sp,#0x20]
    ldp x21,x22,[sp,#0x10]
    ldp x19,x20,[sp]
    add sp,sp,#0x180
    ret
preview_r7_check_extra:
    mov w8,#0x5035
    ldrb w8,[x20,x8]
    cmp w27,#5
    b.ne preview_r7_check06
    cbnz w8,preview_r6_decline
    adrp x11,0xb27000
    ldr x11,[x11,#0xb90]
    mov w9,#0x29
    mov w12,#16
    b preview_r6_match_class
preview_r7_check06:
    cmp w8,#1
    b.hi preview_r6_decline
    adrp x11,0xb28000
    ldr x11,[x11,#0x18]
    mov w9,#0x2a
    mov w12,#4
    b preview_r6_match_class
preview_r7_archive_extra:
    cmp w27,#5
    b.eq preview_r7_a05
    b preview_r7_a06
preview_r7_a05:
    ldr w11,preview_r7_a05_0
    ldr w12,preview_r7_a05_1
    ldr w13,preview_r7_a05_2
    ldr w14,preview_r7_a05_3
    b preview_r6_check_arc
preview_r7_a05_0: .word 0x38f20
preview_r7_a05_1: .word 0x3a3c0
preview_r7_a05_2: .word 0x3b860
preview_r7_a05_3: .word 0x11b0028
preview_r7_a06:
    ldr w11,preview_r7_a06_0
    ldr w12,preview_r7_a06_1
    ldr w13,preview_r7_a06_2
    ldr w14,preview_r7_a06_3
    b preview_r6_check_arc
preview_r7_a06_0: .word 0x49dc0
preview_r7_a06_1: .word 0x4b260
preview_r7_a06_2: .word 0x4c700
preview_r7_a06_3: .word 0x11b0028
preview_r7_ray_extra:
    cbz w26,preview_r7_ray_standard
    cmp w27,#5
    b.eq preview_r7_05_guard
    b preview_r7_06_guard
preview_r7_ray_standard:
    ldr w8,[x20,#0xa4]
    mov w9,#0x3f000000
    cmp w27,#5
    b.ne preview_r7_ray06
    cmp w8,w9
    b.eq preview_r7_05_half
    b preview_r7_05_full
preview_r7_ray06:
    cmp w8,w9
    b.eq preview_r7_06_half
    b preview_r7_06_full
preview_r7_05_half:
    ldr w8,preview_r7_05_half_0
    ldr w9,preview_r7_05_half_1
    ldr w10,preview_r7_05_half_2
    ldr w11,preview_r7_05_half_3
    ldr w12,preview_r7_05_half_4
    ldr w13,preview_r7_05_half_5
    b preview_r6_write_ray
preview_r7_05_half_0: .word 0xc49b1e04
preview_r7_05_half_1: .word 0x4507b9b8
preview_r7_05_half_2: .word 0x4414ad78
preview_r7_05_half_3: .word 0x443f0a79
preview_r7_05_half_4: .word 0x45d0bc2c
preview_r7_05_half_5: .word 0x474189e9
preview_r7_05_full:
    ldr w8,preview_r7_05_full_0
    ldr w9,preview_r7_05_full_1
    ldr w10,preview_r7_05_full_2
    ldr w11,preview_r7_05_full_3
    ldr w12,preview_r7_05_full_4
    ldr w13,preview_r7_05_full_5
    b preview_r6_write_ray
preview_r7_05_full_0: .word 0xc49b1e00
preview_r7_05_full_1: .word 0x4507b9b7
preview_r7_05_full_2: .word 0x4414ad75
preview_r7_05_full_3: .word 0x443f0ad0
preview_r7_05_full_4: .word 0x45d0bc26
preview_r7_05_full_5: .word 0x474189ec
preview_r7_06_half:
    ldr w8,preview_r7_06_half_0
    ldr w9,preview_r7_06_half_1
    ldr w10,preview_r7_06_half_2
    ldr w11,preview_r7_06_half_3
    ldr w12,preview_r7_06_half_4
    ldr w13,preview_r7_06_half_5
    b preview_r6_write_ray
preview_r7_06_half_0: .word 0xc4980d18
preview_r7_06_half_1: .word 0x450dc50e
preview_r7_06_half_2: .word 0x44406039
preview_r7_06_half_3: .word 0x443f0a79
preview_r7_06_half_4: .word 0x45d0bc2d
preview_r7_06_half_5: .word 0x474189e9
preview_r7_06_full:
    ldr w8,preview_r7_06_full_0
    ldr w9,preview_r7_06_full_1
    ldr w10,preview_r7_06_full_2
    ldr w11,preview_r7_06_full_3
    ldr w12,preview_r7_06_full_4
    ldr w13,preview_r7_06_full_5
    b preview_r6_write_ray
preview_r7_06_full_0: .word 0xc4980d14
preview_r7_06_full_1: .word 0x450dc50d
preview_r7_06_full_2: .word 0x44406036
preview_r7_06_full_3: .word 0x443f0ad0
preview_r7_06_full_4: .word 0x45d0bc28
preview_r7_06_full_5: .word 0x474189ec

preview_r7_three_quarters:
    cmp w27,#1
    b.eq preview_r7_01_three
    cmp w27,#2
    b.eq preview_r7_02_three
    cmp w27,#4
    b.eq preview_r7_04_three
    cmp w27,#5
    b.eq preview_r7_05_three
    cmp w27,#6
    b.eq preview_r7_06_three
    cmp w27,#7
    b.eq preview_r7_07_three
    b preview_r7_11_three
preview_r7_01_three:
    ldr w8,preview_r7_01_three_0
    ldr w9,preview_r7_01_three_1
    ldr w10,preview_r7_01_three_2
    ldr w11,preview_r7_01_three_3
    ldr w12,preview_r7_01_three_4
    ldr w13,preview_r7_01_three_5
    b preview_r6_write_ray
preview_r7_01_three_0: .word 0xc323959a
preview_r7_01_three_1: .word 0x44b4b92e
preview_r7_01_three_2: .word 0x4335a728
preview_r7_01_three_3: .word 0x437d558e
preview_r7_01_three_4: .word 0xc3e05bc8
preview_r7_01_three_5: .word 0x47434d5b
preview_r7_02_three:
    ldr w8,preview_r7_02_three_0
    ldr w9,preview_r7_02_three_1
    ldr w10,preview_r7_02_three_2
    ldr w11,preview_r7_02_three_3
    ldr w12,preview_r7_02_three_4
    ldr w13,preview_r7_02_three_5
    b preview_r6_write_ray
preview_r7_02_three_0: .word 0xc3234382
preview_r7_02_three_1: .word 0x44b44f8a
preview_r7_02_three_2: .word 0x43579f9e
preview_r7_02_three_3: .word 0x437d558e
preview_r7_02_three_4: .word 0xc3e05bc8
preview_r7_02_three_5: .word 0x47434d5b
preview_r7_04_three:
    ldr w8,preview_r7_04_three_0
    ldr w9,preview_r7_04_three_1
    ldr w10,preview_r7_04_three_2
    ldr w11,preview_r7_04_three_3
    ldr w12,preview_r7_04_three_4
    ldr w13,preview_r7_04_three_5
    b preview_r6_write_ray
preview_r7_04_three_0: .word 0xc3235a66
preview_r7_04_three_1: .word 0x44b48057
preview_r7_04_three_2: .word 0x4354a333
preview_r7_04_three_3: .word 0x437d558e
preview_r7_04_three_4: .word 0xc3e05bc9
preview_r7_04_three_5: .word 0x47434d5b
preview_r7_05_three:
    ldr w8,preview_r7_05_three_0
    ldr w9,preview_r7_05_three_1
    ldr w10,preview_r7_05_three_2
    ldr w11,preview_r7_05_three_3
    ldr w12,preview_r7_05_three_4
    ldr w13,preview_r7_05_three_5
    b preview_r6_write_ray
preview_r7_05_three_0: .word 0xc491eeb2
preview_r7_05_three_1: .word 0x450b68bd
preview_r7_05_three_2: .word 0x442885fe
preview_r7_05_three_3: .word 0x438090c4
preview_r7_05_three_4: .word 0x44ed645a
preview_r7_05_three_5: .word 0x47432b3e
preview_r7_05_guard:
    ldr w8,preview_r7_05_guard_0
    ldr w9,preview_r7_05_guard_1
    ldr w10,preview_r7_05_guard_2
    ldr w11,preview_r7_05_guard_3
    ldr w12,preview_r7_05_guard_4
    ldr w13,preview_r7_05_guard_5
    b preview_r6_write_ray
preview_r7_05_guard_0: .word 0xc494513a
preview_r7_05_guard_1: .word 0x450a82bf
preview_r7_05_guard_2: .word 0x442375e2
preview_r7_05_guard_3: .word 0x43c3d2c8
preview_r7_05_guard_4: .word 0x45422499
preview_r7_05_guard_5: .word 0x4742eddc
preview_r7_06_three:
    ldr w8,preview_r7_06_three_0
    ldr w9,preview_r7_06_three_1
    ldr w10,preview_r7_06_three_2
    ldr w11,preview_r7_06_three_3
    ldr w12,preview_r7_06_three_4
    ldr w13,preview_r7_06_three_5
    b preview_r6_write_ray
preview_r7_06_three_0: .word 0xc48f18f0
preview_r7_06_three_1: .word 0x451060cb
preview_r7_06_three_2: .word 0x445665e3
preview_r7_06_three_3: .word 0x438090c4
preview_r7_06_three_4: .word 0x44ed645a
preview_r7_06_three_5: .word 0x47432b3e
preview_r7_06_guard:
    ldr w8,preview_r7_06_guard_0
    ldr w9,preview_r7_06_guard_1
    ldr w10,preview_r7_06_guard_2
    ldr w11,preview_r7_06_guard_3
    ldr w12,preview_r7_06_guard_4
    ldr w13,preview_r7_06_guard_5
    b preview_r6_write_ray
preview_r7_06_guard_0: .word 0xc4916bc7
preview_r7_06_guard_1: .word 0x450fc164
preview_r7_06_guard_2: .word 0x4450d368
preview_r7_06_guard_3: .word 0x43c3d2c8
preview_r7_06_guard_4: .word 0x4542249a
preview_r7_06_guard_5: .word 0x4742eddc
preview_r7_07_three:
    ldr w8,preview_r7_07_three_0
    ldr w9,preview_r7_07_three_1
    ldr w10,preview_r7_07_three_2
    ldr w11,preview_r7_07_three_3
    ldr w12,preview_r7_07_three_4
    ldr w13,preview_r7_07_three_5
    b preview_r6_write_ray
preview_r7_07_three_0: .word 0xc2ebb830
preview_r7_07_three_1: .word 0x44ba9b35
preview_r7_07_three_2: .word 0x438d2d00
preview_r7_07_three_3: .word 0x43fee400
preview_r7_07_three_4: .word 0xc4bca64a
preview_r7_07_three_5: .word 0x4743369b
preview_r7_11_three:
    ldr w8,preview_r7_11_three_0
    ldr w9,preview_r7_11_three_1
    ldr w10,preview_r7_11_three_2
    ldr w11,preview_r7_11_three_3
    ldr w12,preview_r7_11_three_4
    ldr w13,preview_r7_11_three_5
    b preview_r6_write_ray
preview_r7_11_three_0: .word 0xc4a351ef
preview_r7_11_three_1: .word 0x449962cf
preview_r7_11_three_2: .word 0x4235d9c8
preview_r7_11_three_3: .word 0x44ad7a7e
preview_r7_11_three_4: .word 0x44735eee
preview_r7_11_three_5: .word 0x4743333d
