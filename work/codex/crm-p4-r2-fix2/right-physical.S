// Ordinary camera and its two manual-movement checks only. See hooks.json.
// No caller argument required. Return the existing radial leaf's w0/s0/s1.
// Scratch x0,x8..14,NZCV; x17, x18, all callee-saved GPR/FP, SP and LR survive.
// The original radial leaf preserves FPSR, uses no other persistent state, and
// performs endpoint validation, deadzone and smooth gain for both axes together.
r2_free_physical_look:
    adrp x8, 0xb2c000
    add x8, x8, #0xc00
    add x9, x8, #0xc0
    ldar w10, [x9]
    cbz w10, r2_free_look_zero
    add x9, x8, #0xe8
    ldar w9, [x9]
    cmp w9, w10
    b.ne r2_free_look_zero
    // The upstream normalizer resets both owners on every new poll. The
    // snapshot producer checked that its descriptor was the live native slot.
    ldar x11, [x8]
    cbz x11, r2_free_look_zero
    add x9, x8, #0x10
    ldar x12, [x9]
    cbz x12, r2_free_look_zero
    ldr w9, [x8, #0x28]
    cmp w9, #1
    b.ne r2_free_look_zero
    // inputType gates native MID-to-PAD copying at 260BFC, not the confirmed
    // physical Npad snapshot. The publisher still commits the epoch on its
    // native-fallback arm. Do not strand valid physical input in such frames.
    ldr w13, [x8, #0xc4]
    cmp w13, #1
    b.eq r2_free_look_right
    cmp w13, #2
    b.ne r2_free_look_zero
    // Explicit native swap: the existing control configuration maps this
    // camera to the other physical stick. Its pair uses the same raw owner.
    ldr x14, [x8, #0x20]
    b r2_free_look_check
r2_free_look_right:
    ldr x14, [x8, #0xd8]
r2_free_look_check:
    // Recheck owners, route and both generation counters after the pair read.
    // Losing the cold-start/scene handoff race must mean neutral for this tick.
    dmb ishld
    ldar x9, [x8]
    cmp x9, x11
    b.ne r2_free_look_zero
    add x9, x8, #0x10
    ldar x9, [x9]
    cmp x9, x12
    b.ne r2_free_look_zero
    ldr w9, [x8, #0x28]
    cmp w9, #1
    b.ne r2_free_look_zero
    ldr w9, [x8, #0xc4]
    cmp w9, w13
    b.ne r2_free_look_zero
    add x9, x8, #0xe8
    ldar w9, [x9]
    cmp w9, w10
    b.ne r2_free_look_zero
    add x9, x8, #0xc0
    ldar w9, [x9]
    cmp w9, w10
    b.ne r2_free_look_zero
    mov w8, w14
    lsr x9, x14, #32
    mov w10, #32767
    b 0x2a5cf8
r2_free_look_zero:
    mov w8, wzr
    mov w9, wzr
    mov w10, #32767
    b 0x2a5cf8
