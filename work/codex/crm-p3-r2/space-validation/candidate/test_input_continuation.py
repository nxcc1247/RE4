"""Compare P2 and relocated P3 through the actual complete input continuation.

Original 260AA0..260D70 and both three-instruction getters run unmodified.
Only atan2f uses an explicitly hostile ABI-conforming numerical stub.
"""
from pathlib import Path
import hashlib,json,math,random,struct,sys
from build_layout import layout
from asm_util import assemble
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE
from unicorn import arm64_const as R
O=Path(__file__).parent
# Run build_layout.py once before this test; verification consumes its snapshot.
original=Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
assert hashlib.sha256(original).hexdigest()=='c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
old=(O.parent/'crm-p2/crm-code.bin').read_bytes()
new=(O/'integrated-main.bin').read_bytes();sdk=(O/'integrated-sdk.bin').read_bytes()
sym=json.loads((O/'integrated-main-symbols.json').read_text())
def bits(x):return struct.unpack('<I',struct.pack('<f',x))[0]
def reg(i):return getattr(R,f'UC_ARM64_REG_X{i}')
def run(version,mb,sb,case):
    u=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
    for a,n in [(mb,0x1300000),(sb,0x500000),(mb+0x2000000,0x200000),(mb+0x3000000,0x20000)]:u.mem_map(a,n)
    u.mem_write(mb,original);u.mem_write(mb+0x655850,old if version=='old' else new)
    u.mem_write(sb+0x4e7960,sdk)
    P=mb+0x2000000;G=mb+0x2100000;M=mb+0x124e9c8;I=mb+0x124ec38;S=mb+0xb2c740;SP=mb+0x3010000
    def put(a,fmt,*v):u.mem_write(a,struct.pack('<'+fmt,*v))
    put(mb+0x113b398,'Q',P);put(mb+0xb1ae08,'Q',G);put(mb+0x113176c,'B',0xa)
    put(P+0x114,'4B',0,1,0,0);put(P+0xb4,'f',case.get('yaw',.4));put(G+0xa4,'f',case.get('dt',1.))
    cam=case.get('cam',1.);put(G+0x158,'f',math.sin(cam));put(G+0x160,'f',math.cos(cam))
    held=case.get('held',0x45);prev=case.get('prev',0x120)
    put(I+0x10,'QQ',prev,held);put(M,'ii',*case.get('axes',(40,40)))
    put(S,'IIQfffIII',case.get('lock',0),case.get('valid',1),P,0.,.25,.125,10,4,5)
    put(S+0x60,'Q',sb+0x4e7960)
    put(mb+0xb25db0,'Q',mb+0x127c800);put(mb+0x127c800,'B',case.get('repeat_mode',0))
    put(mb+0xb25d78,'Q',mb+0xb1ae08);put(mb+0xb27160,'Q',mb+0xaff39c);put(mb+0xaff39c,'I',case.get('controller',2))
    put(mb+0xaf65a8,'I',30);put(mb+0x127cbfc,'b',1)
    if case.get('gate'):put(G+0x5090,'I',1<<18)
    if case.get('stop'):put(G+0x1a8,'I',1<<31)
    put(mb+0x11c7d90,'Q',0xffffffffffffffff)
    frame=bytes((i*71+19)&255 for i in range(0x400));u.mem_write(SP,frame)
    for i in range(31):u.reg_write(reg(i),0x12340000+i)
    u.reg_write(R.UC_ARM64_REG_X8,held);u.reg_write(R.UC_ARM64_REG_X19,M);u.reg_write(R.UC_ARM64_REG_X24,I)
    u.reg_write(R.UC_ARM64_REG_SP,SP);u.reg_write(R.UC_ARM64_REG_FPCR,0);u.reg_write(R.UC_ARM64_REG_FPSR,3)
    for i in range(32):u.reg_write(getattr(R,f'UC_ARM64_REG_Q{i}'),((i+100)<<64)|(i+200))
    calls=[]
    def hook(emu,a,size,data):
        if a==mb+0x654090:
            xx=struct.unpack('<f',struct.pack('<I',emu.reg_read(R.UC_ARM64_REG_S0)))[0]
            yy=struct.unpack('<f',struct.pack('<I',emu.reg_read(R.UC_ARM64_REG_S1)))[0]
            ans=bits(math.atan2(xx,yy));calls.append(a)
            for i in range(18):emu.reg_write(reg(i),0xaabb0000+i)
            for i in range(32):
                q=getattr(R,f'UC_ARM64_REG_Q{i}');low=emu.reg_read(q)&((1<<64)-1) if 8<=i<=15 else 0xbadf00d
                emu.reg_write(q,(0xdeadbeef<<64)|low)
            emu.reg_write(R.UC_ARM64_REG_S0,ans);emu.reg_write(R.UC_ARM64_REG_FPSR,0x9f)
            emu.reg_write(R.UC_ARM64_REG_PC,emu.reg_read(R.UC_ARM64_REG_LR))
    u.hook_add(UC_HOOK_CODE,hook)
    start=mb+(0x655850 if version=='old' else sym['input_hook'])
    u.emu_start(start,mb+0x260d70,count=20000)
    assert u.reg_read(R.UC_ARM64_REG_PC)==mb+0x260d70,(version,case,'not at tail')
    assert u.reg_read(R.UC_ARM64_REG_SP)==SP+0x2c0
    return {'input':bytes(u.mem_read(I,0x100)).hex(),'mid':bytes(u.mem_read(M,0x280)).hex(),
        'player':bytes(u.mem_read(P,0x1000)).hex(),'state':bytes(u.mem_read(S,64)).hex(),
        'global':bytes(u.mem_read(G,0x6000)).hex(),'stack':bytes(u.mem_read(SP,0x400)).hex(),
        'gpr':[u.reg_read(reg(i)) for i in range(18,31)],'fp':[u.reg_read(getattr(R,f'UC_ARM64_REG_D{i}')) for i in range(8,16)],
        'fpcr':u.reg_read(R.UC_ARM64_REG_FPCR),'fpsr':u.reg_read(R.UC_ARM64_REG_FPSR),'math_calls':len(calls)}
cases=[]
for axes in [(0,63),(45,45),(63,0),(45,-45),(0,-63),(-45,-45),(-63,0),(-45,45),(0,0),(18,24)]:
    for dt in [-1.,0.,1.,3.,8.,float('inf'),float('nan')]:cases.append({'axes':axes,'dt':dt})
cases += [{'held':x,'prev':y} for x,y in [(0,0xffff),(0xffff,0),(0x50,0x10),(1<<28,1<<28),(0x111,0x111)]]
cases += [{x:y} for x,y in [('lock',1),('valid',0),('gate',True),('stop',True),('controller',1),('repeat_mode',1)]]
passed=0
for mb,sb in [(0x100000,0x6000000),(0x7100000000,0x7302000000)]:
    for c in cases:
        a=run('old',mb,sb,c);b=run('new',mb,sb,c)
        assert a==b,({k:(a[k],b[k]) for k in a if a[k]!=b[k]},c)
        passed+=1
report={'passed':passed,'actual_original_continuation':True,'getters':'actual original instructions','atan2f':'hostile ABI-conforming stub',
        'scope':'Ordinary P2 behavior through full input edge/repeat computation and original register-restoring epilogue, two independent module ASLR layouts'}
(O/'input-continuation-results.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
