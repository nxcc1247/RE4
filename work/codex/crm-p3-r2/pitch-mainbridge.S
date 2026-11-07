// Retarget camera wrapper's two BL crm_calc_offset calls to this main bridge.
// Root binds pitch_sdk_delta = pitch_sdk - SDK helper origin 4E7960.
// Caller x0=QFPS,x1=output. Return s0=actual18520 vertical blend on all paths.
// Missing cached SDK pointer retains original18520 and returns its native blend.
pitch_mainbridge:
    adrp x2, 0
    adrp x3, 0xB2C000
    ldr x16, [x3, #0x7A0]
    cbz x16, pitch_bridge_missing
    add x3, x3, #0x800
    add x16, x16, #pitch_sdk_delta
    br x16
pitch_bridge_missing:
    stp x29, x30, [sp, #-0x20]!
    ldr s0, [x0, #0x270]
    str s0, [sp, #0x10]
    bl 0x18520
    ldr s0, [sp, #0x10]
    ldp x29, x30, [sp], #0x20
    ret
