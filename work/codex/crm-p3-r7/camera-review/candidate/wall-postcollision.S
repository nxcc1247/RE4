// R5 candidate replacement for existing camera_r3_postcollision (hook19CE0).
// Root integrates; no native collision Eye, roll, FOV or private-state writes.
// Original caller SP: solved local Eye +08, Target +14; desired E0 +28,T +40.
// Gate + matching valid pin + resolved orbit helper required. Always seed native
// X history as R3; only the eligible finite path reconstructs view direction.
// Native side-ray nearplane offset may cross E1==Target and reverse a tiny boom.
// Keep solved safe Eye; use the original finite desired ray from that Eye.
// Scratch x8..10,x17,v0..3,NZCV; preserve SP,LR,x18..29,d8..15. Replay original S1.
camera_r3_postcollision:
    mov x17, x30
    bl r7_camera_gate
    cbnz x0, r6_wall_free
    bl r6_vault_gate
    mov x30, x17
    cbz x0, camera_r3_post_done
    cmp x0, x20
    b.ne camera_r3_post_done
    adrp x8, 0xB2C000
    b r6_wall_direction
r6_wall_free:
    mov x30, x17
    cmp x0, x20
    b.ne camera_r3_post_done
    adrp x8, 0xB2C000
    ldr w9, [x8, #0x744]
    cbz w9, wall_r5_sync
    ldr x9, [x8, #0x748]
    cmp x9, x0
    b.ne wall_r5_sync
    ldr x9, [x8, #0x7E8]
    cbz x9, wall_r5_sync
r6_wall_direction:
    ldur q0, [sp, #0x28]
    ldr q1, [sp, #0x40]
    fsub v0.4s, v1.4s, v0.4s
    mov v0.s[3], wzr
    fabs v3.4s, v0.4s
    faddp v3.4s, v3.4s, v3.4s
    faddp v3.4s, v3.4s, v3.4s
    fmov w9, s3
    mov w10, #0x7F800000
    cmp w9, w10
    b.hs wall_r5_sync
    cbz w9, wall_r5_sync
    ldur q2, [sp, #8]
    fadd v0.4s, v0.4s, v2.4s
    stur d0, [sp, #0x14]
    mov s1, v0.s[2]
    str s1, [sp, #0x1C]
wall_r5_sync:
    adrp x8, 0x1132000
    ldr s0, [sp, #8]
    str s0, [x8, #0xA30]
    ldr s0, [sp, #0x14]
    str s0, [x8, #0xA3C]
camera_r3_post_done:
    ldr s1, [sp, #8]
    ret
