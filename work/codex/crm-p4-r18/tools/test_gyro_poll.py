"""Acceptance checks for poll and scope behavior in the local package."""

from pathlib import Path
import struct
import sys
from test_c6_special import M, MAIN, MODDELTA, P
from unicorn.arm64_const import *


def main():
    m = M(Path(sys.argv[1]), Path(sys.argv[2]))
    u = m.uc

    word = lambda a: int.from_bytes(u.mem_read(a, 4), "little")
    quad = lambda a: int.from_bytes(u.mem_read(a, 8), "little")

    module = MAIN + MODDELTA
    gyro = MAIN + 0xb2c780
    settings = module + m.sym["crm_settings_word"]
    m.wq(module + m.sym["crm_gyro_state_addr"], gyro)
    assert word(settings) == 1

    stub = MAIN + 0x7000000
    m.w(stub, struct.pack("<4I", 0xb9000001, 0xbd000400, 0x528000e0, 0xd65f03c0))

    def poll(enabled, player=0, state=0):
        m.wq(MAIN + 0x113b398, player)
        m.ww(P + 0x114, state)
        m.ww(settings, enabled)
        m.wf(gyro, .25)
        m.wf(gyro + 4, .5)
        m.ww(gyro + 0x14, 1)
        m.wq(gyro + 0x18, 55)
        u.reg_write(UC_ARM64_REG_X0, P + 0x800)
        u.reg_write(UC_ARM64_REG_X1, 0x20)
        u.reg_write(UC_ARM64_REG_X8, stub)
        u.reg_write(UC_ARM64_REG_Q0, 0x3fa00000)
        u.emu_start(MAIN + 0x655d6c, MAIN + 0x655d70, count=500)
        assert u.reg_read(UC_ARM64_REG_PC) == MAIN + 0x655d70
        assert (u.reg_read(UC_ARM64_REG_X0), word(P + 0x800), m.rf(P + 0x804)) == (7, 32, 1.25)
        assert (m.rf(gyro), m.rf(gyro + 4)) == ((.25, .5) if enabled & 1 and state != 0xb00 else (0., 0.))
        assert word(gyro + 0x14) == 1 and quad(gyro + 0x18) == 55

    for state in (1, 0, 1):
        poll(state)
    poll(1, P, 0x600)
    poll(1, P, 0xb00)
    poll(6, P, 0x600)
    poll(1, P, 0x600)
    print("PASS poll on/off/on, knife exclusion and SDK lifecycle")

    scope = P + 0x12000
    m.wq(MAIN + 0x1131ec8, scope)
    m.wq(MAIN + 0x113b398, P)
    m.wf(scope + 0x124, -1.)
    m.wf(scope + 0x130, 1.)
    m.wf(scope + 0x118, .25)
    m.wf(P + 0xb4, .25)

    def call(sample, expect, mode=0x10, held=16, enabled=1, yaw=.25, pitch=.5):
        m.w(MAIN + 0x113176c, bytes([mode]))
        m.wq(MAIN + 0x124ec50, held)
        m.ww(settings, enabled)
        m.wq(gyro + 0x18, sample)
        m.wf(gyro, yaw)
        m.wf(gyro + 4, pitch)
        u.reg_write(UC_ARM64_REG_X19, scope)
        u.reg_write(UC_ARM64_REG_NZCV, 0xa0000000)
        sp = u.reg_read(UC_ARM64_REG_SP)
        q = [((i + 1) << 100) + i for i in range(8)]
        for i, v in enumerate(q):
            u.reg_write(UC_ARM64_REG_Q0 + i, v)
        u.emu_start(MAIN + 0x15818, MAIN + 0x1581c, count=600)
        assert u.reg_read(UC_ARM64_REG_PC) == MAIN + 0x1581c
        assert u.reg_read(UC_ARM64_REG_X24) == MAIN + 0x1132000
        assert u.reg_read(UC_ARM64_REG_SP) == sp
        assert u.reg_read(UC_ARM64_REG_NZCV) == 0xa0000000
        assert [u.reg_read(UC_ARM64_REG_Q0 + i) for i in range(8)] == q
        assert (m.rf(P + 0xb4), m.rf(scope + 0x118)) == expect

    call(55, (.5, .75))
    call(55, (.5, .75))
    call(56, (.75, 1.))
    call(57, (.75, 1.), mode=0x11)
    call(58, (.75, 1.), held=0)
    call(59, (.75, 1.), enabled=0)
    call(60, (.75, 1.), yaw=float("nan"))
    m.ww(P + 0x114, 0xb00)
    call(61, (.75, 1.))
    m.ww(P + 0x114, 0x600)
    call(61, (1., 1.))
    print("PASS scope axes, pitch clamp, dedup, knife exclusion, settings and native replay")


if __name__ == "__main__":
    main()
