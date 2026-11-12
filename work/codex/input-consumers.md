# Pad consumers and player-yaw evidence (Codex, 2026-11-05)

All instruction/table addresses below are **NSO flat-image/module-relative** offsets, not PE file offsets. Source: `D:\RE4\game\main_102_flat.bin`, size `0xB2C738`, SHA-256 `c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3`. Static disassembly uses installed rizin 0.9.1. Captured excerpts: `input-consumers-assembly.txt` alongside this report. No game execution, patch deployment, or runtime memory read occurred.

## Primary result

`[object + 0xB4]` is the yaw used by the normal forward movement handler. This is substantially stronger than guessing from a float field: input bits 2 and 3 directly select opposite signed angular updates, scaled by a frame-time value and followed by the angle-normalization helper `0x2A6A90`.

```
0x30D6EC mov  x19,x0
0x30D81C adrp x20,0xB25000
0x30D820 ldr  x20,[x20,#0xDA8]   // static pointer to input structure
0x30D824 ldr  x8,[x20,#0x18]     // current held-key mask
0x30D838 tbnz w8,#0,0x30D84C     // forward held; otherwise clear state
0x30D84C tbz  w8,#2,0x30D87C
0x30D850 adrp x9,0xB27000
0x30D854 ldr  x9,[x9,#0xD80]     // raw GOT value 0xA0A578
0x30D858 ldr  s0,[x9]            // 0.04188790172338486 radians
0x30D85C adrp x9,0xB25000
0x30D860 ldr  x9,[x9,#0xD78]     // raw GOT value 0xB1AE08
0x30D864 ldr  x9,[x9]
0x30D868 ldr  s1,[x9,#0xA4]      // frame-time scale (inference)
0x30D86C fmul s0,s0,s1
0x30D870 ldr  s1,[x19,#0xB4]
0x30D874 fsub s0,s1,s0
0x30D878 str  s0,[x19,#0xB4]
0x30D87C tbnz w8,#3,0x30D8D0
...
0x30D8EC fmul s0,s0,s1
0x30D8F0 ldr  s1,[x19,#0xB4]
0x30D8F4 fadd s0,s1,s0
0x30D8F8 str  s0,[x19,#0xB4]
0x30D8FC bl   0x2A6A90
0x30D900 str  s0,[x19,#0xB4]
```

The left/right physical interpretation still needs a real-controller check; the opposite signs and field role are directly observed in code. The field also participates in related-object rotation at `0x3106D0..0x310714`.

## State dispatch and experiment coverage

At `0x30D430`, `ldrb w8,[x0,#0x115]` (at `0x30D444`) selects an 8-byte function pointer through GOT `0xB27D68`. The raw GOT value is `0xB067C0`. Relevant table entries:

| `object+0x115` | Handler | Observed / inferred role |
|---|---|---|
| 0 | `0x30D540` | stationary state; input tests select the next state |
| 1 | `0x30D6E0` | forward walking, bit 0 required, contains yaw updates above |
| 2 | `0x30D920` | backward handler candidate; separate yaw-write sites |
| 3 | `0x30DA40` | running candidate; separate state/animation handling |
| 17 | `0x310680` | special action; also consumes bits 2/3 to redistribute yaw |

`0x30D6E0` calls `0x315E80` before the steering block and exits if it returns nonzero. It also switches away when bit 6 is set and `0x338230` returns zero (`0x30D828..0x30D830`, branch to `0x30D888`). Therefore, the initial two-instruction reversal experiment should use ordinary forward walking without the run/action button, on clear ground, no aiming or interactions. Lack of effect in running, scripted, or other state-machine states would not refute the yaw identification.

Original bytes independently checked:

| Offset | Original | Meaning | Reversal replacement |
|---|---|---|---|
| `0x30D874` | `20 38 20 1E` | `fsub s0,s1,s0` | `20 28 20 1E` |
| `0x30D8F4` | `20 28 20 1E` | `fadd s0,s1,s0` | `20 38 20 1E` |

These are specifications only. Neither a modified game binary nor IPS was created by this analysis worker.

## Static player-pointer chain and initialization

Raw GOT slot `0xB25D88` contains `0x113B398`. The initializer at `0x310E90` saves its object argument and publishes it into that slot:

