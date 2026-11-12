# Input conversion, state gates, and candidate CRM hooks

2026-11-05, independent Codex analysis. The target is `D:\RE4\game\main_102_flat.bin`, SHA-256 `c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3`. Addresses are flat/module offsets. IPS records add `0x100`. This worker did not construct or deploy a patch, allocate a cave, or observe a live game.

Reproduction: `capture_movement_gate_evidence.py`. Exact disassembly and constants are in `movement-gate-next.asm.txt` and `movement-gate-next.json`. The installed rizin disassembler supplies instructions; MOD0/dynamic/RELA records supply the import identity independently. Ignore rizin's bare-displacement value comments.

## Result

There are two viable input conversion points, with different tradeoffs:

1. **`0x2605D4`, before analog direction is mapped to buttons.** Read/replace the intermediate two signed axes, then replay `ldp s0,s1,[x19]` (`6006402d`). The game performs its own direction mapping, conflict resolution, pressed/released edges, and repeat timing afterward. It is a good semantic analogue of the PC mod's input transformation, though it is after deadzones and optional axis swapping rather than at the untouched HID words.
2. **`0x260A9C`, after direction mapping and conflict normalization but before edge generation.** Here `x8` is the normalized held mask, `x19` is the intermediate structure, and `x24` is the final input structure. Change the directional low nibble in **both `x8` and `[x24+0x18]`**, then replay `ldr x9,[x24,#0x10]` (`090b40f9`). This avoids dependence on the user's direction mapping. Changing only memory loses the change when history uses `x8`; changing only `x8` leaves held-state consumers inconsistent. Intermediate axes should also agree with any synthetic direction if later analog consumers are to see the same movement.

Both are **candidate hooks, not deployment-ready complete CRM patches**. They run in the shared pad producer and require explicit gameplay gates before directly changing player yaw. Neither gate completeness nor camera synchronization is proven by this static pass. An initial experiment can instead stay inside ordinary movement dispatch/handler code, where gameplay state constrains execution more tightly.

## Axis data, orientation, and range

Raw buffer address is loaded through GOT `0xB27150` (raw value `0x11C79F0`); the current pointer is published through GOT `0xB27190` -> slot `0x11C7D60` at `0x25FC80`.

| Raw buffer offset | Type and observed conversion | Role |
|---|---|---|
| `+4`, `+6` | `s16`, read at `25F804` / `25F8BC`; normalized values stored at `+0xC` / `+0x10` | First stick X/Y; strongly corroborated as left stick by downstream direction masks |
| `+8`, `+0xA` | `s16`, normalized values stored at `+0x14` / `+0x18` | Second stick axes |
| `+0xC`, `+0x10` | `float`, normalized roughly `[-1,1]` after threshold compensation | Left axes available without final four-way quantization |
| `+0x14`, `+0x18` | `float`, same pattern | Right axes |

`0x25F680` is the lower raw-pad routine. It calls `0x2202F0` -> `0x220140` -> `0x220B40`. The standard controller converter at `0x221040` reads the two input axis pairs at `input+0x10/+0x14` and `+0x18/+0x1C`, normalizes using `32767.0f`, applies a deadzone helper `0x2201A0`, and accumulates/clamps signed-16 output words. The `0x25F680` path then applies another threshold: left threshold loaded through `B27178 -> AFC708`, initial signed value `7849`; right threshold `B27180 -> AFC70A`, initial value `8689`. A game-status branch halves the threshold in one mode. No runtime claim is made that these initial thresholds never change.

In the outer pad producer at `0x25FB10`, `0x25FDF4` reads left floats and `0x25FE04` reads right floats, multiplies by `127.1f` (`0x6E97C8`), truncates, and clamps to `[-127,127]`. Intermediate structure is loaded through `B25DC0 -> 124E9C8` into `x19`:

- `+0`, `+4`: signed 32-bit first/second left axes.
- `+8`, `+9`: signed-byte second-stick axes.
- `+0x14`: intermediate button mask.

Normal subsequent filtering sets near-zero values to zero and applies approximately `trunc((value - sign(value)*32)*2/3)`. Thus normal post-filter full-scale left axes are about **`±63`**, not `±127`. A flag can also multiply them by engine time scale at `G+0xA4`. Additional control-layout branches from `0x260170` may swap the source sticks. Prefer the intermediate structure for the player's effective movement stick; use untouched raw floats only after accounting for these layout choices.

`0x2605E8` calls `0x654090`, whose PLT entry targets GOT `0xB24F00`. `.rela.plt` record `0x6B55F8` has symbol index `0x5F`, and dynsym resolves this to **`atan2f`**. Arguments are `s0 = float(intermediate X)`, `s1 = float(intermediate Y)`, so the game calculates **`atan2(X,Y)`**. It also requires `X²+Y² > 900` before emitting stick direction bits.

