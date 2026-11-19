"""Exercise both aim consumers and the SDK failure/disconnect paths."""
import math
from pathlib import Path
import struct
import sys

import elf2nso
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED
from unicorn.arm64_const import *
from test_c6_special import G, M, MAIN, MODDELTA, P, STOP


def test_lookat(m, run):
    u = m.uc
    ctrl = MAIN + 0x1131718
    camera = ctrl + 0x88
    current = ctrl + 0x58
    interpolation = ctrl + 0x280
    processor = ctrl + 0x530
    smoother = P + 0xc000
    m.wq(ctrl + 0x7b0, processor)
    m.wq(MAIN + 0xb25e30, ctrl)
    m.wq(MAIN + 0xb25e70, smoother)
    m.w(ctrl + 0x54, b'\x0b')
    m.w(G + 0xa4, struct.pack('<f', 1.0))

    seed = struct.pack('<8f', -2100, 1700, 4700, 340, 800, 6200, .09, 50)
    old = struct.pack('<8f', -2300, 1450, 4500, 220, 850, 5500, 0, 45)
    inf = float('inf')
    nan = float('nan')
    # The village capture has a finite follow target, but NaN eye and FOV.
    failure = struct.pack('<8f', nan, nan, nan, 911.885, 139.704, -5652.936, 0, nan)
    coincident = struct.pack('<8f', 100, 200, 300, 100, 200, 300, 0, 45)
    bad_roll = struct.pack('<8f', -2300, 1450, 4500, 220, 850, 5500, inf, 45)
    constructor_seeds = []
    poison_native_result = False

    def constructor(uc, address, *_):
        assert uc.reg_read(UC_ARM64_REG_X0) == processor
        param = bytes(uc.mem_read(uc.reg_read(UC_ARM64_REG_X1) + 0xa4, 32))
        constructor_seeds.append(param)
        m.w(processor + 0xac, failure if poison_native_result else param)
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    u.hook_add(UC_HOOK_CODE, constructor, begin=MAIN + 0x176d0, end=MAIN + 0x176d0)
    def native_trig(uc, address, *_):
        angle, = struct.unpack('<f', uc.reg_read(UC_ARM64_REG_S0).to_bytes(4, 'little'))
        y = math.cos(angle) if address == MAIN + 0x654050 else math.sin(angle)
        uc.reg_write(UC_ARM64_REG_S0, int.from_bytes(struct.pack('<f', y), 'little'))
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    for offset in (0x654050, 0x654060):
        u.hook_add(UC_HOOK_CODE, native_trig, begin=MAIN + offset, end=MAIN + offset)
    m.w(G + 0x14c, old)
    for original, expected, poison_native_result in (
        (seed, seed, False), (failure, old, False),
        (coincident, old, False), (bad_roll, old, False), (seed, seed, True),
    ):
        m.w(camera + 0xa4, original)
        run(0x1067c, [(UC_ARM64_REG_X0, processor), (UC_ARM64_REG_X1, camera)])
        assert constructor_seeds[-1] == expected
        assert bytes(u.mem_read(processor + 0xac, 32)) == expected
        assert bytes(u.mem_read(camera + 0xa4, 32)) == original

    def transition():
        run(0x1200c, [(UC_ARM64_REG_X0, interpolation), (UC_ARM64_REG_X1, current)])

    def recovery(current_pose, previous_pose, last_pose, recent_pose, expected, frames=3.0):
        m.w(current, current_pose)
        m.w(interpolation, previous_pose + struct.pack('<2f', frames, frames))
        m.w(G + 0x14c, last_pose)
        m.w(smoother + 0x100, recent_pose)
        m.ww(smoother + 0xf8, 0x80)
        m.w(processor + 0xac, failure)
        transition()
        result = bytes(u.mem_read(interpolation, 32))
        for actual, wanted in zip(struct.unpack('<8f', result), struct.unpack('<8f', expected)):
            assert math.isclose(actual, wanted, abs_tol=1.0)
        assert bytes(u.mem_read(processor + 0xac, 32)) == result
        assert bytes(u.mem_read(interpolation + 0x20, 8)) == bytes(8)
        assert bytes(u.mem_read(smoother + 0xf8, 4)) == struct.pack('<I', 0x81)
        # Execute the actual game smoother. The patched reset must replace both slots.
        run(0x12040, [(UC_ARM64_REG_X0, smoother), (UC_ARM64_REG_X1, interpolation)])
        assert bytes(u.mem_read(smoother + 0x100, 32)) == result
        assert bytes(u.mem_read(smoother + 0x130, 32)) == result
        assert bytes(u.mem_read(smoother + 0xf8, 4)) == struct.pack('<I', 0x80)
        m.w(camera + 0xa4, result)
        run(0x12078, [(UC_ARM64_REG_X0, camera)])
        assert all(math.isfinite(value)
                   for value in struct.unpack('<12f', u.mem_read(camera, 48)))

    recovery(failure, failure, failure, old, old)
    recovery(seed, failure, failure, failure, seed)
    recovery(coincident, failure, old, failure, old)
    recovery(seed, old, old, old, seed, frames=nan)
    reversed_seed = seed[12:24] + seed[:12] + seed[24:]
    recovery(seed, reversed_seed, old, old, seed, frames=2.0)

    # No usable history, including a poisoned body heading. Use a finite pose at Leon.
    m.w(P + 0xa4, struct.pack('<3f', 857, 0, -5450))
    m.wf(P + 0xb4, nan)
    fallback = struct.pack('<8f', 857, 1900, -7950, 857, 1000, -5450, 0, 45)
    recovery(failure, failure, failure, failure, fallback)

    # A valid transition keeps the native blend. Compare the patched call site with
    # the same native routine entered directly from an equivalent initial state.
    m.w(current, seed)
    m.w(interpolation, old + struct.pack('<2f', 3.0, 0.0))
    m.w(smoother + 0x100, old)
    m.ww(smoother + 0x12c, 0)
    args = [(UC_ARM64_REG_X0, interpolation), (UC_ARM64_REG_X1, current)]
    for reg, value in args:
        u.reg_write(reg, value)
    u.reg_write(UC_ARM64_REG_X30, STOP)
    u.emu_start(MAIN + 0x13770, STOP, count=8000)
    expected = bytes(u.mem_read(interpolation, 40))
    for mode in (0x0b, 0x0a, 0x0f):
        m.w(ctrl + 0x54, bytes([mode]))
        m.w(current, seed)
        m.w(interpolation, old + struct.pack('<2f', 3.0, 0.0))
        transition()
        assert bytes(u.mem_read(interpolation, 40)) == expected
    print('PASS LookAt constructor, captured NaN recovery, native smoothing and normal transitions')

    def view():
        run(0x12078, [(UC_ARM64_REG_X0, camera)])

    m.w(G + 0x14c, old)
    for mode in (0x0a, 0x0b):
        m.w(ctrl + 0x54, bytes([mode]))
        for bad_pose in (failure, coincident):
            m.w(smoother + 0x100, bad_pose)
            m.w(smoother + 0x130, bad_pose)
            m.w(camera + 0xa4, bad_pose)
            view()
            assert bytes(u.mem_read(camera + 0xa4, 32)) == old
            assert bytes(u.mem_read(smoother + 0x100, 32)) == old
            assert bytes(u.mem_read(smoother + 0x130, 32)) == old
            assert all(math.isfinite(x) for x in struct.unpack('<12f', u.mem_read(camera, 48)))

    # Simulate the legacy view wrapper producing a broken matrix, after the
    # renderer accepted a healthy smoother pose.
    damaged_view = False

    def break_aim_view(uc, address, *_):
        nonlocal damaged_view
        if damaged_view:
            damaged_view = False
            m.wf(camera, nan)
            m.w(camera + 0xa4, failure)
            uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    u.hook_add(UC_HOOK_CODE, break_aim_view, begin=MAIN + 0x5793d8, end=MAIN + 0x5793d8)
    for mode in (0x0a, 0x0b, 0x0f):
        m.w(ctrl + 0x54, bytes([mode]))
        m.w(camera, bytes(0xf8))
        m.w(camera + 0xa4, seed)
        u.reg_write(UC_ARM64_REG_X0, camera)
        u.reg_write(UC_ARM64_REG_X30, STOP)
        u.emu_start(MAIN + 0x5793d8, STOP, count=8000)
        expected = bytes(u.mem_read(camera, 0xf8))
        m.w(camera, bytes(0xf8))
        m.w(camera + 0xa4, seed)
        view()
        assert bytes(u.mem_read(camera, 0xf8)) == expected
        if mode == 0x0f:
            continue
        damaged_view = True
        view()
        assert not damaged_view
        assert bytes(u.mem_read(camera + 0xa4, 32)) == seed
        assert all(math.isfinite(x) for x in struct.unpack('<12f', u.mem_read(camera, 48)))
    print('PASS late camera recovery after smoothing and legacy aim view; original healthy output preserved')



