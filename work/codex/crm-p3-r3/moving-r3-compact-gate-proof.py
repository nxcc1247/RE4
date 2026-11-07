"""Independent 8-byte crm_gate predicate saving; does not edit shared code."""
import json,sys
from pathlib import Path
sys.path.insert(0,r'D:\RE4\work\codex\pydeps')
from keystone import Ks,KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM
from unicorn.arm64_const import *
ROOT=Path(__file__).resolve().parent
old='''ldrb w2,[x0,#0x114]
cbnz w2,fail
ldrb w2,[x0,#0x115]
cmp w2,#3
b.hi fail'''
new='''ldrh w2,[x0,#0x114]
bic w2,w2,#0x300
cbnz w2,fail'''
tail='\nmov w0,#1\nret\nfail:\nmov w0,#0\nret'
ks=Ks(KS_ARCH_ARM64,KS_MODE_LITTLE_ENDIAN)
u=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
u.mem_map(0x100000,0x4000)
for off,text in [(0,old),(0x1000,new)]:u.mem_write(0x100000+off,bytes(ks.asm(text+tail,addr=0x100000+off)[0]))
for state in range(65536):
    u.mem_write(0x102114,state.to_bytes(2,'little'))
    got=[]
    for pc in (0x100000,0x101000):
        u.reg_write(UC_ARM64_REG_X0,0x102000);u.reg_write(UC_ARM64_REG_LR,0x103000)
        u.emu_start(pc,0x103000,count=20)
        assert u.reg_read(UC_ARM64_REG_PC)==0x103000
        got.append(u.reg_read(UC_ARM64_REG_X0))
    expected=int((state&255)==0 and (state>>8)<=3)
    assert got==[expected,expected],(state,got)
out={'status':'PASS','all_u16_main_move_cases':65536,'native_instruction_pairs':65536,
     'bytes_saved':8,'old':old,'new':new,
     'contract':'Same pass/fail for all P114/P115 byte pairs. x2 and NZCV remain permitted gate scratch.',
     'no_shared_mutations':True}
(ROOT/'moving-r3-compact-gate-proof.json').write_text(json.dumps(out,indent=2)+'\n')
(ROOT/'moving-r3-compact-gate-candidate.S').write_text('// Replace ONLY the five initial main/move instructions of crm_gate.\n'+new.replace('fail','crm_gate_fail')+'\n')
print(json.dumps(out,indent=2))