The code's intermediate direction bits agree with the PC source's `GamePadButton` enum:

| Effective stick | Angle | Intermediate bit |
|---|---:|---:|
| X=0, Y positive | 0 | `0x80000`, Up |
| X positive, Y=0 | +pi/2 | `0x20000`, Right |
| X negative, Y=0 | -pi/2 | `0x10000`, Left |
| X=0, Y negative | ±pi | `0x40000`, Down |

This establishes code orientation, not a new physical-controller observation. Reference source: [PC enum](https://github.com/nipkownix/re4_tweaks/blob/master/dllmain/GameFlags.h). The CRM fork version was saved as `pc-GameFlags-reference.h`; it is a reference, not a Switch symbol definition.

## Held input and history

`x24` loads through GOT `B25DA8 -> 124EC38`. At `0x260904..0x260968`, a mapping tree maps intermediate buttons to all 64 final held bits in `x24+0x18`. This is configuration-driven, not simply a fixed bit shift. `0x26096C..0x260A98` handles alternate direction groups and removes contradictory pairs. Then:

```text
260A9C old = input[0x10]
260AA0 input[0x10] = normalized_current
260AC4 pressed  = normalized_current & ~old
260AC8 released = old & ~normalized_current
260ACC store pressed/released at +0x20/+0x28
260AD0..260BDC compute repeats at +0x30/+0x38
```

At `0x260C08..0x260C28`, the intermediate axes and trigger bytes copy to final-input `+0/+4/+8/+9/+0xA/+0xB` if the global at `B27160 -> AFF39C` equals 2. This global is distinct from the gameplay control-mode integer at `B25DD0 -> 11C7D68`; do not conflate them.

## State gates with direct Switch evidence

Use `G = **(module_base + 0xB25D78)` (`B25D78` relocates to pointer slot `B1AE08`) and the independently tested player chain when available.

- **Main state:** `0x31166C` loads `P+0x114` and uses table loaded through `B27DB8 -> B06788`; table entry 0 is `0x30D430`. That function dispatches `P+0x115` through `B27D68 -> B067C0`. A conservative first-version allowlist is `P+0x114 == 0` and `P+0x115 in {0,1,2,3}` (stand/forward/back/run). This excludes the other movement-table actions rather than guessing which ones are safe.
- **Nested state:** `P+0x116` is an initialization/phase field. `P+0x117` is used by deeper handlers; ordinary standing/walking reads individual bits from it. **Do not require `P+0x117 == 0` as a universal “not aiming” test.**
- **Script/event candidate:** `0x337140` reads the player global and derives a status word from the two dispatch state bytes. `0x3371A8..0x3371B4` maps `P+0x544` bit 1 to output bit 17. This agrees structurally with the PC CRM check of its player status bit 1. Treat rejecting `P+0x544 & 2` as strongly supported, with event semantics transferred from PC and still requiring Switch scenario testing.
- **Key lock:** `0x260BEC` reads `G+0x1A8`; bit 31 branches into `0x260C74`, which AND-filters held, pressed, released, and repeat masks by the mask at module `0x11C7D90`. Reject this bit before any direct-yaw write, even if the filtering would later clear synthetic input.
- **Player-stop candidate:** `G+0x1A8` bit 28 also changes player-check status flags at `0x260C34..0x260C4C`. It matches PC's `SPF_PL`; rejecting both bit 31 and bit 28 (`0x90000000`) is a conservative proposal.
- **Aim/button transition:** final bit 4 is tested before the weapon/action branch in `0x315FE4..0x316078`. Reject it for the initial free-movement prototype, as well as non-allowlisted movement states. Physical button mapping and all alternate weapon modes still need checking.

## Menu/global status inference and its limit

`G+0x5090` behaves like the PC status array: bit 16 controls pad-sensitivity thresholds at `0x25FB60/0x25FC60`, agreeing with `STA_PAD_SENSITIVE`; player stop clears `0x60004000` there, agreeing with the two player-check flags and player-action flag. PC uses `Global.flags_STATUS_0_501C`; the Switch candidate begins at `G+0x5090`. This is evidence for a ported flag layout, not proof of every flag name.

Transferring the existing PC CRM exclusion list gives candidate masks:

| Word | Candidate exclusion mask | Coverage inferred from PC names |
|---|---:|---|
| `G+0x5090` | `0x14149060` | movies/death demo/subscreen/event/look-through/scope/gondola |
| `G+0x5094` | `0x1064A002` | suspend/swim/boat/ladder/caught/held/item acquisition |
| `G+0x5098` | `0x40008000` | enemy-controlled action/title |
| `G+0x509C` | `0x00000800` | typewriter |

These masks are suitable for **candidate gate validation**, not an assertion of full menu safety. The PC's independent `OptionOpenFlag()` has not been located in this pass. Loading and transition lifetimes, side modes, and frame ordering remain unknown. A shared-pad hook must not be described as universally safe until menu/options/aim/scene tests prove the exclusion behavior.

### Direct subscreen entry/exit evidence from the final bounded pass

The word-0 bit-18 subscreen candidate is now more than a transferred name. A matching entry/exit pair exists in the Switch binary:

- `0x4AE8A0` starts a state machine. `4AE8D0` establishes `x19 = *(base+B25D78)` (the `G` pointer slot); `4AE8EC` sets `x26 = 0x5090`.
- `4AEABC` loads `G = [x19]`. `4AEAC8..4AEAD4` loads `G+5090`, clears bit 8, **sets bit 18 (`0x40000`)**, and stores the word. `4AEAD8..4AEAE4` also clears `G+1A8` bit 27 and sets bit 8. The path then saves the player transform (`P+18`) and copies the camera structure (`G+A8`) into its own storage at `4AEB18..4AEB28`.
- `4AE56C..4AE578` and `4AF610..4AF61C` **clear `G+5090` bit 18**. This symmetry and saved world state strongly corroborate the PC `STA_SUB_SCRN` interpretation. The instruction-level fact is the exact status write; specific inventory/map/options screen labels remain inference.
- A caller/setup path at `4AE710..4AE728` saves the old `G+1A8` into UI state `+58` and writes `0xFFFFFFFF` to `G+1A8`. `4AE83C..4AE858` repeats this in a related entry function; both clear bit 6 afterward. These ordinary paths therefore **do activate the proposed bit-31/bit-28 stop gate**. The flags are restored on exit (`4AE790..4AE798`). A setup branch based on argument bit 0 instead calls `4A1B60`, so this observation is not proof that every entry variant has those stop bits set.

Consequently, the narrow gate proposed by the parent (state bytes, stop bits 31/28, player event bit, and camera state) is supported for these ordinary subscreen setup paths, but cannot yet be called complete. Adding `G+5090 & 0x40000` covers a directly observed subscreen lifetime flag and is a sensible conservative guard. The broader PC-derived status masks above should still be labeled candidates. The independent options-open flag was not found; the bounded search covered encoded bit-18 set/clear instructions, nearby `0x5090` accesses, and the `4AE5D0/4AE7E0/4AE8A0` entry family. It did not exhaustively identify all options/pause implementations or their frame ordering.

## Register/relocation constraints

The two suggested overwritten loads are non-PC-relative, so replaying the exact instruction is simple. A hook still needs a separately allocated code cave and conflict check; neither was assigned here.

At `0x260A9C`, the later straight-line code overwrites `x9`, `x10`, then loop working registers. The long-lived values visibly used after this point include `x19` (intermediate structure), `x24` (final structure), SP/frame/LR, and the intentionally modified `x8`. Do not interpret this bounded look-ahead as permission to freely clobber all other registers. Save every scratch register touched by the shim, preserve stack alignment, and save LR across math calls. Preserve the callee-saved integer/FP state according to the containing function. Avoid x18. The first subsequent flag consumer is a new `tst` at `0x260AD0`; NZCV from the previous conflict checks is not needed on the immediate resumed path.

At `0x2605D4`, replaying `ldp s0,s1,[x19]` supplies the exact bits consumed by the following `scvtf`. The original game's later `atan2f` call naturally overwrites caller-saved registers, but `x19` and the containing routine's persistent state must remain valid. For a first shim, preserve all touched registers rather than depending on inferred ABI freedom.

## Concrete next validation

1. Complete the independent global-player equality diagnostic before using the global chain for writes.
2. With the parent camera findings, implement a gated probe that only converts an ordinary standing/walking stick vector into forward input. Whitelist state 0..3 and decline key/player stops, event bit, final aim bit, and candidate UI flags. Account for `x8` and memory consistency or prefer the pre-map intermediate-axis route.
3. Test no-input, four cardinal and four diagonal directions, release, aiming, pause/inventory/options, scripted interactions, and reload. The desired observation is ordinary movement changing while every excluded context retains its baseline behavior. Camera-relative correctness is a separate required observation.

This pass answers the static axis lineage, angle function, mapping timing, and two hook sites. Exact menu/option gating and runtime lifetime/synchronization remain unresolved.
