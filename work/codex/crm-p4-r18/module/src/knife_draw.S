.section .text.knife_draw,"ax",%progbits
.p2align 2
.global crm_knife_draw_layer
.hidden crm_knife_draw_layer
.type crm_knife_draw_layer, %function
crm_knife_draw_layer:
    adrp x16, __module_start
    movz x17, #0x8000
    movk x17, #0x23b, lsl #16
    sub x16, x16, x17

    // The two original draw callers have Leon in x19. A successful knife
    // capture owns the upper-body seed for this draw.
    add x8, x16, #0xb2c, lsl #12
    add x8, x8, #0xfc0
    ldar x9, [x8]
    cbz x9, .Ldraw_native
    cmp x9, x19
    b.ne .Ldraw_native
    ldrh w9, [x19, #0x114]
    cmp w9, #0xb00
    b.ne .Ldraw_native
    ldr w9, [x8, #0x14]
    cmp w9, #2
    b.lo .Ldraw_native

    // Keep full precision in the native controller. Only fade the draw
    // animation's vertical layer, reaching full weight at its ready frame.
    ldr s1, [x19, #0x2fc]
    fmov s2, #10.0
    fdiv s1, s1, s2
    fmov s2, wzr
    fmaxnm s1, s1, s2
    fmov s2, #1.0
    fmin s1, s1, s2
    fadd s2, s1, s1
    fmov s3, #3.0
    fsub s2, s3, s2
    fmul s1, s1, s1
    fmul s1, s1, s2
    fmul s0, s0, s1

.Ldraw_native:
    add x16, x16, #0x319, lsl #12
    add x16, x16, #0x20
    br x16
.size crm_knife_draw_layer, .-crm_knife_draw_layer
