// Read the world point the gun has actually steered during its raising FCV.
// The gun owns the sample, its angle accumulation and its native handoff.
// Here repeated renders only compose an absolute point, never add an angle.
// x20=view state,x21=gun session,x22=P,x24=bound gun. Return 0 normal,
// 1 compose the latest held point, 2 hand control to the native relative view.
p4r1_early_view_sync:
    mov w8,#0x503c
    ldrb w8,[x23,x8]
    cbnz w8,p4r1_early_no
    ldr w8,[x20,#0x40]
    cmp w8,#2
    b.ne p4r1_early_check
    adrp x9,0xb2c000
    ldr w9,[x9,#0x7e0]
    ldr w10,[x20,#0x3c]
    cmp w9,w10
    b.eq p4r1_early_keep_final
    mov w0,#2
    ret
p4r1_early_keep_final:
    mov w0,#1
    ret
p4r1_early_check:
    adrp x9,0xb2c000
    add x9,x9,#0xf70
    ldar w10,[x9]
    cbz w10,p4r1_early_no
    str x30,[sp,#-16]!
    bl right_camera_vector
    ldr x30,[sp],#16
    cbnz w0,p4r1_early_no
    adrp x9,0xb2c000
    add x9,x9,#0xf70
    ldar w12,[x9]
    cbz w12,p4r1_early_no
    ldr w8,[x20,#0x18]
    cmp w8,w12
    b.ne p4r1_early_no
    ldr w8,[x21,#0x1c]
    cmp w8,w12
    b.ne p4r1_early_no
    ldar x8,[x21]
    cmp x8,x22
    b.ne p4r1_early_no
    ldr x8,[x21,#8]
    cmp x8,x24
    b.ne p4r1_early_no
    ldr x8,[x21,#0x10]
    ldr x10,[x20,#0x10]
    cmp x8,x10
    b.ne p4r1_early_no
    ldr w13,[x9,#4]
    cbz w13,p4r1_early_no
    ldr x14,[x9,#8]
    cbz x14,p4r1_early_no
    ldr x15,[x9,#0x18]
    tbz w15,#0,p4r1_early_no
    ldr x16,[x9,#0x20]
    ldr w17,[x9,#0x28]
    fmov d0,x16
    mov v0.s[2],w17
    mov v0.s[3],wzr
    fabs v1.4s,v0.4s
    faddp v1.4s,v1.4s,v1.4s
    faddp s1,v1.2s
    fmov w8,s1
    ubfx w8,w8,#23,#8
    cmp w8,#255
    b.eq p4r1_early_no
    dmb ishld
    ldar w8,[x9]
    cmp w8,w12
    ldr w8,[x9,#4]
    ccmp w8,w13,#0,eq
    ldr x8,[x9,#8]
    ccmp x8,x14,#0,eq
    ldr x8,[x9,#0x18]
    ccmp x8,x15,#0,eq
    ldr x8,[x9,#0x20]
    ccmp x8,x16,#0,eq
    ldr w8,[x9,#0x28]
    ccmp w8,w17,#0,eq
    b.ne p4r1_early_no
    str x16,[x20,#0x20]
    str w17,[x20,#0x28]
    mov w8,#1
    tbz x15,#32,p4r1_early_set
    adrp x10,0xb2c000
    ldr w10,[x10,#0x7e0]
    str w10,[x20,#0x3c]
    mov w8,#2
p4r1_early_set:
    str w8,[x20,#0x40]
    mov w0,#1
    ret
p4r1_early_no:
    mov w0,wzr
    ret
