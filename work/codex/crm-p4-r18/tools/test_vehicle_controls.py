"""Exercise the shipped passenger gates with native bulldozer, trolley and gondola stores."""
import struct
import sys
from pathlib import Path

from unicorn import arm64_const as reg
from test_c6_special import G, M, MAIN, MODDELTA, P, STOP


def check(package, module):
    m = M(package, module)
    u = m.uc
    m.wq(MAIN + 0x1265a28, MAIN + 0x31cc60)
    m.wf(P + 0x348, 200.)
    m.w(P + 0x352, bytes([0, 3]))
    m.w(G + 0x28, bytes([3]))
    m.ww(G + 0x5028, 1200)
    m.w(MAIN + 0x113176c, bytes([10]))

    def call(address, *args):
        for i, value in enumerate(args):
            u.reg_write(getattr(reg, f'UC_ARM64_REG_X{i}'), value)
        u.reg_write(reg.UC_ARM64_REG_LR, STOP)
        u.emu_start(MAIN + address, STOP, count=12000)
        assert u.reg_read(reg.UC_ARM64_REG_PC) == STOP, hex(address)
        return u.reg_read(reg.UC_ARM64_REG_X0)

    # A platform writes bit 5 into the actual game status. Run its native
    # load/OR/store from the shipped image, then drive the real field and aim
    # dispatchers (including the 64-bit mask on the second word).
    for room, ride_store in ((0x10f, 0x2d794c), (0x21b, 0x2e6984),
                             (0x30f, 0x2d2960), (0x334, 0x2d2960),
                             (0x508, 0x2d794c), (0x513, 0x2d6de8), (0x226, 0x2e0a30)):
        playable = room != 0x226
        m.w(G + 0x503c, bytes([2 if room in (0x508, 0x513) else 0]))
        m.ww(G + 0x78, 0x1000 if room in (0x508, 0x513) else 0)
        m.ww(G + 0x5020, room | (3 << 16))   # use the room ID, not the entrance
        # The first line is the observed free-control state on Ashley's truck,
        # with just the passenger bit cleared for the native setRide below.
        flags = (0x03080110, 0x204, 0x800000, 0x04000000) if room in (0x30f, 0x334) else (
            0x03000110, 0x204, 0, 0)
        m.w(G + 0x5090, struct.pack('<4I', *flags))
        u.reg_write(reg.UC_ARM64_REG_X8, G)
        u.emu_start(MAIN + ride_store - 8, MAIN + ride_store + 8, count=4)
        onboard = bytes(u.mem_read(G + 0x5090, 16))
        assert onboard[0] == 0x30
        for bank, block in ((0, 0), (0, 0x1000), (0, 0x40000), (1, 0x200000),
                            (1, 0x8000), (2, 0x40000000), (3, 0x800)):
            m.w(G + 0x5090, onboard)
            offset = 4 * bank
            original, = struct.unpack_from('<I', onboard, offset)
            m.ww(G + 0x5090 + offset, original | block)
            expected = playable and not block
            m.ww(P + 0x114, 0)
            m.wq(MAIN + 0x124ec50, 0)
            free = call(0x1a26b4)
            assert (free == P) == expected, ('field', hex(room), bank, hex(block), free)
            shown = call(0x2554b4, free, G, P)
            if expected:
                assert shown == 0, ('free shoulder', hex(room), shown)
            m.ww(P + 0x114, 0x1010600)
            m.wq(MAIN + 0x124ec50, 0x10)
            armed = call(0x1cc0000 + 0x3418f8, 1, MAIN, P)
            assert (armed == P) == expected, ('aim', hex(room), bank, hex(block), armed)
            shown = call(0x2554b4, 0, G, P)
            assert (shown == 2) == expected, ('held shoulder', hex(room), bank, hex(block), shown)
            armed = call(MODDELTA + m.sym['crm_ordinary_gun_aim'], MAIN, P, G)
            assert bool(armed) == expected, ('pose', hex(room), bank, hex(block))
            assert struct.unpack_from('<I', u.mem_read(G + 0x5090 + offset, 4))[0] == original | block
            assert u.mem_read(G + 0x5090, 1)[0] & 0x20
        m.w(G + 0x5090, onboard)
        # The native boarding shot owns mode 17 and a stop until control returns,
        # even if the platform has already registered the player.
        m.w(MAIN + 0x113176c, bytes([17]))
        m.ww(P + 0x114, 0)
        m.ww(G + 0x1a8, 0x80400100)
        m.wq(MAIN + 0x124ec50, 0)
        assert not call(0x1a26b4)
        m.w(MAIN + 0x113176c, bytes([10]))
        for state, stop in ((0x104, 0), (0, 0x80000000), (0, 0x10000000)):
            m.ww(P + 0x114, state)
            m.ww(G + 0x1a8, stop)
            m.wq(MAIN + 0x124ec50, 0)
            assert not call(0x1a26b4), ('event or interrupted state', hex(room), hex(state), hex(stop))
        m.ww(G + 0x1a8, 0)
        m.ww(P + 0x114, 0)
        m.ww(G + 0x5090, 0)
        assert call(0x1a26b4) == P, 'ordinary movement resumes on dismount'
    print('PASS ride flags at all four playable native producers, field and weapon input, shoulder camera, '
          'event handoff and unmodified platform flags through both bulldozer legs and gondolas')


if __name__ == '__main__':
    check(*map(Path, sys.argv[1:]))
