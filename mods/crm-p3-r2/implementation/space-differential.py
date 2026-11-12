"""Compare frozen R1 with compact candidates using real AArch64 instructions."""
from pathlib import Path
import hashlib,json,math,random,struct,sys
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_MEM_WRITE
from unicorn.arm64_const import *
from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
O=Path(__file__).parent;V=O/'space-validation';rng=random.Random(0x523243)
MASKS=[0x14149060,0x1064a002,0x40008000,0x800]
def reg(i):return globals()[f'UC_ARM64_REG_X{i}']
def u32(x):return struct.pack('<I',x&0xffffffff)
def u64(x):return struct.pack('<Q',x&0xffffffffffffffff)
def bits(x):return struct.unpack('<I',struct.pack('<f',x))[0]
RET={'gyro_pitch':0x33e308,'gyro_yaw':0x33e3c4,'gyro_overflow':0x33e3dc,'gyro_alt_pitch':0x33e88c,'gyro_alt_yaw':0x33e91c}
class Run:
    def __init__(self,variant,base):
        self.base=base;self.p=base+0x2000000;self.g=base+0x2002000;self.state=base+0xb2c780;self.stop=base+0x656f00
        d=V/variant;self.sym=json.loads((d/'integrated-main-symbols.json').read_text())
        self.u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);u=self.u
        for off,n in [(0x654000,0x3000),(0x33e000,0x1000),(0xb1a000,0x1000),(0xb2c000,0x1000),(0x1131000,0x1000),(0x113b000,0x1000),(0x124e000,0x1000),(0x2000000,0x1000),(0x2002000,0x6000)]:u.mem_map(base+off,n)
        u.mem_write(base+0x655850,(d/'integrated-main.bin').read_bytes())
        u.mem_write(base+0x113b398,u64(self.p));u.mem_write(base+0xb1ae08,u64(self.g));u.mem_write(base+0x113176c,b'\x0a')
        self.writes=[];u.hook_add(UC_HOOK_MEM_WRITE,lambda uc,access,a,n,v,data:self.writes.append((a,n,v)))
    def reset(self,fpcr=0):
        u=self.u
        for i in range(31):u.reg_write(reg(i),0x1234000000000000+i)
        for i in range(32):u.reg_write(UC_ARM64_REG_Q0+i,(0x445566778899aabb<<64)|(0x3f800000+i))
        u.reg_write(UC_ARM64_REG_SP,self.base+0x3000000);u.reg_write(UC_ARM64_REG_LR,self.stop)
        u.reg_write(UC_ARM64_REG_FPCR,fpcr);u.reg_write(UC_ARM64_REG_FPSR,0x80);u.reg_write(UC_ARM64_REG_NZCV,0x60000000);self.writes=[]
    def run(self,label,end=None):
        u=self.u;end=end or self.stop;u.emu_start(self.base+self.sym[label],end,count=150)
        assert u.reg_read(UC_ARM64_REG_PC)==end,(label,hex(u.reg_read(UC_ARM64_REG_PC)))
    def gate(self,flags):
        self.reset();self.u.mem_write(self.g+0x5090,struct.pack('<4I',*flags));self.run('crm_gate')
        assert not self.writes
        return (self.u.reg_read(UC_ARM64_REG_X0),self.u.reg_read(UC_ARM64_REG_X1),*[self.u.reg_read(UC_ARM64_REG_Q0+i) for i in range(32)],self.u.reg_read(UC_ARM64_REG_FPCR),self.u.reg_read(UC_ARM64_REG_FPSR))
    def wrap(self,val,fpcr):
        self.reset(fpcr);self.u.reg_write(UC_ARM64_REG_S0,val);self.run('crm_wrap');assert not self.writes
        return (self.u.reg_read(UC_ARM64_REG_S0),self.u.reg_read(UC_ARM64_REG_FPCR),self.u.reg_read(UC_ARM64_REG_FPSR),*[self.u.reg_read(reg(i)) for i in range(31)])
    def gyro(self,label,active,delta,values,fpcr):
        self.reset(fpcr);u=self.u
        u.reg_write(UC_ARM64_REG_X19,self.p);u.mem_write(self.state,struct.pack('<2I',delta,delta));u.mem_write(self.state+0x14,u32(active))
        for i,val in values.items():u.reg_write(UC_ARM64_REG_S0+i,val)
        u.mem_write(self.p+0xb4,u32(values[0]));u.mem_write(self.p+0x524,u32(values[3]))
        self.run(label,self.base+RET[label])
        for a,n,v in self.writes:assert a in (self.p+0xb4,self.p+0x524) and n==4
        # x16/x17 and v28..31 are the preexisting audited scratch bank.
        return ([u.reg_read(reg(i)) for i in range(31) if i not in (16,17)],
                [u.reg_read(UC_ARM64_REG_Q0+i) for i in range(28)],
                bytes(u.mem_read(self.p+0xb4,4)),bytes(u.mem_read(self.p+0x524,4)),
                u.reg_read(UC_ARM64_REG_SP),u.reg_read(UC_ARM64_REG_FPCR),u.reg_read(UC_ARM64_REG_FPSR),u.reg_read(UC_ARM64_REG_NZCV))
