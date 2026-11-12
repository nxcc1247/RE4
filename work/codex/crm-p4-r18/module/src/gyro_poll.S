// main+0x655D6C SDK sampler wrapper. Preserve w0 and the sensor lifecycle.
// Suppress only the two published aim rates when disabled or drawing the knife.
.section .text.gyro_poll, "ax", %progbits
    .p2align 2
    .global crm_gyro_poll
    .hidden crm_gyro_poll
    .type crm_gyro_poll, %function
crm_gyro_poll:
    stp     x29, x30, [sp, #-0x10]!
    mov     x29, sp
    blr     x8                          // always call the original SDK sampler first
    adrp    x10, crm_gyro_state_addr
    ldr     x10, [x10, #:lo12:crm_gyro_state_addr]
    cbz     x10, .Lgyro_ret             // no validated main state: never write
    adrp    x9, crm_settings_word
    ldr     w9, [x9, #:lo12:crm_settings_word]
    tbz     w9, #0, .Lgyro_suppress     // bit0 clear: suppress independently of pPL
    // x11 = gyro_state_addr + (0x113b398 - 0xb2c780) = gyro_state_addr + 0x60EC18
    movz    x11, #0xEC18
    movk    x11, #0x60, lsl #16
    add     x11, x10, x11
    ldr     x11, [x11]                  // dereference to reach pPL
    cbz     x11, .Lgyro_ret             // pPL not resolved: leave rates alone
    ldrh    w12, [x11, #0x114]          // native pPL state word
    cmp     w12, #0x0B00
    b.ne    .Lgyro_ret                  // not knife: leave rates alone
.Lgyro_suppress:
    str     xzr, [x10]                  // zero yaw/pitch rate words (8 bytes)
.Lgyro_ret:
    ldp     x29, x30, [sp], #0x10
    ret
    .size crm_gyro_poll, .-crm_gyro_poll
