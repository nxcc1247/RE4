"""Run moving-aim.S plus ACTUAL source-native movement/rotation/vector-add code.
No native functions are stubbed. Source SHA asserted, two independent ASLR bases.
This checks displacement/ABI, not the later game's collision algorithms.
"""
from pathlib import Path
import hashlib, json, math, struct, sys
sys.path.insert(0, r'D:\RE4\work\codex\pydeps')
from keystone import Ks, KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm64_const import *

ROOT = Path(__file__).resolve().parent
original = Path(r'D:\RE4\game\main_102_flat.bin').read_bytes()
assert hashlib.sha256(original).hexdigest() == 'c4170af8c7990c9bd7da7c1c30a9ca93bc2d325af8929c043f8b94471bd7efb3'
source = '\n'.join(line.split('//')[0] for line in (ROOT/'moving-aim.S').read_text().splitlines())
ks = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN)
code = bytes(ks.asm(source,addr=0)[0])
assert len(code) <= 700
assert code == bytes(ks.asm(source,addr=0x4e8000)[0]), 'Unexpected absolute dependency'
(ROOT/'aim-movement-code.bin').write_bytes(code)
cs=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
(ROOT/'aim-movement-disassembly.txt').write_text('\n'.join(
    f'{i.address:04X} {i.bytes.hex()} {i.mnemonic} {i.op_str}' for i in cs.disasm(code[:-20],0))+'\n')

