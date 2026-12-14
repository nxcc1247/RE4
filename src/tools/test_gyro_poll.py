"""Exercise both aim consumers and the SDK failure/disconnect paths."""
import math
from itertools import product
from pathlib import Path
import struct
import sys

import elf2nso
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED
from unicorn.arm64_const import *
from test_c6_special import G, M, MAIN, MODDELTA, P, STOP


MERCENARIES = tuple((actor, 0x40000000) for actor in (0, 2, 3, 4, 5))
GUN_CAMPAIGNS = ((0, 0), (2, 0x1000), (2, 0x80000000), *MERCENARIES)


def test_weapon_gait(m):
    """Enter the installed motion dispatcher before its phase and intent gates."""
    u = m.uc
    state = MAIN + 0xb2c780
    root = P + 0x12000
    layer = MAIN + 0x4500000
    sub = MAIN + 0x1cc0000
    stride = 0x1f0
    m.wq(MAIN + 0x113b398, P)
    m.wq(MAIN + 0xb1ae08, G)
    m.w(MAIN + 0x113176c, bytes([10]))
    m.wq(P + 0x938, m.wstate)
    m.wq(m.wstate + 0x38, m.gun)
    m.ww(P + 0x544, 0)
    m.wf(P + 0x348, 200)
    m.w(P + 0x352, bytes([0, 3]))
    m.wq(P + 0x108, root)
    m.w(P + 0x11a, bytes([26]))
    m.w(G + 0x28, bytes([3]))
    m.w(G + 0x5090, bytes(16))
    original_view = bytes(u.mem_read(G + 0xa8, 48))
    m.w(G + 0xa8, struct.pack('<12f', -1,0,0,0, 0,1,0,0, 0,0,-1,0))
    m.wq(state + 0x58, P)
    m.wq(state + 0x68, layer - 0xdc)
    for i in range(26):
        joint = root + i * stride
        m.wq(joint + 0x108, joint + stride if i < 25 else 0)
        parent = 0 if i == 17 else 17 if i == 22 else max(i - 1, 0)
        m.wq(joint + 0x78, root + parent * stride)
    calls = []

    def observe(uc, *_):
        assert uc.reg_read(UC_ARM64_REG_X0) == P
        assert uc.reg_read(UC_ARM64_REG_X1) == MAIN
        assert uc.reg_read(UC_ARM64_REG_X2) == state + 0x100
        calls.append(uc.reg_read(UC_ARM64_REG_W3))
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR))

    hook = u.hook_add(UC_HOOK_CODE, observe, begin=layer, end=layer)

    def dispatch(phase, buttons, axis, expected):
        calls.clear()
        m.w(P + 0x114, bytes([0, 6, phase, 1]))
        m.wq(MAIN + 0x124ec50, buttons)
        m.w(state + 0x70, struct.pack('<2i', 0, axis))
        u.reg_write(UC_ARM64_REG_X0, 3)
        u.reg_write(UC_ARM64_REG_X1, MAIN)
        u.reg_write(UC_ARM64_REG_X2, P)
        u.reg_write(UC_ARM64_REG_X30, STOP)
        sp = u.reg_read(UC_ARM64_REG_SP)
        u.emu_start(sub + 0x341c80, STOP, count=2000)
        assert u.reg_read(UC_ARM64_REG_PC) == STOP
        assert u.reg_read(UC_ARM64_REG_SP) == sp
        assert calls == expected, (phase, buttons, axis, calls, expected)

    try:
        for compact, (actor, story) in product((0, 32), GUN_CAMPAIGNS):
            m.w(P + 9, bytes([compact]))
            m.w(G + 0x503c, bytes([actor]))
            m.ww(G + 0x78, story)
            m.ww(G + 0x1a8, 0)
            for handler in (0x31cc60, 0x3351a0, 0x3270f0):
                m.wq(MAIN + 0x1265a28, MAIN + handler)
                # IK can execute before the translation dispatcher this frame.
                dispatch(4, 0x40, 4096, [15]) # running reload
                dispatch(4, 0, 4096, [11])    # walking reload
                dispatch(4, 0, 0, [9])        # stopped, blend out
                dispatch(4, 0x50, 4096, [11]) # held aim keeps its slower gait
                dispatch(1, 0x10, 4096, [11]) # aiming shares the lateral sidestep
                dispatch(1, 0x10, 0, [9])     # aiming stopped, blend out
                dispatch(2, 0x10, 4096, [11]) # firing shares the lateral sidestep
                dispatch(0, 0x10, 4096, [])   # raising still belongs to the game
        for actor, story, stop in ((1, 0, 0), (2, 0, 0), (2, 0x80001000, 0),
                                   (2, 0x1000, 0x40000000)):
            m.w(G + 0x503c, bytes([actor]))
            m.ww(G + 0x78, story)
            m.ww(G + 0x1a8, stop)
            dispatch(4, 0x40, 4096, [])
        m.ww(G + 0x1a8, 0)
        m.wq(root + 22 * stride + 0x78, root)   # incompatible rig
        dispatch(4, 0x40, 4096, [])
    finally:
        u.hook_del(hook)
        m.w(G + 0xa8, original_view)
    print('PASS common armed rig gait, running reload, stop, scripts and incompatible rigs')


