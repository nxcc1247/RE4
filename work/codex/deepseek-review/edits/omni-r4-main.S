// R4 raw left-stick side channel. Original HID/menu input remains untouched.
// Multiple accepted Npad reports may share one native output (x20). The first
// accepted report publishes raw x22 axes; a repeat for the same owner uses the
// native merged w26/w28/w27/w8 axes. gyro_poll already clears +C00/+C10 each
// poll, so no reset is added here. Each lane is widened with MOV W then packed
// via 64-bit ORR with LSL #32, so the low half is zero-extended and the high
// half lands cleanly. Native registers/NZCV/SP preserved; the original STRH is
// replayed exactly once.
omni_hid_capture:
    stp x9, x10, [sp, #-32]!
    mrs x9, nzcv
    str x9, [sp, #16]
    adrp x9, 0xb2c000
    add x9, x9, #0xc00
    ldar x10, [x9]
    stlr xzr, [x9]
    cmp x10, x20
    b.eq omni_hid_capture_merged
    ldr x10, [x22, #0x10]
    str x10, [x9, #8]
    ldr x10, [x22, #0x18]
    b omni_hid_capture_publish
omni_hid_capture_merged:
    // All three original producers own w26=LX, w28=LY, w27=RX, w8=RY.
    mov w10, w26
    orr x10, x10, x28, lsl #32
    str x10, [x9, #8]
    mov w10, w27
    orr x10, x10, x8, lsl #32
omni_hid_capture_publish:
    str x10, [x9, #0xc8]
    stlr x20, [x9]
    ldr x9, [sp, #16]
    msr nzcv, x9
    ldp x9, x10, [sp], #32
    strh w26, [x20, #0xc]
    ret

// 25F7E4: x20 points eight bytes into that destination; x19 owns raw descriptor.
// Preserve NZCV and all registers except the original instruction's W8 output.
omni_raw_commit:
    stp x9, x10, [sp, #-32]!
    mrs x9, nzcv
    str x9, [sp, #16]
    adrp x8, 0xb2c000
    add x8, x8, #0xc00
    ldar x9, [x8]
    sub x10, x20, #8
    cmp x9, x10
    b.ne omni_commit_done
    ldr x10, [x8, #8]
    ldr x9, [x8, #0xc8]
    str x9, [sp, #24]
    ldar x9, [x8]
    add x9, x9, #8
    cmp x9, x20
    b.ne omni_commit_done
    str xzr, [x8, #0x10]
    str x10, [x8, #0x18]
    ldr x10, [sp, #24]
    str x10, [x8, #0xd0]
    add x8, x8, #0x10
    stlr x19, [x8]
omni_commit_done:
    ldr x9, [sp, #16]
    msr nzcv, x9
    ldp x9, x10, [sp], #32
    ldr w8, [x20, #8]
    ret

// Replacement physical_snapshot. This hook is before optional native L/R swap.
// x26 is the original raw-descriptor pointer slot, x19 is native MID input.
omni_physical_snapshot:
    stp x9, x10, [sp, #-32]!
    mrs x9, nzcv
    str x9, [sp, #16]
    adrp x8, 0xb2c000
    add x8, x8, #0x7b0
    ldr x9, [x19]
    str x9, [x8]
    ldrsb w9, [x19, #8]
    ldrsb w10, [x19, #9]
    stp w9, w10, [x8, #8]
    add x8, x8, #0x450
    str wzr, [x8, #0x28]
    str wzr, [x8, #0xc4]
    ldr x9, [x26]
    add x10, x8, #0x10
    ldar x10, [x10]
    cbz x9, omni_snapshot_done
    cmp x9, x10
    b.ne omni_snapshot_done
    ldr x10, [x8, #0x18]
    str x10, [x8, #0x20]
    mov w9, #1
    str w9, [x8, #0x28]
    ldr x10, [x8, #0xd0]
    str x10, [x8, #0xd8]
    str w9, [x8, #0xc4] // provisional logical source: physical right
omni_snapshot_done:
    ldr x9, [sp, #16]
    msr nzcv, x9
    ldp x9, x10, [sp], #32
    ldr w8, [x21]
    b 0x260168

// Before the SDK producer/gates: convert only the private left pair to signed
// canonical +/-4096 with a radial deadzone. Native MID/right/buttons unchanged.
// x22=P2 state, x25=main. ABI permits x8..10,v0..7,NZCV,LR scratch.
omni_normalize:
    adrp x8, 0xb2c000
    add x8, x8, #0xc00
    ldr w9, [x8, #0x28]
    cbz w9, omni_normalize_fallback
    ldp w9, w10, [x8, #0x20]
    ldr s3, omni_deadzone_raw
    ldr s4, omni_full_raw
    mov w8, #32768
    b omni_normalize_pair
omni_normalize_fallback:
    ldp w9, w10, [x22, #0x70]
    fmov s3, #30.0
    ldr s4, omni_full_native
    mov w8, #127
omni_normalize_pair:
    scvtf s0, w9
    scvtf s1, w10
    scvtf s5, w8
    fabs s6, s0
    fabs s7, s1
    fmax s6, s6, s7
    fcmp s6, s5
    b.hi omni_normalize_zero
    fmul s2, s0, s0
    fmadd s2, s1, s1, s2
    fsqrt s2, s2
    fcmp s2, s3
    b.le omni_normalize_zero
    fmin s5, s2, s4
    fsub s5, s5, s3
    fsub s4, s4, s3
    fdiv s5, s5, s4
    ldr s4, omni_full_private
    fmul s5, s5, s4
    fdiv s5, s5, s2
    fmul s0, s0, s5
    fmul s1, s1, s5
    fcvtns w9, s0
    fcvtns w10, s1
    stp w9, w10, [x22, #0x70]
    ret
omni_normalize_zero:
    str xzr, [x22, #0x70]
    ret

// Preserve the requested analog radius in native forward input after heading.
// x19=MID, x20=P, x22=P2 state, w23=forward-allowed.
// Private +CC30 scale/+CC38 owner are used by the native motion rate hook.
// Scratch x8,x9/v0..3; no persistent native animation-rate write.
omni_forward:
    ldp s0, s1, [x22, #0x70]
    scvtf s0, s0
    scvtf s1, s1
    fmul s2, s0, s0
    fmadd s2, s1, s1, s2
    fsqrt s2, s2
    ldr s3, omni_private_scale
    fmul s3, s2, s3
    fmov s0, #1.0
    fmin s3, s3, s0
    cmp w23, #0
    fmov s0, wzr
    fcsel s3, s3, s0, ne
    adrp x8, 0xb2c000
    str xzr, [x8, #0xc38]
    str s3, [x8, #0xc30]
    str x20, [x8, #0xc38]
    ldr s3, omni_native_scale
    fmul s2, s2, s3
    ldr s3, omni_full_native
    fmin s2, s2, s3
    fcvtps w9, s2
    cmp w23, #0
    csel w9, w9, wzr, ne
    stp wzr, w9, [x19]
    ret

// Original 2B8F38, common cMot3 frame advancement. Only ordinary player's
// primary context (move1..3) is scaled; aim/reload/events/NPCs retain native rate.
// Same native frame/root path remains authoritative. Replay the LDR once.
omni_motion_rate:
    stp x8, x9, [sp, #-64]!
    str x10, [sp, #16]
    mrs x8, nzcv
    str x8, [sp, #24]
    str q2, [sp, #32]
    mrs x8, fpsr
    str x8, [sp, #48]
    ldr s1, [x0, #0xdc]
    adrp x8, 0xb2c000
    ldr x9, [x8, #0xc38]
    cbz x9, omni_rate_done
    add x10, x9, #0x228
    cmp x0, x10
    b.ne omni_rate_done
    adrp x10, 0x113b000
    ldr x10, [x10, #0x398]
    cmp x9, x10
    b.ne omni_rate_done
    ldrb w10, [x9, #0x114]
    cbnz w10, omni_rate_done
    ldrb w10, [x9, #0x115]
    sub w10, w10, #1
    cmp w10, #2
    b.hi omni_rate_done
    ldr w10, [x8, #0xc30]
    mov w8, #0x3f800000
    cmp w10, w8
    b.hi omni_rate_done
    fmov s2, w10
    fmul s1, s1, s2
omni_rate_done:
    ldr q2, [sp, #32]
    ldr x8, [sp, #48]
    msr fpsr, x8
    ldr x8, [sp, #24]
    msr nzcv, x8
    ldr x10, [sp, #16]
    ldp x8, x9, [sp], #64
    b 0x2b8f3c

omni_deadzone_raw: .word 0x45b8507b // .18 * 32767 rounded to f32
omni_full_raw: .word 0x46fffe00 // 32767
omni_full_native: .word 0x427c0000 // 63
omni_full_private: .word 0x45800000 // 4096
omni_native_scale: .word 0x3c7c0000 // 63/4096
omni_private_scale: .word 0x39800000 // 1/4096
