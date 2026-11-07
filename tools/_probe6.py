import lz4.block
d=open(r"D:\RE4\game\upd_exefs\main","rb").read()
dst=0x655850
ro_off=0x3C88CA
tries=[]
for start in (0x100,0x101,0x102,0x104,0x108):
    for end in (ro_off, ro_off+4, len(d)):
        if end<=start: continue
        for size in (end-start, end-start-1, end-start+1):
            if size<=0: continue
            src=d[start:start+size]
            try:
                out=lz4.block.decompress(src, uncompressed_size=dst)
                tries.append((start,size,len(out),"OK"))
            except Exception:
                pass
print("成功组合:", tries if tries else "无")
print()
# 试试不指定 dst 长度（用 block 自带）— py-lz4 不支持，改用 size=1 探测头部
src=d[0x100:0x104]
print("0x100 前4字节:", src.hex())