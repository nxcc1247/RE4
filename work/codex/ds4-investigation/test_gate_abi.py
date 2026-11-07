"""Actual IPS gate/continuation, full ABI and private-input memory scope."""
import importlib.util,json,struct,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('ret',HERE.parent/'crm-p4-r2-fix/tests/retain_effects.py')
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM
from unicorn import arm64_const as r
BUNDLE=Path('D:/CodexWork/RE4DS/candidate-ds4-01');pkg=m.package(BUNDLE)
reg=lambda n:getattr(r,'UC_ARM64_REG_X'+str(n))
qreg=lambda n:getattr(r,'UC_ARM64_REG_Q'+str(n))
cases=[('raise0',[0,6,0,0],True),('raise3',[0,6,0,3],True),('tail',[0,6,1,4],True),
       ('ready0',[0,6,1,0],False),('ready1',[0,6,1,1],False),('reload',[0,6,4,1],False),
       ('fire',[0,6,2,0],False),('walk',[0,0,0,0],False),('raise4',[0,6,0,4],False)]
for n in ('no-actor','no-ticket','stale-ticket','other-owner','released','foreign-native','before-time','nan-time','inf-time','native-done'):
    cases.append((n,[0,6,1,4],n not in ('no-actor','no-ticket','stale-ticket','other-owner','released')))
rows=[]
for base in (0x100000000,0x7100000000):
    u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);u.mem_map(base,0x2000000);u.mem_write(base,pkg.patched['main'])
    actor=base+0x1800000;stack=base+0x1f00000;stop=base+0x1f01000
    def put(addr,fmt,*x):u.mem_write(addr,struct.pack('<'+fmt,*x))
    for case,state,locked in cases:
      for site in (0x508a88,0x2b5a68,0x31dc74):
       for flags in (0,0xa0000000):
        u.mem_write(base+0xb2c000,bytes(0x1000));u.mem_write(actor,bytes(0x1000))
        put(base+0x113b398,'Q',0 if case=='no-actor' else actor)
        put(base+0xb2cd20,'Q',actor+8 if case=='other-owner' else actor)
        put(base+0xb2cf60,'I',0 if case=='no-ticket' else 12)
        put(base+0xb2cd3c,'I',13 if case=='stale-ticket' else 12)
        put(base+0x124ec50,'Q',0 if case=='released' else 16)
        put(actor+0x114,'4B',*state)
        clip=6.99 if case=='before-time' else float('nan') if case=='nan-time' else float('inf') if case=='inf-time' else 7.
        put(actor+0x2fc,'f',clip)
        put(base+0xb2c7b0,'4i',800,-900,63,-63)
        before_mem=bytes(u.mem_read(base+0xb2c000,0x1000))
        for n in range(31):u.reg_write(reg(n),0xabc000001000+n)
        u.reg_write(reg(0),1 if case=='native-done' else 0 if site==0x31dc74 else 0x123400000002)
        u.reg_write(reg(19),actor+8 if case=='foreign-native' else actor);u.reg_write(reg(30),stop)
        for n in range(32):u.reg_write(qreg(n),(0x123456789abcdef0<<64)|0xfedcba9876543200+n)
        u.reg_write(r.UC_ARM64_REG_SP,stack);u.reg_write(r.UC_ARM64_REG_NZCV,flags);u.reg_write(r.UC_ARM64_REG_FPSR,0x8000011)
        gpr=[u.reg_read(reg(n)) for n in range(31)];vec=[u.reg_read(qreg(n)) for n in range(32)]
        if site==0x508a88:target=base+site+4;gpr[8]=base+0xb2c000;expected_sp=stack
        elif site==0x2b5a68:
            target=stop if locked else base+site+4;expected_sp=stack if locked else stack-16
            if locked:gpr[0]=0;vec[0]=vec[1]=0
        else:
            done=case=='native-done' or (locked and case not in ('foreign-native','before-time','nan-time','inf-time'))
            target=base+(0x31dc90 if done else 0x31dc78);expected_sp=stack
        u.emu_start(base+site,target,count=2000)
        assert u.reg_read(r.UC_ARM64_REG_PC)==target,(case,site,'continuation')
        assert gpr==[u.reg_read(reg(n)) for n in range(31)],(case,site,'GPR')
        assert vec==[u.reg_read(qreg(n)) for n in range(32)],(case,site,'SIMD')
        assert u.reg_read(r.UC_ARM64_REG_SP)==expected_sp and u.reg_read(r.UC_ARM64_REG_NZCV)==flags
        assert u.reg_read(r.UC_ARM64_REG_FPSR)==0x8000011
        after=bytearray(before_mem)
        if site==0x508a88 and locked:after[0x7b8:0x7c0]=bytes(8)
        assert bytes(u.mem_read(base+0xb2c000,0x1000))==after,(case,site,'private memory')
        assert u.mem_read(actor+0x114,4)==bytes(state)
        rows.append(dict(case=case,site=hex(site),base=hex(base),flags=hex(flags),locked=locked,continuation=hex(target-base)))
report=dict(passed=True,count=len(rows),manifest_sha256=hashlib.sha256((BUNDLE/'manifest.json').read_bytes()).hexdigest(),modules=pkg.meta,rows=rows)
(HERE/'gate-abi.json').write_text(json.dumps(report,indent=2)+'\n')
print('Passed',len(rows),'actual IPS ABI/scope/ASLR cases')
