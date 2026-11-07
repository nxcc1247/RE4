import sys, os, struct
sys.path.insert(0, r"D:\RE4\tools")
import ips_patch
src=r"D:\RE4\mods\gyro32\82C2A04A21D3E0B850F273D4149C9003.ips"
m,recs=ips_patch.parse_ips(open(src,"rb").read())
print("源: %s 记录 %d 条"%(m,len(recs)))
out=bytearray(b"IPS32"); patched=False
for off,payload in recs:
    if off==0x25FC78 and not patched:
        payload=b"\x00\x00\x00\x00"     # adrp -> udf #0，必崩
        patched=True
        print("  已把 0x25FC78 的记录改成 udf")
    out += struct.pack(">I",off)+struct.pack(">H",len(payload))+payload
out += b"EEOF"
dst=r"D:\RE4\mods\crashtest\82C2A04A21D3E0B850F273D4149C9003.ips"
os.makedirs(os.path.dirname(dst),exist_ok=True)
open(dst,"wb").write(bytes(out))
print("崩溃测试补丁: %d 字节  首5 %s  末4 %s"%(len(out),bytes(out[:5]),bytes(out[-4:])))
print("  是否替换成功:",patched)