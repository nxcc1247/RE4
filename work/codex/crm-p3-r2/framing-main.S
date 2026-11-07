// R2 inline framing, after ordinary Chase gate and original18520.
// x23=offsets; s0=THIS CALL's actual native vertical blend in [-1,1].
// The body pivot is local Y1050 in the original horizontal view plane.
// Keep the plane's lateral/shoulder displacement and its horizontal yaw.
// Orbit E0 around that pivot, changing BOTH eye position and target.
// p>=0: sin(viewPitch)=0.65*p-0.35; p<0: 0.5*p-0.35.
// Bounds +17.46deg/-58.21deg; radius chosen for neutral depth2700.
// E1 collision anchor, roll and FOV remain byte-identical.
// No external calls, no state, no stack. Clobbers x9/x16/x17,s0..s7,NZCV.
// Finite native horizontal offsets are a precondition; degenerate/invalid
// input or horizontal ray exits without writes. Original collision follows.
camera_orbit_framing:
    fabs s1, s0
    fmov s2, #1.0
    fcmp s1, s2
    b.hi camera_pose_done
    fmov w16, s0
    ldr s0, [x23]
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
    // Subtract eye's axial component: L=E-n*dot(E,n).
    fmul s6, s0, s3
    fmadd s6, s2, s4, s6
    fmsub s0, s6, s3, s0
    fmsub s2, s6, s4, s2
    fmov s5, w16
    fcmp s5, #0.0
    ldr s6, orbit_up_gain
    fmov s7, #0.5
    fcsel s6, s6, s7, ge
    ldr s7, orbit_pitch_bias
    fmadd s5, s5, s6, s7
    fmov s6, #1.0
    fmsub s6, s5, s5, s6
    fsqrt s6, s6
    ldr s7, orbit_radius
    fmul s6, s6, s7
    ldr s1, orbit_pivot_y
    fmsub s5, s5, s7, s1
    str s0, [x23, #0x18]
    str s2, [x23, #0x20]
    str s1, [x23, #0x1C]
    fmsub s0, s6, s3, s0
    fmsub s2, s6, s4, s2
    stp s0, s5, [x23]
    str s2, [x23, #8]
    b camera_follow
orbit_up_gain: .word 0x3F266666 // float32 0.65
orbit_pitch_bias: .word 0xBEB33333 // float32 -0.35
orbit_radius: .word 0x453424E9 // float32 2700/sqrt(1-.35^2)
orbit_pivot_y: .word 0x44834000 // 1050.0
