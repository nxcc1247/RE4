d=open(r"D:\RE4\game\upd_exefs\main","rb").read()
for base in (0xF0,0x100,0x104):
    print("0x%03X: %s" % (base, " ".join("%02x"%b for b in d[base:base+48])))
print()
# 找常见压缩魔数
import re
magics={
 "lz4_frame":b"\x04\x22\x4d\x18",
 "zstd":b"\x28\xb5\x2f\xfd",
 "zlib_78":b"\x78\x01",
 "gzip":b"\x1f\x8b",
}
for name,m in magics.items():
    idx=d.find(m)
    print("%-10s 首次出现: %s" % (name, hex(idx) if idx>=0 else "无"))