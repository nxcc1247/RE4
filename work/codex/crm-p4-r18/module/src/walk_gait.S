.section .text.walk_gait,"ax",%progbits
.p2align 2
.global crm_walk_root_hook
.hidden crm_walk_root_hook
.type crm_walk_root_hook,%function
crm_walk_root_hook:
    mov x4, x19
    sub x3, x30, #0xdb0
    sub x3, x3, #0x2b7, lsl #12
    b crm_walk_root
.size crm_walk_root_hook,.-crm_walk_root_hook
