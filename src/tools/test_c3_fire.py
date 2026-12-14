"""Real-byte checks for the candidate-C fire bridge and its freshness gate.

Usage: test_c3_fire.py <candidate-3/candidate/base> <module/subsdk1>
"""
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, r'D:\CodexWork\ns版生化危机4现代操作\work\codex\pydeps')
import patchdiff as pd
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import (
    UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X8, UC_ARM64_REG_X20,
    UC_ARM64_REG_LR, UC_ARM64_REG_SP, UC_ARM64_REG_PC,
)

MAIN, MOD = 0x100000000, 0x100000000 + 0x23B8000
STACK, OWNER = 0x400000000, 0x500000000
STOP = 0x600000000
STATE, EPOCH = MAIN + 0xB2CD20, MAIN + 0xB2C7E0
BRIDGE = MOD + 0x5FC
FAILS = []


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  {detail}' if detail and not ok else ''))
    if not ok:
        FAILS.append(name)


class M:
    def __init__(self, base, module):
        self.uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.uc.mem_map(MAIN, 0x1300000)
        self.uc.mem_map(MOD, 0x100000)
        self.uc.mem_map(STACK, 0x100000)
        self.uc.mem_map(OWNER, 0x10000)
        self.uc.mem_map(STOP, 0x1000)
        self.main = bytes(pd.apply('main', base))
        self.uc.mem_write(MAIN, self.main)
        nso = Path(module).read_bytes()
        off, _, size = struct.unpack_from('<III', nso, 0x10)
        self.uc.mem_write(MOD, nso[off:off + size])
        self.uc.mem_write(MOD + 0x7198, MAIN.to_bytes(8, 'little'))   # g_main_base
        self.uc.mem_write(MOD + 0x71A0, (1).to_bytes(4, 'little'))    # g_main_ok
        self.uc.reg_write(UC_ARM64_REG_SP, STACK + 0x80000)

    def w(self, a, b):
        self.uc.mem_write(a, b)

    def ww(self, a, v):
        self.uc.mem_write(a, int(v).to_bytes(4, 'little'))

    def rw(self, a):
        return struct.unpack('<I', self.uc.mem_read(a, 4))[0]

    def call(self, pc, stop, x0=OWNER, x1=1):
        self.uc.reg_write(UC_ARM64_REG_X0, x0)
        self.uc.reg_write(UC_ARM64_REG_X1, x1)
        self.uc.reg_write(UC_ARM64_REG_LR, stop)
        self.uc.emu_start(pc, stop, count=2000)
        assert self.uc.reg_read(UC_ARM64_REG_PC) == stop


def main():
    base = Path(sys.argv[1]).resolve()
    module = Path(sys.argv[2]).resolve()
    m = M(base, module)

    # The patched main entry must branch to the module bridge.
    word = struct.unpack_from('<I', m.main, 0x655FB0)[0]
    check('main+0x655fb0 is a b to the module bridge', (word & 0xFC000000) == 0x14000000,
          hex(word))
    check('module bridge symbol is reachable', (word & 0x3FFFFFF) * 4 + 0x655FB0 == BRIDGE - MAIN,
          f'{hex(word)} target={hex((word & 0x3FFFFFF) * 4 + 0x655FB0)} want={hex(BRIDGE-MAIN)}')

    # Real gate bytes: +0xAC current epoch continues to the solve; zero goes to fire-done.
    m.ww(STATE + 0xAC, 0x1234)
    m.uc.reg_write(UC_ARM64_REG_X20, STATE)
    m.uc.reg_write(UC_ARM64_REG_X8, 0x1234)
    m.call(MAIN + 0x5542E4, MAIN + 0x554A24, x0=0, x1=0)
    check('fresh +0xAC passes the real 0x5542e4 gate', True)
    m.ww(STATE + 0xAC, 0)
    m.uc.reg_write(UC_ARM64_REG_X20, STATE)
    m.call(MAIN + 0x5542E4, MAIN + 0x5597A8, x0=0, x1=0)
    check('zero +0xAC still takes the real fire-done branch', True)

    # Bridge stamps the epoch, calls r8_fire_pose, and does not call the fallback when it ran.
    m.ww(STATE + 0xAC, 0)
    m.ww(STATE + 0x6C, 0)
    m.ww(EPOCH, 0x2222)
    calls = []
    m.uc.hook_add(UC_HOOK_CODE, lambda uc, addr, size, _:
                  (calls.append(('fire', addr)),
                   m.ww(STATE + 0x6C, 1),
                   uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))),
                  begin=MAIN + 0x54FF34, end=MAIN + 0x54FF34)
    fb = []
    m.uc.hook_add(UC_HOOK_CODE, lambda uc, addr, size, _:
                  (fb.append(addr), uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))),
                  begin=MAIN + 0x4FC914, end=MAIN + 0x4FC914)
    m.call(BRIDGE, STOP, x0=OWNER, x1=1)
    check('bridge stamps current epoch into +0xAC', m.rw(STATE + 0xAC) == 0x2222, hex(m.rw(STATE + 0xAC)))
    check('bridge called r8_fire_pose and skipped fallback', calls and not fb, str((calls, fb)))

    # If the solve fails (+0x6C stays 0), the original fallback still runs. Use a fresh
    # machine so the successful-fire hook above is not still installed at r8_fire_pose.
    m2 = M(base, module)
    m2.ww(STATE + 0xAC, 0)
    m2.ww(STATE + 0x6C, 0)
    m2.ww(EPOCH, 0x3333)
    fb2 = []
    m2.uc.hook_add(UC_HOOK_CODE, lambda uc, addr, size, _:
                   uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR)),
                   begin=MAIN + 0x54FF34, end=MAIN + 0x54FF34)
    m2.uc.hook_add(UC_HOOK_CODE, lambda uc, addr, size, _:
                   (fb2.append(addr), uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))),
                   begin=MAIN + 0x4FC914, end=MAIN + 0x4FC914)
    m2.call(BRIDGE, STOP, x0=OWNER, x1=2)
    check('bridge still falls back when fire pose did not run',
          m2.rw(STATE + 0xAC) == 0x3333 and bool(fb2), str((m2.rw(STATE + 0xAC), fb2)))

    print('RESULT', 'FAIL ' + str(FAILS) if FAILS else 'ALL PASS')
    sys.exit(1 if FAILS else 0)


if __name__ == '__main__':
    main()