counts={'gate_bit_and_random':0,'wrap_bit_exact':0,'gyro_observable_bit_exact':0,'macro_address':0}
flags=[[0]*4]+[[1<<bit if word==n else 0 for word in range(4)] for n in range(4) for bit in range(32)]
for i in range(1500):
    v=[rng.getrandbits(32) for _ in range(4)]
    if i%2==0:v=[x&~m for x,m in zip(v,MASKS)]
    flags.append(v)
angles=[bits(x) for x in [0.,-0.,math.pi,-math.pi,2*math.pi,-2*math.pi,16.,-16.]]
angles += [bits(rng.uniform(-16,16)) for _ in range(1500)]
for pivot in [bits(math.pi),bits(-math.pi),bits(2*math.pi),bits(-2*math.pi)]:angles += list(range(pivot-4,pivot+5))
deltas=[bits(x) for x in [0.,-0.,.1,-.1,16.,-16.,16.01,-16.01,float('inf'),float('-inf')]]+[0x7fc01234,0x7f801234,0xffc01234]
deltas += [bits(rng.uniform(-20,20)) for _ in range(100)]
for base in (0x10000000,0x130000000):
    old,new=Run('original',base),Run('candidate',base)
    for v in flags:
        a,b=old.gate(v),new.gate(v);assert a==b,('gate',v)
        expected=0 if any(x&m for x,m in zip(v,MASKS)) else old.p;assert a[0]==expected
        counts['gate_bit_and_random']+=1
    for fpcr in (0,0x400000,0x800000,0xc00000):
        for value in angles:
            assert old.wrap(value,fpcr)==new.wrap(value,fpcr),('wrap',hex(value),hex(fpcr));counts['wrap_bit_exact']+=1
    for label in RET:
        for active in (0,1,0x80000000):
            for delta in deltas:
                values={i:bits(rng.uniform(-2,2)) for i in (0,1,2,3,4,5,7)};values[9]=bits(1.)
                assert old.gyro(label,active,delta,values,0)==new.gyro(label,active,delta,values,0),(label,active,hex(delta))
                counts['gyro_observable_bit_exact']+=1
    syms=json.loads((V/'candidate'/'integrated-main-symbols.json').read_text())
    assert syms['crm_flags_mask01']%8==0 and syms['crm_flags_mask23']%8==0
    syms=json.loads((V/'candidate'/'integrated-subsdk0-symbols.json').read_text())
    assert syms['aim_flags_mask01']%8==0 and syms['aim_flags_mask23']%8==0
# Validate every rewritten MAIN address at random ASLR bases, checking flags and
# untouched registers, rather than just counting the two ADD instructions.
ks=Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN);u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);u.mem_map(0x1000,0x1000)
replacements=json.loads((O/'space-candidates.json').read_text())['macro_replacements']
for entry in replacements:
    dest,offset,base=[x.strip() for x in entry['instruction'][5:].split(',')];off=int(offset,0)
    original=f'movz {dest},#{off&65535}; movk {dest},#{off>>16},lsl #16; add {dest},{base},{dest}'
    compact=f'add {dest},{base},#{off>>12},lsl #12; add {dest},{dest},#{off&4095}'
    oc=bytes(ks.asm(original,addr=0x1000)[0]);nc=bytes(ks.asm(compact,addr=0x1000)[0]);assert len(oc)-len(nc)==4
    for k in range(100):
        baseval=rng.getrandbits(64);outputs=[]
        for code in (oc,nc):
            for i in range(31):u.reg_write(reg(i),0x10000+i)
            u.reg_write(globals()['UC_ARM64_REG_'+base.upper()],baseval);u.reg_write(UC_ARM64_REG_NZCV,0xb0000000)
            u.mem_write(0x1000,code);u.emu_start(0x1000,0x1000+len(code),count=10)
            outputs.append(([u.reg_read(reg(i)) for i in range(31)],u.reg_read(UC_ARM64_REG_NZCV)))
        assert outputs[0]==outputs[1];counts['macro_address']+=1
result={'passed':True,'counts':counts,'total':sum(counts.values()),'bases':['0x10000000','0x130000000'],
        'limits':['Gate test compares stable memory snapshots; paired 64-bit reads narrow the original four-load observation window. It does not prove race equivalence.',
                  'Gyro comparison excludes only preexisting x16/x17/v28..31 scratch. Original active-then-delta read order and inactive no-delta-read behavior are preserved.',
                  'Angle comparison is bit-exact for bounded finite gameplay inputs and all four rounding modes; s1/s2/NZCV are declared scratch.',
                  'No hardware or collision/animation execution in this differential script.'],
        'modules':{v:{n:hashlib.sha256((V/v/f'integrated-{n}.bin').read_bytes()).hexdigest() for n in ('main','sdk','subsdk0')} for v in ('original','candidate')}}
(O/'space-differential-results.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2))
