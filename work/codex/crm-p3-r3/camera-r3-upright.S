// Candidate replacement of camera_rotate through camera_columns only.
// Ordinary Chase pin already gated/locked; x21 state, x22 stack base matrix.
// Build a world-up visual camera basis from held baseTarget yaw. Translation
// is untouched; player/skeleton/collision transforms are not written.
// Preserve manual horizontal orbit and relative +274 consumer override.
camera_rotate:
    ldr s8, [x21, #0x14]
    fmov s0, s8
    bl crm_cosf
    fmov s9, s0
    fmov s0, s8
    bl crm_sinf
    fmov s1, wzr
    stp s9, s1, [x22]
    str s0, [x22, #8]
    fmov s2, #1.0
    stp s1, s2, [x22, #0x10]
    str s1, [x22, #0x18]
    fneg s0, s0
    stp s0, s1, [x22, #0x20]
    str s9, [x22, #0x28]
