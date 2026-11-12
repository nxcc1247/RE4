"""Reproduce focused camera evidence from the unmodified Switch 1.0.2 flat image."""
from pathlib import Path
import hashlib
import json
import struct
import sys

sys.path.insert(0, r"D:\RE4\work\codex\pydeps")
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN

root = Path(r"D:\RE4\work\codex")
image = Path(r"D:\RE4\game\main_102_flat.bin").read_bytes()
expected = "c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3"
assert hashlib.sha256(image).hexdigest() == expected
decoder = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
spans = [
    ("Camera publish and view construction", 0xFDB0, 0xFF40),
    ("CameraControl Move state dispatch", 0x11E50, 0x11F30),
    ("Chase camera case", 0x1220C, 0x12244),
    ("Camera smoothing and copying", 0x12000, 0x120A0),
    ("Global chase state check", 0x13A60, 0x13A94),
    ("QFPS base matrix", 0x17F40, 0x18018),
    ("Y-axis offset consumer", 0x18920, 0x18970),
    ("QFPS move and right-stick conversion", 0x19B20, 0x19CE0),
    ("QFPS final world positions", 0x19D50, 0x19E24),
    ("Camera backwards Look vector construction", 0x19E30, 0x19E98),
    ("Look-at matrix construction", 0x279F70, 0x27A0D0),
    ("Vector subtraction", 0x28BA50, 0x28BAC0),
    ("Direction angle used by object turn", 0x4E0CB0, 0x4E0D2C),
    ("atan2f PLT stub", 0x654090, 0x6540A0),
]
lines = ["Source SHA256 " + expected, "All addresses below are flat/module relative."]
for title, start, end in spans:
    lines += ["", title]
    for ins in decoder.disasm(image[start:end], start):
        lines.append(f"{ins.address:08x}  {ins.bytes.hex(' '):11}  {ins.mnemonic:8} {ins.op_str}")
(root / "camera-focused-evidence.asm.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

dynamic = {}
for address in range(0xB24B20, 0xB24D20, 16):
    tag, value = struct.unpack_from("<qQ", image, address)
    if tag == 0:
        break
    dynamic[tag] = value
relocations = []
for begin, size in [(dynamic[7], dynamic[8]), (dynamic[23], dynamic[2])]:
    for address in range(begin, begin + size, 24):
        offset, info, addend = struct.unpack_from("<QQq", image, address)
        if offset not in (0xB25D78, 0xB25D88, 0xB25E30, 0xB25E70, 0xB24F00):
            continue
        symbol = ""
        index = info >> 32
        if index:
            name_offset = struct.unpack_from("<I", image, dynamic[6] + index * dynamic[11])[0]
            start = dynamic[5] + name_offset
            symbol = image[start:image.index(0, start)].decode()
        relocations.append({"record": hex(address), "offset": hex(offset), "info": hex(info),
                            "addend": hex(addend), "symbol": symbol})
table = 0x6EA5F4
states = {hex(state): hex(table + struct.unpack_from("<i", image, table + 4 * (state - 1))[0])
          for state in range(1, 19)}
metadata = {"source_sha256": expected, "relocations": relocations, "camera_state_targets": states,
            "constants": {hex(p): struct.unpack_from("<f", image, p)[0]
                          for p in (0x6E8A24, 0x6E8A28, 0x6E8900, 0x6E8A2C, 0x6E8A30)}}
(root / "camera-focused-evidence.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
print(json.dumps(metadata, indent=2))
