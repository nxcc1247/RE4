# Switch 1.0.2 camera world direction and chase camera path

2026-11-05, Codex camera analysis worker. No hardware reads, gameplay capture, new IPS construction, or deployment occurred in this investigation. All addresses are **flat/module-relative**. Source SHA256 is `c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3`.

## Main result

The current rendered camera's world position/target are strongly identified by the game's own publication, view-matrix construction, and vector operations:

```c
G = *(uint64_t *)(main_base + 0xB1AE08);
Camera = G + 0xA8;
Campos = (float *)(G + 0x14C);  // X,Y,Z at 14C,150,154
Target = (float *)(G + 0x158);  // X,Y,Z at 158,15C,160
worldYaw = atan2f(Target[0] - Campos[0], Target[2] - Campos[2]);
```

`G` is reached through relocated GOT `B25D78` then one further load. `B25D78` RELATIVE relocation `69E5E8` has addend `B1AE08`. The formula's `atan2f(deltaX,deltaZ)` ordering agrees with existing object-direction helper `4E0CB0`, which computes target-minus-origin X and Z, calls `654090`, normalizes, and subtracts object yaw. The `654090` PLT stub is **symbol-proven atan2f**, not merely guessed math: it uses GOT `B24F00`; JUMP_SLOT relocation `6B55F8` references dynamic symbol 95 named `atan2f`.

These are static results. Runtime freshness, current-scene validity, and camera-to-player shoulder offset remain to be measured. Null-check G and gate on normal gameplay/chase camera before consuming the data.

## Direct producer and render evidence

- `FDB0` loads G and the static camera controller, calls `10470` and `11E50`.
- `FE10..FE20` passes destination `G+A8`, source `CamCtrl+88`, length `F8` to `653C90` (copy operation; layout is corroborated separately). An extra camera can replace that source at `FE2C..FE3C`.
- `FF14..FF24` computes distance between `G+14C` and `G+158` via `28B670`; that function subtracts all three coordinates, squares, adds, and square-roots. Result is stored at `G+19C`.
- `FF28..FF3C` calls `279F70` with `x0=G+D8` (view matrix output), `x1=G+14C` (eye), `x2=G+16C` (up), `x3=G+158` (target). `279F70` starts by forming normalized eye-minus-target, forms cross products, and writes a 3x4 view matrix with negative dot-product translation terms.
- The same layout is used at `4DD9B4..4DDA30` and `4E3650..4E368C`; it is not an inference from a single incidental caller.
- `19E30` forms camera `+D0` from `camera+A4 - camera+B0` via the confirmed vector-subtraction helper `28BA50`. Thus the field commonly called `Look_D0` points **backward** (`Campos-Target`). Do not use `atan2f(G+178.x,G+178.z)` as forward yaw without negating it. Reading positions avoids this ambiguity.

## Chase camera/controller identity and state

```c
CamCtrl = (uint8_t *)(main_base + 0x1131718); // static object, NOT a pointer slot
cameraMode = CamCtrl[0x54];
QFPS = CamCtrl + 0x2A8;
relativeCameraYaw = *(float *)(QFPS + 0x274); // CamCtrl+0x51C
```

GOT `B25E30` RELATIVE relocation `69E810` has addend `1131718`. Code such as `13A60..13A70` loads the GOT value, then directly reads byte `+54`: there is **no second pointer dereference**. `13A70` explicitly compares the byte with `0xA`.

`11E50` is a strong match for `CameraControl::Move`. It reads controller state `+54`, subtracts 1, and indexes signed jump offsets at `6EA5F4` (`11F10..11F2C`). Table entry for state `0xA` resolves to `1220C`. That case calls `19B20(CamCtrl+2A8)` and copies the result's CAMERA_POINT into controller `+58`. State `0x11` uses a separate polymorphic processor path at `11F30`, consistent with the known aim-camera state; its full identity is not independently established by runtime observation here.

`19B20` is a strong match for `CameraQuasiFPS::move`, including its embedded right-stick conversion. `12000..12078` applies interpolation/smoothing and copies the resulting CAMERA_POINT to controller Camera `+88` before recomputing its camera basis. `FDB0` then publishes that camera to G.

## Right-stick horizontal offset is now identifiable

