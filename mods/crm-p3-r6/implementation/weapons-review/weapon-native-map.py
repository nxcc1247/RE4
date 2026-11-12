"""Observe Switch weapon registration globals by executing their original setup routines."""
import json,struct,re
from inspect_weapons import *
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM
from unicorn import arm64_const as R
BASE=0x7100000000
def q(addr):return struct.unpack_from('<Q',raw,addr)[0]
def registered():
    # Relocate the native GOT used by these initializers to a nonzero main base.
    u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);u.mem_map(BASE,0x1800000);u.mem_write(BASE,raw)
    for a in range(0xb25000,0xb2b000,8):
        v=q(a)
        if 0<v<0x1800000:u.mem_write(BASE+a,struct.pack('<Q',BASE+v))
    textRefs={}
    for i,w in enumerate(words):
        if w&0x9f000000!=0x90000000:continue
        va=((i*4)&~4095)+(signed(((w>>29)&3)|(((w>>5)&0x7ffff)<<2),21)<<12);rg=w&31
        if va not in (0x6cb000,0x6cc000):continue
        for j in range(i+1,min(i+8,len(words))):
            v=words[j]
            if v&0xffc00000==0x91000000 and (v>>5)&31==rg:
                a=va+((v>>10)&4095);s=raw[a:raw.find(b'\0',a)].decode('ascii','replace')
                if s.startswith(('Wep','cObj')):textRefs[4*j]=s
            if v&0x9f000000==0x90000000 and v&31==rg:break
    rows=[]
    for table in range(0xafe800,0xafed40,32):
        item,setup,end,free=struct.unpack_from('<4Q',raw,table)
        if not (0x33f000<=setup<0x354000):continue
        for a in (0x1265a28,0x12661b8):u.mem_write(BASE+a,bytes(8))
        u.reg_write(R.UC_ARM64_REG_X30,BASE+0x100);u.reg_write(R.UC_ARM64_REG_SP,BASE+0x1500000)
        u.emu_start(BASE+setup,BASE+0x100,count=300)
        d,h=[struct.unpack('<Q',u.mem_read(BASE+a,8))[0]-BASE for a in (0x12661b8,0x1265a28)]
        rows.append(dict(registration_key=hex(item),setup=hex(setup),initializes=hex(d),handler=hex(h),text=[]))
    starts=sorted(int(r['initializes'],16) for r in rows if int(r['initializes'],16)>0)
    for row in rows:
        a=int(row['initializes'],16);z=min((v for v in starts if v>a),default=a+0x420)
        row['text']=[{'pc':hex(pc),'text':v} for pc,v in textRefs.items() if a<=pc<min(z,a+0x640)]
    return rows
if __name__=='__main__':
    rows=registered()
    (O/'weapon-native-map.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
    for r in rows:print(r['registration_key'],r['setup'],r['initializes'],r['handler'],[e['text'] for e in r['text']])