def test_pause_orbit(m):
    """Exercise the installed branch at the invalidation point, under its native lock."""
    u = m.uc
    pin = MAIN + 0xb2c740
    site, observer, unlock = (MAIN + off for off in (0x1dfe18, 0x275ce4, 0x1e03f8))
    room = 0x10f
    m.wq(MAIN + 0x113b398, P)
    m.ww(G + 0x5020, room)
    for routine, owner, token, flags, preserve in (
        (6, P, room, 65, True), (0x106, P, room, 65, True),
        (0x206, P, room, 65, True), (0x106, P+64, room, 65, False),
        (0x106, P, room+1, 65, False), (0x106, P, room, 0, False),
        (1, P, room, 65, False), (3, P, room, 65, False),
    ):
        m.ww(G + 0x28, routine)
        m.wq(pin+0x500, owner)
        m.ww(pin+0x508, token)
        m.ww(pin+0x510, flags)
        for offset in (4, 0xc4, 0xec):
            m.ww(pin+offset, 1)
        u.reg_write(UC_ARM64_REG_X21, G)
        u.reg_write(UC_ARM64_REG_X22, pin)
        finish = unlock if preserve else observer
        u.emu_start(site, finish, count=60)
        assert u.reg_read(UC_ARM64_REG_PC) == finish
        if preserve:
            assert int.from_bytes(u.mem_read(pin+0x510, 4), 'little') == (flags | 4)
            assert bytes(u.mem_read(pin+4, 4)) == bytes(u.mem_read(pin+0xc4, 4)) == b'\x01\0\0\0'
            assert bytes(u.mem_read(pin+0xec, 4)) == bytes(4)
    print('PASS pause entry, Options and resume retain orbit; changed rooms, players and loads invalidate')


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


    target = cam + 0x0c
    obstructed = False

    def view_ray(uc, address, *_):
        uc.reg_write(UC_ARM64_REG_X0, int(obstructed))
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    def call(name, *regs):
        for reg, value in (*regs, (UC_ARM64_REG_X30, STOP)):
            u.reg_write(reg, value)
        u.emu_start(MAIN + MODDELTA + m.sym[name], STOP, count=8000)
        assert u.reg_read(UC_ARM64_REG_PC) == STOP
        return u.reg_read(UC_ARM64_REG_W0)

    # Replay the farm reaction with a static display eye, normal Chase
    # movement, a camera collision, and an immediate weapon transition.
    m.ww(MAIN+0xb2c804, 0)
    for story, scenario in product((0, 0x1000, 0x80000000),
                                   ('freeze', 'replay', 'healthy', 'wall', 'gun', 'kick')):
        m.ww(G + 0x78, story)
        m.w(G + 0x503c, bytes([2 if story else 0]))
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
                               (UC_ARM64_REG_X1, cam), (UC_ARM64_REG_X2, target), (UC_ARM64_REG_X3, 0))
                expect = scenario in ('freeze', 'replay') and t in (1,2)
                assert changed == expect, (scenario,t,changed)
                assert m.rf(cam) == (px if expect else ex)
        finally:
            u.hook_del(rh)
    orbit = MAIN + 0xb2c800
    reader = MAIN + 0x10940
    rh = u.hook_add(UC_HOOK_CODE, view_ray, begin=reader, end=reader)
    try:
        for story, guard in product((0, 0x1000, 0x80000000), ('free', 'stick', 'busy', 'owner')):
            m.ww(G + 0x78, story)
            m.w(G + 0x503c, bytes([2 if story else 0]))
            m.ww(G + 0x5020, 0x100)
            m.wq(transition, P)
            m.ww(transition + 8, 0x100)
            m.ww(transition + 0x10, 65)
            m.ww(transition + 0x24, 0)
            m.ww(orbit+4, 1)
            m.wq(orbit+8, P+8 if guard=='owner' else P)
            m.ww(pad, int(guard=='busy'))
            m.wf(orbit, 0.)
            m.wf(transition+0x20, 0.)
            obstructed = guard=='stick'
            for t,state in enumerate((0x10001,0x10000)):
                m.ww(P+0x114, state)
                m.ww(MAIN+0xb2c7e0, 700+t)
                m.w(cam, struct.pack('<6f',0.,300.,-1000.,0.,150. if t==0 else 0.,0.))
                call('crm_hit_return_view', (UC_ARM64_REG_X0, MAIN), (UC_ARM64_REG_X1, cam),
                     (UC_ARM64_REG_X2, target), (UC_ARM64_REG_X3, reader))
                if t and guard=='free':
                    assert abs(m.rf(target+4)-150.) < .001
            expected = (.35 - 150./math.hypot(150.,1000.))/.65 if guard=='free' else 0.
            for address in (orbit, transition+0x20):
                assert math.isclose(m.rf(address),expected,abs_tol=.0001), (story,guard,m.rf(address))
            assert int.from_bytes(u.mem_read(pad,4),'little')==int(guard=='busy')
            if guard=='free':
                # A shortened camera boom may still be well above or below
                # the player's view after the native transition timer ends.
                last = math.atan2(-150.,1000.)
                for frame in range(702, 723):
                    m.ww(MAIN+0xb2c7e0, frame)
                    m.wf(target+4, -280.)
                    call('crm_hit_return_view', (UC_ARM64_REG_X0, MAIN), (UC_ARM64_REG_X1, cam),
                         (UC_ARM64_REG_X2, target), (UC_ARM64_REG_X3, reader))
                    shown = math.atan2(m.rf(target+4)-300.,1000.)
                    assert abs(shown-last) <= .0151
                    last = shown
                # Stick input immediately releases the display hold.
                for frame in (723, 724):
                    obstructed = frame == 723
                    m.ww(MAIN+0xb2c7e0, frame)
                    m.wf(target+4, 0.)
                    call('crm_hit_return_view', (UC_ARM64_REG_X0, MAIN), (UC_ARM64_REG_X1, cam),
                         (UC_ARM64_REG_X2, target), (UC_ARM64_REG_X3, reader))
                    assert m.rf(target+4) == 0.
    finally:
        u.hook_del(rh)
    m.ww(pad, 0)
    obstructed = False
    m.ww(G + 0x78, 0)
    m.w(G + 0x503c, bytes(1))
    print('PASS hit recovery position and pitch for Leon and both Ada chapters, stick, walls, kick and gun transitions')

    def float_bits(value):
        return struct.unpack('<I', struct.pack('<f', value))[0]

    # Run the shipped pre-collision eye-table entry, including its two owner
    # checks. Guns and a bound Leon blade receive identical XYZ for each pitch.
    ticket = MAIN + 0xb2cfc0
    preset, chase, head = P + 0x7200, P + 0xd000, P + 0x8800
    m.ww(MAIN + 0x113176c, 10)
    m.ww(P + 0x544, 0)
    m.w(G + 0x503c, bytes([0]))
    m.w(G + 0x5090, bytes(16))
    m.wq(MAIN + 0x1265a28, MAIN + 0x31cc60)
    m.ww(G + 0x1a8, 0)
    m.wq(P + 0x668, 0)
    m.wq(P + 0x938, m.wstate)
    m.wq(m.wstate + 0x38, m.gun)
    m.wq(m.gun + 0x3f8, P)
    m.w(m.wstate + 0x4e, bytes(1))
    m.wq(ticket, P)
    m.ww(ticket + 8, 0x100)
    m.ww(ticket + 12, int.from_bytes(u.mem_read(MAIN + 0xb2cc4c, 4), 'little'))
    m.ww(ticket + 0x14, 2)
    motion_table = P + 0x7400
    saved_table = bytes(u.mem_read(G + 0x70, 8))
    m.wq(G + 0x70, motion_table)
    m.ww(MAIN + 0xb2c7e0, 640)
    m.ww(motion_table, 136)
    m.w(P + 0x11a, bytes([100]))
    m.ww(motion_table + 0x8c, 0x300)
    m.ww(motion_table + 0x90, 0x380)
    m.ww(motion_table + 0x204, 0x500)
    m.ww(motion_table + 0x208, 0x580)
    m.ww(motion_table + 0x20c, 0x400)
    m.ww(motion_table + 0x210, 0x480)
    m.ww(motion_table + 0x218, 0x680)
    def knife_clip(offset, frames, channels):
        count = len(channels)
        desc = struct.pack('<' + 'H'*count, *(typ for bone,typ in channels))
        m.w(motion_table+offset, struct.pack('<HB',frames,count) + desc + bytes(b for b,t in channels))
    neutral = [(0, 1), (0, 4), (10, 2), (16, 2)]
    for offset, frames in ((0x300, 25), (0x500, 42)):
        knife_clip(offset, frames, neutral)
    for offset in (0x400, 0x600):
        knife_clip(offset, 42, neutral[1:])  # PL00 omits the root channel in overlays
    campaigns = ((0,0), (2,0x1000), (2,0x80000000),
                 *((actor,0x40000000) for actor in (0,2,4)))
    no_knife = ((1,0),(3,0x40000000),(5,0x40000000))
    for actor, story in (*campaigns, *no_knife):
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x78, story)
        for ada_lock, stop in ((0,0),(1,0),(0,0x40000000)):
            m.w(G + 0x84f1, bytes([ada_lock]))
            m.ww(G + 0x1a8, stop)
            rejected = int((actor,story) in no_knife or (actor == 2 and ada_lock) or bool(stop))
            for site, game_reg, output in ((0x60df28,UC_ARM64_REG_X20,UC_ARM64_REG_W8),
                                           (0x619cb8,UC_ARM64_REG_X8,UC_ARM64_REG_W9),
                                           (0x632958,UC_ARM64_REG_X8,UC_ARM64_REG_W9)):
                run_hook(site, [(game_reg,G),(UC_ARM64_REG_X17,0x1234),(UC_ARM64_REG_NZCV,0x60000000)])
                assert u.reg_read(output)==rejected
                assert u.reg_read(game_reg)==G and u.reg_read(UC_ARM64_REG_X17)==0x1234
                assert u.reg_read(UC_ARM64_REG_NZCV)==0x60000000
    m.w(G+0x84f1,bytes(1))
    m.ww(G+0x1a8,0)
    try:
        for actor, story, owner, phase, age, down, native_pair in (
            *((actor, story, P, 2, 0, 0x600, True) for actor, story in (*campaigns,*no_knife)),
            (0,0,P,2,4,0x600,True), (0,0,P,2,5,0x600,True),
            (1,0,P,2,0,0x600,True), (0,0,0,2,0,0x600,True),
            (0,0,P,1,0,0x600,True), (0,0,P,2,0,0,True),
            (2,0x1000,P,2,0,0x600,False),
        ):
            m.w(G + 0x503c, bytes([actor]))
            m.ww(G + 0x78, story)
            m.wq(ticket, owner)
            m.ww(ticket + 0x10, 640 - age)
            m.ww(ticket + 0x14, phase)
            m.ww(motion_table + 0x214, down)
            draw = motion_table + 0x300 if native_pair else 0x1234
            event = motion_table + 0x380
            run_hook(0x3200bc, [(UC_ARM64_REG_X19, P), (UC_ARM64_REG_X2, draw),
                                (UC_ARM64_REG_X3, draw), (UC_ARM64_REG_X5, event),
                                (UC_ARM64_REG_W8, 4)])
            active = (actor,story) in campaigns and owner == P and phase == 2 and age <= 4 and down and native_pair
            assert u.reg_read(UC_ARM64_REG_X3) == (motion_table + 0x400 if active else draw)
            assert u.reg_read(UC_ARM64_REG_X4) == (motion_table + down if active else draw)
            assert u.reg_read(UC_ARM64_REG_X2) == draw and u.reg_read(UC_ARM64_REG_X5) == event
            assert u.reg_read(UC_ARM64_REG_W8) == 4
        # Same frame count and channel header, but the last wrist in the
        # downward track differs. Reject the whole substitution in every role.
        knife_clip(0x600, 42, [(0,4),(10,2),(17,2)])
        for actor, story in campaigns:
            m.w(G + 0x503c, bytes([actor]))
            m.ww(G + 0x78, story)
            m.ww(motion_table + 0x214, 0x600)
            draw = motion_table + 0x300
            for channels in (neutral, [(0,4),(10,2),(16,2)], [(0,4),(10,4),(16,4)]):
                knife_clip(0x300, 25, channels)
                run_hook(0x3200bc, [(UC_ARM64_REG_X19, P), (UC_ARM64_REG_X2, draw),
                                    (UC_ARM64_REG_X3, draw), (UC_ARM64_REG_X5, motion_table+0x380),
                                    (UC_ARM64_REG_W6, 3), (UC_ARM64_REG_W8, 4)])
                assert u.reg_read(UC_ARM64_REG_X3) == u.reg_read(UC_ARM64_REG_X4) == draw
                assert u.reg_read(UC_ARM64_REG_W6) == 3
        # Ada's native ready triplet is internally compatible. Replacing
        # all three visuals must keep the 25-frame draw and its event track.
        m.w(G + 0x503c, bytes([2]))
        m.ww(G + 0x78, 0x1000)
        draw = motion_table + 0x300
        ready = [motion_table + n for n in (0x500, 0x400, 0x600)]
        knife_clip(0x300, 25, [(0,1),(10,4),(16,4)])
        for clip in ready:
            knife_clip(clip-motion_table, 42, [(0,4),(10,2),(16,2)])
        for end_frame, compatible in ((42, True), (18, False)):
            m.ww(motion_table, 136)
            m.w(ready[2], struct.pack('<H', end_frame))
            event = motion_table + 0x380
            run_hook(0x3200bc, [(UC_ARM64_REG_X19, P), (UC_ARM64_REG_X2, draw),
                                (UC_ARM64_REG_X3, draw), (UC_ARM64_REG_X5, event),
                                (UC_ARM64_REG_W6, 3), (UC_ARM64_REG_W8, 4)])
            assert [u.reg_read(r) for r in (UC_ARM64_REG_X2, UC_ARM64_REG_X3, UC_ARM64_REG_X4)] == (
                ready if compatible else [draw]*3)
            assert u.reg_read(UC_ARM64_REG_X5) == event
            m.w(P + 0x300, struct.pack('<H', 42))
            m.wf(motion_table, .35)
            run_hook(0x3200d0, [(UC_ARM64_REG_X19, P), (UC_ARM64_REG_X21, motion_table)])
            assert struct.unpack('<H', u.mem_read(P + 0x300, 2))[0] == (25 if compatible else 42)
            assert u.reg_read(UC_ARM64_REG_S0) == float_bits(.35)
    finally:
        m.w(G + 0x70, saved_table)
        m.w(G + 0x503c, bytes(1))
        m.ww(G + 0x78, 0)
    print('PASS each playable knife draws with its own motion archive and preserves alternate draw/event pairs')
    m.wq(P + 0x108, head)
    m.w(P + 0x11a, bytes([6]))
    m.wf(head + 0x84, m.rf(P+0xa8) + 1550.)
    def head_part(uc, *args):
        uc.reg_write(UC_ARM64_REG_X0, head)
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))
    head_hook = u.hook_add(UC_HOOK_CODE, head_part, begin=MAIN+0x2b4f90, end=MAIN+0x2b4f90)
    try:
        for (actor, story), pitch in product(campaigns, (-.8, 0., .65)):
            m.w(G + 0x503c, bytes([actor]))
            m.ww(G + 0x78, story)
            results = []
            for state, held in ((0x01010600, 0x10), (0x01010b00, 0x800)):
                m.ww(P + 0x114, state)
                m.wq(MAIN + 0x124ec50, held)
                assert call('crm_knife_aim_camera', (UC_ARM64_REG_X0, MAIN),
                            (UC_ARM64_REG_X1, P)) == (held == 0x800)
                m.w(preset, bytes(44))
                m.wf(chase + 0x270, pitch)
                u.reg_write(UC_ARM64_REG_X20, P)
                u.reg_write(UC_ARM64_REG_X23, preset)
                u.reg_write(UC_ARM64_REG_X24, chase)
                u.reg_write(UC_ARM64_REG_X30, STOP)
                u.emu_start(MAIN + 0x5d2a28, STOP, count=10000)
                assert u.reg_read(UC_ARM64_REG_PC) == STOP
                results.append(bytes(u.mem_read(preset, 44)))
            assert results[0] == results[1] and any(results[0][:12])
            assert results[0][12:] == bytes(32)
        m.w(G + 0x503c, bytes([1]))
        m.ww(G + 0x78, 0)
        assert not call('crm_knife_aim_camera', (UC_ARM64_REG_X0, MAIN), (UC_ARM64_REG_X1, P))
        m.wq(ticket, 0)
        m.w(G + 0x28, bytes([3]))
        for actor, story in campaigns:
            m.w(G + 0x503c, bytes([actor]))
            m.ww(G + 0x78, story)
            for state, stop, quick, expected in (
                (0x01010b00, 0, 0, 1), (0x00010b00, 0, 0, 1), (0x00020b00, 0, 0, 0),
                (0x00000b00, 0, 0, 0), (0x01010b00, 0, 1, 0), (0x01010b00, 0x40000000, 0, 0)
            ):
                m.ww(P + 0x114, state)
                m.w(m.wstate + 0x4e, bytes([quick]))
                m.ww(G + 0x1a8, stop)
                assert call('crm_knife_aim_camera', (UC_ARM64_REG_X0, MAIN),
                            (UC_ARM64_REG_X1, P)) == expected
            m.wq(ticket, P)
            m.ww(G + 0x1a8, 0)
            m.w(m.wstate + 0x4e, bytes(1))
            for phase in (0,1,2):
                m.ww(P + 0x114, 0xb00 | (phase << 16))
                assert call('crm_knife_aim_camera', (UC_ARM64_REG_X0, MAIN), (UC_ARM64_REG_X1, P))
            m.wq(ticket, 0)
        print('PASS playable knife tickets cover draw, ready and swings; quick knife and scripts retain native control')
        m.w(G + 0x503c, bytes([2]))
        m.wq(MAIN + 0x124ec50, 0x10)
        m.ww(G + 0x1a8, 0)
        for story, slot, ctl, phase, sub, owner, expected in (
            (0x1000, 48, 0x3144a0, 1, 1, P, True),
            (0x80000000, 48, 0x3144a0, 1, 2, P, True),
            (0x1000, 48, 0x3144a0, 2, 1, P, True),
            (0x1000, 48, 0x3144a0, 0, 1, P, False),
            (0x1000, 48, 0x3144a0, 4, 1, P, False),
            (0x1000, 48, 0x3144a0, 1, 1, 0, False),
            (0x1000, 4, 0x3144a0, 1, 1, P, False),
            (0x1000, 48, 0x31cc60, 1, 1, P, False),
            (0x40000000, 48, 0x3144a0, 1, 1, P, True),
            (0x40000000, 28, 0x313790, 1, 3, P, True),
            (0x40000000, 28, 0x313790, 2, 0, P, True),
            (0x40000000, 28, 0x313790, 0, 1, P, False),
            (0x40000000, 28, 0x313790, 3, 1, P, False),
            (0x40000000, 28, 0x313790, 4, 0, P, False),
            (0x40000000, 28, 0x3144a0, 1, 3, P, False),
            (0x40000000, 48, 0x313790, 1, 3, P, False),
            (0x40000000, 28, 0x313790, 1, 3, P+8, False),
        ):
            m.w(G + 0x503c, bytes([4 if slot == 28 else 2]))
            m.ww(G + 0x78, story)
            m.w(G + 0x5034, bytes([slot]))
            m.wq(MAIN + 0x1265a28, MAIN + ctl)
            m.w(P + 0x114, bytes([0, 6, phase, sub]))
            m.wq(m.gun + 0x3f8, owner)
            assert call('crm_bow_aim_camera', (UC_ARM64_REG_X0, MAIN),
                        (UC_ARM64_REG_X1, P)) == expected
        print('PASS both stock bow controllers use their own shoulder, aim-turn and firing states')
    finally:
        m.wq(m.gun + 0x3f8, P)
        m.wq(MAIN + 0x1265a28, MAIN + 0x31cc60)
        m.ww(G + 0x1a8, 0)
        m.ww(G + 0x78, 0)
        m.w(m.wstate + 0x4e, bytes(1))
        m.w(G + 0x503c, bytes(1))
        m.wq(ticket, 0)
        u.hook_del(head_hook)

    # Draw, hold, attack and sheath all leave the collision-resolved shoulder
    # pose intact, independently of which stick or near surface was captured.
    for phase in range(4):
        u.reg_write(UC_ARM64_REG_W8, phase)
        u.emu_start(MAIN + 0x63e884, MAIN + 0x650238, count=2)
        assert u.reg_read(UC_ARM64_REG_PC) == MAIN + 0x650238
    m.wf(G + 0xa4, .5)
    m.ww(MAIN + 0xb2c7b0, 0)
    m.w(position, struct.pack('<3f', 0., 0., 0.))
    m.wq(MAIN + 0x124ec50, 0x800)
    m.wf(P + 0xb4, 0.)
    m.ww(P + 0x114, 0)
    m.w(G + 0xa8, bytes(48))  # unpublished display uses the native body destination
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
            call('crm_knife_draw_basis_yaw', (UC_ARM64_REG_X0, MAIN), (UC_ARM64_REG_X1, P))
            remaining, = struct.unpack('<f', struct.pack('<I', u.reg_read(UC_ARM64_REG_S0)))
            assert abs(m.rf(P + 0xb4) + remaining - .2) < .0001
        call('crm_knife_body_tick', (UC_ARM64_REG_X0, MAIN))
        assert m.rf(P + 0xb4) - prev <= .058
    assert math.isclose(m.rf(P + 0xb4), .2, abs_tol=1e-5)

    # A standing turn commits a final 2.2-degree step after the knife press.
    # Finish the shoulder turn through draw frames, including across +/- pi.
    for state, start, destination in ((0x30400, .3, -2.5), (0x30400, 2.9, -3.0),
                                      (0, 0., -2.95), (0x10000, -.1, 2.82)):
        m.wf(P + 0xb4,start)
        m.ww(P + 0x114, state)
        m.ww(MAIN + 0xb2c7e0,660)
        call('crm_knife_body_seed',(UC_ARM64_REG_X0, MAIN),(UC_ARM64_REG_X1, P),
             (UC_ARM64_REG_S0,float_bits(destination)))
        prev = start + .038
        m.wf(P + 0xb4,prev)
        m.ww(P + 0x114,0x1000b00)
        for epoch in range(661,677):
            if epoch == 672:
                m.ww(P + 0x114, 0x04010b00)
            m.ww(MAIN + 0xb2c7e0,epoch)
            call('crm_knife_body_tick',(UC_ARM64_REG_X0, MAIN))
            after = m.rf(P + 0xb4)
            assert 0 < abs(math.remainder(after-prev,math.tau)) < .29
            prev = after
        assert abs(math.remainder(prev-destination,math.tau)) < 1.e-5

    # The native Eye/Target may already be levelled at the input poll.
    # The previous render matrix is the authority for visible pitch.
    def set_render_pitch(pitch):
        c, s = math.cos(pitch), math.sin(pitch)
        m.w(G + 0xa8, struct.pack('<12f', -1,0,0,0, 0,c,-s,1450, 0,-s,-c,-1000))

    # Moving and drawing on the same input must leave the first body turn
    # to the same stride controller that moves the player.
    prior_state = bytes(u.mem_read(P + 0x114, 4))
    prior_heading = m.rf(P + 0xb4)
    for actor, story in campaigns:
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x78, story)
        set_render_pitch(.2)
        m.wf(P + 0xb4, 2.95)
        m.ww(P + 0x114, 0)
        m.ww(MAIN + 0xb2c7b0, 2500)
        call('crm_knife_body_seed', (UC_ARM64_REG_X0, MAIN), (UC_ARM64_REG_X1, P),
             (UC_ARM64_REG_S0, float_bits(.15)))
        assert u.reg_read(UC_ARM64_REG_S0) == float_bits(2.95)
    m.w(G + 0x503c, bytes(1))
    m.ww(G + 0x78, 0)
    m.ww(MAIN + 0xb2c7b0, 0)
    m.w(P + 0x114, prior_state)
    m.wf(P + 0xb4, prior_heading)

    # The physical aim solver checks the native snapshot three times. The
    # optical hook may change its output registers, never the caller's bytes.
    saved = struct.pack('<7f', 10., 20., 30., 40., 50., 60., 70.)
    sp = u.reg_read(UC_ARM64_REG_SP)
    for pitch in (-1.16, -1., -.3, .3, .9, 1.16):
        set_render_pitch(pitch)
        m.w(sp + 0x50, saved)
        run(0x3d95c8, [(UC_ARM64_REG_X19, P), (UC_ARM64_REG_X20, G),
                       (UC_ARM64_REG_Q0, int.from_bytes(saved[:16], 'little'))])
        assert bytes(u.mem_read(sp + 0x50, len(saved))) == saved
        def vector(reg):
            return struct.unpack('<4f', u.reg_read(reg).to_bytes(16, 'little'))[:3]
        eye, end = vector(UC_ARM64_REG_Q0), vector(UC_ARM64_REG_Q1)
        assert eye == (0., 1450., -1000.)
        assert abs(math.atan2(end[1]-eye[1], end[2]-eye[2]) - pitch) < .001
    set_render_pitch(0.)
    m.w(G + 0x14c, struct.pack('<6f', 0., 1450., -1000., 0., 1450., 0.))
    m.w(cam, struct.pack('<3f', 500., 1450., -1000.))
    wanted = struct.pack('<3f', 500., 1450., 0.)
    def draw_view():
        m.w(target, wanted)
        return call('crm_knife_draw_view', (UC_ARM64_REG_X0, MAIN),
                    (UC_ARM64_REG_X1, cam), (UC_ARM64_REG_X2, target))

    options = P+0x1c010
    snapshot = MAIN+0xb2cc00
    m.wq(MAIN+0xb1ae10, options)
    m.wq(snapshot, P)
    m.wq(snapshot+0x10, P+16)
    m.ww(snapshot+0x28, 1)
    m.ww(snapshot+0xc0, 27)
    m.ww(snapshot+0xe8, 27)
    m.ww(snapshot+0xc4, 1)
    m.wq(snapshot+0xd8, 0)
    m.ww(options, 0)
    rh = u.hook_add(UC_HOOK_CODE, view_ray, begin=camera_ray, end=camera_ray)
    for dt, frames in ((.5, 20), (1., 10)):
        m.wf(G + 0xa4, dt)
        m.ww(MAIN + 0xb2c7e0, 800)
        call('crm_knife_body_seed', (UC_ARM64_REG_X0, MAIN), (UC_ARM64_REG_X1, P),
             (UC_ARM64_REG_S0, float_bits(.2)))
        expected_yaw = 0.
        for tick in range(frames):
            m.ww(MAIN + 0xb2c7e0, 800 + tick)
            steer = tick in (3, 4)
            m.w(snapshot + 0xd8, struct.pack('<ii', 32767 if steer else 0, 0))
            # Use the native turn rate on matching input. The next native
            # frame snaps backwards during draw; keep turning with the stick.
            raw = -.03*dt if tick == 3 else .7 if tick == 4 else 0.
            wanted = struct.pack('<3f', 500.+1000.*math.tan(raw), 1450., 0.)
            if tick == 3:
                expected_yaw -= .03*dt
            if tick == 4:
                expected_yaw -= .05*dt
            for _ in range(2):
                m.w(cam, struct.pack('<3f', 500.,1450.,-1000.))
                assert draw_view()
                angle = math.atan2(m.rf(target) - m.rf(cam), m.rf(target+8) - m.rf(cam+8))
                assert abs(angle - expected_yaw) < .001

    # Body and shoulder move vertically on ready. With no vertical input,
    # the horizon stays fixed during draw, ready and strike. Moving the
    # stick on the next tick changes pitch exactly once, even on a repeat copy.
    try:
        for (actor, story), pitch in product(campaigns, (-1., 0., .5)):
            m.w(G + 0x503c, bytes([actor]))
            m.ww(G + 0x78, story)
            set_render_pitch(pitch)
            inverted = pitch > 0
            m.ww(options, 0x80000000 if inverted else 0)
            m.ww(snapshot+0xc4, 2 if inverted else 1)
            m.w(snapshot+0x20, struct.pack('<ii', 0, -32767))
            m.ww(P + 0x114, 0xb00)
            m.ww(MAIN + 0xb2c7e0, 850)
            call('crm_knife_body_seed', (UC_ARM64_REG_X0, MAIN), (UC_ARM64_REG_X1, P),
                 (UC_ARM64_REG_S0, float_bits(.2)))
            expected = pitch
            for tick in range(35):
                m.ww(P + 0x114, [0xb00, 0x10b00, 0x20b00][min(2,tick//15)])
                m.ww(MAIN + 0xb2c7e0, 850+tick)
                stick_y = 32767 if tick in (1, 12, 23) else 0
                m.ww(snapshot+0xe8, 26 if tick == 12 else 27)
                m.w(snapshot+0xd8, struct.pack('<ii',0,stick_y))
                lower, upper = math.radians(-40), math.radians(35)
                if tick:
                    expected += max(-.065, min(.065, max(lower, min(upper, expected)) - expected))
                if tick in (1, 23):
                    expected += -.02 if inverted else .02
                for repeat in range(2):
                    m.w(cam, struct.pack('<3f',500.,1800.,-1000.))
                    assert draw_view()
                    v = [m.rf(target+i) - m.rf(cam+i) for i in (0,4,8)]
                    assert abs(math.atan2(v[1], math.hypot(v[0],v[2])) - expected) < .001
            held_yaw = math.atan2(v[0], v[2])
            # Ordinary gun shoulder projection of Leon's upper-body pivot.
            eye = struct.unpack('<3f', u.mem_read(cam, 12))
            torso = (-eye[0], 1450. - eye[1], -eye[2])
            sy, cy = math.sin(held_yaw), math.cos(held_yaw)
            sin_pitch, cos_pitch = math.sin(expected), math.cos(expected)
            forward = torso[0]*sy + torso[2]*cy
            depth = forward*cos_pitch + torso[1]*sin_pitch
            assert abs((-torso[0]*cy + torso[2]*sy)/depth + .48) < .001
            assert abs((torso[1]*cos_pitch - forward*sin_pitch)/depth + .075) < .001
            assert abs(math.dist(eye, (0., 1450., 0.)) - 1370.) < .1
            # The sheath camera switches to a level table well before Chase
            # restores its free pitch. Both copies must keep the shown ray.
            m.wq(MAIN + 0x124ec50, 0)
            for tick in range(35, 112):
                m.ww(MAIN + 0xb2c7e0, 850 + tick)
                m.ww(P + 0x114, 0x1030b00 if tick < 76 else 0)
                # Pressing draw during the outgoing clip queues the next
                # draw. Until its native initializer runs, keep this view.
                m.wq(MAIN + 0x124ec50, 0x800 if 54 <= tick < 75 else 0)
                if tick == 88:
                    m.w(MAIN+0xb2c7b0, struct.pack('<ii', 0, 32767))
                for _ in range(2):
                    shift = 300. if tick >= 92 else 0.
                    m.w(cam, struct.pack('<6f', 500.+shift,1800.,-1000.,620.+shift,1800.,0.))
                    assert not draw_view()
                    assert call('crm_knife_sheath_view', (UC_ARM64_REG_X0, MAIN),
                                (UC_ARM64_REG_X1, cam), (UC_ARM64_REG_X2, target))
                    v = [m.rf(target+i) - m.rf(cam+i) for i in (0,4,8)]
                    assert abs(math.atan2(v[1], math.hypot(v[0],v[2])) - expected) < .001
                    assert abs(math.atan2(v[0], v[2]) - held_yaw) < .001
                    if tick == 91:
                        walking_eye = bytes(u.mem_read(cam, 12))
                    if tick >= 92:
                        assert bytes(u.mem_read(cam, 12)) == walking_eye
            m.wq(MAIN + 0x124ec50, 0x10)
            assert not call('crm_knife_sheath_view', (UC_ARM64_REG_X0, MAIN),
                            (UC_ARM64_REG_X1, cam), (UC_ARM64_REG_X2, target))
            m.wq(MAIN+0xb2c7b0, 0)
            m.wq(MAIN + 0x124ec50, 0x800)
    finally:
        u.hook_del(rh)
        m.w(G + 0x503c, bytes(1))
        m.ww(G + 0x78, 0)
    for held, state, skip in ((0, 0xb00, 1), (0x10, 0x600, 1),
                              (0x800, 0x030b00, 1), (0x800, 0xb00, 3)):
        m.wq(MAIN + 0x124ec50, 0x800)
        m.ww(MAIN + 0xb2c7e0, 900)
        call('crm_knife_body_seed', (UC_ARM64_REG_X0, MAIN), (UC_ARM64_REG_X1, P),
             (UC_ARM64_REG_S0, float_bits(.2)))
        m.wq(MAIN + 0x124ec50, held)
        m.ww(P + 0x114, state)
        m.ww(MAIN + 0xb2c7e0, 900 + skip)
        assert not draw_view() and bytes(u.mem_read(target, 12)) == wanted
    print('PASS blade preserves actual display pitch through draw, ready and strike and yields on interruption')

    # At 60 Hz the outgoing 26-frame draw goes 25.5 -> 0. Sampling zero
    # moves the hand back to the holster for a frame. Only intercept this
    # boundary; an ordinary update, interrupted hold or strike stays native.
    native_step = MAIN + 0x2b7c60
    def animation_step(uc, *_):
        assert uc.reg_read(UC_ARM64_REG_X0) == P
        assert uc.reg_read(UC_ARM64_REG_X1) == 0
        uc.reg_write(UC_ARM64_REG_W0, 4)
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    hook = u.hook_add(UC_HOOK_CODE, animation_step, begin=native_step, end=native_step)
    try:
        for frame, dt, actor, story, state, held, result in (
            *((25.5,.5,actor,story,0x4010b00,0x800,1) for actor,story in campaigns),
            *((25.5,.5,actor,story,0x4010b00,0x800,4) for actor,story in no_knife),
            (25., 1., 0, 0, 0x4010b00, 0x800, 1),
            (25., .5, 0, 0, 0x4010b00, 0x800, 1), (24.5003, .5, 0, 0, 0x4010b00, 0x800, 4),
            (25.0003, .5, 0, 0, 0x4010b00, 0x800, 1), (25.5, .5, 0, 0, 0x2010b00, 0x800, 4),
            (25.5, .5, 0, 0, 0x4010b00, 0, 4),
        ):
            m.wf(G + 0xa4, dt)
            m.w(G + 0x503c, bytes([actor]))
            m.ww(G + 0x78, story)
            m.ww(P + 0x114, state)
            m.wq(MAIN + 0x124ec50, held)
            m.w(P + 0x2fc, struct.pack('<fIf', frame, 26, 1.))
            m.w(P + 0x27e, bytes(2))
            run_hook(0x320784, [(UC_ARM64_REG_X0, P), (UC_ARM64_REG_X1, 0)])
            assert u.reg_read(UC_ARM64_REG_W0) == result
            assert math.isclose(m.rf(P + 0x2fc), frame, abs_tol=2.e-6)
            assert u.mem_read(P + 0x27e, 1)[0] == (result == 1)
            run_hook(0x320360, [(UC_ARM64_REG_X19, P)])
            expected_blend = 10 if (actor, story) in campaigns and state == 0x4010b00 and held else 3
            assert u.reg_read(UC_ARM64_REG_W6) == expected_blend
            run_hook(0x320360, [(UC_ARM64_REG_X19, P)])
            assert u.reg_read(UC_ARM64_REG_W6) == 3
    finally:
        u.hook_del(hook)
        m.w(G + 0x503c, bytes(1))
    print('PASS each supported knife retains the last draw pose at its native ready boundary')

    m.wf(G + 0xa4, .5)
    native_eye, native_target = matrix + 0x40, matrix + 0x50
    m.w(cam, struct.pack('<3f', 0., 1500., -1000.))
    m.w(native_eye, struct.pack('<3f', 0., 1500., -1000.))
    manual = MAIN + 0x10940
    hook = u.hook_add(UC_HOOK_CODE, view_ray, begin=manual, end=manual)
    try:
        # A settled gun should return to its last visible pitch even when
        # the player releases aim without touching the right stick.
        for story, degrees in product((0, 0x1000, 0x80000000), (-35, -4, 12)):
            m.w(G + 0x503c, bytes([2 if story else 0]))
            m.ww(G + 0x78, story)
            m.ww(G + 0x5020, 0x100)
            m.wq(transition, P)
            m.ww(transition + 8, 0x100)
            m.ww(transition + 0x24, 2)
            m.wq(MAIN + 0x124ec50, 0x10)
            pitch = math.radians(degrees)
            m.w(target, struct.pack('<3f', 0., 1500. + 1000. * math.tan(pitch), 0.))
            m.w(native_target, struct.pack('<3f', 0., 1500., 0.))
            y = math.sin(pitch) + .35
            expected = max(-1., min(1., y / (.65 if y >= 0 else .5)))
            for lock, room, state, mode, want in (
                (0, 0x100, 0x1010600, 10, expected), (1, 0x100, 0x1010600, 10, -.9),
                (0, 0x101, 0x1010600, 10, -.9), (0, 0x100, 0x600, 10, -.9),
                (0, 0x100, 0x4010600, 10, -.9),
                (0, 0x100, 0x1010600, 17, -.9)):
                m.ww(pad, lock)
                m.ww(transition + 8, room)
                m.ww(transition + 0x10, 67)
                m.wf(transition + 0x20, -.9)
                m.ww(MAIN + 0x113176c, mode)
                m.ww(P + 0x114, state)
                call('crm_gun_return_view', (UC_ARM64_REG_X0, MAIN),
                     (UC_ARM64_REG_X1, cam), (UC_ARM64_REG_X2, target),
                     (UC_ARM64_REG_X3, native_eye), (UC_ARM64_REG_X4, native_target),
                     (UC_ARM64_REG_X5, 0))
                assert math.isclose(m.rf(transition + 0x20), want, abs_tol=.0001)
                assert int.from_bytes(u.mem_read(pad, 4), 'little') == lock
        m.ww(MAIN + 0x113176c, 10)
        rear = MAIN + 0xb2cde0
        def publish():
            call('crm_gun_return_view', (UC_ARM64_REG_X0, MAIN),
                 (UC_ARM64_REG_X1, cam), (UC_ARM64_REG_X2, target),
                 (UC_ARM64_REG_X3, native_eye), (UC_ARM64_REG_X4, native_target),
                 (UC_ARM64_REG_X5, 0))
        for reason, owner, fresh, wanted in ((2, P, 1, .24), (1, P, 1, -.8),
                                             (2, P + 4, 1, -.8), (2, P, 0, -.8)):
            m.ww(rear + 0x8c, 7)
            m.ww(P + 0x114, 0x1010600)
            m.wq(MAIN + 0x124ec50, 0x10)
            m.ww(MAIN + 0xb2c7e0, 610)
            m.w(target, struct.pack('<3f', 1000.*math.sin(.24), 1500., 1000.*math.cos(.24)-1000.))
            publish()
            m.wq(rear + 0x58, owner)
            m.w(rear + 0x60, bytes(u.mem_read(transition + 8, 8)))
            m.ww(rear + 0x68, reason)
            m.ww(rear + 0x8c, 7 + fresh)
            m.wf(rear + 0x6c, -.8)
            m.wq(MAIN + 0x124ec50, 0)
            m.ww(P + 0x114, 0x10000)
            m.ww(MAIN + 0xb2c7e0, 611)
            publish()
            assert math.isclose(m.rf(rear + 0x6c), wanted, abs_tol=.0001)
        print('PASS ordinary gun release pitch in all campaigns, draw, scope, room and busy-lock guards')
        obstructed = True  # reuse the boolean return stub as a pressed stick
        for story, slot in product((0, 0x1000, 0x80000000), (1, 2, 3, 4, 0x11, 0x0b, None)):
            blade = slot is None
            m.w(G + 0x503c, bytes([2 if story else 0]))
            m.ww(G + 0x78, story)
            m.w(G + 0x5034, bytes([slot or 1]))
            m.wq(ticket, P if blade and not story else 0)
            for i in range(6):
                held_state = 0x01010b00 if blade else 0x600
                m.ww(P + 0x114, held_state if i == 0 else 0x10100)
                m.wq(MAIN + 0x124ec50, (0x800 if blade else 0x10) if i == 0 else 0)
                m.ww(MAIN + 0xb2c7e0, 670 + 10 * (slot or 20) + i)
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
        m.ww(G + 0x78, 0)
        m.w(G + 0x503c, bytes(1))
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
        m.wq(ticket, 0)
        u.hook_del(hook)
    print('PASS identical gun/blade shoulder offsets, draw body turn and first-frame stick on release')


def test_muzzle_attachment(m, run):
    u = m.uc
    root, muzzle, sequence = P + 0x18000, P + 0x18400, P + 0x18a00
    m.wq(MAIN + 0xb1ae08, G)
    m.wq(MAIN + 0x113b398, P)
    m.ww(MAIN + 0x113176c, 10)
    m.wq(MAIN + 0x124ec50, 0x10)
    m.w(G + 0x28, bytes([3]))
    m.ww(G + 0x1a8, 0)
    m.wq(P + 0x938, m.wstate)
    m.wq(m.wstate + 0x38, m.gun)
    m.wq(m.gun + 0x3f8, P)
    m.wq(m.gun + 0x108, root)
    m.w(m.gun + 9, bytes(1))
    m.w(m.gun + 0x11a, bytes([2]))
    m.wq(root + 0x108, muzzle)
    m.wq(muzzle + 0x78, root)
    m.wq(muzzle + 0x108, 0)
    m.w(muzzle + 0x48, struct.pack('<12f', 1,0,0,-400, 0,1,0,20, 0,0,1,80))
    m.ww(sequence, 2)
    m.w(sequence + 0x37, bytes([1]))
    def build_pose():
        run(0x2b4f64, [(UC_ARM64_REG_X19, m.gun)])
    def emit(bank, variant=0, kind=10):
        for reg, value in ((UC_ARM64_REG_X0, sequence), (UC_ARM64_REG_X1, m.gun),
                           (UC_ARM64_REG_X2, bank), (UC_ARM64_REG_X3, variant),
                           (UC_ARM64_REG_X4, kind), (UC_ARM64_REG_X5, MAIN),
                           (UC_ARM64_REG_LR, STOP)):
            u.reg_write(reg, value)
        u.emu_start(MAIN + MODDELTA + m.sym['crm_flash_sequence'], STOP, count=1000)
        assert u.reg_read(UC_ARM64_REG_PC) == STOP
    muzzle_sequences = ((0x39,1), (0x48,0), (0x3b,1), (0x3e,0), (0x3f,0), (0x4c,0))
    for (actor, story), (bank, variant) in product(GUN_CAMPAIGNS, muzzle_sequences):
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x78, story)
        m.wf(muzzle + 0x24, 0)
        m.w(root + 0x18, struct.pack('<12f', 0,0,1,100, 0,1,0,200, -1,0,0,300))
        m.wf(muzzle + 0x54, -400)
        m.ww(P + 0x114, 0x1010600)
        m.ww(MAIN + 0xb2c7e0, 45000)
        build_pose()
        m.ww(P + 0x114, 0x1020600)
        m.ww(MAIN + 0xb2c7e0, 45001)
        emit(0x15)
        emit(0x39, 2)
        emit(0x3e, 1)
        emit(0x39, 0, 1)
        assert not m.rf(muzzle + 0x24)
        emit(bank, variant)
        assert struct.unpack('<3f', u.mem_read(muzzle + 0x80, 12)) == (180, 220, 700)
        m.wf(root + 0x24, 160)
        m.wf(muzzle + 0x54, -850)  # firing clip moves the dummy independently
        build_pose()
        assert m.rf(muzzle + 0x24) == 240 and m.rf(muzzle + 0x54) == -850
        # Include steep recoil outside the former shoulder range.
        for degrees in (-65, -40, 35, 65):
            angle = math.radians(degrees)
            c, s = math.cos(angle), math.sin(angle)
            m.w(root + 0x18, struct.pack('<12f', 0,0,1,160, s,c,0,200, -c,s,0,300))
            build_pose()
            expected = 240, 200 - 400*s + 20*c, 300 + 400*c + 20*s
            assert math.dist(struct.unpack('<3f', u.mem_read(muzzle + 0x80, 12)), expected) < .001
        m.ww(MAIN + 0xb2c7e0, 45007)
        m.wf(root + 0x24, 0)
        build_pose()
        assert m.rf(muzzle + 0x24) == 240
    # Rebuilding a model can keep the same weapon, root and part count.
    # Deliver the queued effect both before and after its first emission.
    m.w(G + 0x503c, bytes([0]))
    m.ww(G + 0x78, 0)
    m.wq(MAIN + 0x1265a28, MAIN + 0x31cc60)
    replacement = muzzle + 0x200
    m.wq(replacement + 0x78, root)
    for updated in (False, True):
        for change in ('linked-part', 'root', 'equipped', 'parent'):
            m.wq(m.wstate + 0x38, m.gun)
            m.wq(m.gun + 0x108, root)
            m.wq(root + 0x108, muzzle)
            m.wq(muzzle + 0x78, root)
            m.wf(muzzle + 0x54, -400)
            m.ww(P + 0x114, 0x1010600)
            m.ww(MAIN + 0xb2c7e0, 46000)
            build_pose()
            m.ww(P + 0x114, 0x1020600)
            if updated:
                emit(0x39)
            m.wf(muzzle + 0x24, 777.)
            m.wf(replacement + 0x24, 888.)
            if change == 'linked-part':
                m.wq(root + 0x108, replacement)
            elif change == 'root':
                m.wq(m.gun + 0x108, replacement)
            elif change == 'equipped':
                m.wq(m.wstate + 0x38, 0)
            else:
                m.wq(muzzle + 0x78, replacement)
            if updated:
                build_pose()
            else:
                emit(0x39)
            assert m.rf(muzzle + 0x24) == 777. and m.rf(replacement + 0x24) == 888., (updated,change)
    m.wq(m.wstate + 0x38, m.gun)
    m.wq(m.gun + 0x108, root)
    m.wq(root + 0x108, muzzle)
    m.wq(muzzle + 0x78, root)
    print('PASS muzzle effects retain the live socket and skip replaced weapon parts')


def test_ordinary_pitch_stores(m, run):
    m.wq(MAIN + 0xb1ae08, G)
    m.wq(MAIN + 0x113b398, P)
    m.wq(MAIN + 0x124ec50, 0x10)
    m.w(G + 0x28, bytes([3]))
    m.ww(G + 0x5028, 1200)
    m.w(G + 0x5090, bytes(16))
    m.ww(P + 0x544, 0)
    m.ww(P + 0x114, 0x1010600)
    # Earlier tests execute both callers as whole basic blocks. Split at the
    # individual return sites for this instruction-level store check.
    m.uc.ctl_remove_cache(MAIN + 0x33e0f0, MAIN + 0x33e920)
    m.ww(MAIN + 0xb2c7e0, 90000)  # No current camera draw snapshot.
    control = P + 0x7100
    # Follow the actual contact-height calculation up to the save of the world
    # target. A camera-only fix could otherwise leave the barrel aiming low.
    for rise in (-2700., 2700.):
        for reg, value in ((UC_ARM64_REG_S2, 1450.), (UC_ARM64_REG_S3, 1000.), (UC_ARM64_REG_S4, rise)):
            m.uc.reg_write(reg, int.from_bytes(struct.pack('<f', value), 'little'))
        m.uc.emu_start(MAIN + 0x406c74, MAIN + 0x40ecb4, count=32)
        assert m.uc.reg_read(UC_ARM64_REG_PC) == MAIN + 0x40ecb4
        target = struct.unpack('<4f', m.uc.reg_read(UC_ARM64_REG_Q0).to_bytes(16, 'little'))
        assert target[1] == 1450. + rise
    for actor, story in GUN_CAMPAIGNS:
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x78, story)
        for site, dst, addr in ((0x33e310, UC_ARM64_REG_S4, UC_ARM64_REG_X10),
                                (0x33e890, UC_ARM64_REG_S5, UC_ARM64_REG_X8)):
            for mode, stop, value in (
                (10, 0, 1.), (10, 0, -1.), (10, 0, .8),
                (10, 0, -.13), (16, 0, 1.), (10, 0x80000000, -1.),
            ):
                m.ww(G + 0x1a8, stop)
                m.w(MAIN + 0x113176c, bytes([mode]))
                bits = int.from_bytes(struct.pack('<f', value), 'little')
                run(site, [(UC_ARM64_REG_X19, P), (dst, bits), (addr, control)])
                assert abs(m.rf(control + 4) - value) < 1.e-6
    m.ww(G + 0x1a8, 0)
    m.w(G + 0x503c, bytes(1))
    m.ww(G + 0x78, 0)
    print('PASS native standing and moving shoulder pitch stores preserve the full native range without a draw snapshot in all campaigns')

    u = m.uc
    eye, raw, native = P + 0x8100, P + 0x8120, P + 0x8140
    m.w(eye, struct.pack('<3f', 0, 1400, 0))
    m.wf(G + 0xa4, .5)
    m.w(MAIN + 0x113176c, bytes([10]))
    for case, ((actor, story), initial) in enumerate(product(GUN_CAMPAIGNS, (58., -60.))):
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x78, story)
        native_target = struct.pack('<3f', 0, 1400 + 1000*math.tan(math.radians(initial)), 1000)
        m.w(native, native_target)
        expected = math.radians(initial)
        for tick in range(20):
            m.ww(MAIN + 0xb2c7e0, 91000 + 32 * case + tick)
            for _ in range(2):
                m.w(raw, native_target)
                for i, arg in enumerate((MAIN, eye, raw, eye, native, 0)):
                    u.reg_write(UC_ARM64_REG_X0 + i, arg)
                u.reg_write(UC_ARM64_REG_X30, STOP)
                u.emu_start(MAIN + MODDELTA + m.sym['crm_gun_return_view'], STOP, count=3000)
                assert u.reg_read(UC_ARM64_REG_PC) == STOP and u.reg_read(UC_ARM64_REG_X0) == 0
                actual = math.atan2(m.rf(raw + 4) - 1400, m.rf(raw + 8))
                assert abs(actual - expected) < .001, (story, initial, tick, actual, expected)
    m.w(G + 0x503c, bytes(1))
    m.ww(G + 0x78, 0)
    print('PASS high and low shoulder aim stay put after a missing draw snapshot, including repeat renders')


