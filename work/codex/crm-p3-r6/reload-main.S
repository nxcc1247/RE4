// Independent R3 candidate. Assemble in MAIN; root supplies main_crm_gate.
// Replace original315F0C C9880094 (BL338230) with BL here.
// This preserves native315EF0..315F08: x25=GOT and G5090|=02000000.
// Native315E80 has already saved its LR and callee state; x19=P,x20=final pad.
// No live caller-saved values/FP calculations precede this point. Native calls
// obey AAPCS, preserving x19..29/x18 and d8..15. No private state is allocated.
reload_r3_entry:
    stp x29, x30, [sp, #-16]!
    bl crm_gate
    cmp x0, x19
    b.ne reload_r3_fallback
    // Shared R4 free gate also accepts active reload; entry remains ordinary.
    ldrb w8, [x19, #0x115]
    cmp w8, #3
    b.hi reload_r3_fallback
    // Only KEY_B pressed, independent of legacy control-mode directional masks.
    ldr x8, [x20, #0x20]
    tbz x8, #18, reload_r3_fallback
    // Ordinary-gun handler; the native per-weapon reload predicate still runs.
    adrp x8, 0x1265000
    ldr x8, [x8, #0xa28]
    adrp x9, 0x31c000
    add x9, x9, #0xc60
    cmp x8, x9
    b.eq r6_entry_gun_ok
    adrp x9, 0x335000
    add x9, x9, #0x1a0
    cmp x8, x9
    b.eq r6_entry_gun_ok
    adrp x9, 0x327000
    add x9, x9, #0xf0
    cmp x8, x9
    b.ne reload_r3_fallback
r6_entry_gun_ok:
    ldr x8, [x19, #0x938]
    cbz x8, reload_r3_fallback
    ldr x0, [x8, #0x38]
    cbz x0, reload_r3_fallback
    ldr x8, [x0]
    ldr x8, [x8, #0xa0]
    blr x8
    tbz w0, #0, reload_r3_fallback
    // Same camera reload flag clearing as native315FFC/31602C.
    adrp x8, 0x1265000
    strb wzr, [x8, #0xa51]
    ldp x29, x30, [sp], #16
    // Native writes main/move/phase/sub=00/06/04/00, P504=1, returns1.
    b 0x316054
reload_r3_fallback:
    ldp x29, x30, [sp], #16
    // Exact original held-aim call, returning to native315F10.
    b 0x338230
