// Called only from the main camera wrapper, with its saved-register contract.
// x20=P, x21=main+B2C740, x22=base, x23=offset, x24=QFPS, x25=G.
// Tail-dispatch preserves main return address; follow_camera is AAPCS64.
rtld_follow_bridge:
    ldr x16, [x21, #0x68]
    cbz x16, rtld_follow_missing
    mov x0, x22
    mov x1, x23
    add x2, x21, #0xE0
    movz x3, #0x2FA0
    movk x3, #0x8B, lsl #16
    sub x3, x21, x3
    mov x4, x20
    mov w5, wzr
    ldrb w6, [x24, #0x222]
    // Pitch freshness uses the input epoch and clears valid after eight stale
    // frames. Do not keep positional history when that producer is absent.
    ldur w7, [x2, #-0x1C]
    cmp w7, #0
    cset w7, eq
    orr w6, w6, w7
    ldr s0, [x25, #0xA4]
    add x16, x16, #follow_subsdk_delta
    br x16
rtld_follow_missing:
    ret
