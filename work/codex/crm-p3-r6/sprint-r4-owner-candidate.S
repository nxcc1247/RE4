// R4 pure-GPR sprint latch, no private code/module assumptions.
// x0=qualified free-movement P or0; x1=&processed radial-deadzoned s32 Lx/Ly;
// x2=final input; x3=current held; x4=&owner(main+B2C768);
// x5=original middle input for previous/current raw buttons at+10/+14;
// w6=allow NEW L3 starts(1 normal/active reload,0 exact owned recovery bridge).
// Return x0=new held; clobber x0,x7..x11,NZCV only; no FP/stack.
// Owner means last valid free-movement P, not active RUN. Center clears RUN
// while retaining owner for the exact unheld ready0 completion bridge.
// Invalid/aim/menu/player-invalid clears owner. New P cannot inherit old RUN.
// Builder supplies sprint_r4_deadzone_squared=0 for root's processed analog.
sprint_r4_update:
    mov x7, x0
    and x0, x3, #0xffffffffffffffbf
    cbz x7, sprint_r4_invalid
    ldr x8, [x4]
    str x7, [x4]
    ldp w9, w10, [x1]
    mul w9, w9, w9
    madd w9, w10, w10, w9
    cmp w9, #sprint_r4_deadzone_squared
    b.le sprint_r4_done
    cbz w6, sprint_r4_keep
    ldp w9, w10, [x5, #0x10]
    bic w10, w10, w9
    tbnz w10, #15, sprint_r4_on
sprint_r4_keep:
    cmp x8, x7
    b.ne sprint_r4_done
    ldr x9, [x2, #0x10]
    tbz x9, #6, sprint_r4_done
sprint_r4_on:
    orr x0, x0, #0x40
sprint_r4_done:
    ret
sprint_r4_invalid:
    str xzr, [x4]
    ret
