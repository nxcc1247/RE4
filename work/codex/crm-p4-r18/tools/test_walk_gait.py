"""Check the installed walking root call and bilateral ankle targets in ARM64."""
import struct
import sys
from pathlib import Path

from test_c6_special import G, M, MAIN, MODDELTA, P, STOP
from unicorn import arm64_const as arm


def main(package, module):
    m = M(package, module)
    u = m.uc

    def call(name, args, floats=()):
        for i, arg in enumerate(args):
            u.reg_write(getattr(arm, f'UC_ARM64_REG_X{i}'), arg)
        for i, arg in enumerate(floats):
            bits, = struct.unpack('<I', struct.pack('<f', arg))
            u.reg_write(getattr(arm, f'UC_ARM64_REG_S{i}'), bits)
        u.reg_write(arm.UC_ARM64_REG_LR, STOP)
        u.emu_start(MAIN + MODDELTA + m.sym[name], STOP, count=5000)
        assert u.reg_read(arm.UC_ARM64_REG_PC) == STOP

    def v3(address):
        return struct.unpack('<3f', u.mem_read(address, 12))

    m.ww(G + 0x28, 3)
    m.wf(G + 0xa4, 1.)
    m.w(G + 0xa8, struct.pack('<12f', -1,0,0,0, 0,1,0,0, 0,0,-1,0))
    m.wq(MAIN + 0xb2c7a0, MAIN + 0x4000000)
    m.wq(MAIN + 0x124ec50, 0)
    m.w(MAIN + 0xb2c7b0, struct.pack('<2i', 4096, 0))
    m.ww(P + 0x114, 0x100)
    call('crm_strafe_input', (MAIN, P, G))
    for actor, state, buttons, owned in (
            (P, 0x100, 0, True), (P, 0x200, 0, True), (P, 0x300, 0, False),
            (P, 0x600, 0x10, False), (P, 0x100, 0x40, False),
            (P + 0x8000, 0x100, 0, False)):
        m.ww(actor + 0x114, state)
        m.wq(MAIN + 0x124ec50, buttons)
        pos, delta = actor + 0xa4, P + 0x19000
        m.w(pos, struct.pack('<3f', 400., -22., 317.))
        m.w(delta, struct.pack('<3f', 12., 7., -6.))
        for reg, val in ((0,pos), (1,delta), (2,pos), (19,actor)):
            u.reg_write(getattr(arm, f'UC_ARM64_REG_X{reg}'), val)
        u.emu_start(MAIN + 0x2b7dac, MAIN + 0x2b7db0, count=1000)
        assert u.reg_read(arm.UC_ARM64_REG_PC) == MAIN + 0x2b7db0
        assert v3(pos) == ((400., -15., 317.) if owned else (412., -15., 311.))

    # Entry 20 and 24 are whole-model position targets before the game's IK.
    # Re-decode them each tick as cModel::MotionMove does.
    bones = P + 0x1000
    stride = 0x1f0
    m.w(P + 9, bytes([32]))
    m.w(P + 0x11a, bytes([26]))
    m.wq(P + 0x108, bones)
    for i in range(26):
        part = bones + i * stride
        # Native getPart uses stride alone on a contiguous skeleton.
        m.wq(part + 0x108, 0)
        if i >= 17:
            parent = 0 if i == 17 else 17 if i == 22 else i - 1
            m.wq(part + 0x78, bones + parent * stride)
    ankle0, ankle1 = (bones + i * stride for i in (20, 24))
    untouched = [bones + i*stride for i in range(26) if i not in (20, 24)]
    originals = [bytes(u.mem_read(p, stride)) for p in untouched]
    m.ww(P + 0x114, 0x100)
    last_side = None
    results = []
    for frame, side in enumerate([1.] * 45 + [-1.] * 45, 1):
        m.ww(MAIN + 0xb2c7e0, frame)
        m.w(ankle0 + 0xa4, struct.pack('<3f', -175., 103., -380.))
        m.w(ankle1 + 0xa4, struct.pack('<3f', 125., 168., 420.))
        call('crm_walk_gait', (P, MAIN, 1, 0), (side, 0.))
        x0, y0, z0 = v3(ankle0 + 0xa4)
        x1, y1, z1 = v3(ankle1 + 0xa4)
        assert y0 == 103. and y1 == 168.
        assert 115. < x1 - x0 < 660.
        assert abs(x0 + x1 + 50.) < .001 and abs(z0 + z1 - 40.) < .001
        assert m.rf(ankle0 + 0x54) == x0 and m.rf(ankle1 + 0x74) == z1
        if last_side is not None:
            assert abs(x1 - last_side) < 70., (frame, x1, last_side)
        last_side = x1
        if frame in (45, 90):
            results.append(x1)
            assert abs(z1 - z0) < .01
    assert results[0] - results[1] > 120.
    assert all(bytes(u.mem_read(p, stride)) == old for p, old in zip(untouched, originals))

    # Incompatible costume hierarchy must retain its own targets verbatim.
    m.wq(ankle0 + 0x78, 0)
    before = bytes(u.mem_read(bones, 26 * stride))
    call('crm_walk_gait', (P, MAIN, 1, 0), (-1., 0.))
    assert bytes(u.mem_read(bones, 26 * stride)) == before

    # On a linked skeleton, consecutive logical joints can be anywhere.
    parts = [bones + ((i * 7) % 26) * stride for i in range(26)]
    m.w(P + 9, bytes([0]))
    m.wq(P + 0x108, parts[0])
    for i, part in enumerate(parts):
        m.wq(part + 0x108, parts[i + 1] if i < 25 else 0)
        if i >= 17:
            parent = 0 if i == 17 else 17 if i == 22 else i - 1
            m.wq(part + 0x78, parts[parent])
    m.ww(MAIN + 0xb2c7e0, 200)
    m.w(parts[20] + 0xa4, struct.pack('<3f', -175., 103., -380.))
    m.w(parts[24] + 0xa4, struct.pack('<3f', 125., 168., 420.))
    call('crm_walk_gait', (P, MAIN, 1, 0), (1., 0.))
    x0, y0, z0 = v3(parts[20] + 0xa4)
    x1, y1, z1 = v3(parts[24] + 0xa4)
    assert x0 < -175. and x1 > 125. and -380. < z0 < z1 < 420.
    assert (y0, y1) == (103., 168.)
    m.wq(parts[21] + 0x108, 0)
    before = bytes(u.mem_read(bones, 26 * stride))
    call('crm_walk_gait', (P, MAIN, 1, 0), (1., 0.))
    assert bytes(u.mem_read(bones, 26 * stride)) == before
    print('PASS native horizontal root ownership, slope Y, mirrored non-crossing steps, '
          'bounded reversal, original torso/feet heights, packed and linked joints, '
          'alternate and incomplete rig fallback')


if __name__ == '__main__':
    main(*(Path(p) for p in sys.argv[1:]))
