// Two local BL hooks only:19B70 b0f60b94 and19BD4 97f60b94.
// Original calls317630; do NOT patch its global entry because other consumers
// need the original weapon-state predicate. Parent supplies expanded crm_gate.
// x0 is original currentP. No FP mutation; AAPCS/nonvolatile preserved.
reload_r4_camera_predicate:
    stp x0, x30, [sp, #-16]!
    bl crm_gate
    ldp x8, x30, [sp], #16
    cmp x0, x8
    b.ne reload_r4_camera_original
    mov w0, wzr
    ret
reload_r4_camera_original:
    mov x0, x8
    b 0x317630
