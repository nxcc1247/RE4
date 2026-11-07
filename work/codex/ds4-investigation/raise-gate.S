// DS4 authored input/tail gate. DeepSeek draft rewritten during ABI review.
// No animation rate/time writes; only private mapped-right is zeroed while locked.
raise_gate_tick:
    stp x0,x8,[sp,#-64]!
    stp x9,x10,[sp,#16]
    stp x11,x30,[sp,#32]
    mrs x11,nzcv
    str x11,[sp,#48]
    bl raise_gate_pred
    cbz w0,raise_tick_restore
    adrp x9,0xb2c000
    str xzr,[x9,#0x7b8]
raise_tick_restore:
    ldr x11,[sp,#48]
    msr nzcv,x11
    ldp x11,x30,[sp,#32]
    ldp x9,x10,[sp,#16]
    ldp x0,x8,[sp],#64
    adrp x8,0xb2c000
    b 0x508a8c

raise_gate_right_cam:
    stp x0,x8,[sp,#-64]!
    stp x9,x10,[sp,#16]
    stp x11,x30,[sp,#32]
    mrs x11,nzcv
    str x11,[sp,#48]
    bl raise_gate_pred
    cbz w0,raise_cam_continue
    ldr x11,[sp,#48]
    msr nzcv,x11
    ldp x11,x30,[sp,#32]
    ldp x9,x10,[sp,#16]
    ldp x0,x8,[sp],#64
    mov w0,wzr
    fmov s0,wzr
    fmov s1,wzr
    ret
raise_cam_continue:
    ldr x11,[sp,#48]
    msr nzcv,x11
    ldp x11,x30,[sp,#32]
    ldp x9,x10,[sp,#16]
    ldp x0,x8,[sp],#64
    str x30,[sp,#-16]!
    b 0x2b5a6c

raise_gate_native:
    cbnz w0,raise_native_original_done
    stp x0,x8,[sp,#-64]!
    stp x9,x10,[sp,#16]
    stp x11,x30,[sp,#32]
    mrs x11,nzcv
    str x11,[sp,#48]
    sub sp,sp,#48
    stp q0,q1,[sp]
    mrs x11,fpsr
    str x11,[sp,#32]
    bl raise_gate_pred
    cbz w0,raise_native_continue
    cmp x8,x19
    b.ne raise_native_continue
    ldr s0,[x19,#0x2fc]
    fmov w10,s0
    ubfx w10,w10,#23,#8
    cmp w10,#255
    b.eq raise_native_continue
    fmov s1,#7.0
    fcmp s0,s1
    b.lt raise_native_continue
    ldr x11,[sp,#32]
    msr fpsr,x11
    ldp q0,q1,[sp]
    add sp,sp,#48
    ldr x11,[sp,#48]
    msr nzcv,x11
    ldp x11,x30,[sp,#32]
    ldp x9,x10,[sp,#16]
    ldp x0,x8,[sp],#64
    b 0x31dc90
raise_native_continue:
    ldr x11,[sp,#32]
    msr fpsr,x11
    ldp q0,q1,[sp]
    add sp,sp,#48
    ldr x11,[sp,#48]
    msr nzcv,x11
    ldp x11,x30,[sp,#32]
    ldp x9,x10,[sp,#16]
    ldp x0,x8,[sp],#64
    b 0x31dc78
raise_native_original_done:
    b 0x31dc90

// Returns W0, leaves X8=actor on success. Clobbers X8..X11/NZCV.
// Current owned ordinary Leon handgun and held ZR, raise or tail only.
raise_gate_pred:
    adrp x8,0x113b000
    ldr x8,[x8,#0x398]
    cbz x8,raise_pred_false
    adrp x9,0xb2c000
    ldr x10,[x9,#0xd20]
    cmp x8,x10
    b.ne raise_pred_false
    ldr w10,[x9,#0xf60]
    cbz w10,raise_pred_false
    ldr w11,[x9,#0xd3c]
    cmp w10,w11
    b.ne raise_pred_false
    ldrh w10,[x8,#0x114]
    cmp w10,#0x600
    b.ne raise_pred_false
    adrp x9,0x124e000
    ldr x9,[x9,#0xc50]
    tbz x9,#4,raise_pred_false
    ldrh w10,[x8,#0x116]
    cmp w10,#0x401
    b.eq raise_pred_true
    and w11,w10,#0xff
    cbnz w11,raise_pred_false
    lsr w10,w10,#8
    cmp w10,#3
    b.hi raise_pred_false
raise_pred_true:
    mov w0,#1
    ret
raise_pred_false:
    mov w0,wzr
    ret
