// Standalone pure-GPR testable equivalent of an inline sdk_input insertion.
// x0=crm_gate result(P/0), x1=original middle axes/raw, x2=final input,
// x3=current final held. Return x0=new held. Clobbers x8..11,NZCV only.
// Inline insertion should mutate x28 and [x24+18] BEFORE native260AA0 computes
// previous/pressed/released. Must run even when P2's camera state lock is busy.
// Uses old final KEY_RUN as latch; no added private RW storage.
reload_r3_sprint:
    and x3, x3, #0xffffffffffffffbf
    cbz x0, reload_r3_sprint_done
    ldp w8, w9, [x1]
    // Producer's actual quantized physical-left axes are bounded [-63,+63].
    mul w8, w8, w8
    madd w8, w9, w9, w8
    cmp w8, #900
    b.le reload_r3_sprint_done
    ldp w8, w9, [x1, #0x10]
    bic w9, w9, w8
    tbnz w9, #15, reload_r3_sprint_on
    ldr x8, [x2, #0x10]
    // First activation cannot inherit original B->RUN if an earlier unpatched
    // frame supplied both bits. B+reload also naturally cancels the old latch.
    tbnz x8, #18, reload_r3_sprint_done
    tbz x8, #6, reload_r3_sprint_done
reload_r3_sprint_on:
    orr x3, x3, #0x40
reload_r3_sprint_done:
    mov x0, x3
    ret
