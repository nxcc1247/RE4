import lz4.block
d=open(r"D:\RE4\game\upd_exefs\main","rb").read()
print("file", hex(len(d)))
hits=[]
for start in range(0x100,0x180):
    # 变体1：直接 LZ4 block，期望解出 text 大小 0x655850
    try:
        out=lz4.block.decompress(d[start:start+0x40000], uncompressed_size=0x655850)
        hits.append((start,"raw",len(out)))
        continue
    except Exception:
        pass
    # 变体2：前 4 字节是声明长度
    try:
        dec= int.from_bytes(d[start:start+4],"little")
        if 0 < dec < 0x4000000:
            out=lz4.block.decompress(d[start+4:start+4+0x40000], uncompressed_size=dec)
            hits.append((start,"prefix=%d"%dec,len(out)))
    except Exception:
        pass
print("命中:", hits if hits else "无")