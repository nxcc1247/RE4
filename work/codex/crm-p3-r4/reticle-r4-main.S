// Candidate only: root places fragments and replaces the two original words.
// Hook1 main+2E89F0 B reticle_publish, original ADD X0,X24,#0x10.
// Reached only by a fresh native laser query and native distance >=500.
// Hook2 main+21D278 BL reticle_camera_tail, original BL FDB0 (CameraMove).
// Unique main-frame call after player/object updates, not local CameraMove calls.
// Private state main+B2CC40..CC70: point XYZ0, epochC, owner10, weapon18.
// Actual gameplay/aim gates are reused; no collision, weapon or aim fields change.
reticle_publish:
    tbz w21, #0, reticle_publish_replay
    adrp x8, 0x113b000
    ldr x0, [x8, #0x398]
    cbz x0, reticle_publish_replay
    ldr x9, [x0, #0x938]
    cbz x9, reticle_publish_replay
    ldr x9, [x9, #0x38]
    cmp x9, x19
    b.ne reticle_publish_replay
    adrp x11, 0xb2c000
    add x8, x11, #0xc40
    str xzr, [x8, #0x10]
    ldr x9, [x24, #0x10]
    ldr w10, [x24, #0x18]
    str x9, [x8]
    str w10, [x8, #8]
    ldr w9, [x11, #0x7e0]
    str w9, [x8, #0xc]
    str x19, [x8, #0x18]
    add x9, x8, #0x10
    stlr x0, [x9]
reticle_publish_replay:
    add x0, x24, #0x10
    b 0x2e89f4

reticle_camera_tail:
    stp x29, x30, [sp, #-16]!
    bl 0xfdb0
    bl reticle_update
    ldp x29, x30, [sp], #16
    ret

reticle_update:
    stp x19, x20, [sp, #-0x40]!
    stp x29, x30, [sp, #0x10]
    adrp x8, 0xb2c000
    add x9, x8, #0xc50
    ldar x19, [x9]
    ldp q0, q1, [x9, #-16]
    str xzr, [x9]
    stp q0, q1, [sp, #0x20]
    adrp x8, 0x124e000
    ldr x8, [x8, #0xc50]
    tbnz x8, #6, reticle_done // actual final KEY_RUN, not stick threshold
    bl crm_gate
    cbz x0, reticle_try_aim
    ldrb w8, [x0, #0x115]
    cmp w8, #3 // R4 free camera also permits unheld reload; HUD must not
    b.hi reticle_done
    mov x0, x1 // G from original ordinary gate
    add x1, x0, #0x158 // native camera target projects to the screen centre
    bl reticle_draw
    b reticle_done
reticle_try_aim:
    adrp x8, 0x124e000
    ldr x8, [x8, #0xc50]
    tbz x8, #4, reticle_done // actual held aim; excludes unheld reload bridge
    adrp x8, 0x113b000
    ldr x20, [x8, #0x398]
    cbz x20, reticle_done
    cmp x19, x20
    b.ne reticle_done
    adrp x8, 0xb2c000
    ldr w9, [x8, #0x7e0]
    ldr w10, [sp, #0x2c]
    cmp w9, w10
    b.ne reticle_done
    ldr x16, [x8, #0x7a8]
    cbz x16, reticle_done
    adrp x1, 0
    mov x2, x20
    mov w0, #2
    blr x16 // native-validated standard aim pointer gate + snapshot owner
    cbz x0, reticle_done
    ldrb w8, [x20, #0x116]
    sub w8, w8, #1
    cmp w8, #1 // ready/fire only; hides raise, down and reload
    b.hi reticle_done
    ldr x8, [x20, #0x938]
    ldr x8, [x8, #0x38]
    ldr x9, [sp, #0x38]
    cmp x8, x9
    b.ne reticle_done
    adrp x8, 0xb1a000
    ldr x0, [x8, #0xe08]
    add x1, sp, #0x20
    bl reticle_draw
reticle_done:
    ldp x29, x30, [sp, #0x10]
    ldp x19, x20, [sp], #0x40
    ret

// x0=G, x1=world point (at least 16 readable bytes). Screen-clipped, untextured
// white quad; 1 x 1.5 pixels in original 512 x 448 logical coordinates.
// Original renderer callback 4BABE0 supplies current view/projection, no Z test.
reticle_draw:
    sub sp, sp, #0x80
    stp x19, x20, [sp, #0x60]
    stp x29, x30, [sp, #0x70]
    mov x19, x0
    mov x20, x1
    ldp s0, s1, [x20]
    ldr s2, [x20, #8]
    add x0, sp, #0x40
    bl 0x4e10c0 // real native world -> logical screen, not assumed axes
    cbz w0, reticle_draw_done
    ldp s0, s1, [sp, #0x40]
    fmov s3, #1.0
    fcmp s0, s3
    b.lt reticle_draw_done
    fcmp s1, s3
    b.lt reticle_draw_done
    ldr s3, reticle_max_x
    fcmp s0, s3
    b.hi reticle_draw_done
    ldr s3, reticle_max_y
    fcmp s1, s3
    b.hi reticle_draw_done
    ldr s4, [x19, #0x10c] // current projection P00/P11
    ldr s5, [x19, #0x120]
    fcmp s4, #0.0
    b.le reticle_draw_done
    fcmp s5, #0.0
    b.le reticle_draw_done
    ldr q0, [x20]
    mov w8, #0x3f800000
    mov v0.s[3], w8
    add x8, x19, #0xd8
    ldp q1, q2, [x8]
    ldr q3, [x8, #0x20]
    fmul v3.4s, v3.4s, v0.4s
    faddp v3.4s, v3.4s, v3.4s
    faddp s3, v3.2s
    fneg s3, s3 // camera depth >0, confirmed by native projection return
    // Native GetScreenPos's returned Z has a world-Z homogeneous term in this
    // port; clip using real view depth and the CURRENT perspective coefficients.
    // P22=-near/(far-near), P23=-near*far/(far-near).
    add x8, x19, #0x134
    ldp s6, s7, [x8]
    fmov s4, #1.0
    fsub s4, s6, s4
    fdiv s4, s7, s4
    fdiv s7, s7, s6
    fcmp s3, s4
    b.lt reticle_draw_done
    fcmp s3, s7
    b.hi reticle_draw_done
    ldr s4, [x19, #0x10c]
    ldr s6, reticle_width
    ldr s7, reticle_height
    fmul s4, s4, s6
    fmul s5, s5, s7
    fdiv s4, s3, s4
    fdiv s5, s3, s5
    fmov s6, #1.5
    fmul s5, s5, s6
    fmul v1.4s, v1.4s, v4.s[0]
    fmul v2.4s, v2.4s, v5.s[0]
    fsub v3.4s, v0.4s, v1.4s
    fadd v3.4s, v3.4s, v2.4s
    fadd v4.4s, v0.4s, v1.4s
    fadd v4.4s, v4.4s, v2.4s
    fsub v5.4s, v0.4s, v1.4s
    fsub v5.4s, v5.4s, v2.4s
    fadd v6.4s, v0.4s, v1.4s
    fsub v6.4s, v6.4s, v2.4s
    str q3, [sp]
    stur q4, [sp, #0xc]
    stur q5, [sp, #0x18]
    stur q6, [sp, #0x24]
    mov w8, #-1
    str x8, [sp, #0x30] // RGBA=white, unused field zero
    str xzr, [sp, #0x38] // opaque replacement blend, no extra state
    mov w0, #0x40
    bl 0x4f20d0 // original transient primitive allocator
    cbz x0, reticle_draw_done
    mov x1, x0
    ldp q0, q1, [sp]
    ldp q2, q3, [sp, #0x20]
    stp q0, q1, [x1]
    stp q2, q3, [x1, #0x20]
    mov w0, #13
    adrp x2, 0x4ba000
    add x2, x2, #0xbe0
    mov w3, wzr
    mov w4, #0x1000
    mov x5, xzr
    fmov s0, wzr
    bl 0x4f4790 // native OT entry owns copied payload for this frame
reticle_draw_done:
    ldp x29, x30, [sp, #0x70]
    ldp x19, x20, [sp, #0x60]
    add sp, sp, #0x80
    ret
reticle_max_x: .word 0x43ff8000 // 511
reticle_max_y: .word 0x43df8000 // 447
reticle_width: .word 0x44000000 // 512
reticle_height: .word 0x43e00000 // 448
