.section .text.quick_equip_hooks,"ax",%progbits
.p2align 2

/* Original BL at 4952f0. Hit continues with the genuine size, arena and
 * file id, at the common post-read binding path. Miss tail-calls 89610 with
 * every original argument and the original return address. */
.global crm_shortcut_rel_request
.hidden crm_shortcut_rel_request
.type crm_shortcut_rel_request,%function
crm_shortcut_rel_request:
    stp x18, x30, [sp, #-80]!
    stp x0, x1, [sp, #16]
    stp x2, x3, [sp, #32]
    stp x4, x5, [sp, #48]
    stp x6, x7, [sp, #64]
    mov w9, #0x52f4
    movk w9, #0x49, lsl #16
    mov x2, x1
    mov w1, w0
    sub x0, x30, x9
    mov x3, x19
    bl crm_shortcut_rel_copy
    cbz w0, .Lcold
    ldp x18, x30, [sp], #80
    str w0, [sp, #0xc]
    mov w9, #0x52f4
    movk w9, #0x49, lsl #16
    sub x16, x30, x9
    add x22, x16, #0xb28, lsl #12    // replay original 49534c ADRP
    add x16, x30, #0x5c             // 495350 loads official size and binds REL
    br x16
.Lcold:
    ldp x0, x1, [sp, #16]
    ldp x2, x3, [sp, #32]
    ldp x4, x5, [sp, #48]
    ldp x6, x7, [sp, #64]
    ldp x18, x30, [sp], #80
    mov w16, #0xbce4
    movk w16, #0x40, lsl #16  // 4952f4 - 89610
    sub x16, x30, x16
    br x16
.size crm_shortcut_rel_request,.-crm_shortcut_rel_request

/* The following instructions consume the callee-saved weapon arena and
 * table pointers. None of x0..x17 is live across the overwritten ADRP. */
.global crm_shortcut_rel_observe
.hidden crm_shortcut_rel_observe
.type crm_shortcut_rel_observe,%function
crm_shortcut_rel_observe:
    ldr w3, [sp, #0xc]
    stp x18, x30, [sp, #-16]!
    mov w9, #0x5350
    movk w9, #0x49, lsl #16
    sub x0, x30, x9
    add x22, x0, #0xb28, lsl #12  // original adrp x22, main+b28000
    ldrh w1, [x26]
    mov x2, x20
    mov x4, x19
    bl crm_shortcut_rel_seen
    ldp x18, x30, [sp], #16
    ret
.size crm_shortcut_rel_observe,.-crm_shortcut_rel_observe
