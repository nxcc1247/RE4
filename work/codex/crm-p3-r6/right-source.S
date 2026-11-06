// Private main+B2CCC0: poll generation +00, provisional route +04, pending
// right +08, descriptor right +10, frame right +18, published pair +20,
// published generation +28, published-is-raw +2C, matching native XY +30.
// Single upstream game-input producer. Camera/input readers never spin or write.
//
// gyro_poll enters before original 25F680; a failed/disconnected poll may
// skip both descriptor commit and 260A9C. Revoke old-generation publications
// before modifying working lanes; preserve X0 used by the original routine.
r6_look_poll_begin:
    adrp x8, 0xb2c000
    add x8, x8, #0xcc0
    ldr w9, [x8]
    add w9, w9, #1
    cbnz w9, r6_look_poll_epoch
    mov w9, #1
r6_look_poll_epoch:
    stlr w9, [x8]
    dmb ish
    str wzr, [x8, #4]
    add x8, x8, #0x28
    stlr wzr, [x8]
    ret

// B from native 260270. On this exact arm the native camera uses descriptor
// LEFT (25FC.. captured physical sticks still retain their NN orientation).
// Replay original ADRP and preserve every other register and NZCV.
r6_look_swap_left:
    stp x9, x10, [sp, #-16]!
    adrp x8, 0xb2c000
    ldr w9, [x8, #0xcc4]
    cbz w9, r6_look_left_replay
    mov w9, #2
    str w9, [x8, #0xcc4]
r6_look_left_replay:
    ldp x9, x10, [sp], #16
    adrp x8, 0x6e9000
    b 0x260274

// These two native arms explicitly suppress ordinary stick input. Even a
// valid freshly captured raw right must not resurrect the suppressed pair.
r6_look_suppress_swap:
    stp x8, x9, [sp, #-16]!
    adrp x8, 0xb2c000
    mov w9, #3
    str w9, [x8, #0xcc4]
    ldp x8, x9, [sp], #16
    strh wzr, [x19, #8]
    b 0x2602d8
r6_look_suppress_input:
    stp x8, x9, [sp, #-16]!
    adrp x8, 0xb2c000
    mov w9, #3
    str w9, [x8, #0xcc4]
    ldp x8, x9, [sp], #16
    stp xzr, xzr, [x19]
    b 0x2607dc

// Call at start of existing sdk_input after its full register save.
// Native optional swap/suppression has completed, x19 owns the final MID; the
// PAD copy at 260C20..2C follows this hook. x8..14/NZCV caller-save; no FP.
r6_look_publish:
    adrp x8, 0xb2c000
    add x8, x8, #0xcc0
    ldar w9, [x8]
    cbz w9, r6_look_publish_done
    ldr w10, [x8, #4]
    cbz w10, r6_look_publish_native
    // 260BFC..260C04 publishes MID axes only with input type 2.
    adrp x11, 0xb27000
    ldr x11, [x11, #0x160]
    cbz x11, r6_look_publish_native
    ldr w11, [x11]
    cmp w11, #2
    b.ne r6_look_publish_native
    cmp w10, #3
    b.eq r6_look_publish_zero
    cmp w10, #2
    b.eq r6_look_publish_left
    ldr x10, [x8, #0x18]
    b r6_look_publish_validate
r6_look_publish_left:
    adrp x11, 0xb2c000
    ldr x10, [x11, #0xc20] // checked R5 physical left snapshot
r6_look_publish_validate:
    lsr x12, x10, #32
    add w13, w10, #8, lsl #12
    add w11, w12, #8, lsl #12
    mov w14, #65535
    cmp w13, w14
    ccmp w11, w14, #2, ls
    b.hi r6_look_publish_native
    // Full signed 16-bit input is accepted; the asymmetric negative endpoint
    // is saturated to -32767 without discarding the other component.
    mov w11, #-32767
    cmp w10, w11
    csel w10, w11, w10, lt
    cmp w12, w11
    csel w12, w11, w12, lt
    orr x10, x10, x12, lsl #32
    b r6_look_publish_pair
r6_look_publish_zero:
    mov x10, xzr
r6_look_publish_pair:
    mov w11, #1
    b r6_look_publish_store
r6_look_publish_native:
    mov x10, xzr
    mov w11, wzr
r6_look_publish_store:
    str x10, [x8, #0x20]
    str w11, [x8, #0x2c]
    ldrh w12, [x19, #8]
    str w12, [x8, #0x30]
    add x8, x8, #0x28
    stlr w9, [x8]
r6_look_publish_done:
    ret

// Shared result for camera horizontal/pitch/ease and input auto-takeover.
// w0,w1 = signed [-32767,32767], using identical native fallback scale.
// Input entry takes current MID from x19 so 260A9C reads this frame before
// the eventual PAD copy. Camera entry reads the already published PAD.
// Clobbers x0..2,x8..14,NZCV; preserves x17, all callee-save, LR and FP state.
r6_look_source:
    mov x2, xzr
    b r6_look_get
r6_look_input_source:
    mov x2, x19
r6_look_get:
    adrp x8, 0xb25000
    ldr x9, [x8, #0xdd0]
    ldr w9, [x9]
    ldr x8, [x8, #0xda8]
    cmp w9, #1
    b.eq r6_look_alternate
    add x13, x8, #8
    cbz x2, r6_look_normal
    add x13, x2, #8
r6_look_normal:
    adrp x8, 0xb2c000
    add x8, x8, #0xcc0
    ldar w9, [x8]
    cbz w9, r6_look_native
    add x10, x8, #0x28
    ldar w11, [x10]
    cmp w11, w9
    b.ne r6_look_unpublished
    ldr x10, [x8, #0x20]
    ldp w11, w12, [x8, #0x2c]
    ldrh w14, [x13]
    dmb ishld
    ldar w0, [x8]
    cmp w0, w9
    b.ne r6_look_unpublished
    cbz w11, r6_look_native
    cmp w14, w12
    b.ne r6_look_native
    mov w0, w10
    lsr x1, x10, #32
    ret
r6_look_alternate:
    add x13, x8, #0xc0
    cbz x2, r6_look_native
    add x13, x2, #0x26c
r6_look_native:
    ldrsb w0, [x13]
    ldrsb w1, [x13, #1]
    mov w8, #63
    mov w9, #-63
    cmp w0, w8
    csel w0, w0, w8, lt
    cmp w0, w9
    csel w0, w0, w9, gt
    cmp w1, w8
    csel w1, w1, w8, lt
    cmp w1, w9
    csel w1, w1, w9, gt
    mov w9, #32767
    mul w0, w0, w9
    mul w1, w1, w9
    sdiv w0, w0, w8
    sdiv w1, w1, w8
    ret
r6_look_unpublished:
    mov w0, wzr
    mov w1, wzr
    ret