def test_rifle_reload_view(m):
    u = m.uc
    scope, tr, pin = P + 0xc000, MAIN + 0xb2cc40, MAIN + 0xb2c740
    pitch = MAIN + 0xb2c800
    m.wq(MAIN + 0x113b398, P)
    m.wq(MAIN + 0xb1ae08, G)
    m.wq(MAIN + 0x1131ec8, scope)
    m.ww(G + 0x28, 3)
    m.ww(G + 0x1a8, 0)
    m.ww(G + 0x5028, 1200)
    m.w(G + 0x5090, bytes(16))
    m.ww(P + 0x544, 0)
    epoch = 2300

    def call(name, *args):
        for i, value in enumerate(args):
            u.reg_write(UC_ARM64_REG_X0 + i, value)
        u.reg_write(UC_ARM64_REG_X30, STOP)
        u.emu_start(MAIN + MODDELTA + m.sym[name], STOP, count=10000)
        assert u.reg_read(UC_ARM64_REG_PC) == STOP

    def remember(mode, state, held):
        nonlocal epoch
        epoch += 1
        m.ww(MAIN + 0xb2c7e0, epoch)
        m.w(MAIN + 0x113176c, bytes([mode]))
        m.ww(P + 0x114, state)
        m.wq(MAIN + 0x124ec50, held)
        call('crm_remember_aim_entry', MAIN)

    for handler, actor, story in ((0x332cc0, 0, 0), (0x333df0, 2, 0x1000)):
        m.wq(MAIN + 0x1265a28, MAIN + handler)
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x78, story)
        for switched in (False, True):
            m.ww(G + 0x5020, 0x103)
            m.w(tr, struct.pack('<Q3I4fI', P, 0x103, 4, 65, 0., -1.6, .22, .3, 0))
            m.w(pin, struct.pack('<IIQ2f', 0, 1, P, -1.4, -1.6))
            m.w(pitch, struct.pack('<fIQ', .3, 1, P))
            remember(10, 0x1040600, 0)
            m.ww(tr + 0x10, 0); m.ww(tr + 0x24, 3)
            m.ww(pin + 4, 0); m.ww(pitch + 4, 0)
            remember(10, 0x30600, 0)
            if switched: m.ww(G + 0x5020, 0x104)
            m.w(tr, struct.pack('<Q3I4fI', P, 0x104 if switched else 0x103, 4, 65, 0., -.9, 0., 0., 0))
            m.w(pin, struct.pack('<IIQ2f', 0, 1, P, -.8, -.9))
            m.w(pitch, struct.pack('<fIQ', 0., 1, P))
            remember(10, 0x20000, 0)
            assert abs(m.rf(tr + 0x18) - (-.9 if switched else -1.6)) < .00001
            assert abs(m.rf(pitch) - (0 if switched else .3)) < .00001
            m.w(scope + 0x178, bytes(1))
            m.wf(scope + 0x118, -.42); m.wf(scope + 0x13c, .66); m.wf(P + 0xb4, .54)
            remember(16, 0x1010600, 0x10)
            remember(10, 0x1040600, 0x10)
            if switched: m.ww(tr + 12, 5)
            m.wf(scope + 0x118, 0.); m.wf(scope + 0x13c, 0.); m.wf(P + 0xb4, 0.)
            call('crm_recover_scope_wall', MAIN, scope)
            for addr, expected in ((scope + 0x118, -.42), (scope + 0x13c, .66), (P + 0xb4, .54)):
                assert abs(m.rf(addr) - (0. if switched else expected)) < .00001
    print('PASS rifle reload preserves the free orbit, scoped heading, pitch and zoom only within one room and generation')


