.section .text.settings_menu,"ax",%progbits
.p2align 2

.macro entry name
    .global \name
    .hidden \name
    .type \name, %function
\name:
.endm

.macro page rd
    adrp    x17, crm_controls_page
    ldr     \rd, [x17, :lo12:crm_controls_page]
.endm

entry crm_menu_first_entry
    mov     x4, x0
    mov     w3, w2
    mov     x2, x1
    mov     x1, x4
    ldr     x4, [x26]
    sub     x0, x30, #0xcec
    sub     x0, x0, #0x2ef, lsl #12
    b       crm_menu_first
.size crm_menu_first_entry, .-crm_menu_first_entry

entry crm_menu_invert_entry
    page    w16
    cbnz    w16, 1f
    add     x16, x30, #6, lsl #12
    add     x16, x16, #0xae4
    br      x16
1:  ret
.size crm_menu_invert_entry, .-crm_menu_invert_entry

entry crm_menu_draw_entry
    mov     w5, w4
    mov     w4, w3
    mov     x3, x2
    mov     x2, x1
    mov     x1, x0
    ldr     x6, [x26]
    sub     x0, x30, #0x28
    sub     x0, x0, #0x2f0, lsl #12
    b       crm_menu_draw
.size crm_menu_draw_entry, .-crm_menu_draw_entry

// Native tooltip keys have only three controller entries.
entry crm_menu_tip_key_entry
    mov     x1, xzr
    cmp     w9, #3
    b.hs    1f
    ldr     x1, [x8, x9, lsl #3]
1:  ret
.size crm_menu_tip_key_entry, .-crm_menu_tip_key_entry

entry crm_menu_tip_entry
    mov     x3, x20
    mov     x2, x1
    mov     x1, x0
    sub     x0, x30, #0x484
    sub     x0, x0, #0x2f0, lsl #12
    b       crm_menu_tip
.size crm_menu_tip_entry, .-crm_menu_tip_entry

// Preserve the native Cancel test. Return to the controller page first on Cancel.
entry crm_menu_cancel_entry
    add     x16, x30, #0xe0
    cbz     w0, .Lmenu_branch
    page    w16
    cbnz    w16, 1f
    ret
1:  add     x30, x30, #0x1c0
    b       .Lmenu_back
.size crm_menu_cancel_entry, .-crm_menu_cancel_entry

// Run before native row 1/2 handling so submenu row indices are private.
entry crm_menu_select_entry
    ldrb    w8, [x20, #0x1e8]
    page    w16
    cbnz    w16, .Lmenu_child
    cmp     w8, #3
    b.lo    1f
    b.eq    .Lmenu_enter
    cmp     w8, #4
    b.eq    .Lmenu_enter
    cmp     w8, #5
    b.eq    .Lmenu_enter
    add     x16, x30, #0x15c
    b       .Lmenu_branch
1:  ret

.Lmenu_switch:
    ldr     w9, [x26, #0x20]
    eor     w9, w9, w9, lsr #1
    eor     w9, w9, w9, lsr #5
    tbz     w9, #26, .Lmenu_idle
    b       .Lmenu_toggle

.Lmenu_enter:
    ldr     w9, [x26, #0x20]
    tbz     w9, #31, .Lmenu_idle
    // Parent rows 3/4/5 open custom buttons, gyro and QTE.
    mov     w9, #6
    sub     w9, w9, w8
    str     w9, [x17, :lo12:crm_controls_page]
    mov     w9, wzr
    b       .Lmenu_move_cursor

.Lmenu_child:
    ldr     w9, [x26, #0x20]
    cmp     w16, #3
    b.hs    .Lmenu_custom
    cmp     w16, #2
    b.eq    .Lmenu_gyro_child
    cmp     w8, #3
    b.hs    .Lmenu_child_back
    eor     w9, w9, w9, lsr #1
    eor     w9, w9, w9, lsr #5
    tbz     w9, #26, .Lmenu_idle
    add     w1, w8, #1
    b       .Lmenu_toggle
.Lmenu_gyro_child:
    cbnz    w8, .Lmenu_gyro_level
    mov     w1, wzr
    b       .Lmenu_switch
.Lmenu_gyro_level:
    cmp     w8, #1
    b.ne    .Lmenu_child_back
    // RE4's native slider increments with bit 26, decrements with bit 27.
    ubfx    w2, w9, #26, #1
    ubfx    w10, w9, #27, #1
    sub     w2, w2, w10
    mov     w1, #5
    cbnz    w2, .Lmenu_change
    tbz     w9, #31, .Lmenu_idle
    b       .Lmenu_change
.Lmenu_child_back:
    tbz     w9, #31, .Lmenu_idle
.Lmenu_back:
    cmp     w16, #4
    b.lo    1f
    sub     w9, w16, #4
    mov     w10, #3
    str     w10, [x17, :lo12:crm_controls_page]
    b       .Lmenu_move_cursor
1:
    mov     w9, #6
    sub     w9, w9, w16
    str     wzr, [x17, :lo12:crm_controls_page]
.Lmenu_move_cursor:
    str     w9, [x20, #0x1e8]
    str     wzr, [x20, #0x1f0]
    // The native page copies its persisted cursor back into the widget on redraw.
    sub     x16, x30, #0x3a4
    add     x16, x16, #0xf74, lsl #12
    str     w9, [x16, #0x380]
    b       .Lmenu_sound
.Lmenu_custom:
    sub     x0, x30, #0x3a4
    sub     x0, x0, #0x2f1, lsl #12
    mov     w1, w8
    mov     w2, w9
    stp     x30, xzr, [sp, #-16]!
    bl      crm_custom_select
    ldp     x30, xzr, [sp], #16
    cbz     w0, .Lmenu_idle
    cmp     w0, #1
    b.eq    .Lmenu_sound
    sub     w9, w0, #2
    b       .Lmenu_move_cursor
.Lmenu_toggle:
    mov     w2, wzr
.Lmenu_change:
    sub     x0, x30, #0x3a4
    sub     x0, x0, #0x2f1, lsl #12
    stp     x30, xzr, [sp, #-16]!
    bl      crm_settings_change
    ldp     x30, xzr, [sp], #16
    cbz     w0, .Lmenu_idle
.Lmenu_sound:
    // Enter the native sound/return path with the main-relative destination.
    sub     x16, x30, #5, lsl #12
    sub     x16, x16, #0xbc0
    mov     w1, #0x35
.Lmenu_branch:
    br      x16
.Lmenu_idle:
    sub     x16, x30, #0xfc
    sub     x16, x16, #3, lsl #12
    br      x16
.size crm_menu_select_entry, .-crm_menu_select_entry
