// R1 body framing candidate, inserted AFTER existing chase gate at camera_return.
// x23=original 0x2C offset output; s0=THIS CALL's actual +270 blend token,
// provided by pitch wrapper / original fallback. crm_gate must preserve s0.
// Replaces old P3 pose. Does NOT include/repeat the gate. No persistent state.
// Preserves E1 collision anchor, roll/FOV, and horizontal view yaw/shoulder side.
// Clobbers x9,x16,x17,s0..s7,NZCV. Native finite offsets remain a precondition;
// used pitch and horizontal ray explicitly reject invalid/degenerate values.
// Guard exits do not mutate output. No external calls. 180 B including literals.
camera_framing:
    fabs s1, s0
    fmov s2, #1.0
    fcmp s1, s2
    b.hi camera_pose_done
    fmov w16, s0
    ldp s0, s1, [x23]
    ldr s2, [x23, #8]
    ldr s3, [x23, #0x18]
    ldr s4, [x23, #0x20]
    fsub s3, s3, s0
    fsub s4, s4, s2
    fmul s5, s3, s3
    fmadd s5, s4, s4, s5
    fsqrt s5, s5
    fmov w17, s5
    cbz w17, camera_pose_done
    mov w9, #0x7F800000
    cmp w17, w9
    b.hs camera_pose_done
    fdiv s3, s3, s5
    fdiv s4, s4, s5
    fmul s6, s0, s3
    fmadd s6, s2, s4, s6
    fneg s6, s6
    ldr s7, framing_depth
    fmax s7, s7, s6
    fsub s6, s7, s6
    fmsub s0, s6, s3, s0
    fmsub s2, s6, s4, s2
    fadd s5, s5, s6
    ldr s6, framing_lift
    fadd s1, s1, s6
    ldr s3, framing_center
    fsub s3, s3, s1
    fdiv s3, s3, s7
    fmov s4, w16
    fadd s3, s3, s4
    fmadd s3, s3, s5, s1
    stp s0, s1, [x23]
    str s2, [x23, #8]
    str s3, [x23, #0x1C]
    b camera_pose_done
framing_depth:
    .word 0x453B8000 // 3000.0 min horizontal depth of player origin
framing_lift:
    .word 0x42C80000 // +100.0 eye height only
framing_center:
    .word 0x44610000 // neutral look height at local player origin
