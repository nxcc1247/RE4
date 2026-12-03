.section .text.crm_vehicle_controls,"ax",%progbits
.p2align 2

// Native setRide (2d2960), setRidePL (2d794c) and objTrolley_R0_Set
// (2e6984) set the same passenger bit. The vehicle still owns the world
// transform and its collision. Only the control gates see the filtered copy.
// Called both from C and from the leaf bridges below. Clobbers w0 and NZCV.
.global crm_combat_platform_room
.hidden crm_combat_platform_room
.type crm_combat_platform_room,%function
crm_combat_platform_room:
    cmp w0, #0x10f         // Leon's gondola
    b.eq 1f
    cmp w0, #0x21b         // minecart
    b.eq 1f
    cmp w0, #0x30f         // Ashley's bulldozer, first leg
    b.eq 1f
    cmp w0, #0x334         // second leg
    b.eq 1f
    cmp w0, #0x508         // village gondola in Separate Ways
    b.eq 1f
    cmp w0, #0x513         // battleship gondolas (cObjGon::SatMove)
1:  cset w0, eq
    ret
.size crm_combat_platform_room, .-crm_combat_platform_room

// Reproduce the existing status load. These original leaf sites immediately
// test their masks. Preserve the incoming LR and all other registers, and keep
// the second status word on the two 64-bit loads.
.macro passenger_status name, flags, ptr, next, load:vararg
.global \name
.hidden \name
.type \name,%function
\name:
    \load
    tbz \flags, #5, 1f
    stp x0, x30, [sp, #-16]!
    ldurh w0, [\ptr, #-0x70]        // game+5020 relative to game+5090
    bl crm_combat_platform_room
    cbz w0, 2f
    bic \flags, \flags, #0x20
2:  ldp x0, x30, [sp], #16
1:  b __module_start - (0x23b8000 - \next)
.size \name, .-\name
.endm

passenger_status crm_ride_walk, x3, x2, 0x1b2868, ldr x3, [x2]
passenger_status crm_ride_aim, x9, x8, (0x1cc0000+0x341a88), ldr x9, [x8]
passenger_status crm_ride_camera, w9, x8, 0x25982c, ldp w9, w10, [x8]
passenger_status crm_ride_lower, w2, x8, 0x34aee8, ldp w2, w3, [x8]
passenger_status crm_ride_knife, w9, x8, 0x612288, ldp w9, w10, [x8]
passenger_status crm_ride_interaction, w10, x8, 0x5e2738, ldp w10, w11, [x8]
