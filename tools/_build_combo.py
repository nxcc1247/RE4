import struct, sys, os
sys.path.insert(0, r"D:\RE4\tools")
import ips_patch, probe

FLAT = r"D:\RE4\game\main_102_flat.bin"
BUILD = "82C2A04A21D3E0B850F273D4149C9003"
HOOK, CAVE, CONST = 0x313928, 0x655950, 0x655FC0
AMMO = 0x299978          # 用户自己的 cheat 用的地址，已验证有效

flat = bytearray(open(FLAT,"rb").read())

# --- 1) 无限子弹（照抄用户 SD 上的 cheat，改成代码补丁）---
old = struct.unpack("<I", flat[AMMO:AMMO+4])[0]
print("0x%X 原指令 0x%08X (期望 0xB8006288)" % (AMMO, old))
assert old == 0xB8006288
flat[AMMO:AMMO+4] = struct.pack("<I", 0x79400428)
print("  改成 0x79400428  → 子弹不减")

# --- 2) 朝向探针 ---
orig = struct.unpack("<I", flat[HOOK:HOOK+4])[0]
assert orig == 0xAA1303E0
pc = CAVE
words = []
words.append(probe.enc_adrp(pc, CONST, 16)); pc += 4
words.append(probe.enc_ldr_s(pc, 0, 16, CONST & 0xFFF)); pc += 4
words.append(probe.enc_ldr_s(pc, 1, 19, 0xA4)); pc += 4
words.append(probe.enc_fadd_s(1,1,0)); pc += 4
words.append(probe.enc_str_s(pc, 1, 19, 0xA4)); pc += 4
words.append(probe.enc_mov_x(0,19)); pc += 4
words.append(probe.enc_b(pc, HOOK+4))
flat[CAVE:CAVE+len(words)*4] = b"".join(struct.pack("<I",w) for w in words)
flat[CONST:CONST+4] = struct.pack("<f", 0.01)
flat[HOOK:HOOK+4] = struct.pack("<I", probe.enc_b(HOOK, CAVE))

patch, recs = ips_patch.make_ips(open(FLAT,"rb").read(), bytes(flat))
out = r"D:\RE4\mods\combo\atmosphere\contents\010099A00BC1E000\exefs\%s.ips" % BUILD
os.makedirs(os.path.dirname(out), exist_ok=True)
open(out,"wb").write(patch)
print()
print("组合补丁: %s  (%d 字节, %d 条)" % (out, len(patch), len(recs)))
for off, p in recs:
    print("   0x%08X  len=%d  %s" % (off, len(p), p.hex().upper()[:40]))