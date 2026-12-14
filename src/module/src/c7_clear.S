// C7 post-clear restore entry points. These replace the two confirmed plain-store
// clear instructions (grenade 31BFE4, rifle 33449C), so they are NOT ABI calls:
// save all GP/FP/NZCV/LR/SP, call the C decision helper, execute the original store
// when the pending token is not consumed, restore everything, then branch to the
// actual resume instruction. x16/x17 are only used after resume-proven dead at both
// sites (31BFE8/31BFEC use x8/x19/x21; 3344A0/3344A4 use x8/x19).
    .section .text.c7_clear, "ax", %progbits
    .macro C7_ENTRY name, ptr_off, resume, site
    .global \name
    .hidden \name
\name:
    sub     sp, sp, #0x340
    stp     x0, x1, [sp, #0x00]
    stp     x2, x3, [sp, #0x10]
    stp     x4, x5, [sp, #0x20]
    stp     x6, x7, [sp, #0x30]
    stp     x8, x9, [sp, #0x40]
    stp     x10, x11, [sp, #0x50]
    stp     x12, x13, [sp, #0x60]
    stp     x14, x15, [sp, #0x70]
    stp     x16, x17, [sp, #0x80]
    stp     x18, x19, [sp, #0x90]
    stp     x20, x21, [sp, #0xA0]
    stp     x22, x23, [sp, #0xB0]
    stp     x24, x25, [sp, #0xC0]
    stp     x26, x27, [sp, #0xD0]
    stp     x28, x29, [sp, #0xE0]
    str     x30, [sp, #0xF0]
    mrs     x0, nzcv
    str     x0, [sp, #0x100]
    mrs     x0, fpsr
    str     x0, [sp, #0x108]
    mrs     x0, fpcr
    str     x0, [sp, #0x110]
    stp     q0, q1, [sp, #0x120]
    stp     q2, q3, [sp, #0x140]
    stp     q4, q5, [sp, #0x160]
    stp     q6, q7, [sp, #0x180]
    stp     q8, q9, [sp, #0x1A0]
    stp     q10, q11, [sp, #0x1C0]
    stp     q12, q13, [sp, #0x1E0]
    stp     q14, q15, [sp, #0x200]
    stp     q16, q17, [sp, #0x220]
    stp     q18, q19, [sp, #0x240]
    stp     q20, q21, [sp, #0x260]
    stp     q22, q23, [sp, #0x280]
    stp     q24, q25, [sp, #0x2A0]
    stp     q26, q27, [sp, #0x2C0]
    stp     q28, q29, [sp, #0x2E0]
    stp     q30, q31, [sp, #0x300]
    ldr     x0, [sp, #\ptr_off]
    movz    x1, #\site
    bl      crm_c7_clear
    str     w0, [sp, #0x320]
    movz    x0, #((\resume >> 16) & 0xFFFF), lsl #16
    movk    x0, #(\resume & 0xFFFF)
    bl      crm_c7_resume
    str     x0, [sp, #0x328]
    ldr     w1, [sp, #0x320]
    cbnz    w1, 1f
    ldr     x21, [sp, #\ptr_off]
    str     xzr, [x21]
1:
    ldr     x0, [sp, #0x100]
    msr     nzcv, x0
    ldr     x0, [sp, #0x108]
    msr     fpsr, x0
    ldr     x0, [sp, #0x110]
    msr     fpcr, x0
    ldp     q0, q1, [sp, #0x120]
    ldp     q2, q3, [sp, #0x140]
    ldp     q4, q5, [sp, #0x160]
    ldp     q6, q7, [sp, #0x180]
    ldp     q8, q9, [sp, #0x1A0]
    ldp     q10, q11, [sp, #0x1C0]
    ldp     q12, q13, [sp, #0x1E0]
    ldp     q14, q15, [sp, #0x200]
    ldp     q16, q17, [sp, #0x220]
    ldp     q18, q19, [sp, #0x240]
    ldp     q20, q21, [sp, #0x260]
    ldp     q22, q23, [sp, #0x280]
    ldp     q24, q25, [sp, #0x2A0]
    ldp     q26, q27, [sp, #0x2C0]
    ldp     q28, q29, [sp, #0x2E0]
    ldp     q30, q31, [sp, #0x300]
    ldp     x0, x1, [sp, #0x00]
    ldp     x2, x3, [sp, #0x10]
    ldp     x4, x5, [sp, #0x20]
    ldp     x6, x7, [sp, #0x30]
    ldp     x8, x9, [sp, #0x40]
    ldp     x10, x11, [sp, #0x50]
    ldp     x12, x13, [sp, #0x60]
    ldp     x14, x15, [sp, #0x70]
    ldp     x16, x17, [sp, #0x80]
    ldp     x18, x19, [sp, #0x90]
    ldp     x20, x21, [sp, #0xA0]
    ldp     x22, x23, [sp, #0xB0]
    ldp     x24, x25, [sp, #0xC0]
    ldp     x26, x27, [sp, #0xD0]
    ldp     x28, x29, [sp, #0xE0]
    ldr     x30, [sp, #0xF0]
    ldr     x16, [sp, #0x328]
    add     sp, sp, #0x340
    br      x16
    .endm

    C7_ENTRY crm_c7_clear_grenade, 0xA8, 0x31BFE8, 1
    C7_ENTRY crm_c7_clear_rifle, 0xB0, 0x3344A0, 2
