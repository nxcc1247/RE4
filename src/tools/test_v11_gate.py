"""Execute the C4 knife patches on the real images and real module layout.

This runs r6_weapon_intent (main+0x336f58) and aim_gate (main+0x1CC0000+0x3418f8) in
Unicorn, maps the module at main+0x23B8000, and exercises the phase-0 trampoline. It is an
instruction-level regression, not a game simulation.

Usage: test_v11_gate.py <build dir with the four IPS>
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, r'D:\CodexWork\ns版生化危机4现代操作\work\codex\pydeps')
import patchdiff as pd
import elf2nso
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
from unicorn.arm64_const import (
    UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X11,
    UC_ARM64_REG_LR, UC_ARM64_REG_SP, UC_ARM64_REG_PC,
)

MAIN, SUB, MOD = 0x100000000, 0x100000000 + 0x1CC0000, 0x100000000 + 0x23B8000
STACK, P, GUN, G = 0x300000000, 0x400000000, 0x400010000, 0x400020000
STOP1, STOP2 = 0x500000000, 0x500000010
KNIFE, GUNSTATE = 0x0B, 0x06
HANDGUN, SHOTGUN, MACHINE, RIFLE_A, RIFLE_B = 0x31CC60, 0x3351A0, 0x3270F0, 0x332CC0, 0x333DF0
FAILS = []


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  {detail}' if detail and not ok else ''))
    if not ok:
        FAILS.append(name)


class Machine:
    def __init__(self, build):
        self.main = bytes(pd.apply('main', build))
        self.sub = bytes(pd.apply('subsdk0', build))
        self.uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.uc.mem_map(MAIN, 0x1300000)
        self.uc.mem_map(SUB, 0x600000)
        self.uc.mem_map(MOD, 0x100000)
        self.uc.mem_map(STACK, 0x100000)
        for a, n in ((P, 0x10000), (GUN, 0x10000), (G, 0x10000)):
            self.uc.mem_map(a, n)
        self.w(MAIN, self.main)
        self.w(SUB, self.sub)
        me = build.parent / 'module' / 'subsdk1.elf'
        if me.exists():
            loads, _ = elf2nso.load_segments(me.read_bytes())
            for v, _, data, _ in loads:
                self.w(MOD + v, data)
        # Native knife-held predicate: pretend the blade is active.
        self.w(MAIN + 0x338330, bytes.fromhex('200080d2c0035fd6'))   # mov x0,#1; ret

    def w(self, a, data):
        self.uc.mem_write(a, data)

    def r(self, a, n=4):
        return self.uc.mem_read(a, n)

    def wq(self, a, v):
        self.w(a, int(v).to_bytes(8, 'little'))

    def ww(self, a, v):
        self.w(a, int(v).to_bytes(4, 'little'))

    def reset(self):
        for a, n in ((P, 0x10000), (GUN, 0x10000), (G, 0x10000)):
            self.w(a, bytes(n))
        for a in (0xB1AE08, 0x124EC50, 0x124EC48, 0x113B398, 0x1265A28):
            self.wq(MAIN + a, 0)
        self.w(MAIN + 0x113176C, b'\x00')
        self.w(SUB + 0x3418E8, bytes.fromhex('60901414' * 1))  # not used by this path
        self.uc.reg_write(UC_ARM64_REG_SP, STACK + 0x80000)

    def setup(self, move, phase, sub, handler=HANDGUN, mode=10, keys=0x10, state=None, cam_ok=True):
        self.reset()
        state = (0x00 if move == KNIFE else 0x00)
        self.w(P + 0x114, bytes((0, move, phase, sub)))
        self.wq(P + 0x938, GUN)
        self.wq(GUN + 0x38, MAIN + handler)      # runtime controllers are absolute pointers
        self.w(GUN + 0x4E, b'\x00')
        self.wq(MAIN + 0x1265A28, MAIN + handler)
        self.wq(MAIN + 0x124EC50, keys)
        self.wq(MAIN + 0x124EC48, keys)
        self.w(MAIN + 0x113176C, bytes((mode,)))
        self.wq(MAIN + 0x113B398, P)
        self.wq(MAIN + 0xB1AE08, G)
        self.w(P + 0x114, bytes((0, move, phase, sub)))
        self.w(P + 0x352, (0x300).to_bytes(2, 'little'))
        self.ww(P + 0x348, 0x1000)
        self.ww(P + 0x544, 0)
        self.ww(G + 0x1A8, 0)
        if cam_ok:
            self.w(G + 0x5090, bytes(16))

    def call(self, pc, stop, regs):
        for r, v in regs.items():
            self.uc.reg_write(r, v)
        self.uc.reg_write(UC_ARM64_REG_LR, stop)
        self.uc.emu_start(pc, stop, count=4000)
        assert self.uc.reg_read(UC_ARM64_REG_PC) == stop, hex(self.uc.reg_read(UC_ARM64_REG_PC))

    def intent(self):
        self.call(MAIN + 0x336F58, STOP1, {UC_ARM64_REG_X2: P})
        return self.uc.reg_read(UC_ARM64_REG_X11) & 0xFFFFFFFF

    def gate(self, w0):
        self.call(SUB + 0x3418F8, STOP2, {UC_ARM64_REG_X0: w0, UC_ARM64_REG_X1: MAIN, UC_ARM64_REG_X2: P})
        return self.uc.reg_read(UC_ARM64_REG_X0)


def main():
    build = Path(sys.argv[1]).resolve()
    m = Machine(build)

    # 1. classifier: knife phases 0..2 and substates 0..4 are recognised; 3/5 are not.
    for phase in range(3):
        for sub in range(5):
            m.setup(KNIFE, phase, sub)
            got = m.intent()
            check(f'knife intent phase {phase} sub {sub}', got == 2, hex(got))
        m.setup(KNIFE, phase, 5)
        check(f'knife intent phase {phase} sub 5 rejected', m.intent() == 0)
    for sub in range(5):
        m.setup(KNIFE, 3, sub)
        check(f'knife attack phase 3 sub {sub} stays outside', m.intent() == 0)

    # 2. aim_gate is untouched: ready phase1 sub0..4 moves (sub4 via its existing special),
    #    attack phase2 sub0/1 moves, phase2 sub2..4 stays native, raise stays pointer-only.
    for sub in (0, 1, 4):
        m.setup(KNIFE, 1, sub)
        check(f'knife move ready sub {sub}', m.gate(1) == P)
    for sub in (2, 3):
        m.setup(KNIFE, 1, sub)
        check(f'knife ready sub {sub} stays native (not in raw states)', m.gate(1) == 0)
    for sub in (0, 1):
        m.setup(KNIFE, 2, sub)
        check(f'knife move phase 2 sub {sub}', m.gate(1) == P)
    for sub in (2, 3, 4):
        m.setup(KNIFE, 2, sub)
        check(f'knife attack phase 2 sub {sub} stays native', m.gate(1) == 0)
    # 3. phase-0 trampoline: knife movement is allowed only for P+0x115==0x0B;
    #    the original pointer path w0==2/sub<=3 is preserved; non-knife movement fails.
    for sub in range(5):
        m.setup(KNIFE, 0, sub)
        check(f'knife phase0 sub {sub} moves', m.gate(1) == P)
    for sub in range(4):
        m.setup(KNIFE, 0, sub)
        check(f'knife phase0 pointer sub {sub}', m.gate(2) == P)
    m.setup(KNIFE, 0, 4)
    check('knife phase0 pointer sub 4 still fails', m.gate(2) == 0)
    m.setup(KNIFE, 0, 5)
    check('knife phase0 sub 5 rejected', m.gate(1) == 0)
    m.setup(GUNSTATE, 0, 0, handler=HANDGUN)
    check('handgun phase0 movement stays native', m.gate(1) == 0)

    # 3. ordinary gun behaviour is unchanged: ready phase 1 sub 0..1 moves, phase 3 does not
    #    become a knife state in the classifier (it is still a gun intent).
    for sub in (0, 1):
        m.setup(GUNSTATE, 1, sub, handler=HANDGUN)
        check(f'handgun ready sub {sub} still moves', m.intent() == 1 and m.gate(1) == P)
    m.setup(GUNSTATE, 3, 1, handler=HANDGUN)
    check('handgun phase 3 intent is still 1', m.intent() == 1)
    m.setup(GUNSTATE, 1, 3, handler=HANDGUN)
    # Handguns skip the classifier's substate table, but the untouched aim_gate still rejects
    # ready substate 3 (its own check is cmp w9,#1). This is the non-knife baseline.
    check('handgun ready sub 3 stays native', m.intent() == 1 and m.gate(1) == 0)

    # 4. rifles/throwables are not silently classified as normal guns; the module handles
    #    their body seed separately (see crm.c).
    for h in (RIFLE_A, RIFLE_B):
        m.setup(GUNSTATE, 1, 0, handler=h)
        check(f'rifle {h:#x} stays outside the P4R1 gate', m.intent() == 0 and m.gate(1) == 0)

    print('RESULT', 'FAIL ' + str(FAILS) if FAILS else 'ALL PASS')
    sys.exit(1 if FAILS else 0)


if __name__ == '__main__':
    main()
