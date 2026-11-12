// Remember the player's intent during a temporary action; never move the action camera.
// Record only identity, room and reset generation, never stick deltas or an old pose.
// Called by the locked observer with w0=classification, x1=P, w2=room, x3=transition.
p4_action_observe:
    cbz w0, p4_action_return
    adrp x14,0xb2c000
    add x14,x14,#0xfb0
    adrp x8,0x113b000
    ldr x8,[x8,#0x398]
    cbz x1,p4_action_forget
    cmp x1,x8
    b.ne p4_action_forget
    adrp x9,0xb1a000
    ldr x9,[x9,#0xe08]
    cbz x9,p4_action_forget
    ldrb w8,[x9,#0x28]
    cmp w8,#3
    b.ne p4_action_forget
    mov w8,#0x503c
    ldrb w8,[x9,x8]
    cbnz w8,p4_action_forget
    ldr w8,[x1,#0x544]
    tbnz w8,#1,p4_action_forget
    mov w8,#0x5090
    add x8,x9,x8
    ldp w10,w11,[x8]
    ldr x12,p4_action_block01
    orr x10,x10,x11,lsl #32
    tst x10,x12
    b.ne p4_action_forget
    ldr x10,[x8,#8]
    ldr x12,p4_action_block23
    tst x10,x12
    b.ne p4_action_forget
    ldrb w10,[x1,#0x114]
    cbz w10,p4_action_soft
    // Live player reaction or externally dispatched action. Do not arm on death.
    cmp w10,#4
    b.hi p4_action_forget
    mov w8,#0x5028
    ldrsh w8,[x9,x8]
    cmp w8,#0
    b.le p4_action_forget
    b p4_action_check_right
p4_action_soft:
    cmp w0,#1
    b.ne p4_action_forget
    // Only a door / generic event, not the inventory, a gun/knife or the vault.
    ldrb w8,[x1,#0x115]
    cmp w8,#6
    b.eq p4_action_forget
    cmp w8,#0xb
    b.eq p4_action_forget
    cmp w8,#0xc
    b.eq p4_action_forget
    mov w8,#0x5090
    ldr w10,[x9,x8]
    tbnz w10,#12,p4_action_check_right
    tbnz w10,#14,p4_action_check_right
    tbnz w10,#18,p4_action_check_right
    ldr w10,[x9,#0x1a8]
    tbz w10,#28,p4_action_forget
p4_action_check_right:
    mov w8,#0x5020
    ldr w10,[x9,x8]
    ldr w11,[x3,#0xc]
    stp x0,x1,[sp,#-0xa0]!
    stp x2,x3,[sp,#0x10]
    stp x14,x30,[sp,#0x20]
    stp w10,w11,[sp,#0x30]
    stp q0,q1,[sp,#0x40]
    stp q2,q3,[sp,#0x60]
    stp q4,q5,[sp,#0x80]
    str q6,[sp,#-16]!
    bl right_camera_vector
    cbnz w0,p4_action_sample_done
    // The action may explicitly suppress its mapped axes. A fresh physical
    // sample can arm the handoff without driving that camera or applying a delta.
    adrp x8,0xb2c000
    add x8,x8,#0xcc0
    ldar w9,[x8]
    cbz w9,p4_action_sample_done
    add x10,x8,#0x28
    ldar w11,[x10]
    cmp w9,w11
    b.ne p4_action_sample_done
    ldr w11,[x8,#4]
    cmp w11,#3
    b.ne p4_action_sample_done
    ldr w11,[x8,#0x2c]
    cbz w11,p4_action_sample_done
    adrp x10,0xb2c000
    ldr w10,[x10,#0xc28]
    cbz w10,p4_action_sample_done
    ldp w11,w12,[x8,#0x18]
    dmb ishld
    ldar w10,[x8]
    cmp w10,w9
    b.ne p4_action_sample_done
    mov w8,w11
    mov w9,w12
    mov w10,#32767
    bl right_r6_radial
p4_action_sample_done:
    ldr q6,[sp],#16
    ldp q0,q1,[sp,#0x40]
    ldp q2,q3,[sp,#0x60]
    ldp q4,q5,[sp,#0x80]
    ldp x14,x30,[sp,#0x20]
    mov w8,w0
    ldp x0,x1,[sp]
    ldp x2,x3,[sp,#0x10]
    ldp w10,w11,[sp,#0x30]
    add sp,sp,#0xa0
    cbz w8,p4_action_return
    stp w10,w11,[x14,#8]
    stlr x1,[x14]
    ret
p4_action_forget:
    stlr xzr,[x14]
p4_action_return:
    ret
p4_action_block01: .word 0x14108060,0x0064a000
p4_action_block23: .word 0x40008000,0x00000800

// camera_r5_prepare has accepted FREE; x21=P2, x25=G, x26=P, w19=sampled generation.
// The captured point comes from the frame the player actually saw, after native FDF8.
p4_action_restore:
    adrp x8,0xb2c000
    add x8,x8,#0xfb0
    ldar x9,[x8]
    cbz x9,p4_restore_return
    stlr xzr,[x8]
    cmp x9,x26
    b.ne p4_restore_return
    ldp w9,w10,[x8,#8]
    mov w11,#0x5020
    ldr w11,[x25,x11]
    cmp w9,w11
    ccmp w10,w19,#0,eq
    b.ne p4_restore_return
    str x30,[sp,#-16]!
    bl p4_copy_live_source
    ldr x30,[sp],#16
    cbz w0,p4_restore_return
    dmb ishld
    ldr w8,[x21,#0x50c]
    cmp w8,w19
    b.ne p4_restore_return
    adrp x8,0x113b000
    ldr x8,[x8,#0x398]
    cmp x8,x26
    b.ne p4_restore_return
    adrp x8,0xb1a000
    ldr x8,[x8,#0xe08]
    cmp x8,x25
    b.ne p4_restore_return
    mov w9,#0x5020
    ldr w9,[x8,x9]
    ldr w10,[x21,#0x508]
    cmp w9,w10
    b.ne p4_restore_return
    mov w9,#0x503c
    ldrb w9,[x8,x9]
    cbnz w9,p4_restore_return
    mov w8,#0x105
    str w8,[x21,#0x510]
p4_restore_return:
    ret