In `19BF0..19CC0`:

1. Control mode comes from GOT `B25DD0` (the scalar already corrected in COLLAB).
2. Input structure comes from GOT `B25DA8` (base `124EC38`). Mode 1 selects signed bytes `input+C0`/`input+C1`; other modes select `input+8`/`input+9`.
3. `19C20` sign-loads the first byte. It is converted to float at `19C48`, divided by `59.0` (`6E8A24`) at `19C88`, multiplied by `-1.0471975803` (`6E8A28`) at `19C94`, and stored to QFPS `+274` at `19C9C`.
4. If both input bytes are zero, QFPS `+270` and `+274` decay by `0.8999999762` (`19CA4..19CC0`). Therefore writing this field earlier in the frame can be overwritten by this producer.
5. `18520` consumes the offset at `18920`. Nonzero `QFPS+274` is passed to `279DA0` with `w1='y'`, then applied to three local camera-offset vectors (`1893C..1896C`). This explicitly ties the field to Y-axis orbit rotation. QFPS `+270` is the separate clamped vertical/depression blend, **not yaw**.

Switch's divisor is **59.0**, unlike 42.3 in the PC CRM reference. Do not transplant the PC coefficient or layout offsets directly. The PC source also uses a 0.175-radian shoulder offset, but that value has not been measured for this Switch setup.

`17F40(QFPS, outMatrix)` constructs the camera base matrix from the player's matrix `QFPS+1E0`, with state-dependent overrides and floor-normal adjustment. `19B40..19B48` supplies the resulting matrix at its stack `+58`, and `19D60..19D84` transforms local Campos/Target through it. This is the relevant future intervention point for a detached camera: changing the player's B4 alone will also change its chase base. Merely overwriting the global rendered camera snapshot is insufficient because the producer will rebuild it.

## Bounded follow-up diagnostic option

If a separate no-cave camera-path hardware test is useful after C2, the ordinary chase camera horizontal coefficient can be sign-reversed in place at **flat `19C94`**. Original instruction bytes are `00 08 21 1E` (`fmul s0,s0,s1`). Replacing the operation with the corresponding `fnmul` would invert the horizontal right-stick camera offset while retaining the existing input selection and zero-input decay. A builder must independently encode/disassemble the replacement and apply **IPS offset = flat+100**, i.e. `19D94`. This worker has not encoded, built, or deployed that patch. It validates the chase-camera input path, not the global position/target snapshot by itself.

## Existing gyro clarification

The original gyro IPS sites `33E404/33E4C0/33E4D8` actually land at flat `33E304/33E3C0/33E3D8`. These lie in `33DF80`, a player aiming/input routine. Its `x19+524` is a clamped relative aiming yaw. It is not a sound world-camera-yaw anchor.

The correctly located gyro cave itself already reads player via GOT `B25D88`, dereferences the pointer slot, and modifies player `+B4` at `655A54..655A68`. This is additional shipped-patch corroboration of the object chain proposed for C2, not a substitute for C2's direct hardware test.

## Reproduction and evidence files

- `camera_evidence.py`: verifies source SHA256, disassembles focused spans with Capstone, parses actual relocation/dynamic symbol records, and decodes the state jump table.
- `camera-focused-evidence.asm.txt` / `camera-focused-evidence.json`: generated from the original image; primary local evidence for this report.
- `camera-publish.asm.txt`, `camera-base-matrix.asm.txt`, `camera-control-candidates.asm.txt`, `camera-chase-state.asm.txt`: rizin cross-checks. Rizin's bare-displacement auto-comments are not data-pointer values.
- `gyro-corrected-cave.asm.txt`: shipped gyro code after applying the loader's minus-100 coordinate translation to an analysis-only view. No runtime or deployment claims are implied.

External structural comparison: the upstream PC SDK [camera.h](https://github.com/nipkownix/re4_tweaks/blob/master/dllmain/SDK/camera.h) and [cam_ctrl.h](https://github.com/nipkownix/re4_tweaks/blob/master/dllmain/SDK/cam_ctrl.h), retained locally as `pc-ref-camera.h` and `pc-ref-cam_ctrl.h`. All Switch addresses and constants above were corroborated in the supplied Switch binary; upstream field names are inferred labels.
