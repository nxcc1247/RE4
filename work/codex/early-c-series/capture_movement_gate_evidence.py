"""Read-only reproduction of input/movement evidence. No IPS is constructed."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess

root = Path(r"D:\RE4\work\codex")
source = Path(r"D:\RE4\game\main_102_flat.bin")
b = source.read_bytes()
sha = hashlib.sha256(b).hexdigest()
assert sha == "c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3"
rz = r"D:\REA\Tools\rizin\0.9.1\bin\rizin.exe"
regions = [(0x25F680, 292), (0x25FB10, 230), (0x25FE80, 213),
           (0x2605D4, 450), (0x30D430, 10), (0x30D678, 26),
           (0x311654, 30), (0x315E80, 180), (0x337140, 72), (0x654090, 4),
           (0x4AE540, 20), (0x4AE5D0, 132), (0x4AE7E0, 48),
           (0x4AE8A0, 174), (0x4AF5C0, 27)]
command = "e scr.color=0; " + "; ".join(f"pd {count} @ {addr:#x}" for addr, count in regions)
result = subprocess.run([rz, "-a", "arm", "-b", "64", "-q", "-c", command, str(source)],
                        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True)
(root / "movement-gate-next.asm.txt").write_text(result.stdout, encoding="utf-8")

d = {}
for a in range(0xB24B20, 0xB24E00, 16):
    tag, value = struct.unpack_from("<QQ", b, a)
    if tag == 0:
        break
    d[tag] = value
imports = []
for a in range(d[23], d[23] + d[2], 24):
    offset, info, addend = struct.unpack_from("<QQq", b, a)
    if offset == 0xB24F00:
        symbol = info >> 32
        name_off = struct.unpack_from("<I", b, d[6] + symbol * 24)[0]
        start = d[5] + name_off
        name = b[start:b.index(b"\0", start)].decode()
        imports.append({"rela": hex(a), "got": hex(offset), "info": hex(info), "symbol": name})
assert len(imports) == 1 and imports[0]["symbol"] == "atan2f"
constant_addresses = [0x6E97A0, 0x6E97C8, 0x6E8EB0, 0x6E8A58, 0x6E8A08, 0x6E8E50,
                      0x6E917C, 0x6E97D4, 0x6E8A04, 0x6E97CC, 0x6E9368, 0x6E97D0]
summary = {
    "source": str(source), "sha256": sha, "coordinate_space": "flat module offset; IPS record adds 0x100",
    "imports": imports,
    "constants": {hex(a): {"f32": struct.unpack_from("<f", b, a)[0], "bytes": b[a:a + 4].hex()}
                  for a in constant_addresses},
    "got_raw_values": {hex(a): hex(struct.unpack_from("<Q", b, a)[0])
                       for a in [0xB27150, 0xB27178, 0xB27180, 0xB27160, 0xB27190,
                                 0xB25D78, 0xB25D88, 0xB25DA0, 0xB25DA8, 0xB25DC0, 0xB27DB8]},
    "movement_table": {str(i): hex(struct.unpack_from("<Q", b, 0xB067C0 + i * 8)[0]) for i in range(21)},
    "hook_original_bytes": {hex(a): b[a:a + 4].hex() for a in [0x2605D4, 0x260A9C, 0x25FC80, 0x25FDF4, 0x30D444]},
    "hardware_validation": "none by this analysis worker",
}
(root / "movement-gate-next.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"sha256": sha, "atan2f_import": imports[0], "evidence": str(root / "movement-gate-next.asm.txt")}))