def test_action_camera(m, run):
    u = m.uc
    pad, transition = MAIN + 0xb2c740, MAIN + 0xb2cc40
    position = P + 0xa4
    source = (-320., 1600., -540., 240., 450., 480.)
    cam = P + 0x3400
    matrix = P + 0x3500
    m.w(matrix, struct.pack('<12f', 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0))
    m.w(G + 0x28, b'\x03')
    m.ww(G + 0x5020, 0x100)
    m.ww(G + 0x5028, 900)
    m.ww(G + 0x5090, 0)
    m.wf(G + 0xa4, 1.)
    m.wf(G + 0x168, 45.)
    m.wf(P + 0xb4, 0.)
    m.ww(MAIN + 0x113176c, 10)

    def run_hook(site, registers):
        end = MAIN + site + 4
        hook = u.hook_add(UC_HOOK_CODE, lambda uc, *_: uc.emu_stop(), begin=end, end=end)
        try:
            run(site, registers)
        finally:
            u.hook_del(hook)

    def atan2(uc, address, *_):
        args = [struct.unpack('<f', uc.reg_read(reg).to_bytes(4, 'little'))[0]
                for reg in (UC_ARM64_REG_S0, UC_ARM64_REG_S1)]
        uc.reg_write(UC_ARM64_REG_S0, int.from_bytes(struct.pack('<f', math.atan2(*args)), 'little'))
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    hook = u.hook_add(UC_HOOK_CODE, atan2, begin=MAIN + 0x654090, end=MAIN + 0x654090)
    epoch = 50
    for state, left, invalidation, expect in (
        (0x0b00, 0, 'none', True),
        (0x0b00, 1200, 'none', True),
        (1, 1500, 'none', True),
        (2, -1700, 'none', True),
        (3, 2200, 'none', True),
        (0x0b00, 1200, 'lingering', True),
        (3, 2200, 'lingering', True),
        (3, 0, 'none', False),
        (3, 2200, 'reset', False),
        (3, 2200, 'expired', False),
        (1, 1500, 'dead', False),
        (1, 1500, 'menu', False),
        (0x03010004, 2200, 'none', False),  # Farm kick uses the base camera handoff.
        (0x0600, 2200, 'none', False),
    ):
        epoch += 10
        m.ww(MAIN + 0xb2c7e0, epoch)
        m.ww(pad + 0x1c, epoch)
        m.w(pad + 0x70, struct.pack('<ii', left, 0))
        m.w(transition, struct.pack('<QIIIIfffI6f', P, 0x100, 5, 0x41, 0,
                                    .1, -.2, .25, 1, *(1.,) * 6))
        m.w(G + 0x14c, struct.pack('<6f', *source))
        m.w(position, struct.pack('<3f', 100, 200, 300))
        m.ww(P + 0x114, state)
        m.wq(MAIN + 0x124ec50, 0x10 if state == 0x600 else 0x800 if state == 0xb00 else 0)
        run_hook(0x216738, [(UC_ARM64_REG_X0, 1), (UC_ARM64_REG_X1, P),
                       (UC_ARM64_REG_X2, 0x100), (UC_ARM64_REG_X3, transition)])
        m.ww(MAIN + 0xb2c7e0, epoch + 1)
        m.ww(P + 0x114, 0)
        m.wq(MAIN + 0x124ec50, 0)
        m.w(position, struct.pack('<3f', 160, 200, 320))
        if invalidation == 'lingering':
            m.ww(MAIN + 0x113176c, 17)
            run_hook(0x216738, [(UC_ARM64_REG_X0, 1), (UC_ARM64_REG_X1, P),
                               (UC_ARM64_REG_X2, 0x100), (UC_ARM64_REG_X3, transition)])
            m.ww(MAIN + 0x113176c, 10)
        elif invalidation == 'reset':
            m.ww(transition + 0xc, 6)
        elif invalidation == 'expired':
            m.ww(MAIN + 0xb2c7e0, epoch + 7)
        elif invalidation == 'dead':
            m.ww(G + 0x5028, 0)
        elif invalidation == 'menu':
            m.ww(G + 0x5090, 0x20)
        run_hook(0x27e454, [(UC_ARM64_REG_X21, pad), (UC_ARM64_REG_X25, G), (UC_ARM64_REG_X26, P)])
        flags, = struct.unpack('<I', u.mem_read(transition + 0x10, 4))
        if not expect:
            assert flags == 0x41, (hex(state), invalidation, hex(flags))
            m.ww(G + 0x5028, 900)
            m.ww(G + 0x5090, 0)
            continue
        assert flags == (0x47 if state == 0xb00 else 0x145), (hex(state), hex(flags))
        assert struct.unpack('<6f', u.mem_read(transition + 0x28, 24)) == source

        # Execute the original shared gun/standing restore after the resume hook.
        for r, value in ((UC_ARM64_REG_X0, transition), (UC_ARM64_REG_X1, pad),
                         (UC_ARM64_REG_X2, pad + 0xc0), (UC_ARM64_REG_X3, epoch),
                         (UC_ARM64_REG_X4, 0), (UC_ARM64_REG_X30, STOP)):
            u.reg_write(r, value)
        u.emu_start(MAIN + 0x21fdd4, STOP, count=4000)
        assert u.reg_read(UC_ARM64_REG_PC) == STOP and u.reg_read(UC_ARM64_REG_W0) == 1
        assert m.rf(transition + 0x14) == (18. if state == 0xb00 else 12.)
        assert m.rf(pad + 0xc0) == .25

        for tick, dx, dz, shifted in ((1, 60, 20, True), (1, 60, 20, False), (2, 75, 40, True)):
            m.ww(MAIN + 0xb2c7e0, epoch + tick)
            m.w(position, struct.pack('<3f', 100 + dx, 200, 300 + dz))
            m.w(cam, struct.pack('<12f', *source[:3], 0, 0, 0, *source[3:], 0, 45, 0))
            run_hook(0x5cccd4 if tick == 1 else 0x5d2a24,
                [(UC_ARM64_REG_X0, transition), (UC_ARM64_REG_X1, matrix),
                 (UC_ARM64_REG_X2, cam), (UC_ARM64_REG_X3, 0), (UC_ARM64_REG_S0, 0x3f800000)])
            expected = tuple(point + (dx, 0, dz)[i % 3] for i, point in enumerate(source))
            assert struct.unpack('<6f', u.mem_read(transition + 0x28, 24)) == expected
            if shifted:
                assert m.rf(cam) > source[0]
    u.hook_del(hook)
    print('PASS knife release, action movement handoff, and preservation of the native farm kick camera')


    # Exercise the display boundary with a 12-degree yaw/pitch jump.
    turn = MAIN + MODDELTA + m.sym['crm_knife_stabilize_view']
    m.wf(G + 0xa4, .5)
    target = cam + 0x0c
    m.w(cam, struct.pack('<3f', 200., 400., 50.))
    for state, epoch, destination, hold, expected in (
            (0, 500, (200., 400., 1050.), False, False),
            (0xb00, 501, (420., 100., 1500.), True, True),
            (0xb00, 502, (420., 100., 1500.), False, True),
            (0x100, 503, (420., 100., 1500.), False, True),
            (0x100, 539, (420., 100., 1500.), False, False),
            (0x600, 540, (420., 100., 1500.), False, False)):
        m.ww(P + 0x114, state)
        m.ww(MAIN + 0xb2c7e0, epoch)
        m.w(target, struct.pack('<3f', *destination))
        for reg, value in ((UC_ARM64_REG_X0, MAIN), (UC_ARM64_REG_X1, cam),
                           (UC_ARM64_REG_X2, target), (UC_ARM64_REG_X3, hold),
                           (UC_ARM64_REG_X30, STOP), (UC_ARM64_REG_S0, 0)):
            u.reg_write(reg, value)
        u.emu_start(turn, STOP, count=8000)
        assert u.reg_read(UC_ARM64_REG_PC) == STOP
        assert u.reg_read(UC_ARM64_REG_W0) == expected
        x, y, z = struct.unpack('<3f', u.mem_read(target, 12))
        if hold:
            assert math.isclose(x, 200., abs_tol=0.01) and math.isclose(y, 400., abs_tol=0.01)
        elif expected:
            assert 0 < math.atan2(x - 200., z - 50.) < .106
            assert -.106 < math.atan2(y - 400., math.hypot(x - 200., z - 50.)) < 0
        else:
            assert (x, y, z) == destination
    obstructed = False

    def view_ray(uc, address, *_):
        uc.reg_write(UC_ARM64_REG_X0, int(obstructed))
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    eye = (200., 400., 50.)
    view = (200., 400., 1050.)
    ray = MAIN + 0x10940
    ray_hook = u.hook_add(UC_HOOK_CODE, view_ray, begin=ray, end=ray)
    try:
        m.ww(MAIN + 0xb2c7b0, 2000)
        for state, epoch, pos, camera_eye, output, expected in (
                (0, 600, 10., 200., 200., False),
                (0xb00, 601, 10., 200., 200., False),
                (0x100, 602, 45., 200., 235., True),
                (0x100, 603, 80., 200., 270., True),
                (0x100, 604, 80., 800., 430., True),
                (0x100, 605, 80., 900., 900., False)):
            obstructed = epoch == 605
            m.ww(P + 0x114, state)
            m.ww(MAIN + 0xb2c7e0, epoch)
            m.wf(P + 0xa4, pos)
            m.w(cam, struct.pack('<3f', camera_eye, *eye[1:]))
            m.w(target, struct.pack('<3f', camera_eye, *view[1:]))
            for reg, value in ((UC_ARM64_REG_X0, MAIN), (UC_ARM64_REG_X1, cam),
                               (UC_ARM64_REG_X2, target), (UC_ARM64_REG_X3, 0),
                               (UC_ARM64_REG_X30, STOP), (UC_ARM64_REG_S0, 0)):
                u.reg_write(reg, value)
            u.emu_start(turn, STOP, count=8000)
            assert u.reg_read(UC_ARM64_REG_PC) == STOP
            assert u.reg_read(UC_ARM64_REG_W0) == expected
            assert math.isclose(m.rf(cam), output, abs_tol=.01), (epoch, m.rf(cam), output)
            assert math.isclose(m.rf(target), output, abs_tol=.01)
    finally:
        u.hook_del(ray_hook)
    print('PASS knife display follows movement through native hold, limits position steps and respects walls')


    def call(name, *regs):
        for reg, value in (*regs, (UC_ARM64_REG_X30, STOP)):
            u.reg_write(reg, value)
        u.emu_start(MAIN + MODDELTA + m.sym[name], STOP, count=8000)
        assert u.reg_read(UC_ARM64_REG_PC) == STOP
        return u.reg_read(UC_ARM64_REG_W0)

    # Replay the farm reaction with a static display eye, normal Chase
    # movement, a camera collision, and an immediate weapon transition.
    for scenario in ('freeze', 'replay', 'healthy', 'wall', 'gun', 'kick'):
        obstructed = scenario == 'wall'
        camera_ray = MAIN + 0x10940
        rh = u.hook_add(UC_HOOK_CODE, view_ray, begin=camera_ray, end=camera_ray)
        try:
            m.ww(MAIN + 0xb2c7b0, 2100)
            m.wq(MAIN + 0x124ec50, 0)
            for t, (state, px, ex) in enumerate(((0x05010001, 0., 0.), (0x10100, 32., 0.),
                                                  (0x10100, 64., 0.), (0x10100, 96., 96.))):
                if scenario == 'replay' and t == 2:
                    ex = 32.
                if scenario == 'healthy':
                    ex = px
                if scenario == 'gun' and t:
                    state = 0x600
                if scenario == 'kick' and not t:
                    state = 0x03010004
                m.ww(P + 0x114, state)
                m.ww(MAIN + 0xb2c7e0, 609+t)
                m.w(position, struct.pack('<3f', px, 0., 0.))
                m.w(cam, struct.pack('<6f', ex, 1800., -1500., ex, 1450., 0.))
                changed = call('crm_hit_return_view', (UC_ARM64_REG_X0, MAIN),
                               (UC_ARM64_REG_X1, cam), (UC_ARM64_REG_X2, target))
                expect = scenario in ('freeze', 'replay') and t in (1,2)
                assert changed == expect, (scenario,t,changed)
                assert m.rf(cam) == (px if expect else ex)
        finally:
            u.hook_del(rh)
    print('PASS stalled farm hit exit tracks Leon; unobstructed Chase, walls, kick and guns retain native output')

    def float_bits(value):
        return struct.unpack('<I', struct.pack('<f', value))[0]

    reader = MAIN + 0x2b5a68
    def mapped_stick(uc, address, *_):
        uc.reg_write(UC_ARM64_REG_W0, active)
        uc.reg_write(UC_ARM64_REG_S1, float_bits(vertical))
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))
    reader_hook = u.hook_add(UC_HOOK_CODE, mapped_stick, begin=reader, end=reader)
    try:
        for active, vertical, expected in ((0, 0., 1), (1, 0., 2), (1, -.2, 3), (1, .3, 3)):
            assert call('crm_knife_stick_mode', (UC_ARM64_REG_X0, reader), (UC_ARM64_REG_X1, matrix)) == expected
            assert abs(m.rf(matrix) - vertical) < 1.e-6
    finally:
        u.hook_del(reader_hook)

    m.w(position, struct.pack('<3f', 0., 0., 0.))
    m.w(cam, struct.pack('<3f', 0., 1500., -1000.))
    m.w(target, struct.pack('<3f', 1000., 1500., -1000.))
    m.ww(P + 0x114, 0x00010b00)
    m.ww(MAIN + 0xb2c7e0, 620)
    assert call('crm_knife_stabilize_view', (UC_ARM64_REG_X0, MAIN),
                (UC_ARM64_REG_X1, cam), (UC_ARM64_REG_X2, target),
                (UC_ARM64_REG_X3, 0), (UC_ARM64_REG_S0, float_bits(50.)))
    assert 25 < math.degrees(math.atan2(m.rf(target), m.rf(target + 8) + 1000.)) < 35

    def shoulder_x(eye, ray, fov):
        yaw = math.atan2(ray[0], ray[2])
        pitch = math.atan2(ray[1], math.hypot(ray[0], ray[2]))
        x, y, z = -eye[0], 1550. - eye[1], -eye[2]
        depth = ((x * math.sin(yaw) + z * math.cos(yaw)) * math.cos(pitch)
                 + y * math.sin(pitch))
        return (x * math.cos(yaw) - z * math.sin(yaw)) / (depth * math.tan(math.radians(fov / 2)) * 16 / 9)

    # Both shoulders and steep pitch. Move the eye across Leon and change
    # FOV while he draws, then reverse the native ray while holding the knife.
    for sign, epoch in ((-1, 625), (1, 635)):
        for frame, (offset, pan, fov) in enumerate(((240, .04, 57), (140, -.1, 48),
                                                    (0, -.2, 48), (-120, .25, 52))):
            eye = (sign * offset, 2250., -1250.)
            ray = (sign * pan * 1000., -630., 1000.)
            m.w(cam, struct.pack('<3f', *eye))
            m.w(target, struct.pack('<3f', *(a + b for a, b in zip(eye, ray))))
            m.ww(P + 0x114, 0 if frame == 0 else 0xb00)
            m.ww(MAIN + 0xb2c7e0, epoch + frame)
            call('crm_knife_stabilize_view', (UC_ARM64_REG_X0, MAIN),
                 (UC_ARM64_REG_X1, cam), (UC_ARM64_REG_X2, target),
                 (UC_ARM64_REG_X3, 0), (UC_ARM64_REG_S0, float_bits(fov)))
            if frame == 0:
                anchor = shoulder_x(eye, ray, fov)
            else:
                shown = struct.unpack('<3f', u.mem_read(target, 12))
                assert abs(shoulder_x(eye, [b-a for a,b in zip(eye, shown)], fov) - anchor) < .001

    # An idle Leon at the typewriter: the native ready and lower tables move
    # closer and turn toward Ashley. None of these transitions is stick input.
    m.ww(MAIN + 0xb2c7b0, 0)
    m.ww(MAIN + 0xb2c7b4, 0)
    stable_eye = (100., 2200., -1200.)
    stable_ray = (-100., -650., 1200.)
    ray_hook = u.hook_add(UC_HOOK_CODE, view_ray, begin=MAIN + 0x10940, end=MAIN + 0x10940)
    try:
        for tick, phase in enumerate((0, 0xb00, 0x4010b00, 0x1010b00, 0x00030b00)):
            obstructed = False
            if phase == 0x00030b00:
                m.ww(MAIN + 0xb2c7b0, 18000)  # walking input before the first position change
            native_eye = stable_eye if not tick else (320., 2000., -820.)
            native_ray = stable_ray if not tick else (500., -810., 700.)
            m.w(cam, struct.pack('<3f', *native_eye))
            m.w(target, struct.pack('<3f', *(a + b for a, b in zip(native_eye, native_ray))))
            m.ww(P + 0x114, phase)
            m.ww(MAIN + 0xb2c7e0, 642 + tick)
            call('crm_knife_stabilize_view', (UC_ARM64_REG_X0, MAIN),
                 (UC_ARM64_REG_X1, cam), (UC_ARM64_REG_X2, target),
                 (UC_ARM64_REG_X3, 1), (UC_ARM64_REG_S0, float_bits(50.)))
            assert struct.unpack('<3f', u.mem_read(cam, 12)) == stable_eye
            shown = struct.unpack('<3f', u.mem_read(target, 12))
            direction = [b-a for a,b in zip(stable_eye, shown)]
            for got, want in zip(direction, stable_ray):
                assert abs(got / math.dist(direction,(0,0,0)) -
                           want / math.dist(stable_ray,(0,0,0))) < .001
        # A horizontal pan can orbit during the sheathing animation without
        # following the native table's up/down swing. Vertical input still
        # leaves the original elevation available.
        for mode, tick in ((2, 647), (0, 648)):
            m.ww(MAIN + 0xb2c7e0, tick)
            m.w(cam, struct.pack('<3f', *native_eye))
            m.w(target, struct.pack('<3f', *(a + b for a, b in zip(native_eye, native_ray))))
            call('crm_knife_stabilize_view', (UC_ARM64_REG_X0, MAIN),
                 (UC_ARM64_REG_X1, cam), (UC_ARM64_REG_X2, target),
                 (UC_ARM64_REG_X3, mode), (UC_ARM64_REG_S0, float_bits(50.)))
            eye = struct.unpack('<3f', u.mem_read(cam, 12))
            shown = struct.unpack('<3f', u.mem_read(target, 12))
            ray3 = [b-a for a,b in zip(eye,shown)]
            pitch = math.atan2(ray3[1],math.hypot(ray3[0],ray3[2]))
            if mode == 2:
                assert abs(pitch - math.atan2(stable_ray[1],math.hypot(stable_ray[0],stable_ray[2]))) < .001
            else:
                assert abs(pitch - math.atan2(stable_ray[1], math.hypot(stable_ray[0], stable_ray[2]))) > .005
        # A blocked view immediately yields the eye to collision.
        obstructed = True
        m.ww(MAIN + 0xb2c7e0, 649)
        m.w(cam, struct.pack('<3f', *native_eye))
        m.w(target, struct.pack('<3f', *(a + b for a, b in zip(native_eye, native_ray))))
        call('crm_knife_stabilize_view', (UC_ARM64_REG_X0, MAIN),
             (UC_ARM64_REG_X1, cam), (UC_ARM64_REG_X2, target),
             (UC_ARM64_REG_X3, 1), (UC_ARM64_REG_S0, float_bits(50.)))
        assert struct.unpack('<3f', u.mem_read(cam, 12)) == native_eye
    finally:
        u.hook_del(ray_hook)

    # Start in Chase, then slash while translating and turning. No right
    # stick input still means the shoulder camera must travel with the body.
    m.ww(MAIN + 0xb2c7b0, 0)
    m.wf(P + 0xb4, 0.)
    unobstructed = u.hook_add(UC_HOOK_CODE, view_ray, begin=MAIN + 0x10940, end=MAIN + 0x10940)
    try:
        obstructed = False
        for tick, (state, body, px, mode, native_pitch) in enumerate((
            (0, 0., 0., 1, 0.), (0x10b00, 0., 0., 1, 0.),
            (0x20b00, .10, 18., 1, 0.), (0x10b00, .10, 18., 3, -.95))):
            m.ww(MAIN + 0xb2c7e0, 8000 + tick)
            m.ww(P + 0x114, state)
            if tick == 3:
                # Actual Eden knife capture: mapped left neutral, physical
                # right fully down, published in the same poll generation.
                poll = MAIN + 0xb2ccc0
                m.w(poll, struct.pack('<13i', 2477, 2, 0, -32766, 0, -32766,
                                      0, -32766, 0, 0, 2477, 1, 0))
                mode = 1
            m.wf(P + 0xb4, body)
            m.w(position, struct.pack('<3f', px, 0., 0.))
            m.w(cam, struct.pack('<3f', 0., 1550., -1000.))
            m.w(target, struct.pack('<3f', 0., 1550.+1000.*math.sin(native_pitch),
                                    -1000.+1000.*math.cos(native_pitch)))
            call('crm_knife_stabilize_view', (UC_ARM64_REG_X0, MAIN),
                 (UC_ARM64_REG_X1, cam), (UC_ARM64_REG_X2, target),
                 (UC_ARM64_REG_X3, mode), (UC_ARM64_REG_S0, float_bits(50.)),
                 (UC_ARM64_REG_S1, float_bits(0.)))
            eye = struct.unpack('<3f', u.mem_read(cam, 12))
            point = struct.unpack('<3f', u.mem_read(target, 12))
            if tick == 2:
                assert abs(eye[0] - (px - 1000.*math.sin(body))) < .1
                assert abs(eye[2] + 1000.*math.cos(body)) < .1
            if tick == 3:
                pitch = math.atan2(point[1]-eye[1], math.hypot(point[0]-eye[0], point[2]-eye[2]))
                assert -.012 < pitch < -.008
                assert eye[1] > 1557.
        # Keep the stick fully deflected past a half-turn. With a stationary
        # body the orbit must stay behind Leon, and reverse on fresh input.
        for tick in range(180):
            axis = 32767 if tick < 90 else -32767
            m.w(poll, struct.pack('<13i', 2480+tick, 2, axis, 0, axis, 0,
                                  axis, 0, 0, 0, 2480+tick, 1, 0))
            m.ww(MAIN + 0xb2c7e0, 8004+tick)
            m.w(cam, struct.pack('<3f', 0., 1550., -1000.))
            m.w(target, struct.pack('<3f', 0., 1550., 0.))
            call('crm_knife_stabilize_view', (UC_ARM64_REG_X0, MAIN),
                 (UC_ARM64_REG_X1, cam), (UC_ARM64_REG_X2, target),
                 (UC_ARM64_REG_X3, 1), (UC_ARM64_REG_S0, float_bits(50.)),
                 (UC_ARM64_REG_S1, float_bits(0.)))
            eye = struct.unpack('<3f', u.mem_read(cam, 12))
            angle = math.atan2(18.-eye[0], -eye[2]) - .1
            assert abs(angle) < 1.01
            if tick in (89,179):
                assert abs(angle - (-1. if tick == 89 else 1.)) < .02
    finally:
        m.w(MAIN + 0xb2ccc0, bytes(52))
        u.hook_del(unobstructed)
    m.w(position, struct.pack('<3f', 0., 0., 0.))

    # Pan into a rock face for several ticks. A rejected step must not send
    # the camera back to its starting point to repeat the same pan.
    def rock_face(uc, address, *_):
        to_x = struct.unpack('<f', struct.pack('<I', uc.reg_read(UC_ARM64_REG_S3)))[0]
        uc.reg_write(UC_ARM64_REG_W0, int(to_x >= wall_x))
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))
    rock = u.hook_add(UC_HOOK_CODE, rock_face, begin=MAIN + 0x10940, end=MAIN + 0x10940)
    try:
        m.wf(P + 0xb4, 0.)
        wall_x = 150.
        last_x = 0.
        for tick in range(31):
            axis = 32767 if tick <= 24 else -32767
            vertical_axis = -32767 if 15 <= tick <= 24 else 0
            native_x = 0.
            if tick == 30:
                # The former shoulder pose is no longer safe.
                wall_x, native_x = -90., -200.
            m.w(poll, struct.pack('<13i', 9000+tick, 2, axis, vertical_axis, axis, vertical_axis,
                                  axis, vertical_axis, 0, 0, 9000+tick, 1, 0))
            m.ww(MAIN + 0xb2c7e0, 9000 + tick)
            m.ww(P + 0x114, 0x01010b00 if tick else 0)
            m.w(cam, struct.pack('<6f', native_x, 1550., -1000., native_x, 1550., 0.))
            call('crm_knife_stabilize_view', (UC_ARM64_REG_X0, MAIN),
                 (UC_ARM64_REG_X1, cam), (UC_ARM64_REG_X2, target),
                 (UC_ARM64_REG_X3, 1), (UC_ARM64_REG_S0, float_bits(50.)))
            x = m.rf(cam)
            assert x < wall_x
            if 0 < tick < 15:
                assert x >= last_x - .01, (tick, last_x, x)
            if tick == 24:
                assert x > 110.
                assert m.rf(cam+4) > 1600.  # Pan down along the wall while yaw is blocked.
            if 25 <= tick < 30:
                assert x < last_x - 20.
            last_x = x
    finally:
        m.w(poll, bytes(52))
        u.hook_del(rock)

    m.ww(MAIN + 0xb2c7b0, 0)
    m.wq(MAIN + 0x124ec50, 0x800)
    m.wf(P + 0xb4, 0.)
    m.ww(P + 0x114, 0)
    m.ww(MAIN + 0xb2c7e0, 650)
    call('crm_knife_body_seed', (UC_ARM64_REG_X0, MAIN), (UC_ARM64_REG_X1, P),
         (UC_ARM64_REG_S0, float_bits(.2)))
    assert u.reg_read(UC_ARM64_REG_S0) == 0
    m.ww(P + 0x114, 0x1000b00)
    for epoch in range(651, 656):
        m.ww(MAIN + 0xb2c7e0, epoch)
        prev = m.rf(P + 0xb4)
        call('crm_knife_body_tick', (UC_ARM64_REG_X0, MAIN))
        assert 0 <= m.rf(P + 0xb4) - prev <= .058
        if epoch == 651:
            assert .055 < m.rf(P + 0xb4) < .058
        call('crm_knife_body_tick', (UC_ARM64_REG_X0, MAIN))
        assert m.rf(P + 0xb4) - prev <= .058
    assert math.isclose(m.rf(P + 0xb4), .2, abs_tol=1e-5)

    native_eye, native_target = matrix + 0x40, matrix + 0x50
    m.w(cam, struct.pack('<3f', 0., 1500., -1000.))
    m.w(native_eye, struct.pack('<3f', 0., 1500., -1000.))
    manual = MAIN + 0x10940
    hook = u.hook_add(UC_HOOK_CODE, view_ray, begin=manual, end=manual)
    try:
        obstructed = True  # reuse the boolean return stub as a pressed stick
        for slot in (1, 2, 3, 4, 0x11, 0x0b):
            m.w(G + 0x5034, bytes([slot]))
            for i in range(6):
                m.ww(P + 0x114, 0x600 if i == 0 else 0x10100)
                m.wq(MAIN + 0x124ec50, 0x10 if i == 0 else 0)
                m.ww(MAIN + 0xb2c7e0, 670 + 10 * slot + i)
                native_angle = math.radians(i * 1.5)
                m.w(native_target, struct.pack('<3f', 1000 * math.sin(native_angle), 1500.,
                                               1000 * math.cos(native_angle) - 1000.))
                m.w(target, struct.pack('<3f', 1000 * math.sin(math.radians(5)), 1500.,
                                        1000 * math.cos(math.radians(5)) - 1000.))
                changed = call('crm_gun_return_view', (UC_ARM64_REG_X0, MAIN),
                               (UC_ARM64_REG_X1, cam), (UC_ARM64_REG_X2, target),
                               (UC_ARM64_REG_X3, native_eye), (UC_ARM64_REG_X4, native_target),
                               (UC_ARM64_REG_X5, manual))
                assert changed == bool(i)
                angle = math.degrees(math.atan2(m.rf(target), m.rf(target + 8) + 1000.))
                if i == 1:
                    assert math.isclose(angle, 6.5, abs_tol=.01)
                if i > 1:
                    assert 1.19 < angle - last_angle <= 1.51
                last_angle = angle
        # The player turns, reverses, then stops. With a constant shoulder
        # offset, the handoff should add no movement of its own on either axis.
        for tick, dt in enumerate((.5, 1.)):
            m.wf(G + 0xa4, dt)
            base = 2.9  # Cross the yaw wrap while turning.
            for frame in range(90):
                m.ww(P + 0x114, 0x600 if frame == 0 else 0x100)
                m.wq(MAIN + 0x124ec50, 0x10 if frame == 0 else 0)
                m.ww(MAIN + 0xb2c7e0, 9000 + 100 * tick + frame)
                if 0 < frame <= 16:
                    base += .03
                elif 16 < frame <= 30:
                    base -= .03
                pitch = (base - 2.9) * .3
                for addr, a, p in ((native_target, base, pitch), (target, base + .24, pitch - .08)):
                    m.w(addr, struct.pack('<3f', 1000 * math.sin(a), 1500. + 1000 * math.tan(p),
                                          1000 * math.cos(a) - 1000.))
                changed = call('crm_gun_return_view', (UC_ARM64_REG_X0, MAIN),
                               (UC_ARM64_REG_X1, cam), (UC_ARM64_REG_X2, target),
                               (UC_ARM64_REG_X3, native_eye), (UC_ARM64_REG_X4, native_target),
                               (UC_ARM64_REG_X5, manual))
                x, y, z = struct.unpack('<3f', u.mem_read(target, 12))
                yaw_error = math.remainder(math.atan2(x, z + 1000.) - (base + .24), 2 * math.pi)
                actual_pitch = math.atan2(y - 1500., math.hypot(x, z + 1000.))
                assert abs(yaw_error) < .001 and abs(actual_pitch - (pitch - .08)) < .001, (dt, frame)
                if frame >= 48:
                    assert not changed
    finally:
        u.hook_del(hook)
    print('PASS held-knife framing and distributed body turn; gun return keeps first-frame right stick')


