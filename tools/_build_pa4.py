import struct, sys, os
sys.path.insert(0, r"D:\RE4\tools")
import ips_patch, probe
FLAT=r"D:\RE4\game\main_102_flat.bin"; BUILD="82C2A04A21D3E0B850F273D4149C9003"
HOOK,CAVE,CONST = 0x313928,0x655950,0x655FC0
OFF=0xA4; DELTA=0.02
flat=bytearray(open(FLAT,"rb").read())
assert struct.unpack("<I", flat[HOOK:HOOK+4])[0]==0xAA1303E0
words=[];pc=CAVE
words.append(probe.enc_adrp(pc,CONST,16));pc+=4
words.append(probe.enc_ldr_s(pc,0,16,CONST&0xFFF));pc+=4
words.append(probe.enc_ldr_s(pc,1,19,OFF));pc+=4
words.append(probe.enc_fadd_s(1,1,0));pc+=4
words.append(probe.enc_str_s(pc,1,19,OFF));pc+=4
words.append(probe.enc_mov_x(0,19));pc+=4
words.append(probe.enc_b(pc,HOOK+4))
flat[CAVE:CAVE+len(words)*4]=b"".join(struct.pack("<I",w) for w in words)
flat[CONST:CONST+4]=struct.pack("<f",DELTA)
flat[HOOK:HOOK+4]=struct.pack("<I",probe.enc_b(HOOK,CAVE))
patch,recs=ips_patch.make_ips(open(FLAT,"rb").read(),bytes(flat),ips32=True)
out=r"D:\RE4\mods\pa4\%s.ips"%BUILD
os.makedirs(os.path.dirname(out),exist_ok=True)
open(out,"wb").write(patch)
print("探针 [x19+0x%X] += %g   IPS32 %d 字节  %s"%(OFF,DELTA,len(patch),out))