// R4 interface extension: x4/w4 is a trusted finite positive float32 speed
// bit-pattern supplied by the caller (normal/aim/walk/run policy is external).
// x2 points to canonical radial-deadzoned signed axes fullscale4096; zero is
// stopped. Matrix/dt/camera/pose guards unchanged; finite local delta bound512.
// Parent MUST initialize w4 on every caller; this is not old ABI compatible.
// x5=optional readable {float viewX,viewZ};0 uses actual G. Frozen vector is
// used only for eligible owned auto-phase2 unheld reload; held aim always0.
// Independent R3 compact candidate. Same ABI/gates/math limits as moving-aim.S.
// x0=P, x1=G, x2=physical-left s32[2], x3=native main+2B86A0; returns P.
// Preserves x18, x19..x30, entire v8..v15, SP, FPCR/FPSR.
// Scratch caller-saved v0..v7/v16..v31, x0..x3/x8..x10/x17 and NZCV.
// Matrix padding/translation is excluded; finite bound is still abs<=4.
// Cross products use FMLS, preserving original scalar FMSUB fused order.
// Determinant keeps original ordered FMUL/FMADD/FMADD; no reduction reassociation.
// Speed policy: held aim30; unheld walk58/RUN140 are caller-selected WEP04 reference values.
// No module assumptions: native apply-motion pointer is supplied by caller.

moving_aim_sdk:
    stp x19, x30, [sp, #-0x40]!
    mrs x8, fpcr
    mrs x9, fpsr
    stp x8, x9, [sp, #0x20]
    mov x19, x0
    mov x17, x3
    add x8, x19, #0xa4
    mov w9, #6
moving_pose_check:
    ldr w10, [x8], #4
    ubfx w10, w10, #23, #8
    cmp w10, #255
    b.eq moving_return
    subs w9, w9, #1
    b.ne moving_pose_check
    ldp w8, w9, [x2]
    scvtf s0, w8
    scvtf s1, w9
    fmul s2, s0, s0
    fmadd s2, s1, s1, s2
    ldr s3, moving_deadzone2
    fcmp s2, s3
    b.le moving_return
    fsqrt s2, s2
    ldr s3, [x1, #0xa4]
    fmov w8, s3
    ubfx w8, w8, #23, #8
    cmp w8, #255
    b.eq moving_return
    fcmp s3, #0.0
    b.le moving_return
    fmov s6, #3.0
    fmin s3, s3, s6
    // Optional frozen horizontal view vector, published before auto phase2.
    // x5 is always initialized by the caller; zero means actual G eye/target.
    cbz x5, moving_actual_view
    ldp s4, s5, [x5]
    b moving_view_ready
moving_actual_view:
    ldr s4, [x1, #0x14c]
    ldr s5, [x1, #0x154]
    ldr s6, [x1, #0x158]
    ldr s7, [x1, #0x160]
    fsub s4, s6, s4
    fsub s5, s7, s5
moving_view_ready:
    fmul s6, s4, s4
    fmadd s6, s5, s5, s6
    fmov w8, s6
    ubfx w8, w8, #23, #8
    cmp w8, #255
    b.eq moving_return
    ldr s7, moving_camera_min2
    fcmp s6, s7
    b.le moving_return
    fsqrt s6, s6
    ldr s7, moving_fullscale
    fmax s7, s2, s7
    fmul s7, s7, s6
    fmov s6, w4
    fmul s3, s3, s6
    fdiv s7, s3, s7
    fmul s16, s4, s1
    fmsub s16, s5, s0, s16
    fmul s17, s5, s1
    fmadd s17, s4, s0, s17
    fmul s4, s16, s7
    fmul s5, s17, s7

    // Rows (a,b,c,a), (d,e,f,d), (g,h,i,g): never bound the translation lane.
    ldr q16, [x19, #0x18]
    ldr q17, [x19, #0x28]
    ldr q18, [x19, #0x38]
    mov v16.s[3], v16.s[0]
    mov v17.s[3], v17.s[0]
    mov v18.s[3], v18.s[0]
    fabs v19.4s, v16.4s
    fabs v20.4s, v17.4s
    fabs v21.4s, v18.4s
    fmax v19.4s, v19.4s, v20.4s
    fmax v19.4s, v19.4s, v21.4s
    fmaxv s6, v19.4s
    fmov s7, #4.0
    fcmp s6, s7
    b.hi moving_return

    // cross(row1,row2): first inverse column, same multiply/fused-subtract.
    ext v19.16b, v17.16b, v17.16b, #4
    ext v20.16b, v17.16b, v19.16b, #8
    ext v21.16b, v18.16b, v18.16b, #4
    ext v24.16b, v18.16b, v21.16b, #8
    fmul v22.4s, v19.4s, v24.4s
    fmls v22.4s, v20.4s, v21.4s
    // cross(row0,row1): third inverse column. Keep row0.yzx/zxy for dot.
    ext v24.16b, v16.16b, v16.16b, #4
    ext v25.16b, v16.16b, v24.16b, #8
    fmul v23.4s, v24.4s, v20.4s
    fmls v23.4s, v25.4s, v19.4s
    fmul s6, s16, s22
    mov s7, v22.s[1]
    fmadd s6, s24, s7, s6
    mov s7, v22.s[2]
    fmadd s6, s25, s7, s6
    fabs s7, s6
    ldr s31, moving_det_min
    fcmp s7, s31
    b.lo moving_return
    fmul v22.4s, v22.4s, v4.s[0]
    fmla v22.4s, v23.4s, v5.s[0]
    dup v6.4s, v6.s[0]
    fdiv v22.4s, v22.4s, v6.4s
    // Fourth result is unused; clear before bound reduction and native vector.
    mov v22.s[3], wzr
    fabs v23.4s, v22.4s
    fmaxv s6, v23.4s
    mov w8, #0x44000000
    fmov s7, w8
    fcmp s6, s7
    b.hi moving_return
    str q22, [sp, #0x10]
    stp xzr, xzr, [sp, #0x30]
    mov x0, x19
    add x1, x19, #0x228
    add x2, sp, #0x10
    add x3, sp, #0x30
    blr x17
moving_return:
    ldp x8, x9, [sp, #0x20]
    msr fpcr, x8
    msr fpsr, x9
    mov x0, x19
    ldp x19, x30, [sp], #0x40
    ret

moving_deadzone2:   .word 0x00000000
moving_camera_min2: .word 0x322bcc77
moving_fullscale:   .word 0x45800000
moving_det_min:     .word 0x38d1b717
