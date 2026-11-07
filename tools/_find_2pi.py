import struct
d=open(r'D:\RE4\game\main_102_flat.bin','rb').read()
TEXT_END=0x655850

def sxt(v, bits):
    return v - (1<<bits) if v & (1<<(bits-1)) else v

def adrp_target(pc, w):
    if (w & 0x9F000000) != 0x90000000: return None
    immlo = (w >> 29) & 3
    immhi = (w >> 5) & 0x7FFFF
    imm = (immhi << 2) | immlo
    imm = sxt(imm, 21) << 12
    return (pc & ~0xFFF) + imm

def decode_ldr_offset(w):
    """返回 (kind, imm, rn, rt) 或 None；kind: 'w'/'x'/'s'/'h'/'b'"""
    # LDR (unsigned immediate) 32/64
    if (w & 0xFFC00000) == 0xB9400000:   # ldr w
        return ('w', ((w>>10)&0xFFF)*4, (w>>5)&31, w&31)
    if (w & 0xFFC00000) == 0xF9400000:   # ldr x
        return ('x', ((w>>10)&0xFFF)*8, (w>>5)&31, w&31)
    if (w & 0xFFC00000) == 0xBD400000:   # ldr s
        return ('s', ((w>>10)&0xFFF)*4, (w>>5)&31, w&31)
    if (w & 0xFFC00000) == 0x7D400000:   # ldr h
        return ('h', ((w>>10)&0xFFF)*2, (w>>5)&31, w&31)
    return None

PAGE = 0x6E8000
TARGET_OFF = 0x97C
hits=[]

for pc in range(0, TEXT_END, 4):
    w = struct.unpack('<I', d[pc:pc+4])[0]
    t = adrp_target(pc, w)
    if t != PAGE: continue
    rd = w & 31
    # 往后找 8 条内的 ldr [Rd, #0x97c]
    for k in range(1, 9):
        q = pc + k*4
        if q >= TEXT_END: break
        w2 = struct.unpack('<I', d[q:q+4])[0]
        dec = decode_ldr_offset(w2)
        if dec and dec[2] == rd and dec[1] == TARGET_OFF:
            hits.append((pc, q, dec[0]))
            break

print("引用 2π (0x6E897C) 的指令对: %d 处" % len(hits))
for pc, q, kind in hits:
    print("  adrp@0x%06X  ldr%1s@0x%06X" % (pc, kind, q))