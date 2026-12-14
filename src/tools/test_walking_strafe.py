"""Run the installed pad, motion and pre-IK branches for ordinary walking in ARM64."""
import math
import struct
import sys
from pathlib import Path

import crm_build
import patchdiff
from test_c6_special import G, M, MAIN, MODDELTA, P, STACK, STOP
from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as arm


def main(package, module):
    m = M(package, module)
    u = m.uc
    sdk = MAIN + 0x4000000
    rtld = MAIN + 0x6000000
    for name, address in (('sdk', sdk), ('rtld', rtld)):
        m.w(address, bytes(patchdiff.apply(name, package)))
    m.wq(MAIN + 0xb2c7a0, sdk + crm_build.SDK)
    m.wq(MAIN + 0xb2c7e8, rtld + crm_build.RTLD + 4)
    original = MAIN + 0x7000000
    m.ww(original, 0xd65f03c0)  # ret; record the forwarded arguments below
    m.wq(MAIN + 0xb2c7a8, original)
    m.wq(MAIN + 0x124ec50, 0)
    m.w(MAIN + 0x113176c, bytes([10]))
    m.ww(G + 0x28, 3)
    m.ww(G + 0x1a8, 0)
    m.wf(G + 0xa4, .5)
    m.ww(P + 0x114, 0)
    m.w(P + 0x11a, bytes([26]))
    # A valid linked model with pelvis 17 and both four-bone leg chains.
    for i in range(26):
        bone = P + 0x1000 + i * 0x200
        m.wq((P if i == 0 else bone - 0x200) + 0x108, bone)
        if i >= 17:
            parent = 0 if i == 17 else 17 if i == 22 else i - 1
            m.wq(bone + 0x78, P + 0x1000 + parent * 0x200)

    def set_reg(number, value):
        u.reg_write(getattr(arm, f'UC_ARM64_REG_X{number}'), value)

    def reg(number):
        return u.reg_read(getattr(arm, f'UC_ARM64_REG_X{number}'))

    def words(address, fmt):
        return struct.unpack(fmt, u.mem_read(address, struct.calcsize(fmt)))

    def run(start, end):
        u.emu_start(MAIN + start, MAIN + end, count=5000)
        assert u.reg_read(arm.UC_ARM64_REG_PC) == MAIN + end, hex(start)
        assert u.reg_read(arm.UC_ARM64_REG_SP) == STACK + 0x80000

    calls = []
    def observe(uc, address, size, label):
        if label == 'sdk':
            calls.append((label, *words(reg(2), '<3i')))
        elif label == 'gait':
            side, forward = (struct.unpack('<f', struct.pack('<I', uc.reg_read(s)))[0]
                             for s in (arm.UC_ARM64_REG_S0, arm.UC_ARM64_REG_S1))
            calls.append((label, reg(0), reg(1), reg(2), side, forward))
        else:
            calls.append((label, reg(0), reg(1), reg(2)))
    for label, address in (('sdk', sdk + crm_build.SDK + 0x404),
                           ('gait', MAIN + MODDELTA + m.sym['crm_walk_gait']),
                           ('original', original)):
        u.hook_add(UC_HOOK_CODE, observe, user_data=label, begin=address, end=address)

    mid, pad, p2 = P + 0x16000, P + 0x16200, MAIN + 0xb2c740
    frame = 100
    def poll(x, y, *, busy=False, mapped=0x2000009, advance=True):
        nonlocal frame
        frame += int(advance)
        m.ww(MAIN + 0xb2c7e0, frame)
        m.wq(MAIN + 0x124ec50, mapped)
        m.w(p2 + 0x70, struct.pack('<ii', x, y))
        m.w(mid, struct.pack('<4i', x // 32, y // 32, 47, -39))
        m.wq(pad + 0x18, mapped)
        m.ww(p2, 9 if busy else 1)
        for n, value in ((19, mid), (20, P), (21, G), (22, p2), (24, pad),
                         (25, MAIN), (26, 0), (27, 0), (28, mapped), (9, 1)):
            set_reg(n, value)
        run(0x1e0db4 if busy else 0x1c3564, 0x260aa0)
        assert words(mid + 8, '<ii') == (47, -39)
        assert words(p2, '<I') == (9 if busy else 0,)
        held = words(pad + 0x18, '<Q')[0]
        assert reg(8) == held
        return held

    def walk_action():
        set_reg(0, MAIN)
        set_reg(1, P)
        set_reg(30, STOP)
        u.emu_start(MAIN + MODDELTA + m.sym['crm_field_walk_action'], STOP, count=2000)
        return reg(0) & 0xffffffff

    def consume(site=0x311778, player=P, was_moving=False):
        calls.clear()
        for number in range(20, 30):
            set_reg(number, 0xabba0000 + number)
        set_reg(22, int(was_moving))
        set_reg(19, player)
        run(site, site + 4)
        assert reg(0) == reg(19) == player
        assert all(reg(n) == 0xabba0000 + n for n in range(20, 30) if n != 22)
        return list(calls)

    def owns_stride():
        set_reg(0, MAIN)
        set_reg(1, P)
        set_reg(30, STOP)
        u.emu_start(MAIN + MODDELTA + m.sym['crm_walk_owns_stride'], STOP, count=1000)
        assert u.reg_read(arm.UC_ARM64_REG_PC) == STOP
        return bool(reg(0))

    def rendered_view(yaw, pitch):
        # The native camera copy and the view the player can actually see may
        # point in opposite directions during free orbit.
        m.set_view(yaw + math.pi, .4, 1000.)
        sy, cy = math.sin(yaw), math.cos(yaw)
        sp, cp = math.sin(pitch), math.cos(pitch)
        m.w(G + 0xa8, struct.pack('<12f', -cy, -sy*sp, -sy*cp, 0,
                                  0, cp, -sp, 0, sy, -cy*sp, -cy*cp, 0))

    def wrapped(value):
        return math.atan2(math.sin(value), math.cos(value))

    # The SDK converts the axes into model space, then the native game
    # function updates P+0xa4. Use a rotated (orthonormal) local matrix so
    # accidentally applying a world vector twice will change the result.
    camera = P + 0x18000
    m.wq(MAIN + 0xb25e30, camera - 0x2a8)
    from test_playable_roles import ROLES
    for actor, story in ROLES:
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x78, story)
        for x, y, heading, view, pitch, busy in (
                (4096, 0, 0., 0., 0., False), (-4096, 0, 0., 0., 0., True),
                (4096, 0, 0., 1.6, .45, False), (-4096, 0, 0., 1.6, -.7, True),
                (2457, 3277, .75, -2.3, .45, False), (-2457, -3277, -1.1, 2.3, -.6, True),
                (4096, 4096, 1.5, +3.12, -.8, False), (0, -4096, -.4, -.4, 1.5707, True),
                (0, 4096, 0., math.pi, .2, False), (0, 1590, -1.4, .8, .3, True)):
            m.w(P + 0xa4, struct.pack('<3f', 100., 200., 300.))
            m.w(P + 0x2a8, struct.pack('<3f', 100., 200., 300.))
            m.w(P + 0x18, struct.pack('<12f', 0,0,1,100, 0,1,0,200, -1,0,0,300))
            m.wf(P + 0xb4, heading)
            rendered_view(view, pitch)
            geometry = bytes(u.mem_read(G + 0xa8, 0xc0))
            poll(0, 0, mapped=0)
            held = poll(x, y, busy=busy)
            assert held == 0x2000009
            desired = walk_action()
            assert desired in (1, 2)
            set_reg(19, P)
            set_reg(20, pad)
            set_reg(8, 0)
            run(0x315f94, 0x315fc0 if desired == 1 else 0x3166cc)
            set_reg(9, 0)
            if desired == 1:
                run(0x30d838, 0x30d880)
            else:
                run(0x30d9c8, 0x30d9fc)
            radius = math.hypot(x, y)
            amplitude = min(1., radius / 4096.)
            assert words(mid, '<ii') == (x // 32, y // 32)
            assert abs(m.rf(MAIN + 0xb2cc30) - amplitude) < .0001
            assert words(MAIN + 0xb2cc38, '<Q') == (P,)
            # Exercise the installed native cMot3 advance, not just the
            # scalar stored by our pad callback.
            m.ww(P + 0x114, desired << 8)
            m.wf(P + 0x228 + 0xdc, 1.5)
            set_reg(0, P + 0x228)
            run(0x2b8f38, 0x2b8f3c)
            rate = struct.unpack('<f', struct.pack('<I', u.reg_read(arm.UC_ARM64_REG_S1)))[0]
            assert abs(rate - 1.5 * amplitude) < .001, (rate, amplitude)
            m.ww(P + 0x114, 0)
            assert words(p2 + 0x70, '<ii') == (x, y)
            facing = m.rf(P + 0xb4)
            assert abs(wrapped(facing - heading)) <= .08501
            if abs(wrapped(view - heading)) > .15:
                assert abs(wrapped(view - facing)) < abs(wrapped(view - heading))
            else:
                assert abs(wrapped(facing - heading)) < .001
            assert poll(x, y, busy=not busy, advance=False) == held
            assert m.rf(P + 0xb4) == facing and owns_stride()
            assert consume() == [('sdk', x, y, 0)]
            pos = words(P + 0xa4, '<3f')
            scale = 29. / max(4096., math.hypot(x, y))
            dx = (math.sin(view)*y - math.cos(view)*x)*scale
            dz = (math.cos(view)*y + math.sin(view)*x)*scale
            assert math.dist(pos, (100.+dx, 200., 300.+dz)) < .002, (actor, x, y, pos)
            assert m.rf(P + 0xb4) == facing
            assert reg(22) == 1, 'new displacement must schedule native Chase anchor update'
            # Run the native model update, then the native conditional publisher.
            # The collision pass between these two runs in Eden with world geometry.
            run(0x31177c, 0x311780)
            run(0x311824, 0x311840)
            anchor = words(camera + 0x1e0, '<12f')
            assert math.dist(anchor[3::4], pos) < .002, (anchor[3::4], pos)
            assert consume() == [] and words(P + 0xa4, '<3f') == pos
            assert reg(22) == 0, 'duplicate tick set the movement flag'
            gait, = consume(0x2b8098)
            assert gait[:4] == ('gait', P, MAIN, 1)
            local = ((math.cos(facing)*dx - math.sin(facing)*dz)/(radius*scale),
                     (math.sin(facing)*dx + math.cos(facing)*dz)/(radius*scale))
            assert math.dist(gait[4:], local) < .001, (gait, local)
            if local[1] > -.15:
                assert desired == 1
            elif local[1] < -.40:
                assert desired == 2
            assert bytes(u.mem_read(G + 0xa8, 0xc0)) == geometry

    # Release while the native clip is still playing. Its horizontal root
    # remains owned until idle, and a weapon or run takes ownership immediately.
    for state, axes in ((0x100, (-4096, 0)), (0x200, (0, -4096))):
        m.ww(P + 0x114, state)
        assert poll(*axes) & 3
        assert owns_stride() and consume() == [('sdk', *axes, 0)]
        facing = m.rf(P + 0xb4)
        rendered_view(facing + 2., 0.)
        assert poll(0, 0, mapped=0) == 0
        assert owns_stride() and consume() == [] and reg(22) == 0
        assert consume(was_moving=True) == [] and reg(22) == 1
        assert consume(0x2b8098)[0][:4] == ('gait', P, MAIN, 0)
        assert m.rf(P + 0xb4) == facing
        for buttons in (0x10, 0x800, 0x40):
            m.wq(MAIN + 0x124ec50, buttons)
            assert not owns_stride()
        m.ww(P + 0x114, 0)
        assert poll(0, 0, mapped=0) == 0 and not owns_stride()

    # From a face-on view, travel immediately while the body follows one
    # short arc. Exercise both sides of the yaw seam and both pad paths.
    for actor, story in ROLES:
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x78, story)
        for dt in (.5, 1.):
            m.wf(G + 0xa4, dt)
            for x, y, offset in ((0, 4096, math.pi), (-4096, 0, -3.12), (4096, 0, 3.12)):
                previous = .46
                view = wrapped(previous + offset)
                m.wf(P + 0xb4, previous)
                rendered_view(view, -.35)
                poll(0, 0, mapped=0)
                geometry = bytes(u.mem_read(G + 0xa8, 0xc0))
                steps, errors = [], []
                for i in range(round(15 / dt)):
                    old_pos = words(P + 0xa4, '<3f')
                    poll(x, y, busy=bool(i % 2))
                    facing = m.rf(P + 0xb4)
                    steps.append(wrapped(facing - previous))
                    errors.append(abs(wrapped(view - facing)))
                    assert consume() == [('sdk', x, y, 0)]
                    pos = words(P + 0xa4, '<3f')
                    speed = 58 * dt / 4096
                    expected = (old_pos[0] + (math.sin(view)*y - math.cos(view)*x)*speed,
                                old_pos[1], old_pos[2] + (math.cos(view)*y + math.sin(view)*x)*speed)
                    assert math.dist(pos, expected) < .02, (actor, i, pos, expected)
                    assert bytes(u.mem_read(G + 0xa8, 0xc0)) == geometry
                    previous = facing
                assert errors[round(9 / dt)-1] < math.radians(5), (actor, dt, errors)
                assert errors[-1] < .003
                assert all(b <= a + .001 for a, b in zip(errors, errors[1:]))
                assert sum(map(abs, steps)) <= math.pi + .004
                peak = max(map(abs, steps))
                assert 0. < abs(steps[0]) < peak * .5 and peak <= .641 * dt
                assert abs(steps[-1]) < .001
                for lateral in (-4096, 4096, -4096):
                    poll(lateral, 0)
                    assert abs(wrapped(m.rf(P + 0xb4) - previous)) < .003
    m.wf(G + 0xa4, .5)

    # Releasing mid-pivot stops the actor. The next walk uses the new
    # user-selected view and starts easing in again, even after a long tick.
    poll(0, 0, mapped=0)
    m.wf(P + 0xb4, 0.)
    rendered_view(3.1, .2)
    for _ in range(4):
        poll(0, 4096)
    stopped = m.rf(P + 0xb4)
    assert .3 < stopped < 1.
    poll(0, 0, mapped=0)
    rendered_view(-2., -.75)
    geometry = bytes(u.mem_read(G + 0xa8, 0xc0))
    for _ in range(4):
        poll(0, 0, mapped=0)
        assert m.rf(P + 0xb4) == stopped and consume() == []
    poll(-4096, 0)
    resumed = m.rf(P + 0xb4)
    assert 0. < stopped - resumed < .06
    m.wf(G + 0xa4, 3.)
    poll(-4096, 0)
    assert 0. < resumed - m.rf(P + 0xb4) <= .641
    assert bytes(u.mem_read(G + 0xa8, 0xc0)) == geometry
    m.wf(G + 0xa4, .5)

    for off, fmt, value in (
            (MAIN + 0xb2c7e0, '<I', frame + 9), (MAIN + 0xb2cc4c, '<I', 2),
            (G + 0x5020, '<I', 99), (G + 0x28, '<B', 4), (G + 0x1a8, '<I', 1 << 28),
            (P + 0x114, '<H', 0x600), (MAIN + 0x124ec50, '<Q', 0x10),
            (MAIN + 0x124ec50, '<Q', 0x800), (MAIN + 0x124ec50, '<Q', 0x40)):
        poll(4096, 0)
        old = bytes(u.mem_read(off, struct.calcsize(fmt)))
        m.w(off, struct.pack(fmt, value))
        assert consume() == [('original', 1, MAIN, P)], (hex(off), value)
        m.w(off, old)
    poll(-4096, 0)
    assert consume(0x2b8098, P+0x7000) == [('original', 3, MAIN, P+0x7000)]
    print('PASS camera-relative axes and Chase anchors in nine playable contexts, forward/back native clips, '
          'moving face-on pivots at 30/60 Hz, same-tick dedupe, neutral root ownership, gait and action guards')


if __name__ == '__main__':
    main(*(Path(p) for p in sys.argv[1:]))
