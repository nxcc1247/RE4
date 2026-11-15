.section .text.qte,"ax",%progbits

.global crm_scene_mash
.hidden crm_scene_mash
.type crm_scene_mash,%function

.p2align 2
crm_scene_mash:
    adrp    x9, crm_settings_word
    add     x9, x9, :lo12:crm_settings_word
    ldr     w9, [x9]
    tbnz    w9, #1, 1f
    adrp    x9, g_main_base
    add     x9, x9, :lo12:g_main_base
    ldr     x9, [x9]
    add     x9, x9, #0x261,lsl #12
    add     x9, x9, #0x390
    br      x9
1:  mov     w0, #0xffffffff
    ret
.size crm_scene_mash, .-crm_scene_mash

.global crm_boss_mash
.hidden crm_boss_mash
.type crm_boss_mash,%function

.p2align 2
crm_boss_mash:
    adrp    x9, crm_settings_word
    add     x9, x9, :lo12:crm_settings_word
    ldr     w9, [x9]
    tbnz    w9, #3, 1f
    adrp    x9, g_main_base
    add     x9, x9, :lo12:g_main_base
    ldr     x9, [x9]
    add     x9, x9, #0x261,lsl #12
    add     x9, x9, #0x390
    br      x9
1:  mov     w0, #0xffffffff
    ret
.size crm_boss_mash, .-crm_boss_mash

.global crm_scene_quick
.hidden crm_scene_quick
.type crm_scene_quick,%function

.p2align 2
crm_scene_quick:
    stp     x1, x30, [sp, #-16]!
    add     x9, x30, #0x208
    blr     x9
    ldp     x1, x30, [sp], #16
    tbnz    w0, #0, .Lquick_return
    adrp    x9, crm_settings_word
    ldr     w13, [x9, :lo12:crm_settings_word]
    tbnz    w13, #3, .Lquick_check_button
    tbz     w13, #1, .Lquick_return
.Lquick_check_button:
    ldrb    w10, [x1, #0x1b]
    cmp     w10, #3
    b.eq    .Lquick_callback
    cmp     w10, #4
    b.eq    .Lquick_callback
    cmp     w10, #18
    b.ne    .Lquick_return
.Lquick_callback:
    ldrb    w9, [x1, #0x18]
    ldr     x10, [x1, #8]
    tbz     w13, #3, .Lquick_scene
    // Mendez queues these callbacks during his native dodge and duck windows.
    cmp     w9, #37
    b.ne    .Lquick_mendez_duck
    add     x11, x30, #0x14a,lsl #12
    add     x11, x11, #0xad8  // main+0x1514e0
    cmp     x10, x11
    b.eq    .Lquick_accept
    // r11fs00 schedules this callback to mark the barn intro dodge as successful.
    add     x11, x30, #0x38c,lsl #12
    add     x11, x11, #0xac8  // main+0x3934d0
    cmp     x10, x11
    b.eq    .Lquick_accept
    b       .Lquick_scene
.Lquick_mendez_duck:
    cmp     w9, #19
    b.ne    .Lquick_scene
    add     x11, x30, #0x14a,lsl #12
    add     x11, x11, #0x28  // main+0x150a30
    cmp     x10, x11
    b.eq    .Lquick_accept
.Lquick_scene:
    tbz     w13, #1, .Lquick_return
    cmp     w9, #37
    b.eq    .Lquick_boulder
    cmp     w9, #48
    b.ne    .Lquick_return
    // LR-relative base of first kind 48 callback (main+0x420260); LR here is main+0x6a08.
    add     x11, x30, #0x419,lsl #12
    add     x11, x11, #0x858
    sub     x12, x10, x11
    cmp     x12, #0xa0
    b.hi    .Lquick_return
    tst     x12, #0x1f
    b.ne    .Lquick_return
    b       .Lquick_accept
.Lquick_boulder:
    // LR-relative target main+0x1bcfa0; LR here is main+0x6a08.
    add     x11, x30, #0x1b6,lsl #12
    add     x11, x11, #0x598
    cmp     x10, x11
    b.ne    .Lquick_return
.Lquick_accept:
    mov     w0, #1
.Lquick_return:
    ret
.size crm_scene_quick, .-crm_scene_quick

// The native capture establishes reciprocal actor links and a player damage routine.
.global crm_grab_count
.hidden crm_grab_count
.type crm_grab_count, %function
crm_grab_count:
    adrp x10, g_main_base
    ldr x10, [x10, :lo12:g_main_base]
    adrp x9, crm_settings_word
    ldr w9, [x9, :lo12:crm_settings_word]
    tbz w9, #2, .Lgrab_native
    cbz x19, .Lgrab_native
    movz x11, #0xb398
    movk x11, #0x113, lsl #16
    ldr x9, [x10, x11]
    cbz x9, .Lgrab_native
    ldrb w11, [x9, #0x114]
    cmp w11, #4
    b.ne .Lgrab_native
    ldr x11, [x9, #0x478]
    cmp x11, x19
    b.ne .Lgrab_native
    ldr x11, [x19, #0x478]
    cmp x11, x9
    b.ne .Lgrab_native
    mov w0, #31
    ret
.Lgrab_native:
    add x9, x10, #0x337, lsl #12
    add x9, x9, #0x80
    br x9
.size crm_grab_count, .-crm_grab_count

// QTE helpers: preserve NZCV via TBZ; disabled route leaves x30 untouched and computes x8 = g_main_base + 0xB25000; enabled route restores x8 and advances x30 by success delta.
.macro QTE_ENTRY name, success_off
    .global \name
    .hidden \name
    .type \name, %function
\name:
    str x8, [sp, #-16]!
    adrp x8, crm_settings_word
    ldr w8, [x8, :lo12:crm_settings_word]
    tbz w8, #1, .Lqte_disabled_\@
    // Enabled: restore x8, advance return PC past hook site.
    ldr x8, [sp], #16
    add x30, x30, #\success_off
    ret
.Lqte_disabled_\@:
    // Disabled: leave x30 untouched; x8 = g_main_base + 0xB25000.
    add sp, sp, #16
    adrp x8, g_main_base
    ldr x8, [x8, :lo12:g_main_base]
    add x8, x8, #0xb25, lsl #12
    ret
    .size \name, . - \name
.endm

QTE_ENTRY crm_scene_dodge_high, 0x32c
QTE_ENTRY crm_scene_dodge_low,  0x94
QTE_ENTRY crm_scene_dodge_pair, 0x48
QTE_ENTRY crm_scene_jump,       0x248

QTE_ENTRY crm_scene_laser_first, 0x50
QTE_ENTRY crm_scene_laser_second, 0x50
QTE_ENTRY crm_scene_laser_final, 0x40
