import struct, sys, os
sys.path.insert(0, r"D:\RE4\tools")
import ips_patch, probe
FLAT=r"D:\RE4\game\main_102_flat.bin"; BUILD="82C2A04A21D3E0B850F273D4149C9003"
HOOK=0x25FC7C          # 文件内偏移（< 5.26MB 文件大小）
CAVE=0x655950          # 超文件大小（5.26MB），但在镜像内（11.17MB）
flat=bytearray(open(FLAT,"rb").read())
orig=struct.unpack("<I", flat[HOOK:HOOK+4])[0]
words=[orig, probe.enc_b(CAVE+4, HOOK+4)]
flat[CAVE:CAVE+8]=b"".join(struct.pack("<I",w) for w in words)
flat[HOOK:HOOK+4]=struct.pack("<I", probe.enc_b(HOOK,CAVE))
patch,recs=ips_patch.make_ips(open(FLAT,"rb").read(),bytes(flat),ips32=True)
out=r"D:\RE4\mods\t1\%s.ips"%BUILD
os.makedirs(os.path.dirname(out),exist_ok=True); open(out,"wb").write(patch)
print("判别实验: hook 0x%X(文件内) -> cave 0x%X(超文件大小)"%(HOOK,CAVE))
print("  IPS32 %d 字节, 记录 %s"%(len(patch),[(hex(o),len(p)) for o,p in recs]))
print("  文件大小 0x%X  镜像大小 0x%X"%(0x504355,len(flat)))