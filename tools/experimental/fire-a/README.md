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
