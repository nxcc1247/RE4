import struct
d=open(r"D:\RE4\game\main_102_flat.bin","rb").read()
TEXT_END=0x655850
def sxt(v,b): return v-(1<<b) if v&(1<<(b-1)) else v
PAGE=0xB06000
for want_off,want_name in [(0xA80,'0x313900 所在表首'),(0xAB8,'动作 handler 表')]:
    hits=[]
    for pc in range(0,TEXT_END,4):
        w=struct.unpack("<I",d[pc:pc+4])[0]
        if (w & 0x9F000000)!=0x90000000: continue
        immlo=(w>>29)&3; immhi=(w>>5)&0x7FFFF
        imm=sxt((immhi<<2)|immlo,21)<<12
        if (pc & ~0xFFF)+imm != PAGE: continue
        rd=w&31
        for k in range(1,4):
            q=pc+k*4
            if q>=TEXT_END: break
            w2=struct.unpack("<I",d[q:q+4])[0]
            if (w2 & 0xFFC00000)==0x91000000:
                imm12=(w2>>10)&0xFFF; sh=(w2>>22)&3
                if (w2&31)==rd and (imm12<<(12 if sh==1 else 0))==want_off:
                    hits.append((pc,q))
    print("%s (0x%X): 引用 %d 处 %s" % (want_name,PAGE+want_off,len(hits),[hex(a) for a,_ in hits[:12]]))