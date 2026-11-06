// Ordinary preview uses the projected first native beam. The live gun laser
// and bullet routines retain their original instructions and own aiming.
reticle_camera_tail:
    stp x29, x30, [sp, #-16]!
    bl 0xfdb0
    bl reticle_update
    ldp x29, x30, [sp], #16
    ret

reticle_update:
    stp x29, x30, [sp, #-32]!
    stp x19, x20, [sp, #16]
    adrp x8, 0x124e000
    ldr x8, [x8, #0xc50]
    tbnz x8, #4, reticle_done // hide on aim press even before native state changes
    tbnz x8, #6, reticle_done // actual final KEY_RUN / sprint
    tbnz x8, #11,reticle_done // knife/control action begins
    bl crm_gate
    cbz x0, reticle_done
    ldrb w8, [x0, #0x115]
    cmp w8, #2 // no run, gun, inventory or unheld reload
    b.hi reticle_done
    mov x19,x0
    mov x20,x1
    bl preview_r6_update // x0 = player, x1 = camera/game owner from crm_gate
    cbnz w0,reticle_done
    mov x0,x19
    mov x1,x20
    bl preview_r7_hint
reticle_done:
    ldp x19,x20,[sp,#16]
    ldp x29, x30, [sp], #32
    ret

// x0=G, x1=world point, w2=0 for a verified hit, 1 for a direction estimate.
// One native OT node owns the entire point packet. Its callback draws the
// charcoal border, white center and (on an estimate) a small charcoal inset.
reticle_draw:
    sub sp,sp,#0x70
    stp x19,x20,[sp,#0x30]
    stp x21,x22,[sp,#0x40]
    stp x23,x30,[sp,#0x50]
    stp d8,d9,[sp,#0x60]
    mov x19,x0
    mov x20,x1
    mov w21,w2
    ldp s0,s1,[x20]
    ldr s2,[x20,#8]
    mov x0,sp
    bl 0x4e10c0
    cbz w0,reticle_draw_skip
    ldp s0,s1,[sp]
    fmov s2,#2.0
    fcmp s0,s2
    b.lo reticle_draw_skip
    fcmp s1,s2
    b.lo reticle_draw_skip
    mov w8,#510
    scvtf s2,w8
    fcmp s0,s2
    b.hi reticle_draw_skip
    mov w8,#446
    scvtf s2,w8
    fcmp s1,s2
    b.hi reticle_draw_skip
    ldr q0,[x20]
    mov w8,#0x3f800000
    mov v0.s[3],w8
    add x8,x19,#0xd8
    ldr q1,[x8,#0x20]
    fmul v1.4s,v1.4s,v0.4s
    faddp v1.4s,v1.4s,v1.4s
    faddp s0,v1.2s
    fneg s0,s0
    fcmp s0,#0.0
    b.le reticle_draw_skip
    ldr s1,[x19,#0x10c]
    ldr s2,[x19,#0x120]
    fcmp s1,#0.0
    b.le reticle_draw_skip
    fcmp s2,#0.0
    b.le reticle_draw_skip
    mov w8,#512
    mov w9,#448
    scvtf s3,w8
    scvtf s4,w9
    fmul s1,s1,s3
    fmul s2,s2,s4
    fdiv s8,s0,s1
    fdiv s9,s0,s2
    mov w8,#0x7f800000
    fmov w9,s8
    cmp w9,w8
    b.hs reticle_draw_skip
    fmov w9,s9
    cmp w9,w8
    b.hs reticle_draw_skip
    mov w0,#0xc8
    bl 0x4f20d0
    cbz x0,reticle_draw_skip
    mov x22,x0
    mov w8,#2
    cbz w21,reticle_count_ready
    mov w8,#3
reticle_count_ready:
    str w8,[x22,#0xc0]
    mov x0,x22
    fmov s0,#3.75
    mov w4,#0x22ff
    movk w4,#0x2222,lsl #16 // native quad extracts packed RGBA in MSB order
    bl reticle_color_quad
    add x0,x22,#0x40
    fmov s0,#2.50
    mov w4,#-1
    bl reticle_color_quad
    cbz w21,reticle_queue
    add x0,x22,#0x80
    fmov s0,#1.25
    mov w4,#0x22ff
    movk w4,#0x2222,lsl #16
    bl reticle_color_quad
reticle_queue:
    mov w0,#13
    mov x1,x22
    adrp x2,0
    ldr w8,reticle_callback_offset
    add x2,x2,x8
    mov w3,wzr
    mov w4,#0x1000
    mov x5,xzr
    fmov s0,wzr
    bl 0x4f4790
    mov w8,#0xffff
    cmp w0,w8
    cset w0,ne
    b reticle_draw_return
reticle_draw_skip:
    mov w0,wzr
reticle_draw_return:
    ldp d8,d9,[sp,#0x60]
    ldp x23,x30,[sp,#0x50]
    ldp x21,x22,[sp,#0x40]
    ldp x19,x20,[sp,#0x30]
    add sp,sp,#0x70
    ret

// A rectangular ring occupies under four logical pixels. Exact and approximate
// points share the same center and keep a visible edge on light or dark walls.
reticle_color_quad:
    ldr q3,[x20]
    add x8,x19,#0xd8
    ldp q1,q2,[x8]
    fmul s4,s8,s0
    fmul s5,s9,s0
    fmul v1.4s,v1.4s,v4.s[0]
    fmul v2.4s,v2.4s,v5.s[0]
    fsub v4.4s,v3.4s,v1.4s
    fadd v4.4s,v4.4s,v2.4s
    fadd v5.4s,v3.4s,v1.4s
    fadd v5.4s,v5.4s,v2.4s
    fsub v6.4s,v3.4s,v1.4s
    fsub v6.4s,v6.4s,v2.4s
    fadd v7.4s,v3.4s,v1.4s
    fsub v7.4s,v7.4s,v2.4s
    str q4,[x0]
    stur q5,[x0,#0xc]
    stur q6,[x0,#0x18]
    stur q7,[x0,#0x24]
    str w4,[x0,#0x30]
    stur xzr,[x0,#0x34]
    str wzr,[x0,#0x3c]
    ret

reticle_packet_draw:
    stp x19,x30,[sp,#-16]!
    mov x19,x0
    bl 0x4babe0
    add x0,x19,#0x40
    bl 0x4babe0
    ldr w8,[x19,#0xc0]
    cmp w8,#3
    b.ne reticle_packet_done
    add x0,x19,#0x80
    bl 0x4babe0
reticle_packet_done:
    ldp x19,x30,[sp],#16
    ret
reticle_callback_offset: .word reticle_packet_draw
