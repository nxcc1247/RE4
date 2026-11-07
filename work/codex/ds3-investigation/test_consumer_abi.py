"""Execute the actual linked IPS at both FCV loads, with ASLR and full register checks."""
import argparse, importlib.util, json, math, struct
from pathlib import Path
HERE=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('ret',HERE.parent/'crm-p4-r2-fix/tests/retain_effects.py')
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
from unicorn import arm64_const as r
pack=lambda f,*v:struct.pack('<'+f,*v)
reg=lambda n:getattr(r,'UC_ARM64_REG_X'+str(n))
qreg=lambda n:getattr(r,'UC_ARM64_REG_Q'+str(n))
ap=argparse.ArgumentParser();ap.add_argument('bundle',type=Path);a=ap.parse_args()
pkg=m.package(a.bundle);results=[]
for base in (0x100000000,0x7100000000):
    u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);u.mem_map(base,0x2000000)
    u.mem_write(base,pkg.patched['main'])
    actor=base+0x1800000;ctx=base+0x1810000;control=base+0x1820000
    g=base+0x1830000;stack=base+0x1f00000
    def put(addr,fmt,*vals):u.mem_write(addr,pack(fmt,*vals))
    for pc in (0x2b7e38,0x2b7ec4):
        for case in ('capture-up','capture-down','active-up','active-down','no-ticket','stale-ticket',
                     'foreign-owner','wrong-state','foreign-control','no-context','quiet','new-ticket',
                     'finished','reverse','nan-input'):
            for flags in (0,0xa0000000):
                u.mem_write(base+0xb2c000,bytes(0x1000))
                u.mem_write(actor,bytes(0x1000));u.mem_write(ctx,bytes(0x1000))
                put(base+0xb2cf60,'I',0 if case=='no-ticket' else 5)
                put(base+0xb2cd20,'Q',actor+8 if case=='foreign-owner' else actor)
                put(base+0xb2cd3c,'I',6 if case=='stale-ticket' else 5)
                put(base+0xb2cd38,'I',3 if case=='quiet' else 4)
                put(base+0xb2cd6c,'I',1)
                put(actor+0x114,'4B',0,3 if case=='wrong-state' else 6,1,4)
                put(actor+0x320,'Q',0 if case=='no-context' else ctx)
                put(base+0xb27dc0,'Q',control);put(control,'Q',actor+8 if case=='foreign-control' else actor)
                put(base+0xb1ae08,'Q',g);put(g+0xa4,'f',1.)
                sign=-1 if case.endswith('down') else 1
                active=case.startswith('active') or case in ('finished','reverse')
                value=.25 if active else .185
                put(ctx+0xe4,'f',value);put(control+8,'f',sign*value)
                age=8. if case=='finished' else 0. if active else -1.
                backlog=(-.2 if case=='reverse' else sign*.2) if active else 0.
                put(base+0xb2cff0,'Ifff',0 if case=='new-ticket' else 5,1. if active else 14.,backlog,age)
                put(actor+0x2fc,'f',2. if active else 0.)
                put(base+0xb2c7e0,'I',2);put(base+0xb2cf64,'I',1)
                if case=='nan-input':put(ctx+0xe4,'I',0x7fc12345)
                for n in range(31):u.reg_write(reg(n),0xbeef0000+n)
                u.reg_write(reg(19),actor);u.reg_write(reg(1),ctx);u.reg_write(reg(8),ctx)
                for n in range(32):u.reg_write(qreg(n),((0x123456789abcdef0+n)<<64)|(0xfedcba9876543210+n))
                u.reg_write(r.UC_ARM64_REG_SP,stack)
                u.reg_write(r.UC_ARM64_REG_NZCV,flags);u.reg_write(r.UC_ARM64_REG_FPSR,0x8000011)
                before=[u.reg_read(reg(n)) for n in range(31)]
                vectors=[u.reg_read(qreg(n)) for n in range(32)]
                fpsr=u.reg_read(r.UC_ARM64_REG_FPSR)
                original=bytes(u.mem_read(ctx+0xe4,4))
                u.emu_start(base+pc,base+pc+4,count=3000)
                assert u.reg_read(r.UC_ARM64_REG_PC)==base+pc+4,(case,'did not resume')
                assert before==[u.reg_read(reg(n)) for n in range(31)],(case,'GPR')
                assert vectors[1:]==[u.reg_read(qreg(n)) for n in range(1,32)],(case,'SIMD')
                assert u.reg_read(r.UC_ARM64_REG_SP)==stack and u.reg_read(r.UC_ARM64_REG_NZCV)==flags
                assert u.reg_read(r.UC_ARM64_REG_FPSR)==fpsr
                assert bytes(u.mem_read(ctx+0xe4,4))==original,'native weight memory changed'
                output=u.reg_read(qreg(0));assert output>>32==0
                if case.startswith('capture'):
                    assert output in (0,0x80000000),(case,hex(output))
                elif case.startswith('active'):
                    observed=struct.unpack('<f',pack('I',output))[0]
                    assert abs(observed-(.25-.2*(1-(1/8)**2*(3-2/8))))<1e-7,(case,observed)
                else:
                    assert output==struct.unpack('<I',original)[0],(case,hex(output))
                results.append(dict(base=hex(base),site=hex(pc),case=case,flags=hex(flags),output=hex(output)))
report=dict(passed=True,count=len(results),bundle=str(a.bundle),modules=pkg.meta,rows=results)
(HERE/'consumer-abi.json').write_text(json.dumps(report,indent=2)+'\n')
print('Passed',len(results),'actual-IPS scope, ASLR and register cases')
