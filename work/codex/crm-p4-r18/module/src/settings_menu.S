.section .text.settings_menu,"ax",%progbits
.p2align 2

    .hidden crm_menu_draw_entry
    .global crm_menu_draw_entry
    .type crm_menu_draw_entry, %function
crm_menu_draw_entry:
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

    .hidden crm_menu_tip_entry
    .global crm_menu_tip_entry
    .type crm_menu_tip_entry, %function
crm_menu_tip_entry:
    mov     x3, x20
    mov     x2, x1
    mov     x1, x0
    sub     x0, x30, #0x484
    sub     x0, x0, #0x2f0, lsl #12
    b       crm_menu_tip
    .size crm_menu_tip_entry, .-crm_menu_tip_entry

    .hidden crm_menu_select_entry
    .global crm_menu_select_entry
    .type crm_menu_select_entry, %function
crm_menu_select_entry:
    cbz     w8, .Lcrm_sel_ret
    mov     w16, w8
    sub     w16, w16, #3
    cbz     w16, .Lcrm_sel_in_range
    eor     w17, w16, #1
    cbz     w17, .Lcrm_sel_in_range
    eor     w17, w16, #2
    cbz     w17, .Lcrm_sel_in_range
    eor     w17, w16, #3
    cbz     w17, .Lcrm_sel_in_range
    b       .Lcrm_sel_out
.Lcrm_sel_in_range:
    ldr     w17, [x26, #0x20]
    lsr     w16, w17, #26
    eor     w16, w16, w17, lsr #27
    eor     w16, w16, w17, lsr #31
    and     w16, w16, #1
    cbz     w16, .Lcrm_sel_unchanged
#if defined(CRM_V11_QTE) && CRM_V11_QTE
    sub     x0, x30, #0x3b8
    sub     x0, x0, #0x2f1, lsl #12
    sub     w1, w8, #3
    mrs     x16, nzcv
    stp     x30, x16, [sp, #-16]!
    bl      crm_settings_toggle
    ldp     x30, x16, [sp], #16
    msr     nzcv, x16
#else
    mov     w16, w8
    sub     w16, w16, #3
    mov     w17, #1
    lsl     w17, w17, w16
    adrp    x16, crm_settings_word
    add     x16, x16, :lo12:crm_settings_word
    ldr     w16, [x16]
    eor     w16, w16, w17
    adrp    x17, crm_settings_word
    add     x17, x17, :lo12:crm_settings_word
    str     w16, [x17]
#endif
    mov     w1, #0x35
    sub     x16, x30, #0xbd4
    sub     x16, x16, #5, lsl #12
    br      x16

.Lcrm_sel_out:
    add     x16, x30, #0x148
    br      x16

.Lcrm_sel_unchanged:
    sub     x16, x30, #0x110
    sub     x16, x16, #3, lsl #12
    br      x16

.Lcrm_sel_ret:
    ret
    .size crm_menu_select_entry, .-crm_menu_select_entry
