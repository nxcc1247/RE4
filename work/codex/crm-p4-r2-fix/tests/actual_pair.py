"""Check the candidate's actual ARM64 comparison against the measured native axis grid."""
from pathlib import Path
import argparse
import json
import struct
import sys
sys.dont_write_bytecode=True
ROOT=Path("D:/RE4")
sys.path[:0]=[str(ROOT/"tools"),str(ROOT/"work/codex/pydeps")]
from ips_patch import parse_ips
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM
from unicorn import arm64_const as r

def packed(pair):
    a,b=pair
    return int.from_bytes(struct.pack("<ii",a,b),"little")
def run(candidate,grid):
    symbols=json.loads((candidate/"layout.json").read_bytes())["symbols"]
    modules=json.loads((candidate/"manifest.json").read_bytes())["modules"]
    main=next(m for m in modules if m["name"]=="main")
    flat=bytearray((ROOT/"game/main_102_flat.bin").read_bytes()[:0x656000])
    _,records=parse_ips((candidate/main["patch_file"]).read_bytes())
    for off,body in records:
        pos=off-0x100
        if pos<len(flat):
            flat[pos:pos+len(body)]=body
    observed=json.loads(grid.read_bytes())
    cases=[(x["raw"],x["mid"],0) for x in observed]
    cases.extend([((32767,0),(0,0),1),((0,0),(0,63),1),
                  ((-32767,0),(63,0),1),((0,32767),(0,-63),1),
                  ((-999,1023),(0,0),0),((0,-32768),(0,-63),0)])
    for base in (0x7100000000,0x100000000):
        cpu=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
        cpu.mem_map(base,len(flat));cpu.mem_write(base,bytes(flat))
        stop=base+len(flat)-4
        for raw,mapped,expected in cases:
            cpu.reg_write(r.UC_ARM64_REG_X0,packed(raw));cpu.reg_write(r.UC_ARM64_REG_X1,packed(mapped))
            cpu.reg_write(r.UC_ARM64_REG_LR,stop)
            cpu.emu_start(base+symbols["r2_check_pair"],stop,count=300)
            if cpu.reg_read(r.UC_ARM64_REG_PC)!=stop or cpu.reg_read(r.UC_ARM64_REG_X0)!=expected:
                raise ValueError((raw,mapped,expected))
    print(f"{len(observed)} measured native samples + 6 boundary cases, two load addresses: passed")
if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("candidate",type=Path);cli.add_argument("grid",type=Path)
    args=cli.parse_args();run(args.candidate,args.grid)
