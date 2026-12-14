"""Exercise the shipped passenger gates with native bulldozer, trolley and gondola stores."""
import struct
import sys
from pathlib import Path

from unicorn import UC_HOOK_CODE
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

    # Both the main loop and the synchronous loader call the retail PadRead.
    # A loading poll still publishes its physical buttons for native events.
    # Moving the character/camera or consuming a pending field sample there
    # would advance gameplay twice between the same two game frames.
    pad, axes, joy = P + 0x4000, P + 0x4200, P + 0x4300
    sample = MAIN + MODDELTA + m.sym['crm_field_sample']
    outer_lr = u.reg_read(reg.UC_ARM64_REG_SP) + 0x2b8
    field_input = 'crm_quick_pad' in m.sym
    if field_input:
        for caller, is_field in ((0x8b08c, False), (0x2a1e6c, True)):
            field_dispatch = MAIN + 0x655c08
            hook = u.hook_add(UC_HOOK_CODE, lambda uc, *_: uc.emu_stop(),
                              begin=field_dispatch, end=field_dispatch)
            m.wq(outer_lr, MAIN + caller)
            m.wq(sample, pad)
            m.wq(sample + 8, 0x800)
            m.wq(pad + 0x10, 0x10)
            u.reg_write(reg.UC_ARM64_REG_X24, pad)
            u.reg_write(reg.UC_ARM64_REG_X8, 0x80)
            u.emu_start(MAIN + 0x260a9c, MAIN + 0x260aa4, count=100)
            u.hook_del(hook)
            assert u.reg_read(reg.UC_ARM64_REG_PC) == (field_dispatch if is_field else MAIN + 0x260aa4), (
                'PadRead invoked the field input hook on a non-field read', hex(caller))
            if not is_field:
                assert u.reg_read(reg.UC_ARM64_REG_X9) == 0x10
                assert bytes(u.mem_read(pad + 0x10, 8)) == struct.pack('<Q', 0x80)
                assert bytes(u.mem_read(sample, 16)) == struct.pack('<QQ', pad, 0x800)
        m.wq(sample, 0)
    m.ww(MAIN + MODDELTA + m.sym['crm_settings_word'], 0x11)
    m.wq(MAIN + 0xb25dd0, P + 0x4400)
    m.wq(MAIN + 0xb25da8, pad)

    def poll_run(old, buttons, caller):
        m.w(joy + 0x10, struct.pack('<II', old, buttons))
        call(MODDELTA + m.sym['crm_quick_pad'], MAIN, joy, MAIN + caller)

    def gait(stick):
        m.w(axes, struct.pack('<ii', 0, stick))
        for i, value in enumerate((P, axes, pad, 0, MAIN + 0xb2c768, joy, 1)):
            u.reg_write(getattr(reg, f'UC_ARM64_REG_X{i}'), value)
        u.emu_start(MAIN + 0x1bf9c8, MAIN + 0x1bf9cc, count=5000)
        assert u.reg_read(reg.UC_ARM64_REG_PC) == MAIN + 0x1bf9cc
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
            # The pad and camera dispatch call the installed walk wrapper separately.
            # On diagonals it admits a native turning stride the old gate rejects.
            for entry, base in ((0x1b9a48, MAIN), (0x345044, G)):
                m.ww(P + 0x114, 0x10400)
                u.reg_write(reg.UC_ARM64_REG_X25, base)
                u.emu_start(MAIN + entry, MAIN + entry + 4, count=2000)
                assert u.reg_read(reg.UC_ARM64_REG_PC) == MAIN + entry + 4
                assert (u.reg_read(reg.UC_ARM64_REG_X0) == P) == expected, (
                    'moving pad/camera', hex(entry), hex(room), bank, hex(block))
            m.ww(P + 0x114, 0)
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
        if playable:
            m.w(G + 0x5090, onboard)
            for horizontal in (-63, 63):
                for stick_address, entry in ((joy, 0x2b5ce4), (pad, 0x2b5a68)):
                    m.w(stick_address + 8, struct.pack('bb', horizontal, 0))
                    u.reg_write(reg.UC_ARM64_REG_X19, joy)
                    assert call(entry) != 0
                    x, = struct.unpack('<f', struct.pack('<I', u.reg_read(reg.UC_ARM64_REG_S0)))
                    assert x * horizontal > 0, ('right stick direction', hex(room), hex(entry), x)
        if playable and field_input:
            poll_run(0, 0, 0x2a1e6c)
            assert gait(0) == 0
            poll_run(0, 0x8000, 0x8b08c)
            poll_run(0x8000, 0x8000, 0x2a1e6c)
            assert gait(3000) == 64, ('loading consumed sprint press', hex(room))
            assert gait(0) == 0
            poll_run(0x8000, 0, 0x2a1e6c)
            m.ww(G + 0x1a8, 0x80400100)
            poll_run(0, 0x8000, 0x8b08c)
            m.ww(G + 0x1a8, 0)
            poll_run(0x8000, 0x8000, 0x2a1e6c)
            assert gait(3000) == 0, ('a press inside the boarding lock leaked', hex(room))
            poll_run(0x8000, 0, 0x2a1e6c)
        if room == 0x513:
            # Before SatMove repeats its floor contact test the room task clears
            # only the ride bit on every scheduler tick, even while still aboard.
            m.w(G + 0x5090, onboard)
            u.reg_write(reg.UC_ARM64_REG_X8, G)
            u.reg_write(reg.UC_ARM64_REG_X20, 0x5090)
            u.emu_start(MAIN + 0x478ebc, MAIN + 0x478ecc, count=4)
            assert u.mem_read(G + 0x5090, 1)[0] == onboard[0] & ~0x20
            assert call(0x1a26b4) == P
            u.reg_write(reg.UC_ARM64_REG_X8, G)
            u.emu_start(MAIN + ride_store - 8, MAIN + ride_store + 8, count=4)
            assert u.mem_read(G + 0x5090, 16) == onboard
            assert call(0x1a26b4) == P
        if room in (0x10f, 0x508):
            # Leon's 38128c and Ada's 46ee2c both call this exact dismount.
            u.reg_write(reg.UC_ARM64_REG_X8, G)
            u.emu_start(MAIN + 0x2d797c, MAIN + 0x2d798c, count=4)
            assert u.mem_read(G + 0x5090, 1)[0] == onboard[0] & ~0x20
        else:
            m.ww(G + 0x5090, 0)
        assert call(0x1a26b4) == P, 'ordinary movement resumes on dismount'
    print('PASS native platform flags, field and shoulder controls, left/right look and event handoff '
          'through both bulldozer legs, minecart and gondolas')
    if field_input:
        print('PASS field-only camera/movement updates and L3 sprint through native streaming and boarding')


if __name__ == '__main__':
    check(*map(Path, sys.argv[1:]))
