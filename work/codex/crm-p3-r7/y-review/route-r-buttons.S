// Call from sdk_input immediately after crm_gate's results were moved into
// x20=P/0 and x21=G. x19=MID, x24=PAD, x28=current mapped held. The P2 lock
// has not yet been requested. x17, LR, all callee-save and all FP are preserved
// except intentional x28; scratch x0..16 and NZCV. One command per physical R
// press; 260AA0..ACCh retains its normal edge/release calculation.
r6_route_r_buttons:
    cbz x21, r6_buttons_done
    ldr w8, [x19, #0x14]
    tbnz w8, #5, r6_buttons_check_layout
    tbz w8, #14, r6_buttons_done
r6_buttons_check_layout:
    adrp x8, 0xb25000
    ldr x8, [x8, #0xda0]
    cbz x8, r6_buttons_done
    ldr x8, [x8]
    cbz x8, r6_buttons_done
    ldrb w8, [x8, #0xb]
    sub w8, w8, #1
    cmp w8, #1
    b.hi r6_buttons_done // only the two native Ashley-on-R layouts
    adrp x2, 0x113b000
    ldr x2, [x2, #0x398]
    cbz x2, r6_buttons_done
    stp x17, x30, [sp, #-16]!
    mov x0, x20
    mov x1, x21
    bl camera_r5_classify
    // FREE and held standard-gun AIM are gameplay. All menus, actions, hard
    // scene changes, special cameras and unsupported states keep native input.
    cbz w0, r6_buttons_gameplay
    cmp w0, #2
    b.ne r6_buttons_return
r6_buttons_gameplay:
    ldp w9, w8, [x19, #0x10] // previous/current physical mid mask
    tbz w8, #5, r6_buttons_r3
    and x28, x28, #0xfffffffffffffdff // R no longer issues KEY_ASHLEY
r6_buttons_r3:
    tbz w8, #14, r6_buttons_publish
    tbz w9, #14, r6_buttons_call_ashley
    ldr x10, [x24, #0x10]
    tbz x10, #9, r6_buttons_publish // held across menu exit: wait for new press
r6_buttons_call_ashley:
    orr x28, x28, #0x200
r6_buttons_publish:
    str x28, [x24, #0x18]
    cbnz w0, r6_buttons_return // a genuine aim still owns its camera
    cbz x20, r6_buttons_return
    tbz w8, #5, r6_buttons_return
    tbnz w9, #5, r6_buttons_return
    mov x0, x20
    mov x1, x21
    bl r6_queue_rear
r6_buttons_return:
    ldp x17, x30, [sp], #16
r6_buttons_done:
    ret
