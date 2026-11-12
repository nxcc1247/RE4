.section .text.gyro_scope, "ax", %progbits
.global crm_gyro_scope
.hidden crm_gyro_scope
.type crm_gyro_scope, %function
crm_gyro_scope:

/* crm_gyro_scope: injected replacement for main+0x15818 "adrp x24,0x1132000".
 *
 * Entry contract:
 *   x19 = original scope object (shared by both rifles)
 *   x30 = main+0x1581c (call return address; original LR saved by prologue)
 *   x8-x17 and q0-q7 are preserved on exit along with all other GPRs and NZCV/FPSR.
 *
 * Exit contract:
 *   x24 = main + 0x1132000 (the replayed ADRP result), always.
 *   x8-x17, q0-q7, NZCV/FPSR restored to entry state.
 *   x18 (platform reg) untouched; x19 unchanged; x30 unchanged.
 *   Stack: 16-byte aligned, no net change.
 *
 * We use x9-x17 as GPR scratch and q0-q7 as SIMD scratch.
 * No external calls.
 */

  /* Save callee-clobbered GPRs, q0-q7, and NZCV/FPSR. */
  stp     x29, x30, [sp, #-16]!
  mov     x29, sp
  sub     sp, sp, #224           /* 16-aligned frame: 64 GPR + 128 SIMD + 16 NZCV/FPSR + pad */
  stp     x8,  x9,  [sp, #0]
  stp     x10, x11, [sp, #16]
  stp     x12, x13, [sp, #32]
  stp     x14, x15, [sp, #48]
  stp     x16, x17, [sp, #64]
  mrs     x9, nzcv
  str     x9, [sp, #80]
  mrs     x9, fpsr
  str     x9, [sp, #88]
  stp     q0, q1, [sp, #96]
  stp     q2, q3, [sp, #128]
  stp     q4, q5, [sp, #160]
  stp     q6, q7, [sp, #192]

  /* Derive main base: main = x30 - 0x1581c */
  movz    x9, #0x581c
  movk    x9, #0x0001, lsl #16   /* x9 = 0x1581c */
  sub     x10, x30, x9           /* x10 = main */

  /* Always compute the displaced ADRP result for every exit. */
  movz    x11, #0x2000
  movk    x11, #0x0113, lsl #16  /* x11 = 0x1132000 */
  add     x24, x10, x11          /* x24 = main + 0x1132000 */

  /* --- Load and check crm_settings_word (bit0 enabled) --- */
  adrp    x12, crm_settings_word
  add     x12, x12, :lo12:crm_settings_word
  cbz     x12, .Ldone_fail       /* safety */
  ldr     w13, [x12]
  tbz     w13, #0, .Ldone_fail   /* bit0 == 0 -> disabled */

  /* --- Load crm_gyro_state_addr (pointer) --- */
  adrp    x12, crm_gyro_state_addr
  add     x12, x12, :lo12:crm_gyro_state_addr
  cbz     x12, .Ldone_fail
  ldr     x14, [x12]             /* x14 = gyro state pointer */
  cbz     x14, .Ldone_fail

  /* --- Check held bit at main+0x124EC50, bit 4 --- */
  movz    x9, #0xec50
  movk    x9, #0x0124, lsl #16   /* 0x0124ec50 */
  add     x15, x10, x9
  ldrb    w13, [x15]
  tbz     w13, #4, .Ldone_fail

  /* --- Check mode byte 0x10 at main+0x113176c --- */
  movz    x9, #0x176c
  movk    x9, #0x0113, lsl #16   /* 0x0113176c */
  add     x15, x10, x9
  ldrb    w13, [x15]
  cmp     w13, #0x10
  b.ne    .Ldone_fail

  /* --- Check camera live scope pointer [main+0x1131ec8] == x19 --- */
  movz    x9, #0x1ec8
  movk    x9, #0x0113, lsl #16   /* 0x01131ec8 */
  add     x15, x10, x9
  ldr     x16, [x15]
  cmp     x16, x19
  b.ne    .Ldone_fail

  /* --- Check player pointer [main+0x113b398] != 0 --- */
  movz    x9, #0xb398
  movk    x9, #0x0113, lsl #16   /* 0x0113b398 */
  add     x15, x10, x9
  ldr     x16, [x15]
  cbz     x16, .Ldone_fail

  /* --- Validate native player yaw f32 at +0xb4 finite --- */
  ldr     s0, [x16, #0xb4]
  fmov    w9, s0
  ubfx    w9, w9, #23, #8        /* exponent */
  cmp     w9, #0xff
  b.eq    .Ldone_fail            /* Inf or NaN */

  /* --- Load scope native angle +0x118, min +0x124, max +0x130 --- */
  ldr     s1, [x19, #0x118]      /* scope pitch radians */
  ldr     s2, [x19, #0x124]      /* native min */
  ldr     s3, [x19, #0x130]      /* native max */

  /* finite(scope), finite(min), finite(max) */
  fmov    w9, s1
  ubfx    w9, w9, #23, #8
  cmp     w9, #0xff
  b.eq    .Ldone_fail
  fmov    w9, s2
  ubfx    w9, w9, #23, #8
  cmp     w9, #0xff
  b.eq    .Ldone_fail
  fmov    w9, s3
  ubfx    w9, w9, #23, #8
  cmp     w9, #0xff
  b.eq    .Ldone_fail

  /* min <= max */
  fcmp    s2, s3
  b.gt    .Ldone_fail

  /* --- Load gyro yaw/pitch/active/sample --- */
  ldr     s4, [x14, #0x00]       /* yaw */
  ldr     s5, [x14, #0x04]       /* pitch */
  ldr     w13, [x14, #0x14]      /* active */
  ldr     x15, [x14, #0x18]      /* sample id u64 */

  cbz     w13, .Ldone_fail       /* active must be nonzero */
  cbz     x15, .Ldone_fail       /* sample != 0 */

  /* finite(yaw), finite(pitch) and |v| <= 16 */
  fmov    w9, s4
  ubfx    w9, w9, #23, #8
  cmp     w9, #0xff
  b.eq    .Ldone_fail
  fmov    w9, s5
  ubfx    w9, w9, #23, #8
  cmp     w9, #0xff
  b.eq    .Ldone_fail

  /* abs <= 16: use fabs via clearing sign bit in GPR copy */
  fmov    w9, s4
  and     w9, w9, #0x7fffffff
  fmov    s6, w9
  fmov    s7, #16.0
  fcmp    s6, s7
  b.gt    .Ldone_fail
  fmov    w9, s5
  and     w9, w9, #0x7fffffff
  fmov    s6, w9
  fcmp    s6, s7
  b.gt    .Ldone_fail

  /* at least one nonzero delta: yaw != 0 || pitch != 0 */
  fmov    w9, s4
  and     w9, w9, #0x7fffffff
  cbnz    w9, .Lmotion_ok
  fmov    w9, s5
  and     w9, w9, #0x7fffffff
  cbz     w9, .Ldone_fail
.Lmotion_ok:

  /* --- Guard: old scope mode + stale sample during knife draw --- */
  ldrh    w9, [x16, #0x114]
  cmp     w9, #0xb00
  b.eq    .Ldone_fail

  /* --- One-sample-per-sample-id gate using hidden local --- */
  adrp    x12, crm_gyro_scope_last_sample
  add     x12, x12, :lo12:crm_gyro_scope_last_sample
  ldr     x13, [x12]
  cmp     x13, x15
  b.eq    .Ldone_fail            /* already applied this sample id */
  /* commit gate before applying (so double calls see it) */
  str     x15, [x12]

  /* --- Apply yaw delta to native player yaw at +0xb4 --- */
  ldr     s6, [x16, #0xb4]
  fadd    s6, s6, s4
  str     s6, [x16, #0xb4]

  /* --- Apply pitch delta to scope angle +0x118, clamp to [min,max] --- */
  ldr     s6, [x19, #0x118]
  fadd    s6, s6, s5
  /* clamp: if s6 < min -> min; if s6 > max -> max */
  fcmp    s6, s2
  b.ge    1f
  fmov    s6, s2
1:
  fcmp    s6, s3
  b.le    2f
  fmov    s6, s3
2:
  str     s6, [x19, #0x118]

.Ldone_fail:
  /* x24 is already main+0x1132000. Restore state. */
  ldr     x9,  [sp, #88]
  msr     fpsr, x9
  ldr     x9,  [sp, #80]
  msr     nzcv, x9
  ldp     q6, q7, [sp, #192]
  ldp     q4, q5, [sp, #160]
  ldp     q2, q3, [sp, #128]
  ldp     q0, q1, [sp, #96]
  ldp     x16, x17, [sp, #64]
  ldp     x14, x15, [sp, #48]
  ldp     x12, x13, [sp, #32]
  ldp     x10, x11, [sp, #16]
  ldp     x8,  x9,  [sp, #0]
  add     sp, sp, #224
  ldp     x29, x30, [sp], #16
  ret

.size crm_gyro_scope, .-crm_gyro_scope

/* Hidden local (u64) tracking last applied sample id; zero-initialized. */
.section .bss.crm_gyro_scope_last_sample, "aw", %nobits
.align 3
.hidden crm_gyro_scope_last_sample
.local  crm_gyro_scope_last_sample
.type   crm_gyro_scope_last_sample, %object
.size   crm_gyro_scope_last_sample, 8
crm_gyro_scope_last_sample:
  .zero 8
