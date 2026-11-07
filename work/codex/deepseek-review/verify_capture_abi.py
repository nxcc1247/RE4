"""Execute the candidate capture hook and verify register and packed-lane contracts."""
import json
import struct
import sys
from pathlib import Path
sys.dont_write_bytecode = True
sys.path[:0] = [r'D:\RE4\work\codex\pydeps', r'D:\RE4\work\codex\crm-p4-r2-fix\tests']
from actual_npad_poll import RealPoll, release, W, R
ROOT = Path(__file__).resolve().parent
build = Path(sys.argv[1])
symbols = json.loads((build/'main-symbols.json').read_bytes())
count = 0
for base, rtld in [(0x7100000000,0x7000000000),(0x100000000,0x180000000)]:
    model = RealPoll(release,W,address=base,rtld=rtld)
    model.setup(False, ROOT/'fixture-package')
    for repeat in (False,True):
        for axes in [(-32768,32767,-32768,32767),(32767,-32768,32767,-32768),(0,0,0,0)]:
            model.seed_registers()
            model.put(base+0xb2cc00,'Q', model.nnout if repeat else 0)
            model.u.mem_write(model.nn+0x10,struct.pack('<4i',*axes))
            model.u.reg_write(R.UC_ARM64_REG_X20,model.nnout)
            model.u.reg_write(R.UC_ARM64_REG_X22,model.nn)
            for reg,value in zip((R.UC_ARM64_REG_X26,R.UC_ARM64_REG_X28,R.UC_ARM64_REG_X27,R.UC_ARM64_REG_X8),axes):
                model.u.reg_write(reg,0xdeadbeef00000000|(value&0xffffffff))
            model.u.reg_write(R.UC_ARM64_REG_LR,model.ret)
            regs=[getattr(R,f'UC_ARM64_REG_X{i}') for i in range(31)]
            regs += [getattr(R,f'UC_ARM64_REG_Q{i}') for i in range(32)]
            regs += [R.UC_ARM64_REG_SP,R.UC_ARM64_REG_NZCV,R.UC_ARM64_REG_FPCR,R.UC_ARM64_REG_FPSR]
            before=[model.u.reg_read(r) for r in regs]
            model.bounded(symbols['omni_hid_capture'],model.ret-base)
            assert before == [model.u.reg_read(r) for r in regs], 'register preservation'
            left=struct.unpack('<2i',model.u.mem_read(base+0xb2cc08,8))
            right=struct.unpack('<2i',model.u.mem_read(base+0xb2ccc8,8))
            assert left+right==axes,(left,right,axes)
            assert model.get(model.nnout+0xc,'h')==axes[0]
            assert model.get(base+0xb2cc00,'Q')==model.nnout
            count+=1
result={'passed':True,'cases':count,'checks':['GPR/FP/SP/LR/NZCV/FPCR/FPSR preservation','signed packing with poisoned high halves','original STRH and owner publication']}
(ROOT/'capture-abi-results.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result))
