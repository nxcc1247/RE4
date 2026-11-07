// Module header. rtld finds MOD0 through the word at offset 4 and uses it to locate the
// dynamic table, clear .bss and place its per-module bookkeeping (module object).
//
// Fixed interface for main (main finds this module at main + 0x23B8000):
//   +0x00  b crm_entry          both main tails branch here; the return address tells them apart:
//                               camera hook (native frame at sp, x30 = main+19CE4) or one of
//                               main's hooked memcpy calls: the CAMERA copy into G (main+FE20,
//                               main+1209C) or the pad state copy at each frame's start (main+25FB70)
//   +0x30  0x000C3000           magic; in the UDF range, so never real code in another module
//   +0x34  interface version (2: two entries)
    .section .text.crt0, "ax", %progbits
    .global __module_start
    .hidden __module_start
    .hidden __bss_start, __bss_end, __eh_frame_hdr_start, __eh_frame_hdr_end, __module_object, _DYNAMIC
__module_start:
    b       crm_entry
    .word   __mod0 - __module_start
    .p2align 2
__mod0:
    .ascii  "MOD0"
    .word   _DYNAMIC - __mod0
    .word   __bss_start - __mod0
    .word   __bss_end - __mod0
    .word   __eh_frame_hdr_start - __mod0
    .word   __eh_frame_hdr_end - __mod0
    .word   __module_object - __mod0
    .balign 16
crm_magic:
    .word   0x000C3000
    .word   2

// Main's two tails enter here; main is page aligned, so the low 12 bits of the return address
// say which: 0xCE4 = the camera hook (main+19CE4), anything else a display copy.
    .text
    .global crm_entry
    .hidden crm_entry
crm_entry:
    and     x17, x30, #0xfff
    cmp     x17, #0xce4
    b.eq    crm_hook_wall
    b       crm_hook_display

// Display copy. Replaces main's "bl memcpy(G+0xA8, CAMERA, 0xF8)" after the camera update
// (main+FE20, and main+1209C): do that copy, then let the module put its own picture into the
// copied view matrix only. G's Eye/Target (+0x14C/+0x158), which the game and P4R1 read back,
// stay native.
    .global crm_hook_display
    .hidden crm_hook_display
crm_hook_display:
    stp     x29, x30, [sp, #-0x30]!
    stp     x19, x20, [sp, #0x10]
    str     x21, [sp, #0x20]
    mov     x19, x0
    mov     x20, x1
    mov     x21, x2
    bl      memcpy
    mov     x0, x19
    mov     x1, x20
    mov     x2, x21
    ldr     x3, [sp, #8]                // return address: which copy site
    bl      crm_display_hook
    mov     x0, x19                     // memcpy's result
    ldr     x21, [sp, #0x20]
    ldp     x19, x20, [sp, #0x10]
    ldp     x29, x30, [sp], #0x30
    ret

// Camera hook. Entered by br from main's hook exit with the native camera frame at sp,
// x20 = camera owner, x30 = main+19CE4. crm_camera_hook returns 1 when it handled the frame
// (go straight back to native), 0 to continue as the old main tail did: into the P4R2 wall
// slide in subsdk0, or back to native.
    .text
    .global crm_hook_wall
    .hidden crm_hook_wall
crm_hook_wall:
    stp     x29, x30, [sp, #-0x10]!
    add     x0, sp, #0x10               // native camera frame
    mov     x1, x20                     // camera owner
    sub     x2, x30, #0x19, lsl #12
    sub     x2, x2, #0xce4              // main base
    bl      crm_camera_hook
    ldp     x29, x30, [sp], #0x10
    cbnz    w0, 1f
    sub     x16, x30, #0x19, lsl #12
    sub     x16, x16, #0xce4            // main base
    add     x16, x16, #0xb2c, lsl #12
    ldr     x16, [x16, #0x7a8]          // P4R1's subsdk0 cave pointer (subsdk0 + 0x3418CC)
    cbz     x16, 1f
    add     x16, x16, #0x688            // r5_wall at subsdk0 + 0x341F54
    br      x16
1:  ldr     s1, [sp, #8]
    ret
