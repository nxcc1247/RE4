// R1 SDK append candidate. x0=QFPS, x1=QFPS_OFFSET output, x2=main base,
// x3=24B pitch state at main+B2C800 (explicitly allocated by root).
// One camera producer; input invalidation may atomically clear valid+4.
// State: heldBlend+0,valid+4,player+8,lastInputEpoch+10,staleCount+14.
// Original18520 is called once on every route, with +270 restored afterward.
// Return s0 = exact +270 blend supplied to that original18520 invocation.
// Framing consumes this token, independent of concurrent valid clears.
pitch_sdk:
    stp x29, x30, [sp, #-0x60]!
    stp x19, x20, [sp, #0x10]
    stp x21, x22, [sp, #0x20]
    stp x23, x24, [sp, #0x30]
    stp x25, x26, [sp, #0x40]
    stp w4, w5, [sp, #0x58] // Y bits, cached-pair flag
    mov x19, x0
    mov x23, x20
    mov x20, x1
    mov x21, x2
    mov x22, x3
    ldr w16, pitch_gate_offset
    add x16, x21, x16
    blr x16
    cbz x0, pitch_invalid
    cmp x0, x23
    b.ne pitch_invalid
    mov x24, x1
    ldrb w8, [x19, #0x222]
    cbnz w8, pitch_invalid
    mov w8, #0xC75C
    movk w8, #0xB2, lsl #16
    ldr w8, [x21, x8]
    cbz w8, pitch_invalid
    ldr w9, [x22, #0x10]
    cmp w8, w9
    b.ne pitch_fresh
    ldr w9, [x22, #0x14]
    cmp w9, #8
    b.hs pitch_invalid
    add w9, w9, #1
    str w9, [x22, #0x14]
    cmp w9, #8
    b.hs pitch_invalid
    b pitch_identity
pitch_fresh:
    str w8, [x22, #0x10]
    str wzr, [x22, #0x14]
pitch_identity:
    ldr w8, [x22, #4]
    cbz w8, pitch_capture
    ldr x8, [x22, #8]
    cmp x8, x23
    b.eq pitch_input
pitch_capture:
    // Native producer already changed +270 this frame. Start at neutral;
    // capturing its absolute-stick output would cause a first-input jump.
    str wzr, [x22]
    str x23, [x22, #8]
    mov w8, #1
    str w8, [x22, #4]
pitch_input:
    ldr s0, [x22]
    fabs s1, s0
    fmov s2, #1.0
    fcmp s1, s2
    b.hi pitch_invalid
    ldr w8, [sp, #0x5c]
    cmp w8, #1
    b.ne pitch_r6_uncached
    ldr s1, [sp, #0x58]
    b pitch_r6_response
pitch_r6_uncached:
    ldr w16, pitch_look_offset
    add x16, x21, x16
    blr x16
pitch_r6_response:
    ldr s0, [x22]
    fcmp s1, #0.0
    b.eq pitch_override
    mov w8, #0x5000
    movk w8, #0xB2, lsl #16
    add x8, x21, x8
    ldr x8, [x8, #0xDA0]
    ldr x8, [x8]
    ldr w8, [x8]
    fneg s2, s1
    cmp w8, #0
    fcsel s1, s2, s1, lt
    ldr s2, pitch_speed
    fmul s1, s1, s2
    ldr s2, [x24, #0xA4]
    fmov w8, s2
    ubfx w8, w8, #23, #8
    cmp w8, #255
    b.eq pitch_invalid
    fmov s3, wzr
    fmax s2, s2, s3
    fmov s3, #3.0
    fmin s2, s2, s3
    fmadd s0, s1, s2, s0
    fmov s1, #-1.0
    fmax s0, s0, s1
    fmov s1, #1.0
    fmin s0, s0, s1
    str s0, [x22]
pitch_override:
    ldr w25, [x19, #0x270]
    str s0, [x19, #0x270]
    mov w26, #1
    b pitch_original
pitch_invalid:
    str wzr, [x22, #4]
    mov w26, wzr
pitch_original:
    ldr s0, [x19, #0x270]
    str s0, [sp, #0x50]
    mov x0, x19
    mov x1, x20
    mov w16, #0x8520
    movk w16, #1, lsl #16
    add x16, x21, x16
    blr x16
    cbz w26, pitch_return
    str w25, [x19, #0x270]
pitch_return:
    ldr s0, [sp, #0x50]
    ldp x25, x26, [sp, #0x40]
    ldp x23, x24, [sp, #0x30]
    ldp x21, x22, [sp, #0x20]
    ldp x19, x20, [sp, #0x10]
    ldp x29, x30, [sp], #0x60
    ret
pitch_gate_offset: .word main_r7_camera_gate
pitch_look_offset: .word main_look_vector
pitch_speed: .word 0x3d0f5c29 // 0.035 per native dt unit
