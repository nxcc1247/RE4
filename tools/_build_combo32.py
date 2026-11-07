import struct, sys, os
sys.path.insert(0, r"D:\RE4\tools")
import ips_patch, probe

FLAT = r"D:\RE4\game\main_102_flat.bin"
BUILD = "82C2A04A21D3E0B850F273D4149C9003"
HOOK, CAVE, CONST, AMMO = 0x313928, 0x655950, 0x655FC0, 0x299978

flat = bytearray(open(FLAT,"rb").read())
flat[AMMO:AMMO+4] = struct.pack("<I", 0x79400428)
words=[]; pc=CAVE
words.append(probe.enc_adrp(pc, CONST, 16)); pc+=4
words.append(probe.enc_ldr_s(pc,0,16,CONST & 0xFFF)); pc+=4
words.append(probe.enc_ldr_s(pc,1,19,0xA4)); pc+=4
words.append(probe.enc_fadd_s(1,1,0)); pc+=4
words.append(probe.enc_str_s(pc,1,19,0xA4)); pc+=4
words.append(probe.enc_mov_x(0,19)); pc+=4
words.append(probe.enc_b(pc,HOOK+4))
flat[CAVE:CAVE+len(words)*4] = b"".join(struct.pack("<I",w) for w in words)
flat[CONST:CONST+4] = struct.pack("<f", 0.01)
flat[HOOK:HOOK+4] = struct.pack("<I", probe.enc_b(HOOK, CAVE))

patch, recs = ips_patch.make_ips(open(FLAT,"rb").read(), bytes(flat), ips32=True)
out = r"D:\RE4\mods\combo32\atmosphere\exefs_patches\RE4-CRM\%s.ips" % BUILD
os.makedirs(os.path.dirname(out), exist_ok=True)
open(out,"wb").write(patch)
print("IPS32 补丁: %s" % out)
print("  大小 %d 字节  记录 %d 条  首5字节 %s  末4字节 %s" % (len(patch), len(recs), patch[:5], patch[-4:]))