def test_wall_aim(m):
    """A side wall changes parallax, then clears just as the player releases the stick."""
    u = m.uc
    eye, target, camera, native = (P + n for n in (0x7000, 0x7010, 0x7020, 0x7030))
    m.wq(MAIN + 0x113b398, P)
    m.wq(MAIN + 0x124ec50, 0x10)
    m.w(MAIN + 0x113176c, bytes([10]))
    m.w(G + 0x28, bytes([3]))
    m.ww(G + 0x1a8, 0)
    m.ww(G + 0x5028, 1200)
    m.w(G + 0x5090, bytes(16))
    m.w(P + 0xa4, bytes(12))
    m.ww(P + 0x544, 0)
    m.wf(G + 0xa4, 1.)
    m.w(G + 0xa8, struct.pack('<12f', -1,0,0,-500, 0,1,0,1500, 0,0,-1,-1200))
    m.wq(P + 0x938, m.wstate)
    m.wq(m.wstate + 0x38, m.gun)

    def invoke(symbol, *args):
        for i, value in enumerate(args):
            u.reg_write(UC_ARM64_REG_X0 + i, value)
        u.reg_write(UC_ARM64_REG_X30, STOP)
        u.emu_start(MAIN + MODDELTA + m.sym[symbol], STOP, count=12000)
        assert u.reg_read(UC_ARM64_REG_PC) == STOP

    def stick(uc, *_):
        uc.reg_write(UC_ARM64_REG_S0, 0x3f000000 if pressing else 0)
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    scoped = False
    def wall_ray(uc, *_):
        # Use a back wall for the shoulder and a front wall for the scope.
        segment = [struct.unpack('<f', uc.reg_read(UC_ARM64_REG_S0+i).to_bytes(4, 'little'))[0]
                   for i in range(6)]
        plane = 400 if scoped else -600
        hit = contact and (segment[2] < plane <= segment[5] if scoped else segment[2] > plane >= segment[5])
        if hit:
            t = (plane - segment[2]) / (segment[5] - segment[2])
            point = [a + t*(b-a) for a, b in zip(segment[:3], segment[3:])]
            m.w(uc.reg_read(UC_ARM64_REG_X0), struct.pack('<3f', *point))
            m.w(uc.reg_read(UC_ARM64_REG_X1), struct.pack('<3f', 0,0,1))
        uc.reg_write(UC_ARM64_REG_W0, int(hit))
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    callbacks = []
    for address, handler in ((MAIN + 0x10940, wall_ray),
                             (MAIN + MODDELTA + m.sym['crm_aim_stick_axis'], stick)):
        callbacks.append(u.hook_add(UC_HOOK_CODE, handler, begin=address, end=address))
    try:
        for (actor, story), controller in product(GUN_CAMPAIGNS, (0x31cc60, 0x3270f0, 0x3351a0)):
            m.w(G + 0x503c, bytes([actor]))
            m.ww(G + 0x78, story)
            m.wq(MAIN + 0x1265a28, MAIN + controller)
            m.ww(P + 0x114, 0x1010600)
            m.ww(MAIN + 0xb2c7e0, 17000)
            invoke('crm_gun_entry_seed', P, G, eye, MAIN)
            for tick in range(38):
                contact = 14 <= tick < 23
                pressing = 12 <= tick < 23
                turned = min(11, max(0, tick-11))
                command_yaw, command_pitch = turned*.01, turned*-.005
                m.wf(m.wstate + 0x2c, command_yaw)
                m.wf(m.wstate + 0x28, command_pitch * 1.34)
                m.ww(MAIN + 0xb2c7e0, 17000 + tick)
                raw_yaw = command_yaw + (.52 if contact else 0.)
                raw_pitch = command_pitch - (.3 if contact else 0.)
                # On clearance the native eye can briefly coincide with the pivot.
                source = (0.,1450.,0.) if tick == 24 else (-510.,1510.,-1140.)
                to = (source[0]+1000*math.sin(raw_yaw), source[1]+1000*math.tan(raw_pitch),
                      source[2]+1000*math.cos(raw_yaw))
                for addr, vec in ((eye,source),(target,to),(camera,source),(native,to)):
                    m.w(addr, struct.pack('<3f', *vec))
                invoke('crm_gun_return_view', MAIN, eye, target, camera, native, 0)
                pos = struct.unpack('<3f', u.mem_read(eye,12))
                end = struct.unpack('<3f', u.mem_read(target,12))
                x,y,z = [b-a for a,b in zip(pos,end)]
                actual = math.atan2(x,z), math.atan2(y,math.hypot(x,z))
                assert math.dist(actual,(command_yaw,command_pitch)) < .0005, (tick, actual)
                radius = math.dist(pos, (0,1450,0))
                if contact:
                    assert pos[2] >= -600
                elif tick in (23, 24):
                    assert 650 < radius < 1200, (tick, pos)
                    if tick == 24:
                        assert 0 < radius-last_radius <= 121
                elif tick >= 35:
                    assert abs(radius - 1370) < 1, pos
                last_radius = radius

        scope = P + 0xc000
        scoped = True
        m.wq(MAIN + 0x1131ec8, scope)
        m.wq(m.gun + 0x3f8, P)
        m.w(G + 0x14c, struct.pack('<3f', 0,1450,-1200))
        for actor, story in GUN_CAMPAIGNS:
            m.w(G + 0x503c, bytes([actor]))
            m.ww(G + 0x78, story)
            for controller in (0x332cc0, 0x333df0):
                contact = True
                m.wq(MAIN + 0x1265a28, MAIN + controller)
                m.ww(MAIN + 0xb2c7e0, 18000)
                m.wq(MAIN + 0x124ec50, 0)
                m.w(MAIN + 0x113176c, bytes([10]))
                invoke('crm_remember_aim_entry', MAIN)
                m.wq(MAIN + 0x124ec50, 0x10)
                m.w(eye, struct.pack('<3f', 0,1450,800))
                invoke('crm_rifle_raise_view', MAIN, eye, target)
                assert abs(m.rf(eye+8) - 376.) < .1
                m.w(scope + 0x100, struct.pack('<6f', 0.,1450.,800., 0.,0.,3000.))
                m.wf(scope + 0x130, 1.2)
                invoke('crm_rifle_enter', MAIN, scope)
                m.w(MAIN + 0x113176c, bytes([16]))
                for tick in range(8):
                    m.ww(MAIN + 0xb2c7e0, 18001+tick)
                    if tick == 2:
                        m.wf(P+0xb4, math.pi)  # Turn away without releasing aim.
                    for _ in range(2):
                        invoke('crm_apply_aim_motion', MAIN, scope, 2)
                        expected = min(800.,376. + max(0,tick-1)*120.)
                        assert abs(m.rf(scope+0x108)-expected) < .1, (tick,m.rf(scope+0x108))
                    assert struct.unpack('<3f', u.mem_read(scope+0x10c,12)) == (0.,0.,3000.)
    finally:
        for callback in callbacks:
            u.hook_del(callback)
    print('PASS wall clearance, stick aim, and scope recovery while held in armed campaigns')


