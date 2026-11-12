// After the original 18520 shoulder table lookup, before 18990 collision:
// x20 is this call's player, x23 its 44-byte native local offset, x24 Chase.
// Only change E0. E1, Target, FOV, the original room casts and final camera
// all retain their native inputs/behavior. Preserve the original pitch in s0.
p4r1_held_frame_eye:
    adrp x8,0x124e000
    ldr x8,[x8,#0xc50]
    tbz x8,#4,p4r1_frame_fast_return
    ldrb w8,[x24,#0x26c]         // 19B20 selected its gun table
    cbnz w8,p4r1_frame_fast_return
    sub sp,sp,#0x70
    str x30,[sp,#0x68]
    str d0,[sp,#0x60]
    mrs x8,fpsr
    str x8,[sp,#0x58]
    bl r8_view_identity
    cbz x0,p4r1_frame_done
    cmp x0,x20
    b.ne p4r1_frame_done
    mov w8,#0x503c
    ldrb w8,[x1,x8]
    cbnz w8,p4r1_frame_done
    stp x0,x1,[sp]
    str x2,[sp,#0x10]
    stp w3,w4,[sp,#0x18]
    ldrb w8,[x20,#0x11a]
    cmp w8,#4
    b.ls p4r1_frame_done
    ldr x8,[x20,#0x108]
    cbz x8,p4r1_frame_done
    mov w1,#4
    bl 0x2b4f90                   // actual head part for the current player
    cbz x0,p4r1_frame_done
    ldr s3,[x0,#0x84]             // current animated head world Y
    ldr s4,[x20,#0xa8]
    fsub s3,s3,s4
    fmov w8,s3
    ubfx w8,w8,#23,#8
    cmp w8,#255
    b.eq p4r1_frame_done
    mov w8,#0x44610000            // 900
    fmov s4,w8
    fcmp s3,s4
    b.lt p4r1_frame_done
    mov w8,#0x8000
    movk w8,#0x4509,lsl #16       // 2200
    fmov s4,w8
    fcmp s3,s4
    b.gt p4r1_frame_done
    mov w8,#0xc000
    movk w8,#0x44c1,lsl #16       // 1550
    fmov s4,w8
    fdiv s3,s3,s4
    mov w8,#0xcccd
    movk w8,#0x3f4c,lsl #16      // .80
    fmov s4,w8
    fmax s3,s3,s4
    mov w8,#0x5c29
    movk w8,#0x3f8f,lsl #16      // 1.12
    fmov s4,w8
    fmin s3,s3,s4
    ldr s0,[x24,#0x270]
    fmov w8,s0
    ubfx w8,w8,#23,#8
    cmp w8,#255
    b.eq p4r1_frame_done
    fmov s4,#1.0
    fabs s1,s0
    fmin s1,s1,s4
    // Actual 1.0.2 TMP table: three native 44-byte entries.
    adrp x8,0xae2000
    add x8,x8,#0xbb8
    add x9,x8,#88
    fcmp s0,#0.0
    csel x9,x8,x9,ge
    ldr q16,[x9]
    ldur q17,[x8,#44]
    fsub v16.4s,v16.4s,v17.4s
    fmla v17.4s,v16.4s,v1.s[0]
    mov w8,#0xd70a
    movk w8,#0x3f23,lsl #16      // .64 of TMP's side offset
    fmov s4,w8
    fmul s5,s17,s4
    mov s6,v17.s[1]
    mov s7,v17.s[2]
    mov w8,#0x42f80000            // 124
    fmov s4,w8
    fadd s6,s6,s4
    mov w8,#0x43750000            // 245
    fmov s4,w8
    fsub s7,s7,s4
    fmul s5,s5,s3
    fmul s6,s6,s3
    fmul s7,s7,s3
    stp s5,s6,[sp,#0x30]
    str s7,[sp,#0x38]
    ldr d0,[x23]
    ldr w8,[x23,#8]
    str d0,[sp,#0x40]
    str w8,[sp,#0x48]
    bl p4r1_frame_same
    cbz w0,p4r1_frame_done
    ldr d0,[sp,#0x30]
    ldr w8,[sp,#0x38]
    str d0,[x23]
    str w8,[x23,#8]
    dmb ish
    bl p4r1_frame_same
    cbnz w0,p4r1_frame_done
    ldr d0,[sp,#0x40]
    ldr w8,[sp,#0x48]
    str d0,[x23]
    str w8,[x23,#8]
p4r1_frame_done:
    ldr x8,[sp,#0x58]
    msr fpsr,x8
    ldr d0,[sp,#0x60]
    ldr x30,[sp,#0x68]
    add sp,sp,#0x70
p4r1_frame_fast_return:
    ret

p4r1_frame_same:
    str x30,[sp,#-16]!
    bl r8_view_identity
    ldp x8,x9,[sp,#16]
    cmp x0,x8
    ccmp x1,x9,#0,eq
    ldr x8,[sp,#0x20]
    ccmp x2,x8,#0,eq
    ldp w8,w9,[sp,#0x28]
    ccmp w3,w8,#0,eq
    ccmp w4,w9,#0,eq
    b.ne p4r1_frame_foreign
    mov w8,#0x503c
    ldrb w8,[x1,x8]
    cmp w8,#0
    cset w0,eq
    ldr x30,[sp],#16
    ret
p4r1_frame_foreign:
    mov w0,wzr
    ldr x30,[sp],#16
    ret
