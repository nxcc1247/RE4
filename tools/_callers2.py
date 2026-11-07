import struct
d=open(r"D:\RE4\game\main_102_flat.bin","rb").read()
TEXT_END=0x655850
def sxt(v,b): return v-(1<<b) if v&(1<<(b-1)) else v

def callers(target):
    out=[]
    for pc in range(0,TEXT_END,4):
        w=struct.unpack("<I",d[pc:pc+4])[0]
        if (w & 0xFC000000)!=0x94000000: continue
        off=sxt(w&0x03FFFFFF,26)<<2
        if pc+off==target: out.append(pc)
    return out

for t,name in [(0x25FC78,'手柄输入函数'),(0x260F40,'输入函数尾部区'),(0x25FC7C,'输入函数+4')]:
    c=callers(t)
    print("%-16s 0x%X  直接BL调用点 %d 个 %s" % (name,t,len(c),[hex(x) for x in c[:10]]))