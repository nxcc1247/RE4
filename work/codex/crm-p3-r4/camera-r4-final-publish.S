// Replace main12040 BL138B0 (1C060094). x0=final filter object1131F50,
// x1=CamCtrl+280 post13770 point. B25E70 RELATIVE addend proves filter identity.
// Retain original138B0; request its native immediate-copy path for active CRM
// Chase only, avoiding a second world-point filter after native collision.
// Inputs preserved across crm_gate; x17 is ordinary scratch, never a saved LR.
// No new state. Requires verified private pin owner and cached RTLD orbit entry.
camera_r4_final_publish:
    stp x0, x1, [sp, #-0x20]!
    str x30, [sp, #0x10]
    bl crm_gate
    cbz x0, camera_r4_publish_original
    adrp x8, 0xB2C000
    ldr w9, [x8, #0x744]
    cbz w9, camera_r4_publish_original
    ldr x9, [x8, #0x748]
    cmp x9, x0
    b.ne camera_r4_publish_original
    ldr x8, [x8, #0x7E8]
    cbz x8, camera_r4_publish_original
    ldr x0, [sp]
    ldr w8, [x0, #0xF8]
    orr w8, w8, #1
    str w8, [x0, #0xF8]
camera_r4_publish_original:
    ldp x0, x1, [sp]
    ldr x30, [sp, #0x10]
    add sp, sp, #0x20
    b 0x138B0
