// Same-module adaptation of independently reviewed ground candidate; native calls remain direct.
// R3 native foot-support wrapper; called instead of main292A68 BL82B0.
// All original args unchanged. x17=main base; original IK x28=P,
// x21=IK root, x26=ankle effector remain valid and are preserved.
// Native query at animated toe is always executed. Player ordinary walk/run/
// stand/aim only, heel-to-toe leg chains only: add one query at the mirrored
// toe local-Z contact. Return support=max(toeFloor,heelFloor-worldDeltaY),
// capped to +256 world units. Character root and animation timing are untouched.
ground_heel:
    sub sp, sp, #0xa0
    stp x19, x20, [sp, #0x70]
    stp x21, x22, [sp, #0x80]
    stp x29, x30, [sp, #0x90]
    stp s0, s1, [sp, #0x60]
    mov x20, x0
    mov x22, x21
    mov x21, x1
    bl 0x82b0
    str s0, [sp, #0x68]
    adrp x8, 0x113b000
    ldr x8, [x8, #0x398]
    cmp x8, x28
    b.ne ground_heel_done
    ldrh w8, [x28, #0x114]
    cmp w8, #0x300
    b.ls ground_heel_state
    cmp w8, #0x600
    b.ne ground_heel_done
ground_heel_state:
    // Packed main/move comparison above must still reject nonzero main.
    tst w8, #0xff
    b.ne ground_heel_done
    ldr w8, [x22, #0x1d8]
    tbnz w8, #4, ground_heel_done
    tbz w8, #8, ground_heel_done
    fmov w8, s0
    ldr w9, ground_no_floor
    cmp w8, w9
    b.eq ground_heel_done
    ubfx w8, w8, #23, #8
    cmp w8, #255
    b.eq ground_heel_done
    ldr x8, [x26, #0x108]
    cbz x8, ground_heel_done
    ldr s0, [x8, #0xac]
    fabs s1, s0
    fmov s2, #16.0
    fmul s2, s2, s2
    fcmp s1, s2
    b.hi ground_heel_done
    fadd s0, s0, s0
    fneg s0, s0
    str s0, [sp, #0x50]
    add x0, x28, #0x18
    add x1, x26, #0x48
    mov x2, sp
    bl 0x279460
    ldr s6, [sp, #0x50]
    ldr s0, [sp, #8]
    ldr s1, [sp, #0x18]
    ldr s2, [sp, #0x28]
    fmul s0, s0, s6
    fmul s1, s1, s6
    fmul s2, s2, s6
    str s1, [sp, #0x50]
    ldp s3, s4, [x21]
    ldr s5, [x21, #8]
    fadd s0, s0, s3
    fadd s1, s1, s4
    fadd s2, s2, s5
    stp s0, s1, [sp, #0x40]
    str s2, [sp, #0x48]
    mov x0, x20
    add x1, sp, #0x40
    mov x2, xzr
    mov w3, wzr
    ldp s0, s1, [sp, #0x60]
    bl 0x82b0
    fmov w8, s0
    ldr w9, ground_no_floor
    cmp w8, w9
    b.eq ground_heel_done
    ldr s1, [sp, #0x50]
    fsub s0, s0, s1
    ldr s1, [sp, #0x68]
    fmov s2, #16.0
    fmul s2, s2, s2
    fadd s2, s1, s2
    fcmp s0, s2
    // NaN or an implausibly high heel floor leaves the native result intact.
    b.hi ground_heel_done
    fmax s0, s0, s1
    str s0, [sp, #0x68]
ground_heel_done:
    ldr s0, [sp, #0x68]
    ldp x19, x20, [sp, #0x70]
    ldp x21, x22, [sp, #0x80]
    ldp x29, x30, [sp, #0x90]
    add sp, sp, #0xa0
    ret
ground_no_floor: .word 0xc7c35000