def test_ordinary_alignment(m, run):
    u = m.uc
    m.wq(MAIN + 0xb1ae08, G)
    m.wq(MAIN + 0x113b398, P)
    m.wq(MAIN + 0x124ec50, 0x10)
    m.w(G + 0x28, bytes([3]))
    m.ww(G + 0x5028, 1200)
    m.w(G + 0x5090, bytes(16))
    m.ww(P + 0x544, 0)
    m.wf(G + 0xa4, 1.)
    stick = P + 0x7120
    m.w(stick, bytes(24))
    roll_samples = []
    camera = P + 0xc000
    def view(uc, *_):
        roll_samples.append(m.rf(uc.reg_read(UC_ARM64_REG_X0) + 0xbc))
    hook = u.hook_add(UC_HOOK_CODE, view, begin=MAIN + 0x19f60, end=MAIN + 0x19f60)
    angle_diff = lambda a, b: math.remainder(a - b, math.tau)
    try:
        for (actor, story), handler, sign in product(GUN_CAMPAIGNS, (0x31cc60, 0x3270f0, 0x3351a0), (-1, 1)):
            m.w(G + 0x503c, bytes([actor]))
            m.ww(G + 0x78, story)
            m.wq(MAIN + 0x1265a28, MAIN + handler)
            for site, register in ((0x33e0fc, UC_ARM64_REG_X20), (0x33e7bc, UC_ARM64_REG_X21)):
                for phase, mode, stop, active in ((1, 10, 0, True), (2, 10, 0, True),
                                                  (4, 10, 0, False), (1, 17, 0, False),
                                                  (1, 10, 0x40000000, False)):
                    m.w(MAIN + 0x113176c, bytes([mode]))
                    m.ww(G + 0x1a8, stop)
                    m.w(P + 0x114, bytes([0, 6, phase, 1]))
                    body, twist = sign * 3.12, sign * .72
                    m.wf(P + 0xb4, body)
                    m.wf(P + 0x524, twist)
                    m.wf(P + 0xb0, .21)
                    m.wf(P + 0xb8, -.13)
                    for _ in range(9 if active else 1):
                        last = m.rf(P + 0xb4)
                        run(site, [(UC_ARM64_REG_X19, P), (register, stick)])
                        assert abs(angle_diff(m.rf(P + 0xb4), last)) < .07001
                        assert abs(angle_diff(m.rf(P + 0xb4) + m.rf(P + 0x524), body + twist)) < 2.e-6
                    assert abs(m.rf(P + 0x524) - (sign * math.radians(12) if active else twist)) < 1.e-6
                    assert abs(m.rf(P + 0xb0) - .21) < 1.e-6 and abs(m.rf(P + 0xb8) + .13) < 1.e-6
        m.ww(G + 0x1a8, 0)
        m.w(MAIN + 0x113176c, bytes([10]))
        m.w(P + 0x114, bytes([0, 6, 1, 1]))
        for handler, roll, expected in ((0x31cc60, .6, math.radians(3)), (0x3351a0, -.4, -math.radians(3)),
                                        (0x3270f0, .02, .02), (0x31b9f0, .6, .6), (0x332cc0, -.4, -.4)):
            m.wq(MAIN + 0x1265a28, MAIN + handler)
            m.w(camera, bytes(0xf8))
            ray = struct.pack('<6f', 200, 1400, 35, 200, 1400, 1035)
            m.w(camera + 0xa4, ray + struct.pack('<2f', roll, 45))
            roll_samples.clear()
            for i, arg in enumerate((camera, camera, 0xf8, MAIN + 0xfe24)):
                u.reg_write(UC_ARM64_REG_X0 + i, arg)
            u.reg_write(UC_ARM64_REG_X30, STOP)
            u.emu_start(MAIN + MODDELTA + m.sym['crm_display_hook'], STOP, count=16000)
            assert u.reg_read(UC_ARM64_REG_PC) == STOP
            if roll != expected or roll_samples:
                assert len(roll_samples) == 1 and abs(roll_samples[0] - expected) < 1.e-6, (roll, roll_samples)
                right_x, right_y = struct.unpack('<2f', u.mem_read(camera, 8))
                assert abs(math.atan2(abs(right_y), abs(right_x)) - abs(expected)) < 1.e-5
            assert bytes(u.mem_read(camera + 0xa4, 24)) == ray
            assert abs(m.rf(camera + 0xbc) - roll) < 1.e-6
    finally:
        u.hook_del(hook)
    print('PASS ordinary aim limits body twist and display roll while retaining the shot axis and native special cameras')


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

