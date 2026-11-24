"""Test the installed ordinary-walk input islands against RE4 1.0.2."""
import math
from pathlib import Path
import struct
import sys

from unicorn.arm64_const import (
    UC_ARM64_REG_PC, UC_ARM64_REG_SP, UC_ARM64_REG_S0, UC_ARM64_REG_S1,
    UC_ARM64_REG_S3, UC_ARM64_REG_S5, UC_ARM64_REG_W9, UC_ARM64_REG_W23,
    UC_ARM64_REG_X20, UC_ARM64_REG_X21, UC_ARM64_REG_X22, UC_ARM64_REG_X25,
    UC_ARM64_REG_X28,
)
from test_c6_special import G, M, MAIN, P, STACK


def main(package, module):
    m = M(package, module)
    u = m.uc
    frame = 100
    p2 = MAIN + 0xb2c740
    for reg, value in ((UC_ARM64_REG_X20, P), (UC_ARM64_REG_X21, G),
                       (UC_ARM64_REG_X22, p2), (UC_ARM64_REG_X25, MAIN)):
        u.reg_write(reg, value)
    m.ww(G + 0x78, 0)
    m.ww(G + 0x503c, 0)
    m.ww(P + 0x114, 0)

    def float_reg(reg, value):
        u.reg_write(reg, struct.unpack('<I', struct.pack('<f', value))[0])

    def run(first, last):
        u.emu_start(MAIN+first, MAIN+last, count=3000)
        assert u.reg_read(UC_ARM64_REG_PC) == MAIN+last
        assert u.reg_read(UC_ARM64_REG_SP) == STACK+0x80000

    def step(yaw, target, dt, held=0):
        nonlocal frame
        error = (target-yaw + math.pi) % (2*math.pi) - math.pi
        float_reg(UC_ARM64_REG_S0, error)
        float_reg(UC_ARM64_REG_S1, 1. - .5**dt)
        float_reg(UC_ARM64_REG_S3, yaw)
        float_reg(UC_ARM64_REG_S5, dt)
        frame += 1
        m.ww(MAIN + 0xb2c7e0, frame)
        u.reg_write(UC_ARM64_REG_X28, held)
        run(0x1dce34, 0x1de724)
        return m.rf(P + 0xb4), u.reg_read(UC_ARM64_REG_W23)

    for dt in (.5, 1.0):
        for target in (math.pi-.001, -math.pi+.001, 1.12, -.37):
            frame += 10  # new stick episode
            yaw = 0.
            speeds = []
            for i in range(int(30/dt)):
                after, forward = step(yaw, target, dt)
                speeds.append(abs(after-yaw)/dt)
                if i == 0 and abs(target) > 3.:
                    assert not forward
                    assert 0. < abs(after) < .05*dt
                assert abs(after-target) <= abs(yaw-target) + 1.e-6
                assert speeds[-1] < .301
                yaw = after
            assert abs(yaw-target) < 2.e-5 and forward
            assert max(speeds) > 2*speeds[0] and speeds[-1] < .0001
        # Abrupt reversal in mid-walk starts steering back on this frame.
        yaw, _ = step(0., 1., dt)
        yaw, _ = step(yaw, 1., dt)
        after, _ = step(yaw, -2., dt)
        assert 0. < yaw-after < .05*dt

    for held, state in ((0x40,0), (0x10,0x600), (0x800,0xb00), (0,0x600)):
        m.ww(P+0x114,state)
        after, _ = step(0., 2.2, .5, held)
        assert abs(after - .3) < 1.e-5

    # Exercise the actual missing-orbit branch and the normal continuation.
    m.ww(P+0x114,0)
    m.w(p2+0x70, struct.pack('<ii',0,-4096))
    theta = .81
    m.wf(G+0xa8+8, -math.sin(theta))
    m.wf(G+0xa8+24, 0.)
    m.wf(G+0xa8+40, -math.cos(theta))
    for valid, held, end in ((1,0,0x1c3568), (0,0x40,0x1e04e8), (0,0,0x1d3444)):
        u.reg_write(UC_ARM64_REG_W9, valid)
        u.reg_write(UC_ARM64_REG_X28, held)
        run(0x1c3564,end)
    def as_float(reg):
        return struct.unpack('<f', struct.pack('<I',u.reg_read(reg)))[0]
    assert abs(as_float(UC_ARM64_REG_S0)-theta) < .002
    assert abs(abs(as_float(UC_ARM64_REG_W23))-math.pi) < .002
    m.wf(G+0xa8+8,float('nan'))
    u.reg_write(UC_ARM64_REG_W9,0)
    run(0x1c3564,0x1e04e8)
    print('PASS walk turn start, reversal, intermediate yaw and settling at 30/60 Hz; '
          'rendered fallback, sprint and weapon paths')


if __name__ == '__main__':
    main(*(Path(p) for p in sys.argv[1:]))
