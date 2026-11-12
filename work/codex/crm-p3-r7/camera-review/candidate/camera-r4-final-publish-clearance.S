// Replace main12040 BL138B0. Accepted CRM gets native immediate publication,
// then preserves its view direction across the native head-clearance Eye shift.
// ORIGINAL Eye result is never modified; original18990/10940/body rule survive.
// Input x0=filter1131F50, x1=post13770 point. No new persistent state.
camera_r4_final_publish:
    stp x0, x1, [sp, #-0x40]!
    str x30, [sp, #0x10]
    bl r7_camera_gate
    cbnz x0, r6_final_free
    bl r6_vault_gate
    cbz x0, camera_r4_publish_original
    b r6_final_verified
r6_final_free:
    adrp x8, 0xB2C000
    ldr w9, [x8, #0x744]
    cbz w9, camera_r4_publish_original
    ldr x9, [x8, #0x748]
    cmp x9, x0
    b.ne camera_r4_publish_original
    ldr x8, [x8, #0x7E8]
    cbz x8, camera_r4_publish_original
r6_final_verified:
    ldp x0, x1, [sp]
    ldr w8, [x0, #0xF8]
    orr w8, w8, #1
    str w8, [x0, #0xF8]
    // The fourth lane is ignored on store, preserving roll/FOV bit-for-bit.
    ldr q0, [x1]
    str q0, [sp, #0x20]
    bl 0x138B0
    ldr x8, [sp]
    ldrb w9, [x8, #0x12C]
    cbz w9, camera_r4_publish_done
    ldr q0, [x8, #0x100]
    ldr q1, [sp, #0x20]
    fsub v0.4s, v0.4s, v1.4s
    add x9, x8, #0x10C
    ldr q1, [x9]
    fadd v0.4s, v1.4s, v0.4s
    str d0, [x9]
    umov w10, v0.s[2]
    str w10, [x8, #0x114]
    // Preserve the native history-valid flag, but make its saved point agree
    // with the actual published Eye/Target so a later fallback cannot replay
    // a different pre-clearance look direction.
    ldp q0, q1, [x8, #0x100]
    stp q0, q1, [x8, #0x130]
camera_r4_publish_done:
    bl camera_r5_publish_observe
    ldr x30, [sp, #0x10]
    add sp, sp, #0x40
    ret
camera_r4_publish_original:
    ldp x0, x1, [sp]
    bl 0x138B0
    b camera_r4_publish_done
