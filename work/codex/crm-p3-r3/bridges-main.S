// P3 shared state, main-relative:
// B2C740..77F original P2; B2C780..79F sensor; 7A0 SDK ptr; 7A8 subsdk ptr.
// 7B0 staging Lx/Ly/Rx/Ry (s32). 7C0 synthetic aim input 24B.
// 7D8 active snapshot player; 7E0 epoch; 7E4 last move epoch; 7E8 spare.
// 7F0 snapshot left pair. Remaining 8B reserved. Single game input producer.
input_hook:
    mov x28, x8
    mrs x26, fpcr
    mrs x27, fpsr
    adrp x25, 0
    adrp x9, 0xb2c000
    ldr x9, [x9, #0x7a0]
    cbz x9, input_missing
    add x9, x9, #516
    br x9
input_missing:
    // No FP instruction or write to x8 occurs on the missing-SDK path.
    ldr x9, [x24, #0x10]
    b 0x260aa0

physical_snapshot:
    stp x9, x10, [sp, #-16]!
    adrp x8, 0xb2c000
    add x8, x8, #0x7b0
    ldr x9, [x19]
    str x9, [x8]
    ldrsb w9, [x19, #8]
    ldrsb w10, [x19, #9]
    stp w9, w10, [x8, #8]
    ldp x9, x10, [sp], #16
    ldr w8, [x21]
    b 0x260168

aim_pointer_legacy:
    ldr x20, [x20, #0xdc0]
    mov w12, w8
    adrp x1, 0
    mov x2, x19
    adrp x9, 0xb2c000
    ldr x9, [x9, #0x7a8]
    cbz x9, aim_legacy_done
    mov w0, #2
    blr x9
    cbz x0, aim_legacy_done
    mov x20, x0
    mov w12, wzr
aim_legacy_done:
    mov w8, w12
    b 0x33e0fc
aim_pointer_alternate:
    ldr x21, [x21, #0xdc0]
    mov w12, w8
    adrp x1, 0
    mov x2, x19
    adrp x9, 0xb2c000
    ldr x9, [x9, #0x7a8]
    cbz x9, aim_alternate_done
    mov w0, #2
    blr x9
    cbz x0, aim_alternate_done
    mov x21, x0
    mov w12, wzr
aim_alternate_done:
    mov w8, w12
    b 0x33e7bc

movement_hook:
    mov w0, #1
    b common_subsdk_bridge
layer_mainbridge:
    mov w0, #3
common_subsdk_bridge:
    stp x29, x30, [sp, #-16]!
    adrp x1, 0
    mov x2, x19
    adrp x16, 0xb2c000
    ldr x16, [x16, #0x7a8]
    cbz x16, common_subsdk_done
    blr x16
common_subsdk_done:
    mov x0, x19
    ldp x29, x30, [sp], #16
    ret
