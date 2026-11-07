import sys, os, struct
sys.path.insert(0, r"D:\RE4\tools")
import ips_patch
src=r"D:\RE4\ref\gyro_user\实机使用\atmosphere\exefs_patches\re4motion\82C2A04A21D3E0B850F273D4149C9003.ips"
d=open(src,"rb").read()
magic,recs=ips_patch.parse_ips(d)
print("原文件格式: %s  记录 %d 条  大小 %d" % (magic,len(recs),len(d)))
# 重新编码成 IPS32
out=bytearray(b"IPS32")
for off,payload in recs:
    pos=0
    while pos < len(payload):
        chunk=payload[pos:pos+0xFFFF]
        out += struct.pack(">I", off+pos)
        out += struct.pack(">H", len(chunk))
        out += chunk
        pos += len(chunk)
out += b"EEOF"
dst=r"D:\RE4\mods\gyro32\82C2A04A21D3E0B850F273D4149C9003.ips"
os.makedirs(os.path.dirname(dst),exist_ok=True)
open(dst,"wb").write(bytes(out))
print("转换后: IPS32  记录 %d 条  %d 字节 -> %s" % (len(recs),len(out),dst))
# 校验：解码回来是否一致
m2,r2=ips_patch.parse_ips(bytes(out))
same = (r2==recs)
print("回解一致性: %s (%s, %d 条)" % (same,m2,len(r2)))