def main():
    m = M(Path(sys.argv[1]), Path(sys.argv[2]))
    u = m.uc
    m.w(G + 0x28, bytes([3]))
    m.ww(G + 0x5028, 1200)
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
    m.ww(sdk + 0x4da26c, 0xd61f0220)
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
    pad_id, pad_style = 32, 2  # Handheld starts on Npad 32; docked Pro uses Npad 0.
    stick = P + 0x500
    stick_data = (13, 0, 0x1111, 0x2222, 0x3333, 0)
    m.w(stick, struct.pack('<ii4I', *stick_data))
    m.wq(MAIN + 0xb25dc0, stick)

    gravity = (0., 0., 0.)
    at_rest = False
    rest_queries = []
    sample_batch = None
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
        elif address == MAIN + 0x2b5a68:
            result = 0
        elif address == sdk + 0x4dabc0:
            requested_id, = struct.unpack('<I', uc.mem_read(x1, 4))
            m.ww(x0, pad_style if requested_id == pad_id else 0)
            result = 0
        elif address == sdk + 0x4db110:
            assert uc.reg_read(UC_ARM64_REG_X3) == pad_id
            assert uc.reg_read(UC_ARM64_REG_X4) == pad_style
            m.ww(x0, 23)
            m.ww(x1, 1)
            result = 0
        elif address == sdk + 0x4db230:
            assert int.from_bytes(u.mem_read(x1, 4), 'little') == 23
            m.w(x0, bytes([at_rest]))
            rest_queries.append(sequence)
            result = 0
        elif address == sdk + 0x4da260:
            x2 = uc.reg_read(UC_ARM64_REG_X2)
            x3 = uc.reg_read(UC_ARM64_REG_X3)
            assert int.from_bytes(u.mem_read(x3, 4), 'little') == 23
            if sample_batch is None:
                items = [(0, sequence, gravity, (pitch_rate, yaw_rate, -.5 * yaw_rate), attributes)]
            else:
                items = list(sample_batch)[:x2]
            m.ww(x0, len(items))
            for idx, (interval_ns, seq, grav, rates, attr) in enumerate(items):
                dst = x1 + idx * 0x60
                m.w(dst, bytes(0x60))
                m.wq(dst, interval_ns)
                m.wq(dst + 8, seq)
                m.w(dst + 0x10, struct.pack('<3f', *grav))
                m.w(dst + 0x1c, struct.pack('<3f', *rates))
                m.ww(dst + 0x58, attr)
            result = 0
        elif address == sdk + 0x4db220:
            m.wq(x0 + 8, sequence)
            m.w(x0 + 0x10, struct.pack('<3f', *gravity))
            m.wf(x0 + 0x1c, pitch_rate)
            m.wf(x0 + 0x20, yaw_rate)
            m.wf(x0 + 0x24, -.5 * yaw_rate)  # Distinct Z axis on the Pro Controller.
            m.ww(x0 + 0x58, attributes)
            result = 0
        else:
            result = 0
        uc.reg_write(UC_ARM64_REG_X0, result)
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_X30))

    for address in (MAIN + 0x25f680, MAIN + 0x2b5a68, MAIN + 0x14f30, MAIN + 0x17f40,
                    *(sdk + x for x in
                   (0x4dabc0, 0x4da260, 0x4db110, 0x4db120, 0x4db130, 0x4db220, 0x4db230))):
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
    physical = stick_data[:2]
    campaigns = GUN_CAMPAIGNS
    pad_settings = P + 0x7000
    gun_vtable = P + 0x7900
    m.wq(MAIN + 0xb25d88, MAIN + 0x113b398)
    m.wq(MAIN + 0xb25da0, MAIN + 0xb1ae10)
    m.wq(MAIN + 0xb1ae10, pad_settings)
    m.wq(m.gun, gun_vtable)
    m.wq(gun_vtable + 0xa8, MAIN + 0x2d5f40)
    m.wq(MAIN + 0xb25da8, MAIN + 0x124ec38)
    m.wq(MAIN + 0xb25e30, camera)
    u.reg_write(UC_ARM64_REG_X0, camera)
    u.reg_write(UC_ARM64_REG_X30, STOP)
    u.emu_start(MAIN + 0x145b0, STOP, count=8000)
    assert u.reg_read(UC_ARM64_REG_PC) == STOP
    assert bytes(u.mem_read(camera + 0x7b0, 8)) == struct.pack('<Q', scope)
    m.wf(scope + 0x124, -1.)
    m.wf(scope + 0x130, 1.)

    def check_manual(expected):
        for site in (0x50eda8, 0x586bb8, 0x5b2398):
            run(site)
            assert u.reg_read(UC_ARM64_REG_W0) == expected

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
        return m.rf(P + 0xb4) + m.rf(P + 0x524), m.rf(pitch_control + 4)

    # Run the original analog code through both final stores, comparing the
    # same real stick with and without a fresh sensor sample.
    for actor, story in campaigns:
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x78, story)
        m.ww(P + 0x114, 0x1010600)
        m.ww(P + 0x544, 0x10)
        m.w(scope + 0x178, bytes(1))
        for site in (standing, moving, scoped):
            mode = 0x10 if site == scoped else 10
            pitch_control = MAIN + (0x12661c4 if site == standing else 0x1265a08)
            m.wq(MAIN + 0xb27d00, MAIN + 0x1265a08)
            m.wq(MAIN + 0xb27d78, MAIN + 0x12661c4)
            for pad_id, pad_style in ((32, 2), (0, 1)):
                for inverted in (False, True):
                    for level in range(1, 11):
                        changes = []
                        for sign in (0, -1, 1):
                            pitch_rate = yaw_rate = sign * .125
                            m.ww(settings, 1 | level << 8)
                            frame(mode)
                            frame(mode)
                            if site == scoped:
                                actual = native_scope(level % 2, inverted)
                            else:
                                actual = native_ordinary(site, inverted)
                            changes.append(actual)
                            assert struct.unpack('<ii4I', u.mem_read(stick, 24)) == stick_data
                        baseline, left, right = changes
                        for axis in (0, 1):
                            delta = right[axis] - baseline[axis]
                            assert abs(delta) > .0001 and abs(left[axis] - baseline[axis] + delta) < 1.e-5, (site, changes)
                        dz = 0.5 / 360.
                        gain = (math.pi * 2 / 30) * level / 5
                        expected = gain * ((.125 if pad_style == 2 else -.0625) - (dz if pad_style == 2 else -dz))
                        assert abs(right[0] - baseline[0] - expected) < 1.e-5
                        vertical = (right[1]-baseline[1]) * (-1 if inverted else 1)
                        # Compare in optical radians: the native ordinary arm control
                        # ranges from -1 to +1 and the scope stores negative pitch.
                        optical = -vertical if site == scoped else vertical * (math.pi/2) / 1.34
                        assert abs(optical - gain * (.125 - dz)) < 1.e-5, (site, optical, gain)

    # Feed both native scope lenses the same motion at three zoom levels.
    # Compare displacement near the reticle in units of screen half-height.
    m.w(stick, bytes(24))
    m.ww(settings, 1 | 5 << 8)
    pad_id, pad_style = 32, 2
    for lens in (0, 1):
        m.w(scope + 0x159, bytes([lens]))
        for zoom in (0., .5, 1.):
            m.wf(scope + 0xc8, 45.)
            m.wf(scope + 0x13c, zoom)
            u.reg_write(UC_ARM64_REG_X19, scope)
            u.reg_write(UC_ARM64_REG_X20, scope + 0x13c)
            u.reg_write(UC_ARM64_REG_S0, struct.unpack('<I', struct.pack('<f', zoom))[0])
            u.emu_start(MAIN + 0x15568, MAIN + 0x155d0, count=100)
            assert u.reg_read(UC_ARM64_REG_PC) == MAIN + 0x155d0
            fov = m.rf(scope + 0xc8)
            assert fov == 45. + zoom * (-42. if lens else -36.)
            deltas = []
            for sign in (0, 1, -1):
                pitch_rate = yaw_rate = sign * .125
                frame(16); frame(16)
                deltas.append(native_scope(0, False))
            tangent = math.tan(math.radians(fov) / 2)
            speed = (.125 - 0.5 / 360.) * (2 * math.pi / 30) / math.tan(math.pi / 8)
            for i, sign in ((1, 1), (2, -1)):
                for axis, orientation in ((0, 1), (1, -1)):
                    delta = (deltas[i][axis] - deltas[0][axis]) / tangent
                    assert abs(delta - speed * sign * orientation) < 1.e-5, (lens, fov, axis, delta)
    m.wf(scope + 0xc8, 45.)
    m.w(stick, struct.pack('<ii4I', *stick_data))
    print('PASS both rifle lenses retain horizontal and vertical screen speed across zoom')

    # Use the installed poll and native pitch consumer. Gravity changes with
    # an actual tilt, whereas an offset on a controller at rest adds only rate.
    m.w(G + 0x503c, bytes([0]))
    m.ww(G + 0x78, 0)
    m.ww(G + 0x5028, 1200)
    m.ww(P + 0x114, 0x01010600)
    m.ww(pad_settings, 0)
    def pitch_samples(raw_rate, true_rate, rest, frames, *, fps=30, start=0., vibration=False):
        nonlocal gravity, pitch_rate, yaw_rate, at_rest
        pitch_rate, yaw_rate, at_rest = raw_rate, 0., rest
        m.wf(G + 0xa4, 30./fps)
        out = []
        for tick in range(frames):
            t = (tick+1)/fps
            angle = start + true_rate*t*2.*math.pi
            if vibration:
                angle += .004*math.sin(2.*math.pi*3.*t) + .002*math.sin(2.*math.pi*7.*t)
            gravity = (0., math.sin(angle), math.cos(angle))
            frame(10)
            for register, value in ((UC_ARM64_REG_X0,MAIN), (UC_ARM64_REG_X1,P),
                                    (UC_ARM64_REG_X2,1), (UC_ARM64_REG_X30,STOP)):
                u.reg_write(register, value)
            u.emu_start(MAIN + MODDELTA + m.sym['crm_apply_aim_motion'], STOP, count=8000)
            delta = m.rf(MAIN + MODDELTA + m.sym['crm_weapon_pitch_delta'] + 4)
            out.append(math.degrees(delta/(1.34*.6366197724)))
        return out
    for slot, handler in ((2, 0x31cc60), (11, 0x3270f0), (12, 0x3270f0)):
        m.w(G + 0x5034, bytes([slot]))
        m.wq(MAIN + 0x1265a28, MAIN + handler)
        dz = 0.5 / 360.
        for sign in (-1,1):
            m.ww(settings, 0)
            frame(10)
            m.ww(settings, 1 | 5 << 8)
            rest_queries.clear()
            assert not any(pitch_samples(0., 0., True, 45)) and not rest_queries
            # Smooth micro-pitch (2 deg/s) responds immediately without a 260 ms stall.
            fine = pitch_samples(sign * 2. / 360., sign * 2. / 360., False, 10)
            assert sign * fine[1] > 0.03 and sign * sum(fine[-5:]) > 0.20, (slot, sign, fine)
            m.ww(settings, 0)
            frame(10)
            m.ww(settings, 1 | 5 << 8)
            rest_queries.clear()
            # A steady stationary pitch offset is learned after 0.75 s even if at_rest is false,
            # and stays silenced afterwards.
            live = pitch_samples(sign*.012, 0., False, 90)
            assert rest_queries and not any(live[-45:]), (slot, sign, live[-45:])
            biased = pitch_samples(sign*.012, 0., True, 60)
            assert not any(biased)
            for speed in (-.06, .06):
                fast = pitch_samples(speed, speed, False, 30)
                assert abs(sum(fast[-20:]) - math.copysign((abs(speed) - dz)*360.*20/30, speed)) < .02
            assert not any(pitch_samples(0., 0., True, 10)[1:])
            rest_queries.clear()
            for direction in (-1, 1):
                rest_queries.clear()
                slight = direction*1.5/360.
                tracked = pitch_samples(sign*.012 + slight, slight, False, 60)
                assert abs(sum(tracked[-30:]) - direction * 1.0) < .05 and not rest_queries, (slot, sign, direction, sum(tracked[-30:]))
            for direction in (-1, 1):
                # The raw HID rate can be exactly zero during a physical tilt.
                micro = pitch_samples(0., direction*.7/360., True, 100)
                assert direction*sum(micro[-30:]) > .4, (slot, sign, direction)
                assert abs(sum(pitch_samples(0., 0., True, 30)[1:])) < .001
            m.ww(settings, 0)
            frame(10)
            m.ww(settings, 1 | 5 << 8)
            rest_queries.clear()
            small = sign*.7/360.
            micro = pitch_samples(0., small, True, 150)
            # Cross multiple .75 s zero-point windows without dropping a
            # frame of a sustained true tilt whose raw HID rate is absent.
            assert all(sign*x > .01 for x in micro[-90:]) and not rest_queries
            assert abs(sum(micro[-90:]) - sign*2.1) < .03
            tracked = pitch_samples(sign*.012, sign*.012, True, 100)
            assert sign*sum(tracked[-30:]) > 3.5 and not rest_queries
        # Constant angular velocity is zero while small opposing accelerometer
        # excursions from a vibrating surface must not move the view.
        for fps in (30, 60):
            m.ww(settings, 0)
            frame(10)
            m.ww(settings, 1 | 5 << 8)
            noise = pitch_samples(0., 0., True, 5*fps, fps=fps, vibration=True)
            assert not any(noise), (slot, fps, max(map(abs, noise)))
            micro = pitch_samples(0., .7/360., True, 3*fps, fps=fps)
            assert abs(sum(micro[-fps:]) - .7) < .02
            # Do not insert a step back to the starting orientation when the
            # motion ends. A previous good tilt must not unmask lasting jitter.
            noise = pitch_samples(0., 0., True, 3*fps, fps=fps,
                                  start=math.radians(2.1), vibration=True)
            assert sum(map(abs, noise)) < .15 and not any(noise[fps:]), (slot, fps, sum(map(abs, noise)))
    m.wf(G + 0xa4, 1.)
    m.ww(settings, 0)
    frame(10)
    print('PASS pistol, TMP and Chicago stationary offsets, immediate micro-pitch, hardware-filtered slow tilt, false rest flags and re-pair')

    # Verify the ported 200 Hz FIFO batching, 10 ms 2-tap filter, 0.50 deg/s soft
    # deadzone, cumulative-angle 10 ms lookback resampler, PLL crystal tracking,
    # draw-phase warming, and discontinuity/NaN resets.
    mrs_cntpct, mrs_cntfrq = [], []
    mod_code = bytes(u.mem_read(MAIN + MODDELTA, 0x30000))
    for off in range(0, len(mod_code), 4):
        word, = struct.unpack_from('<I', mod_code, off)
        if (word & 0xffffffe0) == 0xd53be020:
            mrs_cntpct.append((MAIN + MODDELTA + off, word & 31))
        elif (word & 0xffffffe0) == 0xd53be000:
            mrs_cntfrq.append((MAIN + MODDELTA + off, word & 31))
    assert mrs_cntpct and mrs_cntfrq, 'expected cntpct_el0 and cntfrq_el0 reads in gyro.c'
    sim_ticks = 19200000 * 10
    sim_freq = 19200000
    reg_x = (UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2, UC_ARM64_REG_X3,
             UC_ARM64_REG_X4, UC_ARM64_REG_X5, UC_ARM64_REG_X6, UC_ARM64_REG_X7,
             UC_ARM64_REG_X8, UC_ARM64_REG_X9, UC_ARM64_REG_X10, UC_ARM64_REG_X11,
             UC_ARM64_REG_X12, UC_ARM64_REG_X13, UC_ARM64_REG_X14, UC_ARM64_REG_X15,
             UC_ARM64_REG_X16, UC_ARM64_REG_X17, UC_ARM64_REG_X18, UC_ARM64_REG_X19,
             UC_ARM64_REG_X20, UC_ARM64_REG_X21, UC_ARM64_REG_X22, UC_ARM64_REG_X23,
             UC_ARM64_REG_X24, UC_ARM64_REG_X25, UC_ARM64_REG_X26, UC_ARM64_REG_X27,
             UC_ARM64_REG_X28, UC_ARM64_REG_X29, UC_ARM64_REG_X30)
    timer_hooks = []
    def make_mrs_hook(rt, is_freq):
        def _hook(uc, address, size, _):
            uc.reg_write(reg_x[rt], sim_freq if is_freq else sim_ticks)
            uc.reg_write(UC_ARM64_REG_PC, address + 4)
        return _hook
    for addr, rt in mrs_cntpct:
        timer_hooks.append(u.hook_add(UC_HOOK_CODE, make_mrs_hook(rt, False), begin=addr, end=addr))
    for addr, rt in mrs_cntfrq:
        timer_hooks.append(u.hook_add(UC_HOOK_CODE, make_mrs_hook(rt, True), begin=addr, end=addr))
    try:
        m.ww(settings, 0)
        frame(10)
        m.ww(settings, 1 | 5 << 8)
        pad_id, pad_style = 32, 2
        m.wf(G + 0xa4, 0.5)  # 60 fps
        m.w(G + 0x5034, bytes([2]))
        m.wq(MAIN + 0x1265a28, MAIN + 0x31cc60)
        m.ww(P + 0x114, 0x01010600)
        pitch_control = MAIN + 0x1265a08
        m.w(stick, bytes(24))

        # 1) 60 fps vs 200 Hz (alternating 3, 4, 3 samples/frame = 15/20/15 ms raw).
        # Verify resampler eliminates the 33% beat judder while conserving total angle.
        hw_seq = 1000
        ring_hist = []
        yaw_tps = 30.0 / 360.0   # 30 deg/s
        pitch_tps = 18.0 / 360.0 # 18 deg/s
        emitted_yaw = []
        emitted_pitch = []
        for fi in range(60):
            n_new = 4 if (fi % 3 == 1) else 3
            for _ in range(n_new):
                hw_seq += 1
                ring_hist.insert(0, (5_000_000, hw_seq, (0., 1., 0.), (pitch_tps, yaw_tps, 0.), 1))
            ring_hist = ring_hist[:16]
            sample_batch = ring_hist
            sim_ticks += 320_000  # Exact 16.6667 ms at 19.2 MHz
            frame(10, advance=False)
            dy, dp = native_ordinary(moving, False)
            emitted_yaw.append(math.degrees(dy))
            emitted_pitch.append(math.degrees(dp / (1.34 * 0.6366197724)))
        steady_y = emitted_yaw[10:]
        steady_p = emitted_pitch[10:]
        want_y = (30.0 - 0.5) / 60.0
        want_p = (18.0 - 0.5) / 60.0
        max_judder_y = (max(steady_y) - min(steady_y)) / want_y
        max_judder_p = (max(steady_p) - min(steady_p)) / want_p
        assert max_judder_y < 0.02 and max_judder_p < 0.02, (max_judder_y, max_judder_p, steady_y[:6])
        assert abs(sum(steady_y) / len(steady_y) - want_y) < 0.005
        assert abs(sum(steady_p) / len(steady_p) - want_p) < 0.005

        # 2) Long-session 0.8% crystal drift (180 frames = 3 s) stays smooth without resets.
        drift_y = []
        for fi in range(180):
            n_new = 4 if (fi % 3 == 1) else 3
            for _ in range(n_new):
                hw_seq += 1
                ring_hist.insert(0, (5_000_000, hw_seq, (0., 1., 0.), (0., yaw_tps, 0.), 1))
            ring_hist = ring_hist[:16]
            sample_batch = ring_hist
            sim_ticks += int(320_000 * 1.008)  # 0.8% fast CPU clock vs IMU
            frame(10, advance=False)
            dy, _ = native_ordinary(moving, False)
            drift_y.append(math.degrees(dy))
        assert min(drift_y) > want_y * 0.90 and max(drift_y) < want_y * 1.10, (min(drift_y), max(drift_y))

        # 3) 50 Hz alternating tremor (period 20 ms = +A at t, -A at t+10ms) is cancelled by the 10 ms 2-tap null.
        tremor_y = []
        for fi in range(15):
            n_new = 4 if (fi % 3 == 1) else 3
            for _ in range(n_new):
                hw_seq += 1
                # Square wave at 50 Hz: two +5 deg/s samples (0,5ms), two -5 deg/s samples (10,15ms)
                amp = (5.0 / 360.0) if ((hw_seq // 2) % 2 == 0) else (-5.0 / 360.0)
                ring_hist.insert(0, (5_000_000, hw_seq, (0., 1., 0.), (amp, amp, 0.), 1))
            ring_hist = ring_hist[:16]
            sample_batch = ring_hist
            sim_ticks += 320_000
            frame(10, advance=False)
            dy, dp = native_ordinary(moving, False)
            tremor_y.append((abs(dy), abs(dp)))
        assert all(y < 1e-6 and p < 1e-6 for y, p in tremor_y[-6:]), tremor_y[-6:]

        # 4) 0.50 deg/s soft deadzone silences 0.45 deg/s tremor and passes 1.50 deg/s as 1.00 deg/s.
        for rate_dps, expect_dps in ((0.45, 0.0), (1.50, 1.00)):
            outs = []
            for fi in range(12):
                n_new = 4 if (fi % 3 == 1) else 3
                for _ in range(n_new):
                    hw_seq += 1
                    r = rate_dps / 360.0
                    ring_hist.insert(0, (5_000_000, hw_seq, (0., 1., 0.), (r, r, 0.), 1))
                ring_hist = ring_hist[:16]
                sample_batch = ring_hist
                sim_ticks += 320_000
                frame(10, advance=False)
                dy, _ = native_ordinary(moving, False)
                outs.append(math.degrees(dy) * 60.0)
            assert abs(outs[-1] - expect_dps) < 0.03, (rate_dps, outs[-3:])

        # 5) Draw-phase warming fills the 10 ms filter and resampler so Frame 1 of aiming responds immediately.
        m.ww(settings, 0); frame(10, advance=False)
        m.ww(settings, 1 | 5 << 8)
        m.ww(P + 0x114, 0x01000600)  # substate 0 = draw/warming
        ring_hist = []
        for fi in range(4):
            for _ in range(3):
                hw_seq += 1
                ring_hist.insert(0, (5_000_000, hw_seq, (0., 1., 0.), (0., yaw_tps, 0.), 1))
            ring_hist = ring_hist[:16]
            sample_batch = ring_hist
            sim_ticks += 320_000
            frame(10, advance=False)
            assert native_ordinary(moving, False) == (0.0, 0.0)
        m.ww(P + 0x114, 0x01010600)  # Frame 1 of active aim
        for _ in range(3):
            hw_seq += 1
            ring_hist.insert(0, (5_000_000, hw_seq, (0., 1., 0.), (0., yaw_tps, 0.), 1))
        ring_hist = ring_hist[:16]
        sample_batch = ring_hist
        sim_ticks += 320_000
        frame(10, advance=False)
        first_aim_y = math.degrees(native_ordinary(moving, False)[0])
        assert abs(first_aim_y - want_y) < 0.03, first_aim_y

        # 6) NaN sample resets cleanly without poisoning subsequent frames.
        hw_seq += 1
        ring_hist.insert(0, (5_000_000, hw_seq, (0., 1., 0.), (math.nan, yaw_tps, 0.), 1))
        sample_batch = ring_hist[:16]
        sim_ticks += 320_000
        frame(10, advance=False)
        rep = P + 0x7600
        u.reg_write(UC_ARM64_REG_X0, rep); u.reg_write(UC_ARM64_REG_X30, STOP)
        u.emu_start(MAIN + MODDELTA + m.sym['crm_gyro_report'], STOP, count=200)
        rep_vals = struct.unpack('<3f', u.mem_read(rep, 12))
        assert rep_vals[:2] == (0.0, 0.0) and rep_vals[2] == 1.0, rep_vals
        assert native_ordinary(moving, False) == (0.0, 0.0)
        for fi in range(6):
            for _ in range(3):
                hw_seq += 1
                ring_hist.insert(0, (5_000_000, hw_seq, (0., 1., 0.), (0., yaw_tps, 0.), 1))
            sample_batch = ring_hist[:16]
            sim_ticks += 320_000
            frame(10, advance=False)
            recovered_y = math.degrees(native_ordinary(moving, False)[0])
        assert abs(recovered_y - want_y) < 0.03, recovered_y
    finally:
        sample_batch = None
        for h in timer_hooks:
            u.hook_del(h)
        m.wf(G + 0xa4, 1.)
        m.w(stick, struct.pack('<ii4I', *stick_data))
        m.ww(settings, 0)
        frame(10)
    print('PASS 200 Hz FIFO batching, 10 ms 2-tap filter, 0.50 deg/s soft deadzone, cumulative-angle resampler, PLL drift tracking, draw warmup and NaN recovery')

    # Turn the tilted controller in both directions. Measure the same optical
    # angle in the ordinary and scoped routines even with the real stick active.
    gravity = (0., .6, .8)
    pad_id, pad_style = 0, 1
    m.ww(settings, 1 | 5 << 8)
    for site in (standing, moving, scoped):
        pitch_control = MAIN + (0x12661c4 if site == standing else 0x1265a08)
        turns = []
        for sign in (-1, 0, 1):
            pitch_rate, yaw_rate = 0., sign * .25
            mode = 16 if site == scoped else 10
            frame(mode); frame(mode)
            turns.append((native_scope(0, False) if site == scoped else native_ordinary(site, False))[0])
        want = (.25 * (.6 - .5*.8) - 0.5 / 360.) * 2 * math.pi / 30
        assert abs(turns[2]-turns[1]-want) < 1.e-5 and abs(turns[0]-turns[1]+want) < 1.e-5
    gravity = (0., 0., 0.)

    m.w(G + 0x503c, bytes(1))
    m.ww(G + 0x78, 0)
    m.ww(P + 0x544, 0)
    m.ww(settings, 1)
    m.ww(pad_settings, 0)
    pitch_rate = yaw_rate = .25
    for site in (standing, moving, scoped):
        u.ctl_remove_cache(MAIN + site, MAIN + site + 0x400)
    def delta_at(site, owner=P):
        m.wf(P + 0xb4, 0.)
        assert aim_source(site, owner) == physical
        return m.rf(P + 0xb4)
    for pose in (0xb00,0x1000600,0x10600,0x4010600,0x1040600):
        m.ww(P+0x114,pose)
        frame(10)
        check_manual(0)
        assert delta_at(standing) == 0
    m.ww(P+0x114,0x1010600)
    frame(10);frame(10)
    check_manual(1)
    assert delta_at(moving) and delta_at(standing)==0
    frame(10, advance=False)
    check_manual(0)
    assert delta_at(standing)==0
    # Keep the sensor through the same 2 -> 1/4 -> 1/0 -> 1/1
    # transitions as an actual pistol. Neither reloading nor a fresh draw
    # may inherit that permission.
    m.wq(MAIN + 0x1265a28, MAIN + 0x31cc60)
    m.ww(G + 0x5028, 1200)
    m.w(G + 0x5090, bytes(16))
    for actor, story in GUN_CAMPAIGNS:
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x78, story)
        m.ww(P + 0x114, 0x01010600)
        frame(10); frame(10)
        for pose in (0x00020600, 0x01020600, 0x04010600, 0x00010600, 0x01010600):
            m.ww(P + 0x114, pose)
            frame(10)
            check_manual(1)
            assert delta_at(moving) != 0, (actor, story, hex(pose))
        for pose in (0x01040600, 0x01000600, 0x04010600):
            m.ww(P + 0x114, pose)
            frame(10)
            check_manual(0)
    for actor,story,slot,handler,substates in (
            (0,0,12,0x3270f0,(4,0,1)), (2,0x1000,12,0x3270f0,(4,0,1)),
            (0,0,15,0x31cc60,(1,4,0,1)), (0,0,17,0x3452d0,(1,2,3,4,0,1)),
            (0,0,46,0x3212e0,(1,2,3,4,0,1))):
        m.w(G+0x503c,bytes([actor])); m.ww(G+0x78,story)
        m.w(G+0x5034,bytes([slot])); m.wq(MAIN+0x1265a28,MAIN+handler)
        m.ww(P+0x114,0x600)
        frame(10)
        for sub in substates:
            m.w(P+0x114,bytes([0,6,1,sub]))
            frame(10); frame(10)
            assert delta_at(moving)!=0, ('reward gyro',actor,slot,sub)
        for sub in (0,1):
            m.w(P+0x114,bytes([0,6,2,sub]))
            frame(10)
            assert delta_at(moving)!=0, ('reward firing gyro',slot,sub)
    for actor,story,slot,h in ((2,0x1000,48,0x3144a0),(2,0x80000000,48,0x3144a0),(4,0x40000000,28,0x313790)):
        m.w(G+0x503c,bytes([actor]));m.ww(G+0x78,story)
        m.w(G+0x5034,bytes([slot]));m.wq(MAIN+0x1265a28,MAIN+h)
        for sub in (1,2,3,4):
            m.w(P+0x114,bytes([0,6,1,sub]))
            frame(10);frame(10)
            assert delta_at(moving)
        for stop in (0x80000000,0x40000000,0x10000000):
            frame(10);m.ww(G+0x1a8,stop)
            check_manual(0)
            assert delta_at(moving)==0
            m.ww(G+0x1a8,0)
    m.w(G+0x503c,bytes(1));m.ww(G+0x78,0)
    m.wq(MAIN+0x1265a28,MAIN+0x31cc60)
    m.ww(P+0x114,0x1010600)
    for enabled,attr,transition in ((1,1,1),(1,0,0),(0,1,0)):
        m.ww(settings,enabled);attributes=attr
        m.ww(P+0x544,16);m.w(scope+0x178,bytes([transition]))
        frame(16);frame(16)
        assert delta_at(scoped,scope)==0
    attributes=1
    m.ww(settings,0)
    m.ww(P+0x544,0)
    u.ctl_remove_cache(MAIN+standing,MAIN+0x33e91c)
    u.ctl_remove_cache(MAIN+moving,MAIN+0x33e3dc)
    u.ctl_remove_cache(MAIN+scoped,MAIN+0x15818)
    print('PASS native angular motion, symmetric signs, ten levels, both stick layouts, both read paths, eight armed roles and sensor/phase guards')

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
    for (actor, story), slot, handler in product(GUN_CAMPAIGNS, (0, 3, 7, 255), (0x31cc60, 0x3270f0)):
        m.w(G + 0x5034, bytes([slot]))
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x78, story)
        m.wq(MAIN + 0x1265a28, MAIN + handler)
        u.reg_write(UC_ARM64_REG_X8, G)
        u.reg_write(UC_ARM64_REG_X9, 3)  # HUNK's actor byte used to alias Red9's slot.
        u.reg_write(UC_ARM64_REG_X0, P)
        u.reg_write(UC_ARM64_REG_X1, P + 0x4000)
        u.reg_write(UC_ARM64_REG_X30, STOP)
        calibrated = actor == 0 and slot == 3 and handler == 0x31cc60
        destination = grip_transform if calibrated else STOP
        u.emu_start(MAIN + 0x55a244, destination, count=200)
        assert u.reg_read(UC_ARM64_REG_PC) == destination, (actor, story, slot, handler)
        if calibrated:
            assert u.reg_read(UC_ARM64_REG_X0) == P
            assert u.reg_read(UC_ARM64_REG_X1) == P + 0x4000
            ray_z = struct.unpack('<f', u.reg_read(UC_ARM64_REG_S3).to_bytes(4, 'little'))[0]
            assert math.isclose(ray_z, 49979.8, abs_tol=.01)
        else:
            assert u.reg_read(UC_ARM64_REG_X0) == 0
    m.wq(MAIN + 0x1265a28, MAIN + 0x31cc60)
    m.w(G + 0x503c, bytes(1))
    m.ww(G + 0x78, 0)
    print('PASS measured Red9 FCV only for its original rig and controller. HUNK and other rigs use their own transforms')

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

    def native_handler(slot):
        if slot == 17:
            return 0x3452d0
        if slot in (11, 12, 27, 29, 39):
            return 0x3270f0
        return 0x3351a0 if slot == 7 else 0x31cc60

    def capture_laser(slot, pitch):
        nonlocal ray
        ray = (struct.pack('<3f', 10, 20, 30),
               struct.pack('<3f', 50010, 20 + pitch, 30))
        m.w(G + 0x5034, bytes([slot]))
        m.wq(MAIN + 0x1265a28, MAIN + native_handler(slot))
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
    for slot in (1, 2, 3, 4, 5, 6, 15):
        for pitch in (-20000, 20000):
            capture_laser(slot, pitch)
            assert fire(0x31dfe4, slot) == ray

    for actor, story in GUN_CAMPAIGNS:
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x78, story)
        for pitch in (20000, -20000):
            capture_laser(4, pitch)
            assert fire(0x31dfe4, 4) == ray
        m.ww(G + 0x1a8, 0x80000000)
        assert fire(0x31dfe4, 4) == native_ray
        m.ww(G + 0x1a8, 0)
        m.ww(G + 0x78, story ^ 0x80001000)
        assert fire(0x31dfe4, 4) == native_ray
    m.w(G + 0x503c, b'\x00')
    m.ww(G + 0x78, 0)
    print('PASS current gun beam at both pitches for eight armed characters/campaigns, reject stale chapter and key stop')

    for slot, enabled, phase, age, expected in (
        (3, 1, 2, 1, True), (17, 1, 2, 1, True), (11, 1, 2, 1, False),
        (3, 0, 2, 1, False), (3, 1, 4, 1, False), (3, 1, 2, 8, False),
    ):
        m.ww(P + 0x114, 0x01010600)
        capture_laser(slot, 20000)
        m.ww(settings, enabled)
        m.ww(P + 0x114, 0x01000600 | phase << 16)
        m.ww(MAIN + 0xb2c7e0, 10 + age)
        m.w(m.gun + 0x404, bytes([0x80]))
        run(0x2b4f64, [(UC_ARM64_REG_X19, m.gun)])
        assert bytes(u.mem_read(m.gun + 0x404, 1)) == bytes([0x80 | expected])
    m.ww(settings, 0)
    m.ww(P + 0x114, 0x01010600)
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
    print('PASS pistols and magnums match laser at both pitches, including native fallback')

    # Wep11 and Wep17 have independent shooting code and different native
    # stack layouts. Both keep the two random offsets on the actual shot.
    pose, tmp_muzzle = P + 0x660, P + 0x690
    tmp_dir = tmp_muzzle + 12
    m.w(pose, struct.pack('<12f', -1, 0, 0, 0, 0, 1, 0, 0, 0, 0, -1, 0))
    m.w(tmp_muzzle, struct.pack('<3f', 10, 20, 30))
    shots_to_check = [(s, a) for s in (11, 12, 27, 29, 39) for a in (0x3282c4, 0x3283f8)]
    shots_to_check.append((17, 0x346f3c))
    for (actor, story), (machine, site) in product(GUN_CAMPAIGNS, shots_to_check):
        if machine == 17:
            m.w(tmp_dir + 16, struct.pack('<3f', 10, 20, 30))
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x78, story)
        for pitch in (-20000, 20000):
            for spread in ((0., 0.), (140., -230.)):
                capture_laser(machine, pitch)
                for epoch, slot, expected in ((11, machine, True), (12, machine, False),
                                              (11, 11 if machine == 17 else 17, False)):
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
    m.w(G + 0x503c, bytes(1))
    m.ww(G + 0x78, 0)
    print('PASS real TMP and Matilda origins follow the laser at both pitches, preserving native random spread')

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

    # A quick manual takeover leaves part of the draw seed in the ready
    # mixer. Its subtraction must match on the very first firing sample.
    aim = MAIN + 0xb2cd20
    layer = MAIN + 0xb2cf60
    old_mixer = bytes(u.mem_read(MAIN + 0xb27dc0, 8))
    def float_bits(value):
        return int.from_bytes(struct.pack('<f', value), 'little')
    m.wq(MAIN + 0xb27dc0, P + 0x6000)
    m.ww(layer, 413)
    m.ww(layer + 8, 0)
    m.wq(aim, P)
    m.ww(aim + 0x1c, 413)
    m.ww(aim + 0x18, 4)
    m.wf(aim + 0x3c, -.9)
    sp = u.reg_read(UC_ARM64_REG_SP)
    def layer_weight(caller, phase, slot, actor=0, story=0):
        m.wq(MAIN + 0x1265a28, MAIN + native_handler(slot))
        m.w(G + 0x5034, bytes([slot]))
        m.w(G + 0x503c, bytes([actor]))
        m.ww(G + 0x78, story)
        m.ww(P + 0x114, 0x600 | (phase << 16))
        u.reg_write(UC_ARM64_REG_X0, P + 0x6000)
        u.reg_write(UC_ARM64_REG_X30, MAIN + caller)
        u.reg_write(UC_ARM64_REG_S0, float_bits(-.25))
        u.emu_start(MAIN + 0x319020, MAIN + 0x319024, count=1000)
        assert u.reg_read(UC_ARM64_REG_PC) == MAIN + 0x319024
        u.reg_write(UC_ARM64_REG_SP, sp)
        return u.reg_read(UC_ARM64_REG_S0)
    ready = layer_weight(0x31d938, 0x101, 3)
    assert ready != float_bits(-.25)
    for slot, sites in ((1, (0x31de60, 0x31de94)), (2, (0x31de60, 0x31de94)),
                        (3, (0x31de60, 0x31de94)), (4, (0x31de60, 0x31de94)),
                        (0x11, (0x346e54, 0x346e88))):
        for site in sites:
            assert layer_weight(site, 2, slot) == ready
    m.w(G + 0x28, bytes([3]))
    m.ww(G + 0x1a8, 0)
    for story, slot in ((0x1000, 4), (0x80000000, 1)):
        for site in (0x31de60, 0x31de94):
            assert layer_weight(site, 2, slot, 2, story) == ready
        m.ww(G + 0x1a8, 0x40000000)
        assert layer_weight(0x31de60, 2, slot, 2, story) == float_bits(-.25)
        m.ww(G + 0x1a8, 0)
    for actor, slot, site in ((2, 4, 0x31de60), (0, 0xb, 0x32822c), (0, 3, 0x31d3fc)):
        assert layer_weight(site, 2, slot, actor) == float_bits(-.25)
    m.ww(layer + 8, float_bits(8.))
    assert layer_weight(0x31de60, 2, 3) == float_bits(-.25)
    m.ww(layer, 0)
    m.w(MAIN + 0xb27dc0, old_mixer)
    print('PASS Leon pistols and Ada Blacktail/Punisher inherit ready elevation on both first-fire samples')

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
        for age in (0., 5., 10.):
            m.wf(P + 0x2fc, age)
            run(site, [(UC_ARM64_REG_X19, P), (UC_ARM64_REG_S0, 0xbf400000)])
            assert knife_weight[-1] == -.75
    m.wq(MAIN + 0xb2cfc0, 0)
    m.wf(P + 0x2fc, 0.0)
    run(0x3200d8, [(UC_ARM64_REG_X19, P), (UC_ARM64_REG_S0, 0x3f400000)])
    assert knife_weight[-1] == .75
    print('PASS knife draw uses the chosen blade elevation from the first animation frame')
    test_lookat(m, run)
    test_action_camera(m, run)
    test_draw_handoff(m, run)
    test_muzzle_attachment(m, run)
    test_ordinary_pitch_stores(m, run)
    test_pause_orbit(m)
    test_weapon_gait(m)
    test_ordinary_alignment(m, run)
    test_wall_aim(m)
    test_rifle_reload_view(m)
    print('PASS independent gyro SDK, aim/clamp, native forwarding, knife and off')


if __name__ == '__main__':
    main()
