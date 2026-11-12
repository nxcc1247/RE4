// Pure classification input: x0=crm_gate accepted P or0,x1=G,x2=actual globalP.
// Returns w0=FREE0/SOFT1/HELD_AIM2/HARD3, x1=P,x2=packed G+5020 token.
// G+28==3 normal-loop required. Unknown/non-A/non11 cameras hard invalidate.
// Parent's strict crm_gate remains authoritative for FREE (incl unheld reload).
// Save X30 only in wrappers that BL; classifier is leaf, integer-only.
camera_r5_classify:
    mov x11, x0
    mov x12, x1
    mov x1, x2
    mov x2, xzr
    cbz x12, camera_r5_class_hard
    cbz x1, camera_r5_class_hard
    ldr w8, [x1, #0x544]
    tbnz w8, #1, camera_r5_class_hard
    ldrb w8, [x12, #0x28]
    cmp w8, #3
    b.ne camera_r5_class_hard
    mov w8, #0x5020
    ldr w2, [x12, x8]
    mov w8, #0x5090
    add x8, x12, x8
    ldp w9, w10, [x8]
    mov w13, #0x8060
    movk w13, #0x1410, lsl #16
    tst w9, w13
    b.ne camera_r5_class_hard
    mov w13, #0xa000
    movk w13, #0x64, lsl #16
    tst w10, w13
    b.ne camera_r5_class_hard
    ldp w13, w14, [x8, #8]
    mov w15, #0x8000
    movk w15, #0x4000, lsl #16
    tst w13, w15
    b.ne camera_r5_class_hard
    tbnz w14, #11, camera_r5_class_hard
    adrp x8, 0x1131000
    ldrb w8, [x8, #0x76C]
    cmp w8, #0xA
    b.eq camera_r5_class_mode_ok
    cmp w8, #0x11
    b.ne camera_r5_class_hard
camera_r5_class_mode_ok:
    ldrb w13, [x1, #0x114]
    cmp w13, #1
    b.hi camera_r5_class_hard
    // Native move table B067C0[12]=30E870: fence/vault path, phase0/1 and
    // variant bits0..2. Completion30EE18 clears the full player state word.
    // Preserve its prior pose while native A/11 action camera runs untouched.
    ldrh w14, [x1, #0x114]
    cmp w14, #0xC00
    b.ne camera_r5_class_not_vault
    ldrb w14, [x1, #0x116]
    cmp w14, #1
    b.hi camera_r5_class_hard
    ldrb w14, [x1, #0x117]
    cmp w14, #7
    b.ls camera_r5_class_soft
    b camera_r5_class_hard
camera_r5_class_not_vault:
    ldr w14, [x12, #0x1A8]
    tbnz w14, #31, camera_r5_class_soft
    tbnz w10, #1, camera_r5_class_soft
    tbnz w9, #18, camera_r5_class_soft
    // Only ChaseA can preserve an interaction/event snapshot. Modes with their
    // own camera continue natively and are never assigned a restore target.
    cmp w8, #0xA
    b.eq r7_class_chase
    cbnz x11, camera_r5_class_free
    b camera_r5_class_aim
r7_class_chase:
    tbnz w9, #12, camera_r5_class_soft
    tbnz w14, #28, camera_r5_class_soft
    // Native KEY_A/Y sets G+5090 bit14 on an ordinary action request,
    // including an empty-space press at 317784. A still-eligible ordinary
    // camera stays FREE; real event/menu/vault states and native reset hooks
    // continue to establish their own handoff.
    cbnz x11, camera_r5_class_free
    // A real gun / knife stance still classifies as aim when Y also sets the
    // generic interaction-request flag. Actual unrelated actions remain soft.
    tbz w9, #14, camera_r5_class_aim
    ldrh w9, [x1, #0x114]
    cmp w9, #0x600
    b.eq camera_r5_class_aim
    cmp w9, #0xb00
    b.ne camera_r5_class_soft
camera_r5_class_aim:
    cbnz w13, camera_r5_class_hard
    ldrb w8, [x1, #0x115]
    cmp w8, #3
    b.hi r7_class_active_player
    b r7_classify_gun_press
r7_class_active_player:
    cmp w8, #0xb
    b.eq camera_r6_knife
    cmp w8, #6
    b.ne camera_r5_class_hard
    ldrb w8, [x1, #0x116]
    cmp w8, #4
    b.hi camera_r5_class_hard
    adrp x8, 0x1265000
    ldr x8, [x8, #0xA28]
    adrp x9, 0x31C000
    add x9, x9, #0xC60
    cmp x8, x9
    b.eq r6_camera_gun_ok
    adrp x9, 0x335000
    add x9, x9, #0x1a0
    cmp x8, x9
    b.eq r6_camera_gun_ok
    adrp x9, 0x327000
    add x9, x9, #0xf0
    cmp x8, x9
    b.ne camera_r5_class_hard
r6_camera_gun_ok:
    ldr x8, [x1, #0x938]
    cbz x8, camera_r5_class_hard
    ldr x8, [x8, #0x38]
    cbz x8, camera_r5_class_hard
    adrp x8, 0x124E000
    ldr x8, [x8, #0xC50]
    tbz x8, #4, camera_r5_class_soft
    ldrb w9, [x1, #0x116]
    cmp w9, #3
    b.eq camera_r5_class_soft
    // Standard raise/ready/fire/reload while genuinely holding aim.
    ldrb w8, [x1, #0x117]
    cmp w9, #1
    b.ne camera_r5_class_other_phase
    cmp w8, #4
    b.eq camera_r5_class_held
camera_r5_class_other_phase:
    cmp w9, #1
    ccmp w9, #2, #4, ne
    mov w13, #1
    mov w14, #3
    csel w13, w13, w14, eq
    cmp w9, #4
    b.ne camera_r6_ordinary_limit
    cmp w8, #4
    b.ne camera_r6_ordinary_limit
    adrp x9, 0x1265000
    ldr x9, [x9, #0xA28]
    adrp x8, 0x327000
    add x8, x8, #0xF0
    cmp x9, x8
    b.eq camera_r5_class_held
    b camera_r5_class_hard
camera_r6_ordinary_limit:
    cmp w8, w13
    b.hi camera_r5_class_hard
    b camera_r5_class_held
camera_r6_knife:
    // Non-ordinary quick strike/attack/lower use their original action camera.
    ldr x8, [x1, #0x938]
    cbz x8, camera_r5_class_hard
    ldrsb w9, [x8, #0x4e]
    cmp w9, #0
    b.gt camera_r5_class_soft
    ldrb w8, [x1, #0x116]
    cmp w8, #1
    b.ne camera_r5_class_soft
    ldrb w8, [x1, #0x117]
    cmp w8, #1
    b.hi camera_r5_class_soft
    stp x16, x30, [sp, #-16]!
    bl 0x338330
    ldp x16, x30, [sp], #16
    cbz w0, camera_r5_class_soft
camera_r5_class_held:
    mov w0, #2
    ret
camera_r5_class_free:
    mov w0, wzr
    ret
camera_r5_class_soft:
    mov w0, #1
    ret
camera_r5_class_hard:
    mov w0, #3
    ret

// INPUT call only after lock success when crm_gate returned0. Caller live
// x19..28 preserved, no FP clobbers. This never observes a transient FREE gap.
// Main-relative function; P2 state and transition address are fixed audited BSS.
camera_r5_input_observe:
    str x30, [sp, #-0x10]!
    adrp x2, 0x113B000
    ldr x2, [x2, #0x398]
    mov x0, xzr
    mov x1, x21
    bl camera_r5_classify
    adrp x3, 0xB2C000
    add x3, x3, #0xC40
    bl camera_r5_observe
    ldr x30, [sp], #0x10
    ret

// New native-reset wrapper replaces the five BL19A80 call sites, not19A80
// itself. x0=Q preserved, tail-call original with caller LR unchanged.
// If normal-loop input was fully suspended during RoomInit, this still clears
// old restore eligibility before the original zero/init writes. No spin.
camera_r5_native_reset:
    adrp x8, 0xB1A000
    ldr x8, [x8, #0xE08]
    cbz x8, camera_r5_reset_hard
    ldrb w9, [x8, #0x28]
    cmp w9, #3
    b.eq camera_r5_reset_soft_check
camera_r5_reset_hard:
    // Atomic aligned flags clear, also safe when another hook owns P2 lock.
    // It can only remove eligibility. Camera still revalidates routine/owner.
    adrp x8, 0xB2C000
    ldr w9, [x8, #0xC4C]
    add w9, w9, #1
    str w9, [x8, #0xC4C]
    mov w9, #3
    str w9, [x8, #0xC64]
    // Publish the hard clear LAST, with preceding generation/action writes
    // ordered before it. Snapshot's store->postcheck has a matching DMB below.
    add x9, x8, #0xC50
    stlr wzr, [x9]
    b camera_r5_reset_original
camera_r5_reset_soft_check:
    // A menu may suspend both hooks entirely. Native FREE->FREE reset is the
    // missing observer; accept only last/current ChaseA and full free gate.
    adrp x8, 0x1131000
    ldrb w9, [x8, #0x76C]
    cmp w9, #0xA
    b.ne camera_r5_reset_original
    ldrb w9, [x8, #0x76F]
    cmp w9, #0xA
    b.ne camera_r5_reset_original
    stp x0, x30, [sp, #-0x20]!
    str x19, [sp, #0x10]
    adrp x19, 0xB2C000
    add x19, x19, #0x740
    ldaxr w8, [x19]
    cbnz w8, camera_r5_reset_busy
    mov w8, #1
    stxr w9, w8, [x19]
    cbnz w9, camera_r5_reset_busy
    bl crm_gate
    cbz x0, camera_r5_reset_unlock
    mov x2, x0
    bl camera_r5_classify
    cbnz w0, camera_r5_reset_unlock
    add x3, x19, #0x500
    bl camera_r5_observe
    ldr w8, [x19, #0x510]
    tbz w8, #0, camera_r5_reset_unlock
    orr w8, w8, #4
    str w8, [x19, #0x510]
camera_r5_reset_unlock:
    stlr wzr, [x19]
    b camera_r5_reset_return
camera_r5_reset_busy:
    clrex
    // Another thread can hold P2 while a fully suspended menu returns. Do not
    // lose the reset event: validate read-only, then atomically add PENDING to
    // an existing same-owner/token FREE snapshot. No pose writes/no spin/no
    // unlocking a lock that belongs to another thread. A hard clear defeats
    // STXR or clears the mark afterward; HARD->FREE never resumes old HAVE.
    bl crm_gate
    cbz x0, camera_r5_reset_return
    mov x2, x0
    bl camera_r5_classify
    cbnz w0, camera_r5_reset_return
    ldr x8, [x19, #0x500]
    cmp x8, x1
    b.ne camera_r5_reset_return
    ldr w8, [x19, #0x508]
    cmp w8, w2
    b.ne camera_r5_reset_return
    ldr w8, [x19, #0x524]
    cbnz w8, camera_r5_reset_return
    add x10, x19, #0x510
    ldaxr w8, [x10]
    tbz w8, #0, camera_r5_reset_no_have
    orr w8, w8, #4
    stxr w9, w8, [x10]
    b camera_r5_reset_return
camera_r5_reset_no_have:
    clrex
camera_r5_reset_return:
    ldr x19, [sp, #0x10]
    ldp x0, x30, [sp], #0x20
camera_r5_reset_original:
    b 0x19A80

// camera_hook-specific live ABI: x21=P2state,x24=Q,x25=G,x26=acceptedP.
// P2 lock already held. Return w0=0 no resume,1 resumed,-1 hard/unknown.
camera_r5_prepare:
    stp x19, x30, [sp, #-0x20]!
    ldr w19, [x21, #0x50C]
    mov x0, x26
    mov x1, x25
    mov x2, x26
    bl camera_r5_classify
    add x3, x21, #0x500
    str w0, [sp, #0x10]
    bl camera_r5_observe
    ldr w0, [sp, #0x10]
    cbnz w0, camera_r5_prepare_reject
    add x0, x21, #0x500
    mov x1, x21
    add x2, x21, #0xC0
    ldr w3, [x21, #0x1C]
    mov w4, wzr
    bl camera_r5_restore
    dmb ish
    ldr w8, [x21, #0x50C]
    cmp w8, w19
    b.eq camera_r5_prepare_return
    // The old restore may have started an aim-return episode just as a hard
    // commit changed generation. Discard its heading and movement reference.
    adrp x9, 0xb2c000
    str wzr, [x9, #0xe48]
    str wzr, [x9, #0xe50]
    str wzr, [x21, #0x510]
    str wzr, [x21, #4]
    str wzr, [x21, #0xC4]
    mov w0, #-1
    b camera_r5_prepare_return
camera_r5_prepare_reject:
    mov w0, #-1
camera_r5_prepare_return:
    ldp x19, x30, [sp], #0x20
    ret

// Called after native138B0 and existing head-clearance correction. The saved
// point is filter+100, exactly the final point later copied12044..74 toCamCtrl.
// Owns a fresh single P2 try-lock, preserving caller ABI. SOFT is not published.
camera_r5_publish_observe:
    stp x19, x20, [sp, #-0x30]!
    stp x21, x22, [sp, #0x10]
    stp x23, x30, [sp, #0x20]
    adrp x21, 0xB2C000
    add x21, x21, #0x740
    ldaxr w8, [x21]
    cbnz w8, camera_r5_publish_busy
    mov w8, #1
    stxr w9, w8, [x21]
    cbnz w9, camera_r5_publish_busy
    ldr w22, [x21, #0x50C]
    bl r7_camera_gate
    adrp x2, 0x113B000
    ldr x2, [x2, #0x398]
    bl camera_r5_classify
    mov w23, w0
    mov x20, x1
    mov w19, w2
    add x3, x21, #0x500
    cbz w0, camera_r5_publish_free
    bl camera_r5_observe
    cmp w23, #1
    b.ne r6_publish_held_aim
    bl r6_vault_gate
    cbz x0, camera_r5_publish_unlock
    b camera_r5_publish_copy
r6_publish_held_aim:
    cmp w23, #2
    b.ne camera_r5_publish_unlock
    ldr w8, [x21, #0x524]
    cmp w8, #2
    b.ne camera_r5_publish_unlock
    b camera_r5_publish_copy
camera_r5_publish_free:
    ldr w8, [x21, #0x524]
    cbnz w8, camera_r5_publish_unlock
    ldr x8, [x21, #0x500]
    cmp x8, x20
    b.ne camera_r5_publish_unlock
    ldr w8, [x21, #0x508]
    cmp w8, w19
    b.ne camera_r5_publish_unlock
    ldr w8, [x21, #4]
    cbz w8, camera_r5_publish_unlock
    ldr x8, [x21, #8]
    cmp x8, x20
    b.ne camera_r5_publish_unlock
    ldr w8, [x21, #0xC4]
    cbz w8, camera_r5_publish_unlock
    ldr x8, [x21, #0xC8]
    cmp x8, x20
    b.ne camera_r5_publish_unlock
    ldr x8, [x21, #0xA8]
    cbz x8, camera_r5_publish_unlock
camera_r5_publish_copy:
    add x0, x21, #0x500
    adrp x1, 0x1132000
    add x1, x1, #0x50
    mov x2, x21
    add x3, x21, #0xC0
    mov w4, w23
    bl camera_r5_snapshot
    // Post-store validation closes both orderings of a concurrent hard clear:
    // commit before HAVE store is detected here; commit after it clears HAVE.
    dmb ish
    ldr w8, [x21, #0x50C]
    cmp w8, w22
    b.ne camera_r5_publish_raced
    ldr w8, [x21, #0x524]
    cmp w8, w23
    b.ne camera_r5_publish_raced
    adrp x8, 0x113B000
    ldr x8, [x8, #0x398]
    cmp x8, x20
    b.ne camera_r5_publish_raced
    adrp x8, 0xB1A000
    ldr x8, [x8, #0xE08]
    cbz x8, camera_r5_publish_raced
    mov w9, #0x5020
    ldr w8, [x8, x9]
    cmp w8, w19
    b.eq camera_r5_publish_unlock
camera_r5_publish_raced:
    str wzr, [x21, #0x510]
camera_r5_publish_unlock:
    stlr wzr, [x21]
    b camera_r5_publish_return
camera_r5_publish_busy:
    clrex
camera_r5_publish_return:
    ldp x23, x30, [sp, #0x20]
    ldp x21, x22, [sp, #0x10]
    ldp x19, x20, [sp], #0x30
    ret

// Original flat4E8B1C MOV W0,#1 (E0030032) replaced with BL. Shared join AFTER
// nextRoom/Part commit4E8B04..18 AND fixed-room/newgame branches4E8ADC->4E8B1C.
// Same room ID still reaches the commit join. Every original store is intact.
// X16/W17 are caller-scratch before immediately following BL4A7490.
camera_r5_room_commit:
    mov w0, #1
    adrp x16, 0xB2C000
    ldr w17, [x16, #0xC4C]
    add w17, w17, #1
    str w17, [x16, #0xC4C]
    // Native actor/bone publication can precede the first new-room input.
    // Invalidate R8's short gun and display leases during the commit itself.
    str xzr, [x16, #0xD20]
    str xzr, [x16, #0xD38]
    str xzr, [x16, #0xD70]
    str xzr, [x16, #0xF10]
    mov w17, #3
    str w17, [x16, #0xC64]
    add x16, x16, #0xC50
    stlr wzr, [x16]
    ret
