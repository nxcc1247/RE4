"""Check native walking and camera-relative sprinting on the installed ARM64 paths."""
import math
from pathlib import Path
import struct
import sys

from unicorn import arm64_const as arm
from unicorn.arm64_const import (
    UC_ARM64_REG_PC, UC_ARM64_REG_SP, UC_ARM64_REG_S0, UC_ARM64_REG_S1,
    UC_ARM64_REG_S3, UC_ARM64_REG_S5, UC_ARM64_REG_W8, UC_ARM64_REG_W9,
    UC_ARM64_REG_W13, UC_ARM64_REG_W23, UC_ARM64_REG_X30,
    UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X8, UC_ARM64_REG_X9, UC_ARM64_REG_X19, UC_ARM64_REG_X20,
    UC_ARM64_REG_X21, UC_ARM64_REG_X22, UC_ARM64_REG_X24, UC_ARM64_REG_X25,
    UC_ARM64_REG_X26, UC_ARM64_REG_X27, UC_ARM64_REG_X28,
)
from test_c6_special import G, M, MAIN, P, STACK
from test_playable_roles import ROLES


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

    def step(yaw, target, dt, held=0x40):
        nonlocal frame
        error = (target-yaw + math.pi) % (2*math.pi) - math.pi
        float_reg(UC_ARM64_REG_S0, error)
        float_reg(UC_ARM64_REG_S1, 1. - .5**dt)
        float_reg(UC_ARM64_REG_S3, yaw)
        float_reg(UC_ARM64_REG_S5, dt)
        m.wf(P + 0xb4, yaw)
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
                    assert forward
                    assert 0. < abs(after) <= .20*dt
                assert abs(after-target) <= abs(yaw-target) + 1.e-6
                assert speeds[-1] < (.581 if abs(target) > 2.1 else .301)
                yaw = after
            assert abs(yaw-target) < 2.e-5 and forward
            assert max(speeds) > 2*speeds[0] and speeds[-1] < .0001
        # Abrupt reversal in mid-run starts steering back on this frame.
        yaw, _ = step(0., 1., dt)
        yaw, _ = step(yaw, 1., dt)
        after, _ = step(yaw, -2., dt)
        assert 0. < yaw-after < .20*dt

    for held, state in ((0x10,0x600), (0x800,0xb00), (0x40,0x600)):
        m.ww(P+0x114,state)
        after, _ = step(0., 2.2, .5, held)
        assert abs(after - .3) < 1.e-5

    # Mid-run reversal keeps the forward input and moves the clip's root in
    # the new stick direction while yaw is still near the previous heading.
    m.ww(P + 0x114, 0x300)
    m.ww(G + 0x28, 3)
    m.w(MAIN + 0x113176c, bytes([10]))
    m.wq(MAIN + 0x124ec50, 0x40)
    for actor, story in ROLES:
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x78, story)
        for previous, target in ((0., math.pi-.01), (math.pi-.01, 0.)):
            yaw, forward = step(previous, target, .5)
            assert forward and abs(yaw-previous) < .11
            pos, delta = P + 0xa4, P + 0x19000
            m.w(pos, struct.pack('<3f', 1., 2., 3.))
            m.w(delta, struct.pack('<3f', 0., 2., 60.))
            for reg, value in ((0, pos), (1, delta), (2, pos), (19, P)):
                u.reg_write(getattr(arm, f'UC_ARM64_REG_X{reg}'), value)
            run(0x2b7dac, 0x2b7db0)
            actual = struct.unpack('<3f', u.mem_read(pos, 12))
            assert math.dist(actual, (1.+60.*math.sin(target), 4., 3.+60.*math.cos(target))) < .005
    m.ww(G + 0x78, 0)
    m.w(G + 0x503c, bytes([0]))

    # Exercise the actual missing-orbit branch and the normal continuation.
    m.ww(P+0x114,0)
    m.w(p2+0x70, struct.pack('<ii',0,-4096))
    theta = .81
    m.wf(G+0xa8+8, -math.sin(theta))
    m.wf(G+0xa8+24, 0.)
    m.wf(G+0xa8+40, -math.cos(theta))
    for valid, held, end in ((1,0x40,0x1c3568), (0,0x810,0x1e04e8), (0,0x40,0x1d3444)):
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
    # Both the pad and camera must keep the ordinary orbit through an in-place
    # turn. The Chase caller has its own x25, unrelated to the image base.
    m.w(MAIN+0x113176c, bytes([10]))
    m.wq(MAIN+0x124ec50, 0)
    m.ww(P+0x544, 0)
    m.ww(G+0x1a8, 0)
    for entry in (0x1b9a48, 0x345044):
        u.reg_write(UC_ARM64_REG_X25, MAIN if entry == 0x1b9a48 else G)
        for state, blocked, mode, loop, held, accepted in (
                (0x030400,0,10,3,0,True), (0x010400,0,10,3,0x40,True),
                (0x0500,0,10,3,0,False), (0x0400,1 << 28,10,3,0,False),
                (0x0400,0,17,3,0,False), (0x0400,0,10,6,0,False),
                (0x0400,0,10,3,0x10,False), (0x0400,0,10,3,0x800,False),
                (0x0100,0,10,3,0,True)):
            m.ww(P+0x114,state)
            m.ww(G+0x1a8,blocked)
            m.ww(G+0x28,loop)
            m.w(MAIN+0x113176c,bytes([mode]))
            m.wq(MAIN+0x124ec50,held)
            run(entry,entry+4)
            assert u.reg_read(UC_ARM64_REG_X0) == (P if accepted else 0), (hex(entry),state)
            assert u.reg_read(UC_ARM64_REG_X1) == G

    # Exercise the installed entry branches. Only the exact turn state joins
    # the old halfword range, and the original native return address survives.
    for entry, register, accepted, rejected in (
            (0x51d1c4, UC_ARM64_REG_W13, 0x51d434, 0x51e7d4),
            (0x6162b4, UC_ARM64_REG_W8, 0x616fc4, 0x6162c4)):
        for state in (0, 0x100, 0x300, 0x301, 0x3ff, 0x400, 0x401, 0x500, 0xb00):
            u.reg_write(register,state)
            lr = u.reg_read(UC_ARM64_REG_X30)
            run(entry,accepted if state <= 0x300 or state == 0x400 else rejected)
            assert u.reg_read(UC_ARM64_REG_X30) == lr

    # An unavailable SDK must preserve native input-edge production, including
    # partial analog deflection, an old sprint and camera lock contention.
    # The valid camera-relative service runs in test_walking_strafe.py.
    mid, pad = P+0x16000, P+0x16200
    u.reg_write(UC_ARM64_REG_X19, mid)
    u.reg_write(UC_ARM64_REG_X24, pad)
    u.reg_write(UC_ARM64_REG_X26, 0)
    u.reg_write(UC_ARM64_REG_X27, 0)
    for axes, mapped in (((0,0),0), ((0,-63),0x2000002),
                         ((18,27),0x9000009), ((-38,-51),0x6000006),
                         ((63,0),0x8000008), ((0,18),0x1000001)):
        for state in (0, 0x100, 0x200, 0x300, 0x400):
            m.ww(P+0x114,state)
            for entry, lock in ((0x1c3564,1),(0x1e0db4,77)):
                source = struct.pack('<ii', *axes)
                previous = 0x1000041
                m.w(mid, source)
                m.w(pad+0x10, struct.pack('<4Q', previous,mapped,0,0))
                u.reg_write(UC_ARM64_REG_X8,mapped)
                # Unmodified native key edge production begins at +260aa0.
                u.reg_write(UC_ARM64_REG_X9,previous)  # native ldr x9, [x24, #0x10]
                run(0x260aa0,0x260ad0)
                expected = bytes(u.mem_read(pad+0x10,32))
                m.w(pad+0x10, struct.pack('<4Q', previous,mapped,0,0))
                m.ww(p2,lock)
                m.wf(P+0xb4,.73)
                u.reg_write(UC_ARM64_REG_X25,MAIN)
                u.reg_write(UC_ARM64_REG_X20,P)
                u.reg_write(UC_ARM64_REG_X21,G)  # the pad dispatcher publishes the live game here
                u.reg_write(UC_ARM64_REG_X26,0)
                u.reg_write(UC_ARM64_REG_X27,0)
                u.reg_write(UC_ARM64_REG_X28,mapped)
                u.reg_write(UC_ARM64_REG_W9,0 if state & 0x100 else 1)
                run(entry,0x260ad0)
                assert bytes(u.mem_read(pad+0x10,32)) == expected
                assert bytes(u.mem_read(mid,8)) == source and abs(m.rf(P+0xb4)-.73)<1.e-6
                assert struct.unpack('<I',u.mem_read(p2,4))[0] == (0 if lock==1 else lock)
    print('PASS native walk fallback, backward and diagonal inputs, standing-turn sprint entry, '
          'smooth sprint reversals at 30/60 Hz, release to walking and weapon gates')


if __name__ == '__main__':
    main(*(Path(p) for p in sys.argv[1:]))
