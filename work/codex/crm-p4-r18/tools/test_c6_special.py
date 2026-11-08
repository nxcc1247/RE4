"""C6 special 31BFD4 call-boundary test: native forwarding, return, ABI, seed-once.

Usage: test_c6_special.py <candidate-6/base> <module/subsdk1>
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

MAIN = 0x100000000
MODDELTA = 0x23B8000
P, G = 0x500000000, 0x500100000
STACK = 0x300000000
STOP = 0xF000000
GRENADE, HANDGUN, RIFLE = 0x31B9F0, 0x31CC60, 0x332CC0
FAILS = []


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  {detail}' if detail and not ok else ''))
    if not ok:
        FAILS.append(name)


class M:
    def __init__(self, base, module):
        self.uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.uc.mem_map(MAIN, 0x8000000)
        self.uc.mem_map(P, 0x20000)
        self.uc.mem_map(G, 0x10000)
        self.uc.mem_map(STACK, 0x100000)
        self.uc.mem_write(MAIN, bytes(pd.apply('main', base)))
        self.uc.mem_write(MAIN + 0x1CC0000, bytes(pd.apply('subsdk0', base)))
        loads, _ = elf2nso.load_segments(Path(module).read_bytes())
        for v, _, data, _ in loads:
            self.uc.mem_write(MAIN + MODDELTA + v, data)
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
        self.ww(MAIN + MODDELTA + self.sym['g_main_ok'], 1)
        self.wq(MAIN + MODDELTA + self.sym['g_main_base'], MAIN)
        self.uc.reg_write(UC_ARM64_REG_SP, STACK + 0x80000)
        # Real chain: wstate at P+938, heap gun at wstate+38, gun owner at +3F8.
        # The controller code function (main+1265A28) is a separate identity.
        self.wstate = P + 0x8000
        self.gun = P + 0x10000
        self.wq(P + 0x938, self.wstate)
        self.wq(self.wstate + 0x38, self.gun)
        self.wq(self.gun + 0x3F8, P)
        self.ww(P + 0x115, 6)
        self.wq(MAIN + 0xB1AE08, G)
        self.wq(MAIN + 0x124EC50, 0x10)
        self.wq(MAIN + 0x1265A28, MAIN + GRENADE)
        self.wq(MAIN + 0x113B398, P)
        self.set_view(0.0, math.radians(8.2), 1000.0)
        self.wf(P + 0xB4, 0.0); self.wf(P + 0x524, 42.0)
        self.wf(MAIN + 0x1265A08, -0.9); self.wf(MAIN + 0x1265A0C, -0.9)
        self.wf(MAIN + 0x12661C4, -0.9)
        # Minimal native stub at 4BEA24: return the caller stack argument (w0=[sp]);
        # this proves the wrapper did not move SP before the native call.
        self.ww(MAIN + 0x4BEA24, 0xB9400BE0)  # ldr w0,[sp,#8] (second stack slot)
        self.ww(MAIN + 0x4BEA28, 0xD65F03C0)  # ret
        self.ww(STACK + 0x80000, 0xABCD)
        self.ww(STACK + 0x80008, 0xBEEF)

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

    def tick(self):
        # Safe display/pad-copy path: dst/src are local buffers, n=0, ret=25FB74.
        u = self.uc
        u.reg_write(UC_ARM64_REG_X0, P + 0x1000)
        u.reg_write(UC_ARM64_REG_X1, P + 0x2000)
        u.reg_write(UC_ARM64_REG_X2, 0)
        u.reg_write(UC_ARM64_REG_X3, 0x25FB74)
        u.reg_write(UC_ARM64_REG_X30, STOP)
        u.emu_start(MAIN + MODDELTA + self.sym['crm_display_hook'], STOP, count=2000)
        if u.reg_read(UC_ARM64_REG_PC) != STOP:
            raise AssertionError(hex(u.reg_read(UC_ARM64_REG_PC)))

    def call(self, site=0x31BFD4):
        u = self.uc
        for i in list(range(19)) + list(range(20, 30)):
            u.reg_write(getattr(__import__('unicorn.arm64_const', fromlist=['x']), f'UC_ARM64_REG_X{i}'),
                        0x11110000 + i)
        u.reg_write(UC_ARM64_REG_X19, P)
        u.reg_write(UC_ARM64_REG_X20, 0x22223333)
        u.reg_write(UC_ARM64_REG_X30, STOP)
        u.reg_write(UC_ARM64_REG_X0, 0x1000); u.reg_write(UC_ARM64_REG_X1, P)
        u.reg_write(UC_ARM64_REG_X2, 0x2000); u.reg_write(UC_ARM64_REG_X3, 0x3000)
        u.reg_write(UC_ARM64_REG_X4, 0x4000); u.reg_write(UC_ARM64_REG_X5, 0)
        u.reg_write(UC_ARM64_REG_X6, 3); u.reg_write(UC_ARM64_REG_X7, 0)
        u.reg_write(UC_ARM64_REG_X8, 0x8888)
        u.reg_write(UC_ARM64_REG_X30, MAIN + site + 4)
        u.emu_start(MAIN + site, MAIN + site + 4, count=10000)
        if u.reg_read(UC_ARM64_REG_PC) != MAIN + site + 4:
            raise AssertionError(hex(u.reg_read(UC_ARM64_REG_PC)))
        if u.reg_read(UC_ARM64_REG_SP) != STACK + 0x80000:
            return 'SP'
        # callee-saved registers must survive the call boundary
        for i in (19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29):
            got = u.reg_read(getattr(__import__('unicorn.arm64_const', fromlist=['x']), f'UC_ARM64_REG_X{i}'))
            want = P if i == 19 else 0x11110000 + i
            if i == 20: want = 0x22223333
            if got != want:
                return f'x{i}={got:#x} want {want:#x}'
        return ''


def main():
    base, module = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    pitch = math.radians(8.2) * 0.63661977
    m = M(base, module)
    err = m.call()
    check('native call/ABI/callee-saved preserved', not err, err)
    check('native return x0/stack arg forwarded', m.uc.reg_read(UC_ARM64_REG_X0) == 0xBEEF,
          hex(m.uc.reg_read(UC_ARM64_REG_X0)))
    check('AIM_VERT seeded', abs(m.rf(MAIN + 0x1265A08) - pitch) < 2e-4, str(m.rf(MAIN + 0x1265A08)))
    check('AIM_VERT+4 seeded', abs(m.rf(MAIN + 0x1265A0C) - pitch) < 2e-4)
    check('AIM_VERT2 seeded', abs(m.rf(MAIN + 0x12661C4) - pitch) < 2e-4)
    check('body yaw seeded', abs(m.rf(P + 0xB4)) < 2e-4)
    check('relative yaw zeroed', abs(m.rf(P + 0x524)) < 1e-6)
    # A later frame with changed native state must not be overwritten.
    m.wf(MAIN + 0x1265A08, -0.25); m.wf(MAIN + 0x1265A0C, -0.25); m.wf(MAIN + 0x12661C4, -0.25)
    m.set_view(0.0, math.radians(-14.6), 1000.0)
    m.call()
    check('seed is one-shot (native later values kept)',
          abs(m.rf(MAIN + 0x1265A08) + 0.25) < 1e-6 and abs(m.rf(MAIN + 0x1265A0C) + 0.25) < 1e-6)

    # Controller change must clear the old armed session even without camera callback.
    m = M(base, module); m.call()
    m.wq(MAIN + 0x1265A28, MAIN + RIFLE)
    m.set_view(0.0, math.radians(-30.0), 1000.0)
    m.call()
    check('controller change reseeds instead of keeping armed',
          abs(m.rf(MAIN + 0x1265A08) - math.radians(-30.0) * 0.63661977) < 2e-4,
          str(m.rf(MAIN + 0x1265A08)))
    # Release and re-aim while the always-running display/pad hook performs the clear.
    m = M(base, module); m.call()
    m.wq(MAIN + 0x124EC50, 0)
    m.tick()
    m.wq(MAIN + 0x124EC50, 0x10)
    m.set_view(0.0, math.radians(5.0), 1000.0)
    m.call()
    check('display/pad tick clears and re-aim reseeds',
          abs(m.rf(MAIN + 0x1265A08) - math.radians(5.0) * 0.63661977) < 2e-4,
          str(m.rf(MAIN + 0x1265A08)))

    for label, change in (
        ('handgun controller', lambda x: x.wq(MAIN + 0x1265A28, MAIN + HANDGUN)),
        ('release', lambda x: x.wq(MAIN + 0x124EC50, 0)),
        ('wrong state', lambda x: x.ww(P + 0x115, 1)),
        ('wrong P', lambda x: x.wq(MAIN + 0x113B398, P + 8)),
    ):
        m = M(base, module); change(m)
        m.call()
        check(f'{label} no seed', abs(m.rf(MAIN + 0x1265A08) + 0.9) < 1e-6)

    # Fail-open: hook init failure must still call native 318F50.
    m = M(base, module); m.ww(MAIN + MODDELTA + m.sym['g_main_ok'], 0)
    m.call()
    check('failed hook init still calls native', m.uc.reg_read(UC_ARM64_REG_X0) == 0xBEEF,
          hex(m.uc.reg_read(UC_ARM64_REG_X0)))
    check('failed hook init does not seed', abs(m.rf(MAIN + 0x1265A08) + 0.9) < 1e-6)

    # x8 is part of the call input context; wrapper must restore it for native.
    m = M(base, module)
    m.ww(MAIN + 0x4BEA24, 0xAA0803E0)  # mov x0,x8
    m.ww(MAIN + 0x4BEA28, 0xD65F03C0)
    m.call()
    check('x8 input forwarded to native', m.uc.reg_read(UC_ARM64_REG_X0) == 0x8888,
          hex(m.uc.reg_read(UC_ARM64_REG_X0)))

    # d0 is caller-saved but is also input context; the before-helper must not lose it.
    m = M(base, module)
    m.ww(MAIN + 0x4BEA24, 0x9E660000)  # fmov x0,d0
    m.ww(MAIN + 0x4BEA28, 0xD65F03C0)
    m.uc.reg_write(UC_ARM64_REG_D0, 0x3FF0000000000000)
    m.call()
    check('d0 input forwarded to native', m.uc.reg_read(UC_ARM64_REG_X0) == 0x3FF0000000000000,
          hex(m.uc.reg_read(UC_ARM64_REG_X0)))

    # Final main sites: decode BL target and execute the real site -> wrapper -> native.
    target = MAIN + MODDELTA + m.sym['crm_special_318f50']
    for site in (0x31BFD4, 0x3331EC, 0x333260, 0x3336FC, 0x333958,
                 0x33448C, 0x3347D4, 0x334C64, 0x334E8C):
        w = struct.unpack_from('<I', m.uc.mem_read(MAIN + site, 4))[0]
        imm = w & 0x3FFFFFF
        if imm & 0x2000000:
            imm -= 0x4000000
        check(f'{site:#x} BL target', (w & 0xFC000000) == 0x94000000 and
              MAIN + site + imm * 4 == target, hex(MAIN + site + imm * 4))
        mm = M(base, module)
        mm.call(site)
        check(f'{site:#x} executes and seeds', abs(mm.rf(MAIN + 0x1265A08) - pitch) < 2e-4,
              str(mm.rf(MAIN + 0x1265A08)))
    print('RESULT', 'FAIL ' + str(FAILS) if FAILS else 'ALL PASS')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
