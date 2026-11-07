import struct, sys, os
sys.path.insert(0, r"D:\RE4\tools")
import ips_patch

FLAT = r"D:\RE4\game\main_102_flat.bin"
BUILD = "82C2A04A21D3E0B850F273D4149C9003"
flat = bytearray(open(FLAT,"rb").read())

TARGET = 0x25FC78     # 手柄输入函数第一条指令，进游戏必执行
print("0x%X 原指令: %08X" % (TARGET, struct.unpack("<I", flat[TARGET:TARGET+4])[0]))
flat[TARGET:TARGET+4] = struct.pack("<I", 0x00000000)   # udf #0 → 必然崩

patch, recs = ips_patch.make_ips(open(FLAT,"rb").read(), bytes(flat), ips32=True)
out = r"D:\RE4\mods\crash\atmosphere\exefs_patches\RE4-CRASH\%s.ips" % BUILD
os.makedirs(os.path.dirname(out), exist_ok=True)
open(out,"wb").write(patch)
print("崩溃探针: %s  %d 字节  记录 %s" % (out, len(patch), [(hex(o), p.hex().upper()) for o,p in recs]))