def f32(x): return struct.unpack('<f',struct.pack('<f',x))[0]
def packf(*x): return struct.pack('<'+'f'*len(x),*x)
def matmul(a,b): return [[sum(a[i][k]*b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
def rotation(yaw=0,pitch=0,roll=0):
    c,s=math.cos(yaw),math.sin(yaw); y=[[c,0,s],[0,1,0],[-s,0,c]]
    c,s=math.cos(pitch),math.sin(pitch); p=[[1,0,0],[0,c,-s],[0,s,c]]
    c,s=math.cos(roll),math.sin(roll); r=[[c,-s,0],[s,c,0],[0,0,1]]
    return matmul(matmul(y,p),r)
I=[[1.,0.,0.],[0.,1.,0.],[0.,0.,1.]]

class Machine:
    def __init__(self,base):
        self.base=base; self.entry=base+0x5000000
        self.p=base+0x2000000; self.g=base+0x2002000; self.pad=base+0x2004000
        self.stack=base+0x2010000; self.top=self.stack+0x10000
        self.stop=base+0x2020000
        self.u=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
        for addr,size in [(base,0x300000),(self.entry,0x1000),(self.p,0x6000),
                          (self.stack,0x10000),(self.stop,0x1000)]:self.u.mem_map(addr,size)
        self.u.mem_write(base,original[:0x300000]);self.u.mem_write(self.entry,code)
        self.u.hook_add(UC_HOOK_CODE,self.exec_hook)
        self.u.hook_add(UC_HOOK_MEM_WRITE,self.write_hook)
        self.active=False
    def exec_hook(self,u,pc,size,data):
        if pc==self.stop:u.emu_stop();return
        assert self.entry<=pc<self.entry+len(code)-20 or any(
            self.base+a<=pc<self.base+b for a,b in
            [(0x2B86A0,0x2B86FC),(0x279AB0,0x279B18),(0x28B570,0x28B5E0)]),hex(pc)
        self.executed+=1
        assert self.executed<1500
        if pc==self.base+0x2B86A0:
            self.calls['apply']+=1
            assert u.reg_read(UC_ARM64_REG_X0)==self.p
            assert u.reg_read(UC_ARM64_REG_X1)==self.p+0x228
            v=u.reg_read(UC_ARM64_REG_X2);a=u.reg_read(UC_ARM64_REG_X3)
            self.local=struct.unpack('<fff',u.mem_read(v,12))
            assert bytes(u.mem_read(a,12))==b'\0'*12
        elif pc==self.base+0x279AB0:self.calls['rotate']+=1
        elif pc==self.base+0x28B570:self.calls['add']+=1
    def write_hook(self,u,access,addr,size,value,data):
        if not self.active:return
        # Own 0x50 + actual native apply 0x30 + actual VecAdd 0x10.
        assert (self.top-0x90<=addr and addr+size<=self.top) or (
            self.p+0xA4<=addr and addr+size<=self.p+0xBC),(hex(addr),size)
    def run(self,name,axes=(0,63),matrix=I,cam=(0.,0.,0.,100.),dt=1.,
            pose=(100.,20.,-80.,.11,-.7,.31),fallback=False,fpcr=0,fpsr=0x15):
        self.active=False;u=self.u
        data=bytearray(b'\xCD'*0x1000)
        for row in range(3):struct.pack_into('<ffff',data,0x18+row*16,*matrix[row],123.)
        struct.pack_into('<ffffff',data,0xA4,*pose)
        u.mem_write(self.p,bytes(data));g=bytearray(0x1000)
        struct.pack_into('<f',g,0xA4,dt)
        for off,val in zip([0x14C,0x154,0x158,0x160],cam):struct.pack_into('<f',g,off,val)
        u.mem_write(self.g,bytes(g));u.mem_write(self.pad,struct.pack('<ii',*axes))
        saved={}
        for j in range(31):
            reg=globals()[f'UC_ARM64_REG_X{j}'];v=0x1357000000000000+j
            u.reg_write(reg,v)
            if 18<=j<=29:saved[reg]=v
        for j in range(32):u.reg_write(UC_ARM64_REG_Q0+j,((0x0123456789abcdef+j)<<64)|(0x9876543210fedcba+j))
        fp_saved={UC_ARM64_REG_Q0+j:u.reg_read(UC_ARM64_REG_Q0+j) for j in range(8,16)}
        u.reg_write(UC_ARM64_REG_FPCR,fpcr);u.reg_write(UC_ARM64_REG_FPSR,fpsr)
        actual_fpcr=u.reg_read(UC_ARM64_REG_FPCR);actual_fpsr=u.reg_read(UC_ARM64_REG_FPSR)
        u.reg_write(UC_ARM64_REG_SP,self.top);u.reg_write(UC_ARM64_REG_LR,self.stop)
        for reg,val in [(UC_ARM64_REG_X0,self.p),(UC_ARM64_REG_X1,self.g),
                        (UC_ARM64_REG_X2,self.pad),(UC_ARM64_REG_X3,self.base+0x2B86A0)]:u.reg_write(reg,val)
        self.calls={'apply':0,'rotate':0,'add':0};self.executed=0;self.local=None;self.active=True
        u.emu_start(self.entry,self.stop+4,count=1500);self.active=False
        assert u.reg_read(UC_ARM64_REG_PC)==self.stop,(name,'did not return')
        assert u.reg_read(UC_ARM64_REG_X0)==self.p
        assert u.reg_read(UC_ARM64_REG_SP)==self.top
        assert all(u.reg_read(r)==v for r,v in saved.items()),(name,'callee GPR/x18')
        assert all(u.reg_read(r)==v for r,v in fp_saved.items()),(name,'callee Q')
        assert u.reg_read(UC_ARM64_REG_FPCR)==actual_fpcr,(name,'FPCR')
        assert u.reg_read(UC_ARM64_REG_FPSR)==actual_fpsr,(name,'FPSR')
        after=bytes(u.mem_read(self.p,0x1000))
        assert after[:0xA4]==data[:0xA4] and after[0xBC:]==data[0xBC:],name
        assert bytes(u.mem_read(self.g,0x1000))==g
        assert bytes(u.mem_read(self.pad,8))==struct.pack('<ii',*axes)
        if fallback:
            assert self.calls=={'apply':0,'rotate':0,'add':0},(name,self.calls)
            assert after==data,(name,'fallback wrote player')
        else:
            assert self.calls=={'apply':1,'rotate':1,'add':2},(name,self.calls)
            # Independent world-space contract, not a copy of the inverse code.
            cx,cz,tx,tz=map(f32,cam);dx,dz=tx-cx,tz-cz
            cm=math.hypot(dx,dz);mag=math.hypot(*axes)
            k=30*min(max(f32(dt),0),3)/(max(mag,63)*cm)
            wx=(dx*axes[1]-dz*axes[0])*k;wz=(dz*axes[1]+dx*axes[0])*k
            got=struct.unpack_from('<ffffff',after,0xA4)
            expected=[f32(f32(pose[0])+wx),f32(pose[1]),f32(f32(pose[2])+wz)]
            for i in range(3):assert math.isclose(got[i],expected[i],abs_tol=7e-4,rel_tol=3e-6),(name,i,got,expected,self.local)
            assert after[0xB0:0xBC]==data[0xB0:0xBC],(name,'changed facing')
            assert math.hypot(got[0]-f32(pose[0]),got[2]-f32(pose[2]))<=90.001
        return {'name':name,'base':hex(self.base),'calls':self.calls,'instructions':self.executed}

results=[]
for base in (0x10000000,0x130000000):
    m=Machine(base)
    matrices=[('identity',I),('yaw',rotation(.7)),('back',rotation(-2.1)),
              ('pitch_roll',rotation(.7,.4,-.3)),
              ('scale',[[.5,0,0],[0,1.2,0],[0,0,2.]]),
              ('shear',[[1,.2,.1],[.1,1,-.3],[.2,.1,1.]]),
              ('reflection',[[-1,0,0],[0,1,0],[0,0,1]]),
              ('rotated_scale',matmul(rotation(-.4,.3,.5),[[.7,0,0],[0,1.3,0],[0,0,1.7]]))]
    dirs=[(0,63),(63,63),(63,0),(63,-63),(0,-63),(-63,-63),(-63,0),(-63,63)]
    for n,r in matrices:
        for yaw in (0.,.8,-2.7):
            cam=(3.,-7.,3.+100*math.sin(yaw),-7.+100*math.cos(yaw))
            for axes in dirs:results.append(m.run(f'{n}/yaw{yaw}/axes{axes}',axes=axes,matrix=r,cam=cam))
    for axes in [(0,0),(0,30),(18,24),(-18,-24)]:results.append(m.run(f'deadzone{axes}',axes=axes,fallback=True))
    for axes in [(0,31),(1,30),(45,45),(0,62),(0,64),(0,127),(2147483647,-2147483648)]:results.append(m.run(f'amplitude{axes}',axes=axes))
    for dt in [0.,-1.,-0.,float('nan'),float('inf'),-float('inf')]:results.append(m.run(f'dt_fallback{dt}',dt=dt,fallback=True))
    for dt in [.01,.5,1.,2.,3.,4.,100.]:results.append(m.run(f'dt{dt}',dt=dt,axes=(63,63),matrix=rotation(.5,.2,.3)))
    for mode in [0,0x400000,0x800000,0xC00000,0x1000000,0x2000000,0x3000000]:
        results.append(m.run(f'fpstate{mode:X}',axes=(-63,44),fpcr=mode,fpsr=0x0800009F,matrix=rotation(.8,.2,-.3)))
    for cam in [(0,0,0,0),(0,0,0,.00005),(1,1,1,1)]:results.append(m.run(f'camera_zero{cam}',cam=cam,fallback=True))
    for cam in [(0,0,0,.001),(0,0,1e8,-1e8),(3,2,-9999,6543)]:results.append(m.run(f'camera_finite{cam}',cam=cam))
    for i in range(4):
        for v in [float('nan'),float('inf'),-float('inf')]:
            cam=[0.,0.,0.,100.];cam[i]=v
            results.append(m.run(f'camera_invalid{i}/{v}',cam=cam,fallback=True))
    for i in range(9):
        for v in [float('nan'),float('inf'),-float('inf')]:
            r=[list(row) for row in I];r[i//3][i%3]=v
            results.append(m.run(f'matrix_invalid{i}/{v}',matrix=r,fallback=True))
    for name,r in [('zero',[[0,0,0]]*3),('singular',[[1,1,0],[2,2,0],[0,0,1]]),
                   ('det_tiny',[[.00001,0,0],[0,1,0],[0,0,1]]),
                   ('element_bound',[[4.01,0,0],[0,1,0],[0,0,1]]),
                   ('local_bound',[[.001,0,0],[0,1,0],[0,0,1]])]:
        results.append(m.run(f'matrix_fallback_{name}',matrix=r,axes=(63,0),fallback=True))
    for i in range(6):
        for v in [float('nan'),float('inf'),-float('inf')]:
            p=[100.,20.,-80.,.11,-.7,.31];p[i]=v
            results.append(m.run(f'pose_invalid{i}/{v}',pose=p,fallback=True))
    # Nonzero initial angles are immutable; upside-down or mirrored roots invert correctly.
    results.append(m.run('root_upside_down',matrix=rotation(1.2,math.pi,0),axes=(43,-51)))
summary={'passed':len(results),'code_bytes':len(code),'code_sha256':hashlib.sha256(code).hexdigest(),
         'source_sha256':hashlib.sha256(original).hexdigest(),
         'native_functions_executed':['0x2B86A0','0x279AB0','0x28B570'],
         'native_stubs':False,'bases':['0x10000000','0x130000000'],
         'max_instructions':max(r['instructions'] for r in results),
         'limits':['No engine collision/animation execution or hardware validation',
                   'World-to-metre conversion and native walk-speed equivalence unproven'],
         'cases':results}
(ROOT/'aim-movement-test-results.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps({k:v for k,v in summary.items() if k!='cases'},indent=2))