def test_draw_handoff(m, run):
    u = m.uc
    state, camera = P + 0x4200, P + 0x4000
    sp = u.reg_read(UC_ARM64_REG_SP)
    as_bits = lambda f: int.from_bytes(struct.pack('<f', f), 'little')
    from_bits = lambda bits: struct.unpack('<f', bits.to_bytes(4, 'little'))[0]

    def angles(uc, address, *_):
        if address == MAIN + 0x5a12c8:
            x, y, z = struct.unpack('<3f', uc.mem_read(sp, 12))
            uc.reg_write(UC_ARM64_REG_S0, as_bits(math.atan2(x, z)))
            uc.reg_write(UC_ARM64_REG_S1, as_bits(math.atan2(y, math.hypot(x, z))))
            uc.reg_write(UC_ARM64_REG_W0, 1)
        else:
            x = from_bits(uc.reg_read(UC_ARM64_REG_S0))
            z = from_bits(uc.reg_read(UC_ARM64_REG_S1))
            uc.reg_write(UC_ARM64_REG_S0, as_bits(math.atan2(x, z)))
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    hooks = [u.hook_add(UC_HOOK_CODE, angles, begin=MAIN + pc, end=MAIN + pc)
             for pc in (0x5a12c8, 0x654090)]
    for timer, wanted_phase in ((15.5, 2), (16., 3), (17., 3)):
        m.w(camera + 0xa4, struct.pack('<4f', 0, 25, 0, 0))
        m.w(P + 0xa4, bytes(16))
        m.w(state + 0x20, struct.pack('<4f', 20, -75, 100, 0))
        m.w(state + 0x30, bytes(16))
        m.wf(state + 0x44, 1.3)  # stale calibration from the previous frame
        m.wf(state + 0x48, -.9)
        m.wf(state + 0x4c, timer)
        for r, value in ((UC_ARM64_REG_X19, camera), (UC_ARM64_REG_X20, state), (UC_ARM64_REG_X22, P),
                         (UC_ARM64_REG_S0, as_bits(timer)), (UC_ARM64_REG_S1, as_bits(16.)),
                         (UC_ARM64_REG_S8, as_bits(-.2)), (UC_ARM64_REG_S9, as_bits(.15))):
            u.reg_write(r, value)
        u.emu_start(MAIN + 0x588c94, MAIN + 0x58a618, count=500)
        assert u.reg_read(UC_ARM64_REG_PC) == MAIN + 0x58a618
        phase, = struct.unpack('<I', u.mem_read(state + 0x1c, 4))
        assert phase == wanted_phase
        assert math.isclose(m.rf(state + 0x44), math.atan2(20, 100) + .2, abs_tol=1e-6)
        assert math.isclose(m.rf(state + 0x48), math.atan2(-100, math.hypot(20, 100)) - .15, abs_tol=1e-6)
    print('PASS ordinary gun timeout commits the angle from the current frame')

    far = struct.pack('<4f', 12000, -30000, 30000, 0)
    near = struct.pack('<4f', -240, 10, -20, 0)
    for y, expected in ((-.82, far), (-.25, near)):
        m.w(sp + 0x20, far)
        m.w(sp + 0x30, struct.pack('<4f', .2, y, .55, 0))
        run(0x5ff4d8, [(UC_ARM64_REG_Q0, int.from_bytes(near, 'little'))])
        assert bytes(u.mem_read(sp + 0x20, 16)) == expected
        run(0x600e44, [(UC_ARM64_REG_S0, as_bits(-240)), (UC_ARM64_REG_S1, as_bits(-20))])
        yaw = from_bits(u.reg_read(UC_ARM64_REG_S0))
        want = math.atan2(.2, .55) if y < -.5 else math.atan2(-240, -20)
        assert math.isclose(yaw, want, abs_tol=1e-6)
    for hook in hooks:
        u.hook_del(hook)
    print('PASS low knife capture keeps the displayed heading with a near ground hit')

    m.ww(P + 0x114, 0x00030b00)
    m.wq(MAIN + 0x124ec50, 0)
    m.wf(G + 0xa4, .5)
    for epoch, manual, in_pitch, expect in (
        (200, 0, -1.3, -1.24),
        (200, 0, -1.3, -1.24),
        (201, 0, -1.3, -1.18),
        (202, 1, -1.05, -1.05),
        (203, 0, -1.3, -.99),
    ):
        m.ww(MAIN + 0xb2c7e0, epoch)
        m.ww(sp + 0x38, manual)
        run(0x64d5a4, [(UC_ARM64_REG_X21, P), (UC_ARM64_REG_X22, G),
                       (UC_ARM64_REG_S12, as_bits(in_pitch))])
        assert math.isclose(from_bits(u.reg_read(UC_ARM64_REG_S12)), expect, abs_tol=1e-6)
        assert u.reg_read(UC_ARM64_REG_S0) == 0x3fc66666
    print('PASS knife pitch returns during sheathing, keeps manual input and advances once per tick')


