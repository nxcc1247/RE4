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
    ldr     w9, [x9, :lo12:crm_settings_word]
    tbz     w9, #1, .Lquick_return
    ldrb    w9, [x1, #0x18]
    cmp     w9, #37
    b.ne    .Lquick_return
    ldrb    w9, [x1, #0x1b]
    cmp     w9, #3
    b.eq    .Lquick_callback
    cmp     w9, #4
    b.eq    .Lquick_callback
    cmp     w9, #18
    b.ne    .Lquick_return
.Lquick_callback:
    ldr     x9, [x1, #8]
    sub     x10, x30, #0xa08
    sub     x10, x10, #6,lsl #12
    add     x10, x10, #0x1bc,lsl #12
    add     x10, x10, #0xfa0
    cmp     x9, x10
    b.ne    .Lquick_return
    mov     w0, #1
.Lquick_return:
    ret
.size crm_scene_quick, .-crm_scene_quick

.global crm_grab_count
.hidden crm_grab_count
.type crm_grab_count,%function

.p2align 2
crm_grab_count:
    adrp    x9, crm_settings_word
    add     x9, x9, :lo12:crm_settings_word
    ldr     w9, [x9]
    tbz     w9, #2, 1f
    mov     w0, #31
    ret
1:  adrp    x9, g_main_base
    add     x9, x9, :lo12:g_main_base
    ldr     x9, [x9]
    add     x9, x9, #0x337,lsl #12
    add     x9, x9, #0x080
    br      x9
.size crm_grab_count, .-crm_grab_count
