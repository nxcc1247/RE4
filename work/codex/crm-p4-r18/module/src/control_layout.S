.section .text.control_layout,"ax",%progbits
.p2align 2

.macro entry name
    .global \name
    .hidden \name
    .type \name, %function
\name:
.endm

// Load saved preferences before the native pad callback.
entry crm_settings_tick
    stp x0, x30, [sp, #-16]!
    sub x0, x30, #0xb7c
    sub x0, x0, #0x25f, lsl #12
    bl crm_settings_load
    ldp x0, x30, [sp], #16
    add x16, x30, #0x158
    add x16, x16, #0x3f6, lsl #12
    br x16
.size crm_settings_tick, .-crm_settings_tick

.macro modern reg
    adrp x16, crm_settings_word
    ldr \reg, [x16, :lo12:crm_settings_word]
.endm

// Skip the R/R3 reassignment when the official buttons are selected.
entry crm_buttons_route
    modern w16
    tbz w16, #4, 1f
    add x16, x30, #0x16c, lsl #12
    add x16, x16, #0xb00
    br x16
1:  ret
.size crm_buttons_route, .-crm_buttons_route

// x3 contains native held input, including KEY_RUN. Retire the L3 latch.
entry crm_buttons_run
    modern w16
    tbz w16, #4, 1f
    add x16, x30, #0x22, lsl #12
    add x16, x16, #0xb78
    br x16
1:  str xzr, [x4]
    mov x0, x3
    ret
.size crm_buttons_run, .-crm_buttons_run

// Native ordinary stance predicate and the existing B-to-reload extension.
entry crm_buttons_reload_free
    modern w16
    tbz w16, #4, 1f
    add x16, x30, #0x33f, lsl #12
    add x16, x16, #0xfc0
    br x16
1:  add x16, x30, #0x22, lsl #12
    add x16, x16, #0x320
    br x16
.size crm_buttons_reload_free, .-crm_buttons_reload_free

// The four shotgun and TMP callers share one native reload predicate.
entry crm_buttons_reload_held
    modern w16
    movz x17, #0x46d4
    movk x17, #0x34, lsl #16
    tbnz w16, #4, 1f
    movz x17, #0x6b00
    movk x17, #0x31, lsl #16
1:  adrp x16, __module_start
    add x16, x16, x17
    sub x16, x16, #0xfff, lsl #12
    sub x16, x16, #0xfff, lsl #12
    sub x16, x16, #0x3ba, lsl #12
    br x16
.size crm_buttons_reload_held, .-crm_buttons_reload_held

// Both rifles have a native reload state, as does the separate explosive crossbow.
// The longbow nocks an arrow during its firing clip and has no reload dispatch.
.macro reload_slot game, bow_slot, rifles, fail
    stp x20, x30, [sp, #-16]!
    mov x20, \game
    bl crm_gun_rig_gate
    ldp x20, x30, [sp], #16
    cbnz w8, \fail
    add x9, \game, #5, lsl #12
    ldrb w8, [x9, #0x34]
.if \rifles
    sub w8, w8, #9           // Wep21/22, the two reloadable rifles
    cmp w8, #1
    b.hi \fail
.else
    cmp w8, #\bow_slot
    b.ne \fail
.endif
.endm

// x8 is the live handler, x9 is the native TMP handler. Each caller
// immediately branches on NE; preserve LR, SP and all other live registers.
.macro reload_compare name, game, player, resume, entering=0
entry \name
    cmp x8, x9
    b.eq 3f
    add x9, x9, #0xb, lsl #12
    add x9, x9, #0xbd0
    cmp x8, x9
    b.ne .Lcheck_bow\@
    reload_slot \game, 10, 1, 2f
.if !\entering
    ldrh w9, [\player, #0x114]
    cmp w9, #0x600
    b.ne 3f
    ldrh w9, [\player, #0x116]
    bic w9, w9, #0x100
    cmp w9, #4              // native reload substate 0 or 1
    b 3f
.else
    cmp wzr, wzr
    b 3f
.endif
.Lcheck_bow\@:
    sub x9, x9, #0x1e, lsl #12   // PlAdaBowMove = rifle handler - 0x1e820
    sub x9, x9, #0x820
    cmp x8, x9
    b.ne 3f
    reload_slot \game, 48, 0, 2f
    ldr x9, [\player, #0x938]
    cbz x9, 2f
    ldr x9, [x9, #0x38]
    cbz x9, 2f
    ldr x9, [x9, #0x3f8]
    cmp x9, \player
    b.ne 3f
.if !\entering
    // Both switch tables in the native bow reload handler (314970) have
    // entries 0..3. Keep draw/aim/fire and the bolt object on their own paths.
    ldrh w9, [\player, #0x114]
    cmp w9, #0x600
    b.ne 3f
    ldrb w9, [\player, #0x116]
    cmp w9, #4
    b.ne 3f
    ldrb w9, [\player, #0x117]
    cmp w9, #3
    b.hi 2f
.endif
    cmp wzr, wzr
    b 3f
2:  mov w9, #1
    cmp w9, #0
3:  adrp x9, __module_start
    sub x9, x9, #0xfff, lsl #12
    sub x9, x9, #0xfff, lsl #12
    sub x9, x9, #0x3ba, lsl #12
    add x9, x9, #(\resume >> 12), lsl #12
    add x9, x9, #(\resume & 0xfff)
    br x9
.size \name, .-\name
.endm
reload_compare crm_rifle_reload_entry, x1, x19, 0x655f28, 1
reload_compare crm_rifle_reload_free, x1, x0, 0x1aa0a8
reload_compare crm_rifle_reload_intent, x3, x2, 0x3388b8

.macro held_reload name, ada_slot, rifles
entry \name
    adrp x16, __module_start
    sub x16, x16, #0xfff, lsl #12
    sub x16, x16, #0xfff, lsl #12
    sub x16, x16, #0x3ba, lsl #12
    add x9, x16, #0xfff, lsl #12
    add x9, x9, #0x266, lsl #12
    ldr x17, [x9, #0xa28]
.if \rifles
    add x8, x16, #0x332, lsl #12
    add x8, x8, #0xcc0
.else
    add x8, x16, #0x314, lsl #12
    add x8, x8, #0x4a0
.endif
    cmp x17, x8
    b.ne 1f
    add x9, x16, #0xb1a, lsl #12
    ldr x9, [x9, #0xe08]
    cbz x9, 1f
    reload_slot x9, \ada_slot, \rifles, 1f
    b crm_buttons_reload_held
1:  adrp x9, __module_start
    sub x9, x9, #0xfff, lsl #12
    sub x9, x9, #0xfff, lsl #12
    sub x9, x9, #0xa4, lsl #12
    add x9, x9, #0xb00      // main+0x316b00
    br x9
.size \name, .-\name
.endm
held_reload crm_rifle_reload_held, 10, 1
held_reload crm_ada_bow_reload_held, 48, 0

// cActionButton::disp still selects the localized action text.
entry crm_ashley_prompt
    sub sp, sp, #32
    stp x0, x30, [sp, #16]
    ldrb w16, [sp, #32]
    str w16, [sp]
    movz x16, #0x15c0
    movk x16, #0x2b, lsl #16
    add x16, x16, x30
    sub x16, x16, #0xba4
    sub x16, x16, #6, lsl #12
    blr x16
    ldp x0, x30, [sp, #16]
    add sp, sp, #32
    sub x1, x30, #0xba4
    sub x1, x1, #6, lsl #12
    mov w2, w22
    b crm_ashley_label
.size crm_ashley_prompt, .-crm_ashley_prompt

entry crm_ashley_icon_refresh
    adrp x16, crm_ashley_label_ready
    ldrb w8, [x16, :lo12:crm_ashley_label_ready]
    adrp x16, crm_ashley_last_label
    ldrb w17, [x16, :lo12:crm_ashley_last_label]
    cmp w8, w17
    b.eq 1f
    strb w8, [x16, :lo12:crm_ashley_last_label]
    strb wzr, [x19, #1]
1:  ldrb w8, [x19, #4]
    ret
.size crm_ashley_icon_refresh, .-crm_ashley_icon_refresh

entry crm_ashley_icon
    ldrb w16, [x19]
    cmp w16, #6
    b.ne 1f
    adrp x16, crm_ashley_label_ready
    ldrb w16, [x16, :lo12:crm_ashley_label_ready]
    cbnz w16, 2f
1:  movz x16, #0xc9fc
    movk x16, #0x26, lsl #16
    add x16, x30, x16
    br x16
2:  ret
.size crm_ashley_icon, .-crm_ashley_icon

// The ordinary case cursor calls selPiece(player, board, allow_wrap).
// x20 still holds the case menu at this site; the combine submenu has its own call.
entry crm_case_select_entry
    mov x3, x20
    sub x4, x30, #0xaec
    sub x4, x4, #0x4d0, lsl #12
    b crm_case_select
.size crm_case_select_entry, .-crm_case_select_entry

// All model coordinates are final here. Adjust the display translation
// before its virtual matrix update and the subsequent stack-count projection.
entry crm_case_model_entry
    stp x0, x8, [sp, #-32]!
    str x30, [sp, #16]
    mov x1, x20
    mov x2, x21
    sub x3, x30, #0xd80
    sub x3, x3, #0x4cc, lsl #12
    bl crm_case_animate_model
    ldr x30, [sp, #16]
    ldp x0, x8, [sp], #32
    br x8
.size crm_case_model_entry, .-crm_case_model_entry

// Build the ordinary stock list or reveal the four-row weapon ITA.
entry crm_case_list_entry
    str x30, [sp, #-16]!
    mov x4, x19
    sub x5, x30, #0x648
    sub x5, x5, #0x4d1, lsl #12
    bl crm_case_assignment_build
    ldr x30, [sp], #16
    cbz w0, 1f
    add x16, x30, #0x50
    br x16
1:  ret
.size crm_case_list_entry, .-crm_case_list_entry

// The weapon action table has three commands. The physical four-row list
// inserts registration after Equip, leaving the retail table untouched.
entry crm_case_command_index
    ldrsb x8, [x20, #0x2f4]
    ldrb w9, [x19, #0x124]
    cmp w9, #4
    b.ne 1f
    cmp x8, #1
    b.eq 2f
    sub x9, x8, #1
    csel x8, x9, x8, gt
1:  ret
2:  add x16, x30, #0x510
    br x16
.size crm_case_command_index, .-crm_case_command_index

// Item action update, after projecting the native ITA list for this frame.
entry crm_case_assignment_entry
    str x30, [sp, #-16]!
    mov x0, x19
    mov x1, x20
    sub x2, x30, #0xa60
    sub x2, x2, #0x4d1, lsl #12
    bl crm_case_assignment_step
    ldr x30, [sp], #16
    cbnz w0, 1f
    ldr w8, [x19, #0x120]
    ret
1:  add x16, x30, #0xb20
    br x16
.size crm_case_assignment_entry, .-crm_case_assignment_entry

.section .bss.control_layout,"aw",%nobits
crm_ashley_last_label:
    .byte 0
