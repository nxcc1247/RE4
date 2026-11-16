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
            m.wf(x0 + 0x1c, 0.5)
            m.wf(x0 + 0x20, 0.25)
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
    for _ in range(3):
        frame(0x0a)
        assert aim_source(standing) == physical
    m.ww(P + 0x114, 0x01010600)
    frame(0x0a)
    assert aim_source(standing) == physical
    frame(0x0a)
    assert aim_source(standing) == combined
    assert aim_source(standing) == physical
    run(0x5b2398)
    assert u.reg_read(UC_ARM64_REG_W0) == 1
    frame(0x0a, advance=False)
    assert aim_source(standing) == physical
    run(0x5b2398)
    assert u.reg_read(UC_ARM64_REG_W0) == 0
    frame(0x0a)
    assert aim_source(moving) == combined
    assert aim_source(standing) == physical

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
    print('PASS independent gyro SDK, aim/clamp, native forwarding, knife and off')


if __name__ == '__main__':
    main()
