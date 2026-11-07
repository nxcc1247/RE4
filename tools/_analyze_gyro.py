import struct, sys
sys.path.insert(0, r"D:\RE4\tools")
import ips_patch

flat = open(r"D:\RE4\game\main_102_flat.bin","rb").read()
patch = open(r"D:\RE4\ref\gyro\Re4_Gyro_Aim_for_NS\exefs\82C2A04A21D3E0B850F273D4149C9003.ips","rb").read()
magic, recs = ips_patch.parse_ips(patch)

buf = bytearray(flat)
applied = 0
skipped = []
for off, payload in recs:
    if off + len(payload) > len(buf):
        skipped.append((off, len(payload)))
        continue
    buf[off:off+len(payload)] = payload
    applied += 1
open(r"D:\RE4\game\main_102_gyro.bin","wb").write(bytes(buf))

print("IPS 记录 %d 条，应用 %d 条，越界跳过 %d 条 %s" % (len(recs), applied, len(skipped), skipped))
print()

def decode_branch(w, pc):
    """解码 ARM64 B/BL 目标"""
    op = w >> 26
    if op not in (0x05, 0x25):   # B, BL
        return None, None
    imm26 = w & 0x03FFFFFF
    if imm26 & 0x02000000:
        imm26 -= 0x04000000
    return ("BL" if op == 0x25 else "B"), pc + imm26 * 4

print("%-12s %-12s %-10s %-12s %s" % ("补丁偏移", "原指令", "类型", "目标", "说明"))
targets = {}
cave = []
for off, payload in recs:
    if off + len(payload) > len(flat):
        print("  0x%08X  (越界，跳过)" % off)
        continue
    old = struct.unpack("<I", flat[off:off+4])[0] if len(payload)==4 else None
    if len(payload) != 4:
        cave.append((off, len(payload)))
        print("  0x%08X  数据块 %d 字节  ← 疑似 code cave / 补丁数据" % (off, len(payload)))
        continue
    new = struct.unpack("<I", payload)[0]
    t, tgt = decode_branch(new, off)
    if t:
        targets.setdefault(tgt, []).append(off)
    print("  0x%08X  0x%08X -> 0x%08X  %-3s  0x%08X" % (off, old, new, t or "?", tgt or 0))

print()
print("== 所有跳转目标汇总 ==")
for tgt, offs in sorted(targets.items()):
    print("  0x%08X  被 %d 处引用: %s" % (tgt, len(offs), ", ".join("0x%X"%o for o in offs)))