"""Exercise TMP's draw mixer boundary and the two rifle scope constructors on ARM64."""
import math
import struct
import sys
from pathlib import Path

from unicorn import UC_HOOK_CODE
from unicorn import arm64_const as reg
from test_c6_special import G, M, MAIN, P


def main(package, module):
    machine = M(package, module)
    u = machine.uc
    machine.ww(G + 0x5028, 1200)
    machine.w(G + 0x28, bytes([3]))
    machine.w(MAIN + 0x113176c, bytes([10]))
    arc, scope = P + 0x11000, P + 0x12000
    machine.wq(G + 0x58, arc)
    machine.ww(arc, 54)
    for index, offset in enumerate(range(0x200, 0x500, 0x20)):
        machine.ww(arc + 0x68 + 4*index, offset)
        machine.w(arc + offset, struct.pack('<HH', 12 if index == 0 else 40, 283 if index == 0 else 282))
    neutral, upper, lower = [arc + (0x200 + 0x20*i) for i in (1, 5, 7)]
    pending_hit = None
    def ray(uc, addr, size, data):
        if pending_hit:
            machine.w(uc.reg_read(reg.UC_ARM64_REG_X0), struct.pack('<3f', *pending_hit))
        uc.reg_write(reg.UC_ARM64_REG_X0, int(pending_hit is not None))
        uc.reg_write(reg.UC_ARM64_REG_PC, uc.reg_read(reg.UC_ARM64_REG_LR))
    u.hook_add(UC_HOOK_CODE, ray, begin=MAIN + 0x10940, end=MAIN + 0x10940)
    machine.ww(MAIN + 0x318f50, 0xd65f03c0)
    def site(address):
        u.emu_start(MAIN + address, MAIN + address + 4, count=20000)
        assert u.reg_read(reg.UC_ARM64_REG_PC) == MAIN + address + 4
    def capture(handler, yaw, pitch):
        machine.ww(G + 0x5090, 0)
        machine.wq(MAIN + 0x1265a28, MAIN + handler)
        machine.wq(MAIN + 0x124ec50, 0)
        direction = (math.sin(yaw)*math.cos(pitch), math.sin(pitch), math.cos(yaw)*math.cos(pitch))
        for i, component in enumerate(direction):
            machine.wf(G + 0xa8 + 16*i + 8, -component)
        machine.tick()
        machine.wq(MAIN + 0x124ec50, 0x10)
        return direction

    registers = [getattr(reg, f'UC_ARM64_REG_X{i}') for i in range(8)]
    pose = MAIN + 0xb2cd20
    machine.wq(pose, P)
    machine.wq(pose + 8, machine.gun)
    machine.ww(pose + 0x1c, 42)
    for slot, pitch, changes in ((11, -.6, True), (11, .4, False), (11, 0, False),
                                 (17, -.6, False)):
        machine.w(G + 0x5034, bytes([slot]))
        machine.ww(P + 0x114, 0x600)
        machine.wf(MAIN + 0x1265a0c, 0)  # the native control has not been seeded yet
        capture(0x3270f0, .4, pitch)
        for addr in (0x327da8, 0x327dfc):
            args = [P + 0x1800, P, arc + 0x200, upper, lower, P + 0x1a00, 3, 0]
            for register, arg in zip(registers, args):
                u.reg_write(register, arg)
            machine.w(P + 0x300, struct.pack('<H', 7))
            site(addr)
            if changes:
                args[2:5] = [neutral, upper, lower]
                args[6] = 10
            assert [u.reg_read(r) for r in registers] == args
            assert int.from_bytes(u.mem_read(P + 0x300, 2), 'little') == (12 if changes else 7)
            for register, value in ((reg.UC_ARM64_REG_X19, P), (reg.UC_ARM64_REG_X20, pose),
                                    (reg.UC_ARM64_REG_X21, machine.gun)):
                u.reg_write(register, value)
            u.reg_write(reg.UC_ARM64_REG_S0, 0x3e800000)  # 1/4 of the draw
            site(0x540818)
            assert u.reg_read(reg.UC_ARM64_REG_S0) == (0x3f000000 if changes else 0x3e800000)
    print('PASS TMP draw catches low prepress before the control is seeded, retains timing and events')

    def enter():
        machine.ww(G + 0x5090, 0x8040)  # native camera manager, main+145e8
        u.reg_write(reg.UC_ARM64_REG_X19, scope)
        site(0x1513c)
        return machine.rf(P + 0xb4), machine.rf(scope + 0x118)
    def angles(vector):
        x, y, z = vector
        return math.atan2(x, z), math.atan2(y, math.hypot(x, z))
    def close(a, b):
        return abs(math.remainder(a-b, 2*math.pi)) < .001
    origin = (100., 1450., 175.)
    machine.w(scope + 0x100, struct.pack('<6f', *origin, 0, 0, 10000))
    machine.wf(scope + 0x130, math.radians(70.))
    armed = [(0, 0), (2, 0x1000), (2, 0x80000000)]
    armed.extend((actor, 0x40000000) for actor in (0, 2, 3, 4, 5))
    for handler in (0x332cc0, 0x333df0):
        for actor, flags in armed:
            machine.w(G + 0x503c, bytes([actor]))
            machine.ww(G + 0x78, flags)
            for yaw, pitch, distance in ((.83, .46, 0), (-1.37, -.53, 0), (2.2, -.28, 2700)):
                eye = (-260., 1700., -530.)
                machine.w(G + 0x14c, struct.pack('<3f', *eye))
                direction = capture(handler, yaw, pitch)
                pending_hit = tuple(e + distance*d for e, d in zip(eye, direction)) if distance else None
                result_yaw, result_pitch = enter()
                if pending_hit:
                    s, c = math.sin(result_yaw), math.cos(result_yaw)
                    offset = (c*origin[0]+s*origin[2],origin[1],c*origin[2]-s*origin[0])
                    yaw, pitch = angles([h-o for h,o in zip(pending_hit,offset)])
                assert close(result_yaw, yaw) and close(result_pitch, -pitch), (
                    handler, actor, result_yaw, result_pitch, yaw, pitch)
                machine.wf(P + 0xb4, -.75)
                assert enter() == (-.75, 0.)  # no stale capture on another constructor call
    capture(0x332cc0, .8, -.6)
    machine.ww(MAIN + 0xb2cc4c, 1)
    machine.wf(P + 0xb4, -.25)
    assert enter() == (-.25, 0)
    machine.w(G + 0x503c, bytes([1]))
    machine.ww(G + 0x78, 0)
    capture(0x333df0, .8, -.6)
    assert enter() == (-.25, 0)
    print('PASS both rifle controllers in eight armed roles: high, low, off-axis, close target, '
          'one-shot, room reset and unarmed Ashley fallback')


if __name__ == '__main__':
    main(*map(Path, sys.argv[1:]))
