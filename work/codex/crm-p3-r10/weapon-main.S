// Called by the SUB producer/consumer after player, pause and death checks.
// x1=main ASLR base, x2=P, x3=G. Return w11=1 gun,2 native knife,3 owned
// unheld reload; 0 rejected. Preserve x1..3,x12,x17 and the outer return PC.
r6_weapon_intent:
    adrp x8, 0x124e000
    ldr x10, [x8, #0xc50]
    ldrb w8, [x2, #0x115]
    cmp w8, #11
    b.eq r6_weapon_knife_state
    cmp w8, #3
    b.hi r6_weapon_gun
    // Default-layout knife stance has its own held key. Only entry from
    // ordinary states can seed published camera yaw; keys held together keep
    // the native gun-first choice until move11 confirms an actual knife stance.
    tbnz x10, #4, r6_weapon_gun
    tbnz x10, #11, r6_weapon_knife_held
r6_weapon_gun:
    adrp x8, 0x1265000
    ldr x8, [x8, #0xa28]
    adrp x9, 0x31c000
    add x9, x9, #0xc60
    cmp x8, x9
    b.eq r6_weapon_gun_class_ok
    adrp x9, 0x335000
    add x9, x9, #0x1a0
    cmp x8, x9
    b.eq r6_weapon_shotgun
    adrp x9, 0x327000
    add x9, x9, #0xf0
    cmp x8, x9
    b.ne r6_weapon_fail
    mov w16, #1
    b r6_weapon_extra_gun
r6_weapon_shotgun:
    mov w16, wzr
r6_weapon_extra_gun:
    // Producer also masks the final movement buttons, so reject an unknown
    // player action or scope here, before publishing any private axes.
    adrp x8, 0x1131000
    ldrb w8, [x8, #0x76c]
    cmp w8, #10
    ccmp w8, #17, #4, ne
    b.ne r6_weapon_fail
    ldr x8, [x2, #0x938]
    cbz x8, r6_weapon_fail
    ldr x8, [x8, #0x38]
    cbz x8, r6_weapon_fail
    ldrb w8, [x2, #0x115]
    cmp w8, #3
    b.ls r6_weapon_gun_class_ok
    cmp w8, #6
    b.ne r6_weapon_fail
    ldrb w8, [x2, #0x116]
    ldrb w9, [x2, #0x117]
    cbz w8, r6_weapon_phase3_max
    cmp w8, #1
    b.eq r6_weapon_ready
    cmp w8, #2
    b.eq r6_weapon_phase1_max
    cmp w8, #4
    b.ne r6_weapon_fail
    cbz w16, r6_weapon_phase3_max
    cmp w9, #4
    b.ne r6_weapon_phase3_max
    // Only the alternate native machinegun reload dispatch indexes sub4.
    adrp x8, 0xb25000
    ldr x8, [x8, #0xdd0]
    ldr w8, [x8]
    cmp w8, #1
    b.ne r6_weapon_fail
    b r6_weapon_gun_class_ok
r6_weapon_ready:
    cbnz w16, r6_weapon_phase1_max
    cmp w9, #4
    b.eq r6_weapon_gun_class_ok
r6_weapon_phase1_max:
    cmp w9, #1
    b.hi r6_weapon_fail
    b r6_weapon_gun_class_ok
r6_weapon_phase3_max:
    cmp w9, #3
    b.hi r6_weapon_fail
r6_weapon_gun_class_ok:
    mov w11, #1
    tbnz x10, #4, r6_weapon_return
    ldr w8, [x2, #0x114]
    and w9, w8, #0xfcffffff
    mov w11, #0x600
    movk w11, #4, lsl #16
    cmp w9, w11
    b.eq r6_weapon_unheld
    // Only the machinegun reload dispatch actually has a substate 4.
    movk w11, #0x404, lsl #16
    cmp w8, w11
    b.ne r6_weapon_ready_owner
    adrp x8, 0x1265000
    ldr x8, [x8, #0xa28]
    adrp x9, 0x327000
    add x9, x9, #0xf0
    cmp x8, x9
    b.eq r6_weapon_unheld
    b r6_weapon_fail
r6_weapon_ready_owner:
    mov w9, #0x600
    movk w9, #1, lsl #16
    cmp w8, w9
    b.ne r6_weapon_fail
    adrp x8, 0xb2c000
    ldr x8, [x8, #0x768]
    cmp x8, x2
    b.ne r6_weapon_fail
r6_weapon_unheld:
    mov w11, #3
    ret
r6_weapon_knife_state:
    ldrb w8, [x2, #0x116]
    ldrb w9, [x2, #0x117]
    cmp w8, #1
    b.eq r6_weapon_knife_ready
    cbnz w8, r6_weapon_fail
    cmp w9, #3
    b.hi r6_weapon_fail
    b r6_weapon_knife_held
r6_weapon_knife_ready:
    cmp w9, #1
    b.hi r6_weapon_fail
r6_weapon_knife_held:
    adrp x8, 0x1131000
    ldrb w8, [x8, #0x76c]
    cmp w8, #10
    ccmp w8, #17, #4, ne
    b.ne r6_weapon_fail
    ldr x8, [x2, #0x938]
    cbz x8, r6_weapon_fail
    ldrsb w9, [x8, #0x4e]
    cmp w9, #0
    b.gt r6_weapon_fail
    stp x16, x30, [sp, #-16]!
    bl 0x338330
    ldp x16, x30, [sp], #16
    cbz w0, r6_weapon_fail
    mov w11, #2
    ret
r6_weapon_fail:
    mov w11, wzr
r6_weapon_return:
    ret

// Only four BL callers in shotgun and machinegun raise/ready receive this
// wrapper. Native transitions still call the equipped weapon's vtable+A0
// predicate and native reload code with unmodified ammunition/animation.
r6_weapon_held_reload:
    stp x16, x30, [sp, #-16]!
    bl 0x316b00
    ldp x16, x30, [sp], #16
    cbnz w0, r6_weapon_reload_return
    adrp x8, 0x124e000
    ldr x9, [x8, #0xc50]
    tbz x9, #4, r6_weapon_reload_return
    ldr x8, [x8, #0xc58]
    ubfx w0, w8, #18, #1
r6_weapon_reload_return:
    ret
