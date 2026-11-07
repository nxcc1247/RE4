import lz4.block
d=open(r"D:\RE4\game\upd_exefs\main","rb").read()
sizes={0x655850:"text",0x48BBCC:"ro",0x4A738:"data"}
print("用完整数据切片重试（之前只给 256KB 导致截断）")
for start in (0x100,0x101,0x104,0x108,0x10B):
    for want,name in sizes.items():
        try:
            out=lz4.block.decompress(d[start:], uncompressed_size=want)
            print("  start=0x%X want=%s(0x%X) -> 成功 解出 %d 字节" % (start,name,want,len(out)))
        except Exception as e:
            pass