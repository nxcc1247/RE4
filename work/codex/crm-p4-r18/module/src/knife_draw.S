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

.global crm_knife_draw_end_hook
.hidden crm_knife_draw_end_hook
.type crm_knife_draw_end_hook, %function
crm_knife_draw_end_hook:
    sub x2, x30, #0x788
    sub x2, x2, #0x320, lsl #12
    b crm_knife_draw_end
.size crm_knife_draw_end_hook, .-crm_knife_draw_end_hook

// The native pose mixer takes its interpolation count in w6. Only the first
// ready clip after this Leon draw gets the longer arm/torso transition.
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
