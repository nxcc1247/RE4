"""Execute both handgun-only redirects at two module bases, checking full register transparency."""
from pathlib import Path
import importlib.util,json,struct
P=Path(__file__).resolve().parent
sp=importlib.util.spec_from_file_location('ret',P.parent/'crm-p4-r2-fix/tests/retain_effects.py');m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m)
bundle=Path('D:/CodexWork/RE4DS/candidate-ds2-02');pkg=m.package(bundle)
layout=json.loads((bundle/'layout.json').read_bytes());rows=[]
for base in (0x100000000,0x7100000000):
 sim=m.WallRun(pkg,base);u=sim.u
 for helper,state_reg,cont,deny in [('ds2_first_manual',21,0x4e2d08,0x4fb264),('ds2_warm_manual',20,0x5331a8,0x542b68)]:
  for manual,ticket,capture in [(0,0,5),(1,0,5),(1,5,5),(1,5,6),(0,5,6)]:
   for flags in (0,0xa0000000,0xf0000000):
    expected={n:0xbeef0000+n for n in range(31)};expected[8]=manual;expected[state_reg]=sim.p
    for n,v in expected.items():u.reg_write(m.reg(n),v)
    u.reg_write(m.ar.UC_ARM64_REG_SP,sim.stack);u.reg_write(m.ar.UC_ARM64_REG_NZCV,flags)
    u.mem_write(base+0xb2cf60,struct.pack('<I',ticket));u.mem_write(sim.p+0x1c,struct.pack('<I',capture))
    destination=cont if not manual or ticket and ticket==capture else deny
    u.emu_start(base+layout['symbols'][helper],base+destination,count=1000)
    assert u.reg_read(m.ar.UC_ARM64_REG_PC)==base+destination
    assert all(u.reg_read(m.reg(n))==v for n,v in expected.items()),(helper,manual,ticket,capture)
    assert u.reg_read(m.ar.UC_ARM64_REG_SP)==sim.stack and u.reg_read(m.ar.UC_ARM64_REG_NZCV)==flags
    rows.append(dict(base=hex(base),helper=helper,manual=manual,ticket=ticket,capture=capture,flags=hex(flags),destination=hex(destination)))
(P/'evidence/handgun-scope.json').write_text(json.dumps(dict(passed=True,modules=pkg.meta,rows=rows),indent=2)+'\n')
print('passed',len(rows),'handgun scope and ABI cases')
