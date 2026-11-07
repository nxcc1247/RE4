import struct
d=open(r"D:\RE4\game\main_102_flat.bin","rb").read()
TEXT_END=0x655850
def sxt(v,b): return v-(1<<b) if v&(1<<(b-1)) else v

targets={0x313900:"函数入口(瞄准/状态分发)"}
hits={t:[] for t in targets}
for pc in range(0,TEXT_END,4):
    w=struct.unpack("<I",d[pc:pc+4])[0]
    if (w & 0xFC000000)!=0x94000000: continue   # BL
    off=sxt(w & 0x03FFFFFF,26)<<2
    tgt=pc+off
    if tgt in targets: hits[tgt].append(pc)
for t,name in targets.items():
    print("%s 0x%X  调用点 %d 个" % (name,t,len(hits[t])))
    for h in hits[t][:20]: print("   BL @ 0x%X" % h)