```
0x310E9C mov  x19,x0
0x310EA0 bl   0x8E8A0            // base initialization
0x310EA4 adrp x8,0xB27000
0x310EA8 ldr  x8,[x8,#0xDA8]    // raw value 0xB06B68
0x310EB4 add  x8,x8,#0x10
0x310EBC str  x8,[x19]          // vtable assignment
...                           // object fields zeroed
0x310EFC adrp x8,0xB25000
0x310F00 ldr  x8,[x8,#0xD88]
0x310F04 str  x19,[x8]         // publish object to module+0x113B398
```

The same initializer allocates the `+0x548` block consumed by the movement handlers. Nearby code `0x310FC0` allocates the `+0x938`, `+0x950`, `+0x968` components seen in player action handling. Combined with the input consumers, the strong candidate is:

```
P = read_u64(module_base + 0x113B398)
yaw = read_f32(P + 0xB4)
// equivalently follow relocated GOT: P = **(module_base + 0xB25D88)
```

This chain is statically supported but not runtime validated. It must be null-checked and state-gated. It is not yet established whether this is always Leon or the currently controlled character in all game modes.

## Input state layout and producer

Raw GOT values:

| GOT | Raw value | Role |
|---|---|---|
| `0xB25DA8` | `0x124EC38` | final input state, in BSS |
| `0xB25DC0` | `0x124E9C8` | intermediate input structure |
| `0xB27150` | `0x11C79F0` | raw controller buffer |
| `0xB27190` | `0x11C7D60` | published raw-buffer pointer slot |
| `0xB25D78` | `0xB1AE08` | general engine-state pointer slot |
| `0xB25DD0` | `0x11C7D68` | scalar controller/control-mode global; NOT the player-object pointer |

The main pad producer begins at `0x25FB10`. In the state-map loop at `0x260904..0x260958`, mapped keys populate final-input `+0x18`. At `0x260A9C..0x260ACC`, previous/current masks derive edges:

```
old = input[0x10]; input[0x10] = current;
input[0x20] = current & ~old;  // pressed
input[0x28] = old & ~current;  // released
input[0x30] = input[0x38] = 0; // then filled by repeat logic
```

`0x260C08..0x260C28` copies intermediate `+0,+4,+8,+9,+0xB` to the final input when a mode global equals 2. The first two words are quantized analog axes; `0x305308..0x305340` converts input `+0` to float and changes an object's `+0xB4`.

`0xB25DD0` is read as a 32-bit value and compared to 1 repeatedly, including `0x30D5B0..0x30D5B8`, `0x3052F4..0x305300`. Treating it as an object pointer would be an invalid assumption.

## Corrections to handoff details

- `0x25FC78` is `adrp x8,0x11C7000`; `0x25FC7C` is `ldrb w8,[x8,#0xD88]`; the `ldrh w8,[x20]` is at `0x25FC8C`.
- `0x260E60` is inside a separate vibration/output routine beginning `0x260D70`. The main producer restores its frame at `0x260C50..0x260C6C` and tail-branches to that routine at `0x260C70`. `0x260F40` is an input-mask helper, not the main pad producer's epilogue.
- rizin's automatically printed comments such as `[0xDA8:4]=...` describe a misleading bare displacement lookup; they are not the value of `0xB25DA8`. Use explicit bytes at the full computed address.
- The PE wrapper maps flat offset zero to PE RVA `0x1000`; Ghidra procedure addresses must be converted accordingly. Embedded pointer values in the synthetic PE were not relocated automatically by the wrapper.

## Limits / next checks

1. Update 2026-11-05: user reported both forward-steering directions reversed with C1, then both returned to normal after C1 was disabled and the game restarted. These are user-observed hardware results, not direct Codex captures. Deployment and disable/readback hashes were directly verified. The C1 reversal/restoration control is complete; C1 remains disabled.
2. `0x113B398` runtime pointer validity, null transitions, and character identity remain unmeasured.
3. The same `+0xB4` layout exists in several related objects; do not infer object identity from the offset alone.
4. The broad ADRP/load scanner is a candidate finder with a bounded 8-instruction window, not a full def-use analysis; every conclusion above was checked against actual disassembly. Stored candidate inventory: `refs-0xb25d88.json`, `input-refs.json`.
