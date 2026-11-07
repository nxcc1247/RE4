d=open(r"D:\RE4\game\upd_exefs\main","rb").read()
print("file size 0x%X" % len(d))
# 典型 ARM64 序言
pats={
 "stp x29,x30,[sp,#-0x10]!": b"\xfd\x7b\xbf\xa9",
 "stp x29,x30,[sp,#-0x20]!": b"\xfd\x7b\xbe\xa9",
 "sub sp,sp,#imm":           b"\xff\x03\x00\xd1",
}
for name,p in pats.items():
    idx=[]; s=0
    while True:
        i=d.find(p,s)
        if i<0: break
        idx.append(i); s=i+1
        if len(idx)>=6: break
    print("%-28s 前几处: %s" % (name, [hex(x) for x in idx] or "无"))
print()
# 0x100 附近 32 字节的 u32（看是否像代码）
import struct
print("0x100 起 8 个 u32:")
for i in range(8):
    off=0x100+i*4
    print("  0x%03X: 0x%08X" % (off, struct.unpack("<I", d[off:off+4])[0]))
print()
# 熵估计：0x100-0x1000 vs 后半段
import math, collections
def ent(b):
    c=collections.Counter(b); n=len(b)
    return -sum(v/n*math.log2(v/n) for v in c.values())
print("熵 0x100-0x1100 : %.2f" % ent(d[0x100:0x1100]))
print("熵 0x100000-0x101000: %.2f" % ent(d[0x100000:0x101000]))
print("熵 0x400000-0x401000: %.2f" % ent(d[0x400000:0x401000]))