
// A matching Leon handgun session alone retains acquisition on manual input.
ds2_first_manual:
    cbz w8, ds2_first_next
    stp x9, x10, [sp, #-32]!
    mrs x9, nzcv
    str x9, [sp, #16]
    adrp x10, 0xb2c000
    ldr w10, [x10, #0xf60]
    cbz w10, ds2_first_cancel
    ldr w9, [x21, #0x1c]
    cbz w9, ds2_first_cancel
    cmp w9, w10
    b.ne ds2_first_cancel
ds2_first_cont:
    ldr x9, [sp, #16]
    msr nzcv, x9
    ldp x9, x10, [sp], #32
ds2_first_next:
    b 0x4e2d08
ds2_first_cancel:
    ldr x9, [sp, #16]
    msr nzcv, x9
    ldp x9, x10, [sp], #32
    b 0x4fb264

ds2_warm_manual:
    cbz w8, ds2_warm_next
    stp x9, x10, [sp, #-32]!
    mrs x9, nzcv
    str x9, [sp, #16]
    adrp x10, 0xb2c000
    ldr w10, [x10, #0xf60]
    cbz w10, ds2_warm_done
    ldr w9, [x20, #0x1c]
    cbz w9, ds2_warm_done
    cmp w9, w10
    b.ne ds2_warm_done
ds2_warm_cont:
    ldr x9, [sp, #16]
    msr nzcv, x9
    ldp x9, x10, [sp], #32
ds2_warm_next:
    b 0x5331a8
ds2_warm_done:
    ldr x9, [sp, #16]
    msr nzcv, x9
    ldp x9, x10, [sp], #32
    b 0x542b68
