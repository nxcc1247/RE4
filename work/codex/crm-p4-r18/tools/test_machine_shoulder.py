"""Exercise the installed Wep11 camera, both weapon slots and both story rigs."""
import math
import struct
import sys
from pathlib import Path

from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as reg
from test_c6_special import G, M, MAIN, MODDELTA, P, STOP


def main(package, module):
    m = M(package, module)
    u = m.uc
    eye, target, body, skeleton = (P + 0x7000, P + 0x7020, P + 0xa4, P + 0x11000)
    m.ww(G + 0x28, 3)
    m.ww(G + 0x5020, 0x103)
    m.ww(G + 0x5028, 1200)
    m.wf(G + 0xa4, 1.)
    m.ww(MAIN + 0x113176c, 10)
    m.wq(MAIN + 0x1265a28, MAIN + 0x3270f0)
    m.ww(P + 0x114, 0x1010600)
    m.w(P + 9, bytes([32]))
    m.w(P + 0x11a, bytes([15]))
    m.wq(P + 0x108, skeleton)

    def vec(addr, xyz):
        m.w(addr, struct.pack('<3f', *xyz))

    def read(addr):
        return struct.unpack('<3f', u.mem_read(addr, 12))

    def call(name, *args):
        for i, arg in enumerate(args):
            u.reg_write(reg.UC_ARM64_REG_X0 + i, arg)
        u.reg_write(reg.UC_ARM64_REG_LR, STOP)
        u.emu_start(MAIN + MODDELTA + m.sym[name], STOP, count=20000)
        assert u.reg_read(reg.UC_ARM64_REG_PC) == STOP
        return u.reg_read(reg.UC_ARM64_REG_W0)

    def sreg(i):
        return struct.unpack('<f', struct.pack('<I', u.reg_read(reg.UC_ARM64_REG_S0 + i)))[0]

    stick = [0., 0.]
    gyro = [0., 0.]

    def stick_input(uc, *_):
        axis = u.reg_read(reg.UC_ARM64_REG_W1)
        bits, = struct.unpack('<I', struct.pack('<f', stick[axis]))
        uc.reg_write(reg.UC_ARM64_REG_S0, bits)
        uc.reg_write(reg.UC_ARM64_REG_PC, uc.reg_read(reg.UC_ARM64_REG_LR))

    def gyro_input(uc, *_):
        for i, delta in enumerate(gyro):
            m.wf(uc.reg_read(reg.UC_ARM64_REG_X1 + i), delta)
        uc.reg_write(reg.UC_ARM64_REG_PC, uc.reg_read(reg.UC_ARM64_REG_LR))

    for name, callback in (('crm_aim_stick_axis', stick_input), ('crm_gyro_view_step', gyro_input)):
        address = MAIN + MODDELTA + m.sym[name]
        u.hook_add(UC_HOOK_CODE, callback, begin=address, end=address)
    wall_z = None
    collision_calls = []

    def collide(uc, *_):
        collision_calls.append(wall_z)
        start = [sreg(i) for i in range(3)]
        end = [sreg(i) for i in range(3, 6)]
        hit = wall_z is not None and end[2] < wall_z <= start[2]
        if hit:
            t = (wall_z - start[2]) / (end[2] - start[2])
            vec(u.reg_read(reg.UC_ARM64_REG_X0), [a + t * (b - a) for a, b in zip(start, end)])
            vec(u.reg_read(reg.UC_ARM64_REG_X1), (0., 0., 1.))
        uc.reg_write(reg.UC_ARM64_REG_X0, int(hit))
        u.reg_write(reg.UC_ARM64_REG_PC, u.reg_read(reg.UC_ARM64_REG_LR))

    u.hook_add(UC_HOOK_CODE, collide, begin=MAIN + 0x10940, end=MAIN + 0x10940)

    def sight(yaw, pitch):
        return (math.sin(yaw) * math.cos(pitch), math.sin(pitch), math.cos(yaw) * math.cos(pitch))

    def render(epoch, native_eye=(0., 1450., -1110.)):
        m.ww(MAIN + 0xb2c7e0, epoch)
        vec(eye, native_eye)
        vec(target, tuple(a+b for a,b in zip(native_eye,(100.,-170.,1110.))))
        assert call('crm_gun_return_view', MAIN, eye, target, eye, target, 0)
        origin = read(eye)
        ray = [t - a for t, a in zip(read(target), origin)]
        length = math.sqrt(sum(x * x for x in ray))
        return origin, [x / length for x in ray]

    for slot, actor, flags in ((11, 0, 0), (12, 0, 0), (11, 2, 0x1000), (12, 2, 0x80000000)):
        wall_z = -280.
        yaw, pitch = (.06, -.65)
        direction = sight(yaw, pitch)
        m.w(G + 0x5034, bytes([slot]))
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x78, flags)
        vec(body, (0., 0., 0.))
        m.wf(m.wstate + 0x28, pitch * 1.34)
        m.wf(m.wstate + 0x2c, 0.)
        m.ww(MAIN + 0xb2c7e0, 100)
        for i, c in enumerate(direction):
            m.wf(G + 0xa8 + 16 * i + 8, -c)
            m.wf(G + 0xa8 + 16 * i + 12, (0., 1500., -280.)[i])
        call('crm_gun_entry_seed', P, G, P + 0x7100, MAIN)
        eyes = []
        for step in range(50):
            sign = 1. if step % 2 else -1.
            vec(skeleton + 4 * 0x1f0 + 0x80, (sign * 35., 1550. + sign * 30., sign * 25.))
            origin, ray = render(100 + step)
            assert math.dist(ray, direction) < .001 and origin[2] >= wall_z, (slot, actor, step, origin)
            if step >= 20:
                eyes.append(origin)
        assert max(math.dist(eyes[0], a) for a in eyes) < .1, (slot, actor, eyes[:2])
        wall_z = None
        for step in range(50, 75):
            origin, ray = render(100 + step)
        vec(body, (83., 0., -75.))
        moved, ray = render(175)
        assert math.dist([b - a for a, b in zip(origin, moved)], (83., 0., -75.)) < .1
        for step, turn in enumerate([.025] * 5 + [-.025] * 10 + [.025] * 5):
            stick[0] = math.copysign(.5, turn)
            yaw += turn
            m.wf(P + 0xb4, yaw)
            # Native arm sway can change this field while the desired pitch
            # and the player's optical input stay unchanged.
            m.wf(P + 0x524, .045 * math.sin(.7 * step))
            origin, ray = render(176 + step)
            assert math.dist(ray, sight(yaw, pitch)) < .001, (slot, actor, step, ray)
            torso = [a - b for a, b in zip(read(body), origin)]
            torso[1] += 1450.
            flat = torso[0] * math.sin(yaw) + torso[2] * math.cos(yaw)
            depth = flat * math.cos(pitch) + torso[1] * math.sin(pitch)
            right = (-torso[0] * math.cos(yaw) + torso[2] * math.sin(yaw)) / depth
            up = (torso[1] * math.cos(pitch) - flat * math.sin(pitch)) / depth
            assert abs(right + .48) < .001 and abs(up + .075) < .001, (right, up)
        stick[0] = 0.
        gyro[:] = [.001, -.0015]
        for step in range(10):
            yaw += gyro[0]
            pitch += gyro[1]
            m.wf(P + 0xb4, yaw)
            m.wf(m.wstate + 0x28, pitch * 1.34)
            _, ray = render(196 + step)
            assert math.dist(ray, sight(yaw, pitch)) < .001
        gyro[:] = [0., 0.]

    # Real village jetty captures. The same shoulder zoom has a different
    # parallax at the hillside, a nearby target, and a fresh draw after a hit.
    cases = (
        (2.3046341, -.9079607, (-994.118, 2019.54, 1251.75), (1017.261, .001, -562.217), 1),
        (2.6247997, -.8658936, (-710.991, 1712.17, 1788.155), (618.156, .002, -550.614), 1),
        (2.6248000, -.8658937, (154.513, 998.476, 925.243), (836.874, 825.076, -275.44), 2),
    )
    pose = MAIN + 0xb2cd20
    for case, (yaw, pitch, offset, hit, kind) in enumerate(cases):
        for actor, flags in ((0, 0), (2, 0x1000)):
            epoch = 2000 + 100 * case + 50 * actor
            m.ww(MAIN + 0xb2c7e0, epoch)
            m.w(G + 0x503c, bytes([actor]))
            m.ww(G + 0x78, flags)
            m.w(G + 0x5034, bytes([11 + (case % 2)]))
            m.wq(pose, P)
            m.wq(pose + 8, m.gun)
            m.ww(pose + 0x10, 0x103)
            m.ww(pose + 0x14, 0)
            m.ww(pose + 0x18, 2)
            m.ww(pose + 0x1c, epoch)
            m.ww(pose + 0x2c, kind)
            vec(pose + 0x20, hit)
            vec(pose + 0xa0, (0., 0., 0.))
            vec(body, (0., 0., 0.))
            m.wf(m.wstate + 0x28, pitch * 1.34)
            for i, component in enumerate(sight(yaw, pitch)):
                m.wf(G + 0xa8 + 16*i + 8, -component)
                m.wf(G + 0xa8 + 16*i + 12, offset[i] + (1450. if i == 1 else 0.))
            call('crm_gun_entry_seed', P, G, P + 0x7100, MAIN)
            previous = sight(yaw, pitch)
            for step in range(17):
                origin, ray = render(epoch + step)
                expected = [t - e for t, e in zip(hit, origin)]
                distance = math.sqrt(sum(a*a for a in expected))
                assert math.dist(ray, [a/distance for a in expected]) < .001, (case, actor, step)
                assert math.dist(previous, ray) < .13 and ray[1] < -.6, (case, actor, step)
                previous = ray
            last_yaw = math.atan2(ray[0], ray[2])
            last_pitch = math.asin(ray[1])
            # Moving the original enemy cannot move the camera. The player's
            # horizontal turn takes ownership and follows its actual increment.
            vec(pose + 0x20, (2000., 4000., 0.))
            _, ray = render(epoch + 17)
            assert math.dist(previous, ray) < .0001
            stick[0] = .7
            m.wf(P + 0xb4, yaw + .03)
            _, ray = render(epoch + 18)
            assert math.dist(ray, sight(last_yaw + .03, last_pitch)) < .001
            stick[0] = 0.
    # Early steering keeps the current shoulder trajectory. In this near
    # case the endpoint of the shoulder arc is over 20 degrees from its
    # current angle, even though the selected landmark stays centered.
    paths = []
    yaw, pitch, offset, hit, kind = cases[1]
    for steer in (False, True):
        epoch = 5000 + 500 * steer
        m.ww(MAIN + 0xb2c7e0, epoch)
        m.ww(pose + 0x1c, epoch)
        m.ww(pose + 0x2c, kind)
        vec(pose + 0x20, hit)
        m.wf(m.wstate + 0x28, pitch * 1.34)
        for i, component in enumerate(sight(yaw, pitch)):
            m.wf(G + 0xa8 + 16*i + 8, -component)
            m.wf(G + 0xa8 + 16*i + 12, offset[i] + (1450. if i == 1 else 0.))
        call('crm_gun_entry_seed', P, G, P + 0x7100, MAIN)
        path = []
        for step in range(15):
            if steer and step == 6:
                stick[0] = .7
                m.wf(P + 0xb4, yaw + .012)
            path.append(render(epoch + step))
            assert math.dist(render(epoch + step)[0], path[-1][0]) < .05
        paths.append(path)
        stick[0] = 0.
    assert math.dist(paths[0][6][0], paths[1][6][0]) < 35., (paths[0][6][0], paths[1][6][0])
    for i, (kind, target_offset) in enumerate(((0, (0., -700., 3000.)),
                                                (1, (0., 1450., -1800.)),
                                                (2, (1., 1430., 45.)))):
        # No hit, behind the actor, and inside the player shoulder, respectively.
        epoch = 3500 + 100 * i
        m.ww(MAIN + 0xb2c7e0, epoch)
        m.ww(pose + 0x1c, epoch)
        m.ww(pose + 0x2c, kind)
        vec(pose + 0x20, target_offset)
        yaw, pitch = .1, -.5
        m.wf(m.wstate + 0x28, pitch * 1.34)
        for axis, component in enumerate(sight(yaw, pitch)):
            m.wf(G + 0xa8 + 16 * axis + 8, -component)
            m.wf(G + 0xa8 + 16 * axis + 12, (150., 1730., -910.)[axis])
        call('crm_gun_entry_seed', P, G, P + 0x7100, MAIN)
        for step in range(16):
            _, ray = render(epoch + step)
            assert math.dist(ray, sight(yaw, pitch)) < .001, (kind, target_offset, ray)
    # Repeatedly raise/lower over the same ground, including the real target
    # beside a wall. Calculate each new press's actual hit from the last view;
    # retaining the shoulder angle while the free eye retreats misses badly.
    tr, pin, vertical = MAIN+0xb2cc40, MAIN+0xb2c740, MAIN+0xb2c800
    m.wq(tr, P)
    m.ww(tr+8, 0x103)
    m.wq(pin+8, P)
    m.ww(pin+4, 1)
    m.wq(vertical+8, P)
    m.ww(vertical+4, 1)
    for index in (0, 1):
        yaw, pitch, offset, initial_hit, kind = cases[index]
        free_eye = tuple(a + b for a, b in zip(offset, (0., 1450., 0.)))
        ray = sight(yaw, pitch)
        for cycle in range(3):
            epoch = 7000 + 1000*index + 100*cycle
            m.ww(MAIN+0xb2c7e0, epoch)
            m.ww(P+0x114, 0x1010600)
            m.wq(MAIN+0x124ec50, 0x10)
            m.ww(pose+0x1c, epoch)
            m.ww(pose+0x2c, kind)
            travel = (initial_hit[1]-free_eye[1])/ray[1]
            real_hit = [a + travel*b for a,b in zip(free_eye,ray)]
            assert math.dist(real_hit,initial_hit) < 1., (index, cycle, real_hit)
            vec(pose+0x20,real_hit)
            for axis, component in enumerate(ray):
                m.wf(G+0xa8+16*axis+8, -component)
                m.wf(G+0xa8+16*axis+12, free_eye[axis])
            call('crm_gun_entry_seed', P, G, P+0x7100, MAIN)
            for step in range(17):
                shoulder, ray = render(epoch + step)
            m.wq(MAIN+0x124ec50, 0)
            for step in range(78):
                if step == 65:
                    collision_calls.clear()
                m.ww(P+0x114, 0x1030600 if step < 8 else 0x10000)
                t = min(1., step/13.)
                released = [a+t*(b-a) for a,b in zip(shoulder,free_eye)]
                shown, ray = render(epoch + 17 + step,released)
                optical = [x-y for x,y in zip(real_hit,shown)]
                dist = math.sqrt(sum(x*x for x in optical))
                assert math.dist(ray,[a/dist for a in optical]) < .001, (index, cycle, step)
                assert math.dist(render(epoch + 17 + step,released)[0],shown) < .01
            assert math.dist(ray,sight(yaw,pitch)) < .0003
            assert abs(m.rf(pin+0x10)-yaw) < .0003, (index, cycle, m.rf(pin+0x10))
            assert not collision_calls, (index, cycle, len(collision_calls))
            # Native Chase has finally reached this eye and ray. Verify it
            # owns the next frame, without a hidden permanent display clamp.
            vec(eye,free_eye)
            vec(target,[a + 3000.*b for a,b in zip(free_eye,ray)])
            m.ww(MAIN+0xb2c7e0,epoch+95)
            assert call('crm_gun_return_view',MAIN,eye,target,eye,target,0)
            m.ww(MAIN+0xb2c7e0,epoch+96)
            assert not call('crm_gun_return_view',MAIN,eye,target,eye,target,0)
    print('PASS machine-gun wall clearance, body framing, shared collision target, movement and manual handoff')

if __name__ == '__main__':
    main(*map(Path, sys.argv[1:]))
