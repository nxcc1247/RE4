// Main input continuation relocated into SDK RX padding.
sdk_input:
// x22 is AAPCS-preserved by aim_produce and preserved by crm_gate.
MAIN x22, 0xB2C740, x25
ldr x16, [x22, #0x68]
cbz x16, sdk_no_aim
mov w0, #0
mov x1, x25
blr x16
cbz x0, sdk_no_aim
and x28, x28, #0xfffffffffffffff0
str x28, [x24, #0x18]
sdk_no_aim:
add x16, x25, #main_gate_hi, lsl #12
add x16, x16, #main_gate_lo
blr x16
mov x20, x0
mov x21, x1
// Split B/KEY_RUN before native pressed/released/repeat computation.
and x28, x28, #0xffffffffffffffbf
cbz x20, sprint_r3_done
ldp w8, w9, [x19]
mul w8, w8, w8
madd w8, w9, w9, w8
cmp w8, #900
b.le sprint_r3_done
ldp w8, w9, [x19, #0x10]
bic w9, w9, w8
tbnz w9, #15, sprint_r3_on
ldr x8, [x24, #0x10]
tbnz x8, #18, sprint_r3_done
tbz x8, #6, sprint_r3_done
sprint_r3_on:
orr x28, x28, #0x40
sprint_r3_done:
str x28, [x24, #0x18]
// Independent camera valid words must clear even when the P2 lock is busy.
cbnz x20, input_try_lock
str wzr, [x22, #0xC4]
str wzr, [x22, #0xEC]
input_try_lock:
ldaxr w9, [x22]
cbnz w9, input_busy
mov w10, #1
stxr w9, w10, [x22]
cbnz w9, input_restore
cbz x20, input_invalidate
ldr w9, [x22, #0x1c]
add w9, w9, #1
str w9, [x22, #0x1c]
ldr w9, [x22, #4]
cbz w9, input_unlock
ldr x9, [x22, #8]
cmp x9, x20
b.ne input_invalidate
ldp w9, w10, [x19]
scvtf s0, w9
scvtf s1, w10
fmul s2, s0, s0
fmadd s2, s1, s1, s2
ldr s3, input_mag2
fcmp s2, s3
b.le input_unlock
MAIN x16, 0x654090, x25
blr x16
fmov w23, s0
ldr w9, [x21, #0x14C]
ldr w10, [x21, #0x154]
ldr w11, [x21, #0x158]
ldr w12, [x21, #0x160]
ldr w13, [x21, #0x14C]
cmp w9, w13
b.ne input_unlock
ldr w13, [x21, #0x154]
cmp w10, w13
b.ne input_unlock
ldr w13, [x21, #0x158]
cmp w11, w13
b.ne input_unlock
ldr w13, [x21, #0x160]
cmp w12, w13
b.ne input_unlock
fmov s2, w9
fmov s3, w10
fmov s0, w11
fmov s1, w12
fsub s0, s0, s2
fsub s1, s1, s3
fabs s2, s0
fabs s3, s1
fadd s2, s2, s3
mov w9, #0x7F800000
fmov s3, w9
fcmp s2, s3
b.hs input_invalidate
mov w9, #0x35800000
fmov s3, w9
fcmp s2, s3
b.lo input_invalidate
MAIN x16, 0x654090, x25
blr x16
fmov s1, w23
fsub s0, s0, s1
add x16, x25, #main_wrap_hi, lsl #12
add x16, x16, #main_wrap_lo
blr x16
ldr s3, [x20, #0xb4]
fmov s1, #16.0
fabs s4, s3
fcmp s4, s1
b.hi input_invalidate
fsub s0, s0, s3
add x16, x25, #main_wrap_hi, lsl #12
add x16, x16, #main_wrap_lo
blr x16
fmov s1, #0.25
fmul s4, s0, s1
ldr s5, [x21, #0xa4]
fmov w9, s5
ubfx w9, w9, #23, #8
cmp w9, #255
b.eq input_invalidate
fmov s1, #3.0
fmin s5, s5, s1
fmov s1, wzr
fmax s5, s5, s1
ldr s1, input_turn_rate
fmul s5, s5, s1
fneg s6, s5
fmin s4, s4, s5
fmax s4, s4, s6
fsub s5, s0, s4
fabs s5, s5
ldr s1, input_forward_limit
fcmp s5, s1
cset w23, lo
fadd s0, s3, s4
add x16, x25, #main_wrap_hi, lsl #12
add x16, x16, #main_wrap_lo
blr x16
str s0, [x20, #0xb4]
mov x8, x28
and x8, x8, #0xfffffffffffffff0
orr x8, x8, x23
mov x28, x8
str x8, [x24, #0x18]
mov w9, #63
cmp w23, #0
csel w9, w9, wzr, ne
stp wzr, w9, [x19]
b input_unlock
input_invalidate:
str wzr, [x22, #4]
// Reset private camera state even if aim/menu does not call the chase camera.
// x22 already addresses main+B2C740; both stores remain in audited RW tail.
str wzr, [x22, #0xC4]
str wzr, [x22, #0xEC]
input_unlock:
stlr wzr, [x22]
b input_restore
input_busy:
clrex
input_restore:
msr fpcr, x26
msr fpsr, x27
mov x8, x28
ldr x9, [x24, #0x10]
MAIN x16, 0x260aa0, x25
br x16
input_mag2: .word 0x44610000
input_turn_rate: .word 0x3e4ccccd
input_forward_limit: .word 0x3f9c28f6
