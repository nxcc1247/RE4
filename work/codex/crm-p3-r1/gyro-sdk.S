// SDK F7C7B7A90ECDC2D41C97508CC7236B8AF973B76C, entry sdk+4E7960.
// ABI: x0 -> 128-byte aligned private state; w1 preferred Npad ID 0 or 0x20;
// s0 frame delta. Returns w0=1 iff a fresh sample was published, else zero.
// +00 yawDelta f32, +04 pitchDelta f32; +08 selected Npad ID, +0C style;
// +10 sensor handle u32, +14 active u32, +18 last sample number u64.
// +20..7F reserved. Entire state must initially be zero. One producer only.
// An aligned 64-bit store publishes both deltas together. Consumers never
// write this state. Invalid/repeated/initial samples publish zero deltas.
// SDK APIs are proven dynamic exports in the exact shipped SDK. Public SDK
// wrappers may abort on an IPC/service failure; a void Start API has no result
// that this shim can inspect. Handle-count/state failures fail closed here.
// No SDK original-function hook, main absolute address, config/menu/file I/O.

gyro_sdk:
    sub sp, sp, #0xb0
    stp x29, x30, [sp, #0x60]
    add x29, sp, #0x60
    stp x19, x20, [sp, #0x70]
    stp x21, x22, [sp, #0x80]
    str d8, [sp, #0x90]
    mov x19, x0
    str xzr, [x19]
    fmov s8, s0
    // Same valid dt range as shipped sampler: 0 < dt <= 4, finite.
    fcmp s8, #0.0
    b.le gyro_zero
    b.vs gyro_zero
    fmov s1, #4.0
    fcmp s8, s1
    b.hi gyro_zero
    cmp w1, #0x20
    csel w20, w1, wzr, eq
    str w20, [sp, #0x58]
    add x0, sp, #0x58
    bl gyro_sdk_style
    ands w21, w0, #7
    b.ne gyro_choose
    eor w20, w20, #0x20
    str w20, [sp, #0x58]
    add x0, sp, #0x58
    bl gyro_sdk_style
    ands w21, w0, #7
    b.eq gyro_disconnected
gyro_choose:
    // Preference matches shipped sampler: FullKey, Handheld, JoyDual.
    tbnz w21, #0, gyro_fullkey
    tbnz w21, #1, gyro_handheld
    mov w21, #4
    mov w22, #2
    b gyro_selected
gyro_fullkey:
    mov w21, #1
    mov w22, #1
    b gyro_selected
gyro_handheld:
    mov w21, #2
    mov w22, #1
gyro_selected:
    ldr w8, [x19, #0x14]
    cbz w8, gyro_start
    ldp w8, w9, [x19, #8]
    cmp w8, w20
    ccmp w9, w21, #0, eq
    b.eq gyro_read
    add x0, x19, #0x10
    bl gyro_sdk_stop
    str wzr, [x19, #0x14]
gyro_start:
    str xzr, [x19, #0x18]
    str xzr, [sp]
    mov x0, sp
    mov w1, w22
    add x2, sp, #0x58
    mov w3, w21
    bl gyro_sdk_handles
    cbz w0, gyro_zero
    cmp w0, w22
    b.hi gyro_zero
    sub w0, w0, #1
    ldr w8, [sp, w0, uxtw #2]
    str w8, [x19, #0x10]
    add x0, x19, #0x10
    bl gyro_sdk_start
    stp w20, w21, [x19, #8]
    mov w8, #1
    str w8, [x19, #0x14]
gyro_read:
    movi v0.2d, #0
    stp q0, q0, [sp]
    stp q0, q0, [sp, #0x20]
    stp q0, q0, [sp, #0x40]
    mov x0, sp
    add x1, x19, #0x10
    bl gyro_sdk_state
    ldrb w8, [sp, #0x58]
    tbz w8, #0, gyro_zero
    ldr x8, [sp, #8]
    cbz x8, gyro_zero
    ldr x9, [x19, #0x18]
    cmp x8, x9
    b.eq gyro_zero
    str x8, [x19, #0x18]
    cbz x9, gyro_zero
    ldr s1, [sp, #0x1c]
    cmp w21, #2
    ldr s2, [sp, #0x20]
    ldr s3, [sp, #0x24]
    fcsel s2, s2, s3, eq
    fabs s3, s1
    fabs s4, s2
    fmov s5, #8.0
    fcmp s3, s5
    b.hi gyro_zero
    fcmp s4, s5
    b.hi gyro_zero
    ldr s5, gyro_deadzone
    fcmp s3, s5
    fmov s6, wzr
    fcsel s1, s6, s1, lo
    fcmp s4, s5
    fcsel s2, s6, s2, lo
    ldr s3, gyro_pitch_scale
    ldr s4, gyro_yaw_scale
    fmul s1, s1, s3
    fmul s2, s2, s4
    fmul s1, s1, s8
    fmul s2, s2, s8
    fmov s3, #1.5
    fmul s3, s2, s3
    cmp w21, #2
    fcsel s0, s2, s3, eq
    mov v0.s[1], v1.s[0]
    str d0, [x19]
    mov w0, #1
    b gyro_return
gyro_disconnected:
    ldr w8, [x19, #0x14]
    cbz w8, gyro_reset
    add x0, x19, #0x10
    bl gyro_sdk_stop
gyro_reset:
    str wzr, [x19, #0x14]
    str xzr, [x19, #0x18]
gyro_zero:
    mov w0, wzr
gyro_return:
    ldr d8, [sp, #0x90]
    ldp x21, x22, [sp, #0x80]
    ldp x19, x20, [sp, #0x70]
    ldp x29, x30, [sp, #0x60]
    add sp, sp, #0xb0
    ret
gyro_pitch_scale: .word 0x3e088889 // +0.1333333403
gyro_yaw_scale:   .word 0x3e567750 // +0.2094395161; non-Handheld additionally *1.5
gyro_deadzone:    .word 0x3a1d4952 // 0.0006000000285
