// Independent R2 gate proposal; NOT linked automatically, no shared file edit.
// Consumer entry reload_candidate_gate: w0=1 move /2 pointer, x1=main, x2=P.
// Producer MUST call reload_candidate_common directly, as R1 did aim_common:
// normal move0..3 held-aim rising edge remains eligible for original yaw seed.
// Return x0=P/0, x3=G on success; preserve x1,x2,x12,x17,x18/all SIMD.
// Clobbers x0,x3,x8..11,NZCV only. No BL, no writes, no dependency on state cache.
// Common STOP/event/UI masks unchanged from R1 (their existing limits remain).

reload_candidate_gate:
    cbz x2, reload_candidate_fail
    ldrh w8, [x2, #0x114]
    cmp w8, #0x600
    b.ne reload_candidate_fail
    ldrb w8, [x2, #0x116]
    ldrb w9, [x2, #0x117]
    cbnz w8, reload_candidate_not_raise
    cmp w0, #2
    b.ne reload_candidate_fail
    cmp w9, #3
    b.hi reload_candidate_fail
    b reload_candidate_phase_ok
reload_candidate_not_raise:
    cmp w8, #4
    b.eq reload_candidate_reload
    cmp w8, #1
    b.eq reload_candidate_ready
    cmp w8, #2
    b.ne reload_candidate_fail
    cmp w9, #1
    b.hi reload_candidate_fail
    b reload_candidate_phase_ok
reload_candidate_reload:
    cmp w9, #3
    b.hi reload_candidate_fail
    b reload_candidate_phase_ok
reload_candidate_ready:
    cmp w9, #4
    b.eq reload_candidate_phase_ok
    cmp w9, #1
    b.hi reload_candidate_fail
reload_candidate_phase_ok:
    // Native ordinary gun aim/reload runs QFPS in modeA (19BD4->317630).
    // Mode11 is attached camera; retain R1 allowance, but never require it.
    MAIN x8, 0x113176c, x1
    ldrb w8, [x8]
    cmp w8, #0x11
    b.eq reload_candidate_camera_ok
    cmp w8, #0xa
    b.ne reload_candidate_fail
reload_candidate_camera_ok:
    ldr x8, [x2, #0x938]
    cbz x8, reload_candidate_fail
    ldr x8, [x8, #0x38]
    cbz x8, reload_candidate_fail
    cmp w0, #2
    b.eq reload_candidate_common
    ldrh w8, [x2, #0x352]
    and w8, w8, #0x300
    cmp w8, #0x300
    b.ne reload_candidate_fail
    ldr w8, [x2, #0x348]
    sub w8, w8, #1
    mov w9, #0xffff
    movk w9, #0x7f7f, lsl #16
    cmp w8, w9
    b.hs reload_candidate_fail
reload_candidate_common:
    cbz x2, reload_candidate_fail
    MAIN x8, 0x113b398, x1
    ldr x8, [x8]
    cmp x8, x2
    b.ne reload_candidate_fail
    ldrb w8, [x2, #0x114]
    cbnz w8, reload_candidate_fail
    ldr w8, [x2, #0x544]
    tbnz w8, #1, reload_candidate_fail
    MAIN x8, 0xb1ae08, x1
    ldr x3, [x8]
    cbz x3, reload_candidate_fail
    ldr w8, [x3, #0x1a8]
    tbnz w8, #31, reload_candidate_fail
    tbnz w8, #28, reload_candidate_fail
    MAIN x8, 0x1265a28, x1
    ldr x8, [x8]
    MAIN x9, 0x31cc60, x1
    cmp x8, x9
    b.ne reload_candidate_fail
    MAIN x8, 0x124ec50, x1
    ldr x8, [x8]
    tbnz x8, #4, reload_candidate_held_ok
    // ONLY an already active, audited reload may publish/consume without held4.
    // Do not extend this exception to ready/fire/raise/lower or a stale snapshot.
    // Packed bytes114..117 must equal 00/06/04/{00,01,02,03}.
    // Ignore only bits24/25 (the low2 bits of substate), not other phase bits.
    ldr w9, [x2, #0x114]
    and w9, w9, #0xFCFFFFFF
    mov w10, #0x600
    movk w10, #4, lsl #16
    cmp w9, w10
    b.ne reload_candidate_fail
    // Producer does not dereference weapon or move anything here. Consumer
    // separately rechecks camera/weapon/collision and snapshot identity/epoch.
reload_candidate_held_ok:
    mov w8, #0x5090
    add x8, x3, x8
    ldr w9, [x8]
    mov w10, #0x9060
    movk w10, #0x1414, lsl #16
    tst w9, w10
    b.ne reload_candidate_fail
    ldr w9, [x8, #4]
    mov w10, #0xa002
    movk w10, #0x1064, lsl #16
    tst w9, w10
    b.ne reload_candidate_fail
    ldr w9, [x8, #8]
    mov w10, #0x8000
    movk w10, #0x4000, lsl #16
    tst w9, w10
    b.ne reload_candidate_fail
    ldr w9, [x8, #0xc]
    tst w9, #0x800
    b.ne reload_candidate_fail
    mov x0, x2
    ret
reload_candidate_fail:
    mov x0, xzr
    ret
