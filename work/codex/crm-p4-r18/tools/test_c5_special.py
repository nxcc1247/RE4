"""C5 special-seed ABI and boundary test.

Usage: test_c5_special.py <candidate-5/base> <module/subsdk1>
"""
import math
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, r'D:\CodexWork\RE4-v1.1\pydeps')
sys.path.insert(0, r'D:\CodexWork\ns版生化危机4现代操作\work\codex\pydeps')
import elf2nso
import patchdiff as pd
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
from unicorn.arm64_const import *

MAIN, MOD = 0x100000000, 0x100000000 + 0x23B8000
P, G, GUN, STACK = 0x400000000, 0x400100000, 0x400200000, 0x300000000
SITE, STOP = 0xF45BC, 0xF45C0
GRENADE, HANDGUN, RIFLE = 0x31B9F0, 0x31CC60, 0x332CC0
FAILS = []


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  {detail}' if detail and not ok else ''))
    if not ok:
        FAILS.append(name)


class M:
    def __init__(self, base, module):
        self.uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        for a, n in ((MAIN, 0x2300000), (MOD, 0x100000), (P, 0x10000), (G, 0x10000),
                     (GUN, 0x10000), (STACK, 0x100000)):
            self.uc.mem_map(a, n)
        self.uc.mem_write(MAIN, bytes(pd.apply('main', base)))
        self.uc.mem_write(MAIN + 0x1CC0000, bytes(pd.apply('subsdk0', base)))
        loads, _ = elf2nso.load_segments(Path(module).read_bytes())
        for v, _, data, _ in loads:
            self.uc.mem_write(MOD + v, data)
        self.sym = {}
        b = Path(module).read_bytes()
        shoff, = struct.unpack_from('<Q', b, 0x28)
        es, n = struct.unpack_from('<HH', b, 0x3A)
        secs = [struct.unpack_from('<IIQQQQIIQQ', b, shoff + i * es) for i in range(n)]
        for s in secs:
            if s[1] == 2:
                st = secs[s[6]]
                for k in range(s[5] // 24):
                    nn, _, _, _, v, _ = struct.unpack_from('<IBBHQQ', b, s[4] + k * 24)
                    self.sym[b[st[4] + nn:b.index(b'\0', st[4] + nn)].decode()] = v
        self.wq(MOD + self.sym['g_main_base'], MAIN)
        self.ww(MOD + self.sym['g_main_ok'], 1)
        self.uc.reg_write(UC_ARM64_REG_SP, STACK + 0x80000)
        self.wq(MAIN + 0x113B398, P)
        self.wq(P + 0x938, GUN)
        self.wq(GUN + 0x38, MAIN + GRENADE)
        self.ww(P + 0x115, 6)
        self.wq(MAIN + 0xB1AE08, G)
        self.wq(MAIN + 0x124EC50, 0x10)
        self.wq(MAIN + 0x1265A28, MAIN + GRENADE)
        self.set_view(math.radians(0), math.radians(8.2), 1000.0)
        self.wf(P + 0xB4, 0.0)
        self.wf(P + 0x524, 111.0)
        self.wf(P + 0x528, 222.0)
        self.wf(P + 0x52C, 333.0)

    def w(self, a, d): self.uc.mem_write(a, d)
    def wq(self, a, v): self.w(a, int(v).to_bytes(8, 'little'))
    def ww(self, a, v): self.w(a, int(v).to_bytes(4, 'little'))
    def wf(self, a, v): self.w(a, struct.pack('<f', v))
    def rf(self, a): return struct.unpack('<f', self.uc.mem_read(a, 4))[0]

    def set_view(self, yaw, pitch, r):
        dx = math.sin(yaw) * math.cos(pitch) * r
        dy = math.sin(pitch) * r
        dz = math.cos(yaw) * math.cos(pitch) * r
        for off, v in ((0x14C, 0.0), (0x150, 0.0), (0x154, 0.0), (0x158, dx), (0x15C, dy), (0x160, dz)):
            self.wf(G + off, v)

    def call(self, fallback):
        u = self.uc
        # Distinct sentinels for every GPR and all 128-bit SIMD registers. x19 is the
        # player argument; q0's low word is the real s0 fallback, not a sentinel.
        for i in list(range(19)) + list(range(20, 30)):
            u.reg_write(getattr(__import__('unicorn.arm64_const', fromlist=['x']), f'UC_ARM64_REG_X{i}'), 0x11110000 + i)
        u.reg_write(UC_ARM64_REG_X19, P)
        u.reg_write(UC_ARM64_REG_X30, 0x123456789)
        q0 = (0x2000 << 64) | struct.unpack('<I', struct.pack('<f', fallback))[0]
        for i in range(32):
            q = getattr(__import__('unicorn.arm64_const', fromlist=['q']), f'UC_ARM64_REG_Q{i}')
            u.reg_write(q, q0 if i == 0 else (((0x2000 + i) << 64) | (0x3000 + i)))
        u.reg_write(UC_ARM64_REG_NZCV, 0xA0000000)
        u.reg_write(UC_ARM64_REG_FPSR, 0x08000000)
        u.reg_write(UC_ARM64_REG_FPCR, 0x00000100)
        exp_nzcv = u.reg_read(UC_ARM64_REG_NZCV)
        exp_fpsr = u.reg_read(UC_ARM64_REG_FPSR)
        exp_fpcr = u.reg_read(UC_ARM64_REG_FPCR)
        # canaries outside the 704-byte wrapper frame: above initial SP and below max depth
        for a in (STACK + 0x80100, STACK + 0x7E000):
            self.wq(a, 0xC0DEC0DEC0DEC0DE)
        u.emu_start(MAIN + SITE, MAIN + STOP, count=4000)
        if u.reg_read(UC_ARM64_REG_PC) != MAIN + STOP:
            raise AssertionError(hex(u.reg_read(UC_ARM64_REG_PC)))
        for i in list(range(19)) + list(range(20, 30)):
            name = f'UC_ARM64_REG_X{i}'
            got = u.reg_read(getattr(__import__('unicorn.arm64_const', fromlist=['x']), name))
            if got != 0x11110000 + i:
                return f'x{i}={got:#x}'
        if u.reg_read(UC_ARM64_REG_X19) != P:
            return 'x19'
        if u.reg_read(UC_ARM64_REG_X30) != 0x123456789:
            return 'x30'
        q0 = (0x2000 << 64) | struct.unpack('<I', struct.pack('<f', fallback))[0]
        for i in range(32):
            q = getattr(__import__('unicorn.arm64_const', fromlist=['q']), f'UC_ARM64_REG_Q{i}')
            want = q0 if i == 0 else (((0x2000 + i) << 64) | (0x3000 + i))
            if u.reg_read(q) != want:
                return f'q{i}'
        if u.reg_read(UC_ARM64_REG_NZCV) != exp_nzcv:
            return 'nzcv'
        if u.reg_read(UC_ARM64_REG_FPSR) != exp_fpsr:
            return 'fpsr'
        if u.reg_read(UC_ARM64_REG_FPCR) != exp_fpcr:
            return f'fpcr={u.reg_read(UC_ARM64_REG_FPCR):#x} want {exp_fpcr:#x}'
        if u.reg_read(UC_ARM64_REG_SP) != STACK + 0x80000:
            return 'sp'
        for a in (STACK + 0x80100, STACK + 0x7E000):
            if struct.unpack('<Q', u.mem_read(a, 8))[0] != 0xC0DEC0DEC0DEC0DE:
                return 'canary'
        return ''


def main():
    base = Path(sys.argv[1]).resolve()
    module = Path(sys.argv[2]).resolve()
    pitch = math.radians(8.2)
    m = M(base, module)
    err = m.call(-0.255)
    check('special ABI/registers preserved', not err, err)
    check('special first-frame pitch seeded', abs(m.rf(P + 0x528) - pitch) < 2e-4, str(m.rf(P + 0x528)))
    check('special leaves native aim yaw/roll untouched',
          abs(m.rf(P + 0x524) - 111.0) < 1e-6 and abs(m.rf(P + 0x52C) - 333.0) < 1e-6)
    check('special body yaw seeded', abs(m.rf(P + 0xB4)) < 2e-4)
    # Native update on a later frame owns pitch: fallback must be preserved, not frozen.
    m.set_view(0.0, math.radians(-14.6), 1000.0)
    err = m.call(-0.375)
    check('later frame ABI preserved', not err, err)
    check('later frame uses native pitch fallback', abs(m.rf(P + 0x528) + 0.375) < 1e-6,
          str(m.rf(P + 0x528)))

    # Actual global controller, not the heap part pointer.
    m = M(base, module)
    m.wq(GUN + 0x38, MAIN + HANDGUN)
    m.wq(MAIN + 0x1265A28, MAIN + GRENADE)
    m.call(-0.5)
    check('global GC controls whitelist (heap says handgun)',
          abs(m.rf(P + 0x528) - pitch) < 2e-4, str(m.rf(P + 0x528)))
    m = M(base, module)
    m.wq(MAIN + 0x1265A28, MAIN + HANDGUN)
    m.call(-0.5)
    check('heap says grenade but global handgun falls back', abs(m.rf(P + 0x528) + 0.5) < 1e-6)

    for label, change in (
        ('release', lambda x: x.ww(MAIN + 0x124EC50, 0)),
        ('wrong state', lambda x: x.ww(P + 0x115, 1)),
        ('no G', lambda x: x.wq(MAIN + 0xB1AE08, 0)),
    ):
        m = M(base, module); change(m)
        err = m.call(-0.5)
        check(f'{label} falls back', not err and abs(m.rf(P + 0x528) + 0.5) < 1e-6, err)

    m = M(base, module)
    m.wq(MAIN + 0x1265A28, MAIN + RIFLE)
    m.call(-0.5)
    check('rifle whitelist seeds', abs(m.rf(P + 0x528) - pitch) < 2e-4)

    m = M(base, module)
    m.wq(MAIN + 0x113B398, P + 8)
    m.call(-0.5)
    check('wrong P identity falls back', abs(m.rf(P + 0x528) + 0.5) < 1e-6)

    # Decode the final module branch word: it must target main+0xF45C0 with no register.
    site = m.sym['crm_special_return_site']
    word = struct.unpack_from('<I', m.uc.mem_read(MOD + site, 4))[0]
    imm = word & 0x3FFFFFF
    if imm & 0x2000000:
        imm -= 0x4000000
    check('return placeholder patched to direct B', (word & 0xFC000000) == 0x14000000, hex(word))
    check('direct B targets main+0xF45C0', MOD + site + imm * 4 == MAIN + 0xF45C0,
          hex(MOD + site + imm * 4))

    # The per-frame F4360 interpolation must remain native (no second patch site).
    w = struct.unpack_from('<I', m.uc.mem_read(MAIN + 0xF4360, 4))[0]
    check('F4360 native interpolation untouched', w == 0xBD052A63, hex(w))
    print('RESULT', 'FAIL ' + str(FAILS) if FAILS else 'ALL PASS')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
