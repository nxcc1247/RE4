import struct, lz4.block
d=open(r"D:\RE4\game\upd_exefs\main","rb").read()
print("file size", hex(len(d)))
# 打印 0x00-0x60 的 u32
print("== header u32 ==")
for off in range(0,0x64,4):
    print("  0x%02X: 0x%08X (%d)" % (off, struct.unpack("<I",d[off:off+4])[0], struct.unpack("<I",d[off:off+4])[0]))
targets=[0x655850,0x656000,0x48BBCC,0xAE2000,0x4A738]
print("\n== 尝试在候选起点解 LZ4 ==")
for start in (0x100,0x101,0x104,0x108):
    if start+8>len(d): continue
    declen=struct.unpack("<I",d[start:start+4])[0]
    for skip in (4,):
        try:
            out=lz4.block.decompress(d[start+skip:start+skip+0x200000], uncompressed_size=declen)
            print("  start=0x%X 声明长度=0x%X -> 解出 0x%X (%d) OK" % (start,declen,len(out),len(out)))
            break
        except Exception as e:
            print("  start=0x%X 声明长度=0x%X -> 失败 %s" % (start,declen,str(e)[:60]))