.section .text.quick_equip_hooks,"ax",%progbits
.p2align 2

// Both replaced BL targets take no arguments. Preserve the game's return address
// and tail-call the displaced function to deliver its original return value.
.macro quick_call name, helper, return_offset, native_offset, pad_frame=0
.global \name
.hidden \name
.type \name, %function
\name:
    movz w9, #(\return_offset & 0xffff)
    movk w9, #(\return_offset >> 16), lsl #16
    sub x0, x30, x9
    stp x0, x30, [sp, #-16]!
    mov x1, x19
.if \pad_frame
    ldr x2, [x29, #8]  // caller saved by PadRead at 25fb28 (frame at 25fb2c)
.endif
    bl \helper
    ldp x16, x30, [sp], #16
    add x16, x16, #(\native_offset >> 12), lsl #12
    add x16, x16, #(\native_offset & 0xfff)
    br x16
.size \name, .-\name
.endm

quick_call crm_quick_pad_entry, crm_quick_pad, 0x2608e4, 0x362b90, 1
quick_call crm_custom_pad_entry, crm_custom_pad, 0x260150, 0x362b90
quick_call crm_quick_field_entry, crm_quick_field, 0x315f2c, 0x338330

// The same output receives the handheld report, then the player-one report.
// Preserve full precision for a single pad. For a second connected pad the
// native normalizer already has the saturated sum in the four store registers.
.global crm_capture_sticks
.hidden crm_capture_sticks
.type crm_capture_sticks,%function
crm_capture_sticks:
    stp x9, x10, [sp, #-16]!
    adrp x9, __module_start - (0x23b8000 - 0xb2c000)
    add x9, x9, #0xc00
    ldar x10, [x9]
    stlr xzr, [x9]
    eor x10, x10, x20
    cbz x10, .Lcombined_sticks
    ldr x10, [x22, #0x10]
    str x10, [x9, #8]
    ldr x10, [x22, #0x18]
    b .Lpublish_sticks
.Lcombined_sticks:
    orr x10, x26, x28, lsl #32
    str x10, [x9, #8]
    orr x10, x27, x8, lsl #32
.Lpublish_sticks:
    str x10, [x9, #0xc8]
    stlr x20, [x9]
    ldp x9, x10, [sp], #16
    strh w26, [x20, #0xc]
    ret
.size crm_capture_sticks, .-crm_capture_sticks

// The retail maps alias A/Y/ZR to FIRE and A/Y to OK. Split those
// commands in gameplay before the native edge, repeat and weapon logic.
// x19 is the normalized JOY. x24 is the current native logical pad.
.macro action_bit physical, logical
    ubfx x17, x16, #\physical, #1
    bfi x9, x17, #\logical, #1
.endm
.global crm_action_keys
.hidden crm_action_keys
.type crm_action_keys,%function
crm_action_keys:
    ldr x9, [x24, #0x18]
    stp x16, x17, [sp, #-16]!
    adrp x16, crm_action_field
    ldr w16, [x16, :lo12:crm_action_field]
    cbz w16, 1f
    ldr w16, [x19, #0x14]
    action_bit 4, 7      // ZR -> attack
    action_bit 7, 4      // ZL -> aim on all three native control types
    action_bit 6, 11     // L -> ready knife
    action_bit 14, 9     // R3 -> partner command
    action_bit 5, 5      // R -> recenter
    action_bit 9, 10     // Remapped interaction channel (default Y) -> check
    action_bit 9, 19     // Same channel -> context action
    action_bit 9, 31     // Same channel -> gameplay confirm
    str x9, [x24, #0x18]
1:  ldp x16, x17, [sp], #16
    ret
.size crm_action_keys, .-crm_action_keys

// Run in the game's message render pass, after the original draw.
.global crm_quick_notice_entry
.hidden crm_quick_notice_entry
.type crm_quick_notice_entry,%function
crm_quick_notice_entry:
    movz w9, #0x2040
    movk w9, #0x2a, lsl #16
    sub x9, x30, x9
    stp x9, x30, [sp, #-16]!
    add x16, x9, #0x2b1, lsl #12
    add x16, x16, #0x2c0
    blr x16
    ldp x0, x30, [sp], #16
    b crm_quick_notice_draw
.size crm_quick_notice_entry, .-crm_quick_notice_entry

.global crm_quick_io_sleep_entry
.hidden crm_quick_io_sleep_entry
.type crm_quick_io_sleep_entry,%function
crm_quick_io_sleep_entry:
    mov x1, x19
    movz w9, #0xadc0
    movk w9, #8, lsl #16
    sub x2, x30, x9
    b crm_quick_io_sleep
.size crm_quick_io_sleep_entry, .-crm_quick_io_sleep_entry

// The original selector branches on the physical 180-turn edge in w9.
// Our request takes the same action branch once, without writing a logical key.
// EOR/CBZ preserve the condition flags of the displaced test.
.global crm_select_walk_turn
.hidden crm_select_walk_turn
.type crm_select_walk_turn,%function
crm_select_walk_turn:
    adrp x16, crm_field_turn_owner
    ldr x17, [x16, :lo12:crm_field_turn_owner]
    str xzr, [x16, :lo12:crm_field_turn_owner]
    tbnz w9, #0, .Lselect_turn
    cbz x17, .Lcontinue_field
    eor x17, x17, x19
    cbnz x17, .Lcontinue_field
.Lselect_turn:
    add x16, x30, #0x84
    br x16
.Lcontinue_field:
    ret
.size crm_select_walk_turn, .-crm_select_walk_turn

// Stack 999 uses the first 40 bytes after retail .text. Move only the
// PC-independent prefix of the existing controls hook; keep its caller's LR.
.global crm_controls_hook_prefix
.hidden crm_controls_hook_prefix
.type crm_controls_hook_prefix,%function
crm_controls_hook_prefix:
    stp x29, x30, [sp, #-0x70]!
    stp x21, x22, [sp, #0x10]
    stp x23, x24, [sp, #0x20]
    stp x25, x26, [sp, #0x30]
    stp d8, d9, [sp, #0x40]
    str wzr, [sp, #0x58]
    str wzr, [sp, #0x5c]
    mov x24, x0
    mov x23, x1
    add x22, sp, #0xc8
    b __module_start - (0x23b8000 - 0x655878)
.size crm_controls_hook_prefix, .-crm_controls_hook_prefix
