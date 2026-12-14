.section .text.qte,"ax",%progbits
.p2align 2
.macro entry name
    .global crm_\name
    .hidden crm_\name
    .type crm_\name,%function
crm_\name:
.endm

// Each hook replaces a decision in a non-leaf retail event handler.
// LR is the instruction following that decision. Both paths resume native code.
.macro resume site, target
.if (\target) > (\site + 4)
    add x30, x30, #(\target - \site - 4)
.elseif (\target) < (\site + 4)
    sub x30, x30, #(\site + 4 - \target)
.endif
    ret
.endm

// w0 still holds the REAL pad result on entry and on both continuations.
// Each event owns its counter, rate, cap, sounds and completion transition.
.macro step name, bit, site, advance, idle
entry \name
    cbnz w0, .Ladvance\@
    str x8, [sp, #-16]!
    adrp x8, crm_settings_word
    ldr w8, [x8, :lo12:crm_settings_word]
    tbz w8, #\bit, .Lidle\@
    ldr x8, [sp], #16
.Ladvance\@:
    resume \site, \advance
.Lidle\@:
    ldr x8, [sp], #16
    resume \site, \idle
.size crm_\name, .-crm_\name
.endm

// The native count and difficulty comparison have already run. Preserve NZCV,
// the count and the threshold, including thresholds held in w8 or w9.
// Return the validated native grabber in x8, or zero. x8/x9/LR are
// restored by the caller. NZCV belongs to the retail difficulty comparison.
.type crm_native_grabber,%function
crm_native_grabber:
    adrp x8, crm_settings_word
    ldr w8, [x8, :lo12:crm_settings_word]
    tbz w8, #2, .Lno_grabber
    cbz x19, .Lno_grabber
    adrp x8, g_main_base
    ldr x8, [x8, :lo12:g_main_base]
    cbz x8, .Lno_grabber
    movz x9, #0xb398
    movk x9, #0x113, lsl #16
    ldr x8, [x8, x9]
    cbz x8, .Lno_grabber
    ldrb w9, [x8, #0x114]
    eor w9, w9, #4
    cbnz w9, .Lno_grabber
    ldr x9, [x8, #0x478]
    eor x9, x9, x19
    cbnz x9, .Lno_grabber
    ldr x9, [x19, #0x478]
    eor x9, x9, x8
    cbnz x9, .Lno_grabber
    ret
.Lno_grabber:
    mov x8, xzr
    ret
.size crm_native_grabber, .-crm_native_grabber

.macro current_grab automatic, manual
    stp x8, x9, [sp, #-32]!
    str x30, [sp, #16]
    bl crm_native_grabber
    ldr x30, [sp, #16]
    cbz x8, .Lordinary\@
    ldp x8, x9, [sp], #32
    b \automatic
.Lordinary\@:
    ldp x8, x9, [sp], #32
    b \manual
.endm

.macro escape name, site, cond, taken, success_taken
entry \name
.if \success_taken
    current_grab .Ltaken\@, .Lcompare\@
.else
    current_grab .Lnext\@, .Lcompare\@
.endif
.Lcompare\@:
    b.\cond .Ltaken\@
.Lnext\@:
    ret
.Ltaken\@:
    resume \site, \taken
.size crm_\name, .-crm_\name
.endm

.macro select_escape name, site, dst, priority
entry \name
    current_grab .Lselect\@, .Lcompare\@
.Lcompare\@:
    csel \dst, \priority, \dst, hi
    ret
.Lselect\@:
    mov \dst, \priority
    ret
.size crm_\name, .-crm_\name
.endm

#include "qte_events.inc"

// R226 ButtonCount adds trunc(elapsed) to the chase score. Automatic steps run
// every update, so carry the unused fraction into the next update. The retail
// manual reset clears both timers. w8 and s1 are dead at this store.
entry statue_run_reset
    str xzr, [x22]
    adrp x8, crm_settings_word
    ldr w8, [x8, :lo12:crm_settings_word]
    tbz w8, #1, .Lstatue_reset_done
    frintz s1, s0
    fsub s1, s0, s1
    str s1, [x22]
.Lstatue_reset_done:
    ret
.size crm_statue_run_reset, .-crm_statue_run_reset

// Retail checkButton has run (including bookkeeping). Resolve only the current
// registered event. The original dispatcher owns callback arguments and scheduling.
entry reaction_dispatch
    tbnz w0, #0, .Ldispatch
    stp x0, x30, [sp, #-32]!
    mrs x9, nzcv
    stp x9, x18, [sp, #16]
    mov x0, x20
    sub x1, x30, #6, lsl #12
    sub x1, x1, #0xa0c
    bl crm_qte_auto_reaction
    mov w8, w0
    ldp x9, x18, [sp, #16]
    msr nzcv, x9
    ldp x0, x30, [sp], #32
    cbnz w8, .Ldispatch
    resume 0x6a08, 0x68f8
.Ldispatch:
    ret
.size crm_reaction_dispatch, .-crm_reaction_dispatch

// QTE helpers: preserve NZCV via TBZ; disabled route leaves x30 untouched and computes x8 = g_main_base + 0xB25000; enabled route restores x8 and advances x30 by success delta.
.macro QTE_ENTRY name, success_off
    .global \name
    .hidden \name
    .type \name, %function
\name:
    str x8, [sp, #-16]!
    adrp x8, crm_settings_word
    ldr w8, [x8, :lo12:crm_settings_word]
    tbz w8, #1, .Lqte_disabled_\@
    // Enabled: restore x8, advance return PC past hook site.
    ldr x8, [sp], #16
    add x30, x30, #\success_off
    ret
.Lqte_disabled_\@:
    // Disabled: leave x30 untouched; x8 = g_main_base + 0xB25000.
    add sp, sp, #16
    adrp x8, g_main_base
    ldr x8, [x8, :lo12:g_main_base]
    add x8, x8, #0xb25, lsl #12
    ret
    .size \name, . - \name
.endm

QTE_ENTRY crm_scene_dodge_high, 0x32c
QTE_ENTRY crm_scene_dodge_low,  0x94
QTE_ENTRY crm_scene_dodge_pair, 0x48
QTE_ENTRY crm_scene_jump,       0x248

QTE_ENTRY crm_scene_laser_first, 0x50
QTE_ENTRY crm_scene_laser_second, 0x50
QTE_ENTRY crm_scene_laser_final, 0x40
