.section .text.pickup_hooks,"ax",%progbits
.p2align 2

.macro entry name
    .global \name
    .hidden \name
    .type \name, %function
\name:
.endm

.macro begin name, page, low
entry \name
    sub x1, x30, #\low
    sub x1, x1, #\page, lsl #12
    b crm_pickup_begin
.size \name, .-\name
.endm

begin crm_pickup_begin_model, 0x4a0, 0x4b8
begin crm_pickup_begin_unloaded, 0x4a0, 0xee4

entry crm_pickup_remember_item
    mov x1, x19
    mov w2, w3
    b crm_pickup_remember
.size crm_pickup_remember_item, .-crm_pickup_remember_item

entry crm_pickup_close_model
    mov x1, x19
    mov w2, w22
    sub x3, x30, #0xba4
    sub x3, x3, #0x4a0, lsl #12
    b crm_pickup_finish_model
.size crm_pickup_close_model, .-crm_pickup_close_model

entry crm_pickup_success_unloaded
    str x30, [sp, #-16]!
    mov x0, x19
    sub x1, x30, #0x498
    sub x1, x1, #0x4a1, lsl #12
    bl crm_pickup_finish_unloaded
    mov w21, #1
    ldr x30, [sp], #16
    ret
.size crm_pickup_success_unloaded, .-crm_pickup_success_unloaded
