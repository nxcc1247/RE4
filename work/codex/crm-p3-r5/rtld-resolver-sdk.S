// Called from gyro_poll with its preserved x19=main+B2C780 sensor/state.
// Permanent mainGOT B24CE0 = x19 - 0x8000 + 0x560, installed by RTLD.
// Pure GPR, caller-save scratch only; no sampling or IPC, no frame mutation.
sdk_rtld_resolve:
    ldr x8, [x19, #0x68]
    cbnz x8, sdk_rtld_done
    sub x8, x19, #8, lsl #12
    ldr x8, [x8, #0x560]
    cbz x8, sdk_rtld_done
    ldr w9, [x8, #0x3cc]
    ldr w10, sdk_rtld_signature
    cmp w9, w10
    b.ne sdk_rtld_done
    add x8, x8, #0x3d0
    str x8, [x19, #0x68]
sdk_rtld_done:
    ret
sdk_rtld_signature: .word 0x35525443
