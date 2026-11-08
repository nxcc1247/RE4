# Fire A experimental tooling

Status: **UNTESTED at runtime; not part of the default release.**

This directory preserves the Fire-A experiment only for review and reproducible
comparison. It must not be added to a release manifest or installed as a fix.

## Exact edits

- `main+0x5597A4`: `88 6e 00 b9` (`str w8,[x20,#0x6c]`) → `1f 20 03 d5` (NOP).
  This is the Fire-A held/ready calibration experiment.
- `main+0xF45BC`: restore the original `60 2a 05 bd` (`str s0,[x19,#0x528]`) if an
  earlier experimental build changed it. C6 does not use this address; it is documented
  here only for artifact restoration/comparison.
- The tool is fail-closed: it verifies the exact anchor, nearby words, whole-image diff
  count and IPS32 framing before writing.

## Evidence / limits

- Static/IPS checks only. Runtime fire pose was **not** verified.
- Potential bullet/barrel visual and gameplay risk remains; do not claim a fire fix.
- The existing C5 runtime fire evidence is separate and does not validate Fire A.
- No ROM, logs, saves, credentials, or built IPS artifacts are stored here.

## Selftest

```powershell
py -3.12 tools/experimental/fire-a/selftest_fire_a.py
```

It checks the exact constants and the IPS32 parser using a synthetic four-byte record.

## Offline fire diagnostics

`c7_ab_analyze.py` accepts native CRM logs or the JSON produced by
`work/codex/crm-p4-r18/tools/analyze_raw.py`. Raw `yb` is in tenths of a degree;
JSON `yb` is already in degrees. R/C are 3x4 matrices encoded as 8-character
IEEE754 words. Only their first three columns enter orientation comparisons;
the fourth R column contains gun direction, not translation. C is the sampled
bone orientation; neither matrix is a final rendered-pixel measurement.

```powershell
& 'D:\REA\Tools\python\python.exe' tools/experimental/fire-a/c7_ab_analyze.py --selftest
& 'D:\REA\Tools\python\python.exe' tools/experimental/fire-a/c7_ab_analyze.py `
  'D:\CodexWork\RE4-v1.1\evidence\CONTROL.log' `
  'D:\CodexWork\RE4-v1.1\evidence\FIREA.log' `
  --window 30 --out 'D:\CodexWork\RE4-v1.1\evidence\fire-comparison.json'
```

Replace the two placeholders with actual matched captures. Optional
`--ammo-control START:END --ammo-firea START:END` records independently observed
HUD ammunition, without a reload between those observations. Missing HUD evidence
stays unverified; `pz`, `gz`, and `+6C` are not ammunition counters.

The report separates scheduling (`raw=0,6,2,0`) from the first active substate-1
frame, reports ready-to-active R/C changes, every adjacent-frame angle and its
exact frame, the maximum adjacent step, and the excursion after activation.
Inspect both entry and return transitions: comparing only the scheduling frame
can hide the reported snap. The default window ends 30 frames after scheduling;
increase it when the observed animation lasts longer, keeping the next shot out
of that window.

Non-finite/scaled/sheared/reflected matrices, probe flags, gaps, duplicate frames,
missing active frames and unequal shot counts produce incomplete evidence (exit
code 2). A count mismatch preserves all individual shots and generates no ordinal
pairs. Exit code 0 means complete diagnostic input only; **it never means the
gameplay fix passed**. Equal counts provide pairing candidates, not proof of equal
starting pose or input. Quaternion non-finite values are reported and serialized
as null rather than emitted as invalid JSON.

The embedded selftest covers a controlled 30-degree jump at the active frame,
adjacent-frame localization, fourth-column exclusion, malformed rotations,
non-finite values, flags, a missing pre-frame, raw-log/JSON full-field equivalence,
and unequal event counts. Existing C5 and C7 log/JSON pairs were also compared
record by record (1,876 and 2,453 records respectively); every normalized field
and shot metric agreed.

The supplemental `c7-fire-c3` capture contains four events at scheduling frames
12500, 12600, 12890 and 12990; active frames are one frame later. C ready-to-active
changes are 6.452, 6.818, 1.342 and 0.648 degrees. For the first two shots, C's
largest adjacent steps occur later at 12525→12526 (7.013 degrees) and
12625→12626 (7.063 degrees). Thus the old scheduling-frame-only metric missed
material transitions. This capture started after other tests and is supplemental
control evidence, **not a matched Fire-A result**.

To establish an improvement, collect a fresh control and Fire-A capture from the
same save, position, weapon, camera pitch and input sequence, covering upward and
downward aim and repeated shots. Verify the installed build for each capture.
Compare the full entry/recoil/return traces and video, check the HUD ammunition
delta, actual shots, muzzle/barrel alignment and impact direction. A smaller entry
angle alone cannot establish a fix if the return snap, recoil, or firing direction
regresses. No Fire-A runtime PASS is established by the existing evidence.