def main():
    m = M(Path(sys.argv[1]), Path(sys.argv[2]))
    u = m.uc
    loads, dynamic = elf2nso.load_segments(Path(sys.argv[2]).read_bytes())
    tags = elf2nso.dyn_tags(dynamic)
    for offset, info, addend in struct.iter_unpack('<QQq', elf2nso._vread(loads, tags[7], tags[8])):
        if info == 1027:
            m.wq(MAIN + MODDELTA + offset, MAIN + MODDELTA + addend)
    def invalid(uc, access, address, size, value, data):
        raise AssertionError((hex(uc.reg_read(UC_ARM64_REG_PC)), hex(address)))
    u.hook_add(UC_HOOK_MEM_UNMAPPED, invalid)
    sdk = MAIN + 0x4000000
    m.wq(MAIN + 0xb25158, sdk + 0x2d1bd0)
    m.ww(sdk + 0x2d1bd0, 0xd10083ff)
    m.ww(sdk + 0x4db110, 0xd0003150)
    m.ww(sdk + 0x4db22c, 0xd61f0220)
    settings = MAIN + MODDELTA + m.sym['crm_settings_word']
    camera = MAIN + 0x1131718
    scope = camera + 0x530
    chase_camera = camera + 0x2a8
    basis = P + 0x7200
    native_basis = (1, 0, 0, 23, 0, 0.8, -0.6, 42, 0, 0.6, 0.8, 77)
    camera_calls = 0
    m.wq(MAIN + 0xb25d78, MAIN + 0xb1ae08)
    m.wq(MAIN + 0x124ec48, 0x10)
    m.ww(P + 0x114, 0x600)
    m.wq(MAIN + 0x124ec50, 0x10)
    m.wf(G + 0xa4, 1.0)
    m.wf(scope + 0x124, -1.0)
    m.wf(scope + 0x130, 1.0)
    m.wf(scope + 0x118, .99)
    sequence, attributes = 0, 1
    pitch_rate, yaw_rate = .5, .25
    stick = P + 0x500
    stick_data = (13, -7, 0x1111, 0x2222, 0x3333, 0x8)
    m.w(stick, struct.pack('<ii4I', *stick_data))
    m.wq(MAIN + 0xb25dc0, stick)

    def stub(uc, address, *_):
        nonlocal camera_calls
        x0 = uc.reg_read(UC_ARM64_REG_X0)
        x1 = uc.reg_read(UC_ARM64_REG_X1)
        if address == MAIN + 0x25f680:
            result = 7
        elif address == MAIN + 0x14f30:
            assert x0 == scope
            m.w(scope + 0x178, b'\x01')
            result = 0
        elif address == MAIN + 0x17f40:
            assert (x0, x1) == (chase_camera, basis)
            m.w(basis, struct.pack('<12f', *native_basis))
            camera_calls += 1
            result = 0
        elif address == MAIN + 0x338230:
            result = 1
        elif address == MAIN + 0x2b5a68:
            result = 0
        elif address == sdk + 0x4dabc0:
            m.ww(x0, 2)
            result = 0
        elif address == sdk + 0x4db110:
            assert uc.reg_read(UC_ARM64_REG_X3) == 32
            m.ww(x0, 23)
            m.ww(x1, 1)
            result = 0
        elif address == sdk + 0x4db220:
            m.wq(x0 + 8, sequence)
            m.wf(x0 + 0x1c, pitch_rate)
            m.wf(x0 + 0x20, yaw_rate)
            m.ww(x0 + 0x58, attributes)
            result = 0
        else:
            result = 0
        uc.reg_write(UC_ARM64_REG_X0, result)
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    for address in (MAIN + 0x25f680, MAIN + 0x2b5a68, MAIN + 0x14f30, MAIN + 0x17f40, MAIN + 0x338230,
                    *(sdk + x for x in
                   (0x4dabc0, 0x4db110, 0x4db120, 0x4db130, 0x4db220))):
        u.hook_add(UC_HOOK_CODE, stub, begin=address, end=address)

    def run(site, registers=()):
        for register, value in registers:
            u.reg_write(register, value)
        sp = u.reg_read(UC_ARM64_REG_SP)
        u.reg_write(UC_ARM64_REG_X30, MAIN + site + 4)
        u.emu_start(MAIN + site, MAIN + site + 4, count=8000)
        assert u.reg_read(UC_ARM64_REG_PC) == MAIN + site + 4
        assert u.reg_read(UC_ARM64_REG_SP) == sp

    def frame(mode, advance=True):
        nonlocal sequence
        if advance:
            sequence += 1
        m.w(MAIN + 0x113176c, bytes([mode]))
        run(0x655ce8)
        assert u.reg_read(UC_ARM64_REG_X0) == 7

    def aim_source(site, owner=P):
        register = {0x33e0fc: UC_ARM64_REG_X20, 0x33e7bc: UC_ARM64_REG_X21,
                    0x155f4: UC_ARM64_REG_X11}[site]
        original = MAIN + 0xb25000 if site == 0x155f4 else stick
        run(site, [(UC_ARM64_REG_X19, owner), (register, original),
                   (UC_ARM64_REG_Q1, 1 << 93), (UC_ARM64_REG_NZCV, 0xa0000000)])
        assert u.reg_read(UC_ARM64_REG_Q1) == 1 << 93
        assert u.reg_read(UC_ARM64_REG_NZCV) == 0xa0000000
        pointer = u.reg_read(register)
        data = struct.unpack('<ii4I', u.mem_read(pointer, 24))
        assert data[2:] == stick_data[2:]
        if site != 0x155f4:
            assert u.reg_read(UC_ARM64_REG_W9) == (data[0] & 0xffffffff)
            assert u.reg_read(UC_ARM64_REG_W10) == (data[1] & 0xffffffff)
        assert struct.unpack('<ii4I', u.mem_read(stick, 24)) == stick_data
        return data[:2]

    standing, moving, scoped = 0x33e7bc, 0x33e0fc, 0x155f4
    physical, combined = stick_data[:2], (-47, 63)
    manual_sites = (0x50eda8, 0x586bb8, 0x5b2398)
    def check_manual(expected):
        for site in manual_sites:
            run(site)
            assert u.reg_read(UC_ARM64_REG_W0) == expected, (hex(site), expected)

    for state in (0x01000600, 0x04010600, 0x00010600):
        m.ww(P + 0x114, state)
        frame(0x0a)
        assert aim_source(standing) == physical
        check_manual(0)
    m.ww(P + 0x114, 0x01010600)
    pitch_rate, yaw_rate = 0., 0.
    frame(0x0a, advance=False)  # Last sample from the raise cannot steer the camera.
    check_manual(0)
    assert aim_source(standing) == physical
    frame(0x0a)  # Stopping the controller before readiness leaves the view alone.
    check_manual(0)
    assert aim_source(standing) == physical
    pitch_rate, yaw_rate = .5, .25
    frame(0x0a)
    check_manual(1)
    assert aim_source(standing) == combined
    assert aim_source(standing) == physical
    check_manual(1)
    frame(0x0a, advance=False)
    assert aim_source(standing) == physical
    check_manual(0)
    frame(0x0a)
    assert aim_source(moving) == combined
    assert aim_source(standing) == physical
    # A new press can respond on its first ready frame, even after a long
    # controller movement during the animation. Discard every draw sample.
    m.ww(P + 0x114, 0x04010600)
    for _ in range(6):
        frame(0x0a)
        check_manual(0)
    m.ww(P + 0x114, 0x01010600)
    frame(0x0a)
    check_manual(1)
    assert aim_source(moving) == combined

    # Enter the scope with the same native setup call used by both rifles.
    u.reg_write(UC_ARM64_REG_X0, camera)
    u.reg_write(UC_ARM64_REG_X30, STOP)
    u.emu_start(MAIN + 0x145b0, STOP, count=8000)
    assert u.reg_read(UC_ARM64_REG_PC) == STOP
    assert bytes(u.mem_read(camera + 0x54, 1)) == b'\x10'
    assert bytes(u.mem_read(camera + 0x7b0, 8)) == struct.pack('<Q', scope)

    for camera_mode, flags, transition in ((0x11, 0x10, 0), (0x10, 0, 0), (0x10, 0x10, 1)):
        m.ww(P + 0x544, flags)
        m.w(scope + 0x178, bytes([transition]))
        for _ in range(3):
            frame(camera_mode)
            assert aim_source(scoped, scope) == physical
    m.ww(P + 0x544, 0x10)
    m.w(scope + 0x178, b'\x00')
    frame(0x10)
    assert aim_source(scoped, scope) == physical
    frame(0x10)
    assert aim_source(scoped, scope + 0x100) == physical
    assert aim_source(scoped, scope) == combined
    assert aim_source(scoped, scope) == physical
    assert m.rf(P + 0xb4) == 0 and m.rf(P + 0x524) == 42
    assert math.isclose(m.rf(scope + 0x118), .99, rel_tol=1e-6)

    pad_settings = P + 0x7000
    m.wq(MAIN + 0xb25d88, MAIN + 0x113b398)
    m.wq(MAIN + 0xb25da0, pad_settings + 8)
    m.wq(pad_settings + 8, pad_settings)

    def native_scope(layout, inverted):
        m.ww(pad_settings, 0x80000000 if inverted else 0)
        m.wf(P + 0xb4, 0)
        m.wf(scope + 0x118, 0)
        m.wf(MAIN + 0x1132a10, 0)
        for reg, value in ((UC_ARM64_REG_X19, scope), (UC_ARM64_REG_W9, 0x10),
                           (UC_ARM64_REG_W10, layout), (UC_ARM64_REG_X11, MAIN + 0xb25000),
                           (UC_ARM64_REG_S0, 0x3f800000), (UC_ARM64_REG_S2, 0x3f800000)):
            u.reg_write(reg, value)
        u.emu_start(MAIN + scoped, MAIN + 0x15818, count=8000)
        assert u.reg_read(UC_ARM64_REG_PC) == MAIN + 0x15818
        return m.rf(P + 0xb4), m.rf(scope + 0x118)

    for layout in (0, 1):
        results = []
        for inverted in (False, True):
            frame(0x10)
            actual = native_scope(layout, inverted)
            m.w(stick, struct.pack('<ii4I', *combined, *stick_data[2:]))
            assert native_scope(layout, inverted) == actual
            m.w(stick, struct.pack('<ii4I', *stick_data))
            assert all(math.isfinite(axis) and axis != 0 for axis in actual)
            results.append(actual)
        assert results[0][0] == results[1][0] and results[0][1] == -results[1][1]
    print('PASS scoped aiming matches the native stick for both layouts and vertical inversion')
    u.ctl_remove_cache(MAIN + scoped, MAIN + 0x15818)

    for state, flags, status in ((0xb00, 1, 1), (0x01010600, 0, 1), (0x01010600, 1, 0)):
        m.ww(P + 0x114, state)
        m.ww(settings, flags)
        attributes = status
        for _ in range(2):
            frame(0x10)
            assert aim_source(scoped, scope) == physical

    pitch_control = P + 0x7100
    m.wq(MAIN + 0xb27d00, pitch_control)
    m.wq(MAIN + 0xb27d78, pitch_control)
    m.ww(settings, 1)
    attributes = 1

    def native_ordinary(site, inverted):
        is_standing = site == standing
        end = 0x33e91c if is_standing else 0x33e3dc
        axis_reg = UC_ARM64_REG_X21 if is_standing else UC_ARM64_REG_X20
        m.ww(pad_settings, 0x80000000 if inverted else 0)
        m.w(pitch_control, bytes(12))
        m.wf(P + 0xb4, 0)
        m.wf(P + 0x524, 0)
        m.wf(MAIN + 0x12661e0, 0)
        m.wf(MAIN + 0x12661d0, 0)
        for reg, value in ((UC_ARM64_REG_X19, P), (axis_reg, stick), (UC_ARM64_REG_W8, 0),
                           (UC_ARM64_REG_S8, 0x3f800000), (UC_ARM64_REG_S9, 0x3f800000),
                           (UC_ARM64_REG_S10, 0x3f800000)):
            u.reg_write(reg, value)
        u.emu_start(MAIN + site, MAIN + end, count=8000)
        assert u.reg_read(UC_ARM64_REG_PC) == MAIN + end
        horizontal = P + (0xb4 if is_standing else 0x524)
        return m.rf(horizontal), m.rf(pitch_control + 4)

    m.ww(P + 0x114, 0x01010600)
    frame(0x0a)
    for site in (standing, moving):
        results = []
        for inverted in (False, True):
            m.w(stick, bytes(24))
            frame(0x0a)
            actual = native_ordinary(site, inverted)
            m.w(stick, struct.pack('<ii4I', -60, 63, 0, 0, 0, 0))
            assert native_ordinary(site, inverted) == actual
            assert all(math.isfinite(axis) and axis != 0 for axis in actual)
            results.append(actual)
        assert results[0][0] > 0 and results[0][0] == results[1][0]
        assert results[0][1] > 0 and results[0][1] == -results[1][1]
    print('PASS ordinary aim directions match native standing and moving controls')

    m.ww(settings, 0)
    for state, mode, held, yaw, expected in (
        (0x01010600, 0x0a, 0x10, 0.15, 0.15),
        (0x00020600, 0x0a, 0x10, -0.15, -0.15),
        (0x01010600, 0x0a, 0x10, 0.0, 0.0),
        (0x01010600, 0x0a, 0x10, math.nan, 0.0),
        (0x01000600, 0x0a, 0x10, 0.15, 0.0),
        (0x01010600, 0x10, 0x10, 0.15, 0.0),
        (0x01010600, 0x0a, 0, 0.15, 0.0),
        (0x01010b00, 0x0a, 0x10, 0.15, 0.0),
    ):
        m.ww(P + 0x114, state)
        m.w(MAIN + 0x113176c, bytes([mode]))
        m.wq(MAIN + 0x124ec50, held)
        m.wf(P + 0x524, yaw)
        m.wf(P + 0xb4, 0.5)
        calls = camera_calls
        run(0x19b48, [(UC_ARM64_REG_X0, chase_camera), (UC_ARM64_REG_X1, basis)])
        assert camera_calls == calls + 1
        matrix = struct.unpack('<12f', u.mem_read(basis, 48))
        assert math.isclose(math.atan2(matrix[2], matrix[10]), expected, abs_tol=1e-6)
        assert math.isclose(matrix[6], -0.6, abs_tol=1e-6)
        assert math.isclose(math.hypot(matrix[2], matrix[10]), 0.8, abs_tol=1e-6)
        assert matrix[3::4] == native_basis[3::4] and m.rf(P + 0xb4) == 0.5
    print('PASS chase camera follows relative gun yaw independently of the gyro setting')

    grip_transform = MAIN + 0x55ca54
    for slot in (0, 3, 7, 0xff):
        u.reg_write(UC_ARM64_REG_X9, slot)
        u.reg_write(UC_ARM64_REG_X0, P)
        u.reg_write(UC_ARM64_REG_X1, P + 0x4000)
        u.reg_write(UC_ARM64_REG_X30, STOP)
        destination = grip_transform if slot == 3 else STOP
        u.emu_start(MAIN + 0x55b9a8, destination, count=32)
        assert u.reg_read(UC_ARM64_REG_PC) == destination
        if slot == 3:
            assert u.reg_read(UC_ARM64_REG_X0) == P
            assert u.reg_read(UC_ARM64_REG_X1) == P + 0x4000
            ray_z = struct.unpack('<f', u.reg_read(UC_ARM64_REG_S3).to_bytes(4, 'little'))[0]
            assert math.isclose(ray_z, 49979.8, abs_tol=.01)
        else:
            assert u.reg_read(UC_ARM64_REG_X0) == 0
    print('PASS Red9 ready-grip dispatch and unsupported-weapon fallback')

    muzzle, endpoint = P + 0x600, P + 0x610
    native_muzzle, native_endpoint = P + 0x620, P + 0x630
    native_ray = (bytes(12),) * 2
    shots = []

    def laser_vectors(uc, address, *_):
        assert uc.reg_read(UC_ARM64_REG_X0) == m.gun
        for reg, position in zip((UC_ARM64_REG_X1, UC_ARM64_REG_X2), ray):
            m.w(uc.reg_read(reg), position)
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    def fire_vectors(uc, address, *_):
        shots.append(tuple(bytes(uc.mem_read(uc.reg_read(reg), 12))
                           for reg in (UC_ARM64_REG_X1, UC_ARM64_REG_X2)))
        assert uc.reg_read(UC_ARM64_REG_X3) == firing_slot
        assert uc.reg_read(UC_ARM64_REG_X4) == 2
        assert uc.reg_read(UC_ARM64_REG_S0) == 0x3f800000
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    def capture_laser(slot, pitch):
        nonlocal ray
        ray = (struct.pack('<3f', 10, 20, 30),
               struct.pack('<3f', 50010, 20 + pitch, 30))
        m.w(G + 0x5034, bytes([slot]))
        m.ww(MAIN + 0xb2c7e0, 10)
        m.wq(MAIN + 0x124ec50, 0x10)
        run(0x2e87b4, [(UC_ARM64_REG_X0, m.gun), (UC_ARM64_REG_X1, muzzle),
                       (UC_ARM64_REG_X2, endpoint)])
        assert (bytes(u.mem_read(muzzle, 12)), bytes(u.mem_read(endpoint, 12))) == ray

    def fire(site, slot):
        nonlocal firing_slot
        firing_slot = slot
        run(site, [(UC_ARM64_REG_X0, P), (UC_ARM64_REG_X1, native_muzzle),
                   (UC_ARM64_REG_X2, native_endpoint), (UC_ARM64_REG_X3, slot),
                   (UC_ARM64_REG_X4, 2), (UC_ARM64_REG_S0, 0x3f800000)])
        return shots[-1]

    for offset, handler in ((0x2e8ef0, laser_vectors), (0x33b770, fire_vectors)):
        u.hook_add(UC_HOOK_CODE, handler, begin=MAIN + offset, end=MAIN + offset)
    m.ww(P + 0x114, 0x01010600)
    m.w(MAIN + 0x113176c, bytes([0x0a]))
    ray = native_ray
    firing_slot = 0
    for slot in (1, 2, 3, 4, 0x11):
        sites = (0x3284a8, 0x328364) if slot == 0x11 else (0x31dfe4,)
        for pitch in (-20000, 20000):
            capture_laser(slot, pitch)
            for site in sites:
                assert fire(site, slot) == ray

    capture_laser(3, 20000)
    for epoch, equipped, slot, held, matches in (
        (11, 3, 3, 0x10, True),
        (12, 3, 3, 0x10, False),
        (11, 3, 2, 0x10, False),
        (11, 2, 3, 0x10, False),
        (11, 2, 2, 0x10, False),
        (11, 3, 3, 0, False),
    ):
        m.ww(MAIN + 0xb2c7e0, epoch)
        m.w(G + 0x5034, bytes([equipped]))
        m.wq(MAIN + 0x124ec50, held)
        assert fire(0x31dfe4, slot) == (ray if matches else native_ray)
    capture_laser(7, -20000)
    assert fire(0x31dfe4, 7) == native_ray
    print('PASS all five handguns match laser at both pitches, including Matilda burst and native fallback')

    # The TMP and Matilda share the first and subsequent shot paths. Run the
    # native vector transform and check that only the TMP's center is corrected.
    pose, tmp_muzzle = P + 0x660, P + 0x690
    tmp_dir = tmp_muzzle + 12
    m.w(pose, struct.pack('<12f', -1, 0, 0, 0, 0, 1, 0, 0, 0, 0, -1, 0))
    m.w(tmp_muzzle, struct.pack('<3f', 10, 20, 30))
    for site in (0x3282c4, 0x3283f8):
        for pitch in (-20000, 20000):
            for spread in ((0., 0.), (140., -230.)):
                capture_laser(0x0b, pitch)
                for epoch, slot, expected in ((11, 0x0b, True), (12, 0x0b, False),
                                              (11, 0x11, False)):
                    m.ww(MAIN + 0xb2c7e0, epoch)
                    m.w(G + 0x5034, bytes([slot]))
                    m.w(tmp_dir, struct.pack('<3f', -50000, *spread))
                    run(site, [(UC_ARM64_REG_X0, pose), (UC_ARM64_REG_X1, tmp_dir),
                               (UC_ARM64_REG_X2, tmp_dir), (UC_ARM64_REG_X19, P)])
                    actual = struct.unpack('<3f', u.mem_read(tmp_dir, 12))
                    native = (50000., spread[0], -spread[1])
                    if not expected:
                        assert actual == native
                        continue
                    hyp = math.hypot(50000., pitch)
                    cosine, sine = 50000. / hyp, pitch / hyp
                    target = (native[0] * cosine - native[1] * sine,
                              native[0] * sine + native[1] * cosine, native[2])
                    assert math.dist(actual, target) < 0.01, (site, pitch, spread, actual, target)
                    assert math.isclose(math.hypot(*actual), math.hypot(*native), rel_tol=1e-6)
    print('PASS TMP center follows the laser at both pitches, preserving native random spread')

    shot_pose_calls = []

    def old_shot_pose(uc, address, *_):
        shot_pose_calls.append(uc.reg_read(UC_ARM64_REG_W1))
        assert uc.reg_read(UC_ARM64_REG_X0) == P
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    old_pose = MAIN + 0x54ff34
    pose_hook = u.hook_add(UC_HOOK_CODE, old_shot_pose, begin=old_pose, end=old_pose)
    for slot, pitch, stale, kind, skip_old in (
        (0x0b, -20000, False, 3, True),
        (0x0b, 20000, False, 3, False),
        (0x0b, -20000, True, 3, False),
        (0x11, -20000, False, 3, False),
        (1, -20000, False, 1, False),
    ):
        capture_laser(slot, pitch)
        if stale:
            m.ww(MAIN + 0xb2c7e0, 12)
        calls = len(shot_pose_calls)
        run(0x655fb4, [(UC_ARM64_REG_X0, P), (UC_ARM64_REG_X1, kind)])
        assert len(shot_pose_calls) == calls + (0 if skip_old else 1)
    u.hook_del(pose_hook)
    print('PASS downward TMP bypasses the extra shot-only arm solve with a valid beam')

    # The live game refreshes the TMP beam six polls apart during a burst.
    # A stale displayed beam may only be replaced by a fresh transform of
    # Leon's active firing gun with its recoil basis verified.
    aim = MAIN + 0xb2cd20
    for character, owns, preset, expected in ((0, True, 0, 1), (0, True, 2, 2),
                                             (1, True, 0, 0), (0, False, 0, 0)):
        capture_laser(0x0b, -20000)
        m.w(G + 0x503c, bytes([character]))
        m.wq(aim, P if owns else 0)
        m.wq(aim + 8, m.gun)
        m.ww(aim + 0x6c, preset)
        run(0x655fb4, [(UC_ARM64_REG_X0, P), (UC_ARM64_REG_X1, 3)])
        assert int.from_bytes(u.mem_read(aim + 0x6c, 4), 'little') == expected
    for site, character, phase, basis, held, owner, corrected in (
        (0x3282c4, 0, 2, 2, 16, True, True),
        (0x3283f8, 0, 2, 2, 16, True, False),  # released and pressed again
        (0x3282c4, 0, 1, 2, 16, True, False),
        (0x3282c4, 0, 2, 2, 0, True, False),
        (0x3282c4, 0, 2, 2, 16, False, False), # different equipped gun
        (0x3282c4, 0, 2, 0, 16, True, False),
        (0x3282c4, 1, 2, 2, 16, True, False),
    ):
        m.w(G + 0x503c, bytes(1))
        m.w(P + 0x116, bytes([2]))
        m.w(G + 0xa8, struct.pack('<12f', 1,0,0,10, 0,1,0,20, 0,0,1,30))
        capture_laser(0x0b, -20000)
        # Rotate the displayed view between consecutive rounds. The target
        # must follow the turn rather than the earlier world-space endpoint.
        m.w(G + 0xa8, struct.pack('<12f', .8,0,-.6,10, 0,1,0,20, .6,0,.8,30))
        m.ww(MAIN + 0xb2c7e0, 16)
        m.wq(MAIN + 0x124ec50, held)
        m.w(P + 0x116, bytes([phase]))
        m.w(G + 0x503c, bytes([character]))
        m.wq(aim, P)
        m.wq(aim + 8, m.gun if owner else 0)
        m.ww(aim + 0x6c, basis)
        m.w(tmp_dir, struct.pack('<3f', -50000, 0, 0))
        run(site, [(UC_ARM64_REG_X0, pose), (UC_ARM64_REG_X1, tmp_dir),
                   (UC_ARM64_REG_X2, tmp_dir), (UC_ARM64_REG_X19, P)])
        actual = struct.unpack('<3f', u.mem_read(tmp_dir, 12))
        target = (40000., -20000., 30000.) if corrected else (50000., 0., 0.)
        expected = tuple(x * 50000 / math.hypot(*target) for x in target)
        assert math.dist(actual, expected) < .01, (site, actual, expected)
    m.w(G + 0x503c, bytes(1))
    m.wq(aim, 0)
    print('PASS TMP downward recoil basis and fresh repeat-shot aim after turning')

    knife_weight = []
    def capture_layer(uc, address, *_):
        bits = uc.reg_read(UC_ARM64_REG_S0)
        knife_weight.append(struct.unpack('<f', bits.to_bytes(4, 'little'))[0])
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    layer = MAIN + 0x319020
    u.hook_add(UC_HOOK_CODE, capture_layer, begin=layer, end=layer)
    m.ww(P + 0x114, 0xb00)
    m.wq(MAIN + 0xb2cfc0, P)
    m.ww(MAIN + 0xb2cfd4, 2)
    for site in (0x3200d8, 0x3202e0):
        for age, expected in ((0.0, 0.0), (5.0, -.375), (10.0, -.75)):
            m.wf(P + 0x2fc, age)
            run(site, [(UC_ARM64_REG_X19, P), (UC_ARM64_REG_S0, 0xbf400000)])
            assert math.isclose(knife_weight[-1], expected)
    m.wq(MAIN + 0xb2cfc0, 0)
    m.wf(P + 0x2fc, 0.0)
    run(0x3200d8, [(UC_ARM64_REG_X19, P), (UC_ARM64_REG_S0, 0x3f400000)])
    assert knife_weight[-1] == .75
    print('PASS knife draw fade and native fallback')
    test_lookat(m, run)
    test_action_camera(m, run)
    test_draw_handoff(m, run)
    print('PASS independent gyro SDK, aim/clamp, native forwarding, knife and off')


if __name__ == '__main__':
    main()
