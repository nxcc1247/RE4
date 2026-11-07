// Relocatable P3 math/native displacement only; assemble at any module offset.
// ABI x0=P, x1=G, x2=&{s32 physicalLeftX, physicalLeftY},
//     x3=mainBase+0x2B86A0 (verified native apply-motion-delta function).
// Returns x0=P. Caller owns weapon/UI/collision/snapshot/epoch gating.
// Uses actual G+14C/154 eye X/Z and G+158/160 target X/Z, dt at G+A4.
// Preserves x18, all callee-saved registers, SP, FPCR and FPSR.
// Only caller-saved SIMD s0..7,s16..31 are used. No external math calls.
// New TUNABLE speed=30 world units/frame at dt=1; not a recovered aim speed.
// At 30fps this is 900 units/s; world-to-metre conversion is not established.
// Full 3x3 inverse supports root pitch/roll/scale/shear, not just yaw.
// Fail closed: nonfinite dt/camera/P pose/matrix, camera horizontal length<=.0001,
// matrix entries |v|>4, |det|<.0001, or any required local delta |v|>256.
// Matrix bounds are corruption/conditioning guards, not gameplay state gates.
// Stick magnitude <=30 is deadzone. Speed amplitude=min(magnitude/63,1).
// Original native helper adds an all-zero angular delta; no facing is changed.

moving_aim:
    sub sp, sp, #0x50
    stp x19, x20, [sp, #0x30]
    stp x29, x30, [sp, #0x40]
    mrs x8, fpcr
    mrs x9, fpsr
    stp x8, x9, [sp, #0x20]
    mov x19, x0
    mov x20, x3
    // Caller has validated pointers; validate finite original position/angles.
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
    ldr s4, [x1, #0x14c]
    ldr s5, [x1, #0x154]
    ldr s6, [x1, #0x158]
    ldr s7, [x1, #0x160]
    fsub s4, s6, s4
    fsub s5, s7, s5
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
    ldr s6, moving_speed
    fmul s3, s3, s6
    fdiv s7, s3, s7
    // P2 convention: desiredYaw=cameraYaw-atan2(Lx,Ly).
    fmul s16, s4, s1
    fmsub s16, s5, s0, s16
    fmul s17, s5, s1
    fmadd s17, s4, s0, s17
    fmul s4, s16, s7
    fmul s5, s17, s7
    // Root R rows a,b,c; d,e,f; g,h,i from the 3x4 matrix at P+18.
    ldp s16, s17, [x19, #0x18]
    ldr s18, [x19, #0x20]
    ldp s19, s20, [x19, #0x28]
    ldr s21, [x19, #0x30]
    ldp s22, s23, [x19, #0x38]
    ldr s24, [x19, #0x40]
    fabs s6, s16
    fabs s7, s17
    fmax s6, s6, s7
    fabs s7, s18
    fmax s6, s6, s7
    fabs s7, s19
    fmax s6, s6, s7
    fabs s7, s20
    fmax s6, s6, s7
    fabs s7, s21
    fmax s6, s6, s7
    fabs s7, s22
    fmax s6, s6, s7
    fabs s7, s23
    fmax s6, s6, s7
    fabs s7, s24
    fmax s6, s6, s7
    fmov s7, #4.0
    fcmp s6, s7
    b.hi moving_return
    // Cofactors needed for inverse * (worldX,0,worldZ).
    fmul s25, s20, s24
    fmsub s25, s21, s23, s25  // ei-fh
    fmul s26, s21, s22
    fmsub s26, s19, s24, s26  // fg-di
    fmul s27, s19, s23
    fmsub s27, s20, s22, s27  // dh-eg
    fmul s28, s17, s21
    fmsub s28, s18, s20, s28  // bf-ce
    fmul s29, s18, s19
    fmsub s29, s16, s21, s29  // cd-af
    fmul s30, s16, s20
    fmsub s30, s17, s19, s30  // ae-bd
    fmul s6, s16, s25
    fmadd s6, s17, s26, s6
    fmadd s6, s18, s27, s6
    fabs s7, s6
    ldr s31, moving_det_min
    fcmp s7, s31
    b.lo moving_return
    fmul s0, s25, s4
    fmadd s0, s28, s5, s0
    fdiv s0, s0, s6
    fmul s1, s26, s4
    fmadd s1, s29, s5, s1
    fdiv s1, s1, s6
    fmul s2, s27, s4
    fmadd s2, s30, s5, s2
    fdiv s2, s2, s6
    fabs s6, s0
    fabs s7, s1
    fmax s6, s6, s7
    fabs s7, s2
    fmax s6, s6, s7
    fmov s7, #16.0
    fmul s7, s7, s7
    fcmp s6, s7
    b.hi moving_return
    stp s0, s1, [sp]
    str s2, [sp, #8]
    stp xzr, xzr, [sp, #0x10]
    mov x0, x19
    add x1, x19, #0x228
    mov x2, sp
    add x3, sp, #0x10
    blr x20
moving_return:
    ldp x8, x9, [sp, #0x20]
    msr fpcr, x8
    msr fpsr, x9
    mov x0, x19
    ldp x19, x20, [sp, #0x30]
    ldp x29, x30, [sp, #0x40]
    add sp, sp, #0x50
    ret

moving_deadzone2:  .word 0x44610000 // 900.0
moving_camera_min2: .word 0x322bcc77 // 1e-8 (horizontal distance >0.0001)
moving_fullscale:  .word 0x427c0000 // 63.0
moving_speed:      .word 0x41f00000 // 30.0, new tunable
moving_det_min:    .word 0x38d1b717 // 0.0001
