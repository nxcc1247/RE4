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

.section .bss.control_layout,"aw",%nobits
crm_ashley_last_label:
    .byte 0
