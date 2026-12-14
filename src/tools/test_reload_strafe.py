"""Exercise movement and leg blending through the installed weapon reload dispatcher."""
import math
from pathlib import Path
import struct
import sys

from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as arm
from test_c6_special import G, M, MAIN, P, STOP
from test_gyro_poll import GUN_CAMPAIGNS
import patchdiff


def main(package, module):
    m = M(package, module)
    u = m.uc
    state, sdk, rtld = MAIN + 0xb2c780, MAIN + 0x4000000, MAIN + 0x6000000
    layer = MAIN + 0x4500000
    m.w(sdk, bytes(patchdiff.apply('sdk', package)))
    m.w(rtld, bytes(patchdiff.apply('rtld', package)))
    m.wq(state + 0x20, sdk + 0x4e7960)
    m.wq(state + 0x58, P)
    m.wq(state + 0x68, layer - 0xdc)
    m.w(G + 0x28, bytes([3]))
    m.wf(G + 0xa4, .5)
    m.w(MAIN + 0x113176c, bytes([10]))
    m.wf(P + 0x348, 200.)
    m.w(P + 0x352, struct.pack('<H', 0x300))
    m.w(P + 0x18, struct.pack('<12f', 1,0,0,0, 0,1,0,0, 0,0,1,0))
    bones = P + 0x12000
    m.w(P + 9, bytes([32]))
    m.wq(P + 0x108, bones)
    m.w(P + 0x11a, bytes([26]))
    spine = bones + 0x1f0
    m.wq(spine + 0x78, bones)
    neutral = struct.pack('<12f', 1,0,0,12, 0,1,0,10, 0,0,1,-2)
    m.w(spine + 0x48, neutral)
    for i in range(17, 26):
        parent = 0 if i == 17 else 17 if i == 22 else i - 1
        m.wq(bones + i*0x1f0 + 0x78, bones + parent*0x1f0)

    def run(start, end):
        sp = u.reg_read(arm.UC_ARM64_REG_SP)
        u.emu_start(start, end, count=5000)
        assert u.reg_read(arm.UC_ARM64_REG_PC) == end and u.reg_read(arm.UC_ARM64_REG_SP) == sp

    def dispatch(action):
        for register, value in ((arm.UC_ARM64_REG_X0, action), (arm.UC_ARM64_REG_X1, MAIN),
                                (arm.UC_ARM64_REG_X2, P), (arm.UC_ARM64_REG_LR, STOP)):
            u.reg_write(register, value)
        run(MAIN + 0x1cc0000 + 0x3418cc, STOP)

    legs = []
    decode_blend = [1.]
    def decoder(uc, *_):
        legs.append(uc.reg_read(arm.UC_ARM64_REG_W3))
        entry = uc.reg_read(arm.UC_ARM64_REG_X2)
        m.wq(entry, P)
        m.wf(entry + 0x18, .25)
        m.wf(entry + 0x1c, decode_blend[0])
        m.w(spine + 0x48, neutral)
        for i, xyz in ((20, (-150., 100., -220.)), (24, (150., 110., 240.))):
            m.w(bones + i*0x1f0 + 0xa4, struct.pack('<3f', *xyz))
        uc.reg_write(arm.UC_ARM64_REG_PC, uc.reg_read(arm.UC_ARM64_REG_LR))
    hook = u.hook_add(UC_HOOK_CODE, decoder, begin=layer, end=layer)
    frame = 100
    yaw = 1.23
    sy, cy = math.sin(yaw), math.cos(yaw)
    m.set_view(yaw + math.pi, .3, 1000.)
    m.w(G + 0xa8, struct.pack('<12f', -cy,0,-sy,0, 0,1,0,0, sy,0,-cy,0))
    geometry = bytes(u.mem_read(G + 0xa8, 0xc0))
    try:
        for actor, story in GUN_CAMPAIGNS:
            m.w(G + 0x503c, bytes([actor]))
            m.ww(G + 0x78, story)
            for slot, handler in ((3, 0x31cc60), (5, 0x3351a0), (11, 0x3270f0),
                                  (12, 0x3270f0), (15, 0x31cc60), (17, 0x3452d0),
                                  (9, 0x332cc0), (10, 0x332cc0), (48, 0x3144a0)):
                m.w(G + 0x5034, bytes([slot]))
                m.wq(MAIN + 0x1265a28, MAIN + handler)
                for buttons, speed, flags in ((0, 58, 3), (0x10, 30, 3), (0x50, 30, 3), (0x40, 140, 7)):
                    sprint = flags == 7
                    frame += 10
                    m.wq(MAIN + 0x124ec50, buttons)
                    m.w(P + 0x114, bytes([0, 6, 4, 1]))
                    m.wf(P + 0xb4, yaw - 3.1)
                    for axis in (4096, -4096):
                        target = yaw - math.copysign(math.pi/2, axis) if sprint else yaw
                        for _ in range(38 if sprint else 18):
                            frame += 1
                            m.ww(state + 0x60, frame)
                            m.w(state + 0x70, struct.pack('<2i', axis, 0))
                            m.w(P + 0xa4, bytes(12))
                            previous_heading = m.rf(P + 0xb4)
                            dispatch(1)
                            pos = struct.unpack('<3f', u.mem_read(P + 0xa4, 12))
                            factor = math.copysign(.5*speed, axis)
                            heading = m.rf(P + 0xb4)
                            if sprint:
                                assert abs(math.remainder(heading-previous_heading, 2*math.pi)) <= .291
                            expect = (-cy*factor, 0., sy*factor)
                            assert math.dist(pos, expect) < .003, (actor, slot, buttons, pos, expect)
                            dispatch(1)
                            assert struct.unpack('<3f', u.mem_read(P + 0xa4, 12)) == pos
                            legs.clear()
                            dispatch(3)
                            assert legs == [flags | 8], (actor, slot, buttons, legs)
                            assert bytes(u.mem_read(G + 0xa8, 0xc0)) == geometry
                        assert abs(math.remainder(m.rf(P + 0xb4) - target, 2*math.pi)) < .09
                        ankle_shift = abs(m.rf(bones + 20*0x1f0 + 0xa4) + 150.)
                        assert ankle_shift == 0. if sprint else ankle_shift > 1.
                        torso = bytes(u.mem_read(spine + 0x48, 48))
                        if sprint:
                            assert torso == neutral
                        else:
                            assert abs(m.rf(spine + 0x54) - 12.) > 8.
                            assert abs(m.rf(spine + 0x58)) > .01
                            dispatch(3)
                            assert bytes(u.mem_read(spine + 0x48, 48)) == torso
                        # The animation contributes height on steps and slopes, once.
                        # Horizontal movement already went through player collision.
                        delta = P + 0x19000
                        m.w(delta, struct.pack('<3f', 12., 7., -6.))
                        for reg, value in ((0, P+0xa4), (1, delta), (2, P+0xa4), (19, P)):
                            u.reg_write(getattr(arm, f'UC_ARM64_REG_X{reg}'), value)
                        run(MAIN + 0x2b7dac, MAIN + 0x2b7db0)
                        assert struct.unpack('<3f', u.mem_read(P+0xa4, 12)) == (pos[0], pos[1]+7., pos[2])
                    frame += 1
                    m.ww(state + 0x60, frame)
                    m.w(state + 0x70, bytes(8))
                    heading = m.rf(P + 0xb4)
                    dispatch(1)
                    dispatch(3)
                    assert legs[-1] == ((flags & ~2) | 8) and m.rf(P + 0xb4) == heading

                # Keep the same reload playing and stick held throughout two run transitions.
                for buttons, expected_layer in ((0, 11), (0x40, 15), (0, 11)):
                    frame += 1
                    m.ww(state + 0x60, frame)
                    m.wq(MAIN + 0x124ec50, buttons)
                    m.w(state + 0x70, struct.pack('<2i', 4096, 0))
                    dispatch(1)
                    dispatch(3)
                    assert legs[-1] == expected_layer
                    assert bytes(u.mem_read(G + 0xa8, 0xc0)) == geometry

        # The held knife shares the lateral step even when its leg pose is
        # evaluated before translation. Only the ready stance sways the torso.
        m.ww(G + 0x5028, 900)
        # Apply the loader relocations used by the game's knife button check.
        for offset in (0xb25da0, 0xb25d78, 0xb25e30, 0xb25da8, 0xb25d88):
            target, = struct.unpack('<Q', u.mem_read(MAIN + offset, 8))
            m.wq(MAIN + offset, MAIN + target if target < MAIN else target)
        m.wq(MAIN + 0xb1ae10, P + 0x1c000)
        m.wq(MAIN + 0x124ec50, 0x800)
        m.wq(MAIN + 0x1265a28, MAIN + 0x31cc60)
        m.w(G + 0x5034, bytes([3]))
        for actor, story in GUN_CAMPAIGNS:
            if actor not in (0, 2, 4):
                continue
            m.w(G + 0x503c, bytes([actor]))
            m.ww(G + 0x78, story)
            for phase in (0, 1, 2):
                m.w(P + 0x114, bytes([0, 11, phase, 1]))
                frame += 10
                m.wf(P + 0xb4, yaw - 2.9)
                for axis in (-4096, 4096):
                    for _ in range(30):
                        frame += 1
                        m.ww(state + 0x60, frame)
                        m.w(state + 0x70, struct.pack('<2i', axis, 0))
                        m.w(P + 0xa4, bytes(12))
                        legs.clear()
                        dispatch(3)
                        assert legs == [11], (actor, story, phase, legs)
                        before_turn = m.rf(P + 0xb4)
                        dispatch(1)
                        dispatch(1)
                        assert abs(math.remainder(m.rf(P + 0xb4)-before_turn, math.tau)) < .33
                    pos = struct.unpack('<3f', u.mem_read(P + 0xa4, 12))
                    factor = math.copysign(15., axis)
                    assert math.dist(pos, (-cy*factor, 0., sy*factor)) < .003
                    assert abs(m.rf(bones + 20*0x1f0 + 0xa4) + 150.) > 1.
                    assert (bytes(u.mem_read(spine + 0x48, 48)) != neutral) == (phase == 1)
                    assert bytes(u.mem_read(G + 0xa8, 0xc0)) == geometry

        # Firearm aiming (draw, ready and firing) shares the non-crossing lateral
        # sidestep across all eight armed roles without rotating the body or
        # swaying the upper-body aim spine. Standing still or blocked against a
        # wall (blend == 0) keeps the native aiming stance untouched.
        m.wq(MAIN + 0x124ec50, 0x10)
        m.w(G + 0x5034, bytes([3]))
        m.wq(MAIN + 0x1265a28, MAIN + 0x31cc60)
        for actor, story in GUN_CAMPAIGNS:
            m.w(G + 0x503c, bytes([actor]))
            m.ww(G + 0x78, story)
            for phase in (1, 2):
                m.w(P + 0x114, bytes([0, 6, phase, 1]))
                m.wf(P + 0xb4, yaw)
                expected_yaw = m.rf(P + 0xb4)
                frame += 10
                left_right = []
                for axis in (-4096, 4096):
                    for _ in range(30):
                        frame += 1
                        m.ww(state + 0x60, frame)
                        m.w(state + 0x70, struct.pack('<2i', axis, 0))
                        m.w(P + 0xa4, bytes(12))
                        legs.clear()
                        dispatch(3)
                        assert legs == [11], (actor, story, phase, legs)
                        assert m.rf(P + 0xb4) == expected_yaw
                        assert bytes(u.mem_read(spine + 0x48, 48)) == neutral
                        assert bytes(u.mem_read(G + 0xa8, 0xc0)) == geometry
                    x0, y0, z0 = struct.unpack('<3f', u.mem_read(bones + 20*0x1f0 + 0xa4, 12))
                    x1, y1, z1 = struct.unpack('<3f', u.mem_read(bones + 24*0x1f0 + 0xa4, 12))
                    assert y0 == 100. and y1 == 110.
                    assert 115. < x1 - x0 < 660. and abs(z1 - z0) < 20.
                    left_right.append(x1)
                assert left_right[0] - left_right[1] > 80., (actor, story, phase, left_right)
            # Blocked against a wall (blend == 0): ankles keep the native aiming stance.
            decode_blend[0] = 0.
            frame += 10
            m.w(P + 0x114, bytes([0, 6, 1, 1]))
            m.ww(state + 0x60, frame)
            m.w(state + 0x70, struct.pack('<2i', 4096, 0))
            legs.clear()
            dispatch(3)
            assert legs == [11]
            assert struct.unpack('<3f', u.mem_read(bones + 20*0x1f0 + 0xa4, 12)) == (-150., 100., -220.)
            assert struct.unpack('<3f', u.mem_read(bones + 24*0x1f0 + 0xa4, 12)) == (150., 110., 240.)
            decode_blend[0] = 1.
            # Scoped first-person camera mode (0x11) stays outside shared sidestep.
            m.w(MAIN + 0x113176c, bytes([17]))
            frame += 1
            m.ww(state + 0x60, frame)
            legs.clear()
            dispatch(3)
            assert legs == [3], (actor, story, legs)
            m.w(MAIN + 0x113176c, bytes([10]))
        # Reload -> Aim transition clears any upper-body reload sway immediately.
        m.w(G + 0x503c, bytes([0]))
        m.ww(G + 0x78, 0)
        frame += 10
        m.w(P + 0x114, bytes([0, 6, 4, 1]))
        m.wf(P + 0xb4, yaw)
        for _ in range(10):
            frame += 1
            m.ww(state + 0x60, frame)
            m.w(state + 0x70, struct.pack('<2i', 4096, 0))
            dispatch(3)
        assert bytes(u.mem_read(spine + 0x48, 48)) != neutral
        m.w(P + 0x114, bytes([0, 6, 1, 1]))
        frame += 1
        m.ww(state + 0x60, frame)
        dispatch(3)
        assert bytes(u.mem_read(spine + 0x48, 48)) == neutral
    finally:
        u.hook_del(hook)

    # Verify the exact rotation branches in the compiled lower-body decoder.
    sp = u.reg_read(arm.UC_ARM64_REG_SP)
    for intent, reverse in ((3,1), (7,1), (11,1), (15,0)):
        m.ww(sp + 0x5f4, intent)
        u.reg_write(arm.UC_ARM64_REG_X21, layer)
        u.reg_write(arm.UC_ARM64_REG_W8, 1)
        run(rtld + 0x1bec, rtld + 0x1bf0)
        assert struct.unpack('<I', u.mem_read(layer+12, 4))[0] == reverse
    for shared in (False, True):
        m.ww(sp + 0x5f4, 11 if shared else 3)
        for bone in range(17, 26):
            u.reg_write(arm.UC_ARM64_REG_W24, bone)
            target = 0x1ed0 if shared else {17: 0x1ec0, 20: 0x1e9c, 24: 0x1e9c}.get(bone, 0x1ed0)
            run(rtld + 0x1e84, rtld + target)
    for packed in (False, True):
        m.w(P + 9, bytes([32 if packed else 0]))
        m.wq(bones + 0x108, 0 if packed else P + 0x5800)
        u.reg_write(arm.UC_ARM64_REG_X19, P)
        u.reg_write(arm.UC_ARM64_REG_X25, bones)
        run(rtld + 0x1e44, rtld + 0x1e48)
        assert u.reg_read(arm.UC_ARM64_REG_X25) == (bones + 0x1f0 if packed else P + 0x5800)
    print('PASS eight armed profiles, six reload handlers across nine weapon slots, left/right walk, aim and run, '
          'body alignment, camera, deduplication, foot targets and packed/linked leg decode')


if __name__ == '__main__':
    main(*(Path(arg) for arg in sys.argv[1:]))
