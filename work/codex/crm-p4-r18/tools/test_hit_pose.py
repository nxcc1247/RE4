"""Check a recovered draw with an attacker on the sight line, then moving away."""
import math
import struct
import sys
from pathlib import Path

from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as reg
from test_c6_special import G, M, MAIN, MODDELTA, P, STOP


def run(package, module):
    m = M(package, module)
    u = m.uc
    pose = MAIN + 0xb2cd20
    origin, endpoint, out_actor, out_attr = (P + 0x7100 + 16*i for i in range(4))
    hostile = P + 0x13000
    muzzle = (410., 1400., 150.)
    raw = (410., 1400., 50150.)
    floor_z = 6000.
    actor_z = 1150.
    screen_calls = []
    obstacle = False

    def write3(addr, xyz):
        m.w(addr, struct.pack('<3f', *xyz))

    def read3(addr):
        return struct.unpack('<3f', u.mem_read(addr, 12))

    def x(i):
        return u.reg_read(reg.UC_ARM64_REG_X0+i)

    def finish(uc, result=0):
        uc.reg_write(reg.UC_ARM64_REG_X0, result)
        uc.reg_write(reg.UC_ARM64_REG_PC, uc.reg_read(reg.UC_ARM64_REG_LR))

    def execute(pc, end, args):
        for i, value in enumerate(args):
            u.reg_write(reg.UC_ARM64_REG_X0+i, value)
        u.reg_write(reg.UC_ARM64_REG_LR, STOP)
        u.emu_start(pc, end, count=30000)
        assert u.reg_read(reg.UC_ARM64_REG_PC) == end
        return x(0)

    def call(name, *args):
        return execute(MAIN+MODDELTA+m.sym[name], STOP, args)

    def intersection(a, b, z):
        t = (z-a[2])/(b[2]-a[2])
        return tuple(v+t*(w-v) for v, w in zip(a, b))

    def native_target(uc, *_):
        a, b = read3(x(0)), read3(x(1))
        if x(4):
            m.wq(x(4), 0)
        firing = a == muzzle
        z = 550. if (obstacle and firing) else floor_z
        result, hit = 1, intersection(a, b, z)
        if actor_z is not None and a[2] < actor_z < z:
            point = intersection(a, b, actor_z)
            if abs(point[0]) < 60. and abs(point[1]-1450.) < 80.:
                result, hit = 2, point
                if x(4):
                    m.wq(x(4), hostile)
        if not firing:
            screen_calls.append(result)
        write3(x(1), hit)
        finish(uc, result)

    def world(uc, *_):
        assert x(6) == 0x400000 and x(4) == 0 and x(5) == 0
        write3(x(3), intersection(read3(x(1)), read3(x(2)), floor_z))
        finish(uc, 0x400001)

    def socket(uc, *_):
        write3(x(1), muzzle)
        write3(x(2), raw)
        finish(uc)

    for site, handler in ((0x1d1980, native_target), (0x8330, world), (0x2e8ef0, socket),
                          (0x2b4d70, lambda uc, *_: finish(uc))):
        u.hook_add(UC_HOOK_CODE, handler, begin=MAIN+site, end=MAIN+site)
    m.wq(MAIN+0xb25d78, MAIN+0xb1ae08)
    m.w(G+0x28, bytes([3]))
    m.w(MAIN+0x113176c, bytes([10]))
    m.w(P+0x11a, bytes([26]))
    m.ww(P+0x114, 0x1010600)
    m.ww(G+0x5020, 0x11d)
    m.wq(MAIN+0x124ec50, 16)
    write3(P+0xa4, (0., 0., 0.))
    write3(origin, (0., 1450., -900.))
    def capture(gyro=False):
        write3(endpoint, (0., 1450., 49100.))
        site = (0x499fc4 if gyro else 0x3f5728)
        result = execute(MAIN+site, MAIN+site+4, (origin, endpoint, 0, slot, out_actor, out_attr))
        return result, read3(endpoint)

    def beam():
        result = execute(MAIN+0x2e8750, MAIN+0x2e87e4, (m.gun, 0, 0, 0))
        return result, read3(MAIN+0x1265314), read3(MAIN+0x1265320)

    for who, flag in ((0, 0), (2, 0x1000), (2, 0x80000000)):
        for handler, slot in ((0x31cc60, 2), (0x3270f0, 11), (0x3452d0, 17)):
            m.w(G+0x503c, bytes([who]))
            m.ww(G+0x78, flag)
            m.w(G+0x5034, bytes([slot]))
            m.wq(MAIN+0x1265a28, MAIN+handler)
            m.ww(MAIN+0xb2c7e0, 200)
            m.wq(pose, P)
            m.wq(pose+8, m.gun)
            m.ww(pose+0x1c, 200)
            actor_z, obstacle = 1150., False
            call('crm_arm_hit_sight', MAIN, 0, 0, 0)
            assert capture() == (2, (0., 1450., 1150.)), (who, slot, 'ordinary')
            call('crm_arm_hit_sight', MAIN, P, G, m.gun)
            for gyro in (False, True):
                assert capture(gyro) == (1, (0., 1450., 6000.)), (who, slot, 'pose')
            kind, start, end = beam()
            assert kind == 2 and start == muzzle and math.dist(end, (0., 1450., 1150.)) < .001
            obstacle = True
            kind, start, end = beam()
            assert kind == 1 and start == muzzle and end[2] == 550., 'wall ahead of muzzle must win'
            actor_z, obstacle = None, False
            m.ww(MAIN+0xb2c7e0, 201)
            assert beam() == (1, muzzle, (410., 1400., 6000.)), (who, slot, 'separation')
            checks = len(screen_calls)
            actor_z = 1150.
            m.ww(MAIN+0xb2c7e0, 202)
            assert beam() == (1, muzzle, (410., 1400., 6000.)) and len(screen_calls) == checks

    for changed in ('room', 'role', 'gun ticket', 'released', 'far enemy'):
        m.ww(G+0x5020, 0x11d)
        m.ww(G+0x78, 0)
        m.w(G+0x503c, bytes([0]))
        m.ww(MAIN+0xb2c7e0, 300)
        m.ww(pose+0x1c, 300)
        m.wq(MAIN+0x124ec50, 16)
        call('crm_arm_hit_sight', MAIN, P, G, m.gun)
        actor_z = 4500. if changed == 'far enemy' else 1150.
        result, seeded = capture()
        if changed == 'far enemy':
            assert result == 2 and seeded[2] == 4500.
        else:
            assert result == 1
        if changed == 'room':
            m.ww(G+0x5020, 0x11e)
        if changed == 'role':
            m.ww(G+0x78, 0x1000)
            m.w(G+0x503c, bytes([2]))
        if changed == 'gun ticket':
            m.ww(pose+0x1c, 301)
        if changed == 'released':
            m.wq(MAIN+0x124ec50, 0)
        checks = len(screen_calls)
        assert beam() == (1, muzzle, (410., 1400., 6000.)) and len(screen_calls) == checks, changed
    print('PASS Leon and both Ada stories: released pose after hit, real close hit, foreground cover, '
          'no tracking after separation, handgun / Wep11 / Matilda')


if __name__ == '__main__':
    run(*map(Path, sys.argv[1:]))
