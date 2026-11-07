import struct, sys, os
sys.path.insert(0, r"D:\RE4\tools")
import ips_patch

flat = bytearray(open(r"D:\RE4\game\main_102_flat.bin","rb").read())
HOOK = 0x25FC7C          # 选非 PC 相对指令：ldrb w8, [x8, 0xd88]
CAVE = 0x655950

orig = struct.unpack("<I", flat[HOOK:HOOK+4])[0]
print("hook 0x%X 原指令 0x%08X" % (HOOK, orig))

def is_pc_relative(w):
    if (w & 0x1F000000) == 0x10000000: return "adr/adrp"
    if (w & 0x7C000000) == 0x14000000: return "b/bl"
    if (w & 0xFF000010) == 0x54000000: return "b.cond"
    if (w & 0x7E000000) == 0x34000000: return "cbz/cbnz"
    if (w & 0x3B000000) == 0x18000000: return "ldr literal"
    if (w & 0xFFFFFC1F) == 0xD63F0000: return "br/blr"
    return None

rel = is_pc_relative(orig)
print("是否 PC 相对:", rel or "否（可安全搬进 cave）")
assert rel is None, "选错指令"

def enc_b(pc, target):
    off = (target - pc) >> 2
    assert -(1<<25) <= off < (1<<25)
    return 0x14000000 | (off & 0x03FFFFFF)

flat[HOOK:HOOK+4] = struct.pack("<I", enc_b(HOOK, CAVE))
flat[CAVE:CAVE+4] = struct.pack("<I", orig)
flat[CAVE+4:CAVE+8] = struct.pack("<I", enc_b(CAVE+4, HOOK+4))

open(r"D:\RE4\game\main_102_noop.bin","wb").write(bytes(flat))
patch, recs = ips_patch.make_ips(open(r"D:\RE4\game\main_102_flat.bin","rb").read(), bytes(flat))
outdir = r"D:\RE4\mods\noop\atmosphere\contents\010099A00BC1E000\exefs"
os.makedirs(outdir, exist_ok=True)
ipspath = os.path.join(outdir, "82C2A04A21D3E0B850F273D4149C9003.ips")
open(ipspath,"wb").write(patch)
print()
print("IPS:", ipspath, "%d 字节 %d 条" % (len(patch), len(recs)))
for off, p in recs: print("   0x%08X  %s" % (off, p.hex().upper()))