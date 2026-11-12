"""Verify source bytes and export a patch specification; does NOT build/deploy IPS.

All offsets are in main_102_flat.bin, NOT the derived PE address space.
"""
from pathlib import Path
import hashlib
import json
import struct
import subprocess

ROOT = Path(r"D:\RE4")
OUT = ROOT / "work" / "codex"
FLAT = ROOT / "game" / "main_102_flat.bin"
SHA = "c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3"
BUILD = "82C2A04A21D3E0B850F273D4149C9003"
data = FLAT.read_bytes()
assert hashlib.sha256(data).hexdigest() == SHA, "Unexpected flat image"
nso = (ROOT / "game" / "upd_exefs" / "main").read_bytes()
assert nso[0x40:0x50].hex().upper() == BUILD

records = [
    {"offset": "0x30D874", "expected_hex": "2038201E", "replacement_hex": "2028201E",
     "before": "fsub s0, s1, s0", "after": "fadd s0, s1, s0"},
    {"offset": "0x30D8F4", "expected_hex": "2028201E", "replacement_hex": "2038201E",
     "before": "fadd s0, s1, s0", "after": "fsub s0, s1, s0"},
]
patched = bytearray(data)
for record in records:
    offset = int(record["offset"], 16)
    before = bytes.fromhex(record["expected_hex"])
    after = bytes.fromhex(record["replacement_hex"])
    assert data[offset:offset + 4] == before
    patched[offset:offset + 4] = after
    # Only the FP add/sub operation bit changes; registers and widths stay equal.
    assert (struct.unpack("<I", before)[0] ^ struct.unpack("<I", after)[0]) == 0x1000

spec = {
    "id": "C1-forward-turn-sign", "status": "awaiting Little Code Sauce build and hardware test",
    "purpose": "Validate the input-bit2/bit3 -> object+0xB4 yaw path in function 0x30D6E0",
    "source": str(FLAT), "source_sha256": SHA, "build_id": BUILD,
    "coordinate_space": "decompressed flat image offset; PE analysis addresses = flat + 0x1000",
    "format_required": "IPS32 / EEOF", "cave": None,
    "records": records,
    "changed_byte_count": sum(a != b for a, b in zip(data, patched)),
    "standalone_patched_flat_sha256": hashlib.sha256(patched).hexdigest(),
    "validation": "Exact original bytes, opcode bit difference, and offline decode only; NOT hardware-tested",
    "test": [
        "Baseline: same save, normal gameplay, no aiming, no run/action button; forward + left/right",
        "Patched: repeat forward diagonal turns; expect horizontal turn sign reversed if this handler executes",
        "Controls: straight forward and backward diagonal turns; the backward handler is not changed",
        "Rollback: disable this IPS and repeat baseline",
    ],
    "limits": [
        "This is a diagnostic, not the eight-direction movement mod",
        "No cave allocation or original instruction relocation is involved",
        "Little Code Sauce must check installed patch overlap and hash the deployed/read-back IPS",
        "No effect alone does not falsify B4: the selected movement handler may not execute in that test",
    ],
}
OUT.mkdir(parents=True, exist_ok=True)
(OUT / "C1-forward-turn-sign.json").write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")

# Decode standalone instruction words using the already-installed disassembler.
words = OUT / "C1-opcode-pair.bin"
words.write_bytes(bytes.fromhex("2038201E2028201E"))
rz = r"D:\REA\Tools\rizin\0.9.1\bin\rizin.exe"
decoded = subprocess.run([rz, "-a", "arm", "-b", "64", "-q", "-c",
                          "e scr.color=0; pd 2 @ 0", str(words)],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", check=True)
assert "fsub" in decoded.stdout and "fadd" in decoded.stdout
(OUT / "C1-opcode-decode.txt").write_text(decoded.stdout, encoding="utf-8")
cmd = "e scr.color=0; pd 160 @ 0x30d6e0; pd 70 @ 0x30d920; pd 20 @ 0x2a6a90; pd 31 @ 0x4e0cb0; pd 70 @ 0x325990; pd 40 @ 0x331240"
asm = subprocess.run([rz, "-a", "arm", "-b", "64", "-q", "-c", cmd, str(FLAT)],
                     capture_output=True, text=True, encoding="utf-8", errors="replace", check=True)
(OUT / "yaw-static-evidence.asm.txt").write_text(asm.stdout, encoding="utf-8")
print(json.dumps({"spec": str(OUT / "C1-forward-turn-sign.json"),
                  "changed_bytes": spec["changed_byte_count"],
                  "patched_flat_sha256": spec["standalone_patched_flat_sha256"],
                  "opcode_decode": decoded.stdout.strip()}, indent=2))
