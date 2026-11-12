// v1.1 gyro aiming switch: replace main+0x655D6C `blr x8` in the authored gyro cave.
//
// The cave (main+0x655950..) runs at input poll time. It clears the two yaw/pitch rate
// words before calling its SDK sampler through x8 with
//   x0 = object, w1 = 0 or 0x20, s0 = object[+0xA4]
// (main+0x655D68..0x655D6C). The sampler fills the yaw/pitch rate words at
// main+0xB2C780 / 0xB2C784; the two gate entries at main+0x655E70 and main+0x655E88
// add those rates only while the active word is non-zero.
//
// The patch turns that single call into a call to this stub, which keeps the site a
// real call boundary (the original instruction was already a call, so caller-saved
// registers and the return value pass through unchanged):
//   * the original SDK sampler is ALWAYS called, with x0/w1/s0 intact, and its w0
//     return is preserved.
//   * when crm_settings_word bit 0 is off and crm_gyro_state_addr is non-zero, the
//     stub then writes a single 64-bit zero to the yaw/pitch rate words at
//     state+0 (main+0xB2C780 / 0xB2C784), so both gates add nothing.
//   * the state's +0x14 active word and +0x18 sample number are left untouched so
//     the sampler can stop/restart sensors normally.
// The native code path, the gate code and the C9 scope handoff are untouched.
    .section .text.gyro_poll, "ax", %progbits
    .p2align 2
    .global crm_gyro_poll
    .hidden crm_gyro_poll
    .type crm_gyro_poll, %function
crm_gyro_poll:
    stp     x29, x30, [sp, #-0x10]!
    mov     x29, sp
    blr     x8                          // always call the original SDK sampler
    adrp    x9, crm_settings_word
    ldr     w9, [x9, #:lo12:crm_settings_word]
    tbnz    w9, #0, .Lgyro_ret          // enabled: keep the sampler's rates and w0
    adrp    x9, crm_gyro_state_addr
    ldr     x9, [x9, #:lo12:crm_gyro_state_addr]
    cbz     x9, .Lgyro_ret              // module init found no verified main: never write
    str     xzr, [x9]                   // main+0xB2C780/0xB2C784: zero yaw/pitch rate words
.Lgyro_ret:
    ldp     x29, x30, [sp], #0x10
    ret
    .size crm_gyro_poll, .-crm_gyro_poll
