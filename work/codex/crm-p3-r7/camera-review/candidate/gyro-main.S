// main 82C2A04A21D3E0B850F273D4149C9003. Private gyro state main+B2C780.
// Root links these labels anywhere within audited main RX tail.
// Poll hook: replace BL at main+25FB78 (IPS25FC78) with BL gyro_poll.
// Consumer hooks are B, not BL: 33E304->gyro_pitch, 33E3C0->gyro_yaw,
// 33E3D8->gyro_overflow. Original instructions are replayed exactly once.
// Alternate aim: 33E888->gyro_alt_pitch, 33E918->gyro_alt_yaw.
// SDK entry 4E7960; first 8 bytes validated. Subsdk magic3418C8='CRM3',
// entry3418CC. No pointer is published before the signature is verified.
// State+20 = SDK sampler ptr; +28 = subsdk dispatcher ptr; +30..7F untouched.

gyro_poll:
    stp x19, x30, [sp, #-0x20]!
    // Reject stale capture/descriptor ownership when a native poll fails.
    adrp x19, 0xb2c000
    str xzr, [x19, #0xc00]
    str xzr, [x19, #0xc10]
    bl r6_look_poll_begin
    bl 0x25f680
    str x0, [sp, #0x10]
    adrp x19, 0xb2c000
    add x19, x19, #0x780
    str xzr, [x19]
    ldr x8, [x19, #0x20]
    cbnz x8, gyro_poll_sdk_ready
    // Valid id=0 resolves the existing HID PLT before deriving SDK base.
    str wzr, [sp, #0x18]
    add x0, sp, #0x18
    bl 0x654540
    adrp x8, 0xb25000
    ldr x8, [x8, #0x158]
    add x8, x8, #0x215, lsl #12
    add x8, x8, #0xd90
    ldr x9, [x8]
    ldr x10, gyro_sdk_signature
    cmp x9, x10
    b.ne gyro_poll_subsdk
    // R4 helpers moved in SDK: bind the exact revision before caching entry.
    ldr w9, [x8, #516]
    ldr w10, gyro_subsdk_signature
    cmp w9, w10
    b.ne gyro_poll_subsdk
    str x8, [x19, #0x20]
gyro_poll_sdk_ready:
    adrp x9, 0xb1a000
    ldr x9, [x9, #0xe08]
    cbz x9, gyro_poll_subsdk
    ldr s0, [x9, #0xa4]
    adrp x9, 0x113e000
    ldr w1, [x9, #0x5c]
    cmp w1, #0
    cset w1, eq
    lsl w1, w1, #5
    mov x0, x19
    blr x8
gyro_poll_subsdk:
    ldr x8, [x19, #0x28]
    cbnz x8, gyro_poll_return
    bl 0x654df0
    adrp x8, 0xb25000
    ldr x8, [x8, #0x5b0]
    add x8, x8, #0x218, lsl #12
    add x8, x8, #0xfe8
    ldr w9, [x8]
    ldr w10, gyro_subsdk_signature
    cmp w9, w10
    b.ne gyro_poll_return
    add x8, x8, #4
    str x8, [x19, #0x28]
gyro_poll_return:
    ldr x16, [x19, #0x20]
    cbz x16, gyro_poll_finish
    add x16, x16, #rtld_resolver_sdk_delta
    blr x16
gyro_poll_finish:
    ldr x0, [sp, #0x10]
    ldp x19, x30, [sp], #0x20
    ret

// Mid-block consumers use only x16/x17 and s28..s31, matching the shipped
// gyro patch's scratch bank (original common aim uses s0..s16, d8/d9).
// No BL/stack mutation. NZCV is overwritten before its next original use.
// Full sampler's finite maximum is <=10.054 rad/frame at dt=4; |delta|<=16
// admits valid output and rejects corrupt finite values as well as NaN/Inf.
gyro_pitch:
    adr x17, gyro_pitch_resume
    b gyro_load_pitch
gyro_pitch_resume:
    cbz w16, gyro_pitch_replay
    fadd s3, s3, s31
gyro_pitch_replay:
    fadd s4, s5, s3
    b 0x33e308

gyro_yaw:
    adr x17, gyro_yaw_resume
    b gyro_load_yaw
gyro_yaw_resume:
    cbz w16, gyro_yaw_replay
    fadd s1, s1, s31
gyro_yaw_replay:
    ldr s7, [x19, #0x524]
    b 0x33e3c4

gyro_overflow:
    adr x17, gyro_overflow_resume
    b gyro_load_yaw
gyro_overflow_resume:
    cbz w16, gyro_overflow_replay
    fcmp s31, #0.0
    b.eq gyro_overflow_replay
    // Preserve original gyro overflow formula in full. Subtract the delta
    // to recover native pre-gyro relative aim, compute its clamped share,
    // transfer only the excess to player+B4, then replay the relative store.
    fsub s30, s1, s31
    ldr s29, gyro_negative_limit
    fmul s29, s29, s9
    fmax s28, s30, s29
    fmin s28, s28, s9
    fmax s29, s1, s29
    fmin s29, s29, s9
    fsub s29, s29, s28
    fsub s31, s31, s29
    ldr s28, [x19, #0xb4]
    fadd s28, s28, s31
    str s28, [x19, #0xb4]
    fadd s1, s30, s29
gyro_overflow_replay:
    str s1, [x19, #0x524]
    b 0x33e3dc

gyro_alt_pitch:
    adr x17, gyro_alt_pitch_resume
    b gyro_load_pitch
gyro_alt_pitch_resume:
    cbz w16, gyro_alt_pitch_replay
    fadd s5, s5, s31
gyro_alt_pitch_replay:
    fadd s5, s7, s5
    b 0x33e88c

gyro_alt_yaw:
    adr x17, gyro_alt_yaw_resume
    b gyro_load_yaw
gyro_alt_yaw_resume:
    cbz w16, gyro_alt_yaw_replay
    fadd s2, s2, s31
gyro_alt_yaw_replay:
    str s2, [x19, #0xb4]
    b 0x33e91c

// Shared branch-only gyro fetch. x17 holds a local resume PC, never LR.
// Uses the same audited x16/x17 and s29..s31 scratch bank; x30/SP untouched.
// Preserve the original active-then-delta load order, including inactive paths.
gyro_load_pitch:
    adrp x16, 0xb2c000
    ldr w16, [x16, #0x794]
    cbz w16, gyro_load_return
    adrp x16, 0xb2c000
    ldr s31, [x16, #0x784]
    b gyro_load_check
gyro_load_yaw:
    adrp x16, 0xb2c000
    ldr w16, [x16, #0x794]
    cbz w16, gyro_load_return
    adrp x16, 0xb2c000
    ldr s31, [x16, #0x780]
gyro_load_check:
    // Sampling may stay active outside aim; consumer is held-aim only.
    // Both common/alternate paths share this pure branch-only check.
    adrp x16, 0x124e000
    ldr x16, [x16, #0xc50]
    ubfx w16, w16, #4, #1
    cbz w16, gyro_load_return
    fabs s30, s31
    fmov s29, #16.0
    fcmp s30, s29
    cset w16, ls
gyro_load_return:
    br x17

gyro_sdk_signature: .word 0xd102c3ff, 0xa9067bfd
gyro_subsdk_signature: .word 0x364d5243
gyro_negative_limit: .word 0xbf4ccccd // Original main+6E96C4 = -0.8f, not -1.

